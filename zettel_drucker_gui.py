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
TEXT_EN = {
    "Zettel-Drucker": "Note Printer",
    "Sprache": "Language",
    "Drucker": "Printer",
    "Port": "Port",
    "Windows-Drucker (USB)": "Windows printer (USB)",
    "Neu laden": "Refresh",
    "Netzwerk (IP)": "Network (IP)",
    "   Kästchen": "   Checkboxes",
    "Kästchen": "Checkbox",
    "Art": "Type",
    "Einkaufsliste": "Shopping list",
    "To-do (zum Abhaken)": "To-do (checklist)",
    "Notiz": "Note",
    "Tabelle": "Table",
    "Titel (optional)": "Title (optional)",
    "Inhalt (eine Zeile = ein Eintrag; Zeile mit : am Ende = Überschrift)":
        "Content (one item per line; end a line with : to make it a heading)",
    "Kästchen zum Abhaken": "Checkboxes",
    "Datum drucken": "Print date",
    "Drucken": "Print",
    "Zettel": "Note",
    "Erste Zeile = Kopfzeile": "First row is header",
    "Tabelle: eine Zeile = eine Tabellenzeile, Spalten mit ; (Semikolon) oder Tab trennen":
        "Table: one row per line; separate columns with ; (semicolon) or Tab",
    "Inhalt: eine Zeile pro Tabellenzeile, Spalten getrennt mit Tab "
    "(z. B. aus Excel einfügen), ; oder |":
        "Content: one row per line; separate columns with Tab (e.g. paste from Excel), ; or |",
    "Linien": "Borders",
    "Linien zwischen Zeilen": "Lines between rows",
    "Summe (letzte Spalte)": "Sum (last column)",
    "Datum": "Date",
    "Trennzeichen": "Delimiter",
    "Automatisch": "Automatic",
    "Semikolon ;": "Semicolon ;",
    "Strich |": "Pipe |",
    "Beispiel einfügen": "Insert example",
    "Kleine Schrift (mehr Platz)": "Small font (more space)",
    "Scherzbon": "Prank receipt",
    "Burger": "Burgers",
    "Beilagen": "Sides",
    "Getränke": "Drinks",
    "Desserts": "Desserts",
    "Extras (Quatsch)": "Silly extras",
    "Big Mäc": "Big Mac-ish",
    "Doppel-Cheesy": "Double Cheesy",
    "Hamburger-Kumpel": "Burger Buddy",
    "McHühnchen Crispy": "McChicken Crispy",
    "Fischmäc": "Fish Mac",
    "Veggie-Wunder": "Veggie Wonder",
    "Pommes Klein": "Small Fries",
    "Pommes Groß": "Large Fries",
    "Hühner-Happen 6er": "6 Chicken Bites",
    "Salat des Grauens": "Salad of Doom",
    "Cola-Ähnliches 0,4l": "Cola-like Drink 0.4l",
    "Orangenbrause 0,4l": "Orange Soda 0.4l",
    "Wasser (still, traurig)": "Water (still, sadly)",
    "Kaffee schwarz wie Montag": "Coffee, black as Monday",
    "Milchshake Erdbeere": "Strawberry Milkshake",
    "Sunday-Eis Schoko": "Chocolate Sundae",
    "Apfeltasche warm": "Warm Apple Turnover",
    "Eisbecher Chaos": "Chaos Sundae",
    "Gutschein: 1 Umarmung": "Voucher: 1 Hug",
    "Aufpreis: Ihr Gesicht": "Surcharge: Your Face",
    "Extra Gurke (heimlich)": "Extra Pickle (secretly)",
    "Servicegebühr Kaltes Lächeln": "Service Fee: Cold Smile",
    "Ein Liter Soße": "One Litre of Sauce",
    "McDummy's - alles erfunden, auf dem Bon steht, dass es ein Scherz ist.":
        "McDummy's - entirely fictional; the receipt is marked as a joke.",
    "Zahlung, Filiale, Datum & Uhrzeit (24 h)": "Payment, location, date & time (24-hour)",
    "Kartenzahlung": "Card",
    "Barzahlung": "Cash",
    "Filiale: Zufall": "Location: random",
    "Datum": "Date",
    "Uhrzeit": "Time",
    "Jetzt": "Now",
    "TT.MM.JJJJ und HH:MM:SS - leer lassen = aktuelle Zeit":
        "DD.MM.YYYY and HH:MM:SS - leave blank for current time",
    "Summe: {amount} €": "Total: {amount} €",
    "Geschätzte Länge: ca. {length} cm": "Estimated receipt length: approx. {length} cm",
    "Geschätzte Länge: —": "Estimated receipt length: —",
    "Zufalls-Bon würfeln": "Generate random receipt",
    "Sende ...": "Sending ...",
    "Gedruckt.": "Printed.",
    "Bitte einen Drucker auswählen.": "Please select a printer.",
    "Der Port muss eine Zahl sein (meist 9100).": "The port must be a number (usually 9100).",
    "Bitte zuerst etwas eintragen.": "Please enter some content first.",
    "Bitte erst etwas auswählen.": "Please select at least one item.",
    "Datum bitte als TT.MM.JJJJ eingeben.": "Enter the date as DD.MM.YYYY.",
    "Uhrzeit bitte als HH:MM:SS (24 Stunden) eingeben.": "Enter the time as HH:MM:SS (24-hour).",
    "Datum oder Uhrzeit gibt es so nicht.": "That date or time is not valid.",
    "Bitte zuerst eine Tabelle eintragen.": "Please enter a table first.",
    "Bitte die Spalten mit ; (Semikolon), | oder Tab trennen.":
        "Separate columns with ; (semicolon), |, or Tab.",
    "Zu viele Spalten fuer den Bon.": "Too many columns for the receipt.",
    "Für die Summenzeile muss die letzte Spalte Zahlen enthalten.":
        "The last column must contain numbers to calculate a total.",
    "Zu viele Spalten für die Papierbreite.": "Too many columns for the paper width.",
    "Tabelle überschreitet die zulässige Größe.": "Table exceeds the allowed size.",
}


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


