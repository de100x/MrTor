from math import ceil
from contextlib import ExitStack
import socket
from .revisions import source_page, comment_url, scan_files, RevisionSupport
from collections import Counter, defaultdict
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass, field, replace
from hashlib import sha256
from os.path import normcase
from pathlib import Path
from stat import S_ISREG
from threading import Event
from sys import platform
from time import monotonic, sleep
from typing import Callable
from urllib.parse import urlsplit

import libtorrent as lt

from .automation import poll_feed, read_torrent, torrent_from_url
from .config import Category, Settings
from .disk_space import existing_directory, inspect_space, payload_size
from .ip_filter import build_filter, load_ranges, manual_addresses
from .library import export_library, import_library
from .network_mode import speed_policy
from .diagnostics import Monitor
from .postprocess import Completion, rendered_files, rendered_subfolder, safe_relative, template_fields
from . import organize
from . import threats
from . import vpn
from .threat_text import TEXT as SECURITY
from .storage import Storage, Transfer
from .streaming import MEDIA_TYPES, Playback, file_piece_priority
from .swarm_merge import MergePlan, donor_paths, make_plan, verified_batch
from .traffic import Traffic


@dataclass(frozen=True)
class Row:
    key: str
    name: str
    category: str
    tags: tuple[str, ...]
    state: str
    progress: float
    size: int
    down: int
    up: int
    peers: int
    seeds: int
    complete: bool
    error: str
    priority: int = 0
    sequential: bool = False
    streaming: bool = False
    super_seeding: bool = False
    source_change: tuple = ()
    eta: int = 0
    page: str = ""
    findings: tuple = ()
    scanning: bool = False


@dataclass
class MergeJob:
    key: str
    handle: object
    plan: MergePlan
    cancelled: Event = field(default_factory=Event)
    cursor: int = 0
    future: Future | None = None
    outstanding: tuple[int, ...] = ()
    deadline: float = 0
    merged: int = 0


def first_listen_port(preferred, ipv6):
    """Probe local binds only, keeping each socket reserved until the set is complete."""
    families = [(socket.AF_INET, "0.0.0.0")]
    if ipv6 and socket.has_ipv6:
        families.append((socket.AF_INET6, "::"))
    for attempt in range(17):
        port = preferred if not attempt else 0
        try:
            with ExitStack() as stack:
                for family, address in families:
                    for kind in (socket.SOCK_STREAM, socket.SOCK_DGRAM):
                        sock = stack.enter_context(socket.socket(family, kind))
                        if platform == "win32":
                            sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
                        if family == socket.AF_INET6:
                            sock.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 1)
                        sock.bind((address, port))
                        port = sock.getsockname()[1]
                return port
        except OSError:
            continue
    # Leave actual errors to libtorrent and the connection diagnostics.
    return preferred


