"""GitHub Releases channel and Windows portable update transaction."""

import ctypes
from contextlib import closing
from dataclasses import dataclass
from hashlib import file_digest, sha256
import json
import os
from pathlib import Path, PureWindowsPath
import re
import shutil
import sqlite3
import stat
import subprocess
import sys
from tempfile import mkdtemp
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from zipfile import ZipFile

from . import __version__


REPOSITORY = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9][A-Za-z0-9_.-]{0,99}\Z")
VERSION = re.compile(r"v?(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})\Z")
HOSTS = {"github.com", "release-assets.githubusercontent.com", "objects.githubusercontent.com"}
PACKAGE = "MrTor-Portable"
UPDATE_MANIFEST = "MrTor-update.json"
INSTALL_ITEMS = ("_internal", "Licenses", "docs", "README.txt", "change.log", "MrTor.exe")
DIRECTORIES = set(INSTALL_ITEMS[:3])
MAX_ARCHIVE = 256 * 1024**2
MAX_MANIFEST = 4096
MAX_UNPACKED = 768 * 1024**2
STAGE_PREFIX = ".mrtor-update-"
STAGE_NAME = re.compile(re.escape(STAGE_PREFIX) + r"[a-z0-9_]{8}\Z")


@dataclass(frozen=True)
class Release:
    version: str
    page: str
    asset: str
    size: int
    digest: str


def channel():
    source = Path(__file__).with_name("release-repository.txt")
    if source.is_file():
        value = source.read_text(encoding="utf-8").strip()
        if REPOSITORY.fullmatch(value):
            return value
    return ""


def _version(value):
    match = VERSION.fullmatch(value) if isinstance(value, str) else None
    return tuple(map(int, match.groups())) if match else None


def portable_archive_name(version):
    return f"MrTor-{version}-Windows-x64-Portable.zip"


def parse_manifest(document, repository, current=__version__):
    if not isinstance(document, dict):
        raise ValueError("Некорректные данные об обновлении MrTor.")
    version = _version(document.get("version"))
    size, digest = document.get("size"), document.get("sha256")
    if (version is None or type(size) is not int or not 0 < size <= MAX_ARCHIVE or
            not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest)):
        raise ValueError("Некорректные данные об обновлении MrTor.")
    if version <= _version(current):
        return None

    number = ".".join(map(str, version))
    tag = f"v{number}"
    base = f"https://github.com/{repository}/releases"
    return Release(number, f"{base}/tag/{tag}", f"{base}/download/{tag}/{portable_archive_name(number)}", size, digest)


def _trusted(url):
    parts = urlsplit(url)
    if (parts.scheme != "https" or parts.hostname not in HOSTS or parts.port not in (None, 443)
            or parts.username is not None or parts.password is not None):
        raise ValueError("Адрес обновления не принадлежит GitHub.")


class GitHubRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        _trusted(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _github(url, accept):
    _trusted(url)
    return build_opener(GitHubRedirect()).open(Request(url, headers={"Accept": accept, "User-Agent": f"MrTor/{__version__}",
                                                                    "Accept-Encoding": "identity"}), timeout=20)


def check_release(repository):
    if not REPOSITORY.fullmatch(repository):
        raise ValueError("Репозиторий обновлений GitHub не настроен.")
    try:
        url = f"https://github.com/{repository}/releases/latest/download/{UPDATE_MANIFEST}"
        with _github(url, "application/octet-stream") as response:
            raw = response.read(MAX_MANIFEST + 1)
    except HTTPError as exc:
        if exc.code == 404:
            raise ValueError("В последнем релизе GitHub отсутствует файл сведений об обновлении MrTor.") from exc
        if exc.code in (403, 429):
            raise ValueError("GitHub временно ограничил доступ к файлам релиза. Повторите проверку позже.") from exc
        raise
    if len(raw) > MAX_MANIFEST:
        raise ValueError("Файл сведений об обновлении MrTor слишком велик.")
    try:
        document = json.loads(raw)
    except (ValueError, RecursionError) as exc:
        raise ValueError("Некорректные данные об обновлении MrTor.") from exc
    return parse_manifest(document, repository)


def _extract(archive, target):
    with ZipFile(archive) as package:
        entries = package.infolist()
        names = set()
        if len(entries) > 4096 or sum(entry.file_size for entry in entries) > MAX_UNPACKED:
            raise ValueError("Архив обновления слишком велик.")
        for entry in entries:
            raw = entry.filename.rstrip("/")
            parts = raw.split("/")
            if (len(parts) < 2 or parts[0] != PACKAGE or parts[1] not in INSTALL_ITEMS
                    or len(parts) > 2 and parts[1] not in DIRECTORIES
                    or entry.is_dir() and len(parts) == 2 and parts[1] not in DIRECTORIES
                    or any(part in ("", ".", "..") or part[-1] in " ." or PureWindowsPath(part).is_reserved()
                           or any(ord(char) < 32 or char in '\\:<>"|?*' for char in part) for part in parts)
                    or raw.casefold() in names or stat.S_ISLNK(entry.external_attr >> 16)):
                raise ValueError("Недопустимый путь в архиве обновления.")
            names.add(raw.casefold())
            path = target.joinpath(*parts[1:])
            if entry.is_dir():
                path.mkdir(parents=True, exist_ok=True)
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                with package.open(entry) as source, path.open("xb") as output:
                    shutil.copyfileobj(source, output, length=256 * 1024)
        if not (target / "MrTor.exe").is_file() or not (target / "_internal" / "python312.dll").is_file():
            raise ValueError("В архиве отсутствуют обязательные файлы MrTor Portable.")


WEBGL_RUNTIME = Path("_internal/PySide6")
WEBGL_CORE = "Qt6WebEngineCore.dll"


def _webgl_manifest(replacement):
    data = json.loads((replacement / "_internal/webgl-pack.json").read_text("utf8"))
    files = data["files"]
    if (not isinstance(files, dict) or WEBGL_CORE not in files or len(files) > 1024
            or type(data["size"]) is not int or not 0 < data["size"] <= MAX_ARCHIVE
            or not re.fullmatch("[0-9a-f]{64}", data["sha256"])):
        raise ValueError("WebGL manifest")
    for name, digest in files.items():
        if (not re.fullmatch(r"[a-zA-Z0-9_.-]+(?:/[a-zA-Z0-9_.-]+)*", name)
                or any(part.endswith(".") or PureWindowsPath(part).is_reserved() for part in name.split("/"))
                or not re.fullmatch("[0-9a-f]{64}", digest)):
            raise ValueError("WebGL manifest")
    return data


def _webgl_matches(directory, files):
    for name, digest in files.items():
        path = directory / name
        if not path.is_file() or not path.resolve().is_relative_to(directory.resolve()):
            return False
        with path.open("rb") as stream:
            if file_digest(stream, "sha256").hexdigest() != digest:
                return False
    return True


def _preserve_webgl(root, replacement):
    """Also called by the new helper when upgrading from a pre-manifest client."""
    old, new = root / WEBGL_RUNTIME, replacement / WEBGL_RUNTIME
    if not (old / WEBGL_CORE).is_file():
        return True
    files = _webgl_manifest(replacement)["files"]
    if (new / WEBGL_CORE).exists():
        return _webgl_matches(new, files)
    if not _webgl_matches(old, files):
        return False
    for name in files:
        dest = new / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        with (old / name).open("rb") as source, dest.open("xb") as target:
            shutil.copyfileobj(source, target, 256 * 1024)
    if not _webgl_matches(new, files):
        raise ValueError("WebGL SHA-256")
    return True


def download_webgl(stage, release):
    """Only invoked after explicit consent for a changed or damaged pack."""
    try:
        replacement = stage / "replacement"
        data = _webgl_manifest(replacement)
        url = release.asset.rsplit("/", 1)[0] + f"/MrTor-WebGL-{release.version}-Windows-x64.zip"
        archive = stage / "webgl.zip"
        digest = sha256()
        with _github(url, "application/octet-stream") as response, archive.open("xb") as stream:
            while chunk := response.read(256 * 1024):
                if stream.tell() + len(chunk) > data["size"]:
                    raise ValueError("WebGL size")
                stream.write(chunk)
                digest.update(chunk)
        if archive.stat().st_size != data["size"] or digest.hexdigest() != data["sha256"]:
            raise ValueError("WebGL SHA-256")
        prefix = f"{PACKAGE}/_internal/PySide6/"
        with ZipFile(archive) as package:
            if (len(package.infolist()) != len(data["files"])
                    or sum(item.file_size for item in package.infolist()) > MAX_UNPACKED):
                raise ValueError("WebGL ZIP")
            for name in data["files"]:
                dest = replacement / WEBGL_RUNTIME / name
                dest.parent.mkdir(parents=True, exist_ok=True)
                with package.open(prefix + name) as source, dest.open("xb") as output:
                    shutil.copyfileobj(source, output, 256 * 1024)
        if not _webgl_matches(replacement / WEBGL_RUNTIME, data["files"]):
            raise ValueError("WebGL SHA-256")
        archive.unlink()
        (stage / "webgl-required").unlink()
        return stage
    except BaseException:
        shutil.rmtree(stage, ignore_errors=True)
        raise


def stage_release(root, release):
    stage = Path(mkdtemp(prefix=STAGE_PREFIX, dir=root))
    try:
        archive = stage / "release.zip"
        received, digest = 0, sha256()
        with _github(release.asset, "application/octet-stream") as response, archive.open("xb") as output:
            while chunk := response.read(256 * 1024):
                received += len(chunk)
                if received > release.size:
                    raise ValueError("Размер архива не совпадает с данными релиза.")
                digest.update(chunk)
                output.write(chunk)
        if received != release.size or digest.hexdigest() != release.digest:
            raise ValueError("Контрольная сумма или размер архива обновления не совпали.")
        _extract(archive, stage / "helper")
        _probe(stage / "helper" / "MrTor.exe", release.version)
        shutil.copytree(stage / "helper", stage / "replacement")
        if not _preserve_webgl(root, stage / "replacement"):
            size = _webgl_manifest(stage / "replacement")["size"]
            (stage / "webgl-required").write_text(str(size), encoding="ascii")
        archive.unlink()
        return stage
    except BaseException:
        shutil.rmtree(stage, ignore_errors=True)
        raise


def backup_profile(profile, database, stage):
    directory = profile / "Backups"
    directory.mkdir(exist_ok=True)
    target = directory / f"MrTor-before-{stage.name.removeprefix(STAGE_PREFIX)}.sqlite3"
    temporary = target.with_suffix(".tmp")
    try:
        with closing(sqlite3.connect((profile / database).as_uri() + "?mode=ro", uri=True)) as source:
            with closing(sqlite3.connect(temporary)) as backup:
                source.backup(backup)
        temporary.replace(target)
    finally:
        temporary.unlink(missing_ok=True)


def _hidden(executable, *args):
    # A fresh PyInstaller process must load its own _internal directory.
    env = {**os.environ, "PYINSTALLER_RESET_ENVIRONMENT": "1"}
    return subprocess.Popen([str(executable), *map(str, args)], cwd=executable.parent, env=env,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def launch_update(stage, profile, version):
    _hidden(stage / "helper" / "MrTor.exe", "--mrtor-apply-update", os.getpid(), profile, version)


def _probe(executable, version):
    probe = _hidden(executable, "--mrtor-update-probe", version)
    try:
        if probe.wait(timeout=20) != 0:
            raise OSError("Проверка запуска новой версии завершилась ошибкой.")
    finally:
        if probe.poll() is None:
            probe.kill()
            probe.wait()


def _wait_for_exit(pid):
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.argtypes = (ctypes.c_ulong, ctypes.c_int, ctypes.c_ulong)
    kernel.OpenProcess.restype = ctypes.c_void_p
    kernel.WaitForSingleObject.argtypes = (ctypes.c_void_p, ctypes.c_ulong)
    kernel.WaitForSingleObject.restype = ctypes.c_ulong
    kernel.CloseHandle.argtypes = (ctypes.c_void_p,)
    process = kernel.OpenProcess(0x00100000, False, pid)
    if not process:
        if ctypes.get_last_error() == 87:
            return
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        if kernel.WaitForSingleObject(process, 30_000) != 0:
            raise OSError("Предыдущий процесс MrTor не завершился.")
    finally:
        kernel.CloseHandle(process)


def _install(stage, verify):
    root = stage.parent
    previous, replacement = stage / "previous", stage / "replacement"
    if not _preserve_webgl(root, replacement):
        raise OSError("WebGL SHA-256")
    previous.mkdir()
    installed, saved = [], []
    try:
        for name in INSTALL_ITEMS:
            candidate, destination = replacement / name, root / name
            if not candidate.exists():
                continue
            if destination.exists():
                destination.rename(previous / name)
                saved.append(name)
            candidate.rename(destination)
            installed.append(name)
        verify(root / "MrTor.exe")
    except Exception as failure:
        errors = []
        for names, source, target in ((installed, root, replacement), (saved, previous, root)):
            for name in reversed(names):
                try:
                    (source / name).rename(target / name)
                except OSError as exc:
                    errors.append(str(exc))
        if errors:
            raise OSError(f"{failure}\n" + "\n".join(errors)) from failure
        raise


def apply_update(parent_pid, profile, version):
    helper = Path(sys.executable).resolve().parent
    stage = helper.parent
    root = stage.parent
    if helper.name != "helper" or not STAGE_NAME.fullmatch(stage.name) or version != __version__:
        return 2
    try:
        _wait_for_exit(int(parent_pid))
    except (OSError, ValueError) as exc:
        (stage / "error.txt").write_text(str(exc), encoding="utf-8")
        return 1

    def restart(executable):
        _probe(executable, version)
        (stage / "installed.txt").touch()
        _hidden(executable, "--profile", profile, "--mrtor-update-status", stage.name)

    try:
        _install(stage, restart)
    except Exception as exc:
        (stage / "error.txt").write_text(str(exc), encoding="utf-8")
        _hidden(root / "MrTor.exe", "--profile", profile, "--mrtor-update-status", stage.name)
        return 1
    return 0
