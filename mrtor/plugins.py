import base64
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

import libtorrent as lt

from .automation import is_web
from .search import SearchResult, _number


def _call(plugin, operation, **inputs):
    path = Path(plugin.path).expanduser().resolve()
    if path.suffix.casefold() != ".py" or not path.is_file():
        raise ValueError("Файл поискового плагина недоступен")
    with TemporaryDirectory(prefix="mrtor-plugin-") as directory:
        root = Path(directory)
        request, response = root / "request.json", root / "response.json"
        request.write_text(json.dumps({"plugin": str(path), "operation": operation, **inputs}), encoding="utf-8")
        if plugin.python:
            interpreter = Path(plugin.python).expanduser().absolute()
            if not interpreter.is_file():
                raise ValueError("Указанный интерпретатор Python недоступен")
            args = [str(interpreter), "-I", str(Path(__file__).with_name("plugin_host.py"))]
        elif getattr(sys, "frozen", False):
            args = [sys.executable, "--mrtor-plugin-worker"]
        else:
            args = [sys.executable, "-I", str(Path(__file__).with_name("plugin_host.py"))]
        try:
            subprocess.run([*args, str(request), str(response)], cwd=root, stdin=subprocess.DEVNULL,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30, check=True,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            if response.stat().st_size > 24 * 1024 * 1024:
                raise ValueError
            result = json.loads(response.read_text(encoding="utf-8"))
        except subprocess.TimeoutExpired as exc:
            raise ValueError("Время ожидания поискового плагина истекло") from exc
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            raise ValueError("Не удалось выполнить поисковый плагин") from exc
    if result.get("missing"):
        raise ValueError(f"Модуль Python плагина недоступен. {result['missing']}")
    if result.get("error"):
        raise ValueError(f"Ошибка поискового плагина. {result['error']}")
    return result


def search_plugin(plugin, query, category):
    hits = []
    seen = set()
    for title, link, size, seeds in _call(plugin, "search", query=query, category=category)["rows"]:
        try:
            allowed = link.startswith("magnet:?") or is_web(link)
        except ValueError:
            allowed = False
        if allowed and title and link not in seen:
            seen.add(link)
            hits.append(SearchResult(title, plugin.name, link, size if size >= 0 else None, _number(seeds),
                                     plugin.name))
    return hits


def download_plugin(plugin, link):
    result = _call(plugin, "download", link=link)
    try:
        if "magnet" in result:
            magnet = result["magnet"]
            lt.parse_magnet_uri(magnet)
            return magnet
        payload = base64.b64decode(result["torrent"], validate=True)
        lt.torrent_info(payload)
        return payload
    except (KeyError, RuntimeError, ValueError) as exc:
        raise ValueError("Плагин не вернул корректный .torrent или magnet") from exc
