# WebUI · HTTPS / 2FA

WebUI aktivieren, Passwort festlegen und speichern. Für das Handy die LAN-IP des PCs verwenden und die Handy-IP zulassen. Einstellungen erneut öffnen und vor der Anmeldung den SHA-256-Fingerabdruck des selbstsignierten Zertifikats vergleichen. Profil und Data/WebUI/*.key geheim halten.

2FA am PC aktivieren, Schlüssel zur TOTP-App hinzufügen, sechsstelligen Code bestätigen und speichern. Sitzungsdauer eine Stunde. Fünf Fehlversuche je IP in fünf Minuten lösen eine Sperre aus. Das Anmeldeprotokoll steht in den Einstellungen.

- PC → `https://127.0.0.1:9091/`
- LAN → `https://192.168.1.20:9091/` (PC `192.168.1.20` ← `192.168.1.44`)
- IPv6 → `https://[::1]:9091/`

## JSON API · Transmission RPC 4.x

Token am PC erstellen, sofort kopieren und speichern. Es ersetzt das bisherige Token und gewährt 24 Stunden vollen API-Zugriff ohne zweiten Faktor. Widerruf in den Einstellungen. Basic ist bei 2FA deaktiviert. Bei 409 Anfrage mit empfangenem Sitzungsheader wiederholen.

```http
POST /transmission/rpc HTTP/1.1
Host: 127.0.0.1:9091
Authorization: Bearer <token>
Content-Type: application/json
X-Transmission-Session-Id: <session-id>
```

```json
{"method":"torrent-get","arguments":{"fields":["id","name","state","percentDone","rateDownload","rateUpload"]},"tag":1}
```

Ohne ids betreffen Start, Stopp und Prüfung alle Torrents. Das Entfernen erfordert ids und behält die Dateien bei. Der Fortschritt liegt zwischen 0 und 1.

| method | arguments / result |
| --- | --- |
| `session-get` | version, language |
| `session-stats` | current-stats, cumulative-stats, days, ratio = uploadedBytes / downloadedBytes (downloadedBytes = 0 → null) |
| `torrent-get` | [ids], [fields] |
| `torrent-add` | filename (magnet:?) / metainfo (.torrent, Base64), [paused], [bandwidthPriority], [sequentialDownload] |
| `torrent-start`, `torrent-stop`, `torrent-verify` | [ids] |
| `torrent-set` | `ids`, bandwidthPriority (-1, 0, 1) / sequentialDownload (true, false) |
| `torrent-remove` | ids |

`ids` ← `torrent-get` → `id` / `hashString` · `v1:0123456789abcdef0123456789abcdef01234567`

`fields` → id, name, hashString, status, state, percentDone, totalSize, rateDownload, rateUpload, peersConnected, bandwidthPriority, sequentialDownload, streaming, errorString.

`result: "success"` · `arguments` · `tag`

[README](../README_DE.txt)
