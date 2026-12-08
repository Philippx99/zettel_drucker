#!/usr/bin/env python3
"""
Epson TM-T70 Simulator
----------------------
- TCP  Port 9100 : rohe ESC/POS-Daten (Windows-TCP/IP-Port, python-escpos, ...)
- HTTP Port 8080 : Web-Ansicht der Bons  +  ePOS-Print-Endpunkt
                   /cgi-bin/epos/service.cgi  (z. B. fuer Odoo POS)

Start:   python tm_t70_simulator.py --demo
Ansicht: http://localhost:8080
Fuer Odoo (erwartet Port 80):  python tm_t70_simulator.py --http-port 80
"""
import argparse
import base64
import html
import os
import socket
import socketserver
import ssl
import struct
import threading
import time
import xml.etree.ElementTree as ET
import zlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

COLS = 42
DEFAULT_CP = "cp858"
CERT_DIR = os.path.join(os.path.expanduser("~"), ".tm_t70_simulator")
OUTDIR = os.path.join(CERT_DIR, "bons")
CERT_FILE = os.path.join(CERT_DIR, "sim_cert.pem")
KEY_FILE = os.path.join(CERT_DIR, "sim_key.pem")
CODEPAGES = {0: "cp437", 2: "cp850", 3: "cp860", 4: "cp863", 5: "cp865",
             16: "cp1252", 17: "cp866", 18: "cp852", 19: "cp858"}
LOCK = threading.Lock()
RECEIPTS = []
EVENTS = []
COUNTER = 0


def log(msg):
    line = f"{time.strftime('%H:%M:%S')}  {msg}"
    print(line, flush=True)
    with LOCK:
        EVENTS.append(line)
        del EVENTS[:-100]


# ---------------------------------------------------------------- PNG helper
def png_data_uri(width, height, data, bpr=None):
    """1-Bit-Raster (1 = schwarz, MSB zuerst) -> PNG-Data-URI."""
    bpr = bpr or (width + 7) // 8
    raw = bytearray()
    for y in range(height):
        row = data[y * bpr:(y + 1) * bpr].ljust(bpr, b"\x00")
        raw.append(0)
        raw.extend(v ^ 0xFF for v in row)

    def chunk(t, d):
        return (struct.pack(">I", len(d)) + t + d +
                struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n" +
           chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 1, 0, 0, 0, 0)) +
           chunk(b"IDAT", zlib.compress(bytes(raw))) + chunk(b"IEND", b""))
    return "data:image/png;base64," + base64.b64encode(png).decode()


# ---------------------------------------------------------------- Bon-Modell
class Builder:
    def __init__(self):
        self.items = []
        self.cur = []
        self.reset()

    def reset(self):
        self.align, self.bold, self.w, self.h, self.ul = 0, False, 1, 1, False
        self.cp = DEFAULT_CP

    def text(self, s):
        if s:
            self.cur.append((s, self.bold, self.w, self.h, self.ul))

    def newline(self):
        self.items.append(("line", self.align, self.cur))
        self.cur = []

    def flush_line(self):
        if self.cur:
            self.newline()

    def add(self, item):
        self.flush_line()
        self.items.append(item)

    def take(self):
        self.flush_line()
        items, self.items = self.items, []
        empty = lambda i: i[0] == "line" and not i[2]
        while items and empty(items[-1]):
            items.pop()
        while items and empty(items[0]):
            items.pop(0)
        return items


