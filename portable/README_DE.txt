MrTor Portable · Windows 10 (1809+) / 11 · x64
English / Русский / Deutsch / Español / Türkçe / Français / Português (Brasil) / Polski / Italiano

Das gesamte ZIP-Archiv in einen beschreibbaren Ordner entpacken und MrTor.exe starten. Der Ordner _internal muss neben der Anwendung bleiben. Python ist nicht erforderlich.

Beim ersten Start verwendet MrTor eine unterstützte Systemsprache oder Englisch. Die Auswahl unter dem Logo wird im Profil gespeichert. WebUI und Player nutzen die Browsersprache und haben eine eigene Sprachauswahl.

Eine .torrent-Datei öffnen oder einen Magnet-Link einfügen. Ziel, Dateien und freien Speicher prüfen. Der Standardordner ist Downloads. Beim Entfernen aus der Liste bleiben die Dateien erhalten. Das Löschen vom Datenträger ist endgültig.

MrTor.exe --add "D:\Downloads\example.torrent"
MrTor.exe --add "magnet:?xt=urn:btih:0123456789abcdef0123456789abcdef01234567"

Vor dem Umzug mit Ctrl+Q beenden und den gesamten Ordner samt Data und Downloads kopieren. Absolute Pfade externer Dateien beibehalten und vor dem Fortsetzen prüfen. Autostart und Magnet-Links erneut registrieren.

Unten auf die Version klicken. Automatische Prüfung einmal täglich. Vor dem Neustart speichert MrTor Fortschritt und Pausen und sichert die Datenbank unter Data/Backups. Nur vertrauenswürdige Python-Plugins aktivieren.

Architektur und Wiederherstellung → docs/architecture_DE.md
WebUI / JSON API → docs/web-api_DE.md
[EN] / [RU] → change.txt
MIT · Licenses · https://t.me/MrTor_channel

Torrents auswählen, „Im LAN senden“ wählen und das Fenster offen lassen. Auf dem zweiten PC „Im LAN empfangen“ wählen, das QR-Bild öffnen und einen Ordner auswählen. Den Einmalcode nur dem Empfänger geben (5 Minuten gültig). Geprüfte Teile werden kopiert. Die Originale bleiben erhalten.

Mediathek
Aktivieren Sie die Sortierung unter Allgemein vor dem Hinzufügen. Nach dem vollständigen Download werden Filme, Serien und Musik im Ziel- oder Downloadordner sortiert. Ein Rechtsklick auf einen vollständigen aktiven Torrent öffnet die Vorschau oder macht die letzte Umbenennung über das Menü rückgängig. Die optionale TMDB-Suche erfordert ein Lesetoken.

Auf TV übertragen
Unter Dateien mit der rechten Maustaste auf ein Video klicken und „Auf TV übertragen“ wählen. Einen DLNA-Empfänger oder Chromecast im selben vertrauenswürdigen IPv4-Netz auswählen. Fenster offen lassen. Geprüfte Teile werden beim Download über HTTP übertragen. Stoppen beendet den Stream. Keine Transkodierung.

Dateien auf Bedrohungen prüfen
MrTor prüft nach dem Download Namen, Dateiköpfe und ZIP-Einträge lokal. Microsoft Defender lässt sich unter Allgemein aktivieren. Hohes Risiko pausiert den Torrent, unvollständige Prüfungen blockieren die Sortierung. Rechtsklick für Bericht oder neue Prüfung. Unter Dateien sendet VirusTotal auf Wunsch nur den SHA-256-Wert mit Ihrem API-Schlüssel. Der Hash kann die Datei identifizieren. Ein Häkchen garantiert keine Sicherheit.

