"""From the pictures made by scena.py to the ones the program carries: for each width of the diagram one sheet with all the layers, cut
to what is drawn, and figure.json with where each one is on the sheet and in the diagram. Needs Pillow; the program does not.

    python finestra/figure/taglia.py <folder of the renders>"""
import json
import sys
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter

WIDTHS = 600, 680, 760, 840, 960, 1100, 1260, 1440, 1680  # in pixels of the screen: the largest that fits is shown
HERE = Path(__file__).resolve().parent


def softer(a):
    clear = 1 - a / 255
    return round(255 * (1 - (clear * 12.92 if clear <= 0.0031308 else 1.055 * clear ** (1 / 2.4) - 0.055)))


SOFTER = [softer(a) for a in range(256)]


def faded(size, edge):
    """A mask that lets the shadows die before the edge of the picture."""
    mask = Image.new("L", size, 0)
    ImageDraw.Draw(mask).rectangle((edge, edge, size[0] - edge - 1, size[1] - edge - 1), fill=255)
    return mask.filter(ImageFilter.GaussianBlur(edge * 0.45))


def soft(im):
    """The picture of a layer with its shadow as light as it was made."""
    im = im.convert("RGBA")
    r, g, b, a = im.split()
    # Cycles writes a shadow as black that covers in linear light; screens blend in sRGB, where the same number is twice as dark
    black = ImageChops.lighter(ImageChops.lighter(r, g), b).point(lambda v: 255 if v < 10 else 0)
    a = Image.composite(a.point(SOFTER), a, black)
    a = ImageChops.multiply(a, faded(im.size, im.width // 60)).point(lambda v: max(0, round((v - 5) * 255 / 250)))  # the last breath of a shadow would end in a step
    return Image.merge("RGBA", (r, g, b, a))


def main(folder):
    data = json.loads((folder / "punti.json").read_text(encoding="utf-8"))
    names = [f"{n}_{state}" for n in data["order"] for state in ("on", "off") if (folder / f"{n}_{state}.png").is_file()]
    masters = {}
    for name in names:
        masters[name] = soft(Image.open(folder / f"{name}.png"))
    sheets = {}
    for width in WIDTHS:
        height, cuts = round(width * data["ratio"]), {}
        for name, im in masters.items():
            small = im.convert("RGBa").resize((width, height), Image.LANCZOS).convert("RGBA")  # colours weighed by how much they cover: no pale edges
            box = small.getchannel("A").point(lambda v: 255 if v else 0).getbbox()
            cuts[name] = box, small.crop(box)
        sheet_width, x, y, line, places = width * 2, 0, 0, 0, {}
        for name, (box, cut) in sorted(cuts.items(), key=lambda c: -c[1][1].height):
            if x + cut.width > sheet_width:
                x, y, line = 0, y + line, 0
            places[name] = [x, y, cut.width, cut.height, box[0], box[1]]
            x, line = x + cut.width, max(line, cut.height)
        sheet = Image.new("RGBA", (sheet_width, y + line), (0, 0, 0, 0))
        for name, (_box, cut) in cuts.items():
            sheet.paste(cut, tuple(places[name][:2]))
        sheet.save(HERE / f"diagramma_{width}.png", optimize=True)
        sheets[str(width)] = {"size": [width, height], "layers": places}
        print(width, sheet.size, round((HERE / f"diagramma_{width}.png").stat().st_size / 1024), "KB")
    (HERE / "figure.json").write_text(json.dumps({"order": data["order"], "points": data["points"], "sheets": sheets}, separators=(",", ":")), encoding="utf-8")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
