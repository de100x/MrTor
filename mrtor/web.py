from base64 import b64decode
from binascii import Error as Base64Error
from collections import deque
from concurrent.futures import CancelledError, Future, TimeoutError
from contextlib import closing
from dataclasses import dataclass
from hashlib import pbkdf2_hmac
from html import escape
from hmac import compare_digest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from ipaddress import ip_address, ip_network
from itertools import chain, islice
import json
from pathlib import Path
import re
from secrets import token_bytes, token_urlsafe
from select import select
import socket
from threading import BoundedSemaphore, Thread
from urllib.parse import quote

from . import __version__
from .automation import MAX_TORRENT


SESSION_HEADER = "X-Transmission-Session-Id"
MAX_BODY = MAX_TORRENT * 4 // 3 + 8192
PASSWORD_ROUNDS = 200_000
EXTERNAL_PIECE_TIMEOUT = 45


def password_hash(password):
    salt = token_bytes(16)
    digest = pbkdf2_hmac("sha256", password.encode(), salt, PASSWORD_ROUNDS)
    return f"{salt.hex()}:{digest.hex()}"


@dataclass(frozen=True)
class WebConfig:
    address: object
    port: int
    allowed: tuple
    user: str
    salt: bytes
    digest: bytes
    language: str

    @classmethod
    def load(cls, settings):
        try:
            address = ip_address(settings.web_host)
            allowed = tuple(ip_network(item.strip(), strict=False) for item in settings.web_allow.split(",") if item.strip())
            if (address.is_unspecified or address.is_multicast or getattr(address, "scope_id", None)
                    or address.version == 6 and address.is_link_local or not allowed
                    or not 1 <= settings.web_port <= 65535):
                raise ValueError
        except (AttributeError, TypeError, ValueError) as exc:
            raise ValueError("Укажите локальный IP-адрес, порт и разрешённые адреса или подсети через запятую.") from exc
        user = settings.web_user
        if not user or ":" in user or any(ord(character) < 32 for character in user):
            raise ValueError("Укажите имя пользователя без двоеточия.")
        try:
            salt, digest = map(bytes.fromhex, settings.web_password_hash.split(":"))
            if len(salt) != 16 or len(digest) != 32:
                raise ValueError
        except (AttributeError, ValueError) as exc:
            raise ValueError("Задайте пароль для WebUI.") from exc
        return cls(address, settings.web_port, allowed, user, salt, digest, settings.language)

    def authenticates(self, header):
        scheme, _, encoded = header.partition(" ")
        if scheme.lower() != "basic" or len(encoded) > 8192:
            return False
        try:
            user, colon, password = b64decode(encoded, validate=True).partition(b":")
        except (Base64Error, ValueError):
            return False
        return (bool(colon) and compare_digest(user, self.user.encode())
                and compare_digest(pbkdf2_hmac("sha256", password, self.salt, PASSWORD_ROUNDS), self.digest))


def http_url(address, port):
    host = f"[{address}]" if ":" in str(address) else str(address)
    return f"http://{host}:{port}"


class LocalServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = not hasattr(socket, "SO_EXCLUSIVEADDRUSE")

    def server_bind(self):
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()

    def __init__(self, address, port, handler, dispatch, *, config=None):
        self.address_family = socket.AF_INET6 if ":" in str(address) else socket.AF_INET
        self.slots = BoundedSemaphore(12)
        self.dispatch = dispatch
        self.config = config
        self.session_id = token_urlsafe(24)
        super().__init__((str(address), port), handler)
        self.url = http_url(address, self.server_address[1])
        self.hosts = {self.url.removeprefix("http://").lower()}
        if ip_address(address).is_loopback:
            self.hosts.add(f"localhost:{self.server_address[1]}")
        if self.server_address[1] == 80:
            self.hosts.update(host.rsplit(":", 1)[0] for host in tuple(self.hosts))
        self.thread = Thread(target=self.serve_forever, kwargs={"poll_interval": 0.15}, daemon=True)
        self.thread.start()

    def verify_request(self, request, address):
        return self.config is not None or ip_address(address[0]).is_loopback

    def process_request(self, request, address):
        if not self.slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, address)
        except Exception:
            self.slots.release()
            raise

    def process_request_thread(self, request, address):
        try:
            super().process_request_thread(request, address)
        finally:
            self.slots.release()

    def close(self):
        self.shutdown()
        self.server_close()
        self.thread.join()


