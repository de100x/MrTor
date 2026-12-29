"""Opt-in OpenSubtitles sidecars for completed videos."""
import json
import re
import struct
from base64 import b64decode, b64encode
from pathlib import Path
from time import monotonic
from urllib.parse import urlsplit

import httpx

from .organize import VIDEO
from .telegram_bot import dpapi

API = "https://api.opensubtitles.com/api/v1"
LIMIT = 2 * 1024 * 1024


def languages(raw):
    codes = list(dict.fromkeys(x.strip().lower() for x in raw.split(",")))
    if len(codes) > 10 or not all(re.fullmatch(r"[a-z]{2}(?:-[a-z]{2})?", x) for x in codes):
        raise ValueError()
    return codes


def unlock(secret):
    return json.loads(dpapi(b64decode(secret, validate=True), True)) if secret else ["", "", ""]


def configure(values):
    key, user, password = (values.pop("subtitle_" + k) for k in ("key", "user", "password"))
    if values.pop("subtitle_clear"):
        values.update(subtitle_secret="", subtitle_enabled=False)
        return
    if not (key or user or password or values["subtitle_enabled"]):
        return
    codes = languages(values["subtitle_languages"])
    old = unlock(values["subtitle_secret"]) if not key.strip() else ["", "", ""]
    creds = [key.strip() or old[0], user.strip() or old[1], password or old[2]]
    if not re.fullmatch(r"[!-~]{1,256}", creds[0]) or bool(creds[1]) != bool(creds[2]):
        raise ValueError()
    values["subtitle_languages"] = ",".join(codes)
    if key or user or password:
        values["subtitle_secret"] = b64encode(dpapi(json.dumps(creds).encode())).decode()


def moviehash(path):
    size = path.stat().st_size
    if size < 131072:
        raise ValueError()
    total = size
    with path.open("rb") as stream:
        for offset in (0, size - 65536):
            stream.seek(offset)
            total += sum(struct.unpack("<8192Q", stream.read(65536)))
    return f"{total & 0xffffffffffffffff:016x}"


def read(client, method, url, **kwargs):
    with client.stream(method, url, **kwargs) as response:
        response.raise_for_status()
        data = bytearray()
        for chunk in response.iter_bytes(65536):
            if len(data) + len(chunk) > LIMIT:
                raise ValueError()
            data.extend(chunk)
        return bytes(data)


def select(rows, codes):
    for code in codes:
        for item in rows:
            a = item["attributes"]
            files = a.get("files", [])
            if (a.get("moviehash_match") is True and a.get("language") == code and
                    len(files) == 1 and int(files[0]["file_id"]) > 0):
                return code, int(files[0]["file_id"])
    return None


def fetch(video, codes, secret, allowed, client_factory=httpx.Client, *, session=None):
    key, user, password = unlock(secret)
    headers = {"Api-Key": key, "User-Agent": "MrTor v2.0.0", "Accept": "application/json"}
    with client_factory(timeout=12, trust_env=False) as client:
        def request(method, endpoint, **kwargs):
            if not allowed():
                raise InterruptedError()
            return json.loads(read(client, method, API + endpoint, headers=dict(headers), **kwargs))

        results = request("GET", "/subtitles", params={"languages": ",".join(sorted(codes)),
                                                     "moviehash": moviehash(video)})
        match = select(results["data"], codes)
        if not match:
            return None
        code, file_id = match
        if user:
            if session is None:
                session = {}
            if monotonic() >= session.get("expires", 0):
                auth = request("POST", "/login", json={"username": user, "password": password})
                session.update(token=auth["token"], expires=monotonic() + 1800)
            headers["Authorization"] = "Bearer " + session["token"]
        try:
            link = request("POST", "/download", json={"file_id": file_id, "sub_format": "srt"})["link"]
        except httpx.HTTPStatusError as exc:
            if session is not None and exc.response.status_code == 401:
                session.clear()
            raise
        url = urlsplit(link)
        if (url.scheme != "https" or url.port not in (443, None) or url.username is not None
                or not re.fullmatch(r"(?:[a-z0-9-]+\.)*opensubtitles\.(?:com|org)", url.hostname or "")):
            raise ValueError()
        if not allowed():
            raise InterruptedError()
        data = read(client, "GET", link, headers={"User-Agent": headers["User-Agent"]})
    text = data.decode("utf-8-sig").strip()
    if "\x00" in text or not re.match(r"\d+\s+\d{2,}:\d\d:\d\d[,.]\d{3} --> \d{2,}:\d\d:\d\d[,.]\d{3}", text):
        raise ValueError()
    return code, (text + "\n").encode()


