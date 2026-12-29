"""Source metadata, revision approval and local session policies."""
from dataclasses import replace
from datetime import date
from hashlib import sha256
from pathlib import Path
import re
import json
from .threat_text import describe
from .threats import Report, checked_file
import subprocess
import sys
from urllib.parse import urlsplit

import libtorrent as lt

from .automation import read_torrent
from .postprocess import safe_relative


def comment_url(text):
    for url in re.findall(r"""https?://[^\s<>"'\\\x00-\x1f]+""", text or "", re.I):
        url = url.rstrip(".,;)]}")
        try:
            parts = urlsplit(url)
            if (parts.hostname and parts.username is None and len(url) <= 4096
                    and not parts.path.lower().endswith((".torrent", "/announce"))):
                _ = parts.port
                return url
        except ValueError:
            continue
    return ""


def source_page(data):
    try:
        meta = lt.bdecode(data)
        for key in (b"source-url", b"website", b"publisher-url.utf-8", b"publisher-url",
                    b"comment.utf-8", b"comment", b"source", b"url"):
            value = meta.get(key) or meta.get(b"info", {}).get(key)
            if isinstance(value, bytes) and (link := comment_url(value.decode("utf8", "replace"))):
                return link
    except (RuntimeError, ValueError, AttributeError):
        pass
    return ""


def scan_files(folder, paths):
    if sys.platform != "win32" or not paths:
        return "Антивирусная проверка недоступна"
    import winreg
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion") as reg:
        exe = Path(winreg.QueryValueEx(reg, "ProgramFilesDir")[0]) / "Windows Defender" / "MpCmdRun.exe"
    if not exe.is_file():
        return "Антивирусная проверка недоступна"
    for name in paths:
        file = checked_file(folder, name)
        result = subprocess.run([str(exe), "-Scan", "-ScanType", "3", "-File", str(file), "-DisableRemediation"],
                                cwd=exe.parent, creationflags=subprocess.CREATE_NO_WINDOW,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3600)
        if result.returncode:
            return "Проверка не пройдена. Откройте журнал Microsoft Defender"
    return "Проверка Defender завершена без ошибок"


