#!/usr/bin/env python3
"""
Zettel-Drucker - Oberfläche
---------------------------
Fenster-Programm (kein Browser noetig) fuer Einkaufslisten, To-dos, Notizen
und den Scherzbon-Generator. Nutzt die Druck-Logik aus zettel_drucker.py.

Start:  python zettel_drucker_gui.py
Als exe: exe_bauen.bat
"""
import datetime
import json
import os
import random
import re
import subprocess
import time
import tkinter as tk
from tkinter import ttk

import zettel_drucker as zd

SETTINGS = os.path.join(os.path.expanduser("~"), ".zettel_drucker_gui.json")
DEFAULT_PRINTER = "EPSON TM-T70II Receipt5"
KINDS = [("Einkaufsliste", "einkauf"), ("To-do (zum Abhaken)", "todo"), ("Notiz", "notiz"),
         ("Tabelle", "tabelle")]
TITLES = {"einkauf": "EINKAUF", "todo": "TO-DO", "notiz": "NOTIZ"}
HINT_LISTE = "Inhalt (eine Zeile = ein Eintrag; Zeile mit : am Ende = Überschrift)"
HINT_TABELLE = "Tabelle: eine Zeile = eine Tabellenzeile, Spalten mit ; (Semikolon) oder Tab trennen"
PLACES = ["Filiale: Zufall", "Kicherstadt", "Prankhausen", "Pommesdorf"]


def list_printers():
    """Namen der in Windows installierten Drucker."""
    try:
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        r = subprocess.run(
            ["powershell", "-NoProfile", "-Command",
             "Get-Printer | Select-Object -ExpandProperty Name"],
            capture_output=True, text=True, timeout=20,
            stdin=subprocess.DEVNULL, creationflags=flags)
        return [x.strip() for x in r.stdout.splitlines() if x.strip()]
    except Exception:
        return []


