MrTor Portable · Windows 10 (1809+) / 11 · x64
English / Русский / Deutsch / Español / Türkçe / Français / Português (Brasil) / Polski / Italiano

Extract the entire ZIP into a writable folder and run MrTor.exe. Keep _internal beside it. No Python installation is needed.

On first launch MrTor uses a supported system language or English. Choose a language under the logo to save it in this profile. WebUI and the browser player use the browser language and have their own selector.

Open a .torrent or paste a magnet link. Check the destination, selected files and available space. New downloads go to Downloads by default. Removing a torrent from the list keeps its files. Deleting files from disk is permanent.

MrTor.exe --add "D:\Downloads\example.torrent"
MrTor.exe --add "magnet:?xt=urn:btih:0123456789abcdef0123456789abcdef01234567"

To move the client, quit with Ctrl+Q and copy the entire folder including Data and Downloads. Keep external files at their original absolute paths. Check paths before resuming. Register startup and magnet links again after moving.

Click the version at the bottom. Automatic checks run daily. Before restarting, MrTor saves progress and pauses and backs up the database in Data/Backups. Only enable Python search plugins you trust.

Architecture and recovery → docs/architecture.md
WebUI / JSON API → docs/web-api.md
[EN] / [RU] → change.txt
MIT · Licenses · https://t.me/MrTor_channel

Select torrents, choose Send over LAN and keep the window open. On the other PC choose Receive over LAN, open the QR image and select a folder. Share the single-use code only with the recipient (5 minutes). Verified pieces are copied. The originals stay on this PC.

Media library
In General, enable automatic sorting before adding torrents. Once all files finish, MrTor sorts movies, shows and music in the completed folder or download folder. Right-click a complete active torrent to preview or undo the last rename. TMDB search is optional and requires a read token.

Cast to TV
In Files, right-click a video and choose Cast to TV. Select a DLNA renderer or Chromecast on the same trusted IPv4 LAN. Keep the dialog open. The selected device receives verified pieces over HTTP as they download. Stop closes the stream. No transcoding.

Scan files for threats
MrTor checks names, file headers and ZIP entries locally when downloads finish. Enable Microsoft Defender in General for antivirus scanning. High risk pauses the torrent. An incomplete scan blocks sorting. Right-click a torrent for the report or a new scan. In Files, VirusTotal sends only the selected file’s SHA-256 with your API key on request. The hash can identify the file. A check mark does not guarantee safety.

VPN · Kill Switch
Connect your VPN first, then select its adapter in Settings → VPN · Kill Switch. The status bar shows binding or blocking. Manual pauses are preserved. Re-select the adapter on a different PC. This is application-level protection, not an OS firewall. Check DNS and split routing separately. Choose a full-tunnel IPv4 VPN adapter. Transfers pause until routing recovers. This mode disables IPv6, RSS, search, updates, external APIs, LAN, casting and remote WebUI access.

MrTor · PWA / Web Push
Open WebUI on your phone over trusted HTTPS. Add it to the Home Screen, then open the installed app and sign in. In Install and notifications, choose completed downloads, errors or security alerts. Enable notifications and try Test notification. Keep MrTor and WebUI running on the PC. Web Push requires Internet access and is disabled by VPN Kill Switch. Signing out removes the subscription on this device.

Telegram
Follow MrTor for release news and tips. Subscribing is optional. https://t.me/MrTor_channel

Create a dedicated bot with @BotFather. Enter numeric IDs separated by commas. Send /start in a private chat. The token is tied to this Windows user. VPN Kill Switch disables the bot. In Settings → Telegram, paste the token locally and enable the bot. /list sends torrent names to Telegram. Use the short ID shown there for pause and resume. Notifications omit names and paths. Keep MrTor running. Re-enter the token after moving to another PC. Do not share the token.
/start · /help · /test
/list 1 · /add magnet:?…
/pause ID · /resume ID
/limit 1024 256 · ↓ ↑ KiB/s
/limit 0 0 · Zero removes the extra cap

