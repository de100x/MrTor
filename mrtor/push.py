"""Profile-local Web Push subscriptions. No torrent metadata leaves the client."""
from base64 import urlsafe_b64decode, urlsafe_b64encode
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from hashlib import sha256
import json
import re
from threading import RLock
from time import monotonic
from urllib.parse import urlsplit

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from py_vapid import Vapid
from pywebpush import WebPushException, webpush
from requests import Session

from .web_security import database

KINDS = {"complete", "error", "security"}
HOSTS = {"fcm.googleapis.com", "updates.push.services.mozilla.com", "web.push.apple.com",
         "push.services.mozilla.com", "wns2-bl2p.notify.windows.com"}


def validate(subscription):
    url = subscription["endpoint"]
    if not isinstance(url, str) or not re.fullmatch(r"https://[a-z0-9.-]+/[a-zA-Z0-9_./%:?=&~-]{1,3072}", url):
        raise ValueError
    host = urlsplit(url).hostname
    if host not in HOSTS and not host.endswith((".notify.windows.com", ".push.apple.com")):
        raise ValueError
    keys = subscription["keys"]
    for field, size in (("p256dh", 65), ("auth", 16)):
        text = keys[field]
        if not re.fullmatch(r"[\w-]{20,88}", text, re.ASCII):
            raise ValueError
        raw = urlsafe_b64decode(text + "===")
        if len(raw) != size:
            raise ValueError
        if field == "p256dh":
            ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), raw)
    return {"endpoint": url, "keys": {k: keys[k] for k in ("auth", "p256dh")}}


class Direct(Session):
    def post(self, url, **kwargs):
        kwargs["allow_redirects"] = False
        return super().post(url, **kwargs)


def deliver(key, subscription, kind, lang):
    with Direct() as client:
        try:
            response = webpush(validate(subscription), json.dumps({"kind": kind, "lang": lang}),
                               vapid_private_key=key,
                               vapid_claims={"sub": "https://t.me/MrTor_channel"},
                               timeout=8, ttl=600, requests_session=client)
        except WebPushException as exc:
            response = exc.response
        return response.status_code if response is not None else 0


