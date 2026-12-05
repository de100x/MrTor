"""Prepare a synthetic torrent and verify a single direct BitTorrent TCP endpoint."""

import argparse
from hashlib import sha256
from ipaddress import ip_address
import json
from pathlib import Path
from secrets import token_bytes
from socket import create_connection
from tempfile import TemporaryDirectory
from time import monotonic, sleep

import libtorrent as lt


FILE_NAME = "mrtor-nat-test.bin"
TORRENT_NAME = "mrtor-nat-test.torrent"
MANIFEST_NAME = "acceptance.json"
FILE_SIZE = 2 * 1024**2 + 31
SESSION_SETTINGS = {
    "listen_interfaces": "127.0.0.1:0",
    "enable_dht": False,
    "enable_lsd": False,
    "enable_upnp": False,
    "enable_natpmp": False,
    "enable_incoming_tcp": False,
    "enable_outgoing_tcp": True,
    "enable_incoming_utp": False,
    "enable_outgoing_utp": False,
}


def prepare(folder):
    folder.mkdir()
    seed = folder / "seed"
    peer = folder / "peer"
    seed.mkdir()
    peer.mkdir()
    data = token_bytes(FILE_SIZE)
    (seed / FILE_NAME).write_bytes(data)
    files = lt.file_storage()
    files.add_file(FILE_NAME, len(data))
    creator = lt.create_torrent(files, 16 * 1024, lt.create_torrent.v1_only)
    creator.set_priv(True)
    lt.set_piece_hashes(creator, str(seed))
    payload = bytes(lt.bencode(creator.generate()))
    (peer / TORRENT_NAME).write_bytes(payload)
    manifest = {"size": len(data), "sha256": sha256(data).hexdigest(),
                "info_hash": str(lt.torrent_info(payload).info_hashes().v1)}
    (peer / MANIFEST_NAME).write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return {"seed_directory": str(seed), "peer_directory": str(peer), **manifest}


def read_fixture(peer):
    manifest = json.loads((peer / MANIFEST_NAME).read_text(encoding="utf-8"))
    payload = (peer / TORRENT_NAME).read_bytes()
    meta = lt.bdecode(payload)
    info = lt.torrent_info(payload)
    files = info.files()
    if (files.num_files() != 1 or files.file_path(0) != FILE_NAME or files.file_size(0) != FILE_SIZE
            or not info.priv() or info.info_hashes().has_v2()
            or any(key in meta for key in (b"announce", b"announce-list", b"nodes", b"url-list", b"httpseeds"))
            or manifest["size"] != FILE_SIZE or manifest["info_hash"] != str(info.info_hashes().v1)):
        raise ValueError("The peer directory does not contain a matching isolated test fixture")
    digest = manifest["sha256"]
    if not isinstance(digest, str) or len(digest) != 64 or len(bytes.fromhex(digest)) != 32:
        raise ValueError("Invalid fixture SHA-256")
    return info, digest.lower()


def receive(info, digest, peer, source, deadline, folder):
    settings = dict(SESSION_SETTINGS)
    if source:
        settings["outgoing_interfaces"] = source
    session = lt.session(settings)
    params = lt.add_torrent_params()
    params.ti = info
    params.save_path = str(folder)
    params.flags = (params.flags | lt.torrent_flags.disable_pex) & ~(lt.torrent_flags.paused | lt.torrent_flags.auto_managed)
    handle = session.add_torrent(params)
    try:
        handle.connect_peer(peer)
        target = folder / FILE_NAME
        while True:
            status = handle.status()
            if status.errc.value():
                return {"result": "transfer_error", "detail": status.errc.message(),
                        "received_bytes": status.total_payload_download}
            if status.is_seeding and target.is_file() and status.total_payload_download >= FILE_SIZE:
                data = target.read_bytes()
                actual = sha256(data).hexdigest()
                result = "verified" if len(data) == FILE_SIZE and actual == digest else "integrity_error"
                return {"result": result, "received_bytes": status.total_payload_download, "sha256": actual}
            if monotonic() >= deadline:
                return {"result": "no_verified_transfer", "received_bytes": status.total_payload_download}
            sleep(0.1)
    finally:
        session.remove_torrent(handle)


def probe(folder, address, port, source, timeout):
    info, digest = read_fixture(folder)
    peer = str(address), port
    report = {"address": peer[0], "port": port, "info_hash": str(info.info_hashes().v1)}
    start = monotonic()
    try:
        with create_connection(peer, timeout=min(timeout, 5), source_address=(str(source), 0) if source else None) as sock:
            report.update(tcp="open", local_address=sock.getsockname()[0])
    except ConnectionRefusedError:
        return {**report, "tcp": "refused", "result": "tcp_unavailable"}
    except TimeoutError:
        return {**report, "tcp": "timeout", "result": "tcp_unavailable"}
    except OSError as exc:
        return {**report, "tcp": "connection_error", "result": "tcp_unavailable", "detail": str(exc)}
    with TemporaryDirectory(prefix="mrtor-nat-receive-") as temp:
        outcome = receive(info, digest, peer, str(source) if source else None, start + timeout, Path(temp))
    return {**report, **outcome, "seconds": round(monotonic() - start, 2)}


def numeric_ip(text):
    try:
        address = ip_address(text)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("Enter a numeric IPv4 or IPv6 address") from exc
    if address.is_unspecified or address.is_multicast or getattr(address, "scope_id", None):
        raise argparse.ArgumentTypeError("Enter an unscoped unicast address")
    return address


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    make = commands.add_parser("prepare", help="create separate seeder and receiver inputs")
    make.add_argument("folder", type=Path)
    check = commands.add_parser("probe", help="connect to one endpoint and verify the received file")
    check.add_argument("peer_folder", type=Path)
    check.add_argument("address", type=numeric_ip)
    check.add_argument("port", type=int)
    check.add_argument("--source", type=numeric_ip, help="optional local address for both TCP connections")
    check.add_argument("--timeout", type=int, default=20, metavar="SECONDS")
    args = parser.parse_args()
    try:
        if args.action == "prepare":
            print(json.dumps(prepare(args.folder), indent=2))
            return 0
        if not 1 <= args.port <= 65535 or not 1 <= args.timeout <= 90:
            parser.error("Enter a port from 1 to 65535 and a timeout from 1 to 90 seconds")
        if args.source and args.source.version != args.address.version:
            parser.error("The source and target addresses must have the same IP version")
        report = probe(args.peer_folder, args.address, args.port, args.source, args.timeout)
        print(json.dumps(report, indent=2))
        return 0 if report["result"] == "verified" else 1
    except (OSError, RuntimeError, ValueError, KeyError, TypeError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    raise SystemExit(main())
