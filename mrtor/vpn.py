"""Windows adapter identity, local route checks and a fail-closed libtorrent gate."""
import ctypes
from dataclasses import dataclass
from ipaddress import IPv4Address
import re
from threading import Event, Lock, Thread
from uuid import UUID

from PySide6.QtNetwork import QNetworkInterface

TUNNEL = re.compile(r"vpn|wireguard|wintun|tailscale|tun\d*|tap-windows|proton|mullvad|nordlynx|amnezia|zerotier", re.I)
ROUTES = ("1.1.1.1", "8.8.8.8", "149.112.112.112", "208.67.222.222")


@dataclass(frozen=True)
class Adapter:
    uid: str
    label: str
    index: int
    address: str


def interface_id(index):
    api = ctypes.windll.iphlpapi
    luid = ctypes.c_uint64()
    guid = (ctypes.c_ubyte * 16)()
    if api.ConvertInterfaceIndexToLuid(index, ctypes.byref(luid)):
        raise OSError("Interface LUID")
    if api.ConvertInterfaceLuidToGuid(ctypes.byref(luid), ctypes.byref(guid)):
        raise OSError("Interface GUID")
    return str(UUID(bytes_le=bytes(guid)))


def best_route(destination):
    # GetBestInterface reads the local route table. No probe packets are sent.
    index = ctypes.c_uint32()
    ip = ctypes.c_uint32(int.from_bytes(IPv4Address(destination).packed, "little"))
    if ctypes.windll.iphlpapi.GetBestInterface(ip, ctypes.byref(index)):
        raise OSError("IPv4 route")
    return index.value


def adapters():
    flags = QNetworkInterface.InterfaceFlag
    kinds = QNetworkInterface.InterfaceType
    for nic in QNetworkInterface.allInterfaces():
        if nic.flags() & flags.IsLoopBack or nic.type() == kinds.Wifi:
            continue
        label = nic.humanReadableName()
        if nic.type() not in (kinds.Ppp, kinds.Virtual) and not TUNNEL.search(label + " " + nic.name()):
            continue
        try:
            uid = interface_id(nic.index())
        except (AttributeError, OSError):
            continue
        address = ""
        if nic.flags() & flags.IsUp and nic.flags() & flags.IsRunning:
            for entry in nic.addressEntries():
                ip = entry.ip().toIPv4Address()
                if ip:
                    addr = IPv4Address(ip)
                    if not (addr.is_link_local or addr.is_loopback or addr.is_multicast or addr.is_reserved):
                        address = str(addr)
                        break
        yield Adapter(uid, label, nic.index(), address)


def probe(uid):
    try:
        for nic in adapters():
            if nic.uid == uid and nic.address and all(best_route(ip) == nic.index for ip in ROUTES):
                return nic
    except Exception:
        # Adapter removal can invalidate the enumeration itself.
        pass
    return None


def policy(adapter, port):
    ip = adapter.address if adapter else ""
    restrictive = {"enable_lsd": False, "enable_upnp": False, "enable_natpmp": False,
                   "listen_system_port_fallback": False, "enable_ip_notifier": False,
                   "outgoing_interfaces": ip or "127.0.0.1",
                   "listen_interfaces": f"{ip}:{port}" if ip else ""}
    if not ip:
        restrictive.update(enable_dht=False, enable_outgoing_tcp=False, enable_incoming_tcp=False,
                           enable_outgoing_utp=False, enable_incoming_utp=False, dht_bootstrap_nodes="")
    return restrictive


class Guard:
    """The monitor may revoke access independently. Only the engine can resume."""
    def __init__(self, uid, session):
        self.uid = uid
        self.session = session
        self.active = None
        self.candidate = None
        self.lock = Lock()
        self.stop = Event()
        self.thread = Thread(target=self.watch, daemon=True, name="MrTor-VPN")
        session.pause()
        self.thread.start()

    def watch(self):
        while not self.stop.wait(0.25):
            with self.lock:
                if self.active and probe(self.uid) != self.active:
                    self.block()

    def block(self):
        self.active = self.candidate = None
        self.session.pause()
        self.session.apply_settings(policy(None, 0))

    def refresh(self, settings, on_block):
        with self.lock:
            current = probe(self.uid)
            if self.active and current != self.active:
                self.block()
            if self.active:
                return self.active
            on_block()
            if current and current == self.candidate:
                self.session.apply_settings(settings(current))
                if probe(self.uid) == current:
                    self.active = current
                    self.session.resume()
                    return current
                self.block()
            self.candidate = current
            return None

    def close(self):
        self.stop.set()
        self.thread.join()
        with self.lock:
            self.block()

