"""Decisions page on the home network: an end-to-end encrypted proxy like the tunnel's one, but on all the interfaces and on
a fixed port (the address and the QR code stay the same). The program builds the proxy (make_proxy(host, port) -> server
already started); here only turning on, updating, turning off and addresses.

On the home network the page arrives over http: the browser does not provide native encryption (crypto.subtle), so the page
uses the same AES-256-GCM and PBKDF2 in JavaScript (cifratura.js). The data stay encrypted end-to-end."""
import time

from lingua import t

LAN_PAGE_PORT = 1235
ATTESA_PORTA_S = 3.0  # program closed and opened again right away: the previous copy leaves the port after a moment
BIND_ALL = "0.0.0.0"
FIREWALL_RULE = "LMStudioNet LAN"


def ports_to_try(wanted, lm_studio):
    """The ports of the page, in order: the saved one, then always the same spare ones (address and QR code do not change at
    every start). Never LM Studio's: even when Windows lets both use it, at the next restart its server would not start."""
    return [p for p in dict.fromkeys((wanted, *range(LAN_PAGE_PORT, LAN_PAGE_PORT + 10))) if p != lm_studio]


def page_urls(interfaces, port):
    """Addresses of the page for each network interface (the virtual ones, like WSL and Hyper-V, are of no use)."""
    return [(f"http://{ip}:{port}/", alias, kind) for ip, alias, kind in interfaces if kind != "virtuale"]  # it: stored value


def firewall_command(ports):
    """PowerShell command (as administrator) that opens the ports only to the local network."""
    wanted = []
    for p in ports:
        if p and int(p) not in wanted:
            wanted.append(int(p))
    listed = ",".join(str(p) for p in wanted)
    return (f"Remove-NetFirewallRule -DisplayName '{FIREWALL_RULE}' -ErrorAction SilentlyContinue; "
            f"New-NetFirewallRule -DisplayName '{FIREWALL_RULE}' -Direction Inbound -Action Allow "
            f"-Protocol TCP -LocalPort {listed} -RemoteAddress LocalSubnet -Profile Any")


class LanPage:
    """The proxy of the home page: only one, turned on, updated or turned off by the program."""

    def __init__(self, make_proxy, log):
        self.make_proxy, self.log = make_proxy, log
        self.proxy = None

    @property
    def port(self):
        return self.proxy.server_address[1] if self.proxy else None

    def start(self, upstream, e2e, port=LAN_PAGE_PORT):
        """Turns on (or updates) the page: upstream = (host, port) of LM Studio, e2e = encryption. Returns the port."""
        if self.port == upstream[1]:  # LM Studio moved here
            self.stop()
        if self.proxy:
            self.proxy.upstream, self.proxy.e2e = upstream, e2e
            return self.port
        proxy, scadenza = None, time.monotonic() + ATTESA_PORTA_S
        for p in (*ports_to_try(port, upstream[1]), 0):  # 0: any of them, if they are all busy
            while proxy is None:
                try:
                    proxy = self.make_proxy(BIND_ALL, p)
                except OSError:
                    if p != port or time.monotonic() >= scadenza:
                        break
                    time.sleep(0.25)  # the copy of the program that is closing still holds it
            if proxy:
                break
        if proxy is None:
            raise OSError(t("no free port for the home page"))
        proxy.upstream, proxy.e2e = upstream, e2e
        self.proxy = proxy
        if p != port and port != upstream[1]:
            self.log(t("Port {port} is in use by another program: the home page uses {used} (change “page_port” in "
                       "config.json to choose another one).", port=port, used=self.port))
        return self.port

    def stop(self):
        proxy, self.proxy = self.proxy, None
        if proxy:
            proxy.shutdown()
            proxy.server_close()
