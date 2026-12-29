"""Turn literal constraints into a bounded RSS title filter, never executable model output."""
from dataclasses import dataclass
from http.client import HTTPConnection
import json
from math import log2
import re

import regex

from .threats import inspect_name

SPACE = r"[\s._–—-]+"
QUALITY = r"(?<!\w)(2160p?|1080p?|720p?|480p?|4k|uhd|full[ .-]?hd|fhd)(?!\w)"
SEASON = r"(?<!\w)(?:сезон|season|staffel|temporada|saison|stagione|sezon|s)\s*0*(\d{1,3})(?!\d)"
EPISODE = r"(?<![^\W\d_])(?:серия|эпизод|episode|episodio|épisode|folge|odcinek|bölüm|e)\s*0*(\d{1,4})(?!\w)"
NEG = r"(?<!\w)(?:без|кроме|исключи(?:ть)?|не включать|исключая|without|exclude|except|no|ohne|außer|sin|sans|senza|sem|bez|hariç)(?!\w)"
DUB = r"дубляж(?:а|ем)?|дублированн\w*|dub(?:bed|bingu?)?|doblaje|synchronisiert|doublage|dublagem|doppiaggio|dublaj"
PREFIX = r"^(?:(?:пожалуйста|скачивай|скачать|скачай|качай|загружай|добавь|новые|все|серии|выпуски|сериал(?:а)?|фильм|аниме|download|please|show|series|episodes?|of|the series|serie|série|serial|dizi|загружать)\s+)+"
STOP = r"(?:только|и|в|качестве|с|из|на|для|only|in|at|quality|with|and|und|en|de|em|ve|все|новые|серии|серия|выпуски)"
QUOTES = r'["«“„]([^"»”“]{1,140})["»”“]'
FILTERS = {
    "trailer": r"(?:trailer\w*|трейлер\w*|тизер\w*|teaser\w*)",
    "cam": r"(?:cam|camrip|hdcam|telesync|экранк\w*)",
    "1080p": r"(?:1080p?|full[\s.-]?hd|fhd)",
    "2160p": r"(?:2160p?|4k|uhd)",
    "720p": r"720p?", "480p": r"480p?",
    "dub": r"(?:дубляж\w*|дублирован\w*|dub(?:bed|bingu?)?|dublaj|doblaje|synchronisiert|doublage|dublagem|doppiaggio)",
    "web-dl": r"web[\s._-]?dl", "hevc": r"(?:[hx][ .]?265|hevc)",
    "h264": r"(?:[hx][ .]?264|avc)", "hdr": r"hdr(?:10\+?)?",
}


@dataclass(frozen=True)
class Draft:
    include: str
    exclude: str
    required: tuple
    rejected: tuple
    category: str = ""
    feed: str = ""

    def matches(self, title):
        return bool(regex.search(self.include, title[:2048], regex.I, timeout=.025) and
                    not (self.exclude and regex.search(self.exclude, title[:2048], regex.I, timeout=.025)))


def normalized(term):
    value = term.lower().strip()
    if re.fullmatch(FILTERS["trailer"], value):
        return "trailer"
    if re.fullmatch(FILTERS["cam"], value):
        return "cam"
    if re.fullmatch(QUALITY, value):
        if value in ("4k", "uhd", "2160", "2160p"):
            return "2160p"
        return value.rstrip("p")+"p" if value[0].isdigit() else "1080p"
    if re.fullmatch(DUB, value):
        return "dub"
    if re.fullmatch(r"[hx][ .]?265", value):
        return "hevc"
    if re.fullmatch(r"[hx][ .]?264|avc", value):
        return "h264"
    return value


def literal(text):
    return SPACE.join(regex.escape(word) for word in text.split())


def pattern(term, title=False):
    key = normalized(term)
    if not title and key in FILTERS:
        value = FILTERS[key]
    elif not title and re.fullmatch(r"s\d{1,3}", key):
        return rf"(?<![^\W_])(?:s|season|сезон|staffel|temporada|saison|stagione|sezon)[ ._-]*0*{int(key[1:])}(?!\d)"
    elif not title and re.fullmatch(r"e\d{1,4}", key):
        return rf"(?<![^\W\d_])(?:e|episode|серия|эпизод|folge|episodio|épisode|odcinek|bölüm)[ ._-]*0*{int(key[1:])}(?!\d)"
    else:
        value = literal(term)
    return r"(?<![^\W_])" + value + r"(?![^\W_])"


def build(title, include, exclude, category="", feed=""):
    if not isinstance(title, str) or not isinstance(include, list) or not isinstance(exclude, list):
        raise ValueError
    if len(include)+len(exclude) > 18 or len(title) > 140 or any(
            not isinstance(s, str) or not s.strip() or len(s)>72 for s in include+exclude):
        raise ValueError
    title = title.strip()
    inc = tuple(dict.fromkeys(map(normalized, include)))
    exc = tuple(dict.fromkeys(map(normalized, exclude)))
    if not re.search(r"[^\W_]", title) or set(inc) & set(exc) or normalized(title) in exc:
        raise ValueError
    if len(set(inc) & {"1080p","720p","2160p","480p"}) > 1:
        raise ValueError
    parts = [pattern(title, True)] + [pattern(x) for x in inc]
    expression = "(?s)\\A" + "".join("(?=.*"+part+")" for part in parts)
    rejected = "|".join(pattern(x) for x in exc)
    if max(len(expression),len(rejected)) > 4096:
        raise ValueError
    return Draft(expression, rejected, (title, *inc), exc, category, feed)


