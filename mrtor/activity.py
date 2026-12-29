"""Local Windows activity signals. No audio samples are read."""
import ctypes
import logging
import re
from functools import lru_cache
import sys



def targets(settings):
    def names(value):
        return frozenset(s.strip().casefold() for s in re.split("[,;]", value) if s.strip())
    return (names(settings.game_processes) if settings.games_enabled else frozenset(),
            names(settings.call_processes) if settings.calls_enabled else frozenset())


def foreground():
    api = ctypes.WinDLL("user32")
    api.GetForegroundWindow.restype = ctypes.c_void_p
    pid = ctypes.c_uint32()
    api.GetWindowThreadProcessId(ctypes.c_void_p(api.GetForegroundWindow()), ctypes.byref(pid))
    return pid.value


def microphone_pids():
    from pycaw.constants import DEVICE_STATE, EDataFlow
    from pycaw.utils import AudioUtilities
    from pycaw.api.audiopolicy import IAudioSessionControl2
    result = set()
    for device in AudioUtilities.GetAllDevices(EDataFlow.eCapture.value, DEVICE_STATE.ACTIVE.value):
        sessions = device.AudioSessionManager.GetSessionEnumerator()
        for i in range(sessions.GetCount()):
            session = sessions.GetSession(i).QueryInterface(IAudioSessionControl2)
            if session.GetState() == 1:
                result.add(session.GetProcessId())
    return result


@lru_cache(maxsize=1)
def _warn_capture():
    logging.exception("Cannot detect active microphone sessions")


def capture_matches(matches, calls):
    import comtypes
    comtypes.CoInitialize()
    try:
        return any(matches(pid, calls) for pid in microphone_pids())
    finally:
        comtypes.CoUninitialize()


def probe(key):
    if sys.platform != "win32":
        return False, False
    import psutil

    def matches(pid, names):
        try:
            return bool(pid and psutil.Process(pid).name().casefold() in names)
        except (OSError, psutil.Error):
            return False

    games, calls = key
    game = bool(games and matches(foreground(), games))
    call = False
    if calls:
        try:
            call = capture_matches(matches, calls)
        except Exception:
            _warn_capture()
    return game, call
