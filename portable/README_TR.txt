MrTor Portable · Windows 10 (1809+) / 11 · x64
English / Русский / Deutsch / Español / Türkçe / Français / Português (Brasil) / Polski / Italiano

ZIP arşivinin tamamını yazılabilir bir klasöre çıkarıp MrTor.exe dosyasını çalıştırın. _internal klasörünü programın yanında tutun. Python kurulumu gerekmez.

MrTor ilk açılışta desteklenen bir sistem dilini veya İngilizceyi kullanır. Logonun altından seçtiğiniz dil profile kaydedilir. WebUI ve oynatıcı tarayıcı dilini kullanır ve ayrı bir dil menüsü sunar.

Bir .torrent dosyası açın veya magnet bağlantısı yapıştırın. Hedefi, dosyaları ve boş alanı denetleyin. Varsayılan klasör Downloads klasörüdür. Torrenti listeden kaldırmak dosyaları korur. Diskten silme işlemi geri alınamaz.

MrTor.exe --add "D:\Downloads\example.torrent"
MrTor.exe --add "magnet:?xt=urn:btih:0123456789abcdef0123456789abcdef01234567"

Taşımadan önce Ctrl+Q ile çıkın ve Data ile Downloads dahil tüm klasörü kopyalayın. Harici dosyaların mutlak yollarını koruyun. Sürdürmeden önce yolları denetleyin. Otomatik başlatmayı ve magnet bağlantılarını yeniden kaydedin.

Alttaki sürüme tıklayın. Otomatik denetim günde bir kez yapılır. MrTor yeniden başlamadan önce ilerlemeyi ve duraklamaları kaydeder, veritabanını Data/Backups klasörüne yedekler. Yalnızca güvendiğiniz Python eklentilerini etkinleştirin.

Mimari ve kurtarma → docs/architecture_TR.md
WebUI / JSON API → docs/web-api_TR.md
[EN] / [RU] → change.txt
MIT · Licenses · https://t.me/MrTor_channel

Torrentleri seçin, “LAN üzerinden gönder” seçeneğine tıklayın ve pencereyi açık bırakın. Diğer bilgisayarda “LAN üzerinden al” seçeneğine tıklayın, QR kodu görselini açın ve bir klasör seçin. 5 dakika geçerli olan tek kullanımlık kodu yalnızca alıcıyla paylaşın. Doğrulanan parçalar kopyalanır. Asıl dosyalar korunur.

Medya kitaplığı
Torrent eklemeden önce genel ayarlarda sıralamayı etkinleştirin. İndirme tamamlandığında filmler, diziler ve müzikler hedef klasörde veya indirme klasöründe düzenlenir. Önizleme veya son ad değişikliğini geri alma için tamamlanmış etkin bir torrente sağ tıklayın. İsteğe bağlı TMDB araması için okuma belirteci gerekir.

TV’ye yayınla
Dosyalar sekmesinde videoya sağ tıklayıp “TV’ye yayınla” seçeneğini belirleyin. Aynı güvenilir IPv4 ağındaki DLNA alıcısını veya Chromecast cihazını seçin. Pencereyi açık bırakın. Doğrulanan parçalar indirme sırasında HTTP üzerinden gönderilir. Durdur düğmesi yayını sonlandırır. Kod dönüştürme yapılmaz.

Dosyaları tehditlere karşı tara
İndirme bitince MrTor adları, dosya başlıklarını ve ZIP girdilerini yerel olarak denetler. Microsoft Defender genel ayarlardan açılır. Yüksek risk torrenti duraklatır. Eksik tarama sıralamayı engeller. Rapor veya yeniden tarama için sağ tıklayın. Dosyalar bölümünde VirusTotal isteğiniz üzerine yalnızca SHA-256 değerini API anahtarınızla gönderir. Özet dosyayı tanımlayabilir. Onay işareti güvenlik garantisi değildir.

