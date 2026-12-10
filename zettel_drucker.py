#!/usr/bin/env python3
"""
Zettel-Drucker
--------------
Kleine Webseite fuer Einkaufslisten, To-do-Listen (zum Abhaken) und Notizen.
Sie schickt ESC/POS direkt an den Bondrucker (Port 9100) - oder zum Testen
an den Simulator.

Start (Test mit Simulator auf diesem PC):
    python zettel_drucker.py
Mit dem echten Drucker im Netzwerk:
    python zettel_drucker.py --printer-ip 192.168.178.50
Mit dem Drucker per USB an diesem Windows-PC (Name wie in "Drucker & Scanner"):
    python zettel_drucker.py --list-printers
    python zettel_drucker.py --windows-printer "EPSON TM-T70II Receipt"

Oeffnen:  http://127.0.0.1:8000  (nur auf diesem PC erreichbar)
"""
import argparse
import json
import os
import random
import re
import socket
import subprocess
import textwrap
import time
import unicodedata
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

CFG = {"ip": "127.0.0.1", "port": 9100, "cols": 42, "win": None, "box": "[ ]"}
ESC, GS = b"\x1b", b"\x1d"
KINDS = {"einkauf": "EINKAUF", "todo": "TO-DO", "notiz": "NOTIZ", "tabelle": "TABELLE"}
MAX_HTTP_BODY_BYTES = 128_000
MAX_TABLE_CHARS = 100_000
MAX_TABLE_ROWS = 500
MAX_TABLE_COLUMNS = 28
MAX_TABLE_CELLS = 10_000


def enc(s):
    """Encode printable text; strip control characters that could become printer commands."""
    out = bytearray()
    for ch in s:
        if ch == "\t":
            ch = " "
        elif ch != "\n" and unicodedata.category(ch) == "Cc":
            continue
        try:
            out += ch.encode("cp858")
        except UnicodeEncodeError:
            try:
                out += b"\x1bt\x00" + ch.encode("cp437") + b"\x1bt\x13"
            except UnicodeEncodeError:
                out += b"?"
    return bytes(out)


def wrap(text, cols, first="", rest=""):
    lines = textwrap.wrap(text, width=cols, initial_indent=first,
                          subsequent_indent=rest, break_long_words=True)
    return lines or [first.rstrip()]