_TEXT = {
    "ru": "VPN · Kill Switch|Без защиты VPN|VPN · привязка активна|VPN · сеть заблокирована|Недоступно в режиме VPN|Дождитесь завершения сетевых операций|Выберите адаптер VPN с полным туннелем IPv4. При потере маршрута раздачи приостанавливаются до восстановления. В этом режиме отключены IPv6, RSS, поиск, обновления, внешние API, LAN, ТВ и доступ к WebUI из сети.",
    "en": "VPN · Kill Switch|VPN protection off|VPN · bound|VPN · network blocked|Unavailable in VPN mode|Wait for network tasks to finish|Choose a full-tunnel IPv4 VPN adapter. Transfers pause until routing recovers. This mode disables IPv6, RSS, search, updates, external APIs, LAN, casting and remote WebUI access.",
    "de": "VPN · Kill Switch|VPN-Schutz aus|VPN · gebunden|VPN · Netzwerk gesperrt|Im VPN-Modus nicht verfügbar|Netzwerkvorgänge abwarten|IPv4-VPN mit vollständigem Tunnel wählen. Bei Routenausfall pausieren Transfers bis zur Wiederherstellung. IPv6, RSS, Suche, Updates, externe APIs, LAN, TV und WebUI-Fernzugriff sind deaktiviert.",
    "es": "VPN · Kill Switch|Protección VPN desactivada|VPN · vinculada|VPN · red bloqueada|No disponible en modo VPN|Espera a que terminen las tareas de red|Elige una VPN IPv4 de túnel completo. Las transferencias se pausan hasta recuperar la ruta. Se desactivan IPv6, RSS, búsqueda, actualizaciones, API externas, LAN, TV y acceso remoto a WebUI.",
    "fr": "VPN · Kill Switch|Protection VPN désactivée|VPN · interface liée|VPN · réseau bloqué|Indisponible en mode VPN|Attendez la fin des opérations réseau|Choisissez un VPN IPv4 à tunnel complet. Les transferts sont suspendus jusqu’au retour de la route. IPv6, RSS, recherche, mises à jour, API externes, LAN, TV et accès distant à WebUI sont désactivés.",
    "it": "VPN · Kill Switch|Protezione VPN disattivata|VPN · interfaccia associata|VPN · rete bloccata|Non disponibile in modalità VPN|Attendi la fine delle operazioni di rete|Scegli una VPN IPv4 con tunnel completo. I trasferimenti si fermano fino al ripristino del percorso. IPv6, RSS, ricerca, aggiornamenti, API esterne, LAN, TV e accesso remoto a WebUI sono disattivati.",
    "pt-BR": "VPN · Kill Switch|Proteção VPN desativada|VPN · vinculada|VPN · rede bloqueada|Indisponível no modo VPN|Aguarde o fim das operações de rede|Selecione uma VPN IPv4 com túnel completo. As transferências pausam até a rota voltar. IPv6, RSS, busca, atualizações, APIs externas, LAN, TV e acesso remoto à WebUI ficam desativados.",
    "pl": "VPN · Kill Switch|Ochrona VPN wyłączona|VPN · powiązano|VPN · sieć zablokowana|Niedostępne w trybie VPN|Poczekaj na zakończenie operacji sieciowych|Wybierz kartę VPN z pełnym tunelem IPv4. Transfery czekają na powrót trasy. Tryb wyłącza IPv6, RSS, wyszukiwanie, aktualizacje, zewnętrzne API, LAN, TV i zdalny dostęp do WebUI.",
    "tr": "VPN · Kill Switch|VPN koruması kapalı|VPN · bağlandı|VPN · ağ engellendi|VPN modunda kullanılamaz|Ağ işlemlerinin bitmesini bekleyin|Tam tünelli IPv4 VPN bağdaştırıcısı seçin. Aktarımlar rota geri gelene kadar duraklar. IPv6, RSS, arama, güncellemeler, harici API’ler, LAN, TV ve uzaktan WebUI erişimi devre dışı kalır."
}


def labels(language):
    return _TEXT.get(language, _TEXT["en"]).split("|")

