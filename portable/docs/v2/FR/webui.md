# WebUI · HTTPS / 2FA

Activez WebUI, définissez un mot de passe et enregistrez. Pour le téléphone, indiquez l’IP locale du PC et autorisez celle du téléphone. Rouvrez les paramètres et comparez l’empreinte SHA-256 du certificat autosigné avant la connexion. Gardez le profil et Data/WebUI/*.key secrets.

Activez la 2FA sur le PC, ajoutez la clé à l’application TOTP, confirmez les six chiffres et enregistrez. La session dure une heure. Cinq erreurs par IP en cinq minutes déclenchent un blocage temporaire. Consultez le journal dans les paramètres.

- PC → `https://127.0.0.1:9091/`
- LAN → `https://192.168.1.20:9091/` (PC `192.168.1.20` ← `192.168.1.44`)
- IPv6 → `https://[::1]:9091/`

## JSON API · Transmission RPC 4.x

Créez un jeton sur le PC, copiez-le et enregistrez. Il remplace le précédent et donne un accès complet à l’API sans second facteur pendant 24 heures. Révoquez-le dans les paramètres. Basic est désactivé avec la 2FA. En cas de réponse 409, réessayez avec l’en-tête de session reçu.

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

Sans ids, le démarrage, l’arrêt et la vérification concernent tous les torrents. Le retrait exige des ids et conserve les fichiers. La progression va de 0 à 1.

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

[README](../README_FR.txt)
