"""Create a version-matched, additive Windows ZIP. Never replace the player's Qt runtime."""
from hashlib import file_digest
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

import pefile


def build_addon(pyside, bundle, destination, version):
    runtime = bundle / "_internal" / "PySide6"
    present = {p.name.lower() for p in runtime.iterdir()}
    available = {p.name.lower(): p for p in pyside.iterdir() if p.suffix.lower() in (".dll", ".pyd", ".exe")}
    pending = ["qtwebengineprocess.exe", "qtwebenginecore.pyd", "qtwebenginewidgets.pyd",
               "qtwebchannel.pyd", "qtpositioning.pyd", "qtprintsupport.pyd", "qtquickwidgets.pyd",
               "qtquick.pyd", "qtqml.pyd", "qtopengl.pyd"]
    files = set()
    while pending:
        name = pending.pop()
        if name in present:
            continue
        present.add(name)
        path = available[name]
        files.add(path)
        with pefile.PE(str(path), fast_load=True) as binary:
            binary.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_IMPORT"]])
            for entry in getattr(binary, "DIRECTORY_ENTRY_IMPORT", []):
                dep = entry.dll.decode("ascii").lower()
                if dep in available:
                    pending.append(dep)
    for folder in ("resources", "translations/qtwebengine_locales"):
        files.update(p for p in (pyside / folder).glob("*") if p.is_file() and ".debug." not in p.name)
    prefix = "MrTor-Portable/_internal/PySide6/"
    pack = destination / f"MrTor-WebGL-{version}-Windows-x64.zip"
    with ZipFile(pack, "w", ZIP_DEFLATED, compresslevel=6) as z:
        for path in sorted(files):
            rel = path.relative_to(pyside).as_posix()
            if not (runtime / rel).exists():
                z.write(path, prefix + rel)
        if not (runtime / "qt.conf").exists():
            z.writestr(prefix+"qt.conf", "[Paths]\r\nPrefix = .\r\n")
    with ZipFile(pack) as z:
        if z.testzip() or prefix+"Qt6WebEngineCore.dll" not in z.namelist():
            raise RuntimeError("Invalid WebGL archive")
    with pack.open("rb") as f:
        digest = file_digest(f,"sha256").hexdigest()
    pack.with_suffix(".sha256").write_text(f"{digest}  {pack.name}\n","ascii")
    return pack
