import json
import sqlite3
from contextlib import closing
from dataclasses import asdict, dataclass, field
from pathlib import Path
from tempfile import NamedTemporaryFile

from .config import PORTABLE_DOWNLOADS, Settings
from .i18n import system_language
from .postprocess import Completion


DATABASE = "mrtor.sqlite3"
LEGACY_DATABASE = "kil.sqlite3"


@dataclass
class Transfer:
    key: str
    name: str
    path: str
    source_type: str
    source: bytes
    category: str = ""
    tags: list[str] = field(default_factory=list)
    stopped: bool = False
    position: int = 0
    resume: bytes | None = None
    moved: bool = False
    move_target: str = ""
    preallocate: bool = False
    pending_metadata: bool = False
    priority: int = 0
    sequential: bool = False
    completion: Completion = field(default_factory=Completion)


class Storage:
    def __init__(self, profile: Path, portable_root: Path | None = None):
        self.portable_root = portable_root
        profile.mkdir(parents=True, exist_ok=True)
        database = profile / DATABASE
        previous = profile / LEGACY_DATABASE
        if not database.exists() and previous.is_file():
            self._copy_database(previous, database)
        self.db = sqlite3.connect(database)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode = WAL")
        self.db.execute("PRAGMA foreign_keys = ON")
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS config (key TEXT PRIMARY KEY, value BLOB NOT NULL);
            CREATE TABLE IF NOT EXISTS feed_origin (
                feed TEXT, item TEXT, key TEXT, candidate BLOB, PRIMARY KEY(feed,item));
            CREATE TABLE IF NOT EXISTS torrent_sources (key TEXT PRIMARY KEY, path TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS transfers (
                key TEXT PRIMARY KEY, name TEXT NOT NULL, path TEXT NOT NULL,
                source_type TEXT NOT NULL, source BLOB NOT NULL,
                category TEXT NOT NULL, tags TEXT NOT NULL, stopped INTEGER NOT NULL,
                position INTEGER NOT NULL, resume BLOB, moved INTEGER NOT NULL,
                move_target TEXT NOT NULL, preallocate INTEGER NOT NULL DEFAULT 0,
                pending_metadata INTEGER NOT NULL DEFAULT 0, priority INTEGER NOT NULL DEFAULT 0,
                sequential INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS history (
                id INTEGER PRIMARY KEY, transfer TEXT REFERENCES transfers(key) ON DELETE CASCADE,
                created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, message TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS history_transfer ON history(transfer, id);
            CREATE TABLE IF NOT EXISTS seen (
                scope TEXT NOT NULL, item TEXT NOT NULL, PRIMARY KEY(scope, item)
            );
            CREATE TABLE IF NOT EXISTS traffic_day (
                day TEXT PRIMARY KEY, downloaded INTEGER NOT NULL, uploaded INTEGER NOT NULL,
                seconds REAL NOT NULL
            );
        """)
        with self.db:
            columns = {row["name"] for row in self.db.execute("PRAGMA table_info(transfers)")}
            if "preallocate" not in columns:
                self.db.execute("ALTER TABLE transfers ADD COLUMN preallocate INTEGER NOT NULL DEFAULT 0")
            if "pending_metadata" not in columns:
                self.db.execute("ALTER TABLE transfers ADD COLUMN pending_metadata INTEGER NOT NULL DEFAULT 0")
            for column in ("priority", "sequential"):
                if column not in columns:
                    self.db.execute(f"ALTER TABLE transfers ADD COLUMN {column} INTEGER NOT NULL DEFAULT 0")
            if "completion" not in columns:
                self.db.execute("ALTER TABLE transfers ADD COLUMN completion TEXT NOT NULL DEFAULT '{}'")

    @staticmethod
    def _copy_database(previous: Path, database: Path):
        with NamedTemporaryFile(dir=database.parent, prefix="mrtor-", suffix=".sqlite3", delete=False) as temporary:
            staged = Path(temporary.name)
        try:
            with closing(sqlite3.connect(previous.resolve().as_uri() + "?mode=ro", uri=True)) as source:
                with closing(sqlite3.connect(staged)) as target:
                    source.backup(target)
            staged.replace(database)
        finally:
            staged.unlink(missing_ok=True)

    def get(self, key: str, fallback=None):
        row = self.db.execute("SELECT value FROM config WHERE key=?", (key,)).fetchone()
        return row[0] if row else fallback

    def set(self, key: str, value):
        with self.db:
            self.db.execute("REPLACE INTO config VALUES (?, ?)", (key, value))

    def settings(self) -> Settings:
        saved = json.loads(self.get("settings", "{}"))
        if "language" not in saved:
            saved["language"] = system_language()
            self.set("settings", json.dumps(saved, ensure_ascii=False))
        if self.portable_root is not None:
            saved.setdefault("download_path", PORTABLE_DOWNLOADS)
        self._convert_settings_paths(saved, self._decode_path)
        return Settings.unpack(saved)

    def save_settings(self, settings: Settings):
        packed = settings.pack()
        self._convert_settings_paths(packed, self.encode_path)
        self.set("settings", json.dumps(packed, ensure_ascii=False))

    @staticmethod
    def _convert_settings_paths(values, convert):
        for key in ("download_path", "completed_path", "ip_filter_path"):
            if key in values:
                values[key] = convert(values[key])
        for section, keys in (("categories", ("path", "completed")), ("rules", ("path",)),
                              ("watches", ("path",)), ("search_plugins", ("path", "python"))):
            for item in values.get(section, ()):
                for key in keys:
                    if key in item:
                        item[key] = convert(item[key])

    def _decode_path(self, value: str) -> str:
        if not value or self.portable_root is None:
            return value
        path = Path(value).expanduser()
        return str(path if path.is_absolute() else self.portable_root / path)

    def encode_path(self, value: str) -> str:
        if not value or self.portable_root is None:
            return value
        path = Path(self._decode_path(value)).resolve()
        try:
            return path.relative_to(self.portable_root).as_posix()
        except ValueError:
            return str(path)

    def transfers(self) -> list[Transfer]:
        records = []
        for row in self.db.execute("SELECT * FROM transfers ORDER BY position, rowid"):
            values = dict(row)
            values["tags"] = json.loads(values["tags"])
            values["stopped"] = bool(values["stopped"])
            values["moved"] = bool(values["moved"])
            values["preallocate"] = bool(values["preallocate"])
            values["pending_metadata"] = bool(values["pending_metadata"])
            values["sequential"] = bool(values["sequential"])
            values["path"] = self._decode_path(values["path"])
            values["move_target"] = self._decode_path(values["move_target"])
            values["completion"] = Completion.unpack(json.loads(values["completion"]))
            records.append(Transfer(**values))
        return records

    def insert(self, record: Transfer, replacing=None):
        with self.db:
            self.db.execute("""INSERT INTO transfers (key, name, path, source_type, source, category, tags,
                stopped, position, resume, moved, move_target, preallocate, pending_metadata, priority, sequential, completion)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""", (
                record.key, record.name, self.encode_path(record.path), record.source_type, record.source,
                record.category, json.dumps(record.tags, ensure_ascii=False), record.stopped,
                record.position, record.resume, record.moved, self.encode_path(record.move_target),
                record.preallocate, record.pending_metadata, record.priority, record.sequential,
                json.dumps(asdict(record.completion), ensure_ascii=False),
            ))

            if replacing:
                self.db.execute("UPDATE torrent_sources SET key=? WHERE key=?", (record.key, replacing))
                self.db.execute("UPDATE feed_origin SET key=?, candidate=NULL WHERE key=?", (record.key, replacing))
                self.db.execute("UPDATE history SET transfer=? WHERE transfer=?", (record.key, replacing))
                self.db.execute("DELETE FROM transfers WHERE key=?", (replacing,))

    def update(self, record: Transfer):
        with self.db:
            self.db.execute("""UPDATE transfers SET name=?, path=?, category=?, tags=?,
                            stopped=?, moved=?, move_target=?, priority=?, sequential=?, completion=? WHERE key=?""", (
                record.name, self.encode_path(record.path), record.category, json.dumps(record.tags, ensure_ascii=False),
                record.stopped, record.moved, self.encode_path(record.move_target), record.priority, record.sequential,
                json.dumps(asdict(record.completion), ensure_ascii=False), record.key,
            ))

    def write_resume(self, key: str, payload: bytes, *, pending_metadata=False):
        with self.db:
            self.db.execute("UPDATE transfers SET resume=?, pending_metadata=? WHERE key=?", (payload, pending_metadata, key))

    def reset_download(self, key: str, resume: bytes):
        with self.db:
            self.db.execute("UPDATE transfers SET stopped=1, resume=?, pending_metadata=0 WHERE key=?", (resume, key))

    def reorder(self, records: list[Transfer]):
        with self.db:
            self.db.executemany("UPDATE transfers SET position=? WHERE key=?",
                                ((index, item.key) for index, item in enumerate(records)))
        for index, item in enumerate(records):
            item.position = index

    def source_paths(self):
        return {key: Path(self._decode_path(path)) for key, path in
                self.db.execute("SELECT key,torrent_sources.path FROM torrent_sources JOIN transfers USING(key)")}

    def track_source(self, key, path):
        with self.db:
            self.db.execute("REPLACE INTO torrent_sources VALUES (?,?)", (key, self.encode_path(str(path))))

    def remove(self, key: str):
        with self.db:
            self.db.execute("DELETE FROM feed_origin WHERE key=?", (key,))
            self.db.execute("DELETE FROM torrent_sources WHERE key=?", (key,))
            self.db.execute("DELETE FROM transfers WHERE key=?", (key,))

    def event(self, key: str, message: str):
        with self.db:
            self.db.execute("INSERT INTO history (transfer, message) VALUES (?, ?)", (key, message))
            self.db.execute("""DELETE FROM history WHERE transfer=? AND id NOT IN
                            (SELECT id FROM history WHERE transfer=? ORDER BY id DESC LIMIT 100)""",
                            (key, key))

    def history(self, key: str) -> list[tuple]:
        return [tuple(row) for row in self.db.execute("""SELECT created, message FROM history
                                            WHERE transfer=? ORDER BY id DESC""", (key,))]

    def seen(self, scope: str, item: str) -> bool:
        return self.db.execute("SELECT 1 FROM seen WHERE scope=? AND item=?", (scope, item)).fetchone() is not None

    def mark(self, scope: str, item: str):
        with self.db:
            self.db.execute("INSERT OR IGNORE INTO seen VALUES (?, ?)", (scope, item))

    def record_traffic(self, day, downloaded, uploaded, seconds):
        with self.db:
            self.db.execute("""INSERT INTO traffic_day VALUES (?, ?, ?, ?)
                ON CONFLICT(day) DO UPDATE SET downloaded=downloaded+excluded.downloaded,
                uploaded=uploaded+excluded.uploaded, seconds=seconds+excluded.seconds""",
                            (day, downloaded, uploaded, seconds))

    def traffic(self, since):
        totals = tuple(self.db.execute("SELECT coalesce(sum(downloaded),0), coalesce(sum(uploaded),0) FROM traffic_day").fetchone())
        days = [tuple(row) for row in self.db.execute("SELECT * FROM traffic_day WHERE day>=? ORDER BY day", (since,))]
        return totals, days

    def close(self):
        self.db.close()
