from dataclasses import dataclass
from os import walk
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import urlsplit

import libtorrent as lt

from .automation import MAX_TORRENT


@dataclass(frozen=True)
class TorrentOptions:
    source: Path
    trackers: tuple[str, ...] = ()
    web_seeds: tuple[str, ...] = ()
    private: bool = False
    align: bool = False
    version: str = "hybrid"
    piece_size: int = 0


def _validate_urls(urls, schemes):
    for url in urls:
        parts = urlsplit(url)
        if (parts.scheme not in schemes or not parts.hostname or parts.username is not None
                or parts.fragment or any(ord(char) <= 32 for char in url)):
            raise ValueError(f"Недопустимый URL. {url}")


def _files(source, cancelled):
    if source.is_file():
        yield source
        return
    if not source.is_dir():
        raise ValueError("Выберите существующий файл или папку")
    for folder, directories, filenames in walk(source, onerror=_raise):
        if cancelled():
            raise ValueError("Создание торрента отменено")
        base = Path(folder)
        directories[:] = sorted(name for name in directories
                                if not ((base / name).is_symlink() or (base / name).is_junction()))
        for name in sorted(filenames):
            path = base / name
            if not path.is_symlink() and path.is_file():
                yield path


def _raise(error):
    raise error


def create_torrent(options, output, cancelled=lambda: False):
    source = options.source.resolve(strict=True)
    if output.is_symlink():
        raise ValueError("Выберите обычный файл для сохранения .torrent")
    output = output.parent.resolve() / output.name
    if not source.name or output == source or output.is_relative_to(source):
        raise ValueError("Сохраните .torrent за пределами исходной папки или файла")
    _validate_urls(options.trackers, ("http", "https", "udp"))
    _validate_urls(options.web_seeds, ("http", "https"))
    if options.version not in ("v1", "v2", "hybrid"):
        raise ValueError("Недопустимый формат торрента")
    flags = {"v1": lt.create_torrent.v1_only, "v2": lt.create_torrent.v2_only, "hybrid": 0}[options.version]
    if options.align and options.version == "v1":
        flags |= lt.create_torrent.canonical_files
    storage = lt.file_storage()
    first = None
    for path in _files(source, cancelled):
        if first is None:
            first = path
        storage.add_file(path.relative_to(source.parent).as_posix(), path.stat().st_size)
    if not storage.num_files() or not storage.total_size():
        raise ValueError("В выбранном источнике нет данных для раздачи")
    creator = lt.create_torrent(storage, options.piece_size, flags)
    creator.set_creator("MrTor")
    creator.set_priv(options.private)
    for tier, tracker in enumerate(dict.fromkeys(options.trackers)):
        creator.add_tracker(tracker, tier)
    for url in dict.fromkeys(options.web_seeds):
        creator.add_url_seed(url)

    def progress(_):
        if cancelled():
            raise RuntimeError("Создание торрента отменено")

    lt.set_piece_hashes(creator, str(source.parent), progress)
    progress(None)
    payload = bytes(lt.bencode(creator.generate()))
    if len(payload) > MAX_TORRENT:
        raise ValueError("Файл .torrent больше 16 МиБ. Выберите больший размер части.")
    info = lt.torrent_info(payload)
    save_path = source.parent
    files = info.orig_files()
    if first is not None and sum(not files.file_flags(index) & lt.file_storage.flag_pad_file
                                 for index in range(files.num_files())) == 1:
        relative = Path(next(files.file_path(index) for index in range(files.num_files())
                             if not files.file_flags(index) & lt.file_storage.flag_pad_file))
        candidate = first.parents[len(relative.parts) - 1]
        if candidate / relative == first:
            save_path = candidate
    with NamedTemporaryFile(dir=output.parent, prefix=".mrtor-", suffix=".tmp", delete=False) as file:
        staged = Path(file.name)
    try:
        staged.write_bytes(payload)
        progress(None)
        staged.replace(output)
    finally:
        staged.unlink(missing_ok=True)
    return save_path
