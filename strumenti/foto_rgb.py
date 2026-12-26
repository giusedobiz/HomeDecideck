"""A photo as a person sees it, without surprises for the models: upright (phones save it rotated and write the
orientation in the EXIF) and without transparency (the previous image is still under the transparent pixels: a cutout opened
without looking at the alpha would give back the whole photo). It is not a block: it is used by profondita_immagini.py
(Depth, Mask, Detect, Classify) and by python_lavoratore.py, which runs in another process and loads it from the file:
here only Pillow, nothing of the program."""

__all__ = ["ORIENTAMENTO", "orientamento", "rgb"]

ORIENTAMENTO = 0x0112        # the EXIF field: 1 = upright, 3 = upside down, 6 and 8 = on its side, 2 4 5 7 = mirrored


def orientamento(im):
    """The orientation written in the photo (1 if it is missing or the EXIF is broken)."""
    try:
        n = im.getexif().get(ORIENTAMENTO, 1)
    except Exception:  # noqa: BLE001 - a broken EXIF must not lose the photo
        return 1
    return n if n in range(1, 9) else 1


def rgb(im, sfondo=(255, 255, 255)):
    """The photo (Pillow) in RGB, upright and with the transparent parts over the background (white)."""
    from PIL import Image, ImageOps
    if orientamento(im) != 1:
        im = ImageOps.exif_transpose(im)
    if im.mode in ("RGBA", "LA", "PA", "RGBa", "La") or "transparency" in im.info:
        im = im.convert("RGBA")
        if im.getchannel("A").getextrema()[0] < 255:
            return Image.alpha_composite(Image.new("RGBA", im.size, (*sfondo, 255)), im).convert("RGB")
    return im.convert("RGB")
