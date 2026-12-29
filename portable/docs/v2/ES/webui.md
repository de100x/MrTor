# WebUI · HTTPS / 2FA

Activa WebUI, define una contraseña y guarda. Para el móvil indica la IP local del PC y permite la del móvil. Vuelve a abrir los ajustes y compara la huella SHA-256 del certificado autofirmado antes de entrar. No compartas el perfil ni Data/WebUI/*.key.

Activa 2FA en el PC, añade la clave al autenticador TOTP, confirma los seis dígitos y guarda. La sesión dura una hora. Cinco errores de una IP en cinco minutos provocan un bloqueo temporal. Consulta el historial en los ajustes.

- PC → `https://127.0.0.1:9091/`
- LAN → `https://192.168.1.20:9091/` (PC `192.168.1.20` ← `192.168.1.44`)
- IPv6 → `https://[::1]:9091/`

## JSON API · Transmission RPC 4.x

Crea el token en el PC, cópialo y guarda. Sustituye al anterior y da acceso completo a la API durante 24 horas sin segundo factor. Revócalo en los ajustes. Basic se desactiva con 2FA. Si recibes 409, repite con la cabecera de sesión recibida.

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

Sin ids, iniciar, detener y verificar afecta a todos los torrents. La eliminación requiere ids y conserva los archivos. El progreso va de 0 a 1.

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

[README](../README_ES.txt)
