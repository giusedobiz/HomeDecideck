"""Sample functions for the Python block with images: a parameter annotated Image (Pillow) receives the photo (a
screenshot, a frame, the cutout of Mask or Detect) and a return Image gives back an image for a module, for Mask, for
Classify. It needs Pillow (it comes with the program)."""
from PIL import Image, ImageOps


def miniatura(foto: Image.Image, lato: int = 256) -> Image.Image:
    """The photo made smaller, with its longest side of "lato" pixels."""
    copia = foto.copy()
    copia.thumbnail((lato, lato))
    return copia


def bianco_nero(foto: Image.Image) -> Image.Image:
    """The photo in black and white."""
    return ImageOps.grayscale(foto).convert("RGB")


def colore_medio(foto: Image.Image):
    """The average color of the photo: red, green, blue (0-255) and the hexadecimal code."""
    r, g, b = (round(sum(c) / len(c)) for c in zip(*foto.convert("RGB").resize((64, 64)).getdata()))
    return {"rosso": r, "verde": g, "blu": b, "esadecimale": f"#{r:02x}{g:02x}{b:02x}"}


def luminosita(foto: Image.Image) -> float:
    """How bright the photo is, from 0 (black) to 100 (white)."""
    grigi = list(foto.convert("L").resize((64, 64)).getdata())
    return round(sum(grigi) / len(grigi) / 255 * 100, 1)
