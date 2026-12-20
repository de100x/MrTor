from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path

from .i18n import LANGUAGES

PORTABLE_DOWNLOADS = "Downloads"
THEMES = (("system", "Системная"), ("light", "Светлая"), ("dark", "Тёмная"))
SEED_ACTIONS = (("pause", "Пауза"), ("super", "Суперсидирование"))


@dataclass
class Category:
    name: str
    path: str = ""
    completed: str = ""
    downloads: int = 0
    seeds: int = 0
    down: int = 0
    up: int = 0
    ratio_limit: float = 0
    seed_minutes: int = 0
    seed_action: str = "pause"
    finish_folder: str = ""
    finish_name: str = ""


@dataclass
class TagLimit:
    name: str
    down: int = 0
    up: int = 0
    ratio_limit: float = 0
    seed_minutes: int = 0
    seed_action: str = "pause"


@dataclass
class Watch:
    path: str
    category: str = ""
    delete_source: bool = False


@dataclass
class Feed:
    url: str
    minutes: int = 30
    enabled: bool = True
    name: str = ""


@dataclass
class SearchSource:
    name: str
    url: str
    api_key: str = ""
    enabled: bool = True


@dataclass
class SearchPlugin:
    name: str
    path: str
    enabled: bool = False
    python: str = ""


@dataclass
class Rule:
    include: str = ""
    exclude: str = ""
    feed: str = ""
    category: str = ""
    path: str = ""
    enabled: bool = True
    finish_folder: str = ""
    finish_name: str = ""


@dataclass
class Settings:
    download_path: str = field(default_factory=lambda: str(Path.home() / "Downloads"))
    completed_path: str = ""
    port: int = 51413
    daily_mib: int = 0
    monthly_mib: int = 0
    scan_completed: bool = False
    dht: bool = True
    pex: bool = True
    upnp: bool = True
    natpmp: bool = True
    encryption: int = 1
    downloads: int = 4
    seeds: int = 8
    down: int = 0
    up: int = 0
    alt_down: int = 2048
    alt_up: int = 512
    network_mode: str = "off"
    metered_pause: bool = True
    metered_down: int = 256
    metered_up: int = 64
    vpn_pause: bool = False
    vpn_down: int = 1024
    vpn_up: int = 256
    schedule: bool = False
    start: str = "09:00"
    end: str = "19:00"
    tray: bool = True
    autostart: bool = False
    categories: list[Category] = field(default_factory=list)
    tags: list[TagLimit] = field(default_factory=list)
    watches: list[Watch] = field(default_factory=list)
    feeds: list[Feed] = field(default_factory=list)
    search_sources: list[SearchSource] = field(default_factory=list)
    search_plugins: list[SearchPlugin] = field(default_factory=list)
    rules: list[Rule] = field(default_factory=list)
    theme: str = "dark"
    language: str = "ru"
    preallocate: bool = False
    listen_ipv6: bool = True
    peers_ipv6: bool = True
    outgoing_utp: bool = True
    ip_filter_path: str = ""
    blocked_peers: str = ""
    ratio_limit: float = 0
    seed_minutes: int = 0
    seed_action: str = "pause"
    web_enabled: bool = False
    web_host: str = "127.0.0.1"
    web_port: int = 9091
    web_allow: str = "127.0.0.1, ::1"
    web_user: str = "mrtor"
    web_password_hash: str = ""

    @classmethod
    def unpack(cls, payload: dict) -> "Settings":
        values = {key: value for key, value in payload.items() if key in cls.__dataclass_fields__}
        if not any(values.get("theme") == name for name, _ in THEMES):
            values["theme"] = cls.theme
        if not any(values.get("language") == name for name, _ in LANGUAGES):
            values["language"] = cls.language
        for key, kind in (("categories", Category), ("tags", TagLimit), ("watches", Watch),
                          ("feeds", Feed), ("rules", Rule), ("search_sources", SearchSource),
                          ("search_plugins", SearchPlugin)):
            values[key] = [kind(**item) for item in values.get(key, [])]
        return cls(**values)

    def pack(self) -> dict:
        return asdict(self)

    def category(self, name: str) -> Category:
        return next((item for item in self.categories if item.name == name), Category(name))

    def scheduled_now(self, now: datetime | None = None) -> bool:
        if not self.schedule:
            return False
        current = (now or datetime.now()).strftime("%H:%M")
        if self.start == self.end:
            return True
        if self.start < self.end:
            return self.start <= current < self.end
        return current >= self.start or current < self.end
