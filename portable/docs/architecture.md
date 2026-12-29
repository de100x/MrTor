# MrTor · Architecture and recovery

The PySide6 window sends commands to a worker thread. The worker manages the libtorrent session and stores settings and torrent state in SQLite. The table displays snapshots. WebUI forwards requests to the same worker.

```text
PySide6 (window.py) ──┐
                      ├─ worker.py ─ engine.py ─ libtorrent
WebUI (web.py) ───────┘                 │
                                    storage.py ─ SQLite
```

## Data / Downloads

File priorities, paths and resume data belong to the profile. A profile backup does not contain downloaded files. Keep a separate copy of the data. After an interrupted move, check both locations before rechecking the torrent.

To move the client, quit with Ctrl+Q and copy the entire folder including Data and Downloads. Keep external files at their original absolute paths. Check paths before resuming. Register startup and magnet links again after moving.

## MrTor-update.json · SHA-256

Use Check for updates at the bottom of the window. Before restarting, MrTor saves progress and pauses and backs up the database in Data/Backups. Only enable Python search plugins you trust.

[WebUI / JSON API](web-api.md) · [README](../README.txt)
