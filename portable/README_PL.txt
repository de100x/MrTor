MrTor Portable · Windows 10 (1809+) / 11 · x64
English / Русский / Deutsch / Español / Türkçe / Français / Português (Brasil) / Polski / Italiano

Rozpakuj całe archiwum ZIP do folderu z prawem zapisu i uruchom MrTor.exe. Pozostaw folder _internal obok programu. Instalacja Pythona nie jest wymagana.

Przy pierwszym uruchomieniu MrTor wybiera obsługiwany język systemu lub angielski. Wybór pod logo jest zapisywany w profilu. WebUI i odtwarzacz korzystają z języka przeglądarki i mają własny wybór języka.

Otwórz plik .torrent lub wklej link magnet. Sprawdź folder, wybrane pliki i wolne miejsce. Domyślny folder to Downloads. Usunięcie torrentu z listy zachowuje pliki. Usunięcie z dysku jest trwałe.

MrTor.exe --add "D:\Downloads\example.torrent"
MrTor.exe --add "magnet:?xt=urn:btih:0123456789abcdef0123456789abcdef01234567"

Przed przeniesieniem zamknij program skrótem Ctrl+Q i skopiuj cały folder wraz z Data i Downloads. Zachowaj bezwzględne ścieżki plików zewnętrznych. Sprawdź je przed wznowieniem. Ponownie skonfiguruj autostart i linki magnet.

Kliknij wersję u dołu okna. Automatyczne sprawdzanie raz dziennie. Przed ponownym uruchomieniem MrTor zapisuje postęp i pauzy oraz tworzy kopię bazy w Data/Backups. Włączaj tylko zaufane wtyczki Pythona.

Architektura i odzyskiwanie → docs/architecture_PL.md
WebUI / JSON API → docs/web-api_PL.md
[EN] / [RU] → change.txt
MIT · Licenses · https://t.me/MrTor_channel

Zaznacz torrenty, wybierz „Wyślij przez LAN” i pozostaw okno otwarte. Na drugim komputerze wybierz „Odbierz przez LAN”, otwórz obraz kodu QR i wskaż folder. Kod jednorazowy jest ważny przez 5 minut. Udostępnij go tylko odbiorcy. Kopiowane są zweryfikowane części, a oryginały pozostają na pierwszym komputerze.

Biblioteka multimediów
Włącz sortowanie w ustawieniach ogólnych przed dodaniem torrentów. Po zakończeniu pobierania filmy, seriale i muzyka trafiają do odpowiednich podfolderów w folderze docelowym lub folderze pobierania. Kliknij prawym przyciskiem ukończony aktywny torrent, aby wyświetlić podgląd lub cofnąć ostatnią zmianę nazw. Opcjonalne wyszukiwanie w TMDB wymaga tokenu odczytu.

Przesyłaj na telewizor
W zakładce Pliki kliknij film prawym przyciskiem i wybierz „Przesyłaj na telewizor”. Wybierz odbiornik DLNA lub Chromecast w tej samej zaufanej sieci IPv4. Pozostaw okno otwarte. Zweryfikowane części są przesyłane przez HTTP w trakcie pobierania. Zatrzymanie zamyka strumień. Bez transkodowania.

Sprawdź pliki pod kątem zagrożeń
Po pobraniu MrTor sprawdza lokalnie nazwy, nagłówki i wpisy ZIP. Włącz Microsoft Defender w ustawieniach ogólnych. Wysokie ryzyko wstrzymuje torrent, a niepełne skanowanie blokuje sortowanie. Kliknij prawym przyciskiem, aby zobaczyć raport lub ponowić skanowanie. W zakładce Pliki VirusTotal na żądanie wysyła tylko SHA-256 z kluczem API. Skrót może identyfikować plik. Znacznik nie gwarantuje bezpieczeństwa.