class RevisionSupport:
    def feed_key(self, url, item):
        row = self.store.db.execute("SELECT key FROM feed_origin WHERE feed=? AND item=?", (url, item)).fetchone()
        return row[0] if row else None

    def revision(self, key):
        if key in self.source_paths:
            data = read_torrent(self.source_paths[key])
        else:
            row = self.store.db.execute("SELECT candidate FROM feed_origin WHERE key=?", (key,)).fetchone()
            data = row[0] if row else None
        if not data or not self.compare_data(key, data):
            raise ValueError("Состав раздачи совпадает")
        return data

    def differences(self, key):
        data = self.revision(key)
        record = self.records[key]
        old = lt.torrent_info(record.source) if record.source_type == "torrent" else self.handles[key].torrent_file()
        before = dict(self._manifest(old))
        after = dict(self._manifest(lt.torrent_info(data)))
        lines = []
        for path in sorted(before.keys() | after.keys()):
            if path not in before:
                lines.append(f"+ {path}  ({after[path]:,})")
            elif path not in after:
                lines.append(f"− {path}  ({before[path]:,})")
            elif before[path] != after[path]:
                lines.append(f"~ {path}  ({before[path]:,} → {after[path]:,})")
        return key, sha256(data).digest(), record.name, "\n".join(lines)

    def update_revision(self, key, digest):
        data = self.revision(key)
        old = self.records[key]
        if sha256(data).digest() != digest:
            raise ValueError("Источник изменился. Сравните заново")
        if (key in self.scans or self.merge_job or key in self.file_deletions or key in self.renaming
                or key in self.moves_in_progress or old.move_target or self.is_streaming(key)
                or old.completion.pending or key in self.awaiting_metadata):
            raise ValueError("Дождитесь завершения операций с файлами")
        params = self._source_params("torrent", data)
        keys = self._hashes(params)
        if (not keys or set(keys).intersection(self.records) or
                any(set(keys).intersection(self._keys(h.info_hashes())) for h in self.handles.values())):
            raise ValueError("Эта раздача уже в списке")
        handle = self.handles[key]
        original_info = handle.torrent_file()
        old_files = original_info.orig_files()
        priorities = handle.get_file_priorities()
        previous = {old_files.file_path(i): i for i in range(old_files.num_files())}
        files = params.ti.orig_files()
        renamed, wanted = {}, []
        for i in range(files.num_files()):
            j = previous.get(files.file_path(i))
            wanted.append(priorities[j] if j is not None else 4)
            if j in old.completion.renamed:
                renamed[i] = old.completion.renamed[j]
        params.file_priorities = wanted
        updated = replace(old, key=keys[0], name=params.ti.name(), source=data, source_type="torrent",
                          resume=None, pending_metadata=False, completion=replace(old.completion, renamed=renamed))
        paths = self._file_paths(params.ti, renamed)
        if any(files.file_flags(i) & lt.file_storage.flag_symlink for i in range(files.num_files())):
            raise ValueError("Новый файл уже существует или путь небезопасен")
        if len(set(p.casefold() for p in paths)) != len(paths):
            raise ValueError("Конфликт имён файлов")
        known = set(self.file_paths[key])
        for name in paths:
            path = Path(old.path) / safe_relative(name)
            if path.resolve() != path or (path.exists() and name not in known):
                raise ValueError("Новый файл уже существует или путь небезопасен")
        self._check_disk(updated, params.ti, wanted, active=self.active - {key})
        source = self.source_paths.get(key)
        previous_paths = self.file_paths.pop(key)
        try:
            self._register(updated, params)
            self.store.insert(updated, replacing=key)
        except Exception:
            self.file_paths[key] = previous_paths
            if updated.key in self.handles:
                self.session.remove_torrent(self.handles[updated.key])
                self._detach(updated.key)
                self.file_paths.pop(updated.key, None)
            raise
        self.session.remove_torrent(handle)
        self._detach(key)
        self.records.pop(key)
        for cache in (self.source_paths, self.source_stats, self.source_changes, self.pages, self.eta_rates):
            cache.pop(key, None)
        self.scanned.discard(key)
        self.clear_report(key)
        self.records[updated.key] = updated
        if source:
            self.source_paths[updated.key] = source
        self.handles[updated.key].force_recheck()
        self.store.event(updated.key, "Версия раздачи обновлена")
        if self.store.db.execute("SELECT 1 FROM feed_origin WHERE key=?", (updated.key,)).fetchone():
            self._mark_rss(keys)
        self.notify("Версия раздачи обновлена")

    def check_quota(self):
        day = date.today().isoformat()
        level = 0
        if self.settings.daily_mib or self.settings.monthly_mib:
            daily, monthly = self.store.db.execute(
                "SELECT coalesce(sum(CASE WHEN day=? THEN downloaded+uploaded ELSE 0 END),0), "
                "coalesce(sum(downloaded+uploaded),0) FROM traffic_day WHERE day BETWEEN ? AND ?",
                (day, day[:8]+"01", day)).fetchone()
            self.quota_usage = (daily, monthly)
            for used, cap in ((daily, self.settings.daily_mib), (monthly, self.settings.monthly_mib)):
                if cap:
                    ratio = used / (cap * 1048576)
                    level = max(level, 2 if ratio >= 1 else 1 if ratio >= .8 else 0)
        if level != self.quota_level and level:
            self.notify("Лимит трафика исчерпан. Очередь приостановлена" if level == 2
                        else "Использовано не менее 80% лимита трафика")
        self.quota_level = level
        self.quota_paused = level == 2

    def load_reports(self):
        for key in self.records:
            data = self.store.get("scan:" + key)
            if data:
                self.reports[key] = {source: tuple(map(tuple, entries))
                                     for source, entries in json.loads(data).items()}

    def clear_report(self, key):
        self.scanned.discard(key)
        self.reports.pop(key, None)
        with self.store.db:
            self.store.db.execute("DELETE FROM config WHERE key=?", ("scan:" + key,))

    def findings(self, key):
        return tuple(entry for group in self.reports.get(key, {}).values() for entry in group)

    def risk(self, key):
        return max((entry[0] for entry in self.findings(key)), default=0)

    def poll_scans(self):
        for key, job in list(self.scans.items()):
            if job.done():
                del self.scans[key]
                source = self.scan_kinds.pop(key)
                if source == "local":
                    self.scanned.add(key)
                try:
                    result = job.result()
                except Exception:
                    result = Report(((2, 9, "VirusTotal" if source != "local" else "MrTor"),))
                reports = self.reports.setdefault(key, {})
                previous = reports.get(source, ())
                if result.level == 2 and any(item[0] == 3 for item in previous):
                    reports[source] = tuple(item for item in previous if item[0] == 3) + result.findings
                else:
                    reports[source] = result.findings
                self.store.set("scan:" + key, json.dumps(reports))
                message = describe(result.findings, self.settings.language)
                if self.defender_blocked(key) and self.is_streaming(key):
                    self.stop_playback()
                if self.risk(key) == 3:
                    self.change(key, "pause")
                self.store.event(key, message[:2048])
                if result.message:
                    self.notify(result.message)
                if result.level or source != "local":
                    self.notify(self.records[key].name + " · " + message.splitlines()[0])
