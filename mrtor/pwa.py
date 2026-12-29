from functools import lru_cache
import json
from pathlib import Path


@lru_cache(maxsize=3)
def icon(size):
    from PySide6.QtCore import QBuffer, QIODevice, Qt
    from PySide6.QtGui import QImage
    logo = QImage(str(Path(__file__).resolve().parent.parent / "MrTor-logo.png"))
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    if not logo.scaled(size, size, Qt.AspectRatioMode.KeepAspectRatio,
                       Qt.TransformationMode.SmoothTransformation).save(buffer, "PNG"):
        raise OSError("PWA icon")
    return bytes(buffer.data())


def asset(path):
    if path == "/manifest.webmanifest":
        return "application/manifest+json", json.dumps({
            "name": "MrTor", "short_name": "MrTor", "id": "/", "scope": "/", "start_url": "/",
            "display": "standalone", "theme_color": "#10141d", "background_color": "#10141d",
            "icons": [{"src": f"/icon-{n}.png", "sizes": f"{n}x{n}", "type": "image/png"}
                      for n in (192, 512)]
        }).encode()
    if path in ("/icon-180.png", "/icon-192.png", "/icon-512.png"):
        return "image/png", icon(int(path[6:9]))
    if path in ("/pwa.js", "/sw.js"):
        return "text/javascript; charset=utf-8", Path(__file__).with_name(path[1:]).read_bytes()
    return None
