"""Private Telegram commands, confined to the engine thread via Worker.service_request."""
import asyncio
from base64 import b64decode, b64encode
from concurrent.futures import Future
import ctypes as ct
from dataclasses import replace
from hashlib import sha256
import re
from threading import Event, Thread
from time import time, monotonic

from .bot_text import WORDS, CHANNEL_URL, INVITE


class Blob(ct.Structure):
    _fields_ = [("size", ct.c_uint32), ("data", ct.c_void_p)]


def dpapi(data, decrypt=False):
    """Use the Windows user's DPAPI store, never a portable plaintext token."""
    buf = ct.create_string_buffer(data)
    source = Blob(len(data), ct.addressof(buf))
    output = Blob()
    api = ct.windll.crypt32
    call = api.CryptUnprotectData if decrypt else api.CryptProtectData
    if not call(ct.byref(source), None, None, None, None, 1, ct.byref(output)):
        raise ValueError("Telegram")
    try:
        return ct.string_at(output.data, output.size)
    finally:
        ct.windll.kernel32.LocalFree(ct.c_void_p(output.data))


def allowed(text):
    parts = [s.strip() for s in text.split(",")]
    if not 1 <= len(parts) <= 16 or not all(re.fullmatch(r"[1-9][0-9]{0,15}", s) for s in parts):
        raise ValueError("Telegram ID")
    return frozenset(map(int, parts))


def token(text):
    if not re.fullmatch(r"[1-9][0-9]{4,15}:[A-Za-z0-9_-]{30,128}", text):
        raise ValueError("Telegram")
    return text


def credentials(settings):
    return token(dpapi(b64decode(settings.bot_secret, validate=True), True).decode()), allowed(settings.bot_ids)


def configure(values):
    new = values.pop("bot_token").strip()
    if values.pop("bot_clear"):
        values.update(bot_secret="", bot_enabled=False)
        return
    elif new:
        values["bot_secret"] = b64encode(dpapi(token(new).encode())).decode()
    if values["bot_enabled"]:
        allowed(values["bot_ids"])
        token(dpapi(b64decode(values["bot_secret"], validate=True), True).decode())


def short_id(key):
    return sha256(key.encode()).hexdigest()[:10]


def execute(engine, text, rows):
    w = WORDS[engine.settings.language]
    action, _, args = text.strip().partition(" ")
    args = args.strip()
    if text.lower().startswith("magnet:?"):
        action, args = "/add", text.strip()
    if action in ("/help", "/start") and not args:
        return (f"MrTor\n/list 1 · {w[20]}\n/add magnet:?…\n/pause ID · {w[13]}\n/resume ID · {w[14]}\n"
                f"/limit 1024 256 · ↓ ↑ {w[22]}\n/limit 0 0 · {w[21]}\n/test · {w[23]}\n\n"
                f"{INVITE[engine.settings.language]}\n{CHANNEL_URL}")
    if action == "/test":
        return "MrTor · " + w[23]
    if action == "/list":
        from .i18n import localized
        from .transfer_view import STATES
        if not rows:
            return w[9]
        pages = (len(rows)+9)//10
        if args and not re.fullmatch("[1-9][0-9]{0,5}", args):
            return w[10]
        page = min(int(args or "1"), pages)
        lines = [f"MrTor · {w[20]} {page}/{pages}"]
        for row in rows[(page-1)*10:page*10]:
            state = w[18] if row.error else localized(STATES[row.state][0], engine.settings.language)
            name = re.sub(r"[\x00-\x1f\u202a-\u202e\u2066-\u2069]", " ", row.name)[:110]
            lines.append(f"{short_id(row.key)} · {row.progress:.0%} · {state}\n{name}")
        return "\n\n".join(lines)
    if action == "/add" and args.lower().startswith("magnet:?") and len(args) <= 4096:
        key, added = engine.add(args, kind="magnet", origin="Telegram")
        return f"{w[11 if added else 12]} · {short_id(key)}"
    if action in ("/pause", "/resume", "/start"):
        matches = [k for k in engine.records if short_id(k) == args.lower()]
        if len(matches) != 1:
            return w[10]
        key = matches[0]
        if action != "/pause" and engine.risk(key) == 3:
            return w[19]
        engine.change(key, "pause" if action == "/pause" else "resume")
        if engine.records[key].stopped != (action == "/pause"):
            return w[10]
        return w[13 if action == "/pause" else 14] + " · " + short_id(key)
    if action == "/limit":
        if args:
            if not re.fullmatch(r"[0-9]{1,7} +[0-9]{1,7}", args):
                return w[10]
            down, up = map(int, args.split())
            if max(down, up) > 2_000_000:
                return w[10]
            updated = replace(engine.settings, bot_down=down, bot_up=up)
            engine.store.save_settings(updated)
            engine.settings = updated
            engine._apply_speed()
        return f"{w[15]} · {engine.settings.bot_down} {w[22]}\n{w[16]} · {engine.settings.bot_up} {w[22]}\n{w[21]}"
    return w[10] + " · /help"


