# WebUI и API MrTor

Откройте **Настройки → WebUI и API**, задайте пользователя и пароль, включите интерфейс и сохраните настройки. Для работы на ПК подойдёт `http://127.0.0.1:9091/`. Веб-интерфейс позволяет смотреть список и скорости, добавлять magnet и `.torrent`, приостанавливать, возобновлять, перепроверять и убирать раздачи, менять приоритет и включать последовательное скачивание.

Для телефона в той же сети укажите IP компьютера в поле **IP-адрес прослушивания**. Например, введите `192.168.1.20`, добавьте `192.168.1.44` или `192.168.1.0/24` в список разрешённых IP и откройте `http://192.168.1.20:9091/` на телефоне. Для IPv6 используйте квадратные скобки в URL. Правила брандмауэра компьютера должны разрешать вход на этот порт из вашей сети. HTTP Basic передаёт учётные данные без шифрования, поэтому используйте доверенную локальную сеть.

## JSON API

Используйте `POST /transmission/rpc` с `Content-Type: application/json` и HTTP Basic Auth. Конверт запроса использует формат Transmission RPC 4.x, а набор полей и команд описан ниже. Ответ `409` возвращает `X-Transmission-Session-Id`. Повторите запрос с этим заголовком. После перезапуска слушателя идентификатор меняется. Успешный HTTP-ответ содержит `result: "success"` или текст ошибки, `arguments` и исходный целочисленный `tag`, если передан.

```json
{"method":"torrent-get","arguments":{"fields":["id","name","state","percentDone","rateDownload","rateUpload"]},"tag":1}
```

| Метод | Аргументы и поведение |
| --- | --- |
| `session-get` | Версия MrTor и язык интерфейса. |
| `session-stats` | `current-stats`, `cumulative-stats` и `days`. Счётчики в байтах, дневные скорости в байтах/с. `ratio` равен отношению отдачи к скачиванию или `null` при нулевом скачивании. |
| `torrent-get` | Необязательные `ids` и `fields`. Без `fields` ответ содержит все поддерживаемые поля. |
| `torrent-add` | `filename` со ссылкой `magnet:?` либо `metainfo` с содержимым `.torrent` в Base64. Необязательные `paused`, `bandwidthPriority`, `sequentialDownload`. Используется папка по умолчанию. |
| `torrent-start`, `torrent-stop`, `torrent-verify` | Необязательные `ids`. При отсутствии действие применяется ко всем раздачам. |
| `torrent-set` | Обязательные `ids` и `bandwidthPriority` (`-1`, `0`, `1`) или `sequentialDownload` (`true`, `false`). |
| `torrent-remove` | Обязательные `ids`. Убирает раздачу из списка, сохраняя файлы. |

`ids` содержит строковые идентификаторы MrTor из `torrent-get` или hex-хэши. Например, `v1:0123456789abcdef0123456789abcdef01234567`. Поддерживаемые поля `torrent-get` включают `id`, `name`, `hashString`, `status`, `state`, `percentDone`, `totalSize`, `rateDownload`, `rateUpload`, `peersConnected`, `bandwidthPriority`, `sequentialDownload`, `streaming` и `errorString`. `percentDone` выражен долей от 0 до 1.
