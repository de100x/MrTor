MrTor Portable · Windows 10 (1809+) / 11 · x64
English / Русский / Deutsch / Español / Türkçe / Français / Português (Brasil) / Polski / Italiano

Extrae el ZIP completo en una carpeta con permiso de escritura y ejecuta MrTor.exe. Mantén la carpeta _internal junto al programa. No hace falta instalar Python.

Al iniciarse por primera vez, MrTor usa un idioma del sistema compatible o inglés. La selección bajo el logotipo se guarda en el perfil. La WebUI y el reproductor usan el idioma del navegador y tienen su propio selector.

Abre un archivo .torrent o pega un enlace magnet. Comprueba el destino, los archivos y el espacio disponible. La carpeta predeterminada es Downloads. Quitar el torrent de la lista conserva los archivos. Borrarlos del disco es irreversible.

MrTor.exe --add "D:\Downloads\example.torrent"
MrTor.exe --add "magnet:?xt=urn:btih:0123456789abcdef0123456789abcdef01234567"

Para trasladar el programa, sal con Ctrl+Q y copia toda la carpeta, incluidas Data y Downloads. Conserva las rutas absolutas de los archivos externos. Compruébalas antes de reanudar. Vuelve a registrar el inicio automático y los enlaces magnet.

Pulsa la versión en la parte inferior. Comprobación automática diaria. Antes de reiniciar, MrTor guarda el progreso y las pausas y copia la base de datos en Data/Backups. Activa solo complementos de Python de confianza.

Arquitectura y recuperación → docs/architecture_ES.md
WebUI / JSON API → docs/web-api_ES.md
[EN] / [RU] → change.txt
MIT · Licenses · https://t.me/MrTor_channel

Selecciona los torrents, pulsa «Enviar por LAN» y deja la ventana abierta. En el otro PC, pulsa «Recibir por LAN», abre la imagen del código QR y elige una carpeta. Comparte el código de un solo uso únicamente con el destinatario (5 minutos de validez). Se copian las partes verificadas y se conservan los originales.

Biblioteca multimedia
Activa la clasificación en los ajustes generales antes de añadir torrents. Al completar la descarga, las películas, series y música se organizan en la carpeta de destino o de descargas. Haz clic derecho en un torrent activo y completo para ver la vista previa o deshacer el último cambio de nombre. La búsqueda opcional en TMDB requiere un token de lectura.

Enviar al televisor
En Archivos, haz clic derecho en el vídeo y elige «Enviar al televisor». Selecciona un receptor DLNA o Chromecast en la misma red IPv4 de confianza. Mantén abierta la ventana. Los bloques verificados se envían por HTTP durante la descarga. Detener cierra la transmisión. Sin transcodificación.

Analizar archivos en busca de amenazas
Al finalizar, MrTor comprueba localmente los nombres, cabeceras y entradas ZIP. Activa Microsoft Defender en General. El riesgo alto pausa el torrent y un análisis incompleto bloquea la clasificación. Haz clic derecho para consultar el informe o repetir el análisis. En Archivos, VirusTotal envía a petición solo el SHA-256 con tu clave API. El hash puede identificar el archivo. La marca de verificación no garantiza la seguridad.

VPN · Kill Switch
Conecta la VPN y elige su adaptador en Ajustes → VPN · Kill Switch. La barra de estado indica la vinculación o el bloqueo. Se conservan las pausas manuales. En otro PC vuelve a elegir el adaptador. La protección se limita a MrTor. Revisa el cortafuegos, DNS y las rutas divididas por separado. Elige una VPN IPv4 de túnel completo. Las transferencias se pausan hasta recuperar la ruta. Se desactivan IPv6, RSS, búsqueda, actualizaciones, API externas, LAN, TV y acceso remoto a WebUI.

MrTor · PWA / Web Push
Abre WebUI en el teléfono con HTTPS de confianza. Añádela a la pantalla de inicio, ábrela e inicia sesión. En Instalación y notificaciones elige descargas completadas, errores o alertas de seguridad. Permite las notificaciones y envía una prueba. Mantén MrTor y WebUI activos en el PC. Web Push requiere Internet y se desactiva con VPN Kill Switch. Al cerrar sesión se elimina la suscripción del dispositivo.

Telegram
Sigue a MrTor para recibir novedades y consejos. La suscripción es opcional. https://t.me/MrTor_channel

Crea un bot exclusivo con @BotFather. Separa los ID numéricos con comas. Envía /start en privado. El token está vinculado al usuario de Windows. VPN Kill Switch desactiva el bot. Introduce el token en Ajustes → Telegram y activa el bot. /list envía nombres a Telegram. Usa el ID corto para pausar y reanudar. Las notificaciones no incluyen nombres ni rutas. Mantén MrTor activo. En otro PC vuelve a introducir el token. No lo compartas.
/start · /help · /test
/list 1 · /add magnet:?…
/pause ID · /resume ID
/limit 1024 256 · ↓ ↑ KiB/s
/limit 0 0 · Cero elimina el límite adicional