class LocalHandler(BaseHTTPRequestHandler):
    server_version = "MrTor"
    sys_version = ""

    def setup(self):
        self.request.settimeout(12)
        super().setup()

    def log_message(self, *_):
        pass

    def checked_host(self):
        hosts = self.headers.get_all("Host", [])
        if len(hosts) == 1 and hosts[0].lower() in self.server.hosts:
            return True
        self.reply(403)
        return False

    def reply(self, status, body=b"", headers=()):
        self.send_response(status)
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Length", str(len(body)))
        for name, value in headers:
            self.send_header(name, str(value))
        self.end_headers()
        if self.command != "HEAD" and body:
            self.wfile.write(body)

    def submit_worker(self, action, args):
        future = Future()
        self.server.dispatch(action, args, future)
        return future

    def request_worker(self, action, args, timeout):
        return self.wait_worker(self.submit_worker(action, args), timeout)

    def wait_worker(self, future, timeout):
        try:
            if timeout is not None:
                return future.result(timeout)
            # Browser playback can buffer as long as the connection and stream remain open.
            while True:
                try:
                    return future.result(0.2)
                except TimeoutError:
                    if future.done():
                        return future.result()
                    if self.peer_disconnected():
                        raise ConnectionAbortedError("media client disconnected")
        except CancelledError as exc:
            raise RuntimeError("request cancelled") from exc
        finally:
            future.cancel()

    def peer_disconnected(self):
        try:
            readable, _, _ = select((self.connection,), (), (), 0)
            return bool(readable) and not self.connection.recv(1, socket.MSG_PEEK)
        except OSError:
            return True


class WebHandler(LocalHandler):
    def authorized(self):
        if not self.checked_host():
            return False
        headers = self.headers.get_all("Authorization", [])
        config = self.server.config
        if (not any(ip_address(self.client_address[0]) in network for network in config.allowed)):
            self.reply(403)
            return False
        if len(headers) == 1 and config.authenticates(headers[0]):
            return True
        self.reply(401, headers=(("WWW-Authenticate", 'Basic realm="MrTor", charset="UTF-8"'),))
        return False

    def do_GET(self):
        if not self.authorized():
            return
        if self.path != "/":
            self.reply(404)
            return
        html = Path(__file__).with_name("webui.html").read_text(encoding="utf-8")
        lang = "en" if self.server.config.language == "en" else "ru"
        self.reply(200, html.replace('lang="ru"', f'lang="{lang}"', 1).encode(),
                   (("Content-Type", "text/html; charset=utf-8"),
                    ("Content-Security-Policy", "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'")))

    do_HEAD = do_GET

    def do_POST(self):
        if not self.authorized():
            return
        if self.path not in ("/transmission/rpc", "/rpc"):
            self.reply(404)
            return
        session = self.server.session_id
        tokens = self.headers.get_all(SESSION_HEADER, [])
        if len(tokens) != 1 or not compare_digest(tokens[0].encode("latin1"), session.encode()):
            self.reply(409, headers=((SESSION_HEADER, session),))
            return
        lengths = self.headers.get_all("Content-Length", [])
        if self.headers.get("Transfer-Encoding") is not None or len(lengths) != 1 or not re.fullmatch(r"[0-9]{1,10}", lengths[0]):
            self.reply(400)
            return
        length = int(lengths[0])
        if length > MAX_BODY:
            self.reply(413)
            return
        if self.headers.get_content_type() != "application/json":
            self.reply(415)
            return
        try:
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
        except (ValueError, RecursionError):
            self.reply(400)
            return
        try:
            result = self.request_worker("rpc", payload, 10)
        except (TimeoutError, RuntimeError):
            self.reply(503)
            return
        self.reply(200, json.dumps(result, ensure_ascii=False).encode(), (("Content-Type", "application/json; charset=utf-8"),))


