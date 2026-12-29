"""One receiver, one torrent file, one temporary HTTP endpoint."""
import asyncio
from dataclasses import dataclass
from ipaddress import ip_address
import socket
from urllib.parse import urlsplit
from uuid import UUID
from xml.sax.saxutils import escape
from time import monotonic, sleep

from aiohttp import ClientSession, ClientTimeout
from async_upnp_client.client import HttpResponse, UpnpRequester
from async_upnp_client.client_factory import UpnpFactory
from async_upnp_client.profiles.dlna import DmrDevice
from async_upnp_client.search import async_search
from zeroconf import IPVersion, ServiceStateChange
from zeroconf.asyncio import AsyncServiceBrowser, AsyncZeroconf

from .lan import local
from .web import LocalServer, StreamHandler


def receiver_ip(address):
    if ip_address(address).is_loopback:
        raise ValueError("LAN IPv4")
    return local(address)


def source_ip(peer):
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as route:
        route.connect((receiver_ip(peer), 9))
        return receiver_ip(route.getsockname()[0])


@dataclass(frozen=True)
class Receiver:
    protocol: str
    name: str
    ip: str
    endpoint: str


class TVHandler(StreamHandler):
    def do_GET(self):
        if self.path != self.server.path:
            self.reply(404)
            return
        super().do_GET()

    do_HEAD = do_GET

    def send_header(self, keyword, value):
        if keyword == "Cross-Origin-Resource-Policy":
            value = "cross-origin"
        if keyword == "Accept-Ranges":
            super().send_header("Access-Control-Allow-Origin", "*")
            super().send_header("transferMode.dlna.org", "Streaming")
            super().send_header("contentFeatures.dlna.org", "DLNA.ORG_OP=01;DLNA.ORG_CI=0;DLNA.ORG_FLAGS=01700000000000000000000000000000")
        super().send_header(keyword, value)

    def do_OPTIONS(self):
        if self.path != self.server.path:
            self.reply(404)
        elif self.checked_host():
            self.reply(204, headers=(("Access-Control-Allow-Origin", "*"),
                                     ("Access-Control-Allow-Methods", "GET, HEAD, OPTIONS"),
                                     ("Access-Control-Allow-Headers", "Range, Content-Type")))


class TVServer(LocalServer):
    def __init__(self, address, peer, media, dispatch):
        self.peer = peer
        self.path = "/play/" + media.token
        super().__init__(address, 0, TVHandler, dispatch)

    def verify_request(self, request, address):
        return address[0] == self.peer


def same_device(url, peer):
    target = urlsplit(url)
    return (target.scheme == "http" and target.hostname == peer and target.username is None
            and target.password is None and not target.fragment and target.netloc in
            (peer, f"{peer}:{target.port}"))



async def find_dlna():
    found = {}

    async def on_reply(headers):
        try:
            ip = receiver_ip(headers["_host"])
            url = headers["location"]
            if same_device(url, ip):
                found[ip] = Receiver("DLNA", headers.get("server", "TV")[:55], ip, url)
        except (ValueError, KeyError):
            return

    await async_search(on_reply, timeout=4, search_target="urn:schemas-upnp-org:device:MediaRenderer:1")
    return list(found.values())


async def find_cast():
    service = "_googlecast._tcp.local."
    zc = AsyncZeroconf(ip_version=IPVersion.V4Only)
    names = set()

    def changed(zeroconf, service_type, name, state_change):
        if state_change == ServiceStateChange.Removed:
            names.discard(name)
        elif len(names) < 64:
            names.add(name)

    try:
        browser = AsyncServiceBrowser(zc.zeroconf, service, handlers=[changed])
        try:
            await asyncio.sleep(4)
            infos = await asyncio.gather(*(zc.async_get_service_info(service, name, 1500)
                                           for name in tuple(names)), return_exceptions=True)
        finally:
            await browser.async_cancel()
    finally:
        await zc.async_close()
    found = []
    for info in infos:
        if not info or isinstance(info, Exception) or not info.port:
            continue
        try:
            uid = UUID(info.properties[b"id"].decode())
            name = (info.properties.get(b"fn") or b"Chromecast").decode(errors="replace")[:60]
            for ip in info.parsed_addresses(IPVersion.V4Only):
                found.append(Receiver("Chromecast", name, receiver_ip(ip), f"{uid}/{info.port}"))
        except (KeyError, ValueError, AttributeError):
            continue
    return found


