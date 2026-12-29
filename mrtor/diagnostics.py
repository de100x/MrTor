"""Passive diagnostics: observe only this session and the current process."""
from collections import Counter
from ipaddress import ip_address, ip_network
import socket

import libtorrent as lt
import psutil

SHARED = ip_network("100.64.0.0/10")
PRIVATE = tuple(map(ip_network, ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")))


def address(value):
    addr = ip_address(str(value).split("%")[0])
    return getattr(addr, "ipv4_mapped", None) or addr


def public(addr):
    return addr.is_global and not addr.is_multicast and not addr.is_reserved


def wan_status(value, external):
    if not value.strip():
        return "missing"
    try:
        wan = ip_address(value.strip())
    except ValueError:
        return "invalid"
    if wan.version != 4:
        return "invalid"
    if wan in SHARED:
        return "shared"
    if any(wan in network for network in PRIVATE):
        return "private"
    if not public(wan):
        return "invalid"
    if external and str(wan) != external:
        return "different"
    return "public"


def bindings(port):
    """Match the process's bound sockets to the session port, excluding outbound TCP."""
    found = set()
    routed = set()
    try:
        sockets = psutil.Process().net_connections(kind="inet")
        for conn in sockets:
            if not conn.laddr or conn.laddr.port != port:
                continue
            if conn.type == socket.SOCK_STREAM and conn.status != psutil.CONN_LISTEN:
                continue
            if conn.type == socket.SOCK_DGRAM and conn.raddr:
                continue
            addr = address(conn.laddr.ip)
            protocol = "TCP" if conn.type == socket.SOCK_STREAM else "UDP"
            found.add((addr.version, protocol))
            if public(addr):
                routed.add(addr.version)
            elif addr.is_unspecified:
                for entries in psutil.net_if_addrs().values():
                    for entry in entries:
                        if entry.family == conn.family and public(address(entry.address)):
                            routed.add(addr.version)
    except (OSError, ValueError, psutil.Error, NotImplementedError):
        return None, None
    return found, routed


class Monitor:
    def __init__(self):
        self.mappings = {}
        self.external = {}
        self.incoming = Counter()

    def observe(self, event):
        if isinstance(event, lt.incoming_connection_alert):
            addr = address(event.endpoint[0])
            self.incoming[addr.version, public(addr), str(event.socket_type).upper()] += 1
        elif isinstance(event, lt.external_ip_alert):
            addr = address(event.external_address)
            if public(addr):
                if addr.version in self.external and self.external[addr.version] != str(addr):
                    self.incoming.clear()
                    self.mappings.clear()
                self.external[addr.version] = str(addr)
        elif isinstance(event, (lt.portmap_alert, lt.portmap_error_alert)):
            method = "UPnP" if event.map_transport == lt.portmap_transport.upnp else "NAT-PMP"
            if isinstance(event, lt.portmap_error_alert):
                self.mappings[method, event.mapping] = ("", 0, event.error.value())
            else:
                self.mappings[method, event.mapping] = (str(event.map_protocol).upper(), event.external_port, None)

    def report(self, engine, reset=False):
        if reset:
            self.incoming.clear()
        session, cfg = engine.session, engine.settings
        current = session.get_settings()
        port = session.listen_port()
        sockets, routed = bindings(port)
        return dict(port=port, configured=cfg.port, listening=session.is_listening(),
                    sockets=sockets, routed=routed, external=self.external.copy(),
                    incoming=dict(self.incoming), mappings=self.mappings.copy(),
                    enabled={"UPnP": current["enable_upnp"], "NAT-PMP": current["enable_natpmp"]},
                    ipv6=cfg.listen_ipv6, peers6=cfg.peers_ipv6, vpn=bool(cfg.vpn_interface),
                    blocked=bool(cfg.vpn_interface and not engine.tunnel), error=engine.listen_error,
                    quota=engine.quota_paused, usage=engine.quota_usage, caps=(cfg.daily_mib, cfg.monthly_mib))