VPN · Kill Switch
Połącz VPN i wybierz kartę w Ustawienia → VPN · Kill Switch. Pasek stanu pokazuje powiązanie lub blokadę. Ręczne pauzy zostają zachowane. Na innym komputerze ponownie wybierz kartę. Ochrona dotyczy MrTor. Zaporę, DNS i routing dzielony sprawdź osobno. Wybierz kartę VPN z pełnym tunelem IPv4. Transfery czekają na powrót trasy. Tryb wyłącza IPv6, RSS, wyszukiwanie, aktualizacje, zewnętrzne API, LAN, TV i zdalny dostęp do WebUI.

MrTor · PWA / Web Push
Otwórz WebUI na telefonie przez HTTPS z zaufanym certyfikatem. Dodaj do ekranu głównego, uruchom i zaloguj się. W sekcji Instalacja i powiadomienia wybierz zakończone pobrania, błędy lub alerty bezpieczeństwa. Zezwól na powiadomienia i wyślij test. Pozostaw MrTor i WebUI uruchomione na PC. Web Push wymaga Internetu i jest wyłączony w trybie VPN Kill Switch. Wylogowanie usuwa subskrypcję urządzenia.

Telegram
Obserwuj kanał MrTor, aby otrzymywać aktualności i porady. Subskrypcja jest dobrowolna. https://t.me/MrTor_channel

Utwórz osobnego bota przez @BotFather. Oddziel numeryczne ID przecinkami. Wyślij /start na czacie prywatnym. Token jest powiązany z użytkownikiem Windows. VPN Kill Switch wyłącza bota. Wpisz token w Ustawienia → Telegram i włącz bota. /list wysyła nazwy torrentów do Telegrama. Użyj krótkiego ID do wstrzymania i wznowienia. Powiadomienia nie zawierają nazw ani ścieżek. Pozostaw MrTor uruchomiony. Na innym komputerze ponownie wpisz token. Nie udostępniaj go.
/start · /help · /test
/list 1 · /add magnet:?…
/pause ID · /resume ID
/limit 1024 256 · ↓ ↑ KiB/s
/limit 0 0 · Zero usuwa dodatkowy limit

Asystent RSS
W Ustawienia → Reguły RSS → Dodaj otwórz asystenta RSS. Opisz regułę i wklej po jednym tytule w wierszu. Sprawdź dopasowania, wypełnij edytor, sprawdź kanał, kategorię i folder, następnie zapisz. Obowiązuje pierwsza pasująca reguła. Wbudowana analiza działa offline. Aby użyć AI, uruchom Ollama i wybierz lokalny model GGUF. Wyszukiwanie ocenia seedy, jakość, rozmiar i ryzyko w tytule bez skanowania plików.
Serial «Orbita», sezon 2, 1080p, bez dubbingu

Inteligentny harmonogram
Włącz profile tygodniowe i tryb harmonogramu w menu prędkości. Wybierz dni, godziny i limity lub pauzę. Dla nocy wybierz dzień rozpoczęcia. Obowiązuje niższy limit. Gry i rozmowy włącz osobno. Dyktowanie we wskazanej przeglądarce też się liczy. Po zakończeniu wracają poprzednie limity. Oddziel nazwy .exe przecinkami. Windows wykrywa gry na pierwszym planie i użycie mikrofonu. Identyczne godziny oznaczają cały dzień. 0 oznacza brak limitu.

Napisy
OpenSubtitles otrzyma skróty i języki wszystkich aktywnych ukończonych filmów. Klucz API jest wymagany, logowanie opcjonalne. Wyłączone przy ochronie VPN. Włącz wyszukiwanie w ustawieniach i podaj języki (pl,en). Jeden wynik zgodny ze skrótem zostanie zapisany obok filmu jako Film.pl.srt bez nadpisywania plików. Sprawdź dziennik. Na innym komputerze wpisz klucz ponownie. Obowiązują limity usługi.
https://www.opensubtitles.com/consumers

