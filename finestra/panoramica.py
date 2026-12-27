"""First view: the diagram of what is going on, in three dimensions. The graphics card with the models in memory standing on it, the
cloud services, this program in the middle, the house and the Internet; the cables that carry are blue, the others pale. Beside each
thing its state in words and its switch. Under it the models of LM Studio, to be loaded or unloaded, and what is needed from a phone."""
from finestra import qr, stile
from finestra.stato import host
from finestra.stile import Lettere, px
from lingua import number, t, tn

ROW, HEAD = 48, 58  # of a model, and of the top of its card, at 100%
LOW = 206  # least height of the cards under the diagram
STEP_MS, DOTS = 60, 5  # of the dots that run along a cable being opened


def costruisci(vista, app):
    home = Panoramica(vista, app)
    vista.disegno = home.disegna
    app.home = home
    app.stato.listeners.append(home.aggiorna)
    home.aggiorna()


def modelli(app):
    """[(kind of row, model)]: first what is in memory, then the others on this PC."""
    local = [m for m in app.models if not app.programma.is_cloud(m["modelKey"], app.cfg)]
    live = app.stato.live
    return [m for m in local if m["modelKey"] in live] + [m for m in local if m["modelKey"] not in live]


def descrivi(app, m):
    """(mark, line under the name) of a model."""
    key, live = m["modelKey"], app.stato.live.get(m["modelKey"])
    if app.stato.work and app.stato.work[0] == key:
        return "wait", t("loading…") if app.stato.work[1] == "load" else t("unloading…")
    kind = t("LLM") if m.get("type") == "llm" else t("decisions##kind of model")
    parts = [" ".join(x for x in (m.get("paramsString"), (m.get("quantization") or {}).get("name")) if x)]
    if live is None:
        return "off", ", ".join(x for x in (*parts, kind) if x)
    if live.get("context"):
        parts.append(t("context {n}", n=number(f"{live['context']:,}")))
    if live.get("parallel"):
        parts.append(t("{n} together", n=live["parallel"]))
    return "on", ", ".join(x for x in (*parts, kind) if x)