Asistente RSS
En Ajustes → Reglas RSS → Añadir abre el asistente RSS. Describe la regla y pega un título por línea. Revisa las coincidencias, rellena el editor, comprueba fuente, categoría y carpeta y guarda. Se aplica la primera regla coincidente. El análisis integrado funciona sin conexión. Para la IA opcional inicia Ollama y elige un modelo GGUF local. La búsqueda valora semillas, calidad, tamaño y riesgo del título sin examinar archivos.
Serie «Órbita», temporada 2, 1080p, sin doblaje

Horario inteligente
Activa los perfiles semanales y el modo programado en el menú de velocidad. Añade días, horas y límites o pausa. Si el período cruza la medianoche, elige el día de inicio. Rige el límite más estricto. Activa juegos y llamadas por separado. El dictado en los navegadores indicados también cuenta. Al terminar se restauran los límites. Separa los nombres .exe con comas. Windows detecta juegos en primer plano y el uso del micrófono. Horas iguales indican todo el día. 0 indica sin límite.

Subtítulos
OpenSubtitles recibe los hashes y los idiomas de todos los vídeos activos completados. Se requiere una clave API. Inicio de sesión opcional. Se desactiva con protección VPN. Activa la búsqueda en Ajustes e indica los idiomas (es,en). Se guarda una coincidencia por hash junto al vídeo como Film.es.srt sin sobrescribir archivos. Consulta el registro. En otro PC vuelve a introducir la clave. Se aplican las cuotas del servicio.
https://www.opensubtitles.com/consumers

Sincronizar perfil · Argon2id / AES-256-GCM
Desde el menú de torrents crea una copia en OneDrive o Syncthing. No se guarda la contraseña (mínimo 12 caracteres). Combina el archivo .mrtorprofile en el segundo PC con la misma contraseña y luego la nueva versión en el primero. Se sincronizan manualmente apariencia, límites, horarios, categorías, etiquetas, RSS y torrents. Las rutas locales se conservan por defecto. Credenciales, VPN, WebUI y archivos no se transfieren. Usa solo copias de confianza, pues incluyen URL de RSS y trackers. Las copias en profile-backups usan la misma contraseña. Se crea una copia local antes de combinar. Los torrents nuevos se pausan. Las reglas RSS activas pueden iniciar descargas. No se sincronizan eliminaciones.

Diagnóstico de conexión
Abre el diagnóstico desde el menú de velocidad. Compara los puertos configurado y real, TCP/UDP para IPv4 e IPv6 y los resultados de UPnP/NAT-PMP. Introduce la IPv4 WAN del router. 100.64.0.0/10 sugiere CGNAT y una IP privada puede indicar doble NAT. Consulta la redirección con tu VPN. Puedes copiar el informe sin IP. Mantén un torrent activo. Reinicia la medición y conecta un par desde otra red. Sin eventos no se puede afirmar que el puerto esté cerrado.

Descargas externas
Solo contenido autorizado y programas de confianza. Se admiten archivos HTTPS directos. En Importar y exportar pega un enlace de Internet Archive (/details/…) o PeerTube (/w/…). Muestra los archivos, elige archivo y carpeta y descarga. Para yt-dlp selecciona tu yt-dlp.exe. Archivos individuales sin HLS, DRM ni unión de pistas. Desactivado con protección VPN de MrTor. Cerrar la ventana no cancela la descarga. Los programas usan tus permisos. Para MrTor JSON v1 elige tu ejecutable. Argumentos y salida UTF-8 a continuación.
plugin.exe --mrtor-resolve https://example.org/item
{"version":1,"files":[{"name":"demo.mp4","url":"https://example.org/demo.mp4","size":12345,"label":"720p"}]}

Estado de torrents y discos
Abre el informe en el menú de velocidad. SMART depende de permisos y controladores. Se avisa tras 30 minutos sin semillas ni descarga. SHA-256 lee archivos del mismo tamaño. TXT incluye rutas locales. Revisa las rutas. No hay eliminación automática.

Temas
Elige OldSchool o RetroAmp en los ajustes de apariencia.

Reproductor
Abre audio o vídeo desde Archivos. F11 alterna la pantalla completa. PNG guarda una captura junto al vídeo. La lista incluye las pistas seleccionadas para descarga. Puedes elegir audio y subtítulos integrados.

Visualización WebGL opcional
La visualización integrada funciona sin Qt WebEngine. Para el efecto líquido, descarga el complemento de la misma versión desde Releases de MrTor en GitHub. Cierra MrTor con Ctrl+Q. Extrae el archivo en el directorio que contiene MrTor-Portable y combina las carpetas. Abre MrTor y reproduce audio. MrTor conserva el módulo compatible al actualizar. Si se necesita otro, pide permiso para descargarlo. Si cancelas, conservarás la versión actual.
MrTor-WebGL-2.0.0-Windows-x64.zip
https://github.com/de100x/MrTor/releases
docs/v2/ES/player.md
