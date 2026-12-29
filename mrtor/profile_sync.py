"""Password-protected, immutable snapshots. No plaintext temporary files."""
from copy import deepcopy
from dataclasses import dataclass, replace
from datetime import datetime, timezone
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from uuid import uuid4

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.argon2 import Argon2id

from .config import Settings
from .library import MAX_LIBRARY_SIZE, decode_transfer, encode_transfer

MAGIC = b"MrTor-Profile-1\0"
# Explicit portability boundary: no machine credentials, services, plugins or watch folders.
FIELDS = """theme language downloads seeds down up alt_down alt_up schedule start end
week_enabled week_slots games_enabled game_processes game_down game_up calls_enabled
call_processes call_down call_up daily_mib monthly_mib metered_pause metered_down metered_up
ratio_limit seed_minutes seed_action media_sort preallocate subtitle_languages
categories tags feeds rules""".split()
IDENTITY = {"categories": lambda c: c.name.casefold(), "tags": lambda t: t.name.casefold(),
            "feeds": lambda f: f.url, "rules": lambda r: (r.feed, r.include, r.exclude)}


@dataclass
class Profile:
    preferences: dict
    records: list


def capture(engine):
    packed = engine.settings.pack()
    records = [deepcopy(replace(r, resume=None, move_target="", stopped=True)) for r in engine.ordered]
    for record in records:
        record.completion.pending.clear()
    return Profile({k: packed[k] for k in FIELDS}, records)


def cipher(password, salt):
    if len(password) < 12:
        raise ValueError()
    kdf = Argon2id(salt=salt, length=32, iterations=3, lanes=4, memory_cost=65536)
    return AESGCM(kdf.derive(password.encode("utf-8")))


def write(folder, password, profile):
    body = json.dumps({"settings": profile.preferences, "records": [encode_transfer(r) for r in profile.records]},
                      ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()
    if len(body) > MAX_LIBRARY_SIZE:
        raise ValueError()
    salt, nonce = os.urandom(16), os.urandom(12)
    encrypted = cipher(password, salt).encrypt(nonce, body, MAGIC)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%SZ")
    path = folder / f"MrTor-{stamp}-{uuid4().hex[:12]}.mrtorprofile"
    folder.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=folder, delete=False, suffix=".tmp") as stream:
        tmp = Path(stream.name)
    try:
        with tmp.open("wb") as stream:
            stream.write(MAGIC + salt + nonce)
            stream.write(encrypted)
            stream.flush()
            os.fsync(stream.fileno())
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)
    return path


def read(path, password):
    with path.open("rb") as stream:
        if stream.read(len(MAGIC)) != MAGIC:
            raise ValueError()
        salt, nonce = stream.read(16), stream.read(12)
        encrypted = stream.read(MAX_LIBRARY_SIZE + 17)
    if len(encrypted) > MAX_LIBRARY_SIZE + 16 or len(nonce) != 12:
        raise ValueError()
    data = json.loads(cipher(password, salt).decrypt(nonce, encrypted, MAGIC))
    settings = data["settings"]
    if set(settings) != set(FIELDS) or not isinstance(data["records"], list):
        raise ValueError()
    Settings.unpack(settings)
    return Profile(settings, [decode_transfer(r) for r in data["records"]])


def combine(settings, incoming, prefer_remote, keep_paths):
    local = settings.pack()
    remote = Settings.unpack(incoming.preferences)
    if prefer_remote:
        local.update({k: v for k, v in incoming.preferences.items() if k not in IDENTITY})
    result = Settings.unpack(local)
    for field, identity in IDENTITY.items():
        current = getattr(settings, field)
        additions = getattr(remote, field)
        previous = {identity(item): item for item in current}
        if not keep_paths and field in ("categories", "rules"):
            for item in additions:
                old = previous.get(identity(item))
                item.path = old.path if old else ""
                if field == "categories":
                    item.completed = old.completed if old else ""
        merged = list(current)
        positions = {identity(item): i for i, item in enumerate(current)}
        for item in additions:
            key = identity(item)
            if key not in positions:
                merged.append(item)
            elif prefer_remote:
                merged[positions[key]] = item
        setattr(result, field, merged)
    return result


def apply(engine, baseline, incoming, prefer_remote, keep_paths):
    if capture(engine) != baseline:
        raise RuntimeError("Profile changed")
    settings = combine(engine.settings, incoming, prefer_remote, keep_paths)
    records = deepcopy(incoming.records)
    for record in records:
        # Resume bitmaps and pending moves describe disks on the other computer.
        record.resume = None
        record.move_target = ""
        record.completion.pending.clear()
        record.stopped = True
        if not keep_paths:
            record.path = settings.category(record.category).path or settings.download_path
    engine.apply(settings)
    return engine.import_records(records)