def byte_range(header, size):
    if header is None:
        return 0, size - 1
    match = re.fullmatch(r"bytes=([0-9]{0,19})-([0-9]{0,19})", header)
    if not match:
        raise ValueError
    first, last = match.groups()
    if first:
        start = int(first)
        end = min(size - 1, int(last)) if last else size - 1
    elif last and int(last):
        start, end = max(0, size - int(last)), size - 1
    else:
        raise ValueError
    if start > end:
        raise ValueError
    return start, end


class StreamHandler(LocalHandler):
    def do_GET(self):
        if not self.checked_host():
            return
        route, _, token = self.path.lstrip("/").partition("/")
        if route not in ("play", "media", "watch") or not re.fullmatch(r"[A-Za-z0-9_-]{32}", token):
            self.reply(404)
            return
        try:
            media = self.request_worker("media", token, 5)
        except (TimeoutError, RuntimeError):
            self.reply(503)
            return
        if media is None:
            self.reply(404)
            return
        if route == "watch":
            self.show_player(media)
            return
        header = self.headers.get("Range")
        try:
            first, last = byte_range(header, media.size)
        except ValueError:
            self.reply(416, headers=(("Content-Range", f"bytes */{media.size}"),))
            return
        timeout = None if route == "media" else EXTERNAL_PIECE_TIMEOUT
        self.send_range(media, first, last, header is not None, timeout)

    def stream_pieces(self, media, cursor, end, timeout):
        size = media.piece_size
        indexes = iter(range(cursor // size, (end - 1) // size + 1))
        ahead = max(1, min(8, (512 * 1024) // size))
        pending = deque()
        try:
            for index in islice(indexes, ahead):
                pending.append(self.submit_worker("piece", (media.token, index)))
            while pending:
                yield self.wait_worker(pending.popleft(), timeout)
                index = next(indexes, None)
                if index is not None:
                    pending.append(self.submit_worker("piece", (media.token, index)))
        finally:
            for future in pending:
                future.cancel()

    def send_range(self, media, first, last, partial, timeout):
        is_head = self.command == "HEAD"
        size = media.piece_size
        cursor, end = media.offset + first, media.offset + last + 1
        with closing(self.stream_pieces(media, cursor, end, timeout)) as pieces:
            try:
                first_piece = None if is_head else next(pieces)
            except ConnectionAbortedError:
                return
            except (OSError, RuntimeError):
                self.reply(503, headers=(("Retry-After", "2"),))
                return
            try:
                self.send_response(206 if partial else 200)
                self.send_header("Accept-Ranges", "bytes")
                self.send_header("Content-Type", media.mime)
                self.send_header("Content-Length", str(last - first + 1))
                self.send_header("Content-Disposition", f"inline; filename*=UTF-8''{quote(media.name, safe='')}")
                self.send_header("Cache-Control", "no-store")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("Cross-Origin-Resource-Policy", "same-origin")
                if partial:
                    self.send_header("Content-Range", f"bytes {first}-{last}/{media.size}")
                self.end_headers()
                if is_head:
                    return
                for piece in chain((first_piece,), pieces):
                    inner = cursor % size
                    length = min(size - inner, end - cursor)
                    chunk = piece[inner:inner + length]
                    if len(chunk) != length:
                        return
                    self.wfile.write(chunk)
                    cursor += length
            except (OSError, RuntimeError):
                self.close_connection = True

    do_HEAD = do_GET

    def show_player(self, media):
        html = Path(__file__).with_name("player.html").read_text(encoding="utf-8")
        tag = "audio" if media.mime.startswith("audio/") else "video"
        player = (f'<{tag} id="media" controls playsinline preload="metadata" src="/media/{media.token}" '
                  f'data-stream="/play/{media.token}"></{tag}>')
        page = (html.replace('lang="ru"', 'lang="en"', 1) if media.language == "en" else html)
        page = page.replace("{{player}}", player).replace("{{name}}", escape(media.name))
        self.reply(200, page.encode(), (("Content-Type", "text/html; charset=utf-8"),
                   ("Referrer-Policy", "no-referrer"),
                   ("Content-Security-Policy", "default-src 'none'; media-src 'self'; script-src 'unsafe-inline'; "
                                               "style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'")))


def rpc(engine, request):
    tag = request.get("tag") if isinstance(request, dict) else None
    reply = {"arguments": {}, "result": "success"}
    if type(tag) is int:
        reply["tag"] = tag
    try:
        if not isinstance(request, dict) or not isinstance(request.get("method"), str):
            raise ValueError("invalid request")
        method, args = request["method"], request.get("arguments", {})
        if not isinstance(args, dict):
            raise ValueError("invalid arguments")
        reply["arguments"] = _rpc_method(engine, method, args)
    except (OSError, RuntimeError, ValueError, TypeError, Base64Error) as exc:
        reply["result"] = str(exc)
    return reply


def _rpc_method(engine, method, args):
    if method == "session-get":
        return {"version": f"MrTor {__version__}", "language": engine.settings.language}
    if method == "session-stats":
        return engine.traffic.summary()
    if method == "torrent-add":
        magnet, encoded, paused = args.get("filename"), args.get("metainfo"), args.get("paused", False)
        if type(paused) is not bool or (magnet is None) == (encoded is None) or "download-dir" in args:
            raise ValueError("provide either a magnet filename or base64 metainfo")
        if isinstance(magnet, str) and magnet.startswith("magnet:?") and len(magnet) <= 32768:
            source = magnet
        elif isinstance(encoded, str) and len(encoded) <= MAX_BODY:
            source = b64decode(encoded, validate=True)
            if len(source) > MAX_TORRENT:
                raise ValueError("metainfo too large")
        else:
            raise ValueError("provide either a magnet filename or base64 metainfo")
        key, added = engine.add(source, stopped=paused, origin="Web API",
                                priority=args.get("bandwidthPriority", 0), sequential=args.get("sequentialDownload", False))
        return {"torrent-added" if added else "torrent-duplicate": _identity(engine.records[key])}
    actions = {"torrent-start": "resume", "torrent-stop": "pause", "torrent-verify": "recheck", "torrent-remove": "remove"}
    if method not in actions and method not in ("torrent-get", "torrent-set"):
        raise ValueError("method not supported")
    ids = args.get("ids")
    if isinstance(ids, str):
        ids = [ids]
    if ids is not None and (not isinstance(ids, list) or any(not isinstance(key, str) for key in ids)):
        raise ValueError("ids must contain torrent IDs or info hashes")
    if method in ("torrent-remove", "torrent-set") and not ids:
        raise ValueError("explicit ids required")
    selected = set(ids) if ids is not None else None
    keys = {key for key in engine.records if selected is None or key in selected or key.partition(":")[2] in selected}
    if method == "torrent-get":
        fields = args.get("fields")
        if fields is not None and (not isinstance(fields, list) or any(not isinstance(item, str) for item in fields)):
            raise ValueError("fields must be a list of strings")
        torrents = []
        for row in engine.update():
            if row.key not in keys:
                continue
            record = engine.records[row.key]
            entry = {**_identity(record), "status": {"stopped": 0, "checking": 2, "queued": 3, "metadata": 4,
                                                    "downloading": 4, "seeding": 6}.get(row.state, 0),
                     "state": row.state, "percentDone": row.progress, "totalSize": row.size,
                     "rateDownload": row.down, "rateUpload": row.up, "peersConnected": row.peers,
                     "bandwidthPriority": record.priority, "sequentialDownload": record.sequential,
                     "streaming": row.streaming, "errorString": row.error}
            torrents.append(entry if fields is None else {field: entry[field] for field in fields if field in entry})
        return {"torrents": torrents}
    if method == "torrent-set":
        changes = {"priority": args["bandwidthPriority"]} if "bandwidthPriority" in args else {}
        if "sequentialDownload" in args:
            changes["sequential"] = args["sequentialDownload"]
        if (not changes or "priority" in changes and (type(changes["priority"]) is not int or changes["priority"] not in (-1, 0, 1))
                or "sequential" in changes and type(changes["sequential"]) is not bool):
            raise ValueError("invalid bandwidthPriority or sequentialDownload")
        for key in keys:
            for action, value in changes.items():
                engine.change(key, action, value)
    else:
        if method == "torrent-remove" and args.get("delete-local-data", False) is not False:
            raise ValueError("deleting local data is not supported")
        for key in keys:
            engine.change(key, actions[method])
    return {}


def _identity(record):
    return {"id": record.key, "name": record.name, "hashString": record.key.partition(":")[2]}
