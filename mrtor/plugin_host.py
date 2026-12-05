"""Compatibility host for user-selected qBittorrent search engines."""
import base64
from contextlib import redirect_stdout
from gzip import GzipFile
from html import unescape
from http.cookiejar import CookieJar
from importlib.util import module_from_spec, spec_from_file_location
from io import BytesIO, StringIO
import json
from pathlib import Path
import re
import sys
import tempfile
from types import ModuleType
from typing import NotRequired, TypedDict
from urllib.error import URLError
from urllib.parse import quote_plus, unquote, urlsplit
from urllib.request import HTTPRedirectHandler, HTTPCookieProcessor, HTTPSHandler, Request, build_opener


MAX_BODY = 16 * 1024 * 1024
MAX_RESULTS = 100


class SearchResults(TypedDict):
    name: str
    link: str
    size: str | int | float
    seeds: int
    leech: int
    engine_url: str
    desc_link: NotRequired[str]
    pub_date: NotRequired[int]


def _size(value):
    match = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*([KMGTP]?)(?:i?B)?\s*", str(value), re.I)
    if not match:
        return -1
    amount, suffix = match.groups()
    return min((1 << 63) - 1, round(float(amount) * 1024 ** " KMGTP".index(suffix.upper() or " ")))


class _Redirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if urlsplit(newurl).scheme not in ("http", "https"):
            raise URLError("Unsupported redirect")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _fetch(url, headers=None, data=None, ssl_context=None):
    if urlsplit(url).scheme not in ("http", "https"):
        raise URLError("Unsupported URL")
    opener = build_opener(_Redirect(), HTTPCookieProcessor(CookieJar()), HTTPSHandler(context=ssl_context))
    with opener.open(Request(url, data, {"User-Agent": "MrTor", **(headers or {})}), timeout=8) as response:
        payload = response.read(MAX_BODY + 1)
        charset = response.headers.get_content_charset() or "utf-8"
    if payload[:2] == b"\x1f\x8b":
        with GzipFile(fileobj=BytesIO(payload)) as compressed:
            payload = compressed.read(MAX_BODY + 1)
    if len(payload) > MAX_BODY:
        raise ValueError("Response too large")
    return payload, charset


def _retrieve(url, custom_headers=None, request_data=None, ssl_context=None, unescape_html_entities=True):
    try:
        data, charset = _fetch(url, custom_headers, request_data, ssl_context)
        result = data.decode(charset, errors="replace")
    except (OSError, ValueError, LookupError):
        return ""
    return unescape(result) if unescape_html_entities else result


def _download(url, referer=None, ssl_context=None):
    try:
        data, _ = _fetch(url, {"Referer": referer} if referer is not None else None, ssl_context=ssl_context)
    except (OSError, ValueError):
        return ""
    with tempfile.NamedTemporaryFile(suffix=".torrent", delete=False) as file:
        file.write(data)
    return f"{file.name} {url}"


def _plugin(path, rows):
    helpers = ModuleType("helpers")
    helpers.retrieve_url = _retrieve
    helpers.download_file = _download
    helpers.htmlentitydecode = unescape
    helpers.enable_socks_proxy = lambda enabled: None
    printer = ModuleType("novaprinter")

    def collect(row):
        if len(rows) < MAX_RESULTS:
            rows.append((str(row["name"])[:2048], str(row["link"])[:16384],
                         _size(row.get("size", "")), str(row.get("seeds", ""))[:18]))

    printer.prettyPrinter = collect
    printer.anySizeToBytes = _size
    printer.SearchResults = SearchResults
    sys.modules["helpers"], sys.modules["novaprinter"] = helpers, printer
    sys.path.insert(0, str(path.parent))
    spec = spec_from_file_location(path.stem, path)
    module = module_from_spec(spec)
    sys.modules[path.stem] = module
    spec.loader.exec_module(module)
    return getattr(module, path.stem)()


class Output(StringIO):
    def write(self, text):
        width = max(0, 256 * 1024 - self.tell())
        super().write(text[:width])
        return len(text)


def _execute(request, temporary):
    rows = []
    printed = Output()
    with redirect_stdout(printed):
        plugin = _plugin(Path(request["plugin"]), rows)
        if request["operation"] == "search":
            category = request["category"]
            if category != "all" and category not in getattr(plugin, "supported_categories", ()):
                return {"rows": []}
            query = quote_plus(request["query"])
            if category == "all":
                plugin.search(query)
            else:
                plugin.search(query, category)
        else:
            link = request["link"]
            hook = getattr(plugin, "download_torrent", _download)
            returned = hook(link)
            if isinstance(returned, str):
                print(returned)

    if request["operation"] == "search":
        for line in printed.getvalue().splitlines():
            fields = line.split("|")
            if len(fields) >= 6 and len(rows) < MAX_RESULTS:
                rows.append((unquote(fields[1])[:2048], fields[0][:16384], _size(fields[2]), fields[3][:18]))
        return {"rows": rows}
    for line in reversed(printed.getvalue().splitlines()):
        if line.startswith("magnet:?"):
            return {"magnet": line}
        for name in (line, line.rsplit(" ", 1)[0]):
            try:
                path = (temporary / name).resolve()
                if path.is_relative_to(temporary) and path.is_file() and path.stat().st_size <= MAX_BODY:
                    return {"torrent": base64.b64encode(path.read_bytes()).decode("ascii")}
            except OSError:
                continue
    raise ValueError("Missing .torrent output")


def main(request_path, response_path):
    temporary = Path(response_path).parent.resolve()
    tempfile.tempdir = str(temporary)
    try:
        result = _execute(json.loads(Path(request_path).read_text(encoding="utf-8")), temporary)
    except ModuleNotFoundError as exc:
        result = {"missing": str(exc.name)[:120]}
    except Exception as exc:
        result = {"error": type(exc).__name__}
    Path(response_path).write_text(json.dumps(result), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(*sys.argv[1:]))
