# WebUI · HTTPS / 2FA

Attiva WebUI, imposta la password e salva. Per il telefono indica l’IP locale del PC e autorizza quello del telefono. Riapri le impostazioni e confronta l’impronta SHA-256 del certificato autofirmato prima di accedere. Non condividere il profilo né Data/WebUI/*.key.

Attiva la 2FA sul PC, aggiungi la chiave all’app TOTP, conferma le sei cifre e salva. La sessione dura un’ora. Cinque errori per IP in cinque minuti attivano un blocco temporaneo. Consulta il registro nelle impostazioni.

- PC → `https://127.0.0.1:9091/`
- LAN → `https://192.168.1.20:9091/` (PC `192.168.1.20` ← `192.168.1.44`)
- IPv6 → `https://[::1]:9091/`

## JSON API · Transmission RPC 4.x

Crea il token sul PC, copialo e salva. Sostituisce il precedente e dà accesso completo all’API per 24 ore senza secondo fattore. Revocalo nelle impostazioni. Basic è disattivato con la 2FA. In caso di risposta 409 riprova con l’intestazione di sessione ricevuta.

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

Senza ids, avvio, arresto e verifica riguardano tutti i torrent. La rimozione richiede ids e conserva i file. L’avanzamento va da 0 a 1.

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

[README](../README_IT.txt)
