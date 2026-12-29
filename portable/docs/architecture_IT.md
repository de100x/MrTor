# MrTor · Architettura e ripristino

La finestra PySide6 invia i comandi a un thread di lavoro che gestisce la sessione libtorrent e salva le impostazioni e lo stato dei torrent in SQLite. La tabella mostra istantanee dello stato. WebUI invia richieste allo stesso thread.

```text
PySide6 (window.py) ──┐
                      ├─ worker.py ─ engine.py ─ libtorrent
WebUI (web.py) ───────┘                 │
                                    storage.py ─ SQLite
```

## Data / Downloads

Il profilo contiene priorità, percorsi e dati di ripresa. Il backup del profilo non include i file scaricati. Copiali separatamente. Dopo uno spostamento interrotto controlla entrambe le cartelle prima di verificare il torrent.

Per trasferire il programma, esci con Ctrl+Q e copia tutta la cartella, incluse Data e Downloads. Mantieni i percorsi assoluti dei file esterni. Verificali prima di riprendere. Registra nuovamente l’avvio automatico e i link magnet.

## MrTor-update.json · SHA-256

Cerca gli aggiornamenti in fondo alla finestra. Prima del riavvio MrTor salva avanzamento e pause e crea una copia del database in Data/Backups. Attiva solo plugin Python affidabili.

[WebUI / JSON API](web-api_IT.md) · [README](../README_IT.txt)
