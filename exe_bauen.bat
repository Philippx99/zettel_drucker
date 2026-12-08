@echo off
cd /d "%~dp0"
echo Baue ZettelDrucker.exe (mit Fenster, ohne Konsole) ...
python -m PyInstaller --onefile --windowed --icon=icon.ico --name ZettelDrucker zettel_drucker_gui.py
echo.
if exist dist\ZettelDrucker.exe (
    copy /Y dist\ZettelDrucker.exe ZettelDrucker.exe >nul
    echo Fertig: ZettelDrucker.exe liegt jetzt in diesem Ordner. Doppelklick zum Starten.
) else (
    echo Fehler beim Bauen - bitte die Meldung oben ansehen.
)
pause

