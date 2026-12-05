from bisect import bisect_right
from pathlib import Path
from stat import S_ISREG

import libtorrent as lt

from .automation import read_torrent
from .postprocess import Completion, safe_relative
from .storage import Transfer


MAX_RESUME = 32 * 1024 * 1024


def _read(path):
    with path.open("rb") as stream:
        content = stream.read(MAX_RESUME + 1)
    if len(content) > MAX_RESUME:
        raise ValueError("Файл resume больше 32 МиБ")
    return content


def _text(value):
    return value.decode("utf-8", "replace") if isinstance(value, bytes) else ""


def _tags(value):
    return list(dict.fromkeys(_text(item) for item in value if _text(item))) if isinstance(value, list) else []


def _path(value):
    text = _text(value)
    path = Path(text)
    if not text or "\0" in text or not path.is_absolute():
        raise ValueError("Папка из resume недоступна на этой системе. Укажите новую папку данных.")
    return path.resolve()


def _key(info):
    hashes = info.info_hashes()
    return f"v1:{hashes.v1}" if hashes.has_v1() else f"v2:{hashes.v2}"


def _record(info, payload, params, root, category, tags, names, fast):
    params.ti = info
    params.info_hashes = info.info_hashes()
    params.save_path = str(root)
    params.renamed_files = {index: str(safe_relative(path)) for index, path in names.items()}
    flags = lt.torrent_flags
    params.flags = (params.flags | flags.paused) & ~(flags.seed_mode | flags.no_verify_files | flags.auto_managed)
    resume = bytes(lt.write_resume_data_buf(params))
    return Transfer(_key(info), info.name(), str(root), "torrent", payload, category, tags,
                    stopped=True, resume=resume, sequential=bool(params.flags & flags.sequential_download),
                    completion=Completion(renamed=names)), fast


def _qbittorrent(meta, payload, data, override):
    info = lt.torrent_info(payload)
    params = lt.read_resume_data(data)
    hashes = params.info_hashes
    expected = info.info_hashes()
    if not ((hashes.has_v1() and expected.has_v1() and hashes.v1 == expected.v1)
            or (hashes.has_v2() and expected.has_v2() and hashes.v2 == expected.v2)):
        raise ValueError("Хэш .fastresume не совпадает с .torrent")
    old_root = _path(params.save_path.encode()) if not override else Path(params.save_path)
    root = override or old_root
    names = {}
    for index, name in params.renamed_files.items():
        path = Path(name)
        if path.is_absolute():
            path = path.relative_to(old_root)
        if not 0 <= index < info.num_files():
            raise ValueError("Недопустимый индекс переименованного файла")
        names[index] = safe_relative(str(path)).as_posix()
    fast = any(params.have_pieces)
    return _record(info, payload, params, root, _text(meta.get(b"qBt-category")),
                   _tags(meta.get(b"qBt-tags")), names, fast)


def _bits(raw, count):
    if raw == b"all":
        return True
    if raw in (None, b"", b"none"):
        return False
    if not isinstance(raw, bytes) or len(raw) != (count + 7) // 8:
        raise ValueError("Неподдерживаемая карта частей Transmission")
    return raw


def _all_bits(bitmap, start, end):
    if isinstance(bitmap, bool):
        return bitmap
    first, first_bit = divmod(start, 8)
    last, last_bit = divmod(end - 1, 8)
    first_mask = 255 >> first_bit
    last_mask = (255 << (7 - last_bit)) & 255
    if first == last:
        mask = first_mask & last_mask
        return bitmap[first] & mask == mask
    return (bitmap[first] & first_mask == first_mask and bitmap[last] & last_mask == last_mask
            and bitmap.count(b"\xff", first + 1, last) == last - first - 1)


def _local_file(root, name):
    path = root / safe_relative(name)
    for candidate in (path, path.with_name(path.name + ".part")):
        try:
            if candidate.resolve() == candidate:
                status = candidate.lstat()
                if S_ISREG(status.st_mode):
                    return candidate.relative_to(root).as_posix(), status
        except OSError:
            pass
    return safe_relative(name).as_posix(), None