def private_message(update, ids, since):
    msg = update.message
    if (not msg or not msg.text or not msg.from_user or msg.from_user.is_bot
            or msg.chat.type != "private" or msg.chat.id != msg.from_user.id
            or msg.from_user.id not in ids or msg.forward_origin or msg.via_bot
            or msg.date.timestamp() < since):
        return None
    return msg.chat.id, msg.text


class Service:
    def __init__(self, settings, dispatch, notify):
        self.secret, self.ids = credentials(settings)
        self.dispatch, self.notify = dispatch, notify
        self.words = WORDS[settings.language]
        self.alerts = settings.bot_alerts
        self.since = int(time())
        self.offset = None
        self.loop = self.task = None
        self.stopping = Event()
        self.connected = None
        self.thread = Thread(target=self.run, name="MrTor-Telegram", daemon=True)
        self.thread.start()

    def run(self):
        asyncio.run(self.main())

    def close(self):
        self.stopping.set()
        try:
            if self.loop and self.task:
                self.loop.call_soon_threadsafe(self.task.cancel)
        except RuntimeError:
            pass
        self.thread.join(timeout=4)
        return not self.thread.is_alive()

    def status(self, value):
        if self.connected != value and not self.stopping.is_set():
            self.connected = value
            self.notify("Telegram · " + self.words[7 if value else 8])

    async def main(self):
        self.queue = asyncio.Queue(64)
        self.last = {}
        self.task = asyncio.current_task()
        self.loop = asyncio.get_running_loop()
        delay = 2
        try:
            while not self.stopping.is_set():
                try:
                    from telegram import Bot
                    from telegram.request import HTTPXRequest
                    def request():
                        return HTTPXRequest(httpx_kwargs={"follow_redirects": False, "trust_env": False})
                    async with Bot(self.secret, request=request(), get_updates_request=request()) as bot:
                        self.status(True)
                        sender = asyncio.create_task(self.send_alerts(bot))
                        try:
                            while not self.stopping.is_set():
                                batch = await bot.get_updates(offset=self.offset, timeout=15, allowed_updates=["message"])
                                delay = 2
                                for update in batch:
                                    self.offset = update.update_id + 1
                                    message = private_message(update, self.ids, max(self.since, int(time())-120))
                                    if message and not self.stopping.is_set():
                                        await self.reply(bot, *message)
                        finally:
                            sender.cancel()
                            await asyncio.gather(sender, return_exceptions=True)
                except Exception:
                    self.status(False)
                    await asyncio.sleep(delay)
                    delay = min(delay*2, 60)
        except asyncio.CancelledError:
            pass

    async def reply(self, bot, chat, text):
        if chat not in self.ids or self.stopping.is_set():
            return
        future = Future()
        self.dispatch("telegram", (self, chat, text), future)
        try:
            result = await asyncio.wait_for(asyncio.wrap_future(future), 10)
        except Exception:
            result = self.words[10]
        if not self.stopping.is_set():
            await bot.send_message(chat, result, disable_web_page_preview=True)

    def emit(self, kind, reason=""):
        if self.alerts and self.loop and not self.stopping.is_set():
            try:
                self.loop.call_soon_threadsafe(self.enqueue, kind)
            except RuntimeError:
                pass

    def enqueue(self, kind):
        if self.queue.full() or monotonic()-self.last.get(kind, -1000) < (60 if kind=="security" else 2):
            return
        self.last[kind] = monotonic()
        self.queue.put_nowait(self.words[{"complete":17, "error":18, "security":19}[kind]])

    async def send_alerts(self, bot):
        while True:
            text = await self.queue.get()
            for user in self.ids:
                try:
                    if not self.stopping.is_set():
                        await bot.send_message(user, "MrTor · " + text)
                except Exception:
                    self.status(False)
