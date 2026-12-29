"""External source adapters return choices, never write to the download directory."""
from dataclasses import dataclass
import ipaddress
import json
import os
from pathlib import Path
import re
import socket
import subprocess
from tempfile import TemporaryDirectory, TemporaryFile
from time import monotonic
from urllib.parse import quote, urljoin, urlsplit

from .postprocess import safe_relative

MAX_META = 8 * 1024 * 1024
EXTENSIONS = set("mp4 webm mkv mov m4v avi ogv mp3 m4a ogg opus wav flac pdf epub txt jpg jpeg png webp srt vtt zip".split())


@dataclass(frozen=True)
class Choice:
    name: str
    url: str
    size: int = 0
    label: str = ""
    digest: str = ""
    agent: str = ""


def https(url):
    p = urlsplit(url)
    if (p.scheme != "https" or not p.hostname or p.username is not None or p.port not in (None, 443)
            or "\\" in url or any(ord(c) <= 32 for c in url) or len(url) > 32768):
        raise ValueError()
    return p


def check_public(url):
    host = https(url).hostname
    addresses = []
    for _, _, _, _, endpoint in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM):
        ip = ipaddress.ip_address(endpoint[0])
        if not ip.is_global or ip.is_multicast or ip.is_reserved:
            raise ValueError()
        addresses.append(str(ip))
    if not addresses:
        raise ValueError()
    return addresses


def filename(title, ext):
    base = re.sub(r'[\\/:*?"<>|\x00-\x1f\u202a-\u202e\u2066-\u2069]', "_", title).strip(" .")
    return (base[:140].rstrip(" .") or "media") + "." + ext.lower()


def supported(item):
    try:
        https(item.url)
        return (0 <= item.size and len(item.name) <= 220 and safe_relative(item.name).name == item.name
                and Path(item.name).suffix[1:].lower() in EXTENSIONS
                and not re.search(r"[\u202a-\u202e\u2066-\u2069]", item.name))
    except (ValueError, TypeError):
        return False


class Archive:
    name = "Internet Archive"

    def resolve(self, url, job):
        p = https(url)
        match = re.fullmatch(r"/(?:details|download)/([A-Za-z0-9._-]+)/?", p.path)
        if p.hostname not in ("archive.org", "www.archive.org") or not match or match[1] in (".", ".."):
            raise ValueError()
        key = match[1]
        data = job.metadata("https://archive.org/metadata/" + key)
        if data.get("is_dark") or data.get("metadata", {}).get("access-restricted-item") == "true":
            return
        for f in data.get("files", []):
            name = f.get("name", "")
            if f.get("private") in (True, "true", "1") or not name or ".." in name.split("/") or "\\" in name:
                continue
            yield Choice(name.split("/")[-1], f"https://archive.org/download/{key}/" + quote(name),
                         int(f.get("size") or 0), str(f.get("format", "")), f.get("sha1") or "")


class PeerTube:
    name = "PeerTube"

    def resolve(self, url, job):
        p = https(url)
        match = re.fullmatch(r"/(?:w|videos/watch|videos/embed)/([a-zA-Z0-9_-]{1,64})/?", p.path)
        if not match:
            raise ValueError()
        data = job.metadata(urljoin(url, "/api/v1/videos/" + match[1]))
        if data.get("downloadEnabled") is not True:
            return
        for group in [data, *data.get("streamingPlaylists", [])]:
            for f in group.get("files", []):
                link = f.get("fileDownloadUrl") or f.get("fileDownloadURL") or f.get("fileUrl") or f.get("fileURL")
                if not link:
                    continue
                ext = Path(urlsplit(link).path).suffix[1:] or "mp4"
                label = str(f.get("resolution", {}).get("label", ""))
                yield Choice(filename(data["name"] + " " + label, ext), urljoin(url, link),
                             int(f.get("size") or 0), label)


def invoke(executable, args, job):
    path = Path(executable)
    if not path.is_absolute() or not path.is_file() or (os.name == "nt" and path.suffix.lower() != ".exe"):
        raise ValueError()
    with TemporaryDirectory() as work, TemporaryFile() as output:
        with subprocess.Popen([str(path), *args], cwd=work, stdin=subprocess.DEVNULL, stdout=output,
                              stderr=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)) as proc:
            try:
                end = monotonic() + 60
                while proc.poll() is None:
                    job.check()
                    if monotonic() > end or os.fstat(output.fileno()).st_size > MAX_META:
                        raise ValueError()
                    job.cancel.wait(.15)
                if proc.returncode or os.fstat(output.fileno()).st_size > MAX_META:
                    raise ValueError()
                output.seek(0)
                return json.load(output)
            finally:
                if proc.poll() is None:
                    proc.kill()


class YtDlp:
    name = "yt-dlp"

    def resolve(self, url, job):
        data = invoke(job.executable, ["--ignore-config", "--no-plugin-dirs", "--no-playlist",
                      "--playlist-items", "1", "--no-cache-dir", "--skip-download", "--dump-single-json",
                      "--no-warnings", "--", url], job)
        if data.get("_type") == "playlist" or data.get("is_live"):
            return
        for f in reversed(data.get("formats") or [data]):
            if (not f.get("url") or f.get("protocol") != "https" or f.get("has_drm") or f.get("fragments")
                    or f.get("acodec") == "none" and f.get("vcodec") == "none"):
                continue
            label = str(f.get("format") or f.get("format_id") or "")
            if f.get("acodec") == "none":
                label += " · 🔇"
            elif f.get("vcodec") == "none":
                label += " · ♫"
            yield Choice(filename(data["title"], f["ext"]), f["url"], int(f.get("filesize") or 0),
                         label, agent=(f.get("http_headers") or {}).get("User-Agent", ""))


class External:
    name = "MrTor JSON v1"

    def resolve(self, url, job):
        data = invoke(job.executable, ["--mrtor-resolve", url], job)
        if data.get("version") != 1:
            raise ValueError()
        for f in data["files"]:
            yield Choice(f["name"], f["url"], int(f.get("size") or 0), str(f.get("label", "")))


SOURCES = {source.name: source for source in (Archive(), PeerTube(), YtDlp(), External())}


def resolve(name, url, job):
    check_public(url)
    choices = {}
    for item in SOURCES[name].resolve(url, job):
        job.check()
        if supported(item):
            choices.setdefault(item.url, item)
    return list(choices.values())
