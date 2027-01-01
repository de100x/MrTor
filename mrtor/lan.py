"""One-use, pinned TLS transfer of verified torrent pieces between local profiles."""
from base64 import b64decode, b64encode
from concurrent.futures import Future
from dataclasses import dataclass
from hashlib import sha256
from hmac import compare_digest
from ipaddress import ip_address, ip_network
import json
from pathlib import Path
import secrets
import shutil
import socket
import ssl
import struct
from tempfile import TemporaryDirectory, mkdtemp
from threading import Event
from time import monotonic

import libtorrent as lt

from .postprocess import safe_relative
from .storage import Transfer
from .web_security import identity, tls_context

LIMIT = 32 * 1024 * 1024
NETWORKS = tuple(map(ip_network, ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "127.0.0.0/8")))


def local(value):
    addr = ip_address(value)
    if not any(addr in subnet for subnet in NETWORKS):
        raise ValueError("LAN IPv4")
    return str(addr)


def exact(sock, length):
    data = bytearray()
    while len(data) < length:
        chunk = sock.recv(min(length - len(data), 256 * 1024))
        if not chunk:
            raise ConnectionError("LAN EOF")
        data.extend(chunk)
    return bytes(data)


def metadata(engine, keys):
    result = []
    for key in keys:
        rec = engine.records[key]
        handle = engine.handles[key]
        info = handle.torrent_file()
        if not info or rec.pending_metadata or rec.move_target or key in engine.file_deletions:
            raise ValueError("LAN · " + rec.name)
        source = rec.source if rec.source_type == "torrent" else bytes(lt.bencode(lt.create_torrent(info).generate()))
        have = handle.status(lt.torrent_handle.query_pieces).pieces
        if not have and handle.status().is_seeding:
            have = [True] * info.num_pieces()
        if len(have) != info.num_pieces() or info.piece_length() > LIMIT:
            raise ValueError("LAN · " + rec.name)
        result.append(dict(key=key, torrent=b64encode(source).decode(), bits=b64encode(bytes(have)).decode(),
                           files=handle.get_file_priorities(), category=rec.category, tags=rec.tags,
                           stopped=rec.stopped, priority=rec.priority, sequential=rec.sequential))
    return result


def decode(item):
    source = b64decode(item["torrent"], validate=True)
    ti = lt.torrent_info(source)
    bits = b64decode(item["bits"], validate=True)
    priorities = item["files"]
    if (ti.piece_length() > LIMIT or len(bits) != ti.num_pieces() or any(b > 1 for b in bits)
            or not isinstance(priorities, list) or len(priorities) != ti.num_files()
            or any(type(p) is not int or not 0 <= p <= 7 for p in priorities)
            or type(item["priority"]) is not int or item["priority"] not in (-1, 0, 1)
            or type(item["sequential"]) is not bool or type(item["stopped"]) is not bool
            or not isinstance(item["category"], str) or not isinstance(item["tags"], list)
            or any(not isinstance(t, str) for t in item["tags"])):
        raise ValueError("LAN metadata")
    files = ti.files()
    names = set()
    for i in range(ti.num_files()):
        if files.file_flags(i) & lt.file_storage.flag_symlink:
            raise ValueError("LAN symlink")
        if files.file_flags(i) & lt.file_storage.flag_pad_file:
            continue
        name = safe_relative(files.file_path(i))
        if name in names:
            raise ValueError("LAN duplicate path")
        names.add(name)
    return ti, bits, source


def write_piece(folder, info, index, block):
    files = info.files()
    pos = 0
    for part in info.map_block(index, 0, len(block)):
        i = part.file_index
        if not files.file_flags(i) & lt.file_storage.flag_pad_file:
            path = folder / safe_relative(files.file_path(i))
            path.parent.mkdir(parents=True, exist_ok=True)
            if path.resolve() != path or path.is_symlink():
                raise ValueError("LAN path")
            with path.open("r+b" if path.exists() else "xb") as output:
                output.seek(part.offset)
                output.write(block[pos:pos + part.size])
        pos += part.size
    if pos != len(block):
        raise ValueError("LAN piece length")


