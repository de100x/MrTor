# WebUI · HTTPS / 2FA

Включите WebUI, задайте пароль и сохраните настройки. Для доступа с телефона укажите локальный IP компьютера и разрешите IP телефона. Откройте настройки заново. До ввода пароля сравните отпечаток SHA-256 самоподписанного сертификата с показанным в MrTor. Не передавайте никому профиль или Data/WebUI/*.key.

Включите 2FA в приложении на ПК. Добавьте ключ в аутентификатор TOTP, подтвердите шестизначный код и сохраните настройки. Сеанс действует час. После пяти ошибок с одного IP за пять минут вход временно ограничивается. Журнал входов доступен в настройках.

- PC → `https://127.0.0.1:9091/`
- LAN → `https://192.168.1.20:9091/` (PC `192.168.1.20` ← `192.168.1.44`)
- IPv6 → `https://[::1]:9091/`

## JSON API · Transmission RPC 4.x

Создайте токен на ПК, сразу скопируйте его и сохраните настройки. Он заменяет предыдущий токен и даёт полный доступ к API на 24 часа без второго фактора. Отозвать его можно в настройках. При 2FA вход по Basic отключён. При ответе 409 повторите запрос с заголовком сеанса из ответа сервера.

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

Без ids запуск, остановка и проверка применяются ко всем раздачам. Удаление требует ids и сохраняет файлы. Прогресс задаётся от 0 до 1.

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

[README](../README_RU.txt)
