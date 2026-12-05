from dataclasses import dataclass
from http.client import HTTPException
from urllib.error import HTTPError
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit

from defusedxml import ElementTree
from defusedxml.common import DefusedXmlException
import libtorrent as lt

from .automation import MAX_FEED, fetch, is_web, torrent_from_url
from .config import SearchSource


MAX_RESULTS = 100
SEARCH_PARAMETERS = {"t", "q", "offset", "limit", "o", "apikey"}
CATEGORIES = (("all", "Все категории"), ("anime", "Аниме"), ("books", "Книги"), ("games", "Игры"),
              ("movies", "Фильмы"), ("music", "Музыка"), ("pictures", "Изображения"),
              ("software", "Программы"), ("tv", "Сериалы"))
TORZNAB_CATEGORIES = {"anime": "5070", "books": "7000", "games": "1000,4050", "movies": "2000",
                      "music": "3000", "software": "4000", "tv": "5000"}


@dataclass(frozen=True)
class SearchResult:
    title: str
    provider: str
    link: str
    size: int | None
    seeds: int | None
    plugin: str = ""


def validate_search_url(url):
    parts = urlsplit(url)
    if (not is_web(url) or parts.username is not None or parts.fragment or parts.port == 0
            or any(key.casefold() == "apikey" for key, _ in parse_qsl(parts.query, keep_blank_values=True))):
        raise ValueError("Укажите URL Torznab без ключа API. Введите ключ в отдельное поле.")
    return parts


def _request_url(source, query, category="all"):
    endpoint = validate_search_url(source.url)
    parameters = [(key, value) for key, value in parse_qsl(endpoint.query, keep_blank_values=True)
                  if key.casefold() not in SEARCH_PARAMETERS]
    parameters.extend((("t", "search"), ("q", query), ("o", "xml"), ("limit", str(MAX_RESULTS))))
    if category in TORZNAB_CATEGORIES:
        parameters = [(key, value) for key, value in parameters if key.casefold() != "cat"]
        parameters.append(("cat", TORZNAB_CATEGORIES[category]))
    if source.api_key:
        parameters.append(("apikey", source.api_key))
    return endpoint._replace(query=urlencode(parameters)).geturl()


def _number(text):
    return int(text) if text and len(text) <= 19 and text.isascii() and text.isdecimal() else None


def _parse_results(data, base, provider):
    root = ElementTree.fromstring(data)
    if root.tag == "error":
        code = _number(root.get("code"))
        raise ValueError(f"Индексатор отклонил запрос. Код {code if code is not None else '—'}.")
    channel = root.find("./channel")
    if root.tag != "rss" or channel is None:
        raise ValueError("Индексатор вернул ответ в неподдерживаемом формате.")
    results = []
    seen = set()
    for item in channel.findall("item"):
        title = item.findtext("title", "").strip()[:2048]
        attributes = {field.get("name"): field.get("value") for field in item
                      if field.tag == "{http://torznab.com/schemas/2015/feed}attr"}
        enclosure = item.find("enclosure")
        candidates = [attributes.get("magneturl"), enclosure.get("url") if enclosure is not None else None]
        link = item.findtext("link", "").strip()
        try:
            if link.startswith("magnet:?") or urlsplit(link).path.lower().endswith(".torrent"):
                candidates.append(link)
        except ValueError:
            pass
        for candidate in filter(None, candidates):
            try:
                url = urljoin(base, candidate)
                if len(url) <= 16_384 and (url.startswith("magnet:?") or is_web(url) and urlsplit(url).username is None):
                    break
            except ValueError:
                continue
        else:
            continue
        if not title or url in seen:
            continue
        seen.add(url)
        results.append(SearchResult(title, provider, url, _number(attributes.get("size")),
                                    _number(attributes.get("seeders"))))
        if len(results) >= MAX_RESULTS:
            break
    return results


def search_torznab(source: SearchSource, query: str, category="all"):
    if category == "pictures":
        return []
    try:
        data, base = fetch(_request_url(source, query, category), MAX_FEED, stay_on_origin=True)
        return _parse_results(data, base, source.name)
    except HTTPError as exc:
        raise ValueError(f"Индексатор вернул HTTP {exc.code}.") from None
    except (OSError, HTTPException, ElementTree.ParseError, DefusedXmlException):
        raise ValueError("Не удалось получить результаты Torznab.") from None


def prepare_search_result(link):
    try:
        if link.startswith("magnet:?"):
            lt.parse_magnet_uri(link)
            return link
        payload = torrent_from_url(link)
        lt.torrent_info(payload)
        return payload
    except (OSError, HTTPException, RuntimeError, ValueError):
        raise ValueError("Не удалось открыть раздачу из результатов поиска.") from None
