# MrTor · Mimari ve kurtarma

PySide6 penceresi komutları bir iş parçacığına iletir. Bu iş parçacığı libtorrent oturumunu yönetir, ayarları ve torrent durumunu SQLite içinde saklar. Tablo anlık durumları gösterir. WebUI istekleri aynı iş parçacığına iletir.

```text
PySide6 (window.py) ──┐
                      ├─ worker.py ─ engine.py ─ libtorrent
WebUI (web.py) ───────┘                 │
                                    storage.py ─ SQLite
```

## Data / Downloads

Profil öncelikleri, yolları ve sürdürme verilerini içerir. Profil yedeği indirilen dosyaları içermez. Bunları ayrı yedekleyin. Taşıma kesilirse torrenti doğrulamadan önce iki klasörü de denetleyin.

Taşımadan önce Ctrl+Q ile çıkın ve Data ile Downloads dahil tüm klasörü kopyalayın. Harici dosyaların mutlak yollarını koruyun. Sürdürmeden önce yolları denetleyin. Otomatik başlatmayı ve magnet bağlantılarını yeniden kaydedin.

## MrTor-update.json · SHA-256

Pencerenin altından güncellemeleri denetleyin. MrTor yeniden başlamadan önce ilerlemeyi ve duraklamaları kaydeder, veritabanını Data/Backups klasörüne yedekler. Yalnızca güvendiğiniz Python eklentilerini etkinleştirin.

[WebUI / JSON API](web-api_TR.md) · [README](../README_TR.txt)