async def discover():
    groups = await asyncio.gather(find_dlna(), find_cast(), return_exceptions=True)
    if all(isinstance(group, Exception) for group in groups):
        raise groups[0]
    return [item for group in groups if isinstance(group, list) for item in group]


class DeviceHTTP(UpnpRequester):
    def __init__(self, peer):
        self.peer = peer

    async def async_http_request(self, http_request):
        req = http_request
        if not same_device(req.url, self.peer) or req.method not in ("GET", "POST"):
            raise ValueError("DLNA endpoint")
        async with ClientSession(timeout=ClientTimeout(total=6)) as session:
            async with session.request(req.method, req.url, headers=req.headers, data=req.body,
                                       allow_redirects=False) as response:
                body = bytearray()
                async for chunk in response.content.iter_chunked(65536):
                    body.extend(chunk)
                    if len(body) > 2**20:
                        raise ValueError("DLNA XML")
                return HttpResponse(response.status, dict(response.headers), body.decode("utf-8-sig", "replace"))


def didl(media, url):
    kind = "videoItem" if media.mime.startswith("video/") else "audioItem"
    return ('<DIDL-Lite xmlns="urn:schemas-upnp-org:metadata-1-0/DIDL-Lite/" '
            'xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:upnp="urn:schemas-upnp-org:metadata-1-0/upnp/">'
            '<item id="1" parentID="0" restricted="1">'
            f'<dc:title>{escape(media.name)}</dc:title><upnp:class>object.item.{kind}</upnp:class>'
            f'<res size="{media.size}" protocolInfo="http-get:*:{media.mime}:*">{escape(url)}</res>'
            '</item></DIDL-Lite>')


class Remote:
    def __init__(self, receiver):
        self.receiver = receiver
        self.cast = self.dmr = None
        self.url = None

    async def dlna_start(self, media, url):
        factory = UpnpFactory(DeviceHTTP(self.receiver.ip), non_strict=True)
        device = await factory.async_create_device(self.receiver.endpoint)
        player = DmrDevice(device, None)
        await player.async_set_transport_uri(url, media.name, didl(media, url))
        self.dmr = player
        await player.async_play()

    def start(self, media, url):
        device = self.receiver
        receiver_ip(device.ip)
        if device.protocol == "DLNA":
            asyncio.run(asyncio.wait_for(self.dlna_start(media, url), 20))
        else:
            import pychromecast
            uid, port = device.endpoint.split("/")
            self.cast = pychromecast.get_chromecast_from_host(
                (device.ip, int(port), UUID(uid), None, device.name), tries=1, timeout=5)
            self.cast.wait(timeout=8)
            self.cast.media_controller.play_media(url, media.mime, title=media.name, stream_type="BUFFERED")
            self.url = url
            controller = self.cast.media_controller
            deadline = monotonic() + 15
            while not controller.session_active_event.is_set() or controller.status.content_id != url:
                if monotonic() >= deadline:
                    raise TimeoutError("Chromecast")
                sleep(0.1)

    def control(self, action):
        if action not in ("pause", "play", "stop"):
            raise ValueError(action)
        if self.cast:
            try:
                if self.url and self.cast.media_controller.status.content_id == self.url:
                    getattr(self.cast.media_controller, action)()
            finally:
                if action == "stop":
                    self.cast.disconnect(timeout=3)
        elif self.dmr:
            asyncio.run(getattr(self.dmr, "async_" + action)())

