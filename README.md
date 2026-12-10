# Zettel-Drucker

Bon-Zettel für den **Epson TM-T70II** (80 mm Thermopapier, ESC/POS): Einkaufslisten, To-do-Listen zum Abhaken, Notizen, **Tabellen** (Spalten mit `;` trennen) und ein **Scherzbon-Generator** (Parodie-Lokal „McDummy's", alles erfunden).

## Dateien

| Datei | Zweck |
| --- | --- |
| `zettel_drucker_gui.py` | Fenster-Programm (tkinter), kein Browser nötig. Wird zur `.exe`. |
| `zettel_drucker.py` | Druck-Logik (ESC/POS) + lokale Web-Version |
| `tm_t70_simulator.py` | Drucker-Simulator zum Testen ohne Papier (Port 9100, Web-Ansicht auf Port 8080) |
| `exe_bauen.bat` | Baut `ZettelDrucker.exe` mit PyInstaller |

## Schnellstart

Python 3 installieren (unter Windows ist tkinter dabei), dann:

```
python zettel_drucker_gui.py
```

Die Sprache der Oberfläche lässt sich oben rechts zwischen Deutsch und Englisch umschalten.

Oben im Fenster den Drucker wählen:

- **Windows-Drucker (USB):** der in Windows installierte Epson-Treiber. Die Daten gehen als RAW direkt an den Drucker.
- **Netzwerk (IP):** Drucker mit Netzwerkkarte, Port 9100.

### Als .exe

`exe_bauen.bat` doppelklicken. Danach liegt `ZettelDrucker.exe` im Ordner (Doppelklick zum Starten). Die `.exe` selbst gehört nicht ins Repo (siehe `.gitignore`).

### Web-Version

```
python zettel_drucker.py --windows-printer "EPSON TM-T70II Receipt5"
```

Dann `http://127.0.0.1:8000` auf demselben PC öffnen. Die Web-Version ist absichtlich nur lokal erreichbar. Namen der Drucker anzeigen: `python zettel_drucker.py --list-printers`.

### Ohne Drucker testen

```
python tm_t70_simulator.py --demo
```

Ansicht der gedruckten Bons: `http://127.0.0.1:8080`. Der Simulator lauscht aus Sicherheitsgründen nur lokal. Im Zettel-Drucker dann „Netzwerk (IP)" mit `127.0.0.1` und Port `9100` wählen.

### Tabellen drucken

Eine Zeile im Eingabefeld entspricht einer Tabellenzeile. Spalten können durch Tabulatoren (zum Beispiel aus Excel), Semikolon (`;`) oder senkrechte Striche (`|`) getrennt werden. In den Optionen lassen sich eine Kopfzeile, Linien, Trennlinien zwischen den Datenzeilen, eine Summe der letzten Spalte und eine kleinere Schrift aktivieren.

Die GUI zeigt für den aktuell ausgewählten Reiter eine ungefähre Bonlänge in Zentimetern an. Sie aktualisiert sich mit dem Inhalt und den Druckoptionen. Der tatsächliche Papierverbrauch kann je nach Drucker und Papiervorschub abweichen.

## Hinweise

- Web-Version und Drucker-Simulator sind nur über Loopback erreichbar. Der Simulator speichert höchstens 50 Bon-Dateien mit restriktiven Dateiberechtigungen.
- Zeichensatz: Das Programm schickt CP858 und die internationale Zeichentabelle „USA" mit, damit Umlaute, `€` und `[ ]` richtig gedruckt werden.
- Papierbreite: 42 Zeichen pro Zeile (80 mm). Wenn rechts etwas fehlt, die Druckbreite im TM-T70II Utility prüfen.
- Der Scherzbon ist eine Parodie: erfundener Laden, erfundene Adresse und Steuernummer, und auf jedem Bon steht „SCHERZBON - KEIN ECHTER BELEG". Er ist nicht dafür gedacht, als echter Beleg verwendet zu werden.

## Versionierung

Release-Tags folgen [Semantic Versioning](https://semver.org/) im Format `vMAJOR.MINOR.PATCH`, zum Beispiel `v1.2.0`.