VPN · Kill Switch
VPN verbinden und unter Einstellungen → VPN · Kill Switch den Adapter wählen. Die Statusleiste zeigt Bindung oder Sperre an. Manuelle Pausen bleiben erhalten. Auf einem anderen PC den Adapter erneut wählen. Der Schutz gilt für MrTor. Firewall, DNS und geteilte Routen separat prüfen. IPv4-VPN mit vollständigem Tunnel wählen. Bei Routenausfall pausieren Transfers bis zur Wiederherstellung. IPv6, RSS, Suche, Updates, externe APIs, LAN, TV und WebUI-Fernzugriff sind deaktiviert.

MrTor · PWA / Web Push
WebUI auf dem Telefon über vertrauenswürdiges HTTPS öffnen, zum Startbildschirm hinzufügen, dort öffnen und anmelden. Unter Installation und Benachrichtigungen abgeschlossene Downloads, Fehler oder Sicherheitsmeldungen auswählen. Benachrichtigungen erlauben und testen. MrTor und WebUI auf dem PC laufen lassen. Web Push benötigt Internet und ist mit VPN Kill Switch deaktiviert. Abmelden entfernt das Geräteabo.

Telegram
Folgen Sie MrTor für Neuigkeiten und Tipps. Das Abonnement ist freiwillig. https://t.me/MrTor_channel

Mit @BotFather einen eigenen Bot erstellen. Numerische IDs durch Kommas trennen. Im privaten Chat /start senden. Das Token ist an den Windows-Benutzer gebunden. VPN Kill Switch deaktiviert den Bot. Unter Einstellungen → Telegram das Token lokal eingeben und den Bot aktivieren. /list sendet Torrent-Namen an Telegram. Die kurze ID dient zum Pausieren und Fortsetzen. Benachrichtigungen enthalten weder Namen noch Pfade. MrTor geöffnet lassen. Auf einem anderen PC das Token erneut eingeben. Token geheim halten.
/start · /help · /test
/list 1 · /add magnet:?…
/pause ID · /resume ID
/limit 1024 256 · ↓ ↑ KiB/s
/limit 0 0 · Null entfernt das zusätzliche Limit

RSS-Assistent
Einstellungen → RSS-Regeln → Hinzufügen → RSS-Assistent öffnen. Beschreibung und je einen Testtitel pro Zeile eingeben. Treffer prüfen, Editor ausfüllen, Feed, Kategorie und Ordner prüfen und speichern. Die erste passende Regel gilt. Die integrierte Analyse läuft offline. Optional Ollama mit einem lokalen GGUF-Modell starten und auswählen. Die Suche bewertet Seeds, Qualität, Größe und Titelrisiko, ohne Dateien zu scannen.
Serie „Orbit“, Staffel 2, 1080p, ohne Dub

Intelligenter Zeitplan
Wochenprofile in den Einstellungen aktivieren. Tage, Zeiten und Limits oder Pause wählen. Über Mitternacht zählt der Starttag. Das strengere Limit gilt. Im Geschwindigkeitsmenü den Zeitplan wählen. Spiele und Anrufe separat aktivieren. Auch Diktieren im gelisteten Browser zählt. Danach gelten wieder die vorherigen Limits. EXE-Namen durch Kommas trennen. Windows erkennt Spiele im Vordergrund und Mikrofonnutzung. Gleiche Zeiten gelten ganztägig. 0 bedeutet unbegrenzt.

Untertitel
OpenSubtitles erhält Hashes und Sprachen für alle aktiven fertigen Videos. API-Schlüssel erforderlich, Anmeldung optional. Bei VPN-Schutz deaktiviert. In den Einstellungen die Suche aktivieren und Sprachen angeben (de,en). Ein Hash-Treffer wird als Film.de.srt neben dem Video gespeichert. Bestehende Dateien bleiben erhalten. Ergebnisse stehen im Protokoll. Auf einem neuen PC Schlüssel erneut eingeben. Dienstlimits gelten.
https://www.opensubtitles.com/consumers

