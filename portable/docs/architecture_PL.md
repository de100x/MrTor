# MrTor · Architektura i odzyskiwanie

Okno PySide6 wysyła polecenia do wątku roboczego, który zarządza sesją libtorrent i zapisuje ustawienia oraz stan torrentów w SQLite. Tabela pokazuje migawki stanu. WebUI kieruje żądania do tego samego wątku.

```text
PySide6 (window.py) ──┐
                      ├─ worker.py ─ engine.py ─ libtorrent
WebUI (web.py) ───────┘                 │
                                    storage.py ─ SQLite
```

## Data / Downloads

Profil zawiera priorytety, ścieżki i dane wznawiania. Kopia profilu nie zawiera pobranych plików. Skopiuj je osobno. Po przerwaniu przenoszenia sprawdź oba foldery przed weryfikacją torrentu.

Przed przeniesieniem zamknij program skrótem Ctrl+Q i skopiuj cały folder wraz z Data i Downloads. Zachowaj bezwzględne ścieżki plików zewnętrznych. Sprawdź je przed wznowieniem. Ponownie skonfiguruj autostart i linki magnet.

## MrTor-update.json · SHA-256

Sprawdź aktualizacje u dołu okna. Przed ponownym uruchomieniem MrTor zapisuje postęp i pauzy oraz tworzy kopię bazy w Data/Backups. Włączaj tylko zaufane wtyczki Pythona.

[WebUI / JSON API](web-api_PL.md) · [README](../README_PL.txt)
