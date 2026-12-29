import asyncio
from concurrent.futures import Future
from dataclasses import replace
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch, AsyncMock

from telegram.request import HTTPXRequest

from mrtor import telegram_bot as tb
from mrtor.config import Settings
from mrtor.engine import Engine
from mrtor.worker import Worker
from test_client import LOCAL, wait_until

TOKEN = "123456:" + "x" * 35
MAGNET = "magnet:?xt=urn:btih:" + "a" * 40 + "&dn=Example"


class BotTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=".runtime")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()

    def test_only_recent_direct_messages(self):
        msg = SimpleNamespace(chat=SimpleNamespace(type="private", id=42),
                              from_user=SimpleNamespace(id=42, is_bot=False), text="/list",
                              date=datetime.now(timezone.utc), forward_origin=None, via_bot=None)
        update = SimpleNamespace(message=msg)
        self.assertEqual(tb.private_message(update, {42}, 0), (42, "/list"))
        self.assertIsNone(tb.private_message(update, {43}, 0))
        self.assertIsNone(tb.private_message(update, {42}, time.time()+1))
        msg.chat.type = "group"
        self.assertIsNone(tb.private_message(update, {42}, 0))
        msg.chat.type = "private"
        msg.forward_origin = True
        self.assertIsNone(tb.private_message(update, {42}, 0))
        for value in ("", "user", "-12", "0", "1,", "1, 0"):
            with self.assertRaises(ValueError):
                tb.allowed(value)

    @unittest.skipUnless(sys.platform == "win32", "DPAPI")
    def test_token_stored_encrypted_and_clearable(self):
        data = Settings(bot_enabled=True, bot_ids="42, 43").pack()
        tb.configure(data := dict(data, bot_token=TOKEN, bot_clear=False))
        self.assertNotIn(TOKEN, json.dumps(data))
        self.assertEqual(tb.credentials(Settings.unpack(data)), (TOKEN, {42,43}))
        tb.configure(data := dict(data, bot_token="", bot_clear=True))
        self.assertFalse(data["bot_enabled"])
        self.assertFalse(data["bot_secret"])

    def test_real_engine_commands(self):
        engine = Engine(self.root, lambda _: None, LOCAL)
        self.addCleanup(engine.close)
        self.addCleanup(engine.begin_shutdown)
        engine.apply(replace(engine.settings, bot_enabled=True, language="en",
                             down=500, download_path=str(self.root/"download")))
        def cmd(text):
            return tb.execute(engine, text, engine.update())
        self.assertIn("Added", cmd("/add "+MAGNET))
        self.assertIn("Already listed", cmd(MAGNET))
        key = next(iter(engine.records))
        tid = tb.short_id(key)
        self.assertIn(tid, cmd("/list"))
        self.assertIn("Paused", cmd("/pause "+tid))
        self.assertTrue(engine.records[key].stopped)
        self.assertIn("Resumed", cmd("/resume "+tid))
        self.assertFalse(engine.records[key].stopped)
        cmd("/limit 600 60")
        self.assertEqual(engine.applied_speed[1:3], (500,60))
        cmd("/limit 0 0")
        self.assertEqual(engine.applied_speed[1:3], (500,0))
        for invalid in ("/add C:/secret", "/remove "+tid, "/pause bad", "/limit -1 22"):
            self.assertIn("failed", cmd(invalid))
        self.assertIn(key, engine.records)

    def test_poll_and_send_with_real_telegram_library(self):
        sent, offsets, notices = [], [], []
        async def mock_request(self, url, method, request_data=None, **kwargs):
            endpoint = url.split("/")[-1]
            user = dict(id=42, is_bot=False, first_name="Test")
            chat = dict(id=42, type="private")
            message = dict(message_id=7, chat=chat, date=int(time.time()), text="/test",
                           **{"from":user})
            if endpoint == "getMe":
                result = dict(id=123456, is_bot=True, first_name="Test", username="DemoBot")
            elif endpoint == "getUpdates":
                offsets.append(request_data.parameters.get("offset"))
                if len(offsets) == 1:
                    result = [dict(update_id=88, message=message)]
                else:
                    await asyncio.sleep(30)
                    result = []
            elif endpoint == "sendMessage":
                sent.append(request_data.parameters)
                result = message
            else:
                raise AssertionError(endpoint)
            return 200, json.dumps({"ok":True,"result":result}).encode()

        def dispatch(action, args, future):
            future.set_result("test response")
        with patch.object(HTTPXRequest, "do_request", mock_request), patch.object(tb, "credentials", return_value=(TOKEN, {42})):
            bot = tb.Service(Settings(language="en"), dispatch, notices.append)
            try:
                wait_until(lambda: len(offsets) == 2, 5)
                for kind in ("complete","security","error"):
                    bot.emit(kind)
                wait_until(lambda: len(sent)==4, 5)
                self.assertEqual(offsets[1], 89)
                self.assertTrue(all(int(m["chat_id"]) == 42 for m in sent))
                self.assertEqual(sent[0]["text"], "test response")
                self.assertIn("Download complete", sent[1]["text"])
                self.assertNotIn(TOKEN, repr(notices))
            finally:
                self.assertTrue(bot.close())

    def test_optional_invitation_and_legacy_settings(self):
        for lang in tb.WORDS:
            cfg = Settings.unpack(dict(language=lang, membership_secret="obsolete", membership_origin="obsolete", bot_ids="42"))
            self.assertNotIn("membership_secret",cfg.pack())
            self.assertEqual(cfg.bot_ids,"42")
            for cmd in ("/start", "/help"):
                self.assertIn(tb.CHANNEL_URL, tb.execute(SimpleNamespace(settings=cfg),cmd,[]))
            self.assertNotIn(tb.CHANNEL_URL,tb.execute(SimpleNamespace(settings=cfg),"/test",[]))

    def test_no_subscription_required(self):
        from unittest.mock import AsyncMock, Mock
        from threading import Event

        async def exercise():
            service = tb.Service.__new__(tb.Service)
            service.ids = {42}
            service.stopping = Event()
            service.dispatch = Mock(side_effect=lambda action, args, future: future.set_result("private"))
            bot = AsyncMock()
            await service.reply(bot, 77, "/list")
            service.dispatch.assert_not_called()
            bot.send_message.assert_not_called()
            await service.reply(bot, 42, "/list")
            service.dispatch.assert_called_once()
            bot.send_message.assert_awaited_once_with(42, "private", disable_web_page_preview=True)
            service.queue = asyncio.Queue()
            bot.send_message.reset_mock()
            for text in ("visible",):
                service.queue.put_nowait(text)
            task = asyncio.create_task(service.send_alerts(bot))
            try:
                for _ in range(100):
                    if bot.send_message.await_count:
                        break
                    await asyncio.sleep(.001)
                bot.send_message.assert_awaited_once_with(42, "MrTor · visible")
                bot.get_chat_member.assert_not_called()
            finally:
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
        asyncio.run(exercise())

    def test_vpn_and_revocation(self):
        worker = Worker(self.root)
        worker.engine = SimpleNamespace(settings=Settings(bot_enabled=True, vpn_interface="test"), playback=None)
        with patch.object(tb,"Service") as service:
            worker.sync_bot()
            service.assert_not_called()
        worker.engine.settings = Settings(bot_enabled=True)
        future = Future()
        worker.service_request("telegram", (object(),42,"/list"),future)
        self.assertIsInstance(future.exception(), RuntimeError)
