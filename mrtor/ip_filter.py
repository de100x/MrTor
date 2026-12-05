from ipaddress import ip_address
import re
from pathlib import Path

import libtorrent as lt


IPV4_RANGE = re.compile(r"(\d{1,3}(?:\.\d{1,3}){3})\s*-\s*(\d{1,3}(?:\.\d{1,3}){3})$", re.ASCII)


def _ipv4(text):
    return ip_address(".".join(str(int(part)) for part in text.split(".")))


def manual_addresses(text):
    addresses = []
    for value in re.split(r"[,\s]+", text.strip()):
        if not value:
            continue
        try:
            address = ip_address(value)
            if getattr(address, "scope_id", None):
                raise ValueError
        except ValueError as exc:
            raise ValueError(f"Некорректный IP-адрес. {value}") from exc
        addresses.append(str(getattr(address, "ipv4_mapped", None) or address))
    return tuple(dict.fromkeys(addresses))


def load_ranges(path):
    if not path:
        return ()
    limit = 16 * 1024 * 1024
    with Path(path).open("rb") as stream:
        data = stream.read(limit + 1)
    if len(data) > limit:
        raise ValueError("Список IP больше 16 МиБ")
    ranges = []
    recognized = False
    for line in data.decode("utf-8-sig", errors="replace").splitlines():
        line = line.strip()
        if not line or line.startswith(("#", ";", "//")):
            continue
        columns = line.split(",", 2)
        if len(columns) >= 2 and re.fullmatch(r"[0-9]{1,3}", columns[1].strip()) and "-" in columns[0]:
            interval = IPV4_RANGE.fullmatch(columns[0].strip())
            blocked = int(columns[1].strip()) < 127
        else:
            interval = IPV4_RANGE.search(line.rsplit(":", 1)[-1].strip())
            if interval is not None and interval.start() != 0:
                interval = None
            blocked = True
        if interval is None:
            continue
        try:
            start, end = map(_ipv4, interval.groups())
        except ValueError:
            continue
        if start > end:
            continue
        recognized = True
        if blocked:
            ranges.append((int(start), int(end)))
    if not recognized:
        raise ValueError("Список IP не содержит диапазонов eMule или PeerGuardian")
    merged = []
    for start, end in sorted(ranges):
        if merged and start <= merged[-1][1] + 1:
            merged[-1] = merged[-1][0], max(end, merged[-1][1])
        else:
            merged.append((start, end))
    return tuple((str(ip_address(start)), str(ip_address(end))) for start, end in merged)


def build_filter(ranges, blocked, peers_ipv6):
    rules = lt.ip_filter()
    for start, end in ranges:
        rules.add_rule(start, end, 1)
    if not peers_ipv6:
        rules.add_rule("::", "ffff:ffff:ffff:ffff:ffff:ffff:ffff:ffff", 1)
    for address in blocked:
        rules.add_rule(address, address, 1)
    return rules
