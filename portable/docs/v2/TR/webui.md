# WebUI · HTTPS / 2FA

WebUI’yi açıp parola belirleyin ve kaydedin. Bilgisayarın yerel IP adresini girip telefon IP’sine izin verin. Ayarları tekrar açın ve girişten önce kendinden imzalı sertifikanın SHA-256 parmak izini karşılaştırın. Profili veya Data/WebUI/*.key dosyalarını paylaşmayın.

Bilgisayarda 2FA’yı açın, anahtarı TOTP uygulamasına ekleyin, altı haneli kodu doğrulayıp kaydedin. Oturum bir saat sürer. Beş dakikada aynı IP’den beş hata geçici engel oluşturur. Giriş geçmişi ayarlardadır.

- PC → `https://127.0.0.1:9091/`
- LAN → `https://192.168.1.20:9091/` (PC `192.168.1.20` ← `192.168.1.44`)
- IPv6 → `https://[::1]:9091/`

## JSON API · Transmission RPC 4.x

Bilgisayarda belirteç oluşturun, hemen kopyalayıp kaydedin. Öncekinin yerini alır ve 24 saat ikinci faktör olmadan tam API erişimi sağlar. Ayarlardan iptal edilebilir. 2FA açıkken Basic kapalıdır. 409 yanıtında oturum başlığıyla tekrar deneyin.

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

ids belirtilmezse başlatma, durdurma ve doğrulama tüm torrentlere uygulanır. Kaldırmak için ids gerekir ve dosyalar korunur. İlerleme 0 ile 1 arasındadır.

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

[README](../README_TR.txt)
