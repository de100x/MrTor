from hashlib import file_digest
import json
import os
import platform
import shutil
import ssl
import subprocess
import sys
from importlib.metadata import distribution
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile


ROOT = Path(__file__).resolve().parents[1]
RUNTIME_NAMES = ("msvcp140.dll", "msvcp140_1.dll", "msvcp140_2.dll", "msvcp140_codecvt_ids.dll",
                 "vcruntime140.dll", "vcruntime140_1.dll", "concrt140.dll")


MEDIA_LIBRARIES = ("avcodec-61.dll", "avformat-61.dll", "avutil-59.dll", "swresample-5.dll", "swscale-8.dll")
PLUGIN_MODULES = ("html.parser", "xml.dom.minidom", "xml.etree.ElementTree", "xml.sax",
                  "http.cookies", "urllib.robotparser", "csv", "bz2", "lzma", "unicodedata")


def make_icon(target: Path):
    from PySide6.QtWidgets import QApplication
    from mrtor.theme import icon

    app = QApplication(["MrTor icon", "-platform", "offscreen"])
    if not icon("brand", size=48).pixmap(96).save(str(target), "ICO"):
        raise OSError(f"Не удалось создать {target}")
    app.quit()


def license_files():
    yield ROOT / "LICENSE", "LICENSE-MrTor.txt"
    yield Path(sys.base_prefix) / "LICENSE.txt", "LICENSE-Python.txt"
    source = ROOT / "portable"
    yield source / "THIRD-PARTY.txt", "THIRD-PARTY.txt"
    for path in sorted((source / "licenses").glob("*.txt")):
        yield path, path.name
    for name in ("pyinstaller", "defusedxml", "regex"):
        package = distribution(name)
        for entry in package.files or ():
            if entry.name.startswith(("LICENSE", "COPYING")) and ".dist-info" in str(entry):
                yield package.locate_file(entry), f"{name}-{entry.name}"


def build(version: str) -> Path:
    from mrtor.updates import UPDATE_MANIFEST, portable_archive_name

    cache = ROOT / ".runtime"
    cache.mkdir(exist_ok=True)
    out = ROOT / "dist"
    out.mkdir(exist_ok=True)
    archive = out / portable_archive_name(version)
    folder = "MrTor-Portable"

    with TemporaryDirectory(prefix="portable-build-", dir=cache) as staging:
        work = Path(staging)
        icon = work / "mrtor.ico"
        make_icon(icon)
        env = {**os.environ, "PYINSTALLER_CONFIG_DIR": str(work / "cache")}
        command = [sys.executable, "-m", "PyInstaller", "--onedir", "--windowed", "--noupx", "--name", "MrTor",
                   "--workpath", str(work / "build"), "--distpath", str(work / "stage"), "--specpath", str(work),
                   "--icon", str(icon)]
        for page in ("webui.html", "player.html"):
            command.extend(("--add-data", f"{ROOT / 'mrtor' / page};mrtor"))
        command.extend(("--add-data", f"{ROOT / 'mrtor' / 'plugin_host.py'};mrtor"))
        command.extend(("--add-data", f"{ROOT / 'mrtor' / 'release-repository.txt'};mrtor"))
        # The Codex Python runtime loads its certificate distrust list beside ssl.py.
        rejected_certificates = Path(ssl.__file__).with_name("codex-rejected-cas.pem")
        if rejected_certificates.is_file():
            command.extend(("--add-data", f"{rejected_certificates};."))
        for module in PLUGIN_MODULES:
            command.extend(("--hidden-import", module))
        shiboken = distribution("shiboken6").locate_file("shiboken6")
        for name in RUNTIME_NAMES:
            runtime = Path(sys.base_prefix) / name
            if not runtime.is_file():
                runtime = shiboken / name
            command.extend(("--add-binary", f"{runtime};."))
        pyside = distribution("PySide6-Addons").locate_file("PySide6")
        for name in MEDIA_LIBRARIES:
            command.extend(("--add-binary", f"{pyside / name};PySide6"))
        command.append(str(ROOT / "mrtor_app.pyw"))
        subprocess.run(command, check=True, cwd=ROOT, env=env)

        bundle = work / "stage" / "MrTor"
        files = sorted(path for path in bundle.rglob("*") if path.is_file())
        names = {path.name.lower() for path in files}
        required = {"mrtor.exe", "python312.dll", "qt6widgets.dll", "qwindows.dll", "qt6multimedia.dll",
                    "ffmpegmediaplugin.dll", *MEDIA_LIBRARIES, *RUNTIME_NAMES}
        missing = required - names
        if missing or not any(path.parent.name == "libtorrent" and path.suffix == ".pyd" for path in files):
            raise RuntimeError(f"В сборке отсутствуют необходимые компоненты: {sorted(missing)}")
        probe_env = {key: value for key, value in env.items() if key != "SSLKEYLOGFILE"}
        probe = subprocess.run([str(bundle / "MrTor.exe"), "--mrtor-update-probe", version],
                               cwd=bundle, env=probe_env, timeout=20)
        if probe.returncode:
            raise RuntimeError(f"Собранный MrTor не прошёл проверку запуска и TLS ({probe.returncode})")

        staged_archive = work / archive.name
        with ZipFile(staged_archive, "w", ZIP_DEFLATED, compresslevel=6) as output:
            for path in files:
                output.write(path, f"{folder}/{path.relative_to(bundle).as_posix()}")
            output.write(ROOT / "portable" / "README.txt", f"{folder}/README.txt")
            output.write(ROOT / "change.log", f"{folder}/change.log")
            output.write(ROOT / "docs" / "architecture.md", f"{folder}/docs/architecture.md")
            output.write(ROOT / "docs" / "web-api.md", f"{folder}/docs/web-api.md")
            for path, name in license_files():
                output.write(path, f"{folder}/Licenses/{name}")
        with ZipFile(staged_archive) as output:
            if member := output.testzip():
                raise RuntimeError(f"Ошибка контрольной суммы в архиве: {member}")
        with staged_archive.open("rb") as source:
            manifest = {"version": version, "size": staged_archive.stat().st_size,
                        "sha256": file_digest(source, "sha256").hexdigest()}
        staged_manifest = work / UPDATE_MANIFEST
        staged_manifest.write_text(json.dumps(manifest) + "\n", encoding="utf-8")
        for source, target in ((staged_archive, archive), (staged_manifest, out / UPDATE_MANIFEST)):
            # Create each release file in dist so it inherits that directory's Windows permissions.
            with NamedTemporaryFile(dir=out, prefix="mrtor-", suffix=".tmp", delete=False) as output:
                distributable = Path(output.name)
            try:
                shutil.copyfile(source, distributable)
                distributable.replace(target)
            finally:
                distributable.unlink(missing_ok=True)
    return archive


if __name__ == "__main__":
    if sys.platform != "win32" or platform.machine() != "AMD64" or sys.version_info[:2] != (3, 12):
        raise SystemExit("Для сборки нужны Windows x64 и Python 3.12 x64")
    sys.path.insert(0, str(ROOT))
    from mrtor import __version__

    print(build(__version__))