RSS assistant
Open Settings → RSS rules → Add → RSS assistant. Enter a description and paste sample titles, one per line. Review the matches, fill the editor, choose the feed, category and folder, then save. The first matching rule wins. Built-in parsing works offline. For optional AI, start Ollama with a local GGUF model and select it in the assistant. Search ranking uses seeds, quality, size and title risk. It does not scan files.
Series “Orbit”, season 2, 1080p, without dubbed

Smart schedule
Enable weekly profiles in Settings. Add days, hours and limits or a pause. For overnight periods select the starting day. The stricter limit wins. Select scheduled mode in the speed menu. Enable games and calls separately. Listed browsers trigger the limit for any microphone use, including dictation. Previous limits return when activity ends. Separate .exe names with commas. Windows detects foreground games and microphone use. Equal times cover the whole day. 0 means unlimited.

Subtitles
OpenSubtitles receives hashes and languages for all active completed videos. Enter an API key. Login is optional. Disabled under VPN protection. Open Settings, enable automatic search and list languages in order (en,fr). One hash match is saved beside the video as Film.en.srt, without overwriting existing files. Check the event log for results. Re-enter the key on a new PC. Service quotas apply.
https://www.opensubtitles.com/consumers

Profile sync · Argon2id / AES-256-GCM
From the torrent list menu create a snapshot in OneDrive or Syncthing. Use at least 12 characters. The password is not stored. On the second PC merge the .mrtorprofile with the same password. Merge the new version on the first PC to bring changes back. Manual sync covers appearance, limits, schedules, categories, tags, RSS and torrents. Local paths are preferred by default. Service credentials, VPN, WebUI and downloaded files stay local. Only use trusted copies. Snapshots contain feed and tracker URLs. Backups in profile-backups use the same password. A local backup is saved before merging. New torrents are paused. Active RSS rules may start downloads. Deletions do not sync.

Connection diagnostics
Open the speed menu → Connection diagnostics. Compare configured and actual ports. Check IPv4 and IPv6 TCP/UDP sockets and UPnP/NAT-PMP results. Enter the router WAN IPv4. The 100.64.0.0/10 range suggests CGNAT. A private IP may indicate double NAT. For VPN check forwarding with the provider. Copy the report without IPs. Keep a torrent active. Restart measurement and connect a peer from another network. No events does not prove a closed port.

External downloaders
Only download permitted content. Run trusted programs only. Direct HTTPS files are supported. Open Import and export → External downloaders. Paste an Internet Archive (/details/…) or PeerTube (/w/…) link. List files, choose a file and folder, then download. For yt-dlp select your own yt-dlp.exe. Single direct files only, without HLS assembly, DRM or track merging. Disabled under MrTor VPN protection. Closing the window does not cancel the download. External programs run with your permissions. For MrTor JSON v1 choose your executable. Arguments and sample UTF-8 stdout follow.
plugin.exe --mrtor-resolve https://example.org/item
{"version":1,"files":[{"name":"demo.mp4","url":"https://example.org/demo.mp4","size":12345,"label":"720p"}]}

Torrent and disk health
Open the report in the speed menu. SMART depends on permissions and drivers. A 30-minute stall without seeds or downloads does not prove a dead torrent. SHA-256 reads equal-sized files. TXT includes local paths. Check paths before cleanup. No automatic deletion.

Themes
Select OldSchool or RetroAmp in appearance settings.

Player
Open audio or video from Files. F11 toggles full screen. PNG saves a frame beside the video. Select album tracks for download to include them in the playlist. Embedded tracks appear in the audio and subtitle menus.

Optional WebGL visualization
The built-in visualizer works without Qt WebEngine. For the fluid effect, download the matching add-on from MrTor Releases on GitHub. Quit MrTor with Ctrl+Q. Extract the archive into the directory containing MrTor-Portable and merge the folders. Start MrTor and play audio. MrTor keeps a compatible module on update. If a replacement is needed, MrTor asks before downloading it. Declining keeps the current version.
MrTor-WebGL-2.0.0-Windows-x64.zip
https://github.com/de100x/MrTor/releases
docs/v2/EN/player.md
