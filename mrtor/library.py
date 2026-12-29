import base64
import binascii
import json
from dataclasses import asdict
from pathlib import Path
from tempfile import NamedTemporaryFile

from .storage import Transfer
from .postprocess import Completion


MAX_LIBRARY_SIZE = 256 * 1024 * 1024
FORMAT = "mrtor-library"


def encode_transfer(record):
    item = asdict(record)
    item["source"] = base64.b64encode(record.source).decode("ascii")
    if record.resume is not None:
        item["resume"] = base64.b64encode(record.resume).decode("ascii")
    return item


def export_library(path: Path, records: list[Transfer]):

    with NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, prefix=".mrtor-", suffix=".tmp",
                            delete=False) as stream:
        temporary = Path(stream.name)
    try:
        with temporary.open("w", encoding="utf-8") as stream:
            json.dump({"format": FORMAT, "version": 1, "transfers": [encode_transfer(record) for record in records]},
                      stream, ensure_ascii=False, indent=2)
        if temporary.stat().st_size > MAX_LIBRARY_SIZE:
            raise ValueError("Файл списка раздач больше 256 МиБ")
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def import_library(path: Path) -> list[Transfer]:
    with path.open("rb") as stream:
        content = stream.read(MAX_LIBRARY_SIZE + 1)
    if len(content) > MAX_LIBRARY_SIZE:
        raise ValueError("Файл списка раздач больше 256 МиБ")
    try:
        document = json.loads(content)
        if (not isinstance(document, dict) or document.get("format") != FORMAT
                or type(document.get("version")) is not int or document["version"] != 1):
            raise ValueError
        items = document["transfers"]
        if not isinstance(items, list):
            raise ValueError
        return [decode_transfer(item) for item in items]
    except (AttributeError, KeyError, TypeError, ValueError, binascii.Error) as exc:
        raise ValueError("Файл не является поддерживаемым списком раздач MrTor") from exc


def decode_transfer(item):
    if not isinstance(item, dict) or not all(isinstance(item[key], str)
            for key in ("key", "name", "source_type", "source", "path", "category", "move_target")):
        raise ValueError
    if item["source_type"] not in ("torrent", "magnet") or any(
            "\0" in item[key] or not Path(item[key]).is_absolute()
            for key in ("path", "move_target") if item[key] or key == "path"):
        raise ValueError
    if not isinstance(item["tags"], list) or any(not isinstance(tag, str) for tag in item["tags"]):
        raise ValueError
    if type(item["stopped"]) is not bool or type(item["moved"]) is not bool:
        raise ValueError
    preallocate = item.get("preallocate", False)
    pending_metadata = item.get("pending_metadata", False)
    priority = item.get("priority", 0)
    sequential = item.get("sequential", False)
    if (type(preallocate) is not bool or type(pending_metadata) is not bool
            or type(priority) is not int or priority not in (-1, 0, 1) or type(sequential) is not bool):
        raise ValueError
    resume = item["resume"]
    if resume is not None and not isinstance(resume, str):
        raise ValueError
    return Transfer(item["key"], item["name"], item["path"], item["source_type"],
                    base64.b64decode(item["source"], validate=True), item["category"], item["tags"],
                    item["stopped"], resume=base64.b64decode(resume, validate=True) if resume else None,
                    moved=item["moved"], move_target=item["move_target"], preallocate=preallocate,
                    pending_metadata=pending_metadata, priority=priority, sequential=sequential,
                    completion=Completion.unpack(item.get("completion", {})))