class Push:
    def __init__(self, profile, config):
        self.profile = profile
        self.lock = RLock()
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="MrTor-push")
        self.pending = set()
        self.last = {}
        self.enabled = False
        self.closed = False
        self.devices = {}
        with closing(database(profile)) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS vapid (id INTEGER PRIMARY KEY, pem BLOB)")
            db.execute("CREATE TABLE IF NOT EXISTS subscriptions(endpoint TEXT PRIMARY KEY, policy TEXT, data TEXT)")
            signer = Vapid()
            signer.generate_keys()
            db.execute("INSERT OR IGNORE INTO vapid VALUES(1,?)", (signer.private_pem(),))
            self.signer = Vapid.from_pem(db.execute("SELECT pem FROM vapid WHERE id=1").fetchone()[0])
            # py-vapid's contact regex accepts only a bare HTTPS host. RFC 8292 §2.1
            # permits the fixed HTTPS contact URI above, including the channel path.
            self.signer.conf["no-strict"] = True
        public = self.signer.public_key.public_bytes(serialization.Encoding.X962,
                                                    serialization.PublicFormat.UncompressedPoint)
        self.public = urlsafe_b64encode(public).decode().rstrip("=")
        self.configure(config)

    def configure(self, config):
        fingerprint = sha256(repr((config.user, config.digest, config.otp_secret, config.allowed,
                                   config.address, config.port)).encode()).hexdigest()
        with self.lock:
            self.enabled = not config.vpn
            if fingerprint == getattr(self, "policy", None):
                return
            self.policy = fingerprint
            with closing(database(self.profile)) as db, db:
                db.execute("DELETE FROM subscriptions WHERE policy != ?", (fingerprint,))
                self.devices = {url: json.loads(data) for url, data in
                                db.execute("SELECT endpoint,data FROM subscriptions LIMIT 16")}

    def command(self, data, session):
        with self.lock:
            if self.closed:
                raise ValueError
            action = data["action"]
            url = data.get("endpoint", "")
            if not isinstance(url, str):
                raise ValueError
            if action == "subscribe":
                if not self.enabled:
                    raise ValueError
                sub = validate(data["subscription"])
                url = sub["endpoint"]
                kinds = sorted(set(data["kinds"]))
                if not kinds or not set(kinds) <= KINDS or (url not in self.devices and len(self.devices) >= 16):
                    raise ValueError
                from .i18n import LANGUAGES
                lang = data["lang"]
                if lang not in dict(LANGUAGES):
                    raise ValueError
                device = dict(sub=sub, lang=lang, kinds=kinds, owner=sha256(session.encode()).hexdigest())
                with closing(database(self.profile)) as db, db:
                    db.execute("REPLACE INTO subscriptions VALUES(?,?,?)", (url, self.policy, json.dumps(device)))
                self.devices[url] = device
            elif action == "remove":
                self.remove(url)
            elif action == "test":
                if not self.enabled or url not in self.devices:
                    raise ValueError
                now = monotonic()
                if now - self.last.get("test", -1000) < 10:
                    return {"status": 429}
                self.last["test"] = now
                self.pending = {job for job in self.pending if not job.done()}
                task = self.pool.submit(self.send, self.devices[url], "test")
                self.pending.add(task)
                return task
            elif action != "status":
                raise ValueError
            return dict(key=self.public, enabled=self.enabled, kinds=self.devices.get(url, {}).get("kinds", []))

    def remove(self, url):
        with self.lock:
            if url in self.devices:
                with closing(database(self.profile)) as db, db:
                    db.execute("DELETE FROM subscriptions WHERE endpoint=? AND policy=?", (url, self.policy))
                self.devices.pop(url, None)

    def logout(self, session):
        owner = sha256(session.encode()).hexdigest()
        with self.lock:
            for url, device in list(self.devices.items()):
                if device["owner"] == owner:
                    self.remove(url)

    def emit(self, kind, reason=""):
        with self.lock:
            if not self.enabled or self.closed or not self.devices:
                return
            self.pending = {job for job in self.pending if not job.done()}
            if len(self.pending) >= 32:
                return
            now = monotonic()
            if now - self.last.get((kind, reason), -1000) < (60 if kind == "security" else 3):
                return
            self.last[(kind, reason)] = now
            for device in self.devices.values():
                if kind in device["kinds"]:
                    self.pending.add(self.pool.submit(self.send, device, kind))

    def send(self, device, kind):
        url = device["sub"]["endpoint"]
        with self.lock:
            if self.closed or not self.enabled or self.devices.get(url) is not device:
                return 0
        try:
            status = deliver(self.signer, device["sub"], kind, device["lang"])
        except Exception:
            return 0
        with self.lock:
            if not self.closed and status in (404, 410) and self.devices.get(url) is device:
                self.remove(url)
        return status

    def suspend(self):
        with self.lock:
            if any(not task.done() for task in self.pending):
                return False
            self.enabled = False
            return True

    def close(self):
        with self.lock:
            self.closed = True
        self.pool.shutdown(wait=False, cancel_futures=True)


class Events:
    def __init__(self):
        self.previous = {}
        self.downloading = set()

    def update(self, rows, emit):
        current = {}
        for row in rows:
            high = any(f[0] == 3 for f in row.findings)
            error = row.error or (row.state == "error" or any(f[0] == 2 for f in row.findings))
            old = self.previous.get(row.key, (False, False))
            if high and not old[0]:
                emit("security", "scan")
            if error and old[1] != error:
                emit("error")
            if not row.complete and row.state == "downloading":
                self.downloading.add(row.key)
            if row.complete and not row.scanning and row.key in self.downloading:
                self.downloading.remove(row.key)
                if not high and not error:
                    emit("complete")
            current[row.key] = high, error
        self.downloading.intersection_update(current)
        self.previous = current