def routing(text, categories, feeds):
    if len(text)>512 or not text.strip():
        raise ValueError
    title = ""
    quoted = re.search(QUOTES, text)
    if quoted and not re.search(r"(?:категори[яюи]|лент[аы]|category|feed)\s*[:=]?\s*$", text[:quoted.start()], re.I):
        title = quoted[1]
        text = text[:quoted.start()]+"\x00"+text[quoted.end():]
    selected = []
    for label, options in ((r"(?:в\s+)?категори[яюи]|category|kategorie|categor[ií]a|catégorie|kategoria|kategori",
                            [(n,n) for n in categories]),
                           (r"(?:из\s+)?лент[аы]|feed|quelle|fuente|flux|fonte|kanał|kaynak", feeds)):
        match = re.search(r"(?:^|[,;]\s*|\s+)(?:"+label+r")(?:\s*[:=]\s*|\s+)([^,;]+)",text,re.I)
        value = ""
        if match:
            name = match[1].strip(' ."«»').casefold()
            matches = [v for k,v in options if k and k.casefold()==name]
            if len(matches)!=1:
                raise ValueError
            value = matches[0]
            text = text[:match.start()]+text[match.end():]
        selected.append(value)
    return text, title, selected


def parse(text, categories=(), feeds=()):
    text, title, selected = routing(text, categories, feeds)
    text = text.replace("\x00", " ")
    text = re.sub(r"(?<!\w)(\d{1,3})(?:-?й)?\s+сезон\b",r" сезон \1 ",text,flags=re.I)
    text = re.sub(r"(?<!\w)(?<!сезон )(\d{1,3})(?:-?я)?\s+серия\b",r" серия \1 ",text,flags=re.I)
    chunks = re.split(NEG, text, flags=re.I)
    positive = chunks[0]
    required, rejected = [], []
    def extract(content, target):
        for expr, prefix in ((QUALITY,""), (SEASON,"s"), (EPISODE,"e"),
                (r"(?<!\w)(?:"+DUB+r"|web[ .-]?dl|[hx][ .]?26[45]|hevc|hdr|avc)(?!\w)", "")):
            def take(m):
                value = prefix + str(int(m[1])) if prefix else m[0]
                target.append("web-dl" if re.fullmatch(r"web[ .-]?dl", value, re.I) else value)
                return " "
            content = re.sub(expr, take, content, flags=re.I)
        return content
    positive = extract(positive,required)
    for chunk in chunks[1:]:
        rest = extract(chunk,rejected)
        for word in re.split(r"[,;+]|\s+(?:и|and|und|y|et|e|i|ve)\s+",rest,flags=re.I):
            word = word.strip(' ."«»')
            if word and not re.fullmatch(STOP,word,re.I):
                rejected.append(word)
    if len(chunks)>1 and not rejected:
        raise ValueError
    rest = re.sub(PREFIX, "", positive.strip()+" ", flags=re.I)
    for part in re.split("[,;]",rest):
        part = re.sub(r"\s+", " ", part).strip(" .")
        part = re.sub(r"(?:\s+"+STOP+r")+$", "", part, flags=re.I)
        if not part or re.fullmatch(STOP,part,re.I):
            continue
        if not title:
            title = part
        else:
            required.append(part)
    return build(title,required,rejected,*selected)


def rank(hit):
    """Prefer available releases; use title hints only, never infer file safety."""
    quality = re.search(QUALITY, hit.title, re.I)
    pixels = {"2160p":4,"1080p":3,"720p":2,"480p":1}.get(normalized(quality[0]),0) if quality else 0
    seeds = max(0,hit.seeds or 0)
    size = max(0,hit.size or 0)
    risk = inspect_name(hit.title)
    score = 5*min(10,log2(seeds+1)) + pixels*6
    if size:
        score -= min(12,log2(1+size/2**30)*2)
        if pixels and size < 2**20:
            score -= 20
    if hit.seeds == 0:
        score -= 22
    return round(score) - (100 if risk else 0)


def request_local(path, data=None):
    connection = HTTPConnection("127.0.0.1",11434,timeout=45 if data else 3)
    try:
        connection.request("POST" if data else "GET",path,json.dumps(data).encode() if data else None,
                           {"Content-Type":"application/json"})
        response = connection.getresponse()
        if response.status != 200:
            raise ValueError
        return json.loads(response.read(1024*1024))
    finally:
        connection.close()


def local_models():
    return [m["name"] for m in request_local("/api/tags")["models"]
            if m.get("details",{}).get("format")=="gguf" and not m.get("remote_host")
            and not m.get("remote_model") and "cloud" not in m["name"].lower()
            and re.fullmatch(r"[\w./:-]{1,120}",m["name"])]


def infer(text, model, categories=(), feeds=()):
    text, title, selected = routing(text, categories, feeds)
    text = text.replace("\x00", f'"{title}"')
    if not text.strip() or model not in local_models():
        raise ValueError
    schema = {"type":"object","additionalProperties":False,"required":["title","include","exclude"],
              "properties":{"title":{"type":"string"},**{key:{"type":"array","items":{"type":"string"}}
                                                       for key in ("include","exclude")}}}
    instructions = ("Extract literal title constraints for one RSS rule. Keep title in the original language, "
                    "without quotes. Include and exclude are lists of keywords, not regex. Normalize dubbed audio "
                    "to dub, season to sNN, episode to eNN, quality to 1080p etc. Ignore paths and categories. "
                    "Do not invent keywords. No title means empty title. Return JSON only.")
    data = request_local("/api/chat", {"model":model, "stream":False, "format":schema,
        "messages":[{"role":"system","content":instructions},{"role":"user","content":text}],
        "options":{"temperature":0,"num_predict":250}})
    fields = json.loads(data["message"]["content"])
    if set(fields) != {"title","include","exclude"}:
        raise ValueError
    return build(title or fields["title"],fields["include"],fields["exclude"], *selected)
