"""One foreground download at a time. Only the engine thread commits completed files."""
from contextlib import contextmanager
from datetime import date
from hashlib import sha1
import json
import os
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
from threading import Event
from time import monotonic
from urllib.parse import urljoin

import httpx

from . import download_sources as sources, threats
from .revisions import scan_files


class Job:
    def __init__(self, source, url, executable="", choice=None, folder=""):
        self.source, self.url, self.executable = source, url, executable
        self.choice, self.folder = choice, folder
        self.cancel = Event()
        self.received = self.accounted = self.total = self.rate = 0
        self.ceiling = None
        self.stage = None
        self.result = None
        self.error = ""
        self.done = False
        self.scanning = False

    def check(self):
        if self.cancel.is_set():
            raise InterruptedError()

    @contextmanager
    def response(self, url, agent=""):
        headers = {"User-Agent": agent or "MrTor/2.0", "Accept-Encoding": "identity"}
        for _ in range(6):
            self.check()
            addresses = sources.check_public(url)
            original = httpx.URL(url)
            # Connect only to an approved address, retaining TLS verification for the original host.
            host = original.raw_host.decode("ascii")
            headers["Host"] = original.netloc.decode("ascii")
            self.client.cookies.clear()
            with self.client.stream("GET", original.copy_with(host=addresses[0]), headers=headers,
                                    extensions={"sni_hostname": host}) as response:
                if response.is_redirect:
                    url = urljoin(url, response.headers["location"])
                    continue
                response.raise_for_status()
                if response.status_code != 200:
                    raise ValueError()
                yield response
                return
        raise ValueError()

    def metadata(self, url):
        data = bytearray()
        with self.response(url) as response:
            for chunk in response.iter_bytes(65536):
                self.check()
                data.extend(chunk)
                if len(data) > sources.MAX_META:
                    raise ValueError()
        return json.loads(data)

    def transfer(self):
        item = self.choice
        if not sources.supported(item) or not Path(self.folder).is_absolute():
            raise ValueError()
        folder = Path(self.folder).resolve()
        folder.mkdir(parents=True, exist_ok=True)
        self.target = folder / item.name
        if os.path.lexists(self.target):
            raise FileExistsError()
        self.stage = TemporaryDirectory(prefix=".mrtor-", dir=folder, ignore_cleanup_errors=True)
        path = Path(self.stage.name) / item.name
        digest = sha1(usedforsecurity=False) if item.digest else None
        with self.response(item.url, item.agent) as response:
            size = int(response.headers.get("content-length", 0))
            if ((item.size and size and size != item.size)
                    or "text/html" in response.headers.get("content-type", "").lower()):
                raise ValueError()
            self.total = item.size or size
            if self.total > shutil.disk_usage(folder).free:
                raise OSError()
            if self.ceiling is not None and self.total > self.ceiling:
                raise InterruptedError()
            with path.open("xb") as stream:
                for chunk in response.iter_bytes(65536):
                    self.check()
                    self.received += len(chunk)
                    if self.ceiling is not None and self.received > self.ceiling:
                        raise InterruptedError()
                    if self.total and self.received > self.total:
                        raise ValueError()
                    if not stream.tell() and chunk.startswith((b"MZ", b"\x7fELF")):
                        raise PermissionError()
                    stream.write(chunk)
                    if digest:
                        digest.update(chunk)
                    start = monotonic()
                    while self.rate and monotonic() - start < len(chunk) / (self.rate * 1024):
                        self.check()
                        self.cancel.wait(.025)
        if (not self.received or self.total and self.received != self.total
                or digest and digest.hexdigest() != item.digest.lower()):
            raise ValueError()
        self.check()
        self.scanning = True
        report = threats.scan(path.parent, [path.name], True, scan_files if self.defender else None)
        if report.level >= 2:
            raise PermissionError()
        return path

    def run(self):
        with httpx.Client(timeout=12, trust_env=False, limits=httpx.Limits(max_keepalive_connections=0)) as self.client:
            self.check()
            if self.choice is None:
                return sources.resolve(self.source, self.url, self)
            return self.transfer()

    def limits(self, engine):
        cfg = engine.settings
        if cfg.vpn_interface or engine.network_paused or engine.quota_paused:
            self.cancel.set()
        self.rate = engine.applied_speed[1] if engine.applied_speed else 0
        self.ceiling = min((self.accounted + max(0, cap * 1048576 - used)
                            for cap, used in zip((cfg.daily_mib, cfg.monthly_mib), engine.quota_usage) if cap),
                           default=None)

    def start(self, engine):
        self.defender = engine.settings.scan_completed
        self.limits(engine)
        if self.choice:
            try:
                engine._check_paths(None, Path(self.folder).resolve(), [self.choice.name])
            except (OSError, ValueError):
                self.error = "exists"
                self.done = True
                return
        self.future = engine.executor.submit(self.run)

    def poll(self, engine):
        finished = self.future.done()
        delta = self.received - self.accounted
        if delta:
            engine.store.record_traffic(date.today().isoformat(), delta, 0, 0)
            engine.traffic.external_bytes += delta
            self.accounted += delta
        if not finished:
            self.limits(engine)
            return
        try:
            self.check()
            result = self.future.result()
            if self.choice:
                engine._check_paths(None, self.target.parent, [self.target.name])
                if os.name == "nt":
                    result.rename(self.target)  # Windows refuses to replace an existing file.
                else:
                    os.link(result, self.target)
                result = self.target
            self.result = result
        except InterruptedError:
            self.error = "cancel"
        except FileExistsError:
            self.error = "exists"
        except PermissionError:
            self.error = "blocked"
        except Exception:
            self.error = "failed"
        finally:
            if self.stage:
                self.stage.cleanup()
            self.done = True