def to_text(items):
    out = []
    for it in items:
        if it[0] == "line":
            t = "".join(r[0] for r in it[2])
            eff = sum(len(r[0]) * r[2] for r in it[2])
            pad = {0: 0, 1: max(0, (COLS - eff) // 2), 2: max(0, COLS - eff)}[it[1]]
            out.append(" " * pad + t)
        elif it[0] == "image":
            out.append(f"[Bild {it[2]}x{it[3]}]".center(COLS))
        else:
            out.append(it[1].center(COLS))
    return "\n".join(out) + "\n"


def store_receipt(items, source):
    global COUNTER
    if not items:
        return
    with LOCK:
        COUNTER += 1
        n = COUNTER
        RECEIPTS.append({"n": n, "time": time.strftime("%d.%m.%Y %H:%M:%S"),
                         "source": source, "items": items})
        del RECEIPTS[:-50]
    log(f"Bon #{n} von {source} empfangen")
    try:
        os.makedirs(OUTDIR, exist_ok=True)
        with open(os.path.join(OUTDIR, f"bon_{n:04d}.txt"), "w", encoding="utf-8") as f:
            f.write(to_text(items))
    except OSError as ex:
        log(f"Hinweis: Bon konnte nicht als Datei gespeichert werden ({ex})")


# ---------------------------------------------------------------- ESC/POS
P1_ESC = set(b"E-atdJ3MGR{V=!")
P2_ESC = set(b"$\\")
P1_GS = set(b"HhwfBaIr")
P2_GS = set(b"LWP$\\")


class EscPos:
    def __init__(self, conn, source):
        self.b = Builder()
        self.buf = b""
        self.conn = conn
        self.source = source
        self.qr = b""

    def feed(self, data):
        self.buf += data
        while self.buf:
            n = self.step()
            if n == 0:
                break
            self.buf = self.buf[n:]

    def end(self):
        store_receipt(self.b.take(), self.source)

    def reply(self, data):
        try:
            self.conn.sendall(data)
        except Exception:
            pass

    def cut(self):
        log("Papier abgeschnitten (Cutter)")
        store_receipt(self.b.take(), self.source)

    def step(self):
        b, L = self.buf, len(self.buf)
        c = b[0]
        bd = self.b

        if c == 0x0A:
            bd.newline()
            return 1

        if c == 0x1B:  # ESC
            if L < 2:
                return 0
            k = b[1]
            if k == 0x40:
                bd.reset()
                return 2
            if k == 0x44:  # ESC D ... NUL
                i = b.find(b"\x00", 2)
                return 0 if i < 0 else i + 1
            need = 3 if k in P1_ESC else 4 if k in P2_ESC else 5 if k == 0x70 else 2
            if L < need:
                return 0
            n = b[2] if need > 2 else 0
            if k == 0x45:
                bd.bold = bool(n & 1)
            elif k == 0x2D:
                bd.ul = n in (1, 2, 49, 50)
            elif k == 0x61:
                bd.align = (n - 48 if n >= 48 else n) & 3 if n in (0, 1, 2, 48, 49, 50) else 0
            elif k == 0x74:
                bd.cp = CODEPAGES.get(n, bd.cp)
            elif k == 0x64:
                bd.flush_line()
                for _ in range(n):
                    bd.newline()
            elif k == 0x21:
                bd.bold = bool(n & 8)
                bd.h = 2 if n & 0x10 else 1
                bd.w = 2 if n & 0x20 else 1
                bd.ul = bool(n & 0x80)
            elif k == 0x70:
                log("Kassenschublade geoeffnet (Impuls)")
                bd.add(("note", "[Kassenschublade geoeffnet]"))
            return need

        if c == 0x1D:  # GS
            if L < 2:
                return 0
            k = b[1]
            if k == 0x21:
                if L < 3:
                    return 0
                bd.w, bd.h = (b[2] >> 4) + 1, (b[2] & 15) + 1
                return 3
            if k == 0x56:  # Cut
                if L < 3:
                    return 0
                need = 4 if b[2] in (65, 66) else 3
                if L < need:
                    return 0
                self.cut()
                return need
            if k == 0x76:  # Raster-Bild
                if L < 8:
                    return 0
                bpr = b[4] + 256 * b[5]
                h = b[6] + 256 * b[7]
                total = 8 + bpr * h
                if L < total:
                    return 0
                if bpr * 8 * h <= 8_000_000:
                    bd.add(("image", png_data_uri(bpr * 8, h, b[8:total], bpr), bpr * 8, h))
                return total
            if k == 0x6B:  # Barcode
                if L < 3:
                    return 0
                if b[2] <= 6:
                    i = b.find(b"\x00", 3)
                    if i < 0:
                        return 0
                    bd.add(("note", f"[Barcode: {b[3:i].decode('ascii', 'replace')}]"))
                    return i + 1
                if L < 4:
                    return 0
                need = 4 + b[3]
                if L < need:
                    return 0
                bd.add(("note", f"[Barcode: {b[4:need].decode('ascii', 'replace')}]"))
                return need
            if k == 0x28:  # GS ( x pL pH ...
                if L < 5:
                    return 0
                total = 5 + b[3] + 256 * b[4]
                if L < total:
                    return 0
                if b[2] == 0x6B and total >= 8 and b[5] == 49:
                    if b[6] == 80:
                        self.qr = b[8:total]
                    elif b[6] == 81:
                        bd.add(("note", f"[QR-Code: {self.qr.decode('utf-8', 'replace')}]"))
                return total
            need = 3 if k in P1_GS else 4 if k in P2_GS else 2
            if L < need:
                return 0
            if k == 0x72:
                self.reply(b"\x00")
            return need

        if c == 0x10:  # DLE
            if L < 2:
                return 0
            if b[1] == 0x04:
                if L < 3:
                    return 0
                self.reply(b"\x12")  # online, kein Fehler
                return 3
            return 2

        if c == 0x1C:  # FS
            if L < 2:
                return 0
            need = 4 if b[1] == 0x70 else 2
            return need if L >= need else 0

        if c < 0x20:
            return 1

        j = 0
        while j < L and b[j] >= 0x20:
            j += 1
        try:
            s = b[:j].decode(bd.cp, errors="replace")
        except LookupError:
            s = b[:j].decode("cp437", errors="replace")
        bd.text(s)
        return j


# ---------------------------------------------------------------- ePOS-Print
def tag(e):
    return e.tag.split("}")[-1]


def epos_to_receipts(body, src):
    try:
        root = ET.fromstring(body)
    except ET.ParseError:
        log("ePOS-Print: XML nicht lesbar")
        return False
    bd = Builder()
    for e in root.iter():
        t = tag(e)
        if t == "text":
            a = e.attrib
            if "align" in a:
                bd.align = {"left": 0, "center": 1, "right": 2}.get(a["align"], 0)
            if "em" in a:
                bd.bold = a["em"] == "true"
            if "ul" in a:
                bd.ul = a["ul"] == "true"
            if "width" in a:
                bd.w = int(a["width"])
            if "height" in a:
                bd.h = int(a["height"])
            if e.text:
                parts = e.text.split("\n")
                for p in parts[:-1]:
                    bd.text(p)
                    bd.newline()
                bd.text(parts[-1])
        elif t == "feed":
            bd.flush_line()
            for _ in range(int(e.get("line", "1"))):
                bd.newline()
        elif t == "cut":
            log("Papier abgeschnitten (Cutter)")
            store_receipt(bd.take(), src)
        elif t == "pulse":
            log("Kassenschublade geoeffnet (Impuls)")
            bd.add(("note", "[Kassenschublade geoeffnet]"))
        elif t == "image":
            w, h = int(e.get("width", "0")), int(e.get("height", "0"))
            if w and h and e.text:
                bd.add(("image", png_data_uri(w, h, base64.b64decode(e.text)), w, h))
        elif t in ("barcode", "symbol"):
            bd.add(("note", f"[{t}: {(e.text or '').strip()}]"))
    store_receipt(bd.take(), src)
    return True


EPOS_OK = ('<?xml version="1.0" encoding="utf-8"?>'
           '<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/"><s:Body>'
           '<response success="true" code="" status="251658262" battery="0" '
           'xmlns="http://www.epson-pos.com/schemas/2011/03/epos-print"/>'
           '</s:Body></s:Envelope>')


# ---------------------------------------------------------------- Web-Ansicht
def render_item(it):
    if it[0] == "line":
        spans = ""
        for text, bold, w, h, ul in it[2]:
            st = f"font-size:{max(w, h)}em;"
            st += "font-weight:bold;" if bold else ""
            st += "text-decoration:underline;" if ul else ""
            spans += f'<span style="{st}">{html.escape(text)}</span>'
        al = {0: "left", 1: "center", 2: "right"}[it[1]]
        return f'<div class="ln" style="text-align:{al}">{spans or "&nbsp;"}</div>'
    if it[0] == "image":
        return f'<div class="ln" style="text-align:center"><img src="{it[1]}"></div>'
    return f'<div class="note">{html.escape(it[1])}</div>'


def page():
    with LOCK:
        recs = list(reversed(RECEIPTS))
        ev = list(reversed(EVENTS))[:15]
    bons = "".join(
        f'<div class="bon"><div class="meta">Bon #{r["n"]} &middot; {r["time"]} &middot; '
        f'{html.escape(r["source"])}</div>{"".join(render_item(i) for i in r["items"])}</div>'
        for r in recs) or '<p class="leer">Noch kein Bon empfangen.</p>'
    log_html = "<br>".join(html.escape(e) for e in ev)
    return f"""<!doctype html><html lang="de"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="refresh" content="3"><title>TM-T70 Simulator</title>
<style>
body{{font-family:system-ui,sans-serif;background:#2b2f36;color:#ddd;margin:0;padding:16px}}
h1{{font-size:18px}} form{{display:inline}} button{{padding:6px 12px}}
.wrap{{display:flex;flex-wrap:wrap;gap:16px;align-items:flex-start}}
.bon{{background:#fff;color:#111;width:{COLS}ch;padding:16px 12px;font:14px/1.25 monospace;
 box-shadow:0 2px 8px #0008;white-space:pre-wrap;overflow:hidden}}
.bon img{{max-width:100%;image-rendering:pixelated}}
.meta{{color:#888;font-size:11px;border-bottom:1px dashed #aaa;margin-bottom:8px}}
.note{{color:#06c;text-align:center;font-size:12px}}
.log{{font:12px monospace;color:#9c9;max-width:420px}} .leer{{color:#999}}
</style></head><body>
<h1>Epson TM-T70 Simulator &ndash; {COLS} Zeichen</h1>
<form method="post" action="/clear"><button>Alle Bons l&ouml;schen</button></form>
<div class="wrap"><div>{bons}</div><div class="log"><b>Ereignisse</b><br>{log_html}</div></div>
</body></html>"""


class Http(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, code, body=b"", ctype="text/html; charset=utf-8", extra=None):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Private-Network", "true")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):
        self.send(204)

    def do_GET(self):
        if self.path.startswith("/cgi-bin/epos/service.cgi"):
            self.send(200, EPOS_OK.encode(), "text/xml; charset=utf-8")
        else:
            self.send(200, page().encode())

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(n) if n else b""
        if self.path.startswith("/cgi-bin/epos/service.cgi"):
            try:
                epos_to_receipts(body, f"ePOS {self.client_address[0]}")
            except Exception as ex:
                log(f"Fehler bei ePOS-Anfrage: {ex!r}")
            self.send(200, EPOS_OK.encode(), "text/xml; charset=utf-8")
        elif self.path == "/clear":
            with LOCK:
                RECEIPTS.clear()
            self.send(303, b"", extra={"Location": "/"})
        else:
            self.send(404, b"not found")


# ---------------------------------------------------------------- TCP 9100
class TcpHandler(socketserver.BaseRequestHandler):
    def handle(self):
        p = EscPos(self.request, f"TCP {self.client_address[0]}")
        try:
            while True:
                data = self.request.recv(4096)
                if not data:
                    break
                p.feed(data)
        except OSError:
            pass
        p.end()


class TcpServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


# ---------------------------------------------------------------- HTTPS
def ensure_cert():
    if os.path.exists(CERT_FILE) and os.path.exists(KEY_FILE):
        return
    try:
        import datetime
        import ipaddress
        from cryptography import x509
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import rsa
        from cryptography.x509.oid import NameOID
    except ImportError:
        raise SystemExit("Fuer HTTPS bitte zuerst installieren:  pip install cryptography")
    os.makedirs(CERT_DIR, exist_ok=True)
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "TM-T70 Simulator")])
    now = datetime.datetime.now(datetime.timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name)
            .public_key(key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now - datetime.timedelta(days=1))
            .not_valid_after(now + datetime.timedelta(days=825))
            .add_extension(x509.SubjectAlternativeName([
                x509.DNSName("localhost"),
                x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]), critical=False)
            .sign(key, hashes.SHA256()))
    with open(KEY_FILE, "wb") as f:
        f.write(key.private_bytes(serialization.Encoding.PEM,
                                  serialization.PrivateFormat.TraditionalOpenSSL,
                                  serialization.NoEncryption()))
    with open(CERT_FILE, "wb") as f:
        f.write(cert.public_bytes(serialization.Encoding.PEM))
    log(f"Selbstsigniertes Zertifikat erstellt in {CERT_DIR}")


