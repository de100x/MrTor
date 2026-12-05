from dataclasses import dataclass
from pathlib import Path
from shutil import disk_usage
from stat import FILE_ATTRIBUTE_COMPRESSED, FILE_ATTRIBUTE_SPARSE_FILE, S_ISDIR, S_ISREG

import libtorrent as lt


@dataclass(frozen=True)
class DiskSpace:
    folder: Path
    device: int
    total: int
    required: int
    free: int
    reserved: int = 0
    waiting_for_metadata: int = 0

    @property
    def available(self):
        return max(0, self.free - self.reserved)

    @property
    def insufficient(self):
        return self.required > self.available

    @property
    def warning(self):
        return f"Недостаточно места в {self.folder}. Нужно {self.required} байт, доступно {self.available} байт."

    def require(self):
        if self.insufficient:
            raise ValueError(self.warning)


def existing_directory(folder: Path):
    for path in (folder, *folder.parents):
        try:
            info = path.stat()
        except FileNotFoundError:
            continue
        if not S_ISDIR(info.st_mode):
            raise NotADirectoryError(str(path))
        return path, info.st_dev
    raise FileNotFoundError(str(folder))


def _allocated(path, device):
    try:
        info = path.stat(follow_symlinks=False)
    except FileNotFoundError:
        return 0
    if not S_ISREG(info.st_mode) or info.st_dev != device:
        return 0
    if hasattr(info, "st_blocks"):
        return min(info.st_size, info.st_blocks * 512)
    attributes = getattr(info, "st_file_attributes", 0)
    if attributes & FILE_ATTRIBUTE_COMPRESSED:
        return 0
    if attributes & FILE_ATTRIBUTE_SPARSE_FILE:
        from ctypes import POINTER, WinDLL, byref, get_last_error, set_last_error
        from ctypes.wintypes import DWORD, LPCWSTR

        get_size = WinDLL("kernel32", use_last_error=True).GetCompressedFileSizeW
        get_size.argtypes = (LPCWSTR, POINTER(DWORD))
        get_size.restype = DWORD
        high = DWORD()
        set_last_error(0)
        low = get_size(str(path), byref(high))
        return 0 if low == 0xFFFFFFFF and get_last_error() else (high.value << 32) | low
    return info.st_size


def payload_size(folder: Path, device: int, info, priorities=()):
    files = info.files()
    excluded = lt.file_storage.flag_pad_file | lt.file_storage.flag_symlink
    total, required = 0, 0
    for index in range(files.num_files()):
        if files.file_flags(index) & excluded or index < len(priorities) and not priorities[index]:
            continue
        size = files.file_size(index)
        total += size
        if size:
            required += max(0, size - _allocated(folder / files.file_path(index), device))
    return total, required


def inspect_space(folder: Path, layouts, *, waiting_for_metadata=0):
    directory, device = existing_directory(folder)
    total, required = 0, 0
    for info, priorities in layouts:
        size, missing = payload_size(folder, device, info, priorities)
        total += size
        required += missing
    return DiskSpace(folder, device, total, required, disk_usage(directory).free,
                     waiting_for_metadata=waiting_for_metadata)