def save(video, code, data):
    path = video.with_suffix("." + code + ".srt")
    with path.open("xb") as output:
        output.write(data)
    return path


class Queue:
    def __init__(self):
        self.seen = set()
        self.pending = {}
        self.job = None
        self.due = 0
        self.options = None

    def eligible(self, engine, key):
        record = engine.records.get(key)
        return (record and key in engine.complete and not record.stopped and not record.move_target
                and not record.completion.pending and key not in engine.renaming and key not in engine.errors
                and key not in engine.file_deletions and key not in engine.scans and engine.risk(key) < 2)

    def poll(self, engine):
        from .subtitle_text import words
        cfg = engine.settings
        options = cfg.subtitle_enabled, cfg.subtitle_languages, cfg.subtitle_secret, cfg.vpn_interface
        if options != self.options:
            self.session = {}
            self.options = options
            self.seen.clear()
            self.pending.clear()
            self.due = 0

        options = self.options

        def allowed():
            return (options is self.options and cfg.subtitle_enabled and not engine.settings.vpn_interface
                    and engine.settings.subtitle_enabled and not engine.network_paused and not engine.quota_paused)

        if not allowed() or not options[2]:
            return
        w = words(cfg.language)
        if self.job:
            future, key, video, previous, stamp = self.job
            if not future.done():
                return
            self.job = None
            if previous is self.options and self.eligible(engine, key):
                try:
                    result = future.result()
                    if result:
                        code, data = result
                        target = video.with_suffix("." + code + ".srt")
                        record = engine.records[key]
                        if (video.resolve() != video or video.stat().st_mtime_ns != stamp or
                                not any(Path(record.path) / name == video for name in engine.file_paths[key])):
                            return
                        engine._check_paths(None, target.parent, [target.name])
                        save(video, code, data)
                        engine.store.event(key, w[6] + " · " + target.name)
                    else:
                        engine.store.event(key, w[7] + " · " + video.name)
                except FileExistsError:
                    pass
                except InterruptedError:
                    self.pending[key, video] = None
                except Exception as exc:
                    status = exc.response.status_code if isinstance(exc, httpx.HTTPStatusError) else None
                    engine.store.event(key, w[8] + (" · HTTP " + str(status) if status else ""))
                    if status in (401, 403, 406, 429):
                        self.pending[key, video] = None
                        self.due = monotonic() + 900
        if monotonic() < self.due:
            return
        self.seen.intersection_update(engine.complete)
        for key in engine.complete - self.seen:
            if not self.eligible(engine, key):
                continue
            record = engine.records[key]
            handle = engine.handles[key]
            info = handle.torrent_file()
            if not info:
                continue
            files = info.orig_files()
            for i, priority in enumerate(handle.get_file_priorities()):
                name = record.completion.renamed.get(i, files.file_path(i))
                path = Path(record.path) / name
                if (priority and path.suffix.lower() in VIDEO and files.file_size(i) >= 131072
                        and not files.file_flags(i) & (files.flag_pad_file | files.flag_symlink)):
                    self.pending[key, path] = None
            self.seen.add(key)
        while self.pending:
            key, video = next(iter(self.pending))
            del self.pending[key, video]
            if not self.eligible(engine, key):
                continue
            try:
                codes = languages(cfg.subtitle_languages)
                root = Path(engine.records[key].path)
                if (not video.is_relative_to(root) or video.resolve() != video or not video.is_file()
                        or not any(root / name == video for name in engine.file_paths[key])):
                    continue
                if any(video.with_suffix(suffix).exists() for suffix in
                       [".srt", ".ass", ".vtt"] + ["." + code + ".srt" for code in codes]):
                    continue
                engine._check_paths(None, video.parent, [video.with_suffix("." + c + ".srt").name for c in codes])
                stamp = video.stat().st_mtime_ns
                future = engine.executor.submit(fetch, video, codes, cfg.subtitle_secret, allowed, session=self.session)
                self.job = future, key, video, self.options, stamp
                self.due = monotonic() + 3
                return
            except (OSError, ValueError, RuntimeError):
                engine.store.event(key, w[8])
