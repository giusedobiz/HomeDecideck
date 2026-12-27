"""What is on, in one place and in words. The program writes the facts (Stato.metti), the list of the views, the first view and the
diagram read them: they cannot say different things. No tkinter: the sentences can be tested on their own."""
from urllib.parse import urlsplit

from lingua import t, tn

FACTS = {"server": None,       # LM Studio: None not known yet, True, False
         "port": 0, "only_pc": True, "loaded": [], "gpu": None,  # gpu: (GB in use, GB in all)
         "home": [], "home_wanted": True,  # addresses of the decisions page in the home network
         "internet": "off", "url": "", "service": "", "lost": False,  # off, wait, on, bad; lost: it was on and closed on its own
         "cloud": [], "cloud_note": "", "cloud_bad": False,
         "live": {},           # {model in memory: {"id", "context", "parallel"}}
         "work": None}         # (model, "load" or "unload") while it is being done


def host(url):
    return urlsplit(url).netloc or url


class Stato:
    def __init__(self):
        self.__dict__.update(FACTS)
        self.listeners = []

    def metti(self, **facts):
        """New facts; who listens is told only if something has changed."""
        changed = {k: v for k, v in facts.items() if getattr(self, k) != v}
        self.__dict__.update(changed)
        if changed:
            for listener in self.listeners:
                listener()

    # ---------- the lines of the list of the views: (mark, words)
    def modelli(self):
        if self.server is None:
            return "wait", t("checking")
        if not self.server:
            return "off", t("LM Studio is stopped")
        if not self.loaded:
            return "off", t("none in memory")
        return "on", self.loaded[0] if len(self.loaded) == 1 else tn("{n} in memory", "{n} in memory", len(self.loaded))

    def casa(self):
        if self.server is None:
            return "wait", t("checking")
        if not self.server:
            return "off", t("server stopped")
        if self.home:
            return "on", t("page on")
        return ("off", t("this PC only")) if self.only_pc else ("on", t("APIs only"))

    def rete(self):
        return {"off": ("off", t("off##access")), "wait": ("wait", t("starting##access")), "bad": ("bad", t("closed on its own") if self.lost else t("not started")),
                "on": ("on", t("on with {service}", service=self.service) if self.service else t("on##access"))}[self.internet]

    def nuvola(self):
        if not self.cloud:
            return "off", t("no service")
        return "bad" if self.cloud_bad else "on", self.cloud_note or ", ".join(self.cloud)

    # ---------- the title of the first view
    def titolo(self):
        """(title, sentence): who can use it now, and what to do next."""
        if self.server is None:
            return t("Checking what is on"), t("One moment: the program is asking LM Studio.")
        if self.internet == "wait":
            return t("Opening to the Internet"), t("The service is giving an address: it takes a few seconds.")
        if self.internet == "on":
            return ((t("Open at home and on the Internet") if self.home else t("Open on the Internet")),
                    t("Whoever has the address and the password can use the decisions page."))
        if self.internet == "bad":
            return ((t("Internet access has closed") if self.lost else t("Internet access did not start")),
                    t("The reason is in the Internet tab. At home everything works as before.") if self.home else t("The reason is in the Internet tab."))
        if self.home:
            return t("Open at home"), t("The devices of your network can use the decisions page, with the password. For the others, turn on Internet.")
        if self.server:
            return t("On, for this PC only"), t("Nobody else can use it. Turn on the page at home, or Internet.")
        return t("LM Studio is stopped"), (t("The cloud services work all the same.") if self.cloud else
                                          t("Start it to use the models of this PC."))
