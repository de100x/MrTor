from pathlib import Path
import ctypes
import subprocess
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch

from mrtor import desktop


class WindowsAutostartTest(unittest.TestCase):
    def setUp(self):
        self.executable = Path.cwd() / "Папка MrTor" / "MrTor.exe"
        self.profile = self.executable.parent / "Data"
        self.winreg = MagicMock(REG_SZ=1, KEY_SET_VALUE=2)
        self.enterContext(patch.dict(sys.modules, winreg=self.winreg))
        self.enterContext(patch.object(desktop, "sys", SimpleNamespace(
            platform="win32", frozen=True, executable=str(self.executable))))

    def test_windows_registration_opens_window_and_retains_custom_profile(self):
        for profile, args in ((self.profile, [str(self.executable)]),
                              (self.profile / "Другой профиль", [str(self.executable), "--profile",
                                                                 str(self.profile / "Другой профиль")])):
            with self.subTest(profile=profile):
                desktop.set_autostart(True, profile)
                key = self.winreg.CreateKey.return_value.__enter__.return_value
                self.winreg.SetValueEx.assert_called_once_with(
                    key, "MrTorPortable", 0, self.winreg.REG_SZ, subprocess.list2cmdline(args))
                self.winreg.SetValueEx.reset_mock()

    def test_windows_reports_old_current_and_blocked_registrations(self):
        current = [str(self.executable)]
        explicit = [*current, "--profile", str(self.profile)]
        for args, approval, expected in (
            (current, None, desktop.WindowsAutostart(True, False, False)),
            ([*current, "--minimized"], None, desktop.WindowsAutostart(True, True, False)),
            ([*explicit, "--minimized"], b"\x03" + bytes(11), desktop.WindowsAutostart(True, True, True)),
            ([str(self.executable.parent.parent / "MrTor.exe")], None, desktop.WindowsAutostart(False, False, False)),
            ([], None, desktop.WindowsAutostart(False, False, False)),
        ):
            with self.subTest(args=args, approval=approval):
                self.winreg.QueryValueEx.side_effect = [
                    (subprocess.list2cmdline(args), 1) if args else FileNotFoundError(),
                    (approval, 3) if approval else FileNotFoundError(),
                ]
                self.assertEqual(desktop.windows_autostart_state(self.profile), expected)

    def test_protocol_registration_advertises_links_with_a_quoted_open_command(self):
        registry = {}
        self.winreg.OpenKey.side_effect = FileNotFoundError
        self.winreg.CreateKey.side_effect = lambda _, path: MagicMock(__enter__=lambda _: path)
        self.winreg.SetValueEx.side_effect = lambda key, name, _, kind, value: registry.setdefault(key, {}).update({name: value})
        with patch.object(ctypes, "windll", create=True):
            desktop.register_windows_protocols(self.profile)

        self.assertEqual(registry[desktop.REGISTERED_APPS_KEY], {"MrTor": desktop.CAPABILITIES_KEY})
        self.assertEqual(registry[desktop.CAPABILITIES_KEY + r"\URLAssociations"],
                         {"magnet": "MrTor.Magnet", "mrtor": "mrtor"})
        for class_name in ("MrTor.Magnet", "mrtor", "magnet"):
            root = desktop.CLASSES_KEY + "\\" + class_name
            self.assertIn("URL Protocol", registry[root])
            self.assertEqual(registry[root + r"\shell\open\command"][""], f'"{self.executable}" --open-url "%1"')

    def test_protocol_registration_leaves_another_magnet_handler_untouched(self):
        self.winreg.QueryValueEx.side_effect = FileNotFoundError
        with patch.object(ctypes, "windll", create=True):
            desktop.register_windows_protocols(self.profile)
        self.assertNotIn(desktop.CLASSES_KEY + r"\magnet", [call.args[1] for call in self.winreg.CreateKey.call_args_list])