class Panoramica:
    def __init__(self, vista, app):
        self.vista, self.app, self.moving, self.step = vista, app, None, 0
        self.motion = stile.movimento()

    def aggiorna(self):
        s = self.app.stato
        self.vista.heading, self.vista.sentence = s.titolo()
        self.vista.action = (t("Open the page"), self.app.open_page) if s.home or s.internet == "on" else None
        self.vista.presto()

    # ---------- the whole
    def disegna(self, tela, x, y, width, height):
        big = self.schema(tela, x, y - px(12), width, height - px(LOW) - px(12))
        y += big
        low = max(px(LOW), height - big)
        gap = px(16)
        left = round((width - gap) * 0.53)
        self.modelli(tela, x, y, left, low)
        self.telefono(tela, x + left + gap, y, width - left - gap, low)
        self._walk()
        return y + low

    # ---------- the diagram
    def acceso(self):
        """The objects and the cables that are on."""
        s, on = self.app.stato, {"hub"}
        if s.server:
            on |= {"card"} | ({"c_card"} if s.loaded else set())
        if s.cloud and not s.cloud_bad:
            on |= {"cloud", "c_cloud"}
        if s.home:
            on |= {"home", "c_home"}
        if s.internet == "on":
            on |= {"internet", "c_internet"}
        return on

    def schema(self, tela, x, y, width, room):
        """Draws it and gives its height."""
        app, s, figure = self.app, self.app.stato, self.app.diagramma
        wide, high = figure.misura(width, max(room, px(300)))
        self.origin = x + (width - wide) // 2, y
        left, top = self.origin
        if wide:
            tela.create_image(left, top, image=figure.quadro(self.acceso(), len(s.loaded)), anchor="nw")

        def at(fx, fy):
            return left + round(fx * wide), top + round(fy * high)
        edge = x + width
        # home and Internet: beside the object, on the right
        for name, place, title, kind, first, second, turn, on, copy in (
                ("home", (0.785, 0.17), t("Home network"), "on" if s.home else "off", host(s.home[0]) if s.home else t("Server stopped") if s.server is False else t("Page off"),
                 t("For the devices of your network"), app.turn_home, bool(s.home), lambda: app.copy(s.home[0])),
                ("internet", (0.785, 0.63), "Internet", s.rete()[0], host(s.url) if s.url else s.rete()[1][:1].upper() + s.rete()[1][1:],
                 t("With {service}, from anywhere", service=s.service) if s.internet == "on" and s.service else t("It takes a few seconds") if s.internet == "wait" else
                 t("The reason is in the Internet tab") if s.internet == "bad" else t("From anywhere"),
                 app.turn_internet, s.internet in ("on", "wait"), app.copy_public)):
            lx, ly = at(*place)
            tela.testo(lx, ly, title, Lettere.section, room=edge - lx - px(54))
            tela.leva(edge - px(44), ly, on, turn, "switch " + name, kind == "wait")
            if kind == "bad":
                tela.segno(lx, ly + px(26), "bad")
            text = lx + (px(20) if kind == "bad" else 0)
            icon = px(30) if kind == "on" else 0
            tela.testo(text, ly + px(26), first, Lettere.text, stile.BAD if kind == "bad" else stile.INK, room=edge - text - icon)
            if icon:
                tela.tasto(edge + px(5), ly + px(26) - px(16), "", copy, "plain", "copy", name="copy " + name, right=True, over=True)
            if kind == "bad":
                tela.tasto(lx - px(10), ly + px(40), t("Why?"), lambda: app.nav.mostra("internet"), "plain", over=True)
            else:
                tela.testo(lx, ly + px(46), second, Lettere.small, stile.MUTED, room=edge - lx)
        # the cloud: on the right of its object, above the cable
        lx, ly = at(0.292, 0.13)
        until = at(0.62, 0)[0]
        tela.testo(lx, ly, t("Cloud"), Lettere.section)
        tela.testo(lx, ly + px(22), ", ".join(s.cloud) or t("No service"), Lettere.text, room=until - lx)
        if s.cloud_note:
            tela.testo(lx, ly + px(42), s.cloud_note.split(": ", 1)[-1], Lettere.small, stile.BAD if s.cloud_bad else stile.MUTED, room=until - lx)
        elif not s.cloud:
            tela.tasto(lx - px(12), ly + px(34), t("Add one##service"), lambda: app.nav.mostra("cloud"), "plain", over=True)
        # the program, under it
        cx, cy = at(0.478, 0.71)
        tela.testo(cx, cy, "HomeDecideck", Lettere.section, anchor="center")
        tela.testo(cx, cy + px(13), t("page and flows, with a password"), Lettere.small, stile.MUTED, "n", wrap=px(130), justify="center") if wide > px(560) else None
        # the graphics card, at the bottom left
        gx, gy = x + px(18), at(0, 0.9)[1]
        if s.server is False:
            tela.testo(gx, gy - px(14), t("LM Studio is stopped"), Lettere.section)
            tela.tasto(gx, gy + px(2), t("Start LM Studio"), lambda: app.task(app._start_server), "primary", name="start")
        else:
            tela.testo(gx, gy, t("checking") if s.server is None else tn("{n} model in memory", "{n} models in memory", len(s.loaded)) if s.loaded else t("No model in memory"), Lettere.section)
            if s.gpu:
                tela.testo(gx, gy + px(21), t("{used} of {total} GB of GPU", used=number(f"{s.gpu[0]:.1f}"), total=number(f"{s.gpu[1]:.1f}")), Lettere.small, stile.MUTED)
                tela.barra(gx, gy + px(34), px(170), s.gpu[0] / (s.gpu[1] or 1))
        return high

    def _walk(self):
        """The dots along the cable to the Internet while it is being opened; nothing moves in the other states, nor if the person has
        turned animations off in Windows."""
        if self.moving:
            self.vista.after_cancel(self.moving)
            self.moving = None
        self.vista.delete("dot")
        if self.app.stato.internet != "wait" or not self.vista.winfo_viewable() or self.app.diagramma.failed:
            return
        r = px(4)
        for i in range(DOTS):
            x, y = self.app.diagramma.lungo("c_internet", 0.12 + 0.76 * ((i + self.step / 20) % DOTS) / DOTS)
            x, y = x + self.origin[0], y + self.origin[1] - px(3)
            self.vista.create_oval(x - r, y - r, x + r, y + r, fill="#e0a63a", outline=stile.WHITE, tags="dot")
        if self.motion:
            self.step = (self.step + 1) % 20
            self.moving = self.vista.after(STEP_MS, self._walk)

    # ---------- the models
    def modelli(self, tela, x, y, width, height):
        app, s, pad = self.app, self.app.stato, px(18)
        rows = modelli(app)
        tela.carta(x, y, width, height)
        tela.testo(x + pad, y + px(28), t("Models in LM Studio"), Lettere.section)
        at = x + width - px(8)
        at -= tela.tasto(at, y + px(12), t("All ({n})##models", n=len(app.models)), lambda: app.nav.mostra("models"), "plain", right=True, name="all models")
        if s.loaded and width > px(330):
            tela.tasto(at, y + px(12), t("Unload all"), lambda: app.task(app._unload_all), "plain", right=True)
        tela.linea(x + 1, y + px(HEAD) - px(5), x + width - 1)
        if not rows:
            tela.testo(x + pad, y + px(HEAD) + px(24), t("LM Studio is stopped: start it to use the models of this PC.") if s.server is False else
                       t("checking") if s.server is None else t("No models: download one from LM Studio."), colour=stile.MUTED, wrap=width - 2 * pad)
        tela.elenco("models", x + px(6), y + px(HEAD), width - px(12), height - px(HEAD) - px(4), rows, px(ROW), lambda i, m, *place: self.modello(tela, m, *place))
        tela.sfondo()

    def modello(self, tela, m, x, y, width):
        app, key = self.app, m["modelKey"]
        mark, words = descrivi(app, m)
        loaded, pad, middle = key in app.stato.live, px(12), y + px(ROW) // 2
        tela.zona((x, y + px(1), x + width, y + px(ROW - 1)), lambda: app.show_model(key), "row " + key)
        tela.segno(x + pad, middle, mark)
        taken = px(8)
        if mark != "wait" and app.stato.server is not False:
            taken += tela.tasto(x + width - taken, middle - px(16), t("Unload##model") if loaded else t("Load##model"),
                                (lambda: app.unload_this(key)) if loaded else (lambda: app.load_this(key)), right=True, over=True, name="do " + key, width=px(76))
        size = number(f"{m.get('sizeBytes', 0) / 1e9:.1f} GB")
        tela.testo(x + width - taken - px(14), middle, size, Lettere.small, stile.MUTED, "e")
        text = x + pad + px(24)
        room = x + width - taken - px(26) - tela.font(Lettere.small).measure(size) - text
        tela.testo(text, middle - px(9), m.get("displayName", key), Lettere.strong if loaded else Lettere.text, room=room)
        tela.testo(text, middle + px(10), words, Lettere.small, stile.MUTED, room=room)

    # ---------- the phone
    def telefono(self, tela, x, y, width, height):
        app, pad = self.app, px(18)
        side = min(height - 2 * pad, round((width - 3 * pad) * 0.5))
        tela.carta(x, y, width, height)
        link = app.qr_link()
        if (link, side) != getattr(self, "seen", None):
            self.seen, self.code = (link, side), qr.immagine(app.root, link, side)
        side = self.code.width() if self.code else side
        if self.code:
            tela.create_image(x + pad, y + pad, image=self.code, anchor="nw")
        else:
            tela.create_rectangle(x + pad, y + pad, x + pad + side, y + pad + side, fill=stile.HOVER, width=0)
            tela.testo(x + pad + side // 2, y + pad + side // 2, qr.manca(link), Lettere.small, stile.MUTED, "center", wrap=side - px(16))
        left, end = x + pad + side + px(18), x + width - pad
        tela.testo(left, y + px(28), t("From the phone"), Lettere.section, room=end - left)
        for i, (label, value, secret, name) in enumerate(((t("Address"), app.qr_target() or t("(off)##address"), False, "address"), (t("Password"), app.e2e_pass_var.get(), True, "password"))):
            top = y + px(56) + i * px(42)
            tela.testo(left, top, label, Lettere.small, stile.MUTED)
            tela.testo(left, top + px(18), value.split("//")[-1].rstrip("/") if not secret else value, Lettere.text, room=end - left - px(34))
            tela.tasto(end + px(6), top + px(2), "", lambda v=value, s=secret: app.copy(v, secret=s), "plain", "copy", name="copy " + name, right=True)
        low = y + px(150)
        tela.leva(left, low, app.qr_pass_var.get(), app.turn_qr_password, "password in the QR")
        tela.testo(left + px(54), low, t("Password in the QR"), Lettere.small, room=end - left - px(54))
        tela.tasto(left - px(10), low + px(16), t("Large QR"), app.show_big_qr, "plain")
        tela.sfondo()
