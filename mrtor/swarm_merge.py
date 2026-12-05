from bisect import bisect_right
from dataclasses import dataclass
from hashlib import sha1, sha256
from itertools import islice, product
from pathlib import Path

import libtorrent as lt

from .postprocess import safe_relative


BLOCK = 16 * 1024
EXCLUDED = lt.file_storage.flag_pad_file | lt.file_storage.flag_symlink


@dataclass(frozen=True)
class Segment:
    start: int
    end: int
    paths: tuple[Path, ...]
    pad: bool
    root: bytes


@dataclass(frozen=True)
class MergePlan:
    info: object
    segments: tuple[Segment, ...]
    offsets: tuple[int, ...]
    pieces: tuple[int, ...]
    layers: dict


def match_key(name, size):
    return Path(name).name.casefold(), size


def make_plan(info, have, priorities, sources, layers):
    files = info.orig_files()
    segments = []
    for index in range(files.num_files()):
        offset, size = files.file_offset(index), files.file_size(index)
        if not size:
            continue
        flags = files.file_flags(index)
        paths = (tuple(dict.fromkeys(sources.get(match_key(files.file_path(index), size), ())))[:8]
                 if priorities[index] and not flags & EXCLUDED else ())
        segments.append(Segment(offset, offset + size, paths, bool(flags & lt.file_storage.flag_pad_file),
                                files.root(index).to_bytes() if info.info_hashes().has_v2() else b""))
    if not any(segment.paths for segment in segments):
        raise ValueError("В других раздачах нет подходящих файлов")
    pieces = tuple(index for index in range(info.num_pieces()) if not have[index])
    return MergePlan(info, tuple(segments), tuple(segment.start for segment in segments), pieces, layers)


def _read(path, offset, length):
    try:
        if path.resolve() != path or not path.is_file():
            return None
        with path.open("rb") as stream:
            stream.seek(offset)
            data = stream.read(length)
            return data if len(data) == length else None
    except (OSError, RuntimeError):
        return None


def _root(data, leaves):
    level = [sha256(data[index:index + BLOCK]).digest() for index in range(0, len(data), BLOCK)]
    level.extend([bytes(32)] * (leaves - len(level)))
    while len(level) > 1:
        level = [sha256(level[index] + level[index + 1]).digest() for index in range(0, len(level), 2)]
    return level[0]


def _piece(plan, piece):
    info = plan.info
    length = info.piece_length()
    start = piece * length
    end = start + info.piece_size(piece)
    position = start
    index = bisect_right(plan.offsets, position) - 1
    if index < 0:
        return None
    chunks = []
    real = []
    while position < end and index < len(plan.segments):
        segment = plan.segments[index]
        stop = min(end, segment.end)
        size = stop - position
        if size <= 0 or position < segment.start:
            return None
        if segment.pad:
            chunks.append((bytes(size),))
        else:
            limit = max(1, (16 * 1024 * 1024) // size)
            options = tuple(dict.fromkeys(data for path in segment.paths[:limit]
                                          if (data := _read(path, position - segment.start, size)) is not None))
            if not options:
                return None
            chunks.append(options)
            real.append((segment, position - segment.start, size))
        position = stop
        index += 1
    if position != end or not real:
        return None
    if info.info_hashes().has_v1():
        expected = info.hash_for_piece(piece)
        for candidate in islice(product(*chunks), 32):
            data = b"".join(candidate)
            if sha1(data).digest() == expected:
                return data
        return None
    if len(real) != 1:
        return None
    segment, offset, size = real[0]
    if offset % length or segment.start != start - offset:
        return None
    file_size = segment.end - segment.start
    if file_size <= length:
        blocks = (size + BLOCK - 1) // BLOCK
        expected, leaves = segment.root, 1 << (blocks - 1).bit_length()
    else:
        layer_offset = offset // length * 32
        expected = plan.layers.get(segment.root, b"")[layer_offset:layer_offset + 32]
        leaves = length // BLOCK
    if len(expected) != 32:
        return None
    for candidate in islice(product(*chunks), 32):
        # Pure v2 uses the file's actual tail length when submitting a piece.
        data = b"".join(candidate)[:size]
        if _root(data, leaves) == expected:
            return data
    return None


def verified_batch(plan, cursor, cancelled):
    output = []
    size = 0
    budget = max(plan.info.piece_length(), 4 * 1024 * 1024)
    end = min(cursor + 128, len(plan.pieces))
    while cursor < end and not cancelled():
        piece = plan.pieces[cursor]
        if output and size + plan.info.piece_size(piece) > budget:
            break
        cursor += 1
        data = _piece(plan, piece)
        if data is not None:
            output.append((piece, data))
            size += len(data)
    return cursor, output


def donor_paths(record, info, progress):
    files = info.orig_files()
    for index in range(files.num_files()):
        if not progress[index] or files.file_flags(index) & EXCLUDED:
            continue
        original = files.file_path(index)
        try:
            relative = safe_relative(record.completion.renamed.get(index, original))
        except ValueError:
            continue
        yield match_key(original, files.file_size(index)), Path(record.path) / relative
