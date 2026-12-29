from concurrent.futures import Future
from dataclasses import dataclass
from pathlib import PurePath
from secrets import token_urlsafe

import libtorrent as lt


MEDIA_TYPES = {".mp4": "video/mp4", ".m4v": "video/mp4", ".webm": "video/webm", ".mkv": "video/x-matroska",
               ".mov": "video/quicktime", ".avi": "video/x-msvideo", ".ts": "video/mp2t", ".mp3": "audio/mpeg",
               ".m4a": "audio/mp4", ".ogg": "audio/ogg", ".oga": "audio/ogg", ".wav": "audio/wav",
               ".flac": "audio/flac", ".opus": "audio/ogg", ".aac":"audio/aac",
               ".wma":"audio/x-ms-wma", ".aiff":"audio/aiff", ".aif":"audio/aiff", ".ac3":"audio/ac3",
               ".mka":"audio/x-matroska", ".ape":"audio/x-ape", ".wv":"audio/x-wavpack", ".m4b":"audio/mp4",
               ".m2ts":"video/mp2t", ".mts":"video/mp2t", ".mpeg":"video/mpeg", ".mpg":"video/mpeg",
               ".vob":"video/mpeg", ".wmv":"video/x-ms-wmv", ".flv":"video/x-flv", ".ogv":"video/ogg",
               ".3gp":"video/3gpp", ".mxf":"application/mxf", ".asf":"video/x-ms-asf"}


@dataclass(frozen=True)
class Media:
    token: str
    name: str
    mime: str
    offset: int
    size: int
    piece_size: int
    language: str = "ru"


def file_piece_priority(info, file_priorities, piece):
    files = info.files()
    slices = info.map_block(piece, 0, info.piece_size(piece))
    return max((file_priorities[item.file_index] if item.file_index < len(file_priorities) else 4
                for item in slices if not files.file_flags(item.file_index) & lt.file_storage.flag_pad_file), default=0)


class Playback:
    def __init__(self, key, handle, info, file_index, name, offset, size, language, checkpoint_pieces):
        self.key = key
        self.handle = handle
        self.info = info
        self.file_index = file_index
        self.checkpoint_pieces = checkpoint_pieces
        piece_size = info.piece_length()
        self.media = Media(token_urlsafe(24), PurePath(name).name, MEDIA_TYPES[PurePath(name).suffix.lower()],
                           offset, size, piece_size, language)
        self.first = offset // piece_size
        self.last = (offset + size - 1) // piece_size
        count = min(12, max(1, (1024 * 1024 + piece_size - 1) // piece_size))
        self.edges = tuple(piece for pair in zip(range(self.first, min(self.last + 1, self.first + count)),
                                                  range(self.last, max(self.first - 1, self.last - count), -1))
                           for piece in pair)
        self.waiting: dict[int, list[Future]] = {}
        self.reading = set()
        self.deadlines = set()

    def request(self, piece, future):
        if not self.first <= piece <= self.last:
            raise ValueError("Неверный диапазон воспроизведения")
        self.waiting.setdefault(piece, []).append(future)
        self.update()

    def update(self):
        for piece, futures in list(self.waiting.items()):
            self.waiting[piece] = [future for future in futures if not future.cancelled()]
            if not self.waiting[piece]:
                self.waiting.pop(piece)
            elif piece not in self.reading and self.handle.have_piece(piece):
                self.handle.read_piece(piece)
                self.reading.add(piece)
        requested = [ahead for piece in self.waiting for ahead in range(piece, min(self.last + 1, piece + 6))]
        order = dict.fromkeys((*self.waiting, *self.edges, *requested))
        deadlines = {piece for piece in order if not self.handle.have_piece(piece)}
        self.release_deadlines(self.deadlines - deadlines)
        for index, piece in enumerate(order):
            if piece in deadlines - self.deadlines or piece in deadlines and piece in self.waiting:
                self.handle.set_piece_deadline(piece, index * 200)
        self.deadlines = deadlines
        self.checkpoint_pieces.update(deadlines)

    def release_deadlines(self, pieces, file_priorities=None):
        if pieces:
            priorities = self.handle.get_file_priorities() if file_priorities is None else file_priorities
            for piece in pieces:
                self.handle.reset_piece_deadline(piece)
                # Libtorrent resets the effective priority to low when a deadline ends.
                self.handle.piece_priority(piece, file_piece_priority(self.info, priorities, piece))

    def receive(self, alert):
        piece = int(alert.piece)
        self.reading.discard(piece)
        futures = self.waiting.pop(piece, ())
        data = bytes(alert.buffer) if futures and not alert.ec.value() else None
        for future in futures:
            if future.set_running_or_notify_cancel():
                if data is None:
                    future.set_exception(OSError(alert.ec.message()))
                else:
                    future.set_result(data)

    def close(self, file_priorities=None):
        self.release_deadlines(self.deadlines, file_priorities)
        self.deadlines.clear()
        for futures in self.waiting.values():
            for future in futures:
                future.cancel()
        self.waiting.clear()