VPN · Kill Switch
VPN bağlantısını kurup Ayarlar → VPN · Kill Switch bölümünde bağdaştırıcıyı seçin. Durum çubuğunda bağlantı veya engelleme gösterilir. Elle duraklatılanlar korunur. Başka bilgisayarda bağdaştırıcıyı yeniden seçin. Koruma MrTor ile sınırlıdır. Güvenlik duvarını, DNS ayarlarını ve bölünmüş tüneli ayrıca kontrol edin. Tam tünelli IPv4 VPN bağdaştırıcısı seçin. Aktarımlar rota geri gelene kadar duraklar. IPv6, RSS, arama, güncellemeler, harici API’ler, LAN, TV ve uzaktan WebUI erişimi devre dışı kalır.

MrTor · PWA / Web Push
Telefonda WebUI’yi güvenilir HTTPS üzerinden açın. Ana ekrana ekleyip uygulamayı açın ve giriş yapın. Kurulum ve bildirimler bölümünden tamamlanan indirmeleri, hataları veya güvenlik uyarılarını seçin. Bildirimlere izin verin ve test bildirimi gönderin. Bilgisayarda MrTor ve WebUI açık kalsın. Web Push internet gerektirir ve VPN Kill Switch ile devre dışı kalır. Çıkış yapınca bu cihazın aboneliği silinir.

Telegram
Haberler ve ipuçları için MrTor kanalını takip edin. Abonelik isteğe bağlıdır. https://t.me/MrTor_channel

@BotFather ile ayrı bir bot oluşturun. Sayısal kimlikleri virgülle ayırın. Özel sohbette /start gönderin. Belirteç Windows kullanıcısına bağlıdır. VPN Kill Switch botu kapatır. Ayarlar → Telegram bölümüne belirteci girip botu açın. /list torrent adlarını Telegram’a gönderir. Duraklatma ve sürdürme için kısa kimliği kullanın. Bildirimlerde adlar ve yollar yer almaz. MrTor açık kalsın. Başka bilgisayarda belirteci yeniden girin. Belirteci paylaşmayın.
/start · /help · /test
/list 1 · /add magnet:?…
/pause ID · /resume ID
/limit 1024 256 · ↓ ↑ KiB/sn
/limit 0 0 · Sıfır ek sınırı kaldırır

RSS asistanı
Ayarlar → RSS kuralları → Ekle bölümünde RSS asistanını açın. Kuralı açıklayın ve her satıra bir başlık yapıştırın. Eşleşmeleri kontrol edin, düzenleyiciyi doldurun, akışı, kategoriyi ve klasörü kontrol edip kaydedin. İlk eşleşen kural uygulanır. Yerleşik çözümleyici çevrimdışı çalışır. İsteğe bağlı yapay zekâ için Ollama’yı başlatıp yerel bir GGUF modeli seçin. Arama dosyaları taramadan kaynak, kalite, boyut ve başlık riskini değerlendirir.
Dizi «Yörünge», sezon 2, 1080p, hariç dublaj

Akıllı zamanlama
Haftalık profilleri ve hız menüsünden zamanlamayı etkinleştirin. Günleri, saatleri ve sınırları veya duraklatmayı seçin. Gece için başlangıç gününü seçin. Daha düşük sınır geçerlidir. Oyunları ve aramaları ayrı ayrı etkinleştirin. Listedeki tarayıcılarda dikte de sayılır. Ardından önceki sınırlar geri gelir. .exe adlarını virgülle ayırın. Windows ön plandaki oyunları ve mikrofon kullanımını algılar. Aynı saatler tüm günü kapsar. 0 sınırsız demektir.

Altyazılar
OpenSubtitles tüm etkin tamamlanmış videoların özetlerini ve dil tercihlerini alır. API anahtarı gereklidir, oturum açmak isteğe bağlıdır. VPN korumasında devre dışıdır. Ayarlarda aramayı etkinleştirin ve dilleri girin (tr,en). Özetle eşleşen bir altyazı videonun yanına Film.tr.srt olarak kaydedilir. Mevcut dosyalar korunur. Günlüğü kontrol edin. Başka bilgisayarda anahtarı tekrar girin. Hizmet kotaları geçerlidir.
https://www.opensubtitles.com/consumers

