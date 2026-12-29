"""Read-only local checks and explicit, hash-only reputation lookup."""
from dataclasses import dataclass
from hashlib import file_digest
from http.client import HTTPSConnection
import json
from pathlib import Path
import re
import struct
import zipfile

from .postprocess import safe_relative

ACTIVE = set(".exe .com .scr .lnk .msi .msp .cmd .bat .vbs .vbe .js .jse .wsf .wsh .hta .ps1 .pif .cpl .reg .url .scf .dll .jar .chm .iso .img .vhd .vhdx .appx .msix".split())
DISGUISE = set(".mp4 .mkv .avi .mov .webm .mp3 .wav .flac .jpg .png .jpeg .gif .txt .pdf .doc .docx .srt .zip .rar .7z .m4v .wmv .mpeg .ts .ogg".split())
BIDI = re.compile(r"[\u202a-\u202e\u2066-\u2069]")
LIMIT = 64


@dataclass(frozen=True)
class Report:
    findings: tuple = ()
    message: str = ""

    @property
    def level(self):
        return max((severity for severity, _, _ in self.findings), default=0)


def inspect_name(name):
    path = Path(name)
    ext = path.suffix.casefold()
    if BIDI.search(name) or (ext in ACTIVE and Path(path.stem.rstrip()).suffix.casefold() in DISGUISE):
        return 3, 5
    if ext in ACTIVE:
        return 1, 6
    return None


def inspect_zip(stream):
    # Bound central-directory memory before ZipFile constructs an object for every entry.
    stream.seek(0, 2)
    size = stream.tell()
    stream.seek(max(0, size - 65557))
    tail = stream.read()
    end = tail.rfind(b"PK\x05\x06")
    if end < 0 or len(tail) < end + 22:
        raise ValueError
    entries, length = struct.unpack_from("<HI", tail, end + 10)
    if entries > 10000 or length > 2**20 or b"PK\x06\x07" in tail[max(0, end-20):end]:
        raise ValueError
    with zipfile.ZipFile(stream) as archive:
        for entry in archive.infolist():
            if entry.flag_bits & 1:
                yield 1, 7, ""
            issue = inspect_name(entry.filename)
            if issue:
                yield *issue, " / " + entry.filename[:180]


def checked_file(folder, name):
    root = Path(folder).resolve(strict=True)
    path = root / safe_relative(name)
    if path.resolve(strict=True) != path or not path.is_file():
        raise ValueError("Invalid scan path")
    return path


def local_checks(folder, paths):
    findings = []
    def add(level, code, name):
        item = (level, code, BIDI.sub("?", name)[:360])
        if len(findings) < LIMIT:
            findings.append(item)
        elif level > min(entry[0] for entry in findings):
            findings[findings.index(min(findings))] = item

    for name in paths:
        issue = inspect_name(name)
        if issue:
            add(*issue, name)
        try:
            path = checked_file(folder, name)
            with path.open("rb") as stream:
                header = stream.read(8)
                if path.suffix.lower() in DISGUISE and header.startswith((b"MZ", b"\x7fELF")):
                    add(3, 8, name)
                if path.suffix.lower() == ".zip" or header.startswith(b"PK\x03\x04"):
                    for level, code, suffix in inspect_zip(stream):
                        add(level, code, name + suffix)
                elif path.suffix.lower() in (".rar", ".7z"):
                    add(1, 10, name)
        except (OSError, ValueError, RuntimeError, EOFError, NotImplementedError, zipfile.BadZipFile, struct.error):
            add(2, 9, name)
    return findings


def scan(folder, paths, inspect, defender):
    findings = local_checks(folder, paths) if inspect else []
    result = ""
    if defender:
        try:
            result = defender(folder, paths)
            if result == "Проверка Defender завершена без ошибок":
                findings.append((0, 4, "Microsoft Defender"))
            else:
                findings.append((2, 9, "Microsoft Defender"))
        except Exception:
            findings.append((2, 9, "Microsoft Defender"))
    return Report(tuple(findings or [(0, 4, "")]), result)


def lookup(folder, name, key):
    """No file bytes, path, redirects or API key persistence."""
    if not re.fullmatch(r"[a-zA-Z0-9_-]{16,128}", key):
        return Report(((2, 9, "VirusTotal"),))
    path = checked_file(folder, name)
    before = path.stat()
    with path.open("rb") as stream:
        digest = file_digest(stream, "sha256").hexdigest()
    client = HTTPSConnection("www.virustotal.com", timeout=12)
    try:
        client.request("GET", "/api/v3/files/" + digest, headers={"x-apikey": key})
        response = client.getresponse()
        if response.status != 200:
            return Report(((2, 10 if response.status == 404 else 9, f"VirusTotal HTTP {response.status}"),))
        data = json.loads(response.read(2**20))["data"]
        stats = data["attributes"]["last_analysis_stats"]
        after = path.stat()
        if (data["id"] != digest or (before.st_ino, before.st_size, before.st_mtime_ns) !=
                (after.st_ino, after.st_size, after.st_mtime_ns)):
            raise ValueError
        bad, suspect = stats["malicious"], stats["suspicious"]
        if bad or suspect:
            return Report(((3, 11, f"VirusTotal · {bad} + {suspect} · {BIDI.sub('?', name)}"),))
        if not stats.get("undetected") and not stats.get("harmless"):
            return Report(((2, 10, "VirusTotal"),))
        return Report(((0, 4, "VirusTotal · " + BIDI.sub("?", name)),))
    finally:
        client.close()
