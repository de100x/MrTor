from pathlib import Path
from dataclasses import replace
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from time import monotonic

from PySide6.QtCore import QObject, Qt, QTimer, Signal, Slot

from .config import Settings
from . import lan, health
from .i18n import LANGUAGES
from .engine import Engine
from .migration import read_foreign_profile
from . import vpn
from .push import Events
from . import telegram_bot
from .network_mode import detect_connection
from .plugins import download_plugin, search_plugin
from .search import prepare_search_result, search_torznab
from .torrent_creator import create_torrent
from .web import LocalServer, StreamHandler, WebConfig, WebHandler, rpc


class Worker(QObject):
    ready = Signal(object)
    snapshot = Signal(object, object)
    details = Signal(str, str, object)
    notification = Signal(str)
    settings_changed = Signal(object)
    copied_magnet = Signal(str)
    differences = Signal(object)
    diagnostics = Signal(object)
    imported_library = Signal(object)
    migration_finished = Signal(object)
    space_checked = Signal(object, object, str)
    statistics = Signal(object)
    search_finished = Signal(object, str, object, str)
    playback_context = Signal(object)
    playback_url = Signal(str, str, str)
    service_requested = Signal(str, object, object)
    failed = Signal(str)
    stopped = Signal()
    update_allowed = Signal(bool)
    checkpoint_saved = Signal(bool)

    def __init__(self, profile: Path, portable_root: Path | None = None):
        super().__init__()
        self.profile = profile
        self.push_events = Events()
        self.stalls = health.Stalls()
        self.external = None
        self.bot = None
        self.bot_options = None
        self.rows = []
        self.portable_root = portable_root
        self.engine = None
        self.timer = None
        self.detail_key = ""
        self.detail_tab = "info"
        self.stop_at = None
        self.last_error = ""
        self.web = None
        self.stream = None
        self.tv = None
        self.search_jobs = {}
        self.pending_search = set()
        self.creation_job = None
        self.cancel_creation = Event()
        self.network_job = None
        self.network_due = 0.0
        self.activity_executor = self.activity_job = self.activity_key = None
        self.activity_due = 0
        self.network_executor = None
        self.migration_job = None
        self.stream_timer = QTimer(self)
        self.stream_timer.setInterval(30)
        self.stream_timer.timeout.connect(self.pump_playback)
        self.service_requested.connect(self.service_request, Qt.ConnectionType.QueuedConnection)
        self.lan_timer = QTimer(self)
        self.lan_timer.setInterval(12)
        self.lan_timer.timeout.connect(self._pump_lan)

    def _pump_lan(self):
        if self.engine and self.engine.lan_reads:
            self.engine.read_alerts()
        else:
            self.lan_timer.stop()

    @Slot()
    def start(self):
        try:
            self.engine = Engine(self.profile, self.notification.emit, portable_root=self.portable_root)
        except Exception as exc:
            self.failed.emit(f"Не удалось открыть профиль. {exc}")
            self.stopped.emit()
            return
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(750)
        try:
            self.configure_web(self.engine.settings)
        except (OSError, ValueError) as exc:
            self.notification.emit(f"Не удалось открыть WebUI. {exc}")
        self.sync_bot()
        self.ready.emit(self.engine.settings.pack())
        self.tick()

    def stop_bot(self):
        if self.bot and not self.bot.close():
            raise ValueError(vpn.labels(self.engine.settings.language)[5])
        self.bot = self.bot_options = None

    def sync_bot(self):
        cfg = self.engine.settings
        options = (cfg.bot_secret, cfg.bot_ids, cfg.bot_alerts, cfg.language)
        if not cfg.bot_enabled or cfg.vpn_interface:
            self.stop_bot()
        elif self.bot_options != options:
            self.stop_bot()
            try:
                self.bot = telegram_bot.Service(cfg, self.service_requested.emit, self.notification.emit)
                self.bot_options = options
            except (ValueError, AttributeError, OSError):
                self.notification.emit("Telegram · " + telegram_bot.WORDS[cfg.language][6])

    def alert(self, kind, reason=""):
        if self.web:
            self.web.push.emit(kind, reason)
        if self.bot:
            self.bot.emit(kind, reason)

    def configure_web(self, settings):
        if not settings.web_enabled or (settings.vpn_interface and settings.web_host not in ("127.0.0.1", "::1")):
            if self.web:
                self.web.close()
                self.web = None
            return
        config = WebConfig.load(settings)
        if self.web and (config.address, config.port) == (self.web.config.address, self.web.config.port):
            self.web.reconfigure(config)
            return
        server = LocalServer(config.address, config.port, WebHandler, self.service_requested.emit,
                             config=config, profile=self.profile)
        previous, self.web = self.web, server
        server.access.alert = self.alert
        if previous:
            previous.close()

    @Slot(str, object, object)
    def service_request(self, action, args, future):
        if future.cancelled():
            return
        engine = self.engine
        if engine is None or self.stop_at is not None:
            future.cancel()
            return
        playback = engine.playback
        if engine.settings.vpn_interface and (action.startswith("lan_") or action == "tv_start"):
            future.set_exception(RuntimeError(vpn.labels(engine.settings.language)[4]))
            return
        if action == "lan_piece":
            key, index = args
            try:
                handle = engine.handles[key]
                if not handle.have_piece(index):
                    raise ValueError("LAN piece")
                handle.read_piece(index)
                engine.lan_reads.setdefault((handle, index), []).append(future)
                self.lan_timer.start()
            except Exception as exc:
                future.set_exception(exc)
            return
        if action == "piece" and playback is not None and playback.media.token == args[0]:
            try:
                playback.request(args[1], future)
            except (RuntimeError, ValueError):
                future.cancel()
            return
        if not future.set_running_or_notify_cancel():
            return
        try:
            if action == "telegram":
                sender, chat, text = args
                if (not self.bot or sender is not self.bot or sender.stopping.is_set() or chat not in sender.ids
                        or not engine.settings.bot_enabled or engine.settings.vpn_interface):
                    raise ValueError("Telegram")
                before = engine.settings
                result = telegram_bot.execute(engine, text, self.rows)
                if engine.settings != before:
                    self.settings_changed.emit(engine.settings.pack())
            elif action == "tv_start":
                from .tv import TVServer, source_ip
                key, index, ip = args
                address = source_ip(ip)
                if engine.playback or self.tv:
                    raise ValueError("MrTor · " + ip)
                media = engine.prepare_playback(key, index)
                try:
                    self.tv = TVServer(address, ip, media, self.service_requested.emit)
                except Exception:
                    engine.stop_playback()
                    raise
                self.stream_timer.start()
                result = media, self.tv.url + self.tv.path
            elif action == "tv_stop":
                if self.tv:
                    self.close_tv()
                    engine.stop_playback()
                result = None
            elif action == "media_plan":
                result = engine.media_plan(*args)
            elif action == "lan_meta":
                result = lan.metadata(engine, args)
            elif action == "lan_check":
                result = lan.check(engine, args)
            elif action == "lan_install":
                result = lan.install(engine, *args)
            elif action == "rpc":
                result = rpc(engine, args)
            elif action == "media":
                result = playback.media if playback is not None and playback.media.token == args else None
            else:
                raise RuntimeError("stream is closed")
            future.set_result(result)
        except Exception as exc:
            future.set_exception(RuntimeError(str(exc)))

    def close_tv(self):
        if self.tv:
            self.tv.close()
            self.tv = None

    @Slot()
    def pump_playback(self):
        if self.engine is None or self.engine.playback is None or self.stop_at is not None:
            self.close_tv()
            self.stream_timer.stop()
            return
        try:
            self.engine.read_alerts()
            self.engine.playback.update()
        except (RuntimeError, OSError) as exc:
            self.engine.stop_playback()
            self.notification.emit(str(exc))

    @Slot()
    def tick(self):
        if self.engine is None:
            return
        try:
            if self.external is not None:
                self.external.poll(self.engine)
                if self.external.done:
                    self.external = None
            if self.stop_at is not None:
                self.engine.read_alerts()
                pending = (self.engine.pending_resume or self.engine.moves_in_progress or self.engine.renaming
                           or self.engine.file_deletions or self.external)
                if not pending or monotonic() >= self.stop_at:
                    if pending:
                        self.notification.emit("Некоторые операции не завершились до выхода. При запуске состояние будет перепроверено.")
                    self._finish(not pending and not self.engine.resume_failures)
                return
            self._poll_activity()
            self._poll_network()
            rows = self.engine.update()
            self.rows = rows
            self.stalls.update(rows)
            if self.web or self.bot:
                self.push_events.update(rows, self.alert)
            tunnel = self.engine.tunnel
            info = (tunnel.label, tunnel.address) if tunnel else None
            self.snapshot.emit(rows, (*self.engine.applied_speed, info))
            self._poll_search()
            self._poll_creation()
            self._poll_migration()
            self._details()
            self.engine.scan_watches()
            self.engine.poll_feeds()
            self.last_error = ""
        except Exception as exc:
            if self.stop_at is not None:
                self._finish()
            elif self.last_error != str(exc):
                self.last_error = str(exc)
                self.notification.emit(f"Ошибка обновления состояния. {exc}")

    def _details(self):
        if self.detail_key:
            value = self.engine.details(self.detail_key, self.detail_tab)
            self.details.emit(self.detail_key, self.detail_tab, value)

    def _poll_activity(self):
        from .activity import targets, probe
        key = targets(self.engine.settings)
        if key != self.activity_key:
            self.activity_key = key
            self.engine.activity = (False, False)
            self.activity_due = 0
            self.activity_failed = False
            if self.activity_job:
                self.activity_job.cancel()
                self.activity_job = None
        if not any(key):
            return
        if self.activity_job and self.activity_job.done():
            try:
                self.engine.activity = self.activity_job.result()
                self.activity_failed = False
            except Exception:
                import logging
                if not self.activity_failed:
                    logging.exception("Activity probe failed")
                self.activity_failed = True
                self.engine.activity = (False, False)
            self.activity_job = None
        if self.activity_job is None and monotonic() >= self.activity_due:
            if self.activity_executor is None:
                self.activity_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="mrtor-activity")
            self.activity_job = self.activity_executor.submit(probe, key)
            self.activity_due = monotonic() + 3

    def _poll_network(self):
        if self.engine.settings.network_mode != "auto":
            return
        if self.network_job is not None and self.network_job.done():
            self.engine.connection = self.network_job.result()
            self.network_job = None
            self.engine.network_pending = False
        if self.network_job is None and monotonic() >= self.network_due:
            if self.network_executor is None:
                self.network_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="mrtor-network")
            self.network_due = monotonic() + 8
            self.network_job = self.network_executor.submit(detect_connection)

    def _cancel_search(self):
        for future in self.search_jobs:
            if not future.cancel() and not future.done():
                self.pending_search.add(future)
        self.search_jobs.clear()

    def _poll_search(self):
        self.pending_search = {job for job in self.pending_search if not job.done()}
        for future in tuple(self.search_jobs):
            if not future.done():
                continue
            token, provider = self.search_jobs.pop(future)
            try:
                result = future.result()
            except ValueError as exc:
                self.search_finished.emit(token, provider, None, str(exc))
            else:
                self.search_finished.emit(token, provider, result, "")

    def _poll_creation(self):
        if self.creation_job is None or not self.creation_job[0].done():
            return
        future, output, seed = self.creation_job
        self.creation_job = None
        try:
            folder = future.result()
        except (OSError, RuntimeError, ValueError) as exc:
            self.notification.emit(f"Не удалось создать .torrent. {exc}")
            return
        self.notification.emit(f"Создан файл .torrent. {output}")
        if seed:
            try:
                self.engine.add(str(output), path=str(folder))
            except (OSError, RuntimeError, ValueError) as exc:
                self.notification.emit(f"Файл создан, раздача не добавлена. {exc}")

    def _poll_migration(self):
        if self.migration_job is None or not self.migration_job.done():
            return
        future, self.migration_job = self.migration_job, None
        try:
            parsed, errors = future.result()
            before = set(self.engine.records)
            added, duplicates, failures = self.engine.import_records([record for record, _ in parsed], foreign=True)
            imported = set(self.engine.records) - before
            fast = sum(eligible for record, eligible in parsed if record.key in imported)
            self.settings_changed.emit(self.engine.settings.pack())
            self.migration_finished.emit((added, duplicates, [*errors, *failures], fast))
        except (OSError, RuntimeError, ValueError) as exc:
            self.notification.emit(f"Не удалось импортировать профиль. {exc}")

    @Slot(str, object)
    def command(self, name, payload):
        if name == "health":
            if payload.set_running_or_notify_cancel():
                try:
                    payload.set_result(health.snapshot(self.engine, self.rows, self.stalls))
                except Exception as exc:
                    payload.set_exception(exc)
            return
        if name == "profile_sync":
            from . import profile_sync
            reply, args = payload
            if not reply.set_running_or_notify_cancel():
                return
            try:
                if self.engine is None or self.stop_at is not None:
                    raise RuntimeError()
                if args:
                    result = profile_sync.apply(self.engine, *args)
                    self.settings_changed.emit(self.engine.settings.pack())
                    reply.set_result((result, profile_sync.capture(self.engine)))
                else:
                    reply.set_result(profile_sync.capture(self.engine))
            except Exception as exc:
                reply.set_exception(exc)
            return
        if self.engine is None or self.stop_at is not None:
            return
        engine = self.engine
        if name == "external_download":
            if self.external or engine.settings.vpn_interface or engine.network_paused or engine.quota_paused:
                payload.error = "cancel"
                payload.done = True
            else:
                payload.start(engine)
                if not payload.done:
                    self.external = payload
            return
        if name == "update_preflight":
            busy = (self.external or engine.scans or self.creation_job or self.migration_job or engine.merge_job or engine.file_deletions
                    or engine.renaming or engine.moves_in_progress)
            self.update_allowed.emit(not busy)
            if not busy:
                self.shutdown()
            return
        try:
            if name == "preview_space":
                token, sources, category, path = payload
                try:
                    report = engine.preview_space(sources, category=category, path=path)
                    self.space_checked.emit(token, report, "")
                except (OSError, RuntimeError, ValueError) as exc:
                    self.space_checked.emit(token, None, str(exc))
                return
            if name == "add":
                stopped = payload["stopped"]
                batch_warning = ""
                if len(payload["sources"]) > 1 and not stopped:
                    try:
                        report = engine.preview_space(payload["sources"], category=payload["category"], path=payload["path"])
                        if report.insufficient:
                            stopped, batch_warning = True, report.warning
                    except (OSError, RuntimeError, ValueError):
                        pass  # Each source still receives its own validation below.
                for source in payload["sources"]:
                    try:
                        key, added = engine.add(source, category=payload["category"], path=payload["path"],
                                                tags=payload["tags"], stopped=stopped,
                                                preallocate=payload.get("preallocate"), priority=payload.get("priority", 0),
                                                sequential=payload.get("sequential", False))
                        if added and batch_warning:
                            engine.store.event(key, batch_warning)
                        message = (engine.errors.get(key) or batch_warning or "Раздача добавлена") if added else "Эта раздача уже в списке"
                        self.notification.emit(message)
                    except (OSError, RuntimeError, ValueError) as exc:
                        display = (".torrent" if isinstance(source, bytes)
                                   else "magnet" if source.startswith("magnet:") else Path(source).name)
                        self.notification.emit(f"Не удалось добавить {display}. {exc}")
            elif name == "differences":
                self.differences.emit(engine.differences(payload))
            elif name == "update_revision":
                engine.update_revision(*payload)
            elif name == "diagnostics":
                engine.read_alerts()
                self.diagnostics.emit(engine.diagnostics.report(engine, reset=payload == "reset"))
            elif name == "compare_source":
                key, path = payload
                if key in engine.records:
                    changed = engine.compare_source(key, Path(path))
                    engine.track_source(key, Path(path))
                    self.notification.emit("Состав раздачи изменился" if changed else "Состав раздачи совпадает")
            elif name == "change":
                action, keys, value = payload
                for key in keys:
                    if record := engine.records.get(key):
                        try:
                            engine.change(key, action, value)
                        except (OSError, RuntimeError, ValueError) as exc:
                            if action not in ("remove", "delete_files", "remove_with_files"):
                                raise
                            self.notification.emit(f"Не удалось выполнить удаление для «{record.name}». {exc}")
            elif name == "details":
                self.detail_key, self.detail_tab = payload
                self._details()
                return
            elif name == "files":
                engine.set_files(*payload)
                return
            elif name == "magnet":
                self.copied_magnet.emit(engine.magnet(payload))
                return
            elif name == "ban_peer":
                engine.ban_peer(payload)
                self.settings_changed.emit(engine.settings.pack())
            elif name == "create_torrent":
                if self.creation_job is not None:
                    raise ValueError("Создание предыдущего торрента ещё выполняется")
                options, output, seed = payload
                future = engine.executor.submit(create_torrent, options, output, self.cancel_creation.is_set)
                self.creation_job = future, output, seed
                self.notification.emit("Создаётся файл .torrent…")
                return
            elif name == "language" and payload in dict(LANGUAGES):
                settings = replace(engine.settings, language=payload)
                try:
                    engine.store.save_settings(settings)
                    engine.settings = settings
                    if self.web:
                        self.web.config = replace(self.web.config, language=payload)
                finally:
                    self.sync_bot()
                    self.settings_changed.emit(engine.settings.pack())
            elif name == "settings":
                settings = Settings.unpack(payload)
                if settings.vpn_interface and not engine.settings.vpn_interface:
                    if self.external:
                        self.external.cancel.set()
                        raise ValueError(vpn.labels(settings.language)[5])
                    self.stop_bot()
                    self._cancel_search()
                    if self.pending_search or self.tv or (self.web and not self.web.push.suspend()):
                        raise ValueError(vpn.labels(settings.language)[5])
                previous_mode = engine.settings.network_mode
                self.configure_web(settings)
                try:
                    engine.apply(settings)
                except Exception:
                    self.configure_web(engine.settings)
                    raise
                if settings.network_mode == "auto" and previous_mode != "auto":
                    engine.network_pending = True
                    self.network_due = 0.0
                self.sync_bot()
                self.settings_changed.emit(engine.settings.pack())
            elif name == "statistics":
                self.statistics.emit(engine.traffic.summary())
                return
            elif name in ("search", "open_search_result") and engine.settings.vpn_interface:
                self.search_finished.emit(payload[0], "", None, vpn.labels(engine.settings.language)[4])
                return
            elif name == "search":
                token, query, names, category = payload
                self._cancel_search()
                sources = {(kind, source.name): (search, source)
                           for kind, group, search in (("torznab", engine.settings.search_sources, search_torznab),
                                                       ("plugin", engine.settings.search_plugins, search_plugin))
                           for source in group if source.enabled}
                for kind, provider in names:
                    source = sources.get((kind, provider))
                    if source is None:
                        self.search_finished.emit(token, provider, None, "Источник поиска недоступен.")
                        continue
                    search, config = source
                    future = engine.executor.submit(search, config, query, category)
                    self.search_jobs[future] = (token, provider)
                return
            elif name == "open_search_result":
                token, result = payload
                self._cancel_search()
                if result.plugin and not result.link.startswith("magnet:?"):
                    plugin = next((item for item in engine.settings.search_plugins
                                   if item.enabled and item.name == result.plugin), None)
                    if plugin is None:
                        self.search_finished.emit(token, "", None, "Источник поиска недоступен.")
                        return
                    future = engine.executor.submit(download_plugin, plugin, result.link)
                else:
                    future = engine.executor.submit(prepare_search_result, result.link)
                self.search_jobs[future] = (token, "")
                return
            elif name == "cancel_search":
                self._cancel_search()
                return
            elif name == "playback":
                self.close_tv()
                if self.stream is None:
                    self.stream = LocalServer("127.0.0.1", 0, StreamHandler, self.service_requested.emit)
                media = engine.prepare_playback(*payload)
                from .streaming import MEDIA_TYPES
                key, index = payload
                record = engine.records[key]
                files = engine.playback.info.orig_files()
                path = record.completion.renamed.get(index, files.file_path(index))
                tracks = []
                if media.mime.startswith("audio/"):
                    for i, item, size, _, priority in engine.details(key, "files"):
                        if size and priority and MEDIA_TYPES.get(Path(item).suffix.lower(), "").startswith("audio/"):
                            tracks.append((i, item))
                self.playback_context.emit((key, index, record.path, path, tracks))
                self.stream_timer.start()
                self.playback_url.emit(f"{self.stream.url}/watch/{media.token}", f"{self.stream.url}/media/{media.token}",
                                       media.name)
            elif name == "stop_playback":
                engine.stop_playback()
                self.stream_timer.stop()
            elif name == "export_library":
                count = engine.export_list(Path(payload))
                self.notification.emit(f"Экспортировано раздач: {count}")
            elif name == "import_library":
                self.imported_library.emit(engine.import_list(Path(payload)))
            elif name == "migrate":
                if self.migration_job is not None:
                    raise ValueError("Импорт профиля уже выполняется")
                kind, path, override = payload
                self.migration_job = engine.executor.submit(read_foreign_profile, kind, path, override)
                self.notification.emit("Читаю профиль другого клиента…")
                return
            elif name == "speed":
                engine.manual_alt = payload
            elif name == "rss_refresh":
                if engine.settings.vpn_interface:
                    raise ValueError(vpn.labels(engine.settings.language)[4])
                engine.feed_due.clear()
            self.tick()
        except Exception as exc:
            if name == "settings":
                self.sync_bot()
                self.settings_changed.emit(engine.settings.pack())
            self.notification.emit(str(exc))

    @Slot()
    def shutdown(self):
        if self.engine is None or self.stop_at is not None:
            return
        self.stop_at = monotonic() + 12
        if self.external:
            self.external.cancel.set()
        if self.bot:
            self.bot.close()
            self.bot = None
        self.lan_timer.stop()
        for futures in self.engine.lan_reads.values():
            for future in futures:
                future.cancel()
        self.engine.lan_reads.clear()
        self.stream_timer.stop()
        self._cancel_search()
        self.cancel_creation.set()
        if self.activity_executor is not None:
            self.activity_executor.shutdown(wait=False, cancel_futures=True)
        if self.network_executor is not None:
            self.network_executor.shutdown(wait=False, cancel_futures=True)
        self.close_tv()
        for server in (self.web, self.stream):
            if server:
                server.close()
        self.web = self.stream = None
        try:
            self.engine.begin_shutdown()
            self.timer.setInterval(100)
        except Exception as exc:
            self.notification.emit(f"Ошибка сохранения при выходе. {exc}")
            self._finish()

    def _finish(self, checkpoint=False):
        self.timer.stop()
        try:
            self.engine.close()
            self.checkpoint_saved.emit(checkpoint)
        finally:
            self.engine = None
            self.stopped.emit()