def build(kind, title, text, boxes, with_date):
    if kind == "tabelle":  # boxes bedeutet hier: erste Zeile = Kopfzeile
        return build_table(title, text, with_date, boxes)
    cols = CFG["cols"]
    title = (title or "").strip() or KINDS.get(kind, "ZETTEL")
    b = bytearray(ESC + b"@" + ESC + b"R\x00" + ESC + b"t\x13")  # Reset, Landesschrift USA, CP858

    # Titel gross, fett, zentriert
    b += ESC + b"a\x01" + GS + b"!\x11" + ESC + b"E\x01"
    for line in textwrap.wrap(title, cols // 2) or [""]:
        b += enc(line) + b"\n"
    b += GS + b"!\x00" + ESC + b"E\x00"
    if with_date:
        b += enc(time.strftime("%d.%m.%Y  %H:%M") + "\n")
    b += ESC + b"a\x00" + enc("-" * cols + "\n")

    for raw in text.splitlines():
        s = raw.strip()
        if not s:
            b += b"\n"
            continue
        is_head = s.startswith("#") or (boxes and s.endswith(":"))
        if is_head:
            head = s.lstrip("#").strip()
            b += ESC + b"E\x01" + ESC + b"-\x01"
            for line in wrap(head, cols):
                b += enc(line) + b"\n"
            b += ESC + b"E\x00" + ESC + b"-\x00"
        elif boxes:
            item = s.lstrip("-*\u2022 ").strip()
            for line in wrap(item, cols, CFG["box"] + " ", " " * (len(CFG["box"]) + 1)):
                b += enc(line) + b"\n"
        else:
            for line in wrap(raw.rstrip(), cols):
                b += enc(line) + b"\n"

    b += enc("-" * cols + "\n")
    b += ESC + b"d\x03" + GS + b"VB\x00"  # vorschieben und schneiden
    return bytes(b)


# ------------------------------------------------------------------ Tabelle
NUM_RE = re.compile(r"^[-+]?\d[\d.,]*\s*(\u20ac|EUR|%|kg|g|l|ml|Stk\.?)?$", re.I)


# ------------------------------------------------------------------ Tabelle
def parse_table(text, delim="auto"):
    """Text -> Liste von Zeilen (Liste von Zellen). Trenner: Tab, ; oder | (auto) oder fest."""
    if len(text) > MAX_TABLE_CHARS:
        raise ValueError("Tabelle überschreitet die zulässige Größe.")
    lines = [l for l in text.splitlines() if l.strip()]
    if not lines:
        raise ValueError("Bitte zuerst eine Tabelle eintragen.")
    if len(lines) > MAX_TABLE_ROWS:
        raise ValueError("Tabelle überschreitet die zulässige Größe.")
    if delim == "auto":
        joined = "\n".join(lines)
        delim = "\t" if "\t" in joined else ";" if ";" in joined else "|" if "|" in joined else None
    rows = []
    for l in lines:
        parts = l.split(delim) if delim else re.split(r"\s{2,}", l.strip())
        if len(parts) > MAX_TABLE_COLUMNS:
            raise ValueError("Tabelle überschreitet die zulässige Größe.")
        rows.append([c.strip() for c in parts])
    n = max(len(r) for r in rows)
    if len(rows) * n > MAX_TABLE_CELLS:
        raise ValueError("Tabelle überschreitet die zulässige Größe.")
    return [r + [""] * (n - len(r)) for r in rows]


def num(s):
    """'3,98 EUR' / '1.234,50' / '2.5' -> float, sonst None."""
    t = s.replace("\u20ac", "").replace("EUR", "").strip()
    if not t:
        return None
    if "," in t:
        t = t.replace(".", "").replace(",", ".")
    try:
        return float(t)
    except ValueError:
        return None


def fmt_num(x):
    return f"{x:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def build_table(title, rows, header=True, border=True, total=False, with_date=True, small=False,
                row_lines=False):
    if isinstance(rows, str):
        with_date = header
        header = border
        border = True
        rows = parse_table(rows)

    cols = CFG["cols"] * 4 // 3 if small else CFG["cols"]  # kleine Schrift (Font B): mehr Zeichen
    n = len(rows[0])
    head, body = (rows[0], rows[1:]) if header and len(rows) > 1 else (None, rows)

    numeric = []
    for i in range(n):
        vals = [r[i] for r in body if r[i] != ""]
        numeric.append(bool(vals) and all(num(v) is not None for v in vals))

    sum_row = None
    if total:
        if not numeric[-1]:
            raise ValueError("Für die Summenzeile muss die letzte Spalte Zahlen enthalten.")
        s = sum(num(r[-1]) or 0 for r in body)
        sum_row = (["SUMME"] + [""] * (n - 2) + [fmt_num(s)]) if n > 1 else [fmt_num(s)]

    allrows = ([head] if head else []) + body + ([sum_row] if sum_row else [])
    full = [max(1, max(len(r[i]) for r in allrows)) for i in range(n)]
    minw = [max(1, max(len(wd) for r in allrows for wd in (r[i].split() or [""])))
            for i in range(n)]
    # Trenner: erst breit mit Abstand, wenn die Woerter sonst nicht passen schmal
    for sep in ([" \u2502 ", "\u2502"] if border else ["  ", " "]):
        if sum(minw) <= cols - len(sep) * (n - 1):
            break
    avail = cols - len(sep) * (n - 1)
    if avail < 2 * n:
        raise ValueError("Zu viele Spalten für die Papierbreite.")
    w = full[:]
    while sum(w) > avail:
        # zuerst dort kuerzen, wo noch Platz ueber dem laengsten Wort ist
        i = max(range(n), key=lambda k: w[k] - minw[k])
        if w[i] - minw[i] <= 0:
            i = w.index(max(w))  # sonst muessen Woerter getrennt werden
        w[i] -= 1
    width = sum(w) + len(sep) * (n - 1)
    hline = ("\u2500" if border else "-") * width

    def render(cells):
        wrapped = [textwrap.wrap(c, w[i]) or [""] for i, c in enumerate(cells)]
        out = []
        for k in range(max(len(x) for x in wrapped)):
            parts = []
            for i in range(n):
                t = wrapped[i][k] if k < len(wrapped[i]) else ""
                parts.append(t.rjust(w[i]) if numeric[i] else t.ljust(w[i]))
            out.append(sep.join(parts).rstrip())
        return out

    b = bytearray(ESC + b"@" + ESC + b"R\x00" + ESC + b"t\x13")
    title = (title or "").strip()
    if title:
        b += ESC + b"a\x01" + GS + b"!\x11" + ESC + b"E\x01"
        for line in textwrap.wrap(title, CFG["cols"] // 2) or [""]:
            b += enc(line) + b"\n"
        b += GS + b"!\x00" + ESC + b"E\x00"
    if with_date:
        b += ESC + b"a\x01" + enc(time.strftime("%d.%m.%Y  %H:%M") + "\n")
    b += ESC + b"a\x00"
    if small:
        b += ESC + b"M\x01"  # Font B

    if border:
        b += enc(hline + "\n")
    if head:
        b += ESC + b"E\x01"
        for line in render(head):
            b += enc(line) + b"\n"
        b += ESC + b"E\x00"
        mid = (("\u2500\u253c\u2500" if len(sep) == 3 else "\u253c").join("\u2500" * x for x in w)
               if border else hline)
        b += enc(mid + "\n")
    for i, r in enumerate(body):
        for line in render(r):
            b += enc(line) + b"\n"
        if row_lines and i < len(body) - 1:
            b += enc(hline + "\n")
    if sum_row:
        b += enc(hline + "\n") + ESC + b"E\x01"
        for line in render(sum_row):
            b += enc(line) + b"\n"
        b += ESC + b"E\x00"
    if border:
        b += enc(hline + "\n")
    if small:
        b += ESC + b"M\x00"
    b += ESC + b"d\x03" + GS + b"VB\x00"
    return bytes(b)


# ------------------------------------------------------------------ Längenschätzung
def estimate_receipt_length_mm(data):
    """Estimate paper length from generated ESC/POS data; this does not contact a printer."""
    default_line_spacing = 30 * 25.4 / 203
    line_spacing = default_line_spacing
    char_height = 1
    length = 0.0
    qr_module_size = 3
    i = 0

    while i < len(data):
        byte = data[i]
        if byte == 0x0A:
            length += line_spacing * char_height
            i += 1
        elif byte == 0x1B and i + 1 < len(data):
            command = data[i + 1]
            if command == ord("@"):
                line_spacing = default_line_spacing
                char_height = 1
                i += 2
            elif command in (ord("3"), ord("d")) and i + 2 < len(data):
                if command == ord("3"):
                    line_spacing = data[i + 2] * 25.4 / 203
                else:
                    length += data[i + 2] * line_spacing
                i += 3
            elif command in (ord("R"), ord("t"), ord("a"), ord("E"),
                             ord("-"), ord("M")) and i + 2 < len(data):
                i += 3
            else:
                i += 2
        elif byte == 0x1D and i + 1 < len(data):
            command = data[i + 1]
            if command == ord("!") and i + 2 < len(data):
                char_height = ((data[i + 2] >> 4) & 0x07) + 1
                i += 3
            elif command == ord("(") and i + 4 < len(data) and data[i + 2] == ord("k"):
                payload_length = data[i + 3] + 256 * data[i + 4]
                payload_start = i + 5
                payload_end = payload_start + payload_length
                payload = data[payload_start:payload_end]
                if len(payload) >= 3 and payload[:2] == b"1C":
                    qr_module_size = payload[2]
                elif len(payload) >= 2 and payload[:2] == b"1Q":
                    # The app prints a version-2 QR symbol, plus its four-module quiet zone.
                    length += (25 + 8) * qr_module_size * 25.4 / 203
                i = min(payload_end, len(data))
            elif command == ord("V") and i + 2 < len(data):
                i += 4 if data[i + 2] in (ord("A"), ord("B")) and i + 3 < len(data) else 3
            else:
                i += 2
        else:
            i += 1

    return length


# ------------------------------------------------------------------ Scherzbon
# Reiner Spass: erfundener Laden ("McDummy's"), erfundene Adresse/Steuernummer,
# Fantasie-Menue und immer ein sichtbarer Scherz-Hinweis auf dem Bon.
PRANK_MENU = [
    ("Burger", [("Big Mäc", 549), ("Doppel-Cheesy", 379), ("Hamburger-Kumpel", 199),
                ("McHühnchen Crispy", 499), ("Fischmäc", 449), ("Veggie-Wunder", 429)]),
    ("Beilagen", [("Pommes Klein", 219), ("Pommes Groß", 319), ("Hühner-Happen 6er", 419),
                  ("Salat des Grauens", 349)]),
    ("Getränke", [("Cola-Ähnliches 0,4l", 279), ("Orangenbrause 0,4l", 279),
                  ("Wasser (still, traurig)", 189), ("Kaffee schwarz wie Montag", 229),
                  ("Milchshake Erdbeere", 329)]),
    ("Desserts", [("Sunday-Eis Schoko", 219), ("Apfeltasche warm", 149), ("Eisbecher Chaos", 299)]),
    ("Extras (Quatsch)", [("Gutschein: 1 Umarmung", 0), ("Aufpreis: Ihr Gesicht", 999),
                          ("Extra Gurke (heimlich)", 50), ("Servicegebühr Kaltes Lächeln", 100),
                          ("Ein Liter Soße", 666)]),
]
FLAT = [(n, p) for _, items in PRANK_MENU for n, p in items]
PLACES = [("Scherzweg 1", "12345 Kicherstadt", "01234 / 567890"),
          ("Lachgasse 42", "99999 Prankhausen", "01234 / 112233"),
          ("Hauptstrasse 13", "00815 Pommesdorf", "01234 / 998877")]


def eur(c):
    return f"{c // 100},{c % 100:02d}"


def row(left, right, cols):
    left = left[:max(1, cols - len(right) - 1)]
    return left.ljust(cols - len(right)) + right


def build_prank(qty, pay, place_idx, dt="", preview=False):
    cols = CFG["cols"]
    now = time.localtime()
    if dt:
        try:
            dt = dt.replace("T", " ")
            now = time.strptime(dt, "%Y-%m-%d %H:%M:%S" if len(dt) > 16 else "%Y-%m-%d %H:%M")
        except ValueError:
            pass
    order = 111 if preview else random.randint(1, 999)
    place = (PLACES[place_idx] if 0 <= place_idx < len(PLACES)
             else PLACES[0] if preview else random.choice(PLACES))
    b = bytearray(ESC + b"@" + ESC + b"R\x00" + ESC + b"t\x13")

    b += ESC + b"a\x01" + GS + b"!\x33" + enc(f"{order}\n") + GS + b"!\x00"
    b += ESC + b"E\x01" + enc("McDummy's\n") + ESC + b"E\x00"
    for line in ("Burger-Prank GmbH", place[0], place[1], place[2]):
        b += enc(line + "\n")
    b += b"\n" + GS + b"!\x11" + ESC + b"E\x01" + enc("SCHERZ-QUITTUNG\n") + GS + b"!\x00" + ESC + b"E\x00"
    b += enc("-" * cols + "\n") + ESC + b"a\x00"

    kitchen = 1 if preview else random.randint(1, 9)
    b += enc(row(f"#ORD {order} -KS. {kitchen}",
                 time.strftime("%d-%m-%Y %H:%M:%S", now), cols) + "\n")
    b += enc(row("ANZ ARTIKEL", "GESAMT", cols) + "\n")
    total = 0
    for (name, price), q in zip(FLAT, qty):
        q = int(q or 0)
        if q <= 0:
            continue
        total += price * q
        b += enc(row(f"{q} {name}", eur(price * q), cols) + "\n")
    b += b"\n" + ESC + b"E\x01" + enc(row("AUSSEN TOTAL", eur(total), cols) + "\n") + ESC + b"E\x00"

    vat = round(total * 7 / 107)
    b += b"\n" + ESC + b"a\x01" + enc("St.Nr./USt-IdNr. DE-SCHERZ-0815\n") + ESC + b"a\x00"
    b += enc(row("INCL. MwSt  7,00%", f"{eur(total)}  {eur(vat)}", cols) + "\n")
    b += enc("-" * cols + "\n") + ESC + b"a\x01"
    b += enc("K-U-N-D-E-N-B-E-L-E-G\nMcDummy's\n\n")
    b += enc("Barzahlung\n" if pay == "bar" else "Kartenzahlung (zum Schein)\n")
    b += ESC + b"a\x00" + enc(row("Betrag", eur(total) + " EUR", cols) + "\n") + ESC + b"a\x01"
    b += b"\n" + enc("**  Zahlung erfolgt  **\n\n")

    qr = "Du wurdest gepranked!".encode()
    b += GS + b"(k\x04\x001A2\x00" + GS + b"(k\x03\x001C\x06"
    b += GS + b"(k" + bytes([len(qr) + 3, 0]) + b"1P0" + qr + GS + b"(k\x03\x001Q0"
    b += b"\n" + ESC + b"E\x01" + enc("*** SCHERZBON - KEIN ECHTER BELEG ***\n") + ESC + b"E\x00"
    b += enc("Nicht zur Vorlage bei Finanzamt,\nArbeitgeber oder Händlern.\n")
    b += ESC + b"d\x04" + GS + b"VB\x00"
    return bytes(b)


def send_windows(data, name):
    """Schickt die Rohdaten (RAW) an einen installierten Windows-Drucker (z. B. USB)."""
    if os.name != "nt":
        raise OSError("Der Windows-Druckerweg funktioniert nur unter Windows")
    import ctypes
    from ctypes import wintypes

    class DOC_INFO_1(ctypes.Structure):
        _fields_ = [("pDocName", wintypes.LPWSTR), ("pOutputFile", wintypes.LPWSTR),
                    ("pDatatype", wintypes.LPWSTR)]

    sp = ctypes.WinDLL("winspool.drv", use_last_error=True)
    h = wintypes.HANDLE()
    if not sp.OpenPrinterW(name, ctypes.byref(h), None):
        raise OSError(f"Drucker '{name}' nicht gefunden (Name pruefen: --list-printers)")
    try:
        doc = DOC_INFO_1("Zettel", None, "RAW")
        if not sp.StartDocPrinterW(h, 1, ctypes.byref(doc)):
            raise OSError("Druckauftrag konnte nicht gestartet werden")
        try:
            sp.StartPagePrinter(h)
            written = wintypes.DWORD()
            if not sp.WritePrinter(h, data, len(data), ctypes.byref(written)):
                raise OSError("Daten konnten nicht an den Drucker gesendet werden")
            sp.EndPagePrinter(h)
        finally:
            sp.EndDocPrinter(h)
    finally:
        sp.ClosePrinter(h)


def send(data):
    if CFG["win"]:
        return send_windows(data, CFG["win"])
    with socket.create_connection((CFG["ip"], CFG["port"]), timeout=5) as s:
        s.sendall(data)
        s.shutdown(socket.SHUT_WR)


def target():
    return f'Windows-Drucker: {CFG["win"]}' if CFG["win"] else f'{CFG["ip"]}:{CFG["port"]}'


PAGE = """<!doctype html><html lang="de"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Zettel-Drucker</title>
<style>
body{font-family:system-ui,sans-serif;background:#1f2329;color:#e6e6e6;margin:0;padding:16px}
.box{max-width:520px;margin:0 auto}
h1{font-size:20px;margin:0 0 12px}
label{display:block;margin:12px 0 4px;font-size:14px;color:#aab}
select,input[type=text],textarea{width:100%;box-sizing:border-box;padding:10px;font-size:16px;
 background:#2b3038;color:#eee;border:1px solid #444;border-radius:6px}
textarea{font-family:monospace;min-height:260px}
.row{display:flex;gap:18px;margin-top:10px;font-size:15px}
.row label{display:flex;align-items:center;gap:6px;margin:0;color:#e6e6e6}
button{margin-top:16px;width:100%;padding:14px;font-size:17px;border:0;border-radius:6px;
 background:#2e8b57;color:#fff;cursor:pointer}
#status{margin-top:12px;min-height:22px}.ok{color:#7dd87d}.err{color:#ff8080}
.hint{font-size:13px;color:#99a;margin-top:8px;line-height:1.4}
</style></head><body><div class="box">
<h1>Zettel-Drucker</h1>
<label for="kind">Art</label>
<select id="kind"><option value="einkauf">Einkaufsliste</option>
<option value="todo">To-do (zum Abhaken)</option><option value="notiz">Notiz</option>
<option value="tabelle">Tabelle</option></select>
<label for="title">Titel (optional)</label>
<input type="text" id="title" placeholder="EINKAUF">
<label for="text">Inhalt</label>
<textarea id="text" placeholder="Obst:&#10;Äpfel&#10;Bananen&#10;&#10;Getränke:&#10;Milch&#10;Mineralwasser"></textarea>
<div class="row"><label><input type="checkbox" id="boxes" checked> <span id="boxlbl">Kästchen [ ]</span></label>
<label><input type="checkbox" id="date" checked> Datum</label></div>
<button id="btn">Drucken</button><div id="status"></div>
<div class="hint"><a href="/scherzbon" style="color:#8ab4f8">Scherzbon-Generator &rarr;</a></div>
<div class="hint">Eine Zeile = ein Eintrag. Zeilen mit <b>:</b> am Ende oder mit <b>#</b> am
Anfang sind Überschriften. Leere Zeile = Abstand. <b>Tabelle:</b> Spalten mit <b>;</b> trennen.<br>Drucker: __PRINTER__</div>
</div><script>
const K={einkauf:["EINKAUF",true],todo:["TO-DO",true],notiz:["NOTIZ",false],tabelle:["TABELLE",true]};
const $=id=>document.getElementById(id);
const NL=String.fromCharCode(10),DEF=$("text").placeholder;
const EX={tabelle:"Artikel;Menge;Preis"+NL+"Äpfel;3;2,50 €"+NL+"Milch;1;1,19 €"};
$("kind").onchange=()=>{const k=$("kind").value;$("boxes").checked=K[k][1];$("title").placeholder=K[k][0];
 $("boxlbl").textContent=k==="tabelle"?"Erste Zeile = Kopfzeile":"Kästchen [ ]";$("text").placeholder=EX[k]||DEF;};
$("btn").onclick=async()=>{
 const st=$("status");st.className="";st.textContent="Sende ...";
 try{
  const r=await fetch("/print",{method:"POST",headers:{"Content-Type":"application/json"},
   body:JSON.stringify({kind:$("kind").value,title:$("title").value,text:$("text").value,
   boxes:$("boxes").checked,date:$("date").checked})});
  const j=await r.json();st.textContent=j.msg;st.className=j.ok?"ok":"err";
 }catch(e){st.textContent="Fehler: "+e;st.className="err";}
};
</script></body></html>"""


PAGE2 = r"""<!doctype html><html lang="de"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Scherzbon-Generator</title>
<style>
body{font-family:system-ui,sans-serif;background:#1f2329;color:#e6e6e6;margin:0;padding:16px}
.box{max-width:560px;margin:0 auto}h1{font-size:20px;margin:0 0 4px}
h2{font-size:15px;color:#f2c14e;margin:16px 0 4px}a{color:#8ab4f8}
.it{display:flex;align-items:center;gap:8px;padding:5px 0;border-bottom:1px solid #333}
.it span:first-child{flex:1}.pr{color:#aab;font-size:14px}
input[type=number]{width:56px;padding:6px;font-size:16px;background:#2b3038;color:#eee;
 border:1px solid #444;border-radius:6px}
select{padding:8px;font-size:15px;background:#2b3038;color:#eee;border:1px solid #444;border-radius:6px}
button{margin-top:12px;width:100%;padding:13px;font-size:17px;border:0;border-radius:6px;color:#fff;cursor:pointer}
#rnd{background:#c77d1f}#btn{background:#2e8b57}
#sum{font-size:18px;margin-top:14px}#status{margin-top:10px;min-height:22px}.ok{color:#7dd87d}.err{color:#ff8080}
.hint{font-size:13px;color:#99a;margin-top:10px;line-height:1.4}
</style></head><body><div class="box">
<h1>Scherzbon-Generator</h1><div class="hint"><a href="/">&larr; zurück zu den Zetteln</a></div>
<div id="menu"></div>
<h2>Zahlung &amp; Filiale</h2>
<select id="pay"><option value="karte">Kartenzahlung</option><option value="bar">Barzahlung</option></select>
<select id="place"><option value="-1">Filiale: Zufall</option><option value="0">Kicherstadt</option>
<option value="1">Prankhausen</option><option value="2">Pommesdorf</option></select>
<h2>Datum &amp; Uhrzeit</h2>
<input type="text" id="d" placeholder="TT.MM.JJJJ" maxlength="10" style="width:120px;padding:8px;font-size:15px;background:#2b3038;color:#eee;border:1px solid #444;border-radius:6px">
<input type="text" id="t" placeholder="HH:MM:SS" maxlength="8" style="width:100px;padding:8px;font-size:15px;background:#2b3038;color:#eee;border:1px solid #444;border-radius:6px">
<div class="hint">Leer lassen = aktuelle Zeit. Uhrzeit im 24-Stunden-Format, z. B. 18:30:00.</div>
<div id="sum"></div>
<button id="rnd">Zufalls-Bon würfeln</button><button id="btn">Drucken</button><div id="status"></div>
<div class="hint">Alles ist erfunden (Laden, Adresse, Steuernummer). Auf jedem Bon steht gut sichtbar,
dass es ein Scherz ist.<br>Drucker: __PRINTER__</div></div><script>
const MENU=__MENU__;const $=id=>document.getElementById(id);let n=0;
MENU.forEach(([cat,items])=>{const h=document.createElement("h2");h.textContent=cat;$("menu").appendChild(h);
 items.forEach(([name,p])=>{const id=n++;const d=document.createElement("div");d.className="it";
  const a=document.createElement("span");a.textContent=name;
  const b=document.createElement("span");b.className="pr";b.textContent=(p/100).toFixed(2).replace(".",",")+" €";
  const q=document.createElement("input");q.type="number";q.min=0;q.max=20;q.value=0;q.id="q"+id;q.oninput=sum;
  d.append(a,b,q);$("menu").appendChild(d);});});
const PRICES=MENU.flatMap(([c,i])=>i.map(x=>x[1]));
function qty(){return PRICES.map((_,i)=>Math.max(0,parseInt($("q"+i).value)||0));}
function sum(){const t=qty().reduce((s,q,i)=>s+q*PRICES[i],0);$("sum").textContent="Summe: "+(t/100).toFixed(2).replace(".",",")+" €";}
function dtValue(){
 const d=$("d").value.trim(),t=$("t").value.trim();if(!d&&!t)return "";
 const now=new Date(),p=x=>String(x).padStart(2,"0");
 let Y=now.getFullYear(),M=p(now.getMonth()+1),D=p(now.getDate()),h=p(now.getHours()),m=p(now.getMinutes()),s=p(now.getSeconds());
 if(d){const x=d.match(/^(\d{1,2})[.\-\/](\d{1,2})[.\-\/](\d{4})$/);if(!x)throw "Datum bitte als TT.MM.JJJJ (oder TT-MM-JJJJ)";D=p(x[1]);M=p(x[2]);Y=x[3];}
 if(t){const x=t.match(/^(\d{1,2}):(\d{2})(?::(\d{2}))?$/);if(!x)throw "Uhrzeit bitte als HH:MM:SS (24 Stunden)";h=p(x[1]);m=x[2];s=x[3]||"00";}
 return Y+"-"+M+"-"+D+"T"+h+":"+m+":"+s;}
$("rnd").onclick=()=>{PRICES.forEach((_,i)=>$("q"+i).value=0);const k=2+Math.floor(Math.random()*5);
 for(let j=0;j<k;j++){const i=Math.floor(Math.random()*n);$("q"+i).value=+$("q"+i).value+1+Math.floor(Math.random()*2);}sum();};
$("btn").onclick=async()=>{const st=$("status");st.className="";st.textContent="Sende ...";
 if(!qty().some(q=>q>0)){st.textContent="Bitte erst etwas auswählen.";st.className="err";return;}
 try{const r=await fetch("/scherzbon",{method:"POST",headers:{"Content-Type":"application/json"},
  body:JSON.stringify({qty:qty(),pay:$("pay").value,place:parseInt($("place").value),dt:dtValue()})});
  const j=await r.json();st.textContent=j.msg;st.className=j.ok?"ok":"err";}
 catch(e){st.textContent="Fehler: "+e;st.className="err";}};
sum();
</script></body></html>"""


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def valid_local_request(self, require_origin=False):
        host_header = self.headers.get("Host", "")
        try:
            host = urlsplit("//" + host_header)
            if (host.hostname not in ("localhost", "127.0.0.1") or host.path
                    or host.query or host.fragment or host.username or host.password):
                return False
            if (80 if host.port is None else host.port) != self.server.server_port:
                return False
            origin_header = self.headers.get("Origin")
            if not origin_header:
                return not require_origin
            origin = urlsplit(origin_header)
            return (origin.scheme == "http" and origin.netloc.lower() == host_header.lower()
                    and origin.hostname in ("localhost", "127.0.0.1") and not origin.path
                    and not origin.query and not origin.fragment
                    and not origin.username and not origin.password)
        except ValueError:
            return False

    def reply(self, code, body, ctype):
        data = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if not self.valid_local_request():
            return self.reply(403, "Forbidden", "text/plain")
        if self.path.startswith("/scherzbon"):
            page = PAGE2.replace("__PRINTER__", target()).replace(
                "__MENU__", json.dumps(PRANK_MENU, ensure_ascii=False))
        else:
            page = PAGE.replace("__PRINTER__", target())
        self.reply(200, page, "text/html")

    def do_POST(self):
        if self.path not in ("/print", "/scherzbon"):
            return self.reply(404, "{}", "application/json")
        if not self.valid_local_request(require_origin=True):
            return self.reply(403, '{"ok":false,"msg":"Forbidden"}', "application/json")
        content_type = self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
        if content_type != "application/json":
            return self.reply(415, '{"ok":false,"msg":"Expected application/json"}',
                              "application/json")
        try:
            length = self.headers.get("Content-Length")
            if length is None:
                return self.reply(411, '{"ok":false,"msg":"Content-Length required"}',
                                  "application/json")
            n = int(length)
            if n < 0:
                return self.reply(400, '{"ok":false,"msg":"Invalid Content-Length"}',
                                  "application/json")
            if n > MAX_HTTP_BODY_BYTES:
                return self.reply(413, '{"ok":false,"msg":"Request too large"}',
                                  "application/json")
            body = self.rfile.read(n)
            if len(body) != n:
                return self.reply(400, '{"ok":false,"msg":"Incomplete request"}',
                                  "application/json")
            d = json.loads(body)
            if not isinstance(d, dict):
                raise ValueError("Request must be a JSON object.")
            if self.path == "/scherzbon":
                qty = d.get("qty") or []
                if not isinstance(qty, list) or len(qty) != len(FLAT):
                    raise ValueError("Ungültige Artikelauswahl.")
                if any(type(q) is not int for q in qty):
                    raise ValueError("Ungültige Artikelauswahl.")
                quantities = qty
                if any(q < 0 or q > 20 for q in quantities):
                    raise ValueError("Ungültige Artikelmenge.")
                if not any(quantities):
                    raise ValueError("Bitte zuerst etwas auswählen.")
                pay = d.get("pay", "karte")
                place = d.get("place", -1)
                dt = d.get("dt", "")
                if (pay not in ("karte", "bar") or type(place) is not int
                        or not isinstance(dt, str)):
                    raise ValueError("Ungültige Druckdaten.")
                send(build_prank(quantities, pay, place, dt))
                return self.reply(200, json.dumps({"ok": True, "msg": "Gedruckt."}),
                                  "application/json")
            text = d.get("text", "")
            if not isinstance(text, str) or not text.strip():
                raise ValueError("Bitte zuerst etwas eintragen.")
            title = d.get("title", "")
            kind = d.get("kind", "notiz")
            if not isinstance(title, str) or not isinstance(kind, str) or kind not in KINDS:
                raise ValueError("Ungültige Druckdaten.")
            send(build(kind, title, text,
                       bool(d.get("boxes")), bool(d.get("date"))))
            out = {"ok": True, "msg": "Gedruckt."}
        except ValueError as e:
            out = {"ok": False, "msg": str(e)}
        except OSError as e:
            out = {"ok": False,
                   "msg": f"Drucker {target()} nicht erreichbar ({e})"}
        self.reply(200, json.dumps(out), "application/json")


def main():
    ap = argparse.ArgumentParser(description="Zettel-Drucker")
    ap.add_argument("--printer-ip", default="127.0.0.1")
    ap.add_argument("--printer-port", type=int, default=9100)
    ap.add_argument("--windows-printer", default=None,
                    help="Name eines in Windows installierten Druckers (z. B. USB)")
    ap.add_argument("--list-printers", action="store_true",
                    help="Installierte Windows-Drucker anzeigen und beenden")
    ap.add_argument("--port", type=int, default=8000, help="Port der Webseite")
    ap.add_argument("--box", default="[ ]",
                    help='Zeichen fuer das Abhak-Kaestchen, z. B. "( )" oder "[ ]"')
    ap.add_argument("--cols", type=int, default=42, help="Zeichen pro Zeile")
    a = ap.parse_args()
    if a.list_printers:
        r = subprocess.run(["powershell", "-NoProfile", "-Command",
                            "Get-Printer | Select-Object -ExpandProperty Name"],
                           capture_output=True, text=True)
        print(r.stdout.strip() or r.stderr.strip() or "Keine Drucker gefunden")
        return
    CFG.update(ip=a.printer_ip, port=a.printer_port, cols=a.cols, win=a.windows_printer, box=a.box)
    srv = ThreadingHTTPServer(("127.0.0.1", a.port), Handler)
    print(f"Zettel-Drucker laeuft: http://127.0.0.1:{a.port} (nur lokal erreichbar)")
    print(f"Drucker: {target()}   (Beenden mit Strg+C)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
