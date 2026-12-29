from dataclasses import dataclass
import json
import os
from pathlib import Path
from subprocess import SubprocessError, check_output
from sys import platform


MODES = (("off", "Обычное расписание"), ("auto", "Автоматически"), ("home", "Дом"),
         ("night", "Ночь"), ("metered", "Модем"), ("vpn", "VPN"))
MODE_LABELS = dict(MODES) | {"pending": "Определение сети", "unknown": "Тип сети неизвестен"}


@dataclass(frozen=True)
class Connection:
    metered: bool = False
    vpn: bool = False


WINDOWS_PROBE = r"""
$ErrorActionPreference = 'Stop'
$ni = [Windows.Networking.Connectivity.NetworkInformation, Windows, ContentType=WindowsRuntime]
$p = $ni::GetInternetConnectionProfile()
$limited = $false
$tunnel = $false
if ($p) {
    $cost = $p.GetConnectionCost()
    $limited = $p.IsWwanConnectionProfile -or $cost.NetworkCostType.ToString() -in @('Fixed','Variable') -or $cost.Roaming -or $cost.OverDataLimit
    $tunnel = $p.NetworkAdapter.IanaInterfaceType -in @(23,131)
}
try {
    $active = Get-NetAdapter -ErrorAction Stop | Where-Object {
        $_.Status -eq 'Up' -and ($_.InterfaceType -in @(23,131) -or
        ($_.Name + ' ' + $_.InterfaceDescription) -match 'VPN|WireGuard|Wintun|Tailscale|OpenVPN|TAP-Windows')
    }
    if ($active) { $tunnel = $true }
} catch {}
@{metered=[bool]$limited;vpn=[bool]$tunnel} | ConvertTo-Json -Compress
"""


def detect_connection():
    try:
        if platform == "win32":
            shell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
            payload = check_output([str(shell), "-NoProfile", "-NonInteractive", "-Command", WINDOWS_PROBE],
                                   creationflags=0x08000000, timeout=7)
            return Connection(**json.loads(payload))
        if platform.startswith("linux"):
            routes = json.loads(check_output(["ip", "-j", "route", "show", "default"], timeout=3))
            if not routes:
                routes = json.loads(check_output(["ip", "-6", "-j", "route", "show", "default"], timeout=3))
            active = check_output(["nmcli", "-t", "--escape", "no", "-f", "TYPE", "connection", "show", "--active"],
                                  timeout=3).decode().splitlines()
            primary = min(routes, key=lambda route: route.get("metric", 0), default={}).get("dev")
            metered = False
            if primary:
                state = check_output(["nmcli", "-g", "GENERAL.METERED", "device", "show", primary],
                                     env={**os.environ, "LC_ALL": "C"}, timeout=3).decode()
                metered = state.strip().casefold().startswith("yes")
            metered = metered or any(kind in ("gsm", "cdma") for kind in active)
            return Connection(metered, any(kind in ("vpn", "wireguard", "tun", "ppp") for kind in active))
    except (OSError, SubprocessError, KeyError, ValueError, TypeError):
        return None
    return None


def speed_policy(settings, connection, manual_alt, now=None, activity=(False, False)):
    from datetime import datetime
    now = now or datetime.now()
    mode = settings.network_mode
    alternate = settings.scheduled_now(now) if manual_alt is None else manual_alt
    if mode in ("home", "night"):
        alternate = mode == "night"
    down, up = ((settings.alt_down, settings.alt_up) if alternate else (settings.down, settings.up))
    metered = mode == "metered" or mode == "auto" and connection is not None and connection.metered
    vpn = mode == "vpn" or mode == "auto" and connection is not None and connection.vpn
    label = "" if mode == "off" else ("night" if alternate else "home")
    paused = False
    if mode == "auto" and connection is None:
        return alternate, down, up, "unknown", True
    if settings.week_enabled and manual_alt is None:
        slots = [slot for slot in settings.week_slots if slot.matches(now)]
        if slots:
            label = "weekly"
            paused = any(s.pause for s in slots)
            down = min((s.down for s in slots if s.down > 0), default=0)
            up = min((s.up for s in slots if s.up > 0), default=0)
    if metered:
        label = "metered"
        paused = paused or settings.metered_pause
        down = min(filter(None, (down, settings.metered_down)), default=0)
        up = min(filter(None, (up, settings.metered_up)), default=0)
    if vpn:
        label = "metered" if metered else "vpn"
        paused = paused or settings.vpn_pause
        down = min(filter(None, (down, settings.vpn_down)), default=0)
        up = min(filter(None, (up, settings.vpn_up)), default=0)
    game, call = activity
    if game and settings.games_enabled:
        down = min(filter(None, (down, settings.game_down)), default=0)
        up = min(filter(None, (up, settings.game_up)), default=0)
        if not paused:
            label = "game"
    if call and settings.calls_enabled:
        down = min(filter(None, (down, settings.call_down)), default=0)
        up = min(filter(None, (up, settings.call_up)), default=0)
        if not paused:
            label = "call"
    return alternate, down, up, label, paused
