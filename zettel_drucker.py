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

Oeffnen:  http://localhost:8000   (von anderen PCs/Handy: http://<PC-IP>:8000)
"""
import argparse
import json
import os
import random
import socket
import subprocess
import textwrap
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

CFG = {"ip": "127.0.0.1", "port": 9100, "cols": 42, "win": None, "box": "[ ]"}
ESC, GS = b"\x1b", b"\x1d"
KINDS = {"einkauf": "EINKAUF", "todo": "TO-DO", "notiz": "NOTIZ"}


def enc(s):
    return s.encode("cp858", errors="replace")


def wrap(text, cols, first="", rest=""):
    lines = textwrap.wrap(text, width=cols, initial_indent=first,
                          subsequent_indent=rest, break_long_words=True)
    return lines or [first.rstrip()]


def render_table(rows, cols):
    """Formatiert durch | getrennte Zeilen als druckbare Tabelle."""
    if not rows:
        return b""
    count = max(len(row) for row in rows)
    if count < 2:
        raise ValueError("Eine Tabelle braucht mindestens zwei Spalten.")
    cells = [row + [""] * (count - len(row)) for row in rows]
    widths = [max(4, min(cols, max(len(row[i]) for row in cells))) for i in range(count)]
    while sum(widths) + 3 * (count - 1) > cols:
        candidates = [i for i, width in enumerate(widths) if width > 4]
        if not candidates:
            raise ValueError(f"Zu viele Tabellenspalten für {cols} Zeichen.")
        widest = max(candidates, key=lambda i: widths[i])
        widths[widest] -= 1

    out = bytearray()
    border = "-+-".join("-" * width for width in widths)
    for row_index, row in enumerate(cells):
        wrapped = [textwrap.wrap(value, width=width, break_long_words=True,
                                 break_on_hyphens=False) or [""]
                   for value, width in zip(row, widths)]
        for line_index in range(max(map(len, wrapped))):
            parts = [(wrapped[i][line_index] if line_index < len(wrapped[i]) else "")
                     .ljust(widths[i]) for i in range(count)]
            if row_index == 0:
                out += ESC + b"E\x01" + ESC + b"-\x01"
            out += enc(" | ".join(parts).rstrip() + "\n")
            if row_index == 0:
                out += ESC + b"E\x00" + ESC + b"-\x00"
        if row_index == 0:
            out += enc(border + "\n")
    return bytes(out)


def build(kind, title, text, boxes, with_date):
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

    lines = text.splitlines()
    table_rows = [line.split("|") for line in lines if line.strip()]
    is_table = len(table_rows) >= 2 and any("|" in line for line in lines)
    if is_table:
        b += render_table(table_rows, cols)
    else:
        for raw in lines:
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


def build_prank(qty, pay, place_idx, dt=""):
    cols = CFG["cols"]
    now = time.localtime()
    if dt:
        try:
            dt = dt.replace("T", " ")
            now = time.strptime(dt, "%Y-%m-%d %H:%M:%S" if len(dt) > 16 else "%Y-%m-%d %H:%M")
        except ValueError:
            pass
    order = random.randint(1, 999)
    place = PLACES[place_idx] if 0 <= place_idx < len(PLACES) else random.choice(PLACES)
    b = bytearray(ESC + b"@" + ESC + b"R\x00" + ESC + b"t\x13")

    b += ESC + b"a\x01" + GS + b"!\x33" + enc(f"{order}\n") + GS + b"!\x00"
    b += ESC + b"E\x01" + enc("McDummy's\n") + ESC + b"E\x00"
    for line in ("Burger-Prank GmbH", place[0], place[1], place[2]):
        b += enc(line + "\n")
    b += b"\n" + GS + b"!\x11" + ESC + b"E\x01" + enc("SCHERZ-QUITTUNG\n") + GS + b"!\x00" + ESC + b"E\x00"
    b += enc("-" * cols + "\n") + ESC + b"a\x00"

    b += enc(row(f"#ORD {order} -KS. {random.randint(1, 9)}",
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
<option value="todo">To-do (zum Abhaken)</option><option value="notiz">Notiz</option></select>
<label for="title">Titel (optional)</label>
<input type="text" id="title" placeholder="EINKAUF">
<label for="text">Inhalt</label>
<textarea id="text" placeholder="Obst:&#10;Äpfel&#10;Bananen&#10;&#10;Getränke:&#10;Milch&#10;Mineralwasser"></textarea>
<div class="row"><label><input type="checkbox" id="boxes" checked> Kästchen [ ]</label>
<label><input type="checkbox" id="date" checked> Datum</label></div>
<button id="btn">Drucken</button><div id="status"></div>
<div class="hint"><a href="/scherzbon" style="color:#8ab4f8">Scherzbon-Generator &rarr;</a></div>
<div class="hint">Eine Zeile = ein Eintrag. Zeilen mit <b>:</b> am Ende oder mit <b>#</b> am
Anfang sind Überschriften. Leere Zeile = Abstand.<br>Drucker: __PRINTER__</div>
</div><script>
const K={einkauf:["EINKAUF",true],todo:["TO-DO",true],notiz:["NOTIZ",false]};
const $=id=>document.getElementById(id);
$("kind").onchange=()=>{$("boxes").checked=K[$("kind").value][1];$("title").placeholder=K[$("kind").value][0];};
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

    def reply(self, code, body, ctype):
        data = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path.startswith("/scherzbon"):
            page = PAGE2.replace("__PRINTER__", target()).replace(
                "__MENU__", json.dumps(PRANK_MENU, ensure_ascii=False))
        else:
            page = PAGE.replace("__PRINTER__", target())
        self.reply(200, page, "text/html")

    def do_POST(self):
        if self.path not in ("/print", "/scherzbon"):
            return self.reply(404, "{}", "application/json")
        try:
            n = int(self.headers.get("Content-Length") or 0)
            d = json.loads(self.rfile.read(n) or b"{}")
            if self.path == "/scherzbon":
                qty = d.get("qty") or []
                if not any(int(q or 0) > 0 for q in qty):
                    raise ValueError("Bitte zuerst etwas auswählen.")
                send(build_prank(qty, d.get("pay", "karte"), int(d.get("place", -1)), d.get("dt", "")))
                return self.reply(200, json.dumps({"ok": True, "msg": "Gedruckt."}),
                                  "application/json")
            if not str(d.get("text", "")).strip():
                raise ValueError("Bitte zuerst etwas eintragen.")
            send(build(d.get("kind", "notiz"), d.get("title", ""), d.get("text", ""),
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
    srv = ThreadingHTTPServer(("0.0.0.0", a.port), Handler)
    print(f"Zettel-Drucker laeuft: http://localhost:{a.port}")
    print(f"Drucker: {target()}   (Beenden mit Strg+C)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