def parse_dt(d, t):
    """Datum (TT.MM.JJJJ) und Uhrzeit (HH:MM[:SS], 24 h) -> 'JJJJ-MM-TTTHH:MM:SS'.
    Leere Felder = aktuelle Zeit; beide leer -> ''."""
    d, t = d.strip(), t.strip()
    if not d and not t:
        return ""
    now = time.localtime()
    y, mo, da = now.tm_year, now.tm_mon, now.tm_mday
    h, mi, s = now.tm_hour, now.tm_min, now.tm_sec
    if d:
        m = re.match(r"^(\d{1,2})[.\-/](\d{1,2})[.\-/](\d{4})$", d)
        if not m:
            raise ValueError("Datum bitte als TT.MM.JJJJ eingeben.")
        da, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
    if t:
        m = re.match(r"^(\d{1,2}):(\d{2})(?::(\d{2}))?$", t)
        if not m:
            raise ValueError("Uhrzeit bitte als HH:MM:SS (24 Stunden) eingeben.")
        h, mi, s = int(m.group(1)), int(m.group(2)), int(m.group(3) or 0)
    try:
        dt = datetime.datetime(y, mo, da, h, mi, s)
    except ValueError:
        raise ValueError("Datum oder Uhrzeit gibt es so nicht.")
    return dt.strftime("%Y-%m-%dT%H:%M:%S")


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Zettel-Drucker")
        self.geometry("580x760")
        self.minsize(540, 620)
        st = self.load()

        # ---------------- Drucker-Leiste
        bar = ttk.LabelFrame(self, text="Drucker", padding=8)
        bar.pack(fill="x", padx=10, pady=(10, 4))
        self.mode = tk.StringVar(value=st.get("mode", "windows"))
        self.printer = tk.StringVar(value=st.get("printer", DEFAULT_PRINTER))
        self.ip = tk.StringVar(value=st.get("ip", "192.168.178.50"))
        self.port = tk.StringVar(value=str(st.get("port", 9100)))
        self.box = tk.StringVar(value=st.get("box", "[ ]"))

        r1 = ttk.Frame(bar)
        r1.pack(fill="x")
        ttk.Radiobutton(r1, text="Windows-Drucker (USB)", variable=self.mode,
                        value="windows").pack(side="left")
        self.pcombo = ttk.Combobox(r1, textvariable=self.printer, width=30)
        self.pcombo.pack(side="left", padx=6)
        ttk.Button(r1, text="Neu laden", command=self.reload_printers).pack(side="left")
        r2 = ttk.Frame(bar)
        r2.pack(fill="x", pady=(6, 0))
        ttk.Radiobutton(r2, text="Netzwerk (IP)", variable=self.mode,
                        value="net").pack(side="left")
        ttk.Entry(r2, textvariable=self.ip, width=16).pack(side="left", padx=6)
        ttk.Label(r2, text="Port").pack(side="left")
        ttk.Entry(r2, textvariable=self.port, width=6).pack(side="left", padx=4)
        ttk.Label(r2, text="   Kästchen").pack(side="left")
        ttk.Combobox(r2, textvariable=self.box, values=["[ ]", "( )"], width=4,
                     state="readonly").pack(side="left", padx=4)
        self.reload_printers()

        # ---------------- Reiter
        nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True, padx=10, pady=4)
        self.build_zettel(nb)
        self.build_tabelle(nb)
        self.build_prank(nb)

        # ---------------- Status
        self.status = ttk.Label(self, text="", padding=(10, 2))
        self.status.pack(fill="x", pady=(0, 6))
        self.protocol("WM_DELETE_WINDOW", self.on_close)

    # ------------------------------------------------------------ Einstellungen
    def load(self):
        try:
            with open(SETTINGS, encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}

    def save(self):
        try:
            with open(SETTINGS, "w", encoding="utf-8") as f:
                json.dump({"mode": self.mode.get(), "printer": self.printer.get(),
                           "ip": self.ip.get(), "port": self.port.get(),
                           "box": self.box.get()}, f)
        except OSError:
            pass

    def on_close(self):
        self.save()
        self.destroy()

    def reload_printers(self):
        names = list_printers()
        self.pcombo["values"] = names
        if names and self.printer.get() not in names:
            pick = [n for n in names if "TM-T70" in n or "EPSON" in n.upper()]
            self.printer.set(pick[0] if pick else names[0])

    # ------------------------------------------------------------ Drucken
    def set_status(self, text, ok=True):
        self.status.config(text=text, foreground="#1a7f37" if ok else "#c62828")

    def apply_cfg(self):
        if self.mode.get() == "windows":
            name = self.printer.get().strip()
            if not name:
                raise ValueError("Bitte einen Drucker auswählen.")
            zd.CFG["win"] = name
        else:
            zd.CFG["win"] = None
            zd.CFG["ip"] = self.ip.get().strip()
            try:
                zd.CFG["port"] = int(self.port.get())
            except ValueError:
                raise ValueError("Der Port muss eine Zahl sein (meist 9100).")
        zd.CFG["cols"] = 42
        zd.CFG["box"] = self.box.get()

    def run(self, make):
        self.set_status("Sende ...")
        self.update_idletasks()
        try:
            self.apply_cfg()
            zd.send(make())
            self.save()
            self.set_status("Gedruckt.")
        except ValueError as e:
            self.set_status(str(e), ok=False)
        except OSError as e:
            self.set_status(f"Drucker nicht erreichbar: {e}", ok=False)
        except Exception as e:
            self.set_status(f"Fehler: {e}", ok=False)

    # ------------------------------------------------------------ Reiter Zettel
    def build_zettel(self, nb):
        f = ttk.Frame(nb, padding=10)
        nb.add(f, text="Zettel")
        ttk.Label(f, text="Art").pack(anchor="w")
        self.kind = tk.StringVar(value=KINDS[0][0])
        kc = ttk.Combobox(f, textvariable=self.kind, values=[k[0] for k in KINDS],
                          state="readonly")
        kc.pack(fill="x")
        kc.bind("<<ComboboxSelected>>", self.kind_changed)
        ttk.Label(f, text="Titel (optional)").pack(anchor="w", pady=(8, 0))
        self.title_var = tk.StringVar()
        ttk.Entry(f, textvariable=self.title_var).pack(fill="x")
        self.hint = ttk.Label(f, text=HINT_LISTE)
        self.hint.pack(anchor="w", pady=(8, 0))
        box = ttk.Frame(f)
        box.pack(fill="both", expand=True)
        sb = ttk.Scrollbar(box)
        sb.pack(side="right", fill="y")
        self.text = tk.Text(box, height=12, font=("Consolas", 11), yscrollcommand=sb.set,
                            undo=True)
        self.text.pack(side="left", fill="both", expand=True)
        sb.config(command=self.text.yview)
        opts = ttk.Frame(f)
        opts.pack(fill="x", pady=6)
        self.boxes = tk.BooleanVar(value=True)
        self.date = tk.BooleanVar(value=True)
        self.cb_boxes = ttk.Checkbutton(opts, text="Kästchen zum Abhaken", variable=self.boxes)
        self.cb_boxes.pack(side="left")
        ttk.Checkbutton(opts, text="Datum drucken", variable=self.date).pack(side="left", padx=14)
        ttk.Button(f, text="Drucken", command=self.print_zettel).pack(fill="x", ipady=6)

    def kind_changed(self, _e=None):
        k = dict(KINDS)[self.kind.get()]
        self.boxes.set(k != "notiz")
        table = k == "tabelle"
        self.cb_boxes.config(text="Erste Zeile = Kopfzeile" if table else "Kästchen zum Abhaken")
        self.hint.config(text=HINT_TABELLE if table else HINT_LISTE)

    def print_zettel(self):
        def make():
            kind = dict(KINDS)[self.kind.get()]
            text = self.text.get("1.0", "end").strip("\n")
            if not text.strip():
                raise ValueError("Bitte zuerst etwas eintragen.")
            return zd.build(kind, self.title_var.get(), text, self.boxes.get(), self.date.get())
        self.run(make)

    # ------------------------------------------------------------ Reiter Tabelle
    TABLE_EXAMPLE = ("Artikel;Menge;Preis\n\u00c4pfel 1 kg;2;3,98\nMilch;6;5,94\n"
                     "Brot;1;2,49\nK\u00e4sekuchen;1;12,90")

    def build_tabelle(self, nb):
        f = ttk.Frame(nb, padding=10)
        nb.add(f, text="Tabelle")
        ttk.Label(f, text="Titel (optional)").pack(anchor="w")
        self.tab_title = tk.StringVar()
        ttk.Entry(f, textvariable=self.tab_title).pack(fill="x")
        ttk.Label(f, text="Inhalt: eine Zeile pro Tabellenzeile, Spalten getrennt mit Tab "
                  "(z. B. aus Excel einfügen), ; oder |").pack(anchor="w", pady=(8, 0))
        box = ttk.Frame(f)
        box.pack(fill="both", expand=True)
        sb = ttk.Scrollbar(box)
        sb.pack(side="right", fill="y")
        self.tab_text = tk.Text(box, height=12, font=("Consolas", 11), wrap="none",
                                yscrollcommand=sb.set, undo=True)
        self.tab_text.pack(side="left", fill="both", expand=True)
        sb.config(command=self.tab_text.yview)

        opts = ttk.Frame(f)
        opts.pack(fill="x", pady=(6, 0))
        self.tab_head = tk.BooleanVar(value=True)
        self.tab_border = tk.BooleanVar(value=True)
        self.tab_row_lines = tk.BooleanVar(value=False)
        self.tab_sum = tk.BooleanVar(value=False)
        self.tab_date = tk.BooleanVar(value=True)
        ttk.Checkbutton(opts, text="Erste Zeile = Kopfzeile", variable=self.tab_head).pack(side="left")
        ttk.Checkbutton(opts, text="Linien", variable=self.tab_border).pack(side="left", padx=10)
        ttk.Checkbutton(opts, text="Linien zwischen Zeilen", variable=self.tab_row_lines).pack(side="left", padx=10)
        ttk.Checkbutton(opts, text="Summe (letzte Spalte)", variable=self.tab_sum).pack(side="left")
        ttk.Checkbutton(opts, text="Datum", variable=self.tab_date).pack(side="left", padx=10)
        row = ttk.Frame(f)
        row.pack(fill="x", pady=6)
        ttk.Label(row, text="Trennzeichen").pack(side="left")
        self.tab_delim = tk.StringVar(value="Automatisch")
        ttk.Combobox(row, textvariable=self.tab_delim, state="readonly", width=14,
                     values=["Automatisch", "Tab", "Semikolon ;", "Strich |"]).pack(side="left", padx=6)
        ttk.Button(row, text="Beispiel einfügen", command=self.table_example).pack(side="left")
        self.tab_small = tk.BooleanVar(value=False)
        ttk.Checkbutton(row, text="Kleine Schrift (mehr Platz)", variable=self.tab_small).pack(side="left", padx=10)
        ttk.Button(f, text="Drucken", command=self.print_tabelle).pack(fill="x", ipady=6)

    def table_example(self):
        self.tab_text.delete("1.0", "end")
        self.tab_text.insert("1.0", self.TABLE_EXAMPLE)
        self.tab_title.set("Einkauf")

    def print_tabelle(self):
        def make():
            delim = {"Automatisch": "auto", "Tab": "\t", "Semikolon ;": ";",
                     "Strich |": "|"}[self.tab_delim.get()]
            rows = zd.parse_table(self.tab_text.get("1.0", "end"), delim)
            return zd.build_table(self.tab_title.get(), rows, self.tab_head.get(),
                                  self.tab_border.get(), self.tab_sum.get(), self.tab_date.get(),
                                  self.tab_small.get(), self.tab_row_lines.get())
        self.run(make)

    # ------------------------------------------------------------ Reiter Scherzbon
    def build_prank(self, nb):
        f = ttk.Frame(nb, padding=10)
        nb.add(f, text="Scherzbon")
        ttk.Label(f, text="McDummy's - alles erfunden, auf dem Bon steht, dass es ein Scherz ist."
                  ).pack(anchor="w")

        wrap = ttk.Frame(f)
        wrap.pack(fill="both", expand=True, pady=4)
        canvas = tk.Canvas(wrap, highlightthickness=0)
        sb = ttk.Scrollbar(wrap, orient="vertical", command=canvas.yview)
        inner = ttk.Frame(canvas)
        inner.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=inner, anchor="nw")
        canvas.configure(yscrollcommand=sb.set)
        canvas.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        canvas.bind("<Enter>", lambda e: canvas.bind_all(
            "<MouseWheel>", lambda ev: canvas.yview_scroll(int(-ev.delta / 120), "units")))
        canvas.bind("<Leave>", lambda e: canvas.unbind_all("<MouseWheel>"))

        self.qty = []
        r = 0
        for cat, items in zd.PRANK_MENU:
            ttk.Label(inner, text=cat, font=("Segoe UI", 10, "bold")).grid(
                row=r, column=0, columnspan=3, sticky="w", pady=(8, 2))
            r += 1
            for name, price in items:
                var = tk.StringVar(value="0")
                var.trace_add("write", lambda *a: self.update_sum())
                self.qty.append(var)
                ttk.Label(inner, text=name, width=30).grid(row=r, column=0, sticky="w")
                ttk.Label(inner, text=zd.eur(price) + " €", width=9, anchor="e").grid(
                    row=r, column=1, padx=8)
                ttk.Spinbox(inner, from_=0, to=20, width=4, textvariable=var).grid(
                    row=r, column=2)
                r += 1

        opt = ttk.LabelFrame(f, text="Zahlung, Filiale, Datum & Uhrzeit (24 h)", padding=8)
        opt.pack(fill="x", pady=4)
        row1 = ttk.Frame(opt)
        row1.pack(fill="x")
        self.pay = tk.StringVar(value="Kartenzahlung")
        ttk.Combobox(row1, textvariable=self.pay, values=["Kartenzahlung", "Barzahlung"],
                     state="readonly", width=14).pack(side="left")
        self.place = tk.StringVar(value=PLACES[0])
        ttk.Combobox(row1, textvariable=self.place, values=PLACES, state="readonly",
                     width=16).pack(side="left", padx=8)
        row2 = ttk.Frame(opt)
        row2.pack(fill="x", pady=(6, 0))
        self.d = tk.StringVar()
        self.t = tk.StringVar()
        ttk.Label(row2, text="Datum").pack(side="left")
        ttk.Entry(row2, textvariable=self.d, width=12).pack(side="left", padx=4)
        ttk.Label(row2, text="Uhrzeit").pack(side="left", padx=(8, 0))
        ttk.Entry(row2, textvariable=self.t, width=10).pack(side="left", padx=4)
        ttk.Button(row2, text="Jetzt", width=6, command=self.fill_now).pack(side="left", padx=4)
        ttk.Label(opt, text="TT.MM.JJJJ und HH:MM:SS - leer lassen = aktuelle Zeit",
                  foreground="#666").pack(anchor="w")

        self.sum_label = ttk.Label(f, text="Summe: 0,00 €", font=("Segoe UI", 11, "bold"))
        self.sum_label.pack(anchor="w", pady=2)
        btns = ttk.Frame(f)
        btns.pack(fill="x")
        ttk.Button(btns, text="Zufalls-Bon würfeln", command=self.randomize).pack(
            side="left", expand=True, fill="x", ipady=5, padx=(0, 4))
        ttk.Button(btns, text="Drucken", command=self.print_prank).pack(
            side="left", expand=True, fill="x", ipady=5)

    def qtys(self):
        out = []
        for v in self.qty:
            try:
                out.append(max(0, min(20, int(v.get()))))
            except ValueError:
                out.append(0)
        return out

    def update_sum(self):
        total = sum(q * p for q, (_, p) in zip(self.qtys(), zd.FLAT))
        self.sum_label.config(text=f"Summe: {zd.eur(total)} €")

    def fill_now(self):
        now = datetime.datetime.now()
        self.d.set(now.strftime("%d.%m.%Y"))
        self.t.set(now.strftime("%H:%M:%S"))

    def randomize(self):
        for v in self.qty:
            v.set("0")
        for _ in range(random.randint(2, 6)):
            v = random.choice(self.qty)
            v.set(str(int(v.get()) + random.randint(1, 2)))

    def print_prank(self):
        def make():
            qty = self.qtys()
            if not any(qty):
                raise ValueError("Bitte erst etwas auswählen.")
            dt = parse_dt(self.d.get(), self.t.get())
            place = PLACES.index(self.place.get()) - 1
            pay = "bar" if self.pay.get() == "Barzahlung" else "karte"
            return zd.build_prank(qty, pay, place, dt)
        self.run(make)


if __name__ == "__main__":
    App().mainloop()
