# MrTor · Arquitectura y recuperación

La ventana de PySide6 envía órdenes a un hilo de trabajo que gestiona la sesión de libtorrent y guarda los ajustes y el estado de los torrents en SQLite. La tabla muestra instantáneas del estado. La WebUI envía solicitudes al mismo hilo.

```text
PySide6 (window.py) ──┐
                      ├─ worker.py ─ engine.py ─ libtorrent
WebUI (web.py) ───────┘                 │
                                    storage.py ─ SQLite
```

## Data / Downloads

El perfil contiene prioridades, rutas y datos de reanudación. Su copia de seguridad no incluye los archivos descargados. Cópialos aparte. Si se interrumpe un traslado, revisa ambas carpetas antes de verificar el torrent.

Para trasladar el programa, sal con Ctrl+Q y copia toda la carpeta, incluidas Data y Downloads. Conserva las rutas absolutas de los archivos externos. Compruébalas antes de reanudar. Vuelve a registrar el inicio automático y los enlaces magnet.

## MrTor-update.json · SHA-256

Busca actualizaciones al pie de la ventana. Antes de reiniciar, MrTor guarda el progreso y las pausas y copia la base de datos en Data/Backups. Activa solo complementos de Python de confianza.

[WebUI / JSON API](web-api_ES.md) · [README](../README_ES.txt)
