# WebUI · HTTPS / 2FA

Włącz WebUI, ustaw hasło i zapisz. Podaj lokalny IP komputera i zezwól na IP telefonu. Otwórz ponownie ustawienia i przed logowaniem porównaj odcisk SHA-256 certyfikatu z podpisem własnym. Nie udostępniaj profilu ani Data/WebUI/*.key.

Włącz 2FA na komputerze, dodaj klucz w aplikacji TOTP, potwierdź sześciocyfrowy kod i zapisz. Sesja trwa godzinę. Pięć błędów z jednego IP w pięć minut powoduje czasową blokadę. Historia logowań jest w ustawieniach.

- PC → `https://127.0.0.1:9091/`
- LAN → `https://192.168.1.20:9091/` (PC `192.168.1.20` ← `192.168.1.44`)
- IPv6 → `https://[::1]:9091/`

## JSON API · Transmission RPC 4.x

Utwórz token na komputerze, skopiuj go i zapisz. Zastępuje poprzedni i daje pełny dostęp do API przez 24 godziny bez drugiego składnika. Można go unieważnić w ustawieniach. Basic jest wyłączone przy 2FA. Po odpowiedzi 409 ponów żądanie z otrzymanym nagłówkiem sesji.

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

Bez ids uruchamianie, zatrzymywanie i weryfikacja dotyczą wszystkich torrentów. Usuwanie wymaga ids i zachowuje pliki. Postęp jest podawany od 0 do 1.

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

[README](../README_PL.txt)