Profil eşitleme · Argon2id / AES-256-GCM
Torrent menüsünden OneDrive veya Syncthing içinde kopya oluşturun. Parola (en az 12 karakter) kaydedilmez. İkinci bilgisayarda .mrtorprofile dosyasını aynı parolayla birleştirin. Sonra ilk bilgisayarda yeni sürümü birleştirin. Görünüm, sınırlar, zamanlama, kategoriler, etiketler, RSS ve torrentler elle eşitlenir. Varsayılan olarak yerel yollar korunur. Kimlik bilgileri, VPN, WebUI ve dosyalar yerel kalır. Kopyalar RSS ve izleyici adreslerini içerdiğinden yalnızca güvenilir kopyaları kullanın. profile-backups yedekleri aynı parolayı kullanır. Birleştirmeden önce yerel yedek alınır. Yeni torrentler duraklatılır. Etkin RSS kuralları indirme başlatabilir. Silmeler eşitlenmez.

Bağlantı tanılama
Hız menüsünden bağlantı tanılamayı açın. Ayarlanan ve gerçek portları, IPv4 ve IPv6 için TCP/UDP ile UPnP/NAT-PMP sonuçlarını karşılaştırın. Yönlendiricinin WAN IPv4 adresini girin. 100.64.0.0/10 CGNAT, özel IP ise çift NAT olasılığına işaret eder. VPN sağlayıcınızdan yönlendirmeyi kontrol edin. Raporu IP olmadan kopyalayın. Torrenti etkin tutun. Ölçümü yeniden başlatıp başka ağdan bir eş bağlayın. Olay olmaması portun kapalı olduğunu kanıtlamaz.

Harici indiriciler
Yalnızca izinli içerik ve güvenilir uygulamalar kullanın. Doğrudan HTTPS dosyaları desteklenir. İçe ve dışa aktarma menüsünde Internet Archive (/details/…) veya PeerTube (/w/…) bağlantısını yapıştırın. Dosyaları listeleyin, dosyayı ve klasörü seçip indirin. yt-dlp için kendi yt-dlp.exe dosyanızı seçin. HLS, DRM ve parça birleştirme olmadan tek dosyalar desteklenir. MrTor VPN korumasında devre dışıdır. Pencereyi kapatmak indirmeyi iptal etmez. Programlar sizin yetkilerinizle çalışır. MrTor JSON v1 için programınızı seçin. Parametreler ve UTF-8 çıktısı aşağıdadır.
plugin.exe --mrtor-resolve https://example.org/item
{"version":1,"files":[{"name":"demo.mp4","url":"https://example.org/demo.mp4","size":12345,"label":"720p"}]}

Torrent ve disk sağlığı
Hız menüsü. SMART izinlere ve sürücülere bağlıdır. Kaynak ve indirme olmadan 30 dakika sonra uyarı verilir. SHA-256 eşit boyutlu dosyaları okur. TXT yerel yolları içerir. Yolları kontrol edin. Otomatik silme yok.

Temalar
Görünüm ayarlarında OldSchool veya RetroAmp seçin.

Oynatıcı
Dosyalar bölümünden ses veya video açın. F11 tam ekranı açıp kapatır. PNG kareyi videonun yanına kaydeder. Liste, indirmek için seçilen parçaları içerir. Gömülü ses ve altyazı parçalarını seçebilirsiniz.

İsteğe bağlı WebGL görselleştirmesi
Yerleşik görselleştirme Qt WebEngine olmadan çalışır. Sıvı efekti için GitHub üzerinde MrTor Releases bölümünden aynı sürümdeki eklentiyi indirin. Ctrl+Q ile MrTor’u kapatın. Arşivi MrTor-Portable klasörünün bulunduğu dizine çıkarıp klasörleri birleştirin. MrTor’u açıp bir ses dosyası oynatın. MrTor güncelleme sırasında uyumlu modülü korur. Değiştirilmesi gerekiyorsa indirmeden önce izin ister. Reddederseniz mevcut sürüm korunur.
MrTor-WebGL-2.0.0-Windows-x64.zip
https://github.com/de100x/MrTor/releases
docs/v2/TR/player.md