Profilsynchronisierung · Argon2id / AES-256-GCM
Im Torrent-Menü eine Kopie in OneDrive oder Syncthing erstellen. Das Passwort (mindestens 12 Zeichen) wird nicht gespeichert. Auf dem zweiten PC die .mrtorprofile-Datei mit demselben Passwort zusammenführen. Für den Rückweg die neue Version am ersten PC öffnen. Manuell übertragen werden Darstellung, Limits, Zeitpläne, Kategorien, Tags, RSS und Torrents. Standardmäßig bleiben lokale Pfade erhalten. Zugangsdaten, VPN, WebUI und Dateien bleiben lokal. Nur vertraute Kopien verwenden. Sie enthalten RSS- und Tracker-URLs. Sicherungen in profile-backups nutzen dasselbe Passwort. Vor dem Zusammenführen wird eine lokale Sicherung erstellt. Neue Torrents pausieren. Aktive RSS-Regeln können Downloads starten. Löschungen werden nicht übertragen.

Verbindungsdiagnose
Im Geschwindigkeitsmenü die Verbindungsdiagnose öffnen. Soll- und Ist-Port, TCP/UDP für IPv4 und IPv6 sowie UPnP/NAT-PMP prüfen. WAN-IPv4 des Routers eingeben. 100.64.0.0/10 deutet auf CGNAT hin, private Adressen auf mögliches doppeltes NAT. Bei VPN Weiterleitung beim Anbieter prüfen. Bericht ohne IPs kopieren. Torrent aktiv lassen. Messung neu starten und Peer aus anderem Netz verbinden. Keine Ereignisse beweisen keinen geschlossenen Port.

Externe Downloader
Nur erlaubte Inhalte und vertrauenswürdige Programme verwenden. Direkte HTTPS-Dateien werden unterstützt. Unter Import und Export eine Internet Archive- (/details/…) oder PeerTube-Adresse (/w/…) einfügen. Dateien anzeigen, Datei und Ordner wählen und herunterladen. Für yt-dlp die selbst installierte yt-dlp.exe wählen. Einzeldateien ohne HLS, DRM oder Spurzusammenführung. Bei MrTor-VPN-Schutz deaktiviert. Schließen bricht den Download nicht ab. Programme laufen mit Benutzerrechten. Für MrTor JSON v1 eigene Programmdatei wählen. Argumente und UTF-8-Ausgabe folgen.
plugin.exe --mrtor-resolve https://example.org/item
{"version":1,"files":[{"name":"demo.mp4","url":"https://example.org/demo.mp4","size":12345,"label":"720p"}]}

Torrent- und Laufwerkszustand
Im Geschwindigkeitsmenü öffnen. SMART hängt von Rechten und Treibern ab. 30 Minuten ohne Seeder und Download sind ein Hinweis. SHA-256 liest gleich große Dateien. TXT enthält lokale Pfade. Pfade prüfen. Keine automatische Löschung.

Designs
OldSchool oder RetroAmp in den Darstellungseinstellungen auswählen.

Player
Unter Dateien Audio oder Video öffnen. F11 schaltet das Vollbild um. PNG speichert ein Bild neben dem Video. Zum Download ausgewählte Titel bilden die Wiedergabeliste. Eingebettete Tonspuren und Untertitel sind auswählbar.

Optionale WebGL-Visualisierung
Die integrierte Anzeige funktioniert ohne Qt WebEngine. Für den Flüssigkeitseffekt das passende Zusatzpaket unter MrTor Releases auf GitHub herunterladen. MrTor mit Ctrl+Q beenden. Das Archiv im übergeordneten Verzeichnis von MrTor-Portable entpacken und die Ordner zusammenführen. MrTor starten und Musik abspielen. MrTor übernimmt das kompatible Modul beim Update. Ist ein Ersatz nötig, fragt MrTor vor dem Download. Bei Ablehnung bleibt die aktuelle Version erhalten.
MrTor-WebGL-2.0.0-Windows-x64.zip
https://github.com/de100x/MrTor/releases
docs/v2/DE/player.md
