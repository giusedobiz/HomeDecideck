"""The 3D diagram, from the pictures in figure/ (made once by figure/scena.py): the layers of a state are put together a single time into
one picture without transparency, and that is all Tk has to copy when it draws. Nothing is computed while the window is still."""
import json
import tkinter as tk
from pathlib import Path

from finestra import stile

FOLDER = Path(__file__).resolve().parent / "figure"
SLOTS = 4  # models that can be seen on the card
KEPT = 6   # states already put together that are not thrown away


class Diagramma:
    def __init__(self, root):
        self.root, self.made, self.sheet, self.width, self.failed = root, {}, None, 0, False
        try:
            data = json.loads((FOLDER / "figure.json").read_text(encoding="utf-8"))
            self.order, self.points, self.sheets = data["order"], data["points"], {int(w): s for w, s in data["sheets"].items()}
        except (OSError, ValueError, KeyError):  # without its pictures the program works all the same
            self.failed, self.order, self.points, self.sheets = True, [], {}, {}

    def misura(self, room, most=10 ** 6):
        """Chooses the sheet for this room; returns (width, height) of the diagram."""
        fit = [w for w, s in self.sheets.items() if w <= room and s["size"][1] <= most] or sorted(self.sheets)[:1]
        if not fit:
            return 0, 0
        if max(fit) != self.width or self.sheet is None:
            try:
                self.sheet = tk.PhotoImage(master=self.root, file=str(FOLDER / f"diagramma_{max(fit)}.png"))
            except tk.TclError:
                self.failed, self.sheets = True, {}
                return 0, 0
            self.width = max(fit)
            self.made.clear()
        return tuple(self.sheets[self.width]["size"])

    def _lay(self, picture, name, dx=0, dy=0):
        x, y, w, h, left, top = self.sheets[self.width]["layers"][name]
        self.root.tk.call(picture, "copy", self.sheet, "-from", x, y, x + w, y + h, "-to", left - dx, top - dy, "-compositingrule", "overlay")

    def _keep(self, key, picture):
        while len(self.made) >= KEPT * 2:
            self.made.pop(next(iter(self.made)))
        self.made[key] = picture
        return picture

    def quadro(self, on, models):
        """The whole diagram. on: names of the objects and of the cables that are on; models: how many are on the card."""
        key = frozenset(on), min(models, SLOTS)
        if key in self.made:
            return self.made[key]
        width, height = self.sheets[self.width]["size"]
        picture = tk.PhotoImage(master=self.root, width=width, height=height)
        picture.put(stile.GROUND, to=(0, 0, width, height))
        layers = self.sheets[self.width]["layers"]
        for name in self.order:
            if name.startswith("model"):
                if int(name[5:]) < models:
                    self._lay(picture, name + "_on")
            else:
                self._lay(picture, f"{name}_{'on' if name in on or name + '_off' not in layers else 'off'}")
        return self._keep(key, picture)

    def oggetto(self, name, on, models=0):
        """One object alone, for the top of its view."""
        if self.failed or not self.misura(self.width or 800)[0]:
            return None
        key = name, on, models
        if key in self.made:
            return self.made[key]
        layer = f"{name}_{'on' if on or name + '_off' not in self.sheets[self.width]['layers'] else 'off'}"
        _x, _y, w, h, left, top = self.sheets[self.width]["layers"][layer]
        picture = tk.PhotoImage(master=self.root, width=w, height=h)
        picture.put(stile.GROUND, to=(0, 0, w, h))
        self._lay(picture, layer, left, top)
        for i in range(min(models, SLOTS)):
            self._lay(picture, f"model{i}_on", left, top)
        return self._keep(key, picture)

    def punto(self, name, i=0):
        """Where something is in the diagram, in pixels from its top left corner."""
        width, height = self.sheets[self.width]["size"]
        x, y = self.points[name][i]
        return round(x * width), round(y * height)

    def lungo(self, cable, share):
        """The point at this share (0..1) of a cable."""
        path = [(x * self.sheets[self.width]["size"][0], y * self.sheets[self.width]["size"][1]) for x, y in self.points[cable]]
        steps = [((b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2) ** 0.5 for a, b in zip(path, path[1:])]
        left = share * sum(steps)
        for (a, b), step in zip(zip(path, path[1:]), steps):
            if left <= step:
                k = left / (step or 1)
                return a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k
            left -= step
        return path[-1]