class Engine(RevisionSupport):
    def __init__(self, profile: Path, notify: Callable[[str], None], network_overrides=None, *, portable_root=None):
        self.store = Storage(profile, portable_root)
        fresh = self.store.get("settings") is None
        self.settings = self.store.settings()
        if fresh and not network_overrides and not self.settings.vpn_interface:
            port = first_listen_port(self.settings.port, self.settings.listen_ipv6)
            self.settings = replace(self.settings, port=port)
            self.store.save_settings(self.settings)
        self.notify = notify
        self.overrides = network_overrides or {}
        self.dht_refresh_pending = self.overrides.get("enable_dht", self.settings.dht)
        self.records = {item.key: item for item in self.store.transfers()}
        self.traffic = Traffic(self.store, self.records.values())
        self.playback = None
        self.lan_reads = {}
        self.playback_checkpoint_pieces = {}
        self.handles = {}
        self.active = set()
        self.rate_limits = {}
        self.errors = {}
        self.file_paths = {}
        self.awaiting_metadata = set()
        self.metadata_priorities = {}
        self.keep_metadata_peers = False
        self.complete = set()
        self.moves_in_progress = set()
        self.renaming = {}
        self.file_deletions = {}
        self.merge_job = None
        self.pending_resume = set()
        self.resume_retry = set()
        self.resume_failures = set()
        self.manual_alt = None
        self.applied_speed = None
        self.connection = None
        self.activity = (False, False)
        self.network_pending = self.settings.network_mode == "auto"
        self.network_paused = False
        self.last_resume = monotonic()
        self.next_watch = 0.0
        self.watch_samples = {}
        self.source_paths = self.store.source_paths()
        self.source_stats = {}
        self.source_changes = {}
        self.pages = {}
        self.eta_rates = {}
        self.quota_paused = False
        self.quota_level = 0
        self.scans = {}
        self.scan_kinds = {}
        self.reports = {}
        self.load_reports()
        self.scanned = set()
        self.listen_error = ""
        self.diagnostics = Monitor()
        self.quota_usage = (0, 0)
        from .subtitles import Queue
        self.subtitles = Queue()
        self.scan_pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="mrtor-scan")
        self.executor = ThreadPoolExecutor(max_workers=3, thread_name_prefix="mrtor-rss")
        self.feed_due = {}
        self.feed_jobs = {}
        self.feed_errors = {}
        self.item_jobs = {}
        self.item_checked = {}
        self.item_cursor = {}
        self.guard = None
        self.tunnel = None
        self.session = self._create_session()
        if self.settings.vpn_interface:
            self.guard = vpn.Guard(self.settings.vpn_interface, self.session)
            self.network_paused = True
        for key, data in self.store.db.execute("SELECT key,candidate FROM feed_origin WHERE candidate IS NOT NULL"):
            if key in self.records:
                try:
                    self.compare_data(key, data)
                except (ValueError, RuntimeError) as exc:
                    self.notify(str(exc))
        try:
            self.ip_ranges = load_ranges(self.settings.ip_filter_path)
        except (OSError, ValueError) as exc:
            self.ip_ranges = ()
            self.notify(f"Не удалось загрузить список IP. {exc}")
        self._apply_ip_filter()
        for record in self.records.values():
            try:
                self._restore(record)
            except Exception as exc:
                self._record_error(record.key, f"Ошибка восстановления. {exc}")

    @property
    def ordered(self):
        return sorted(self.records.values(), key=lambda item: item.position)

    def network_settings(self, adapter=None):
        conf = self.settings
        listeners = [f"0.0.0.0:{conf.port}"]
        if conf.listen_ipv6:
            listeners.append(f"[::]:{conf.port}")
        encryption_level = lt.enc_level.rc4 if conf.encryption == lt.enc_policy.forced else lt.enc_level.both
        # Use file reads and writes for Windows payloads up to 32 TiB. Mapped, resident
        # download pages otherwise grow the client's working set as transfers progress.
        disk = {"mmap_file_size_cutoff": 2**31 - 1} if platform == "win32" else {}
        options = {
            "outgoing_interfaces": "", "enable_incoming_tcp": True, "enable_outgoing_tcp": True,
            "enable_incoming_utp": True, "enable_lsd": True, "enable_ip_notifier": True,
            "listen_system_port_fallback": True,
            "dht_bootstrap_nodes": lt.default_settings()["dht_bootstrap_nodes"],
            "listen_interfaces": ",".join(listeners),
            "enable_dht": conf.dht, "enable_upnp": conf.upnp, "enable_natpmp": conf.natpmp,
            "enable_outgoing_utp": conf.outgoing_utp,
            "in_enc_policy": conf.encryption, "out_enc_policy": conf.encryption, "allowed_enc_level": int(encryption_level),
            "connections_limit": 180, "max_peerlist_size": 400, "max_paused_peerlist_size": 80,
            "max_queued_disk_bytes": 8 * 1024 * 1024, "ignore_limits_on_local_network": False,
            "close_redundant_connections": not self.keep_metadata_peers,
            "alert_mask": int(lt.alert.category_t.error_notification | lt.alert.category_t.status_notification
                              | lt.alert.category_t.storage_notification | lt.alert.category_t.port_mapping_notification
                              | lt.alert.category_t.peer_notification),
            **disk, **self.overrides,
        }
        if conf.vpn_interface:
            options.update(vpn.policy(adapter or self.tunnel, conf.port))
        return options

    def _hold_vpn(self):
        if self.tunnel:
            self.diagnostics = Monitor()
        self.tunnel = None
        self.network_paused = True
        if self.playback:
            self.stop_playback()
        for key in self.active:
            self.handles[key].pause()
        self.active.clear()

    def refresh_vpn(self):
        if self.guard:
            self.tunnel = self.guard.refresh(self.network_settings, self._hold_vpn)

    def _create_session(self):
        payload = self.store.get("session")
        if payload and not self.settings.vpn_interface:
            try:
                params = lt.read_session_params(payload)
                params.settings = self.network_settings()
                return lt.session(params)
            except (RuntimeError, TypeError, AttributeError) as exc:
                self.notify(f"Не удалось восстановить состояние DHT. {exc}")
        return lt.session(self.network_settings())

    def apply(self, settings: Settings):
        ranges = load_ranges(settings.ip_filter_path)
        blocked = manual_addresses(settings.blocked_peers)
        old_dht = self.overrides.get("enable_dht", self.settings.dht)
        old_encryption = self.settings.encryption
        other_settings_unchanged = settings != self.settings and settings == replace(
            self.settings, theme=settings.theme, language=settings.language, preallocate=settings.preallocate,
            search_sources=settings.search_sources,
            web_enabled=settings.web_enabled, web_host=settings.web_host, web_port=settings.web_port,
            web_otp_secret=settings.web_otp_secret, web_token_digest=settings.web_token_digest,
            web_token_expires=settings.web_token_expires,
            web_allow=settings.web_allow, web_user=settings.web_user, web_password_hash=settings.web_password_hash)
        old_interface = self.settings.vpn_interface
        update_filter = old_interface != settings.vpn_interface or ((settings.peers_ipv6, settings.blocked_peers, ranges)
                         != (self.settings.peers_ipv6, self.settings.blocked_peers, self.ip_ranges))
        if (settings.scan_completed, settings.inspect_completed) != (self.settings.scan_completed, self.settings.inspect_completed):
            self.scanned.clear()
        if settings.vpn_interface and not old_interface:
            jobs = list(self.feed_jobs.values()) + [job for _, job in self.item_jobs.values()]
            if any(not job.done() for job in jobs) or any(k.startswith("vt-") for k in self.scan_kinds.values()):
                raise ValueError(vpn.labels(settings.language)[5])
        reset_network = any(getattr(self.settings, k) != getattr(settings, k)
                            for k in ("port", "listen_ipv6", "upnp", "natpmp", "vpn_interface"))
        self.store.save_settings(settings)
        self.settings = self.store.settings()
        if reset_network:
            self.diagnostics = Monitor()
            self.listen_error = ""
        if not other_settings_unchanged and (old_interface or self.settings.vpn_interface):
            if self.guard:
                self.guard.close()
                self.guard = None
            else:
                self.session.pause()
                self.session.apply_settings(vpn.policy(None, 0))
            self._hold_vpn()
            if self.settings.vpn_interface:
                self.guard = vpn.Guard(self.settings.vpn_interface, self.session)
        self.ip_ranges = ranges
        if update_filter:
            self.session.set_ip_filter(build_filter(ranges, blocked, settings.peers_ipv6 and not settings.vpn_interface))
        if other_settings_unchanged:
            return
        network = self.network_settings()
        if network["enable_dht"] != old_dht:
            self.dht_refresh_pending = network["enable_dht"]
        self.session.apply_settings(network)
        if old_interface and not self.settings.vpn_interface:
            self.session.resume()
        if self.settings.encryption != old_encryption and self.settings.encryption != lt.enc_policy.enabled:
            self._reconnect_incompatible_peers()
        for handle in self.handles.values():
            self._set_pex(handle)
        self.feed_due.clear()
        self.feed_errors.clear()
        for future in self.feed_jobs.values():
            future.cancel()
        for _, future in self.item_jobs.values():
            future.cancel()
        self.feed_jobs.clear()
        self.item_jobs.clear()
        self.watch_samples.clear()
        self.manual_alt = None
        self._apply_speed()

    def _reconnect_incompatible_peers(self):
        strict = self.settings.encryption == lt.enc_policy.forced
        encrypted = lt.peer_info.rc4_encrypted
        if not strict:
            encrypted |= lt.peer_info.plaintext_encrypted
        negotiating = lt.peer_info.connecting | lt.peer_info.handshake
        for key in self.active.copy():
            handle = self.handles[key]
            if any(peer.flags & negotiating or bool(peer.flags & encrypted) != strict for peer in handle.get_peer_info()):
                # The queue will resume this torrent under the new policy.
                handle.pause()
                self.active.discard(key)

    def _apply_ip_filter(self):
        self.session.set_ip_filter(build_filter(self.ip_ranges, manual_addresses(self.settings.blocked_peers),
                                               self.settings.peers_ipv6 and not self.settings.vpn_interface))

    def ban_peer(self, address):
        blocked = manual_addresses(f"{self.settings.blocked_peers}, {address}")
        settings = replace(self.settings, blocked_peers=", ".join(blocked))
        self.store.save_settings(settings)
        self.settings = settings
        self._apply_ip_filter()
        self.notify(f"Пир заблокирован. {address}")

    def _set_pex(self, handle):
        flag = lt.torrent_flags.disable_pex
        handle.set_flags(0 if self.settings.pex else flag, flag)

    @staticmethod
    def _source_params(kind: str, data: bytes):
        if kind == "magnet":
            return lt.parse_magnet_uri(data.decode("utf-8"))
        params = lt.add_torrent_params()
        params.ti = lt.torrent_info(data)
        return params

    @staticmethod
    def _read_source(source, kind=""):
        if isinstance(source, bytes):
            return "torrent", source
        if kind == "magnet" or source.lower().startswith("magnet:"):
            return "magnet", source.strip().encode("utf-8")
        return "torrent", read_torrent(Path(source))

    def _download_folder(self, category, path):
        return Path(path or self.settings.category(category).path or self.settings.download_path).expanduser().resolve()

    def _inspect_space(self, folder, layouts, *, key=None, active=None, waiting=0):
        report = inspect_space(folder, layouts, waiting_for_metadata=waiting)
        if not report.required:
            return report
        reserved = 0
        for other_key in self.active if active is None else active:
            priorities = self.metadata_priorities.get(other_key)
            if other_key == key or other_key in self.complete or (
                    other_key in self.awaiting_metadata and priorities is None):
                continue
            other = self.records[other_key]
            other_path = Path(other.path)
            try:
                if existing_directory(other_path)[1] != report.device:
                    continue
                handle = self.handles[other_key]
                if info := handle.torrent_file():
                    if priorities is None:
                        priorities = handle.get_file_priorities()
                    _, needed = payload_size(other_path, report.device, info, priorities)
                    reserved += needed
            except OSError:
                continue
        return replace(report, reserved=reserved)

    def preview_space(self, sources, *, category="", path=""):
        known = set(self.records)
        for handle in self.handles.values():
            known.update(self._keys(handle.info_hashes()))
        layouts, waiting = [], 0
        for source in sources:
            params = self._source_params(*self._read_source(source))
            keys = self._hashes(params)
            if known.intersection(keys):
                continue
            known.update(keys)
            if params.ti:
                layouts.append((params.ti, ()))
            else:
                waiting += 1
        return self._inspect_space(self._download_folder(category, path), layouts, waiting=waiting)

    def _check_disk(self, record, info, priorities=(), *, active=None):
        if info is not None:
            self._inspect_space(Path(record.path), ((info, priorities),), key=record.key, active=active).require()

    def _hold_for_disk(self, record, error):
        record.stopped = True
        self.store.update(record)
        self._record_error(record.key, str(error))

    @staticmethod
    def _hashes(params):
        hashes = params.ti.info_hashes() if params.ti else params.info_hashes
        return Engine._keys(hashes)

    @staticmethod
    def _keys(hashes):
        keys = []
        if hashes.has_v1():
            keys.append(f"v1:{hashes.v1}")
        if hashes.has_v2():
            keys.append(f"v2:{hashes.v2}")
        return keys

    @staticmethod
    def _file_paths(info, renamed=None):
        files = info.orig_files()
        renamed = renamed or {}
        return tuple(renamed.get(index, files.file_path(index)) for index in range(files.num_files())
                     if not files.file_flags(index) & lt.file_storage.flag_pad_file)

    def _check_paths(self, key, directory, names):
        requested = {Path(normcase(str(Path(directory) / name))) for name in names}
        parents = {parent for path in requested for parent in path.parents}
        for other_key, paths in self.file_paths.items():
            if other_key == key:
                continue
            other = self.records[other_key]
            for location in (other.path, other.move_target):
                if not location:
                    continue
                for path in (*paths, *other.completion.pending.values()):
                    existing = Path(normcase(str(Path(location) / path)))
                    if existing in requested or existing in parents or any(parent in requested for parent in existing.parents):
                        raise ValueError(f"Путь {existing} уже используется раздачей «{other.name}». Выберите другую папку.")

    def _register(self, record, params):
        params.save_path = record.path
        modes = lt.storage_mode_t
        params.storage_mode = modes.storage_mode_allocate if record.preallocate else modes.storage_mode_sparse
        flags = lt.torrent_flags
        params.flags = (params.flags | flags.paused | flags.duplicate_is_error | flags.apply_ip_filter) & ~flags.auto_managed
        if record.sequential:
            params.flags |= flags.sequential_download
        else:
            params.flags &= ~flags.sequential_download
        info = params.ti
        if record.completion.renamed:
            if not info or any(not 0 <= index < info.num_files() for index in record.completion.renamed):
                raise ValueError("Нет метаданных для восстановления переименованных файлов")
            params.renamed_files = {index: str(safe_relative(name))
                                    for index, name in record.completion.renamed.items()}
        else:
            params.renamed_files = {}
        names = self._file_paths(info, record.completion.renamed) if info else ()
        if info:
            self._check_paths(record.key, record.path, names)
        if not info or record.pending_metadata or params.flags & flags.default_dont_download:
            params.flags |= flags.default_dont_download
            if info:
                params.file_priorities = [0] * info.files().num_files()
            record.pending_metadata = True
        if not self.settings.pex:
            params.flags |= flags.disable_pex
        else:
            params.flags &= ~flags.disable_pex
        handle = self.session.add_torrent(params)
        self._set_bandwidth_priority(record, handle)
        self.handles[record.key] = handle
        self.file_paths[record.key] = names
        if record.pending_metadata:
            self.awaiting_metadata.add(record.key)

    def _restore(self, record):
        if record.move_target:
            self._recover_move(record)
            if record.move_target:
                return
        if record.resume:
            try:
                params = lt.read_resume_data(record.resume)
                self._recover_renames(record, params)
                self._register(record, params)
                return
            except (RuntimeError, TypeError) as exc:
                self.store.event(record.key, f"Данные быстрого восстановления отклонены. {exc}")
        params = self._source_params(record.source_type, record.source)
        self._recover_renames(record, params)
        self._register(record, params)

    def _recover_renames(self, record, params):
        pending = record.completion.pending
        if not record.moved or not pending:
            return
        info = params.ti
        if not info:
            raise ValueError("Нет метаданных для восстановления переименованных файлов")
        files = info.orig_files()
        folder = Path(record.path)
        recovered = False
        for index, target in tuple(pending.items()):
            if not 0 <= index < files.num_files():
                raise ValueError("Недопустимый индекс переименованного файла")
            original = record.completion.renamed.get(index, files.file_path(index))
            before, after = folder / safe_relative(original), folder / safe_relative(target)
            if after.exists() or after.is_symlink():
                if before.exists() or before.is_symlink() or after.resolve() != after or not after.is_file():
                    raise ValueError(f"Файлы конфликтуют после переименования. {after}")
                record.completion.renamed[index] = pending.pop(index)
                recovered = True
        if recovered:
            params.have_pieces = []
            params.verified_pieces = []
            params.unfinished_pieces = {}
            params.flags &= ~(lt.torrent_flags.seed_mode | lt.torrent_flags.no_verify_files)
            self.store.update(record)

    def _recover_move(self, record):
        try:
            params = lt.read_resume_data(record.resume) if record.resume else self._source_params(record.source_type, record.source)
            if not params.ti:
                params = self._source_params(record.source_type, record.source)
            if not params.ti:
                raise ValueError("Нет метаданных для проверки расположения файлов")
            paths = self._file_paths(params.ti, record.completion.renamed)
            target = Path(record.move_target)
            source = Path(record.path)
            at_target = all((target / name).is_file() for name in paths)
            at_source = all((source / name).is_file() for name in paths)
            if at_target and not any((source / name).exists() for name in paths):
                record.path, record.moved = record.move_target, True
            elif not at_source or any((target / name).exists() for name in paths):
                raise ValueError("Файлы находятся в обеих папках или частично отсутствуют")
            record.move_target = ""
            self.store.update(record)
        except (OSError, RuntimeError, ValueError) as exc:
            record.stopped = True
            self.store.update(record)
            self._record_error(record.key, f"Проверьте папки после прерванного перемещения. {exc}")

    def add(self, source: str | bytes, *, kind: str = "", category: str = "", path: str = "",
            tags: tuple = (), stopped: bool = False, origin: str = "Вручную", rss: bool = False,
            preallocate: bool | None = None, priority: int = 0, sequential: bool = False,
            completion: Completion | None = None) -> tuple[str, bool]:
        if type(priority) is not int or priority not in (-1, 0, 1) or type(sequential) is not bool:
            raise ValueError("Недопустимый параметр раздачи")
        kind, data = self._read_source(source, kind)
        params = self._source_params(kind, data)
        keys = self._hashes(params)
        if not keys:
            raise ValueError("В раздаче отсутствует info hash")
        if rss and any(self.store.seen("rss-info-hash", item) for item in keys):
            return keys[0], False
        for key in keys:
            if key in self.records:
                if rss:
                    self._mark_rss(keys)
                return key, False
        for key, handle in self.handles.items():
            aliases = self._keys(handle.info_hashes())
            if any(candidate in keys for candidate in aliases):
                if rss:
                    self._mark_rss(set(keys) | set(aliases))
                return key, False
        folder = self._download_folder(category, path)
        name = (params.ti.name() if params.ti else params.name) or keys[0].split(":", 1)[1]
        record = Transfer(keys[0], name, str(folder), kind, data, category, list(tags), stopped,
                          max((item.position for item in self.records.values()), default=-1) + 1,
                          preallocate=self.settings.preallocate if preallocate is None else preallocate,
                          priority=priority, sequential=sequential, completion=completion or Completion())
        record.completion.auto_sort = self.settings.media_sort
        disk_error = None
        try:
            self._check_disk(record, params.ti)
        except (OSError, ValueError) as exc:
            record.stopped = True
            disk_error = exc
        folder.mkdir(parents=True, exist_ok=True)
        self._insert(record, params)
        if kind == "torrent" and isinstance(source, str):
            self.track_source(record.key, Path(source))
        self.store.event(record.key, f"Раздача добавлена. {origin}")
        if disk_error is not None:
            self._record_error(record.key, str(disk_error))
        if rss:
            self._mark_rss(keys)
        self.request_resume(record.key)
        return record.key, True

    def _insert(self, record, params):
        if params is not None:
            self._register(record, params)
        try:
            self.store.insert(record)
        except Exception:
            if record.key in self.handles:
                self.session.remove_torrent(self.handles.pop(record.key))
            self.file_paths.pop(record.key, None)
            self.awaiting_metadata.discard(record.key)
            raise
        self.records[record.key] = record

    def export_list(self, path: Path):
        for key in self.handles:
            self.request_resume(key, flush=True)
        deadline = monotonic() + 3
        while self.pending_resume and monotonic() < deadline:
            self.read_alerts()
            if self.pending_resume:
                sleep(0.04)
        export_library(path, self.ordered)
        return len(self.records)

    def import_list(self, path: Path):
        return self.import_records(import_library(path))

    def import_records(self, records, *, foreign=False):
        known = set(self.records)
        for handle in self.handles.values():
            known.update(self._keys(handle.info_hashes()))
        added, duplicates, failures = 0, 0, []
        position = max((item.position for item in self.records.values()), default=-1) + 1
        for record in records:
            try:
                original = self._source_params(record.source_type, record.source)
                keys = set(self._hashes(original))
                if record.key not in keys:
                    raise ValueError("Хэш раздачи не совпадает с источником")
                if known & keys:
                    duplicates += 1
                    continue
                params = original
                if record.resume:
                    try:
                        restored = lt.read_resume_data(record.resume)
                        if not keys & set(self._hashes(restored)):
                            raise ValueError("Данные восстановления несовместимы с раздачей")
                        if not restored.ti and original.ti:
                            restored.ti = original.ti
                        restored.flags &= ~(lt.torrent_flags.seed_mode | lt.torrent_flags.no_verify_files)
                        record.resume = bytes(lt.write_resume_data_buf(restored))
                        params = restored
                    except (RuntimeError, TypeError, ValueError):
                        record.resume = None
                keys.update(self._hashes(params))
                if known & keys:
                    duplicates += 1
                    continue
                record.position = position
                record.stopped = True
                if not record.move_target:
                    self._recover_renames(record, params)
                self._insert(record, None if record.move_target else params)
            except (OSError, RuntimeError, UnicodeError, TypeError, ValueError) as exc:
                failures.append((record.name, str(exc)))
                continue
            self.store.event(record.key, "Раздача импортирована из списка")
            if record.move_target:
                self._recover_move(record)
            known.update(keys)
            position += 1
            added += 1
        if foreign and added:
            names = {category.name for category in self.settings.categories}
            new = sorted({record.category for record in self.records.values() if record.category} - names)
            if new:
                self.settings = replace(self.settings, categories=self.settings.categories + [Category(name) for name in new])
                self.store.save_settings(self.settings)
        return added, duplicates, failures

    def _record_error(self, key, message):
        if self.errors.get(key) != message:
            self.errors[key] = message
            self.store.event(key, message)
            self.notify(message)

    def _detach(self, key):
        self.handles.pop(key, None)
        for mapping in (self.errors, self.rate_limits, self.playback_checkpoint_pieces, self.metadata_priorities):
            mapping.pop(key, None)
        for bucket in (self.active, self.pending_resume, self.resume_retry, self.complete, self.awaiting_metadata):
            bucket.discard(key)

    def _forget(self, key):
        self.store.remove(key)
        self.clear_report(key)
        self.records.pop(key)
        self.source_paths.pop(key, None)
        self.source_stats.pop(key, None)
        self.pages.pop(key, None)
        self.eta_rates.pop(key, None)
        self.scanned.discard(key)
        self.source_changes.pop(key, None)
        self.file_paths.pop(key, None)

    @staticmethod
    def _check_delete_path(path):
        if path.is_reserved() or path.resolve() != path:
            raise ValueError(f"Небезопасный путь для удаления. {path}")
        try:
            mode = path.lstat().st_mode
        except FileNotFoundError:
            return
        if not S_ISREG(mode):
            raise ValueError(f"Небезопасный путь для удаления. {path}")

    def _delete_files(self, record, handle, forget):
        if record.move_target:
            raise ValueError("Уточните расположение файлов после перемещения")
        info = handle.torrent_file() if handle is not None else None
        if info is None:
            raise ValueError("Для удаления файлов нужны метаданные раздачи")
        folder = Path(record.path)
        names = (*self._file_paths(info, record.completion.renamed), f".{handle.info_hashes().get_best()}.parts")
        paths = []
        for name in names:
            relative = Path(name)
            if relative.anchor or not relative.parts or ".." in relative.parts:
                raise ValueError(f"Небезопасный путь для удаления. {name}")
            path = folder / relative
            self._check_delete_path(path)
            paths.append(path)
        self._check_paths(record.key, folder, names)
        params = self._source_params(record.source_type, record.source)
        params.ti = info
        params.save_path = record.path
        if record.key not in self.awaiting_metadata:
            params.file_priorities = handle.get_file_priorities()
        resume = bytes(lt.write_resume_data_buf(params))
        if self.is_streaming(record.key):
            self.stop_playback()
        self.store.reset_download(record.key, resume)
        record.stopped, record.resume, record.pending_metadata = True, resume, False
        # A part-file deletion closes libtorrent's file handles before we unlink payload paths.
        self.session.remove_torrent(handle, self.session.delete_partfile)
        self._detach(record.key)
        self.file_paths[record.key] = names
        self.file_deletions[record.key] = (handle, paths[:-1], forget)

    def _finish_file_deletion(self, alert):
        key = next((key for key, (handle, _, _) in self.file_deletions.items() if handle == alert.handle), None)
        if key is None:
            return
        record = self.records[key]
        _, paths, forget = self.file_deletions.pop(key)
        error = ""
        try:
            if isinstance(alert, lt.torrent_delete_failed_alert):
                raise OSError(alert.error.message())
            for path in paths:
                self._check_delete_path(path)
                path.unlink(missing_ok=True)
            self.clear_report(key)
            if forget:
                self._forget(key)
                self.notify(f"Раздача и файлы удалены. {record.name}")
                return
        except (OSError, RuntimeError, ValueError) as exc:
            error = f"Не удалось удалить все файлы. {exc}"
        try:
            self._register(record, lt.read_resume_data(record.resume))
        except (OSError, RuntimeError, ValueError) as exc:
            self._record_error(key, f"Ошибка восстановления. {exc}")
        if error:
            self._record_error(key, error)
        else:
            self.store.event(key, "Файлы раздачи удалены")
            self.notify(f"Файлы раздачи удалены. {record.name}")

    def change(self, key: str, action: str, value=None):
        record = self.records[key]
        handle = self.handles.get(key)
        if key in self.scans and action in ("delete_files", "remove_with_files", "remove", "recheck", "files", "scan", "vt", "merge"):
            raise ValueError("Дождитесь антивирусной проверки")
        if key in self.file_deletions:
            raise ValueError("Дождитесь удаления файлов")
        if action in ("scan", "vt"):
            self.start_scan(record, value if action == "vt" else None, manual=True)
            return
        if action == "merge":
            self.start_merge(key)
            return
        if self.merge_job is not None and self.merge_job.key == key and action in (
                "remove", "delete_files", "remove_with_files", "pause", "recheck", "files"):
            self._stop_merge()
        if action in ("remove", "delete_files", "remove_with_files"):
            if key in self.moves_in_progress or key in self.renaming:
                raise ValueError("Дождитесь перемещения файлов")
            if action != "remove":
                self._delete_files(record, handle, forget=action == "remove_with_files")
                return
            if self.is_streaming(key):
                self.stop_playback()
            self._forget(key)
            if handle is not None:
                self.session.remove_torrent(handle)
            self._detach(key)
            return
        if action in ("up", "down"):
            records = self.ordered
            index = records.index(record)
            neighbor = index + (-1 if action == "up" else 1)
            if 0 <= neighbor < len(records):
                records[index], records[neighbor] = records[neighbor], records[index]
                self.store.reorder(records)
            return
        if action == "labels":
            record.category, tags = value
            record.tags = list(dict.fromkeys(tags))
            self.store.update(record)
            return
        if action in ("priority", "sequential"):
            if (action == "priority" and (type(value) is not int or value not in (-1, 0, 1))
                    or action == "sequential" and type(value) is not bool):
                raise ValueError("Недопустимый параметр раздачи")
            updated = replace(record, **{action: value})
            self.store.update(updated)
            self.records[key] = updated
            if handle is not None:
                if action == "sequential":
                    self._set_sequential(updated, handle)
                else:
                    self._set_bandwidth_priority(updated, handle)
            return
        if action in ("pause", "resume"):
            if action == "pause" and self.is_streaming(key):
                self.stop_playback()
            if action == "resume" and record.move_target and key not in self.moves_in_progress:
                self._recover_move(record)
                if record.move_target:
                    return
            was_stopped = record.stopped
            if action == "resume":
                if handle is None:
                    self._restore(record)
                    handle = self.handles.get(key)
                if handle is not None:
                    if not self._admit(record, handle.status(), self.active):
                        return
                    handle.clear_error()
                self.errors.pop(key, None)
            record.stopped = action == "pause"
            self.store.update(record)
            if was_stopped != record.stopped:
                self.store.event(key, "Приостановлена" if record.stopped else "Возвращена в очередь")
            return
        if handle is None:
            raise ValueError("Раздачу нужно восстановить перед этой операцией")
        if action == "recheck":
            self.scanned.discard(key)
            if self.is_streaming(key):
                self.stop_playback()
            handle.force_recheck()
            self.store.event(key, "Запущена перепроверка файлов")
        elif action == "files":
            self.scanned.discard(key)
            if key in self.awaiting_metadata and handle.torrent_file():
                self._metadata(key, priorities=value)
            else:
                if key in self.active and any(new and not old for new, old in zip(value, handle.get_file_priorities())):
                    self._check_disk(record, handle.torrent_file(), value)
                handle.prioritize_files(value)
            self.request_resume(key)

    def _apply_speed(self):
        alternate, down, up, profile, paused = speed_policy(self.settings, self.connection, self.manual_alt, activity=self.activity)
        if self.settings.bot_enabled and not self.settings.vpn_interface:
            down = min(filter(None, (down, self.settings.bot_down)), default=0)
            up = min(filter(None, (up, self.settings.bot_up)), default=0)
        if self.settings.network_mode == "auto" and self.network_pending:
            profile, paused = "pending", True
        if self.settings.vpn_interface and not self.tunnel:
            paused = True
        self.network_paused = paused
        if paused and self.playback is not None:
            self.stop_playback()
        speed = (alternate, down, up, profile, paused)
        if speed != self.applied_speed:
            self.session.apply_settings({"download_rate_limit": down * 1024, "upload_rate_limit": up * 1024})
            self.applied_speed = speed

    def start_merge(self, key):
        if self.merge_job is not None:
            raise ValueError("Докачка из других раздач уже выполняется")
        handle = self.handles.get(key)
        if handle is None or self.records[key].stopped or key in self.awaiting_metadata:
            raise ValueError("Возобновите раздачу и дождитесь её метаданных")
        status = handle.status()
        if status.state != lt.torrent_status.downloading or key in self.moves_in_progress:
            raise ValueError("Докачка из других раздач доступна во время скачивания")
        info = handle.torrent_file()
        sources = defaultdict(list)
        for donor, donor_handle in self.handles.items():
            if donor == key or donor in self.moves_in_progress or donor in self.renaming:
                continue
            donor_info = donor_handle.torrent_file()
            if donor_info:
                for identity, path in donor_paths(self.records[donor], donor_info, donor_handle.file_progress()):
                    sources[identity].append(path)
        layers = {}
        record = self.records[key]
        if not info.info_hashes().has_v1():
            if record.source_type == "torrent":
                layers = lt.bdecode(record.source).get(b"piece layers", {})
            elif record.resume:
                try:
                    params = lt.read_resume_data(record.resume)
                    layers = lt.bdecode(lt.write_torrent_file_buf(params)).get(b"piece layers", {})
                except (RuntimeError, ValueError):
                    pass
        plan = make_plan(info, status.pieces, handle.get_file_priorities(), sources, layers)
        self.merge_job = MergeJob(key, handle, plan)
        self.notify("Проверяю совпадающие части других раздач…")

    def _stop_merge(self, *, report=True):
        job, self.merge_job = self.merge_job, None
        if job is None:
            return
        job.cancelled.set()
        if job.future:
            job.future.cancel()
        if report:
            message = f"Из других раздач получено частей: {job.merged}"
            if job.key in self.records:
                self.store.event(job.key, message)
            self.notify(message)

    def _poll_merge(self, states):
        job = self.merge_job
        if job is None:
            return
        status = states.get(job.key)
        if (status is None or self.handles[job.key] != job.handle or self.records[job.key].stopped
                or status.errc.value() or job.key in self.moves_in_progress):
            self._stop_merge()
            return
        if job.outstanding:
            confirmed = tuple(index for index in job.outstanding if status.pieces[index])
            job.merged += len(confirmed)
            job.outstanding = tuple(index for index in job.outstanding if not status.pieces[index])
            if job.outstanding and monotonic() < job.deadline:
                return
            job.outstanding = ()
        if status.state != lt.torrent_status.downloading or job.key not in self.active:
            self._stop_merge()
            return
        if job.future is not None:
            if not job.future.done():
                return
            try:
                job.cursor, pieces = job.future.result()
            except Exception as exc:
                self._stop_merge(report=False)
                self.notify(f"Не удалось докачать из других раздач. {exc}")
                return
            job.future = None
            submitted = []
            for index, data in pieces:
                if not status.pieces[index]:
                    job.handle.add_piece(index, data, 0)
                    submitted.append(index)
            if submitted:
                job.outstanding = tuple(submitted)
                job.deadline = monotonic() + 10
                return
        if job.cursor >= len(job.plan.pieces):
            self._stop_merge()
        else:
            job.future = self.executor.submit(verified_batch, job.plan, job.cursor, job.cancelled.is_set)

    def _apply_queue(self, states):
        categories = {item.name: item for item in self.settings.categories}
        tags = {item.name: item for item in self.settings.tags}
        totals = Counter()
        groups = Counter()
        desired = set()
        ordered = sorted(self.records.values(), key=lambda record: (
            not self.is_streaming(record.key), -record.priority, record.position))
        for record in (() if self.network_paused or self.quota_paused else ordered):
            key = record.key
            status = states.get(key)
            if status is None or record.stopped or status.errc.value() or record.move_target and key not in self.moves_in_progress:
                continue
            complete = status.is_finished and key not in self.awaiting_metadata
            if complete and (key in self.scans or self.needs_scan(record) or self.defender_blocked(key)) and not self.is_streaming(key):
                continue
            category = categories.get(record.category)
            global_cap = self.settings.seeds if complete else self.settings.downloads
            category_cap = (category.seeds if complete else category.downloads) if category else 0
            group = (complete, record.category)
            if (global_cap and totals[complete] >= global_cap) or (category_cap and groups[group] >= category_cap):
                continue
            desired.add(key)
            totals[complete] += 1
            groups[group] += 1
        running = self.active & desired
        for record in ordered:
            key = record.key
            if key in desired and (key not in running or key in self.awaiting_metadata):
                if self._admit(record, states[key], running):
                    running.add(key)
                else:
                    running.discard(key)
                    desired.discard(key)
        for key in self.active - desired:
            self.handles[key].pause()
        # A magnet with zero file priorities looks upload-only to libtorrent until
        # its admitted priorities are applied. Keep its seed connection through that handover.
        keep_metadata_peers = not self.awaiting_metadata.isdisjoint(desired)
        if keep_metadata_peers != self.keep_metadata_peers:
            self.keep_metadata_peers = keep_metadata_peers
            self.session.apply_settings({"close_redundant_connections": self.overrides.get(
                "close_redundant_connections", not keep_metadata_peers)})
        for key in desired - self.active:
            self.handles[key].resume()
        self.active = desired

        category_counts = Counter(self.records[key].category for key in desired)
        tag_counts = Counter(tag for key in desired for tag in self.records[key].tags)
        for key in desired:
            record = self.records[key]
            category = categories.get(record.category)
            shares = [(tags[tag], tag_counts[tag]) for tag in record.tags if tag in tags]
            if category:
                shares.append((category, category_counts[record.category]))
            down = min((max(1, rule.down * 1024 // count) for rule, count in shares if rule.down), default=0)
            up = min((max(1, rule.up * 1024 // count) for rule, count in shares if rule.up), default=0)
            if self.rate_limits.get(key) != (down, up):
                self.handles[key].set_download_limit(down)
                self.handles[key].set_upload_limit(up)
                self.rate_limits[key] = (down, up)

    def _admit(self, record, status, active):
        if not status.has_metadata:
            return True
        key = record.key
        try:
            if key in self.awaiting_metadata:
                self._metadata(key, active=active)
            elif not status.is_finished:
                handle = self.handles[key]
                self._check_disk(record, handle.torrent_file(), handle.get_file_priorities(), active=active)
        except (OSError, RuntimeError, ValueError) as exc:
            self._hold_for_disk(record, exc)
            return False
        return True

    def start_scan(self, record, vt=None, manual=False):
        if vt is not None and self.settings.vpn_interface:
            raise ValueError(vpn.labels(self.settings.language)[4])
        key = record.key
        handle = self.handles.get(key)
        if (not handle or not handle.status().is_finished or record.move_target or record.completion.pending
                or key in self.renaming or key in self.awaiting_metadata or key in self.moves_in_progress):
            raise ValueError(SECURITY[self.settings.language][15])
        info = handle.torrent_file()
        if info is None:
            raise ValueError(SECURITY[self.settings.language][15])
        files = info.orig_files()
        priorities = handle.get_file_priorities()
        paths = {i: record.completion.renamed.get(i, files.file_path(i)) for i in range(files.num_files())
                 if priorities[i] and not files.file_flags(i) & (lt.file_storage.flag_pad_file | lt.file_storage.flag_symlink)}
        if not paths and not manual:
            self.scanned.add(key)
            return
        if not paths or (vt is not None and vt[0] not in paths):
            raise ValueError(SECURITY[self.settings.language][15])
        if vt is None:
            self.scans[key] = self.scan_pool.submit(threats.scan, record.path, list(paths.values()),
                                                    manual or self.settings.inspect_completed,
                                                    scan_files if self.settings.scan_completed else None)
            self.scan_kinds[key] = "local"
        else:
            index, api_key = vt
            self.scans[key] = self.scan_pool.submit(threats.lookup, record.path, paths[index], api_key)
            self.scan_kinds[key] = f"vt-{index}"
        self.store.event(key, SECURITY[self.settings.language][1])

    def needs_scan(self, record):
        key = record.key
        return ((self.settings.inspect_completed or self.settings.scan_completed)
                and key not in self.scanned and not record.move_target and not record.completion.pending
                and key not in self.renaming and key not in self.errors)

    def defender_blocked(self, key):
        return (self.settings.scan_completed and
                (2, 9, "Microsoft Defender") in self.reports.get(key, {}).get("local", ()))

    def _finished(self, record, status):
        key = record.key
        if self.needs_scan(record) and key not in self.scans:
            try:
                self.start_scan(record)
            except (ValueError, RuntimeError, OSError) as exc:
                self._record_error(key, str(exc))
                return
        if key in self.scans:
            return
        if key not in self.complete:
            self.complete.add(key)
            self.store.event(key, "Загрузка выбранных файлов завершена")
            self.request_resume(key)
        if self.risk(key) >= 2:
            return
        if not status.is_seeding or record.move_target or key in self.errors or key in self.renaming:
            return
        if record.moved:
            if record.completion.pending:
                self._rename_completed_file(record)
            return
        category = self.settings.category(record.category)
        auto = record.completion.auto_sort and self.settings.media_sort
        dest = category.completed or self.settings.completed_path or (record.path if auto else "")
        if not dest:
            return
        try:
            folder_mask = record.completion.folder or category.finish_folder
            name_mask = record.completion.filename or category.finish_name
            fields = template_fields(record, status.completed_time)
            base = Path(dest).expanduser().resolve()
            target = base / rendered_subfolder(folder_mask, fields)
            if target.resolve() != target:
                raise ValueError(f"Недопустимый путь постобработки. {target}")
            handle = self.handles[key]
            if auto:
                diff = organize.plan(record, handle.torrent_file(), self.settings.language,
                                     name_mask, status.completed_time)
                plan = {i: new for i, (_, new) in diff.items()}
            else:
                plan = rendered_files(name_mask, handle.torrent_file(), fields)
            self._check_completion_plan(record, target, plan)
            if auto:
                record.completion.before_sort = {i: old for i, (old, _) in diff.items()}
                record.completion.auto_sort = False
            if target == Path(record.path):
                if plan:
                    record.moved = True
                    record.completion.pending = plan
                    self.store.update(record)
                    self._rename_completed_file(record)
                return
            self._check_paths(key, target, self.file_paths.get(key, ()))
            target.mkdir(parents=True, exist_ok=True)
            record.move_target = str(target)
            record.completion.pending = plan
            self.store.update(record)
            handle.move_storage(str(target), lt.move_flags_t.fail_if_exist)
            self.moves_in_progress.add(key)
        except (OSError, RuntimeError, ValueError) as exc:
            record.move_target = ""
            if not record.moved:
                record.completion.pending = {}
            self.store.update(record)
            self._record_error(key, f"Ошибка перемещения. {exc}")

    def media_plan(self, key, title, undo, expected=None):
        record = self.records.get(key)
        handle = self.handles.get(key)
        status = handle.status() if handle else None
        if (not record or not status or not status.is_seeding or record.stopped or record.move_target or self.risk(key) >= 2
                or record.completion.pending or key in self.errors or key in self.scans
                or key in self.file_deletions or key in self.renaming or key not in self.complete):
            raise ValueError(organize.LABELS[self.settings.language][9])
        mask = record.completion.filename or self.settings.category(record.category).finish_name
        diff = organize.plan(record, handle.torrent_file(), self.settings.language, mask,
                             status.completed_time, title, undo)
        plan = {i: new for i, (_, new) in diff.items()}
        self._check_completion_plan(record, Path(record.path), plan)
        preview = (record.path, diff)
        if expected is not None:
            if not plan or expected != preview:
                raise ValueError(organize.LABELS[self.settings.language][9])
            record.completion.before_sort = {} if undo else {i: old for i, (old, _) in diff.items()}
            record.completion.pending = plan
            record.completion.auto_sort = False
            record.moved = True
            self.store.update(record)
            self._rename_completed_file(record)
        return preview

    def _check_completion_plan(self, record, folder, plan):
        names = {normcase(str(Path(name))) for name in self.file_paths[record.key]}
        for name in plan.values():
            path = folder / safe_relative(name)
            key = normcase(str(Path(name)))
            if key in names or path.exists() or path.is_symlink() or path.resolve() != path:
                raise ValueError(f"Путь для переименования занят. {path}")
            names.add(key)
        self._check_paths(record.key, folder, plan.values())

    def _rename_completed_file(self, record):
        try:
            index, name = next(iter(record.completion.pending.items()))
            self._check_completion_plan(record, Path(record.path), {index: name})
            self.handles[record.key].rename_file(index, str(safe_relative(name)))
            self.renaming[record.key] = index
        except (OSError, RuntimeError, ValueError) as exc:
            self._record_error(record.key, f"Ошибка переименования. {exc}")

    def _finish_rename(self, record, alert):
        key = record.key
        index = int(alert.index)
        if self.renaming.get(key) != index:
            return
        self.renaming.pop(key)
        if isinstance(alert, lt.file_rename_failed_alert):
            self._record_error(key, f"Ошибка переименования. {alert.error.message()}")
            return
        name = record.completion.pending.pop(index)
        record.completion.renamed[index] = name
        self.file_paths[key] = self._file_paths(self.handles[key].torrent_file(), record.completion.renamed)
        self.store.update(record)
        self.request_resume(key, flush=True)
        if not record.completion.pending:
            self.store.event(key, "Файлы переименованы по шаблону")

    def _apply_seed_goal(self, record, status, tags):
        key = record.key
        if key in self.moves_in_progress or key in self.renaming or record.completion.pending:
            return status.super_seeding
        actions = set()
        if status.is_finished and not record.stopped and key not in self.awaiting_metadata:
            size = status.all_time_download or status.total_wanted
            duration = status.seeding_duration if status.is_seeding else status.finished_duration
            seconds = duration.total_seconds()
            for rule in (self.settings, self.settings.category(record.category),
                         *(tags[tag] for tag in record.tags if tag in tags)):
                if ((rule.ratio_limit > 0 and size > 0 and status.all_time_upload >= size * rule.ratio_limit)
                        or (rule.seed_minutes > 0 and seconds >= 60 * rule.seed_minutes)):
                    actions.add(rule.seed_action)
        handle = self.handles[key]
        enabled = status.is_seeding and "super" in actions and "pause" not in actions
        if enabled != status.super_seeding:
            handle.set_flags(lt.torrent_flags.super_seeding if enabled else 0, lt.torrent_flags.super_seeding)
            if enabled:
                self.store.event(key, "Цель раздачи достигнута. Включено суперсидирование")
            self.request_resume(key)
        if "pause" in actions:
            if self.is_streaming(key):
                self.stop_playback()
            record.stopped = True
            self.store.update(record)
            handle.pause()
            self.active.discard(key)
            self.store.event(key, "Цель раздачи достигнута. Раздача на паузе")
            self.request_resume(key)
        return enabled

    def request_resume(self, key, flush=False):
        if key in self.pending_resume:
            if flush:
                self.resume_retry.add(key)
            return
        flags = lt.torrent_handle.save_info_dict
        if flush:
            flags |= lt.torrent_handle.flush_disk_cache
        self.handles[key].save_resume_data(flags)
        self.pending_resume.add(key)

    def _alert_key(self, alert):
        handle = alert.handle
        for key in self._keys(handle.info_hashes()) if handle.is_valid() else ():
            if self.handles.get(key) == handle:
                return key
        return next((key for key, valid in self.handles.items() if valid == handle), None)

    def _metadata(self, key, *, priorities=None, active=None):
        handle = self.handles[key]
        info = handle.torrent_file()
        if not info or key not in self.awaiting_metadata:
            return
        record = self.records[key]
        names = self._file_paths(info, record.completion.renamed)
        self._check_paths(key, record.path, names)
        if priorities is None:
            if key in self.metadata_priorities:
                return
            files = info.files()
            priorities = [0 if files.file_flags(index) & lt.file_storage.flag_pad_file else 4
                          for index in range(files.num_files())]
        else:
            priorities = list(priorities)
        self._check_disk(record, info, priorities, active=active)
        self.file_paths[key] = names
        if key not in self.metadata_priorities and handle.get_file_priorities() == priorities:
            self._finish_metadata(key)
        else:
            self.metadata_priorities[key] = priorities
            handle.prioritize_files(priorities)

    def _finish_metadata(self, key):
        handle = self.handles[key]
        handle.unset_flags(lt.torrent_flags.default_dont_download)
        self.metadata_priorities.pop(key, None)
        self.awaiting_metadata.remove(key)
        aliases = self._keys(handle.info_hashes())
        if any(self.store.seen("rss-info-hash", item) for item in aliases):
            self._mark_rss(aliases)
        self.request_resume(key, flush=True)

    def read_alerts(self):
        for alert in self.session.pop_alerts():
            if isinstance(alert, (lt.torrent_deleted_alert, lt.torrent_delete_failed_alert)):
                self._finish_file_deletion(alert)
                continue
            if isinstance(alert, lt.session_stats_alert):
                values = alert.values
                self.traffic.sample(values)
                if self.dht_refresh_pending and values["dht.dht_nodes"]:
                    # The first announce can run before bootstrap has found any DHT nodes.
                    self.dht_refresh_pending = False
                    for key in self.active:
                        handle = self.handles[key]
                        if not handle.status().num_peers:
                            handle.force_dht_announce()
                continue
            if isinstance(alert, lt.read_piece_alert):
                if self.lan_reads:
                    pending = self.lan_reads.pop((alert.handle, int(alert.piece)), [])
                    for future in pending:
                        if future.set_running_or_notify_cancel():
                            if alert.ec.value():
                                future.set_exception(OSError(alert.message()))
                            else:
                                future.set_result(bytes(alert.buffer))
                if self.playback is not None and self.playback.handle == alert.handle:
                    self.playback.receive(alert)
                continue
            if isinstance(alert, (lt.portmap_alert, lt.portmap_error_alert, lt.external_ip_alert,
                                  lt.incoming_connection_alert)):
                self.diagnostics.observe(alert)
                continue
            if isinstance(alert, lt.listen_failed_alert):
                if (self.settings.port and alert.port and alert.port != self.settings.port
                        and not self.settings.vpn_interface and not self.overrides):
                    continue
                self.listen_error = alert.message()
                self.notify(f"Не удалось открыть входящий порт. {alert.message()}")
            if not isinstance(alert, (lt.save_resume_data_alert, lt.save_resume_data_failed_alert,
                                      lt.metadata_received_alert, lt.file_prio_alert, lt.file_error_alert,
                                      lt.storage_moved_alert, lt.storage_moved_failed_alert,
                                      lt.file_renamed_alert, lt.file_rename_failed_alert)):
                continue
            key = self._alert_key(alert)
            if key is None:
                continue
            record = self.records[key]
            if isinstance(alert, (lt.save_resume_data_alert, lt.save_resume_data_failed_alert)):
                self.pending_resume.discard(key)
                if isinstance(alert, lt.save_resume_data_alert):
                    self.resume_failures.discard(key)
                    record.resume = self._checkpoint(key, alert.params)
                    if key not in self.awaiting_metadata and key not in self.resume_retry:
                        record.pending_metadata = False
                    self.store.write_resume(key, record.resume, pending_metadata=record.pending_metadata)
                else:
                    self.resume_failures.add(key)
                    self.store.event(key, f"Сохранение состояния не удалось. {alert.message()}")
                if key in self.resume_retry:
                    self.resume_retry.remove(key)
                    self.request_resume(key, flush=True)
            elif isinstance(alert, lt.metadata_received_alert):
                self.store.event(key, "Получены метаданные magnet")
                try:
                    if not record.stopped:
                        self._metadata(key)
                except (OSError, RuntimeError, ValueError) as exc:
                    self._hold_for_disk(record, exc)
                if key in self.awaiting_metadata:
                    self.request_resume(key, flush=True)
            elif isinstance(alert, lt.file_prio_alert):
                priorities = self.metadata_priorities.get(key)
                if priorities is not None and priorities == self.handles[key].get_file_priorities():
                    self._finish_metadata(key)
            elif isinstance(alert, lt.file_error_alert):
                self.metadata_priorities.pop(key, None)
            elif isinstance(alert, (lt.file_renamed_alert, lt.file_rename_failed_alert)):
                self._finish_rename(record, alert)
            elif isinstance(alert, lt.storage_moved_alert):
                self.moves_in_progress.discard(key)
                record.path = record.move_target or self.handles[key].status().save_path
                record.move_target, record.moved = "", True
                self.store.update(record)
                self.store.event(key, f"Файлы перемещены в {record.path}")
                self.request_resume(key, flush=True)
            else:
                self.moves_in_progress.discard(key)
                record.move_target = ""
                record.completion.pending = {}
                self.store.update(record)
                self._record_error(key, f"Ошибка перемещения. {alert.message()}")

    def update(self) -> list[Row]:
        self.refresh_vpn()
        self.traffic.poll(self.session)
        self.read_alerts()
        self.check_quota()
        self.poll_scans()
        self._apply_speed()
        states = {key: handle.status() for key, handle in self.handles.items()}
        self._apply_queue(states)
        self._poll_merge(states)
        if self.playback is not None:
            key = self.playback.key
            if self.quota_paused or self.records[key].stopped or states[key].errc.value():
                self.stop_playback()
            else:
                self.playback.update()
        rows = []
        tag_rules = {item.name: item for item in self.settings.tags}
        for record in self.ordered:
            status = states.get(record.key)
            if status is None:
                if record.key in self.file_deletions:
                    rows.append(self._row(record, "stopped"))
                else:
                    rows.append(self._row(record, "error", error=self.errors.get(record.key, "Ошибка восстановления")))
                continue
            if status.errc.value():
                self._record_error(record.key, status.errc.message())
            if status.name and status.name != record.name:
                record.name = status.name
                self.store.update(record)
            if status.is_finished and not record.stopped and record.key not in self.awaiting_metadata:
                self._finished(record, status)
            elif not status.is_finished:
                self.complete.discard(record.key)
                self.scanned.discard(record.key)
            super_seeding = self._apply_seed_goal(record, status, tag_rules)
            rows.append(self._row(record, self._state(record, status), status, self.errors.get(record.key, ""),
                                  super_seeding))
        self.subtitles.poll(self)
        now = monotonic()
        if now - self.last_resume >= 30:
            self.last_resume = now
            for key, handle in self.handles.items():
                if handle.need_save_resume_data():
                    self.request_resume(key)
        return rows

    def _checkpoint(self, key, params):
        affected = self.playback_checkpoint_pieces.get(key)
        if affected and params.piece_priorities:
            info = params.ti or self.handles[key].torrent_file()
            priorities = params.piece_priorities
            file_priorities = params.file_priorities
            for piece in affected:
                if piece < len(priorities):
                    priorities[piece] = file_piece_priority(info, file_priorities, piece)
            params.piece_priorities = priorities
        data = bytes(lt.write_resume_data_buf(params))
        if self.is_streaming(key):
            affected.clear()
            affected.update(self.playback.deadlines)
        else:
            self.playback_checkpoint_pieces.pop(key, None)
        return data

    def _state(self, record, status):
        if record.key in self.errors:
            return "error"
        if record.key in self.scans:
            return "checking"
        if record.key in self.moves_in_progress or record.key in self.renaming:
            return "moving"
        if record.stopped:
            return "stopped"
        if record.key not in self.active:
            return "queued"
        if status.state in (lt.torrent_status.checking_files, lt.torrent_status.checking_resume_data):
            return "checking"
        if record.key in self.awaiting_metadata or not status.has_metadata:
            return "metadata"
        return "seeding" if status.is_finished else "downloading"

    def _row(self, record, state, status=None, error="", super_seeding=False):
        selected = status is not None and record.key not in self.awaiting_metadata
        if record.key not in self.pages:
            if record.source_type == "torrent":
                self.pages[record.key] = source_page(record.source)
            elif selected and status.has_metadata:
                ti = self.handles[record.key].torrent_file()
                if ti:
                    self.pages[record.key] = comment_url(ti.comment())
        eta = 0
        if state == "downloading" and status.download_payload_rate > 0:
            speed = status.download_payload_rate
            avg = self.eta_rates[record.key] = self.eta_rates.get(record.key, speed) * .8 + speed * .2
            eta = max(0, ceil((status.total_wanted - status.total_wanted_done) / avg))
        else:
            self.eta_rates.pop(record.key, None)
        return Row(record.key, record.name, record.category, tuple(record.tags), state,
                   status.progress if selected else 0, status.total_wanted if selected else 0,
                   status.download_payload_rate if status else 0, status.upload_payload_rate if status else 0,
                   status.num_peers if status else 0, max(0, status.num_seeds) if status else 0,
                   selected and status.is_finished, error,
                   record.priority, record.sequential, self.is_streaming(record.key), super_seeding,
                   self.source_changes.get(record.key, ()), eta, self.pages.get(record.key, ""),
                   self.findings(record.key), record.key in self.scans)

    def details(self, key, tab):
        record = self.records.get(key)
        if record is None:
            return None
        if tab == "history":
            return self.store.history(key)
        handle = self.handles.get(key)
        if handle is None:
            return {"path": record.path, "hash": key, "category": record.category, "tags": record.tags,
                    "error": self.errors.get(key, "")} if tab == "info" else []
        if tab == "files":
            info = handle.torrent_file()
            if info is None:
                return []
            files = info.orig_files()
            progress, priorities = handle.file_progress(), handle.get_file_priorities()
            return [(index, record.completion.renamed.get(index, files.file_path(index)),
                     files.file_size(index), progress[index], int(priorities[index]))
                    for index in range(files.num_files()) if not files.file_flags(index) & lt.file_storage.flag_pad_file]
        if tab == "peers":
            return [(str(peer.ip[0]), peer.ip[1], peer.client, peer.progress, peer.down_speed, peer.up_speed)
                    for peer in handle.get_peer_info()]
        if tab == "trackers":
            return [(tracker["url"], tracker["tier"], tracker.get("verified", False)) for tracker in handle.trackers()]
        status = handle.status()
        return {"path": record.path, "hash": ", ".join(self._keys(handle.info_hashes())),
                "category": record.category, "tags": record.tags, "downloaded": status.all_time_download,
                "uploaded": status.all_time_upload, "error": self.errors.get(key, "")}

    def set_files(self, key, changes):
        priorities = self.handles[key].get_file_priorities()
        for index, value in changes:
            priorities[index] = value
        self.change(key, "files", priorities)
        if self.is_streaming(key) and any(index == self.playback.file_index and not value for index, value in changes):
            self.stop_playback(priorities)

    def is_streaming(self, key):
        return self.playback is not None and self.playback.key == key

    def _set_sequential(self, record, handle):
        flag = lt.torrent_flags.sequential_download
        handle.set_flags(flag if record.sequential or self.is_streaming(record.key) else 0, flag)

    def _set_bandwidth_priority(self, record, handle):
        weight = 8 if self.is_streaming(record.key) else 4 if record.priority > 0 else 1
        handle.set_priority(weight)

    def prepare_playback(self, key, index):
        if self.defender_blocked(key):
            raise ValueError(SECURITY[self.settings.language][2] + " · Microsoft Defender")
        if self.risk(key) == 3:
            raise ValueError(SECURITY[self.settings.language][3])
        if self.quota_paused:
            raise ValueError("Лимит трафика исчерпан. Очередь приостановлена")
        if self.network_paused:
            raise ValueError("Раздачи приостановлены сетевым профилем")
        handle = self.handles.get(key)
        info = handle.torrent_file() if handle is not None else None
        if info is None:
            raise ValueError("Для воспроизведения нужны метаданные")
        files = info.files()
        if not 0 <= index < files.num_files():
            raise ValueError("Нет такого файла в раздаче")
        name, size = files.file_path(index), files.file_size(index)
        excluded = lt.file_storage.flag_pad_file | lt.file_storage.flag_symlink
        if Path(name).suffix.lower() not in MEDIA_TYPES or not size or files.file_flags(index) & excluded:
            raise ValueError("Выберите поддерживаемый видео- или аудиофайл")
        record = self.records[key]
        if record.move_target:
            raise ValueError("Дождитесь перемещения файлов")
        priorities = handle.get_file_priorities()
        if not priorities[index]:
            priorities[index] = 4
            if key not in self.active and key not in self.awaiting_metadata:
                self._check_disk(record, info, priorities)
            self.change(key, "files", priorities)
        if record.stopped:
            self.change(key, "resume")
        if record.stopped:
            raise ValueError(self.errors.get(key, "Раздача приостановлена"))
        self.stop_playback()
        affected = self.playback_checkpoint_pieces.setdefault(key, set())
        self.playback = Playback(key, handle, info, index, name, files.file_offset(index), size,
                                 self.settings.language, affected)
        self._set_sequential(record, handle)
        self._set_bandwidth_priority(record, handle)
        self.playback.update()
        return self.playback.media

    def stop_playback(self, file_priorities=None):
        playback, self.playback = self.playback, None
        if playback is not None:
            playback.close(file_priorities)
            record = self.records[playback.key]
            self._set_sequential(record, playback.handle)
            self._set_bandwidth_priority(record, playback.handle)

    def magnet(self, key):
        return lt.make_magnet_uri(self.handles[key])

    def track_source(self, key, path):
        path = path.absolute()
        self.store.track_source(key, path)
        self.source_paths[key] = path
        with self.store.db:
            self.store.db.execute("DELETE FROM feed_origin WHERE key=?", (key,))
        self.source_stats.pop(key, None)

    @staticmethod
    def _manifest(info):
        files = info.orig_files()
        return sorted((files.file_path(i), files.file_size(i)) for i in range(files.num_files())
                      if not files.file_flags(i) & lt.file_storage.flag_pad_file)

    def compare_source(self, key, path):
        return self.compare_data(key, read_torrent(path))

    def compare_data(self, key, data):
        record = self.records[key]
        original = (lt.torrent_info(record.source) if record.source_type == "torrent"
                    else self.handles[key].torrent_file())
        if not original:
            raise ValueError("Нет метаданных для проверки расположения файлов")
        before = self._manifest(original)
        after = self._manifest(lt.torrent_info(data))
        if before == after:
            self.source_changes.pop(key, None)
            return False
        self.source_changes[key] = tuple(n for items in (before, after)
                                         for n in (len(items), sum(size for _, size in items)))
        return True

    def scan_sources(self):
        now = monotonic()
        for key, path in self.source_paths.items():
            try:
                stat = path.stat()
                signature = (stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns)
                previous, deadline = self.source_stats.get(key, (None, 0))
                # Windows can coalesce timestamps on consecutive same-size writes.
                # Confirm each observed change once, then periodically revalidate.
                if previous != signature or now >= deadline:
                    self.compare_source(key, path)
                    self.source_stats[key] = (signature, now + 60 if previous == signature else now)
            except (OSError, ValueError, RuntimeError, KeyError):
                # A writer may still be replacing the file. Keep the last valid result.
                self.source_stats.pop(key, None)

    def scan_watches(self):
        now = monotonic()
        if now < self.next_watch:
            return
        self.next_watch = now + 2
        self.scan_sources()
        samples = {}
        for watch in self.settings.watches:
            scope = f"watch:{self.store.encode_path(watch.path)}"
            try:
                paths = list(Path(watch.path).expanduser().iterdir())
            except OSError:
                continue
            for path in paths:
                if path.suffix.lower() != ".torrent" or path.is_symlink():
                    continue
                signature = None
                try:
                    stat = path.stat()
                    if not path.is_file():
                        continue
                    signature = (stat.st_size, stat.st_mtime_ns)
                    sample_key = (scope, path)
                    previous = self.watch_samples.get(sample_key)
                    samples[sample_key] = (signature, False, now)
                    if previous is None or previous[0] != signature:
                        continue
                    if previous[1] or now - previous[2] < 2:
                        samples[sample_key] = previous
                        continue
                    data = read_torrent(path)
                    if any(original == path.absolute() and key in self.source_changes
                           for key, original in self.source_paths.items()):
                        continue
                    digest = sha256(data).hexdigest()
                    if not self.store.seen(scope, digest):
                        key, added = self.add(data, category=watch.category, origin=f"Папка {watch.path}")
                        self.store.mark(scope, digest)
                        if added:
                            if not watch.delete_source:
                                self.track_source(key, path)
                            self.notify(f"Из папки добавлена раздача {path.name}")
                    if watch.delete_source:
                        current = path.stat()
                        if (current.st_size, current.st_mtime_ns) == signature and not path.is_symlink():
                            path.unlink()
                    samples[sample_key] = (signature, True, now)
                except (OSError, RuntimeError, ValueError) as exc:
                    self.notify(f"Папка наблюдения · {path.name}. {exc}")
                    samples[(scope, path)] = (signature, True, now)
        self.watch_samples = samples

    def poll_feeds(self):
        if self.settings.vpn_interface:
            return
        enabled = {feed.url: feed for feed in self.settings.feeds if feed.enabled}
        for url, future in list(self.feed_jobs.items()):
            if not future.done():
                continue
            del self.feed_jobs[url]
            if url not in enabled:
                continue
            try:
                hits = future.result()
                self.feed_errors.pop(url, None)
                # Rotate large feeds so revision checks cannot starve later releases.
                start = self.item_cursor.get(url, 0) % max(1, len(hits))
                for offset, hit in enumerate(hits[start:] + hits[:start]):
                    job = (url, hit.identifier)
                    last_link, last_revision, last_check = self.item_checked.get(job, ("", "", 0))
                    if (last_link == hit.link and last_revision == hit.revision and monotonic() - last_check < 60):
                        continue
                    if job in self.item_jobs or (self.store.seen(*job) and
                            (hit.link.startswith("magnet:?") or not self.feed_key(*job))):
                        continue
                    if hit.link.startswith("magnet:?"):
                        try:
                            self._add_feed(url, hit, hit.link)
                        except (OSError, RuntimeError, ValueError) as exc:
                            self._feed_error(url, exc)
                    elif len(self.item_jobs) < 24:
                        self.item_jobs[job] = (hit, self.executor.submit(torrent_from_url, hit.link))
                        self.item_cursor[url] = start + offset + 1
            except Exception as exc:
                self._feed_error(url, exc)
        for job, (hit, future) in list(self.item_jobs.items()):
            if not future.done():
                continue
            del self.item_jobs[job]
            if job[0] in enabled:
                try:
                    self._add_feed(job[0], hit, future.result())
                    if self.feed_key(*job):
                        self.item_checked[job] = (hit.link, hit.revision, monotonic())
                except Exception as exc:
                    self._feed_error(job[0], exc)
        now = monotonic()
        for url, feed in enabled.items():
            rules = [rule for rule in self.settings.rules if rule.enabled and rule.feed in ("", url)]
            if rules and url not in self.feed_jobs and self.feed_due.get(url, 0) <= now:
                self.feed_jobs[url] = self.executor.submit(poll_feed, url, rules)
                self.feed_due[url] = now + feed.minutes * 60

    def _add_feed(self, url, hit, source):
        feed = next((item.name for item in self.settings.feeds if item.url == url), "")
        completion = Completion(hit.title, feed or urlsplit(url).hostname or "", hit.finish_folder, hit.finish_name)
        linked = self.feed_key(url, hit.identifier)
        if linked and isinstance(source, bytes):
            previous = self.source_changes.get(linked)
            changed = self.compare_data(linked, source)
            if changed and not previous:
                self.notify("Состав раздачи изменился")
            with self.store.db:
                self.store.db.execute("UPDATE feed_origin SET candidate=? WHERE feed=? AND item=?",
                                      (source if changed else None, url, hit.identifier))
            return
        key, added = self.add(source, category=hit.category, path=hit.path, origin=f"RSS · {hit.title}", rss=True,
                            completion=completion)
        if added and isinstance(source, bytes):
            with self.store.db:
                self.store.db.execute("INSERT OR REPLACE INTO feed_origin VALUES (?,?,?,NULL)",
                                      (url, hit.identifier, key))
        self.store.mark(url, hit.identifier)
        if added:
            self.notify(f"Из RSS добавлена раздача {hit.title or hit.link}")

    def _mark_rss(self, keys):
        for key in keys:
            self.store.mark("rss-info-hash", key)

    def _feed_error(self, url, exc):
        detail = str(exc)
        if self.feed_errors.get(url) != detail:
            self.feed_errors[url] = detail
            self.notify(f"RSS · {url}. {detail}")

    def begin_shutdown(self):
        self.subtitles.options = None
        if self.guard:
            self.guard.close()
            self.guard = None
        self.resume_failures.clear()
        self._stop_merge(report=False)
        self.stop_playback()
        self.scan_pool.shutdown(wait=False, cancel_futures=True)
        self.executor.shutdown(wait=False, cancel_futures=True)
        self.session.pause()
        self.session.post_session_stats()
        for key in self.handles:
            self.request_resume(key, flush=True)

    def close(self):
        self.subtitles.options = None
        if self.guard:
            self.guard.close()
            self.guard = None
        self.stop_playback()
        self.read_alerts()
        try:
            self.store.set("session", bytes(lt.bencode(self.session.save_state())))
        except (RuntimeError, TypeError, AttributeError) as exc:
            self.notify(f"Не удалось сохранить состояние DHT. {exc}")
        self.handles.clear()
        self.session = None
        self.store.close()
