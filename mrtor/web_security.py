"""Local HTTPS identity and per-listener authentication state."""
from collections import deque
from contextlib import closing
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from ipaddress import ip_address
import os
from pathlib import Path
import secrets
import sqlite3
import ssl
from tempfile import NamedTemporaryFile
from threading import RLock
import time

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID
import pyotp

SESSION_SECONDS = 3600
TOKEN_SECONDS = 86400
WINDOW = 300
MAX_FAILURES = 5


def identity(profile, address):
    directory = Path(profile) / "WebUI"
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    name = ip_address(address).compressed.replace(":", "_")
    return directory / (name + ".crt"), directory / (name + ".key")


def fingerprint(cert):
    return x509.load_pem_x509_certificate(cert.read_bytes()).fingerprint(hashes.SHA256()).hex(":").upper()


def tls_context(profile, address):
    cert, key = identity(profile, address)
    now = datetime.now(timezone.utc)
    if not cert.exists() or x509.load_pem_x509_certificate(cert.read_bytes()).not_valid_after_utc <= now:
        private = ec.generate_private_key(ec.SECP256R1())
        subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "MrTor WebUI")])
        names = [x509.IPAddress(ip_address(address))]
        if ip_address(address).is_loopback:
            names.append(x509.DNSName("localhost"))
        certificate = (x509.CertificateBuilder().subject_name(subject).issuer_name(subject)
                       .public_key(private.public_key()).serial_number(x509.random_serial_number())
                       .not_valid_before(now - timedelta(minutes=5)).not_valid_after(now + timedelta(days=365))
                       .add_extension(x509.SubjectAlternativeName(names), critical=False)
                       .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
                       .sign(private, hashes.SHA256()))
        for path, data in ((key, private.private_bytes(serialization.Encoding.PEM,
                                                       serialization.PrivateFormat.PKCS8, serialization.NoEncryption())),
                           (cert, certificate.public_bytes(serialization.Encoding.PEM))):
            with NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
                tmp.write(data)
            os.replace(tmp.name, path)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_cert_chain(cert, key)
    return context


def token_digest(value):
    return sha256(value.encode()).hexdigest()


def issue_token():
    raw = secrets.token_urlsafe(32)
    return raw, token_digest(raw), int(time.time()) + TOKEN_SECONDS


def database(profile):
    path = Path(profile) / "WebUI" / "access.sqlite3"
    return sqlite3.connect(path, timeout=2)


def recent_events(profile):
    if not (Path(profile) / "WebUI" / "access.sqlite3").exists():
        return []
    with closing(database(profile)) as db:
        return db.execute("SELECT stamp,ip,method,result FROM events ORDER BY id DESC LIMIT 200").fetchall()


class Access:
    def __init__(self, profile):
        self.profile = profile
        self.lock = RLock()
        self.sessions = {}
        self.failures = deque(maxlen=50)
        self.alert = None
        self.seen = {}
        try:
            self.initialize()
        except sqlite3.Error as exc:
            raise OSError(str(exc)) from exc

    def initialize(self):
        with closing(database(self.profile)) as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY,stamp TEXT,ip TEXT,method TEXT,result TEXT);
                CREATE TABLE IF NOT EXISTS otp(identity TEXT PRIMARY KEY,step INTEGER);
            """)
            now = datetime.now(timezone.utc)
            for timestamp, client in db.execute(
                    "SELECT stamp,ip FROM events WHERE result='failed' AND stamp>=? ORDER BY id",
                    ((now - timedelta(seconds=WINDOW)).isoformat(timespec="seconds"),)):
                age = (now - datetime.fromisoformat(timestamp)).total_seconds()
                self.failures.append((time.monotonic() - max(0, age), client))

    def event(self, ip, method, result):
        stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with closing(database(self.profile)) as db, db:
            db.execute("INSERT INTO events(stamp,ip,method,result) VALUES(?,?,?,?)", (stamp, ip, method, result))
            db.execute("DELETE FROM events WHERE id <= (SELECT max(id) - 1000 FROM events)")
        if self.alert and result in ("blocked", "failed", "denied"):
            self.alert("security", "access")

    def blocked(self, ip):
        now = time.monotonic()
        while self.failures and self.failures[0][0] <= now - WINDOW:
            self.failures.popleft()
        return len(self.failures) >= 50 or sum(client == ip for _, client in self.failures) >= MAX_FAILURES

    def authenticate(self, ip, method, check):
        # Serialize admission and verification so concurrent attempts cannot bypass the limit.
        with self.lock:
            if self.blocked(ip):
                self.event(ip, method, "blocked")
                return 429
            if not check():
                self.failures.append((time.monotonic(), ip))
                self.event(ip, method, "failed")
                return 401
            now = time.monotonic()
            key = (ip, method)
            if method == "login" or self.seen.get(key, 0) <= now:
                self.event(ip, method, "ok")
                if len(self.seen) >= 256:
                    self.seen.clear()
                self.seen[key] = now + 60
            return 200

    def verify_otp(self, secret, code):
        if not secret:
            return True
        if not isinstance(code, str) or not code.isascii() or not code.isdigit() or len(code) != 6:
            return False
        step = int(time.time()) // 30
        otp = pyotp.TOTP(secret)
        for counter in (step, step - 1, step + 1):
            if otp.verify(code, for_time=counter * 30):
                with closing(database(self.profile)) as db, db:
                    result = db.execute("""INSERT INTO otp VALUES(?,?)
                        ON CONFLICT(identity) DO UPDATE SET step=excluded.step WHERE otp.step < excluded.step""",
                                        (token_digest(secret), counter))
                    return result.rowcount == 1
        return False

    def start(self, ip):
        with self.lock:
            now = time.monotonic()
            self.sessions = {k: v for k, v in self.sessions.items() if v[1] > now}
            if len(self.sessions) >= 64:
                self.sessions.pop(next(iter(self.sessions)))
            raw = secrets.token_urlsafe(32)
            self.sessions[token_digest(raw)] = (ip, now + SESSION_SECONDS)
            return raw

    def valid(self, ip, raw):
        with self.lock:
            client, expiry = self.sessions.get(token_digest(raw), (None, 0))
            return client == ip and expiry > time.monotonic()

    def logout(self, ip, raw):
        with self.lock:
            if self.valid(ip, raw):
                self.sessions.pop(token_digest(raw))
                self.event(ip, "logout", "ok")
