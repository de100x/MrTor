import unittest
from datetime import datetime
from unittest.mock import patch, Mock

from mrtor.config import Settings, WeekSlot
from mrtor.network_mode import speed_policy, Connection
from mrtor import activity
from mrtor.engine import Engine


class ScheduleTest(unittest.TestCase):
    def setUp(self):
        self.s = Settings(week_enabled=True, week_slots=[
            WeekSlot(64, "22:00", "02:00", 500, 90),
            WeekSlot(1, "01:00", "03:00", 700, 40)])
        self.monday = datetime(2026, 1, 5, 1)

    def test_rollover(self):
        s = Settings.unpack(self.s.pack())
        self.assertEqual(self.s, s)
        self.assertFalse(Settings.unpack({}).week_enabled)
        for day, hour, expected in [(4, 21, (0, 0)), (4, 22, (500, 90)), (5, 0, (500, 90)),
                                    (5, 1, (500, 40)), (5, 2, (700, 40)), (5, 3, (0, 0)),
                                    (6, 1, (0, 0))]:
            self.assertEqual(speed_policy(s, None, None, datetime(2026, 1, day, hour))[1:3], expected)

    def test_manual_and_daily(self):
        s = self.s
        s.schedule = True
        s.start = s.end = "00:00"
        s.alt_down = 78
        self.assertEqual(speed_policy(s, None, False, self.monday)[1], 0)
        self.assertEqual(speed_policy(s, None, True, self.monday)[1], 78)
        self.assertEqual(speed_policy(s, None, None, self.monday.replace(hour=8))[1], 78)
        s.week_slots.append(WeekSlot(1, "09:00", "09:00", pause=True))
        self.assertTrue(speed_policy(s, None, None, self.monday)[4])

    def test_stricter_limits(self):
        s = self.s
        s.network_mode = "auto"
        s.games_enabled = s.calls_enabled = True
        s.game_down, s.call_up = 200, 30
        s.vpn_down = 125
        s.vpn_pause = False
        self.assertTrue(speed_policy(s, None, None, self.monday)[4])
        conn = Connection(True, True)
        self.assertTrue(speed_policy(s, conn, None, self.monday, (True, True))[4])
        s.metered_pause = False
        self.assertEqual(speed_policy(s, conn, None, self.monday, (True, True))[1:3], (125, 30))
        s.week_slots[0].pause = True
        self.assertTrue(speed_policy(s, conn, None, self.monday)[4])

    @unittest.skipUnless(activity.sys.platform == "win32", "Windows Core Audio")
    def test_capture_and_foreground(self):
        s = Settings(games_enabled=True, calls_enabled=True, game_processes=" Game.EXE ; xyz.exe")
        with patch.object(activity.sys, "platform", "win32"), patch.object(activity, "foreground", return_value=42), \
             patch.object(activity, "microphone_pids", return_value=[43]) as mic, \
             patch("psutil.Process") as proc:
            proc.side_effect = lambda pid: Mock(**{"name.return_value": "game.exe" if pid == 42 else "Zoom.exe"})
            self.assertEqual(activity.probe(activity.targets(s)), (True, True))
            mic.return_value = []
            s.game_processes = "othergame.exe"
            self.assertEqual(activity.probe(activity.targets(s)), (False, False))

    def test_engine_restores_limits(self):
        engine = Mock(settings=Settings(games_enabled=True, calls_enabled=True, up=110),
                      connection=None, manual_alt=None, activity=(True, False))
        for signals, expected in [((True, False), (2048, 110)), ((True, True), (1024, 96)),
                                  ((False, False), (0, 110))]:
            engine.activity = signals
            Engine._apply_speed(engine)
            engine.session.apply_settings.assert_called_with(
                {"download_rate_limit": expected[0]*1024, "upload_rate_limit": expected[1]*1024})
