# MrTor · Architektur und Wiederherstellung

Das PySide6-Fenster sendet Befehle an einen Arbeitsthread. Dieser verwaltet die libtorrent-Sitzung und speichert Einstellungen und Torrent-Status in SQLite. Die Tabelle zeigt Momentaufnahmen. Die WebUI sendet Anfragen an denselben Thread.

```text
PySide6 (window.py) ──┐
                      ├─ worker.py ─ engine.py ─ libtorrent
WebUI (web.py) ───────┘                 │
                                    storage.py ─ SQLite
```

## Data / Downloads

Das Profil enthält Prioritäten, Pfade und Fortsetzungsdaten. Heruntergeladene Dateien sind in der Profilsicherung nicht enthalten. Diese separat sichern. Nach einem abgebrochenen Verschieben vor der Torrent-Prüfung beide Ordner kontrollieren.

Vor dem Umzug mit Ctrl+Q beenden und den gesamten Ordner samt Data und Downloads kopieren. Absolute Pfade externer Dateien beibehalten und vor dem Fortsetzen prüfen. Autostart und Magnet-Links erneut registrieren.

## MrTor-update.json · SHA-256

Unten im Fenster nach Updates suchen. Vor dem Neustart speichert MrTor Fortschritt und Pausen und sichert die Datenbank unter Data/Backups. Nur vertrauenswürdige Python-Plugins aktivieren.

[WebUI / JSON API](web-api_DE.md) · [README](../README_DE.txt)
