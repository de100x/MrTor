import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from mrtor import profile_sync as sync
from mrtor.config import Settings, Feed, Rule, Category, SearchSource, Watch, WeekSlot


class ProfileSyncTests(unittest.TestCase):
    def setUp(self):
        self.local = Settings(theme="dark", down=110, categories=[Category("video", "local")],
                              feeds=[Feed("https://example.org", 60)], rules=[Rule("show", path="pc")])
        self.remote = Settings(theme="light", down=900, categories=[Category("video", "remote", down=20)],
                               feeds=[Feed("https://example.org", 90)], rules=[Rule("show", path="other", enabled=False)],
                               week_slots=[WeekSlot()], watches=[Watch("private")], vpn_interface="secret",
                               bot_secret="secret", subtitle_secret="secret", web_otp_secret="secret",
                               search_sources=[SearchSource("a", "url", "secret")])
        self.profile = sync.capture(SimpleNamespace(settings=self.remote, ordered=[]))

    def test_conflict_policy_and_paths(self):
        self.assertNotIn("secret", str(self.profile.preferences))
        self.assertNotIn("watches", self.profile.preferences)
        local = sync.combine(self.local, self.profile, False, False)
        self.assertEqual(local, self.local)
        merged = sync.combine(self.local, self.profile, True, False)
        self.assertEqual(merged.categories[0].path, "local")
        self.assertEqual(merged.categories[0].down, 20)
        self.assertEqual(merged.down, 900)
        self.assertEqual(merged.rules[0].path, "pc")
        self.assertFalse(merged.rules[0].enabled)
        self.assertEqual(merged.week_slots, [WeekSlot()])
        self.assertEqual(merged.feeds, self.remote.feeds)
        self.assertEqual(merged.vpn_interface, "")
        restored = sync.combine(self.local, self.profile, True, True)
        self.assertEqual(restored.rules, self.remote.rules)
        self.assertEqual(restored.categories, self.remote.categories)

    def test_failed_write_leaves_previous_copy(self):
        with TemporaryDirectory() as root:
            folder = Path(root)
            with self.assertRaises(ValueError):
                sync.write(folder, "short", self.profile)
            password = "test password for snapshot"
            first = sync.write(folder, password, self.profile)
            with patch.object(Path, "replace", side_effect=OSError):
                with self.assertRaises(OSError):
                    sync.write(folder, password, self.profile)
            self.assertEqual(list(folder.iterdir()), [first])
            self.assertEqual(sync.read(first, password), self.profile)
