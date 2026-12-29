from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path, PureWindowsPath
import re
from string import Formatter

import libtorrent as lt


FIELDS = {"name", "category", "date", "rss_source", "rss_title", "series", "season", "episode", "stem", "ext", "index"}
TV = re.compile(r"(?<![A-Za-z0-9])(?:S(\d{1,3})[ ._-]*E(\d{1,4})|(\d{1,3})x(\d{1,4}))", re.I | re.ASCII)


@dataclass
class Completion:
    rss_title: str = ""
    rss_source: str = ""
    folder: str = ""
    filename: str = ""
    renamed: dict[int, str] = field(default_factory=dict)
    pending: dict[int, str] = field(default_factory=dict)
    before_sort: dict[int, str] = field(default_factory=dict)
    auto_sort: bool = False

    @classmethod
    def unpack(cls, payload):
        if not isinstance(payload, dict):
            raise ValueError("Недопустимые данные постобработки")
        values = {key: payload.get(key, "") for key in ("rss_title", "rss_source", "folder", "filename")}
        if not all(isinstance(value, str) for value in values.values()):
            raise ValueError("Недопустимые данные постобработки")
        validate_template(values["folder"], directory=True)
        validate_template(values["filename"])
        values["auto_sort"] = payload.get("auto_sort") is True
        for key in ("renamed", "pending", "before_sort"):
            mapping = payload.get(key, {})
            if not isinstance(mapping, dict) or any(not isinstance(value, str) for value in mapping.values()):
                raise ValueError("Недопустимые данные постобработки")
            values[key] = {int(index): safe_relative(name).as_posix() for index, name in mapping.items()}
        return cls(**values)


def safe_relative(text):
    path = PureWindowsPath(text)
    if (path.anchor or not path.parts or any(part in (".", "..") or part.endswith((" ", "."))
            or PureWindowsPath(part).is_reserved() or re.search(r'[<>:"|?*\x00-\x1f]', part) for part in path.parts)):
        raise ValueError(f"Недопустимый путь постобработки. {text}")
    return Path(*path.parts)


def validate_template(text, *, directory=False):
    if not text:
        return
    try:
        parts = re.split(r"[/\\]", text) if directory else [text]
        if any(not part or part in (".", "..") or re.search(r'[<>:"|?*\x00-\x1f/\\]', part) for part in parts):
            raise ValueError
        for part in parts:
            if any(name is not None and (name not in FIELDS or spec or conversion)
                   for _, name, spec, conversion in Formatter().parse(part)):
                raise ValueError
    except ValueError as exc:
        raise ValueError(f"Некорректный шаблон постобработки. {text}") from exc


def _clean(text):
    return re.sub(r'[<>:"|?*/\\\x00-\x1f]', "_", text).strip(" .")


def template_fields(record, completed_time):
    title = record.completion.rss_title or record.name
    match = TV.search(title)
    season, episode = (match.group(1, 2) if match[1] else match.group(3, 4)) if match else ("0", "0")
    series = (title[:match.start()].rstrip(" ._-([") or title) if match else title
    values = {"name": record.name, "category": record.category or "Uncategorized",
              "date": datetime.fromtimestamp(completed_time).date().isoformat() if completed_time else datetime.now().date().isoformat(),
              "rss_source": record.completion.rss_source or "Manual", "rss_title": title, "series": series,
              "season": season.zfill(2), "episode": episode.zfill(2), "stem": Path(title).stem,
              "ext": "", "index": "01"}
    return {key: _clean(value) for key, value in values.items()}


def _render(part, fields, limit=180):
    value = _clean(part.format_map(fields))[:limit].rstrip(" .") or "_"
    return "_" + value if PureWindowsPath(value).is_reserved() else value


def rendered_subfolder(template, fields):
    validate_template(template, directory=True)
    return Path(*(_render(part, fields) for part in re.split(r"[/\\]", template))) if template else Path()


def rendered_files(template, info, fields):
    validate_template(template)
    if not template:
        return {}
    uses_ext = any(name == "ext" for _, name, _, _ in Formatter().parse(template))
    storage = info.orig_files()
    result = {}
    for index in range(storage.num_files()):
        if storage.file_flags(index) & (lt.file_storage.flag_pad_file | lt.file_storage.flag_symlink):
            continue
        path = safe_relative(storage.file_path(index))
        stem = _render(template, {**fields, "stem": _clean(path.stem), "ext": path.suffix, "index": str(index + 1).zfill(2)},
                       limit=180 - min(len(path.suffix), 40) if not uses_ext else 180)
        name = stem if uses_ext else stem + path.suffix
        target = path.with_name(name)
        if target != path:
            result[index] = target.as_posix()
    return result
