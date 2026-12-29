# WebUI · HTTPS / 2FA

Enable WebUI, set a password and save. For phone access bind to the computer’s LAN address and allow the phone’s IP. Reopen settings and compare the SHA-256 fingerprint of the self-signed certificate before signing in. Never share Data/WebUI/*.key or the profile.

Enable 2FA in the desktop app. Add the key to a TOTP authenticator, confirm the six-digit code and save. Browser sessions last one hour. Five failures from one IP within five minutes trigger throttling. Review sign-ins in settings.

- PC → `https://127.0.0.1:9091/`
- LAN → `https://192.168.1.20:9091/` (PC `192.168.1.20` ← `192.168.1.44`)
- IPv6 → `https://[::1]:9091/`

## JSON API · Transmission RPC 4.x

Issue a token on the desktop, copy it once and save. It replaces the previous token and grants full API access for 24 hours without a second factor. Revoke it in settings. Basic authentication is unavailable with 2FA. On HTTP 409, retry with the session header returned by the server.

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

Without ids, start, stop and verify affect all torrents. Removal requires ids and keeps the files. Progress ranges from 0 to 1.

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

[README](../README.txt)
