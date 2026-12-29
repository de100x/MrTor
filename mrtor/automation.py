from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from time import monotonic
from urllib.error import URLError
from urllib.parse import urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

import regex
from defusedxml import ElementTree

from . import __version__
from .config import Rule


MAX_TORRENT = 16 * 1024 * 1024
MAX_FEED = 4 * 1024 * 1024


@dataclass(frozen=True)
class FeedMatch:
    identifier: str
    title: str
    link: str
    category: str
    path: str
    finish_folder: str = ""
    finish_name: str = ""
    revision: str = ""


def read_torrent(path: Path) -> bytes:
    with path.open("rb") as stream:
        content = stream.read(MAX_TORRENT + 1)
    if len(content) > MAX_TORRENT:
        raise ValueError("Файл .torrent больше 16 МиБ")
    return content


def is_web(url: str) -> bool:
    parts = urlsplit(url)
    return parts.scheme in ("http", "https") and bool(parts.hostname)


class WebRedirect(HTTPRedirectHandler):
    def __init__(self, stay_on_origin=False):
        self.stay_on_origin = stay_on_origin

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not is_web(newurl):
            raise URLError("Разрешены перенаправления только по HTTP(S)")
        if self.stay_on_origin and urlsplit(req.full_url)[:2] != urlsplit(newurl)[:2]:
            raise URLError("Поисковый запрос перенаправлен на другой сервер")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch(url: str, limit: int, *, stay_on_origin=False) -> tuple[bytes, str]:
    if not is_web(url):
        raise ValueError("Укажите адрес HTTP(S)")
    request = Request(url, headers={"User-Agent": f"MrTor/{__version__}", "Accept-Encoding": "identity"})
    deadline = monotonic() + 20
    with build_opener(WebRedirect(stay_on_origin)).open(request, timeout=8) as response:
        data = bytearray()
        while monotonic() < deadline:
            chunk = response.read1(min(65536, limit + 1 - len(data)))
            if not chunk:
                return bytes(data), response.geturl()
            data.extend(chunk)
            if len(data) > limit:
                raise ValueError("Ответ превышает допустимый размер")
        raise TimeoutError("Превышено время чтения ответа")


def torrent_from_url(url: str) -> bytes:
    return fetch(url, MAX_TORRENT)[0]


def parse_feed(data: bytes, base: str, rules: list[Rule]) -> list[FeedMatch]:
    root = ElementTree.fromstring(data)
    compiled = [(rule, regex.compile(rule.include, regex.IGNORECASE) if rule.include else None,
                 regex.compile(rule.exclude, regex.IGNORECASE) if rule.exclude else None)
                for rule in rules if rule.enabled]
    results = []
    for entry in root.iter():
        if entry.tag.rsplit("}", 1)[-1] not in ("entry", "item"):
            continue
        fields = {}
        links = []
        for child in entry:
            tag = child.tag.rsplit("}", 1)[-1].lower()
            content = (child.text or "").strip()
            fields[tag] = content
            href = child.get("url") or child.get("href") or content
            if tag in ("link", "enclosure", "magneturi") and href:
                url = urljoin(base, href)
                if url.startswith("magnet:?"):
                    links.append((0, url))
                elif is_web(url) and (tag == "enclosure" or child.get("rel") == "enclosure"
                                      or child.get("type") == "application/x-bittorrent"
                                      or urlsplit(url).path.lower().endswith(".torrent")):
                    links.append((1, url))
        if not links:
            continue
        _, link = min(links, key=lambda item: item[0])
        title = fields.get("title", "")[:2048]
        item_id = sha256((fields.get("guid") or fields.get("id") or link).encode()).hexdigest()
        for rule, include, exclude in compiled:
            if include and not include.search(title, timeout=0.025):
                continue
            if exclude and exclude.search(title, timeout=0.025):
                continue
            results.append(FeedMatch(item_id, title, link, rule.category, rule.path, rule.finish_folder, rule.finish_name,
                                     fields.get("updated") or fields.get("pubdate", "")))
            break
    return results


def poll_feed(url: str, rules: list[Rule]) -> list[FeedMatch]:
    data, final = fetch(url, MAX_FEED)
    return parse_feed(data, final, rules)
