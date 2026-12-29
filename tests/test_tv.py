import asyncio
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from unittest import TestCase
from unittest.mock import patch
from xml.etree import ElementTree as ET

from mrtor.streaming import Media
from mrtor.tv import Receiver, Remote, TVServer, discover, receiver_ip, same_device


MEDIA = Media("a"*32, "Demo & <TV>.mp4", "video/mp4", 3, 10, 8)
URL = "http://192.168.1.5:12345/play/" + MEDIA.token
AVT = "urn:schemas-upnp-org:service:AVTransport:1"
DEVICE = f"""<root xmlns="urn:schemas-upnp-org:device-1-0"><device>
<deviceType>urn:schemas-upnp-org:device:MediaRenderer:1</deviceType>
<friendlyName>Test</friendlyName><manufacturer>Test</manufacturer><modelName>Test</modelName>
<UDN>uuid:123</UDN><serviceList><service><serviceType>{AVT}</serviceType>
<serviceId>urn:upnp-org:serviceId:AVTransport</serviceId><SCPDURL>/avt</SCPDURL>
<controlURL>/control</controlURL><eventSubURL>/event</eventSubURL>
</service></serviceList></device></root>"""


def scpd():
    actions = []
    for name in ("SetAVTransportURI", "Play", "Pause", "Stop"):
        args = ["InstanceID"]
        if name == "Play":
            args.append("Speed")
        if name == "SetAVTransportURI":
            args.extend(["CurrentURI", "CurrentURIMetaData"])
        fields = "".join(f"<argument><name>{arg}</name><direction>in</direction>"
                         f"<relatedStateVariable>{'Number' if arg=='InstanceID' else 'Text'}</relatedStateVariable></argument>" for arg in args)
        actions.append(f"<action><name>{name}</name><argumentList>{fields}</argumentList></action>")
    return ('<scpd xmlns="urn:schemas-upnp-org:service-1-0"><actionList>' + "".join(actions)
            + '</actionList><serviceStateTable><stateVariable sendEvents="no"><name>Text</name>'
              '<dataType>string</dataType></stateVariable><stateVariable sendEvents="no">'
              '<name>Number</name><dataType>ui4</dataType></stateVariable></serviceStateTable></scpd>')


class Renderer(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def xml(self, text):
        data = text.encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/xml")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self.xml(DEVICE if self.path == "/device" else scpd())

    def do_POST(self):
        action = self.headers["SOAPACTION"].strip('"').split("#")[1]
        self.server.calls.append((action, ET.fromstring(self.rfile.read(int(self.headers["Content-Length"])))))
        self.xml('<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/"><s:Body>'
                 f'<u:{action}Response xmlns:u="{AVT}"/></s:Body></s:Envelope>')


class TVTests(TestCase):
    def test_dlna_control(self):
        with ThreadingHTTPServer(("127.0.0.1", 0), Renderer) as server:
            server.calls = []
            Thread(target=server.serve_forever, daemon=True).start()
            try:
                remote = Remote(Receiver("DLNA", "TV", "127.0.0.1", f"http://127.0.0.1:{server.server_port}/device"))
                asyncio.run(remote.dlna_start(MEDIA, URL))
                for action in ("pause", "play", "stop"):
                    remote.control(action)
                self.assertEqual([a for a, _ in server.calls], ["SetAVTransportURI", "Play", "Pause", "Play", "Stop"])
                body = server.calls[0][1]
                self.assertEqual(body.findtext(".//CurrentURI"), URL)
                meta = ET.fromstring(body.findtext(".//CurrentURIMetaData"))
                self.assertEqual(meta.findtext(".//{*}title"), MEDIA.name)
            finally:
                server.shutdown()

    def test_cast(self):
        device = Receiver("Chromecast", "Test", "192.168.1.6", "0"*32 + "/8009")
        with patch("pychromecast.get_chromecast_from_host") as connect:
            ctrl = connect.return_value.media_controller
            ctrl.status.content_id = URL
            remote = Remote(device)
            remote.start(MEDIA, URL)
            ctrl.play_media.assert_called_once_with(URL, MEDIA.mime, title=MEDIA.name, stream_type="BUFFERED")
            for action in ("pause", "play", "stop"):
                remote.control(action)
                getattr(ctrl, action).assert_called_once()
            connect.return_value.disconnect.assert_called_once()

    def test_stream(self):
        data = b"ABC0123456789XYZ"
        def dispatch(action, args, future):
            if action == "media":
                future.set_result(MEDIA)
            else:
                token, i = args
                self.assertEqual(token, MEDIA.token)
                future.set_result(data[i*8:i*8+8])
        server = TVServer("127.0.0.1", "127.0.0.1", MEDIA, dispatch)
        self.addCleanup(server.close)
        self.assertFalse(server.verify_request(None, ("192.168.1.22", 9000)))
        def request(method, path, headers=None):
            with_connection = HTTPConnection(*server.server_address, timeout=3)
            try:
                with_connection.request(method, path, headers=headers or {})
                response = with_connection.getresponse()
                return response.status, response.read(), response.headers
            finally:
                with_connection.close()
        self.assertEqual(request("OPTIONS", server.path)[0], 204)
        self.assertEqual(request("HEAD", server.path)[2]["Content-Length"], "10")
        status, data_out, headers = request("GET", server.path, {"Range": "bytes=3-7"})
        self.assertEqual((status, data_out, headers["Content-Range"]), (206, b"34567", "bytes 3-7/10"))
        self.assertEqual(headers["transferMode.dlna.org"], "Streaming")
        for path in ("/", "/watch/"+MEDIA.token, "/play/"+"b"*32):
            self.assertEqual(request("GET", path)[0], 404)

    def test_discovery(self):
        async def fake(callback, **kwargs):
            for host in ("192.168.1.6", "127.0.0.1", "8.8.8.8"):
                await callback({"_host": host, "location": f"http://{host}/device"})
        with patch("mrtor.tv.async_search", fake), patch("mrtor.tv.find_cast", side_effect=OSError):
            self.assertEqual([r.ip for r in asyncio.run(discover())], ["192.168.1.6"])
        self.assertFalse(same_device("http://unknown/device", "192.168.1.6"))
        with self.assertRaises(ValueError):
            receiver_ip("127.0.0.1")