Synchronizacja profilu · Argon2id / AES-256-GCM
W menu torrentów utwórz kopię w OneDrive lub Syncthing. Hasło (minimum 12 znaków) nie jest zapisywane. Scal plik .mrtorprofile na drugim komputerze tym samym hasłem, a potem nową wersję na pierwszym. Ręczna synchronizacja obejmuje wygląd, limity, harmonogramy, kategorie, tagi, RSS i torrenty. Domyślnie pozostają lokalne ścieżki. Dane logowania, VPN, WebUI i pliki pozostają lokalne. Używaj zaufanych kopii zawierających adresy RSS i trackerów. Kopie w profile-backups korzystają z tego samego hasła. Przed scaleniem powstanie lokalna kopia. Nowe torrenty zostaną wstrzymane. Aktywne reguły RSS mogą rozpocząć pobieranie. Usunięcia nie są synchronizowane.

Diagnostyka połączeń
Otwórz diagnostykę w menu prędkości. Porównaj port ustawiony i rzeczywisty, TCP/UDP dla IPv4 i IPv6 oraz wyniki UPnP/NAT-PMP. Wpisz WAN IPv4 routera. Zakres 100.64.0.0/10 sugeruje CGNAT, adres prywatny może oznaczać podwójny NAT. Sprawdź przekierowanie u dostawcy VPN. Skopiuj raport bez IP. Pozostaw aktywny torrent. Ponów pomiar i połącz peera z innej sieci. Brak zdarzeń nie dowodzi zamknięcia portu.

Zewnętrzne pobieranie
Tylko dozwolone treści i zaufane programy. Obsługiwane są bezpośrednie pliki HTTPS. W menu importu i eksportu wklej link Internet Archive (/details/…) lub PeerTube (/w/…). Wyświetl pliki, wybierz plik oraz folder i pobierz. Dla yt-dlp wskaż własny yt-dlp.exe. Pojedyncze pliki bez HLS, DRM i łączenia ścieżek. Wyłączone przy ochronie VPN MrTor. Zamknięcie okna nie anuluje pobierania. Programy działają z uprawnieniami użytkownika. Dla MrTor JSON v1 wybierz swój program. Poniżej argumenty i wynik UTF-8.
plugin.exe --mrtor-resolve https://example.org/item
{"version":1,"files":[{"name":"demo.mp4","url":"https://example.org/demo.mp4","size":12345,"label":"720p"}]}

Stan torrentów i dysków
Menu prędkości. SMART zależy od uprawnień i sterowników. Alert po 30 minutach bez seedów i pobierania. SHA-256 czyta pliki tej samej wielkości. TXT zawiera ścieżki lokalne. Sprawdź ścieżki. Bez automatycznego usuwania.

Motywy
W ustawieniach wyglądu wybierz OldSchool lub RetroAmp.

Odtwarzacz
Otwórz audio lub wideo w zakładce Pliki. F11 przełącza pełny ekran. PNG zapisuje klatkę obok filmu. Lista zawiera utwory wybrane do pobrania. Możesz wybrać osadzone ścieżki dźwiękowe i napisy.

Opcjonalna wizualizacja WebGL
Wbudowana wizualizacja działa bez Qt WebEngine. Aby uzyskać efekt płynu, pobierz dodatek w tej samej wersji z sekcji Releases projektu MrTor na GitHubie. Zamknij MrTor klawiszami Ctrl+Q. Rozpakuj archiwum w katalogu zawierającym MrTor-Portable i scal foldery. Uruchom MrTor i odtwórz dźwięk. MrTor zachowuje zgodny moduł podczas aktualizacji. Jeśli potrzebna jest wymiana, zapyta o zgodę na pobranie. Odmowa zachowa obecną wersję.
MrTor-WebGL-2.0.0-Windows-x64.zip
https://github.com/de100x/MrTor/releases
docs/v2/PL/player.md