def _transmission_pieces(info, progress, stats):
    if not info.info_hashes().has_v1() or not isinstance(progress, dict):
        return []
    files = info.orig_files()
    mtimes = progress.get(b"mtimes")
    if not isinstance(mtimes, list) or len(mtimes) != files.num_files():
        return []
    count = info.num_pieces()
    block = min(16 * 1024, info.piece_length())
    try:
        checked = _bits(progress.get(b"pieces"), count)
        blocks = _bits(progress.get(b"blocks", progress.get(b"have")), (info.total_size() + block - 1) // block)
    except ValueError:
        return []
    spans = [(files.file_offset(index), files.file_size(index), mtime, stat)
             for index, (mtime, stat) in enumerate(zip(mtimes, stats)) if files.file_size(index) > 0]
    starts = [span[0] for span in spans]
    result = []
    for piece in range(count):
        start = piece * info.piece_length()
        end = start + info.piece_size(piece)
        good = _all_bits(checked, piece, piece + 1) and _all_bits(blocks, start // block, (end + block - 1) // block)
        index = bisect_right(starts, start) - 1
        while good and 0 <= index < len(spans) and spans[index][0] < end:
            offset, length, mtime, stat = spans[index]
            good = (stat is not None and type(mtime) is int and mtime > 0 and int(stat.st_mtime) == mtime
                    and min(end - offset, length) <= stat.st_size <= length)
            index += 1
        result.append(bool(good))
    return result


def _transmission(meta, payload, _, override):
    info = lt.torrent_info(payload)
    files = info.orig_files()
    raw_names = meta.get(b"files")
    names = [_text(raw_names[index]) if isinstance(raw_names, list) and index < len(raw_names) else ""
             for index in range(files.num_files())]
    names = [name or files.file_path(index) for index, name in enumerate(names)]
    destination = override or _path(meta.get(b"destination"))
    candidates = [destination]
    if not override and meta.get(b"incomplete-dir"):
        try:
            incomplete = _path(meta[b"incomplete-dir"])
            if incomplete != destination:
                candidates.append(incomplete)
        except ValueError:
            pass
    layouts = []
    for root in candidates:
        paths, stats = zip(*(_local_file(root, name) for name in names))
        have = _transmission_pieces(info, meta.get(b"progress"), stats)
        layouts.append((sum(have), sum(stat is not None for stat in stats), root, paths, have))
    _, _, root, paths, have = max(layouts, key=lambda layout: layout[:2])
    renamed = {index: path for index, path in enumerate(paths)
               if Path(path) != Path(files.file_path(index))}
    params = lt.add_torrent_params()
    params.have_pieces = have if any(have) else []
    for field, key in (("total_downloaded", b"downloaded"), ("total_uploaded", b"uploaded"),
                       ("seeding_time", b"seeding-time-seconds"), ("added_time", b"added-date")):
        value = meta.get(key)
        if type(value) is int and 0 <= value < 2 ** (31 if field == "seeding_time" else 63):
            setattr(params, field, value)
    skipped, priorities = meta.get(b"dnd", []), meta.get(b"priority", [])
    if isinstance(skipped, list) and isinstance(priorities, list):
        params.file_priorities = [0 if index < len(skipped) and skipped[index] == 1
                                  else {-1: 1, 0: 4, 1: 7}.get(priorities[index], 4)
                                  if index < len(priorities) and type(priorities[index]) is int else 4
                                  for index in range(files.num_files())]
    return _record(info, payload, params, root, _text(meta.get(b"group")), _tags(meta.get(b"labels")), renamed, any(have))


def read_foreign_profile(kind, folder, override=None):
    override = override.resolve() if override is not None else None
    if kind == "qbittorrent":
        backup = folder / "BT_backup"
        resumes = torrents = backup if backup.is_dir() else folder
        suffix, parse = "*.fastresume", _qbittorrent
    else:
        profile = folder.parent if folder.name.casefold() in ("resume", "torrents") else folder
        resumes, torrents = profile / "resume", profile / "torrents"
        suffix, parse = "*.resume", _transmission
    records, failures = [], []
    for path in sorted(resumes.glob(suffix)):
        try:
            payload = read_torrent(torrents / (path.stem + ".torrent"))
            data = _read(path)
            meta = lt.bdecode(data)
            if not isinstance(meta, dict):
                raise ValueError("Некорректный файл resume")
            records.append(parse(meta, payload, data, override))
        except (OSError, RuntimeError, TypeError, ValueError, OverflowError) as exc:
            failures.append((path.name, str(exc)))
    if not records and not failures:
        raise ValueError("В выбранной папке нет файлов resume")
    return records, failures
