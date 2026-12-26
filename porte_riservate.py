"""The ports of this PC that the flows never reach, not even with "HTTP requests to the home network" on: LM Studio and the
proxy (from whoever uses them, in fisse), the DevTools of the Browser block's Chrome and its network filters (with the DevTools
an HTTP block could open tabs without the filter), the local APIs of ngrok.

It is passed as deny_ports: a set that looks at the ports when it is needed, because Chrome can start with the flow already
running."""
from collections.abc import Set

from strumenti import browser_chrome

NGROK = set()  # the port of its local APIs (4040, or the first free one after it), read from its log


def da_ngrok(riga):
    """A JSON line of ngrok's log: if it says where its APIs listen, that port is reserved."""
    if riga.get("obj") == "web" and riga.get("addr"):
        porta = str(riga["addr"]).rpartition(":")[2]
        if porta.isdigit():
            NGROK.add(int(porta))


class Porte(Set):
    def __init__(self, *fisse):
        self.fisse = {int(p) for p in fisse if p}

    @classmethod
    def _from_iterable(cls, elementi):  # operations between sets give a normal set
        return set(elementi)

    def _adesso(self):
        return self.fisse | set(browser_chrome.POOL._negate) | NGROK

    def __contains__(self, porta):
        return porta in self._adesso()

    def __iter__(self):
        return iter(self._adesso())

    def __len__(self):
        return len(self._adesso())