def verify(folder, ti, bits, stop, heartbeat=lambda: None):
    """Build fresh local resume data. Never load a remote resume blob or remote save path."""
    session = lt.session(dict(listen_interfaces="127.0.0.1:0", enable_dht=False, enable_lsd=False,
                              enable_upnp=False, enable_natpmp=False, enable_outgoing_tcp=False,
                              enable_outgoing_utp=False, alert_mask=int(lt.alert.category_t.all_categories)))
    params = lt.add_torrent_params()
    params.ti, params.save_path = ti, str(folder)
    flags = lt.torrent_flags
    params.flags = (flags.stop_when_ready | flags.disable_dht | flags.disable_lsd | flags.disable_pex
                    | flags.override_trackers | flags.override_web_seeds)
    handle = session.add_torrent(params)
    verified = None
    last = monotonic()
    try:
        while not stop.is_set():
            if monotonic() - last > 10:
                heartbeat()
                last = monotonic()
            session.wait_for_alert(200)
            for alert in session.pop_alerts():
                if isinstance(alert, (lt.file_error_alert, lt.torrent_error_alert, lt.save_resume_data_failed_alert)):
                    raise OSError(alert.message())
                if isinstance(alert, lt.torrent_checked_alert) and verified is None:
                    verified = list(handle.status(lt.torrent_handle.query_pieces).pieces)
                    if len(verified) != ti.num_pieces() or any(b and not v for b, v in zip(bits, verified)):
                        raise ValueError("LAN · " + ti.name() + " · hash")
                    handle.save_resume_data(lt.torrent_handle.flush_disk_cache)
                if isinstance(alert, lt.save_resume_data_alert) and verified is not None:
                    # The alert belongs to the temporary session. Copy its data
                    # while the session is alive, before remove_torrent runs.
                    restored = lt.read_resume_data(bytes(lt.write_resume_data_buf(alert.params)))
                    if list(restored.have_pieces) != verified:
                        raise ValueError("LAN · " + ti.name() + " · resume")
                    restored.flags = lt.add_torrent_params().flags
                    restored.ti = ti
                    return restored
        raise InterruptedError()
    finally:
        session.remove_torrent(handle)


def check(engine, infos):
    known = set(engine.records)
    for handle in engine.handles.values():
        known.update(engine._keys(handle.info_hashes()))
    for info in infos:
        keys = engine._keys(info.info_hashes())
        if known.intersection(keys):
            raise ValueError("Duplicate: " + info.name())
        known.update(keys)


def install(engine, entries, resume):
    check(engine, [lt.torrent_info(record.source) for record in entries])
    result = []
    for record in entries:
        added, duplicates, failed = engine.import_records([record])
        if not added:
            raise ValueError(failed[0][1] if failed else "Duplicate: " + record.name)
        result.append(record.key)
    for key, start in zip(result, resume):
        if start:
            engine.change(key, "resume")
    return result


@dataclass
class Ticket:
    host: str
    port: int
    pin: str
    secret: str

    def encode(self):
        return f"mrtor-lan:1:{self.host}:{self.port}:{self.pin}:{self.secret}"

    @classmethod
    def parse(cls, text):
        prefix, version, host, port, pin, secret = text.strip().split(":")
        if (prefix != "mrtor-lan" or version != "1" or not 1024 <= int(port) <= 65535
                or len(bytes.fromhex(pin)) != 32 or len(secret) != 43 or not secret.isascii()):
            raise ValueError("QR")
        return cls(local(host), int(port), pin, secret)