def start_https(port):
    ensure_cert()
    srv = ThreadingHTTPServer(("0.0.0.0", port), Http)
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(CERT_FILE, KEY_FILE)
    srv.socket = ctx.wrap_socket(srv.socket, server_side=True)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    log(f"HTTPS (ePOS-Print) auf https://127.0.0.1:{port}")


# ---------------------------------------------------------------- Demo
def demo_bytes():
    ESC, GS = b"\x1b", b"\x1d"
    e = lambda s: s.encode("cp858")
    qr = b"https://example.com/bon/42"
    img = bytes((0xAA if (y // 2) % 2 else 0x55) for y in range(16) for _ in range(2))
    return b"".join([
        ESC + b"@", ESC + b"t\x13", ESC + b"a\x01",
        GS + b"!\x11", e("MUSTER-LADEN\n"), GS + b"!\x00",
        e("Musterstraße 1, 12345 Musterstadt\n"),
        GS + b"v0\x00\x02\x00\x10\x00" + img, b"\n",
        ESC + b"a\x00", e("-" * COLS + "\n"),
        e("2x Kaffee".ljust(30) + "5,00 €".rjust(12) + "\n"),
        e("1x Käsekuchen".ljust(30) + "3,50 €".rjust(12) + "\n"),
        e("-" * COLS + "\n"),
        ESC + b"E\x01", ESC + b"a\x02", GS + b"!\x11", e("SUMME 8,50 €\n"),
        GS + b"!\x00", ESC + b"E\x00", ESC + b"a\x01", b"\n",
        e("Vielen Dank für Ihren Besuch!\n"),
        GS + b"(k\x04\x001A2\x00", GS + b"(k\x03\x001C\x06",
        GS + b"(k" + bytes([len(qr) + 3, 0]) + b"1P0" + qr,
        GS + b"(k\x03\x001Q0",
        ESC + b"p\x00\x19\xfa", ESC + b"d\x04", GS + b"VB\x00",
    ])


def run_demo(port):
    time.sleep(0.7)
    with socket.create_connection(("127.0.0.1", port), timeout=5) as s:
        s.sendall(demo_bytes())


def main():
    global COLS, DEFAULT_CP
    ap = argparse.ArgumentParser(description="Epson TM-T70 Simulator")
    ap.add_argument("--tcp-port", type=int, default=9100)
    ap.add_argument("--http-port", type=int, default=8080)
    ap.add_argument("--https-port", type=int, default=0,
                    help="HTTPS-Port fuer ePOS-Print, z. B. 443 (Odoo Online)")
    ap.add_argument("--cols", type=int, default=42)
    ap.add_argument("--codepage", default="cp858",
                    help="Standard-Zeichensatz ohne ESC t (z. B. cp437, cp858, cp1252)")
    ap.add_argument("--demo", action="store_true", help="Beispielbon senden")
    a = ap.parse_args()
    COLS = a.cols
    DEFAULT_CP = a.codepage

    tcp = TcpServer(("0.0.0.0", a.tcp_port), TcpHandler)
    threading.Thread(target=tcp.serve_forever, daemon=True).start()
    http = ThreadingHTTPServer(("0.0.0.0", a.http_port), Http)
    log(f"ESC/POS (roh) auf Port {a.tcp_port}")
    log(f"Web-Ansicht + ePOS-Print auf http://localhost:{a.http_port}")
    if a.https_port:
        start_https(a.https_port)
    if a.demo:
        threading.Thread(target=run_demo, args=(a.tcp_port,), daemon=True).start()
    try:
        http.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
