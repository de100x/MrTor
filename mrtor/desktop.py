import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path


RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
STARTUP_APPROVED_KEY = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run"
CAPABILITIES_KEY = r"Software\MrTor\Capabilities"
REGISTERED_APPS_KEY = r"Software\RegisteredApplications"
CLASSES_KEY = r"Software\Classes"


@dataclass(frozen=True)
class WindowsAutostart:
    registered: bool
    needs_update: bool
    blocked: bool


def _launch_args(profile: Path):
    python = Path(sys.executable)
    frozen = getattr(sys, "frozen", False)
    if frozen:
        args = [str(python)]
    else:
        windowed = python.with_name("pythonw.exe")
        program = windowed if windowed.is_file() else python
        entry = Path(__file__).resolve().parent.parent / "mrtor_app.pyw"
        args = [str(program), str(entry)]
    if not frozen or profile != python.parent / "Data":
        args.extend(("--profile", str(profile)))
    return args


def _windows_value():
    return "MrTorPortable" if getattr(sys, "frozen", False) else "MrTor"


def _read_windows_value(path, value):
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as key:
            return winreg.QueryValueEx(key, value)[0]
    except FileNotFoundError:
        return None


def windows_autostart_state(profile: Path):
    value = _windows_value()
    args = _launch_args(profile)
    command = _read_windows_value(RUN_KEY, value)
    legacy_args = [*args, "--minimized"]
    explicit_profile_args = [args[0], "--profile", str(profile), "--minimized"]
    needs_update = command == subprocess.list2cmdline(legacy_args) or (
        getattr(sys, "frozen", False) and command == subprocess.list2cmdline(explicit_profile_args)
    )
    approval = _read_windows_value(STARTUP_APPROVED_KEY, value)
    # Windows can disable a Run entry in Startup Apps while keeping its command.
    # Only recognize known disabled states and leave this Windows-owned value alone.
    blocked = isinstance(approval, bytes) and approval[:4] in (b"\x03\0\0\0", b"\x07\0\0\0")
    registered = needs_update or command == subprocess.list2cmdline(args)
    return WindowsAutostart(registered, needs_update, blocked)


def set_autostart(enabled: bool, profile: Path):
    args = _launch_args(profile)
    if sys.platform == "win32":
        import winreg

        value = _windows_value()
        command = subprocess.list2cmdline(args)
        if enabled and len(command) > 260:
            raise OSError("Команда автозапуска длиннее 260 символов. Перенесите приложение в папку с более коротким путём.")
        if enabled:
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
                winreg.SetValueEx(key, value, 0, winreg.REG_SZ, command)
        else:
            try:
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, access=winreg.KEY_SET_VALUE) as key:
                    winreg.DeleteValue(key, value)
            except FileNotFoundError:
                pass
    elif sys.platform.startswith("linux"):
        config = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
        target = config / "autostart" / "mrtor-torrent.desktop"
        if enabled:
            target.parent.mkdir(parents=True, exist_ok=True)
            escaped = ['"' + arg.replace('\\', '\\\\\\\\').replace('"', '\\"').replace('$', '\\$')
                       .replace('`', '\\`').replace('%', '%%') + '"' for arg in [*args, "--minimized"]]
            staged = target.with_suffix(".tmp")
            staged.write_text("[Desktop Entry]\nType=Application\nName=MrTor\nExec=" + " ".join(escaped) + "\n",
                              encoding="utf-8")
            staged.replace(target)
        else:
            target.unlink(missing_ok=True)
    else:
        raise OSError("Автозапуск поддерживается в Windows и Linux")


def register_windows_protocols(profile: Path):
    from ctypes import windll
    import winreg

    args = _launch_args(profile)
    command = subprocess.list2cmdline([*args, "--open-url"]) + ' "%1"'
    protocols = {"magnet": "MrTor.Magnet", "mrtor": "mrtor"}
    magnet_root = f"{CLASSES_KEY}\\magnet"
    command_key = r"\shell\open\command"
    previous = _read_windows_value(f"{CLASSES_KEY}\\MrTor.Magnet" + command_key, "")
    magnet_command = _read_windows_value(magnet_root + command_key, "")
    owns_magnet = magnet_command is not None and magnet_command in (previous, command)
    try:
        with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, "magnet"):
            magnet_exists = True
    except FileNotFoundError:
        magnet_exists = False

    def write(path, values):
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, path) as key:
            for name, value in values.items():
                winreg.SetValueEx(key, name, 0, winreg.REG_SZ, value)

    def write_handler(scheme, class_name):
        root = f"{CLASSES_KEY}\\{class_name}"
        write(root, {"": f"URL:MrTor ({scheme})", "URL Protocol": ""})
        write(root + r"\DefaultIcon", {"": f'"{args[0]}",0'})
        write(root + command_key, {"": command})

    for scheme, class_name in protocols.items():
        write_handler(scheme, class_name)
    # The shell needs a base protocol class to discover handlers on a clean system.
    if not magnet_exists or owns_magnet:
        write_handler("magnet", "magnet")

    write(CAPABILITIES_KEY, {"ApplicationName": "MrTor", "ApplicationDescription": "MrTor BitTorrent client",
                             "ApplicationIcon": f'"{args[0]}",0'})
    write(CAPABILITIES_KEY + r"\URLAssociations", protocols)
    write(REGISTERED_APPS_KEY, {"MrTor": CAPABILITIES_KEY})
    windll.shell32.SHChangeNotify(0x08000000, 0, None, None)  # SHCNE_ASSOCCHANGED