class Job:
    def __init__(self, dispatch):
        self.dispatch = dispatch
        self.stop = Event()
        self.ticket = ""
        self.done = self.total = 0
        self.phase = "waiting"
        self.connection = None

    def cancel(self):
        self.stop.set()
        if self.connection:
            try:
                self.connection.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

    def request(self, action, args):
        future = Future()
        self.dispatch(action, args, future)
        return future

    def send(self, host, keys):
        items = self.request("lan_meta", keys).result(15)
        payload = json.dumps(items, ensure_ascii=False).encode()
        if not items or len(items) > 256 or len(payload) > LIMIT:
            raise ValueError("LAN metadata")
        with TemporaryDirectory() as tmp, socket.socket() as listener:
            ctx = tls_context(tmp, local(host))
            cert = identity(tmp, host)[0]
            pin = sha256(ssl.PEM_cert_to_DER_cert(cert.read_text())).hexdigest()
            listener.bind((host, 0))
            listener.listen(3)
            listener.settimeout(.4)
            invite = Ticket(host, listener.getsockname()[1], pin, secrets.token_urlsafe(32))
            self.ticket = invite.encode()
            deadline = monotonic() + 300
            while not self.stop.is_set():
                if monotonic() > deadline:
                    raise TimeoutError("QR")
                try:
                    raw, peer = listener.accept()
                except socket.timeout:
                    continue
                try:
                    local(peer[0])
                    raw.settimeout(5)
                    conn = ctx.wrap_socket(raw, server_side=True)
                except (ValueError, OSError):
                    raw.close()
                    continue
                with conn:
                    try:
                        if not compare_digest(exact(conn, 43), invite.secret.encode()) or monotonic() > deadline:
                            continue
                    except OSError:
                        continue
                    self.ticket = ""
                    self.connection = conn
                    listener.close()
                    conn.settimeout(90)
                    conn.sendall(struct.pack("!I", len(payload)) + payload)
                    self.phase = "sending"
                    for item in items:
                        ti, bits, _ = decode(item)
                        self.total += sum(ti.piece_size(i) for i, b in enumerate(bits) if b)
                    for item in items:
                        ti, bits, _ = decode(item)
                        indices = [i for i, b in enumerate(bits) if b]
                        width = max(1, min(64, (8 << 20) // ti.piece_length()))
                        for off in range(0, len(indices), width):
                            if self.stop.is_set():
                                raise InterruptedError()
                            queue = [(i, self.request("lan_piece", (item["key"], i))) for i in indices[off:off+width]]
                            for i, future in queue:
                                data = future.result(30)
                                if len(data) != ti.piece_size(i):
                                    raise ValueError("LAN data")
                                conn.sendall(data)
                                self.done += len(data)
                    self.phase = "checking"
                    while True:
                        ack = exact(conn, 1)
                        if ack == b"Y":
                            break
                        if ack != b"." or self.stop.is_set():
                            raise InterruptedError()
                    return len(items)
        raise InterruptedError()

    def receive(self, text, target, resume):
        invite = Ticket.parse(text)
        target = Path(target).resolve(strict=True)
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        ctx.check_hostname = False
        # The random, per-invitation certificate is pinned via the out-of-band QR code.
        ctx.verify_mode = ssl.CERT_NONE
        with socket.create_connection((invite.host, invite.port), 10) as raw, \
                ctx.wrap_socket(raw, server_hostname=invite.host) as conn:
            self.connection = conn
            if not compare_digest(sha256(conn.getpeercert(binary_form=True)).hexdigest(), invite.pin):
                raise ValueError("QR · TLS")
            conn.settimeout(60)
            conn.sendall(invite.secret.encode())
            length, = struct.unpack("!I", exact(conn, 4))
            if not 0 < length <= LIMIT:
                raise ValueError("LAN metadata")
            items = json.loads(exact(conn, length))
            if not isinstance(items, list) or not 1 <= len(items) <= 256:
                raise ValueError("LAN metadata")
            plans = [decode(item) for item in items]
            self.request("lan_check", [p[0] for p in plans]).result(15)
            self.total = sum(ti.piece_size(i) for ti, bits, _ in plans for i, b in enumerate(bits) if b)
            if sum(ti.total_size() for ti, _, _ in plans) > shutil.disk_usage(target).free:
                raise OSError("LAN · " + str(target) + " · " + str(shutil.disk_usage(target).free) + " B")
            self.phase = "receiving"
            root = Path(mkdtemp(prefix="MrTor-LAN-", dir=target))
            committed = False
            try:
                entries = []
                for n, (ti, bits, source) in enumerate(plans):
                    folder = root / str(n + 1)
                    folder.mkdir()
                    for i, b in enumerate(bits):
                        if self.stop.is_set():
                            raise InterruptedError()
                        if b:
                            block = exact(conn, ti.piece_size(i))
                            write_piece(folder, ti, i, block)
                            self.done += len(block)
                    entries.append((folder, ti, bits, source))
                self.phase = "checking"
                records = []
                for item, (folder, ti, bits, source) in zip(items, entries):
                    conn.sendall(b".")
                    params = verify(folder, ti, bits, self.stop, lambda: conn.sendall(b"."))
                    params.file_priorities = item["files"]
                    hashes = ti.info_hashes()
                    key = f"v1:{hashes.v1}" if hashes.has_v1() else f"v2:{hashes.v2}"
                    record = Transfer(key, ti.name(), str(folder), "torrent", source, item["category"], item["tags"],
                                      stopped=True, priority=item["priority"], sequential=item["sequential"],
                                      resume=bytes(lt.write_resume_data_buf(params)))
                    records.append(record)
                if self.stop.is_set():
                    raise InterruptedError()
                committed = True
                keys = self.request("lan_install", (records, [resume and not item["stopped"] for item in items])).result(60)
                conn.sendall(b"Y")
                return len(keys)
            finally:
                if not committed:
                    shutil.rmtree(root)
