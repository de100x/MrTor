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
    for name in ("pyinstaller", "defusedxml", "regex", "cryptography", "pyotp", "cffi", "pycparser",
                 "segno", "zxing-cpp", "PyChromecast", "async-upnp-client", "aiohttp", "zeroconf",
                 "aiohappyeyeballs", "aiosignal", "attrs", "casttube", "certifi", "charset-normalizer",
                 "frozenlist", "idna", "ifaddr", "multidict", "propcache", "protobuf", "python-didl-lite",
                 "requests", "typing_extensions", "urllib3", "voluptuous", "yarl",
                 "pywebpush", "py-vapid", "http-ece", "python-telegram-bot", "httpx", "httpcore", "anyio", "h11", "psutil", "pycaw", "comtypes"):
        package = distribution(name)
        for entry in package.files or ():
            if entry.name.startswith(("LICENSE", "COPYING")) and ".dist-info" in str(entry):
                yield package.locate_file(entry), f"{name}-{entry.name}"


def release_documents(version):
    from mrtor.i18n import LANGUAGES
    codes = {code for code, _ in LANGUAGES}
    required = {"ru", "en", "de", "es", "tr", "fr", "pt-BR", "pl", "it"}
    if required - codes:
        raise ValueError(f"Missing desktop languages: {sorted(required - codes)}")
    files = [(ROOT / "change.txt", "change.txt")]
    for code in sorted(codes):
        suffix = "" if code == "en" else "_" + code.upper().replace("-", "_")
        for stem, extension in (("portable/README", ".txt"), ("portable/docs/architecture", ".md"), ("portable/docs/web-api", ".md")):
            path = stem + suffix + extension
            files.append((ROOT / path, path.removeprefix("portable/")))
    for guide in sorted((ROOT / "portable/docs/v2").glob("*/*.md")):
        files.append((guide, guide.relative_to(ROOT / "portable").as_posix()))
    for source, name in files:
        if not source.is_file() or not source.read_text(encoding="utf-8-sig").strip():
            raise ValueError(f"Missing document: {name}")
    changes = files[0][0].read_text(encoding="utf-8-sig")
    if not all(marker in changes for marker in ("[EN]", "[RU]", f"v{version}")):
        raise ValueError("change.txt must include the release version and [EN] and [RU] sections")
    return files


def write_documents(output, folder, documents):
    # 1.0.5 only accepts README.txt and change.log outside its approved directories.
    output.write(ROOT / "portable/docs/v2/fluid.gif", f"{folder}/docs/v2/fluid.gif")
    for source, name in documents:
        body = source.read_text(encoding="utf-8")
        if name == "change.txt":
            output.writestr(f"{folder}/change.log", body)
            name = "docs/change.txt"
        elif name == "README.txt":
            body = body.replace("→ change.txt", "→ docs/change.txt")
            body += "\nLocalized guides: docs/README_*.txt\n"
        elif name.startswith("README_"):
            body = body.replace("→ docs/", "→ ")
            name = "docs/" + name
        output.writestr(f"{folder}/{name}", body)


def build(version: str) -> Path:
    from mrtor.updates import UPDATE_MANIFEST, portable_archive_name
    documents = release_documents(version)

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
        command.extend(("--add-data", f"{ROOT / 'MrTor-logo.png'};."))
        for page in ("webui.html", "fluid.html", "player.html", "language.html", "login.html", "pwa.js", "sw.js"):
            command.extend(("--add-data", f"{ROOT / 'mrtor' / page};mrtor"))
        command.extend(("--add-data", f"{ROOT / 'mrtor' / 'plugin_host.py'};mrtor"))
        command.extend(("--add-data", f"{ROOT / 'mrtor' / 'release-repository.txt'};mrtor"))
        # The Codex Python runtime loads its certificate distrust list beside ssl.py.
        rejected_certificates = Path(ssl.__file__).with_name("codex-rejected-cas.pem")
        if rejected_certificates.is_file():
            command.extend(("--add-data", f"{rejected_certificates};."))
        command.extend(("--collect-all", "zeroconf", "--collect-all", "pychromecast"))
        command.extend(("--collect-submodules", "pycaw", "--hidden-import", "comtypes.stream"))
        command.extend(("--hidden-import", "anyio._backends._asyncio", "--copy-metadata", "python-telegram-bot"))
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
        for module in ("QtWebEngineWidgets", "QtWebEngineCore", "QtWebEngineQuick"):
            command.extend(("--exclude-module", "PySide6." + module))
        command.append(str(ROOT / "mrtor_app.pyw"))
        subprocess.run(command, check=True, cwd=ROOT, env=env)

        bundle = work / "stage" / "MrTor"
        files = sorted(path for path in bundle.rglob("*") if path.is_file())
        names = {path.name.lower() for path in files}
        required = {"mrtor.exe", "python312.dll", "qt6widgets.dll", "qwindows.dll", "qt6multimedia.dll",
                    "ffmpegmediaplugin.dll", "fluid.html", *MEDIA_LIBRARIES, *RUNTIME_NAMES}
        if any("webengine" in name for name in names):
            raise RuntimeError("Qt WebEngine leaked into base package")
        missing = required - names
        if missing or not any(path.parent.name == "libtorrent" and path.suffix == ".pyd" for path in files):
            raise RuntimeError(f"В сборке отсутствуют необходимые компоненты: {sorted(missing)}")
        probe_env = {key: value for key, value in env.items() if key != "SSLKEYLOGFILE"}
        probe = subprocess.run([str(bundle / "MrTor.exe"), "--mrtor-update-probe", version],
                               cwd=bundle, env=probe_env, timeout=20)
        if probe.returncode:
            raise RuntimeError(f"Собранный MrTor не прошёл проверку запуска и TLS ({probe.returncode})")

        from tools.webgl_pack import build_addon
        addon = build_addon(pyside, bundle, work, version)
        # Ship the expected file hashes only. The optional binaries remain separate.
        with ZipFile(addon) as package, addon.open("rb") as stream:
            prefix = f"{folder}/_internal/PySide6/"
            expected = {}
            for entry in package.infolist():
                if not entry.filename.startswith(prefix):
                    raise ValueError(entry.filename)
                with package.open(entry) as source:
                    expected[entry.filename[len(prefix):]] = file_digest(source, "sha256").hexdigest()
            webgl = {"files": expected, "size": addon.stat().st_size,
                     "sha256": file_digest(stream, "sha256").hexdigest()}
        staged_archive = work / archive.name
        with ZipFile(staged_archive, "w", ZIP_DEFLATED, compresslevel=6) as output:
            for path in files:
                output.write(path, f"{folder}/{path.relative_to(bundle).as_posix()}")
            output.writestr(f"{folder}/_internal/webgl-pack.json", json.dumps(webgl))
            write_documents(output, folder, documents)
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
        for source, target in ((staged_archive, archive), (staged_manifest, out / UPDATE_MANIFEST),
                               (addon, out / addon.name), (addon.with_suffix(".sha256"), out / addon.with_suffix(".sha256").name)):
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