def parse_dt(d, t, language="de"):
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
            raise ValueError("Enter the date as DD.MM.YYYY." if language == "en"
                             else "Datum bitte als TT.MM.JJJJ eingeben.")
        da, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
    if t:
        m = re.match(r"^(\d{1,2}):(\d{2})(?::(\d{2}))?$", t)
        if not m:
            raise ValueError("Enter the time as HH:MM:SS (24-hour)." if language == "en"
                             else "Uhrzeit bitte als HH:MM:SS (24 Stunden) eingeben.")
        h, mi, s = int(m.group(1)), int(m.group(2)), int(m.group(3) or 0)
    try:
        dt = datetime.datetime(y, mo, da, h, mi, s)
    except ValueError:
        raise ValueError("That date or time is not valid." if language == "en"
                         else "Datum oder Uhrzeit gibt es so nicht.")
    return dt.strftime("%Y-%m-%dT%H:%M:%S")


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Zettel-Drucker")
        self.geometry("580x760")
        self.minsize(540, 620)
        st = self.load()
        language = st.get("language", "de")
        self.language = tk.StringVar(value=language if language in ("de", "en") else "de")
        self.localized_widgets = []

        language_bar = ttk.Frame(self)
        language_bar.pack(fill="x", padx=10, pady=(8, 0))
        self.localize(ttk.Label(language_bar, text="Sprache"), "Sprache").pack(side="right", padx=(0, 6))
        ttk.Radiobutton(language_bar, text="DE", value="de", variable=self.language,
                        command=self.apply_language).pack(side="right")
        ttk.Radiobutton(language_bar, text="EN", value="en", variable=self.language,
                        command=self.apply_language).pack(side="right")

        # ---------------- Drucker-Leiste
        bar = self.localize(ttk.LabelFrame(self, text="Drucker", padding=8), "Drucker")
        bar.pack(fill="x", padx=10, pady=(4, 4))
        self.mode = tk.StringVar(value=st.get("mode", "windows"))
        self.printer = tk.StringVar(value=st.get("printer", DEFAULT_PRINTER))
        self.ip = tk.StringVar(value=st.get("ip", "192.168.178.50"))
        self.port = tk.StringVar(value=str(st.get("port", 9100)))
        self.box = tk.StringVar(value=st.get("box", "[ ]"))
        self.box.trace_add("write", lambda *_: self.update_estimate())

        r1 = ttk.Frame(bar)
        r1.pack(fill="x")
        self.localize(ttk.Radiobutton(r1, text="Windows-Drucker (USB)", variable=self.mode,
                                      value="windows"), "Windows-Drucker (USB)").pack(side="left")
        self.pcombo = ttk.Combobox(r1, textvariable=self.printer, width=30)
        self.pcombo.pack(side="left", padx=6)
        self.localize(ttk.Button(r1, text="Neu laden", command=self.reload_printers),
                      "Neu laden").pack(side="left")
        r2 = ttk.Frame(bar)
        r2.pack(fill="x", pady=(6, 0))
        self.localize(ttk.Radiobutton(r2, text="Netzwerk (IP)", variable=self.mode,
                                      value="net"), "Netzwerk (IP)").pack(side="left")
        ttk.Entry(r2, textvariable=self.ip, width=16).pack(side="left", padx=6)
        self.localize(ttk.Label(r2, text="Port"), "Port").pack(side="left")
        ttk.Entry(r2, textvariable=self.port, width=6).pack(side="left", padx=4)
        self.localize(ttk.Label(r2, text="   Kästchen"), "   Kästchen").pack(side="left")
        ttk.Combobox(r2, textvariable=self.box, values=["[ ]", "( )"], width=4,
                     state="readonly").pack(side="left", padx=4)
        self.reload_printers()

        # ---------------- Reiter
        nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True, padx=10, pady=4)
        self.notebook = nb
        nb.bind("<<NotebookTabChanged>>", lambda _e: self.update_estimate())
        self.build_zettel(nb)
        self.build_tabelle(nb)
        self.build_prank(nb)

        # ---------------- Status
        self.estimate_label = ttk.Label(self, text="", padding=(10, 2))
        self.estimate_label.pack(fill="x")
        self.status = ttk.Label(self, text="", padding=(10, 2))
        self.status.pack(fill="x", pady=(0, 6))
        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self.apply_language()

    def tr(self, text):
        return TEXT_EN.get(text, text) if self.language.get() == "en" else text

    def localize(self, widget, text):
        self.localized_widgets.append((widget, text))
        widget.configure(text=self.tr(text))
        return widget

    def apply_language(self):
        self.title(self.tr("Zettel-Drucker"))
        for widget, text in self.localized_widgets:
            widget.configure(text=self.tr(text))
        if hasattr(self, "kind_combo"):
            kind_id = self.current_kind()
            self.kind_combo["values"] = [self.tr(label) for label, _ in KINDS]
            self.kind.set(self.tr(dict((code, label) for label, code in KINDS)[kind_id]))
            self.update_kind_labels(kind_id)
        if hasattr(self, "notebook"):
            for frame, title in ((self.zettel_frame, "Zettel"),
                                 (self.table_frame, "Tabelle"),
                                 (self.prank_frame, "Scherzbon")):
                self.notebook.tab(frame, text=self.tr(title))
        if hasattr(self, "tab_delim_combo"):
            options = ["Automatisch", "Tab", "Semikolon ;", "Strich |"]
            selected = self.tab_delim_combo.current()
            self.tab_delim_combo["values"] = [self.tr(option) for option in options]
            self.tab_delim_combo.current(selected)
        if hasattr(self, "pay_combo"):
            selected = self.pay_combo.current()
            options = ["Kartenzahlung", "Barzahlung"]
            self.pay_combo["values"] = [self.tr(option) for option in options]
            self.pay_combo.current(selected)
        if hasattr(self, "place_combo"):
            selected = self.place_combo.current()
            options = [self.tr(place) for place in PLACES]
            self.place_combo["values"] = options
            self.place_combo.current(selected)
        if hasattr(self, "date_hint"):
            self.date_hint.configure(
                text=self.tr("TT.MM.JJJJ und HH:MM:SS - leer lassen = aktuelle Zeit"))
        if hasattr(self, "sum_label"):
            self.update_sum()
        if hasattr(self, "estimate_label"):
            self.update_estimate()
        self.save()

    def current_kind(self):
        selected = self.kind.get()
        for label, code in KINDS:
            if selected in (label, TEXT_EN.get(label, label)):
                return code
        raise ValueError(f"Unknown list type: {selected}")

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
                           "box": self.box.get(), "language": self.language.get()}, f)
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
        self.status.config(text=self.tr(text), foreground="#1a7f37" if ok else "#c62828")

    def apply_cfg(self):
        if self.mode.get() == "windows":
            name = self.printer.get().strip()
            if not name:
                raise ValueError(self.tr("Bitte einen Drucker auswählen."))
            zd.CFG["win"] = name
        else:
            zd.CFG["win"] = None
            zd.CFG["ip"] = self.ip.get().strip()
            try:
                zd.CFG["port"] = int(self.port.get())
            except ValueError:
                raise ValueError(self.tr("Der Port muss eine Zahl sein (meist 9100)."))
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
            prefix = "Printer unreachable: " if self.language.get() == "en" else "Drucker nicht erreichbar: "
            self.set_status(f"{prefix}{e}", ok=False)
        except Exception as e:
            prefix = "Error: " if self.language.get() == "en" else "Fehler: "
            self.set_status(f"{prefix}{e}", ok=False)

    # ------------------------------------------------------------ Reiter Zettel
    def build_zettel(self, nb):
        f = ttk.Frame(nb, padding=10)
        self.zettel_frame = f
        nb.add(f, text="Zettel")
        self.localize(ttk.Label(f, text="Art"), "Art").pack(anchor="w")
        self.kind = tk.StringVar(value=self.tr(KINDS[0][0]))
        kc = ttk.Combobox(f, textvariable=self.kind, values=[self.tr(k[0]) for k in KINDS],
                          state="readonly")
        self.kind_combo = kc
        kc.pack(fill="x")
        kc.bind("<<ComboboxSelected>>", self.kind_changed)
        self.localize(ttk.Label(f, text="Titel (optional)"), "Titel (optional)").pack(
            anchor="w", pady=(8, 0))
        self.title_var = tk.StringVar()
        self.title_var.trace_add("write", lambda *_: self.update_estimate())
        ttk.Entry(f, textvariable=self.title_var).pack(fill="x")
        self.hint = self.localize(ttk.Label(f, text=HINT_LISTE), HINT_LISTE)
        self.hint.pack(anchor="w", pady=(8, 0))
        box = ttk.Frame(f)
        box.pack(fill="both", expand=True)
        sb = ttk.Scrollbar(box)
        sb.pack(side="right", fill="y")
        self.text = tk.Text(box, height=12, font=("Consolas", 11), yscrollcommand=sb.set,
                            undo=True)
        self.text.pack(side="left", fill="both", expand=True)
        self.text.bind("<<Modified>>", self.text_changed)
        self.text.edit_modified(False)
        sb.config(command=self.text.yview)
        opts = ttk.Frame(f)
        opts.pack(fill="x", pady=6)
        self.boxes = tk.BooleanVar(value=True)
        self.date = tk.BooleanVar(value=True)
        self.boxes.trace_add("write", lambda *_: self.update_estimate())
        self.date.trace_add("write", lambda *_: self.update_estimate())
        self.cb_boxes = self.localize(
            ttk.Checkbutton(opts, text="Kästchen zum Abhaken", variable=self.boxes),
            "Kästchen zum Abhaken")
        self.cb_boxes.pack(side="left")
        self.localize(ttk.Checkbutton(opts, text="Datum drucken", variable=self.date),
                      "Datum drucken").pack(side="left", padx=14)
        self.localize(ttk.Button(f, text="Drucken", command=self.print_zettel),
                      "Drucken").pack(fill="x", ipady=6)

    def kind_changed(self, _e=None):
        k = self.current_kind()
        self.boxes.set(k != "notiz")
        self.update_kind_labels(k)
        self.update_estimate()

    def update_kind_labels(self, k=None):
        k = k or self.current_kind()
        table = k == "tabelle"
        self.cb_boxes.config(text=self.tr("Erste Zeile = Kopfzeile" if table
                                          else "Kästchen zum Abhaken"))
        self.hint.config(text=self.tr(HINT_TABELLE if table else HINT_LISTE))

    def print_zettel(self):
        def make():
            kind = self.current_kind()
            text = self.text.get("1.0", "end").strip("\n")
            if not text.strip():
                raise ValueError(self.tr("Bitte zuerst etwas eintragen."))
            return zd.build(kind, self.title_var.get(), text, self.boxes.get(), self.date.get())
        self.run(make)

    # ------------------------------------------------------------ Reiter Tabelle
    TABLE_EXAMPLE = ("Artikel;Menge;Preis\n\u00c4pfel 1 kg;2;3,98\nMilch;6;5,94\n"
                     "Brot;1;2,49\nK\u00e4sekuchen;1;12,90")
    TABLE_EXAMPLE_EN = ("Item;Quantity;Price\nApples 1 kg;2;3.98\nMilk;6;5.94\n"
                        "Bread;1;2.49\nCheesecake;1;12.90")

    def build_tabelle(self, nb):
        f = ttk.Frame(nb, padding=10)
        self.table_frame = f
        nb.add(f, text="Tabelle")
        self.localize(ttk.Label(f, text="Titel (optional)"), "Titel (optional)").pack(anchor="w")
        self.tab_title = tk.StringVar()
        self.tab_title.trace_add("write", lambda *_: self.update_estimate())
        ttk.Entry(f, textvariable=self.tab_title).pack(fill="x")
        self.localize(ttk.Label(f, text="Inhalt: eine Zeile pro Tabellenzeile, Spalten getrennt "
                                        "mit Tab (z. B. aus Excel einfügen), ; oder |"),
                      "Inhalt: eine Zeile pro Tabellenzeile, Spalten getrennt mit Tab "
                      "(z. B. aus Excel einfügen), ; oder |").pack(anchor="w", pady=(8, 0))
        box = ttk.Frame(f)
        box.pack(fill="both", expand=True)
        sb = ttk.Scrollbar(box)
        sb.pack(side="right", fill="y")
        self.tab_text = tk.Text(box, height=12, font=("Consolas", 11), wrap="none",
                                yscrollcommand=sb.set, undo=True)
        self.tab_text.pack(side="left", fill="both", expand=True)
        self.tab_text.bind("<<Modified>>", self.text_changed)
        self.tab_text.edit_modified(False)
        sb.config(command=self.tab_text.yview)

        opts = ttk.Frame(f)
        opts.pack(fill="x", pady=(6, 0))
        opts_primary = ttk.Frame(opts)
        opts_primary.pack(fill="x")
        opts_secondary = ttk.Frame(opts)
        opts_secondary.pack(fill="x")
        self.tab_head = tk.BooleanVar(value=True)
        self.tab_border = tk.BooleanVar(value=True)
        self.tab_row_lines = tk.BooleanVar(value=False)
        self.tab_sum = tk.BooleanVar(value=False)
        self.tab_date = tk.BooleanVar(value=True)
        for option in (self.tab_head, self.tab_border, self.tab_row_lines,
                       self.tab_sum, self.tab_date):
            option.trace_add("write", lambda *_: self.update_estimate())
        self.localize(ttk.Checkbutton(
            opts_primary, text="Erste Zeile = Kopfzeile", variable=self.tab_head),
                      "Erste Zeile = Kopfzeile").pack(side="left")
        self.localize(ttk.Checkbutton(opts_primary, text="Linien", variable=self.tab_border),
                      "Linien").pack(side="left", padx=10)
        self.localize(ttk.Checkbutton(
            opts_primary, text="Linien zwischen Zeilen", variable=self.tab_row_lines),
                      "Linien zwischen Zeilen").pack(side="left", padx=10)
        self.localize(ttk.Checkbutton(
            opts_secondary, text="Summe (letzte Spalte)", variable=self.tab_sum),
                      "Summe (letzte Spalte)").pack(side="left")
        self.cb_tab_date = self.localize(
            ttk.Checkbutton(opts_secondary, text="Datum", variable=self.tab_date),
            "Datum")
        self.cb_tab_date.pack(side="left", padx=10)
        row = ttk.Frame(f)
        row.pack(fill="x", pady=6)
        self.localize(ttk.Label(row, text="Trennzeichen"), "Trennzeichen").pack(side="left")
        self.tab_delim = tk.StringVar(value=self.tr("Automatisch"))
        self.tab_delim_combo = ttk.Combobox(
            row, textvariable=self.tab_delim, state="readonly", width=14,
            values=[self.tr(v) for v in ["Automatisch", "Tab", "Semikolon ;", "Strich |"]])
        self.tab_delim_combo.pack(side="left", padx=6)
        self.tab_delim_combo.bind("<<ComboboxSelected>>",
                                  lambda _e: self.update_estimate())
        self.localize(ttk.Button(row, text="Beispiel einfügen", command=self.table_example),
                      "Beispiel einfügen").pack(side="left")
        self.tab_small = tk.BooleanVar(value=False)
        self.tab_small.trace_add("write", lambda *_: self.update_estimate())
        self.localize(ttk.Checkbutton(row, text="Kleine Schrift (mehr Platz)",
                                      variable=self.tab_small),
                      "Kleine Schrift (mehr Platz)").pack(side="left", padx=10)
        self.localize(ttk.Button(f, text="Drucken", command=self.print_tabelle),
                      "Drucken").pack(fill="x", ipady=6)

    def table_example(self):
        self.tab_text.delete("1.0", "end")
        if self.language.get() == "en":
            self.tab_text.insert("1.0", self.TABLE_EXAMPLE_EN)
            self.tab_title.set("Shopping")
        else:
            self.tab_text.insert("1.0", self.TABLE_EXAMPLE)
            self.tab_title.set("Einkauf")

    def print_tabelle(self):
        def make():
            delim = ["auto", "\t", ";", "|"][self.tab_delim_combo.current()]
            rows = zd.parse_table(self.tab_text.get("1.0", "end"), delim)
            return zd.build_table(self.tab_title.get(), rows, self.tab_head.get(),
                                  self.tab_border.get(), self.tab_sum.get(), self.tab_date.get(),
                                  self.tab_small.get(), self.tab_row_lines.get())
        self.run(make)

    # ------------------------------------------------------------ Reiter Scherzbon
    def build_prank(self, nb):
        f = ttk.Frame(nb, padding=10)
        self.prank_frame = f
        nb.add(f, text=self.tr("Scherzbon"))
        self.localize(ttk.Label(
            f, text="McDummy's - alles erfunden, auf dem Bon steht, dass es ein Scherz ist."),
            "McDummy's - alles erfunden, auf dem Bon steht, dass es ein Scherz ist."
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
            self.localize(ttk.Label(inner, text=cat, font=("Segoe UI", 10, "bold")),
                          cat).grid(row=r, column=0, columnspan=3, sticky="w", pady=(8, 2))
            r += 1
            for name, price in items:
                var = tk.StringVar(value="0")
                var.trace_add("write", self.prank_input_changed)
                self.qty.append(var)
                self.localize(ttk.Label(inner, text=name, width=30), name).grid(
                    row=r, column=0, sticky="w")
                ttk.Label(inner, text=zd.eur(price) + " €", width=9, anchor="e").grid(
                    row=r, column=1, padx=8)
                ttk.Spinbox(inner, from_=0, to=20, width=4, textvariable=var).grid(
                    row=r, column=2)
                r += 1

        opt = self.localize(
            ttk.LabelFrame(f, text="Zahlung, Filiale, Datum & Uhrzeit (24 h)", padding=8),
            "Zahlung, Filiale, Datum & Uhrzeit (24 h)")
        opt.pack(fill="x", pady=4)
        row1 = ttk.Frame(opt)
        row1.pack(fill="x")
        self.pay = tk.StringVar(value="Kartenzahlung")
        self.pay.trace_add("write", lambda *_: self.update_estimate())
        self.pay_combo = ttk.Combobox(row1, textvariable=self.pay,
                                      values=[self.tr("Kartenzahlung"), self.tr("Barzahlung")],
                                      state="readonly", width=14)
        self.pay_combo.current(0)
        self.pay_combo.pack(side="left")
        self.place = tk.StringVar(value=PLACES[0])
        self.place.trace_add("write", lambda *_: self.update_estimate())
        self.place_combo = ttk.Combobox(
            row1, textvariable=self.place, values=[self.tr(place) for place in PLACES],
            state="readonly", width=16)
        self.place_combo.current(0)
        self.place_combo.pack(side="left", padx=8)
        row2 = ttk.Frame(opt)
        row2.pack(fill="x", pady=(6, 0))
        self.d = tk.StringVar()
        self.t = tk.StringVar()
        self.d.trace_add("write", lambda *_: self.update_estimate())
        self.t.trace_add("write", lambda *_: self.update_estimate())
        self.localize(ttk.Label(row2, text="Datum"), "Datum").pack(side="left")
        ttk.Entry(row2, textvariable=self.d, width=12).pack(side="left", padx=4)
        self.localize(ttk.Label(row2, text="Uhrzeit"), "Uhrzeit").pack(side="left", padx=(8, 0))
        ttk.Entry(row2, textvariable=self.t, width=10).pack(side="left", padx=4)
        self.localize(ttk.Button(row2, text="Jetzt", width=6, command=self.fill_now),
                      "Jetzt").pack(side="left", padx=4)
        self.date_hint = ttk.Label(
            opt, text=self.tr("TT.MM.JJJJ und HH:MM:SS - leer lassen = aktuelle Zeit"),
            foreground="#666")
        self.date_hint.pack(anchor="w")

        self.sum_label = ttk.Label(f, text="", font=("Segoe UI", 11, "bold"))
        self.sum_label.pack(anchor="w", pady=2)
        btns = ttk.Frame(f)
        btns.pack(fill="x")
        self.localize(ttk.Button(btns, text="Zufalls-Bon würfeln", command=self.randomize),
                      "Zufalls-Bon würfeln").pack(side="left", expand=True, fill="x",
                                                  ipady=5, padx=(0, 4))
        self.localize(ttk.Button(btns, text="Drucken", command=self.print_prank),
                      "Drucken").pack(side="left", expand=True, fill="x", ipady=5)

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
        self.sum_label.config(text=self.tr("Summe: {amount} €").format(amount=zd.eur(total)))

    def prank_input_changed(self, *_):
        self.update_sum()
        self.update_estimate()

    def text_changed(self, event):
        widget = event.widget
        if widget.edit_modified():
            widget.edit_modified(False)
            self.update_estimate()

    def update_estimate(self):
        if not hasattr(self, "estimate_label"):
            return
        try:
            frame = self.nametowidget(self.notebook.select())
            if frame == self.zettel_frame:
                text = self.text.get("1.0", "end").strip("\n")
                if not text.strip():
                    raise ValueError("No receipt content")
                data = zd.build(self.current_kind(), self.title_var.get(), text,
                                self.boxes.get(), self.date.get())
            elif frame == self.table_frame:
                delim = ["auto", "\t", ";", "|"][self.tab_delim_combo.current()]
                rows = zd.parse_table(self.tab_text.get("1.0", "end"), delim)
                data = zd.build_table(
                    self.tab_title.get(), rows, self.tab_head.get(), self.tab_border.get(),
                    self.tab_sum.get(), self.tab_date.get(), self.tab_small.get(),
                    self.tab_row_lines.get())
            else:
                qty = self.qtys()
                if not any(qty):
                    raise ValueError("No receipt items")
                dt = parse_dt(self.d.get(), self.t.get(), self.language.get())
                place = self.place_combo.current() - 1
                pay = "bar" if self.pay_combo.current() == 1 else "karte"
                data = zd.build_prank(qty, pay, place, dt, preview=True)
            length = zd.estimate_receipt_length_mm(data) / 10
            number = (f"{length:.1f}" if self.language.get() == "en"
                      else f"{length:.1f}".replace(".", ","))
            template = self.tr("Geschätzte Länge: ca. {length} cm")
            self.estimate_label.config(text=template.format(length=number))
        except ValueError:
            self.estimate_label.config(text=self.tr("Geschätzte Länge: —"))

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
                raise ValueError(self.tr("Bitte erst etwas auswählen."))
            dt = parse_dt(self.d.get(), self.t.get(), self.language.get())
            place = self.place_combo.current() - 1
            pay = "bar" if self.pay_combo.current() == 1 else "karte"
            return zd.build_prank(qty, pay, place, dt)
        self.run(make)


if __name__ == "__main__":
    App().mainloop()
