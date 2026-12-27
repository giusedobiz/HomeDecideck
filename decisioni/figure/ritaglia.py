"""From the pictures made with Blender to the ones the page carries inside itself (build_page.py turns them into data addresses).
Needs Pillow and numpy; the program does not.

    python decisioni/figure/ritaglia.py <folder of scena_accesso.py> <folder of finestra/figure/scena.py>"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "finestra" / "figure"))
import taglia  # noqa: E402  the shadows are softened as for the window

DIAGRAM = ("cloud", "c_cloud", "home", "c_home", "c_card", "hub", "c_internet", "internet", "card", "model0", "model1")
# name: folder, layers from the farthest, width in pixels (twice what the page shows), quality
PICTURES = {"accesso": (0, ("all",), 920, 74), "diagramma": (1, DIAGRAM, 700, 72), "programma": (1, ("hub",), 340, 76),
            "scheda": (1, ("card", "model0", "model1"), 380, 74)}


def calm(im):
    """The shadows without their grain: a transparency that changes at every pixel weighs three times the colours.
    Each point takes the mean of the shadow around it, never of the object beside it, or a pale line would run along the edges."""
    r, g, b, a = im.split()
    shadow = a.point(lambda v: 255 if v < 110 else 0).filter(ImageFilter.MinFilter(5))
    blur = lambda picture: np.asarray(picture.filter(ImageFilter.GaussianBlur(2.2)), dtype=np.float32)  # noqa: E731
    only = Image.composite(a, Image.new("L", a.size, 0), shadow)
    mean = blur(only) * 255 / np.maximum(blur(shadow), 1)
    soft = Image.fromarray(np.where(np.asarray(shadow) > 0, np.round(mean), np.asarray(a)).clip(0, 255).astype(np.uint8))
    return Image.merge("RGBA", (r, g, b, soft))


def main(folders):
    total = 0
    for name, (folder, layers, width, quality) in PICTURES.items():
        whole = None
        for layer in layers:
            one = taglia.soft(Image.open(Path(folders[folder]) / f"{layer}_on.png"))
            whole = one if whole is None else Image.alpha_composite(whole, one)
        solid = whole.getchannel("A").point(lambda a: 255 if a > 2 else 0).getbbox()
        whole = whole.crop(solid)
        whole = calm(whole.convert("RGBa").resize((width, round(whole.height * width / whole.width)), Image.LANCZOS).convert("RGBA"))
        file = HERE / f"{name}.webp"
        whole.save(file, "WEBP", quality=quality, alpha_quality=100, method=6)
        total += file.stat().st_size
        print(name, whole.size, round(file.stat().st_size / 1024, 1), "KB")
    print("all together", round(total / 1024, 1), "KB,", round(total * 4 / 3 / 1024, 1), "KB in the page")


if __name__ == "__main__":
    main(sys.argv[1:])
