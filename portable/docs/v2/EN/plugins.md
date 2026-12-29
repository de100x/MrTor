# External downloaders

Only download permitted content. Run trusted programs only. Direct HTTPS files are supported. Open Import and export → External downloaders. Paste an Internet Archive (/details/…) or PeerTube (/w/…) link. List files, choose a file and folder, then download. For yt-dlp select your own yt-dlp.exe. Single direct files only, without HLS assembly, DRM or track merging. Disabled under MrTor VPN protection. Closing the window does not cancel the download. External programs run with your permissions. For MrTor JSON v1 choose your executable. Arguments and sample UTF-8 stdout follow.
plugin.exe --mrtor-resolve https://example.org/item
{"version":1,"files":[{"name":"demo.mp4","url":"https://example.org/demo.mp4","size":12345,"label":"720p"}]}
