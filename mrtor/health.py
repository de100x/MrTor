"""Read-only storage and torrent diagnostics. No network health service."""
from collections import defaultdict
from dataclasses import dataclass, field
from hashlib import sha256
import json
import os
from pathlib import Path
from shutil import disk_usage
from stat import S_ISREG
import subprocess
import sys
from time import monotonic

from .disk_space import existing_directory, _allocated
from .postprocess import safe_relative

PROBE = r"""
$ErrorActionPreference = 'Stop'
$OutputEncoding = [Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
$predictions = @(Get-CimInstance -Namespace root/wmi -ClassName MSStorageDriver_FailurePredictStatus -ErrorAction SilentlyContinue)
$drives = @(Get-CimInstance Win32_DiskDrive -ErrorAction SilentlyContinue)
$items = foreach ($d in Get-PhysicalDisk) {
    $counter = $null
    try { $counter = Get-StorageReliabilityCounter -PhysicalDisk $d } catch {}
    $disk = $null
    if ($d.UniqueId) { try { $disk = Get-Disk -UniqueId $d.UniqueId } catch {} }
    if ($null -eq $disk -and $d.SerialNumber) { try { $disk = Get-Disk -SerialNumber $d.SerialNumber } catch {} }
    $letters = @()
    $prediction = $null
    if ($null -ne $disk -and @($disk).Count -eq 1) {
        try { $letters = @(Get-Partition -DiskNumber $disk.Number | Where-Object DriveLetter | ForEach-Object { "$($_.DriveLetter):" }) } catch {}
        $pnp = ($drives | Where-Object Index -eq $disk.Number).PNPDeviceID
        if ($pnp) {
            foreach ($entry in $predictions) {
                if ($entry.Active -and ($entry.InstanceName -ieq $pnp -or $entry.InstanceName -ieq ($pnp + '_0'))) {
                    $prediction = [bool]$entry.PredictFailure
                }
            }
        }
    }
    [pscustomobject]@{ id="$($d.DeviceId)"; media="$($d.MediaType)"; state="$($d.HealthStatus)";
      volumes=$letters; predicted=$prediction; temperature=$counter.Temperature; wear=$counter.Wear;
      read=$counter.ReadErrorsUncorrected; write=$counter.WriteErrorsUncorrected; hours=$counter.PowerOnHours }
}
ConvertTo-Json -InputObject @($items) -Compress
"""


def smart():
    if sys.platform != "win32":
        return []
    try:
        shell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
        data = subprocess.check_output([str(shell), "-NonInteractive", "-NoProfile", "-Command", PROBE],
                                       timeout=15, stderr=subprocess.DEVNULL, creationflags=0x08000000)
        return json.loads(data.decode("utf-8-sig"))
    except (OSError, KeyError, ValueError, subprocess.SubprocessError):
        return []


def warning(disk):
    return (disk["predicted"] is True or disk["state"] in ("Warning", "Unhealthy")
            or (disk["wear"] or 0) >= 100 or (disk["read"] or 0) > 0 or (disk["write"] or 0) > 0)


class Stalls:
    def __init__(self):
        self.starts = {}

    def update(self, rows, now=None):
        now = monotonic() if now is None else now
        self.starts = {r.key: self.starts.get(r.key, now) for r in rows
                       if r.state in ("downloading", "metadata") and not r.complete and not r.seeds and not r.down}


def snapshot(engine, rows, stalls):
    folders = {engine.settings.download_path, engine.settings.completed_path}
    for category in engine.settings.categories:
        folders.update((category.path, category.completed))
    items = []
    now = monotonic()
    for row in rows:
        record = engine.records.get(row.key)
        if not record:
            continue
        folders.update((record.path, record.move_target))
        try:
            files = engine.details(row.key, "files") if row.state != "moving" else []
        except (RuntimeError, IndexError):
            files = None
        items.append((row, record.path, files, int(now - stalls.starts.get(row.key, now))))
    return sorted(f for f in folders if f), items


@dataclass
class Volume:
    path: str
    free: int
    total: int
    required: int = 0

    @property
    def low(self):
        return self.free < self.required or self.free < self.total * .1


@dataclass
class Report:
    count: int
    volumes: dict = field(default_factory=dict)
    disks: list = field(default_factory=list)
    unavailable: list = field(default_factory=list)
    issues: list = field(default_factory=list)
    duplicates: list = field(default_factory=list)
    verified: bool = False


def fingerprint(path, stop):
    before = path.stat()
    digest = sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            if stop.is_set():
                raise InterruptedError()
            digest.update(chunk)
    after = path.stat()
    if (before.st_size, before.st_mtime_ns, before.st_ino) != (after.st_size, after.st_mtime_ns, after.st_ino):
        raise OSError()
    return digest.digest()


def inspect(snapshot_data, stop, verify=False):
    folders, items = snapshot_data
    result = Report(len(items), verified=verify)
    mounts = {}
    groups = defaultdict(list)
    identities = set()
    for folder in folders:
        if stop.is_set():
            raise InterruptedError()
        try:
            parent, device = existing_directory(Path(folder))
            if device not in result.volumes:
                usage = disk_usage(parent)
                result.volumes[device] = Volume(parent.anchor or str(parent), usage.free, usage.total)
            mounts[folder] = device
        except (OSError, ValueError):
            result.unavailable.append(folder)
    for row, folder, files, stalled in items:
        issues = []
        if row.error or row.state == "error":
            issues.append(("error", row.error))
        if stalled >= 1800:
            issues.append(("stalled", str(stalled // 60)))
        if row.source_change:
            issues.append(("changed", ""))
        if max((f[0] for f in row.findings), default=0) >= 2:
            issues.append(("risk", ""))
        if folder not in mounts or files is None:
            issues.append(("unavailable", folder))
        elif row.state not in ("moving", "metadata"):
            device = mounts[folder]
            seen_paths = set()
            for _, relative, size, done, priority in files:
                if stop.is_set():
                    raise InterruptedError()
                if not priority:
                    continue
                try:
                    path = Path(folder) / safe_relative(relative)
                    if path in seen_paths:
                        continue
                    seen_paths.add(path)
                    if path.resolve() != path:
                        raise ValueError()
                    if not row.complete and done < size:
                        result.volumes[device].required += max(0, size - _allocated(path, device))
                        continue
                    info = path.stat(follow_symlinks=False)
                    if not S_ISREG(info.st_mode) or info.st_size != size:
                        raise ValueError()
                    identity = (info.st_dev, info.st_ino or str(path))
                    if size and identity not in identities:
                        identities.add(identity)
                        groups[size if verify else (size, path.name.casefold())].append(path)
                except (ValueError, OSError):
                    if not any(k == "missing" for k, _ in issues):
                        issues.append(("missing", relative))
        if issues:
            result.issues.append((row, issues))
    for group, files in groups.items():
        if len(files) < 2:
            continue
        if not verify:
            result.duplicates.append((group[0], files))
            continue
        by_hash = defaultdict(list)
        for path in files:
            try:
                by_hash[fingerprint(path, stop)].append(path)
            except InterruptedError:
                raise
            except OSError:
                result.unavailable.append(str(path))
        result.duplicates.extend((group, paths) for paths in by_hash.values() if len(paths) > 1)
    if not stop.is_set():
        result.disks = smart()
    return result
