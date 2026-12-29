# WebUI · HTTPS / 2FA

Ative a WebUI, defina a senha e salve. Para o celular, informe o IP local do PC e permita o IP do celular. Reabra as configurações e compare a impressão digital SHA-256 do certificado autoassinado antes de entrar. Não compartilhe o perfil nem Data/WebUI/*.key.

Ative a 2FA no PC, adicione a chave ao aplicativo TOTP, confirme os seis dígitos e salve. A sessão dura uma hora. Cinco erros por IP em cinco minutos causam bloqueio temporário. Consulte o histórico nas configurações.

- PC → `https://127.0.0.1:9091/`
- LAN → `https://192.168.1.20:9091/` (PC `192.168.1.20` ← `192.168.1.44`)
- IPv6 → `https://[::1]:9091/`

## JSON API · Transmission RPC 4.x

Crie o token no PC, copie e salve. Ele substitui o anterior e dá acesso total à API por 24 horas sem segundo fator. Revogue nas configurações. Basic fica desativado com 2FA. Se receber 409, repita com o cabeçalho de sessão recebido.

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

Sem ids, iniciar, parar e verificar afetam todos os torrents. A remoção exige ids e mantém os arquivos. O progresso varia de 0 a 1.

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

[README](../README_PT_BR.txt)
