"""The QR of the address, in the first view, in the Internet view and large in its own window. The library qrcode only computes the
squares; without it the picture is None."""
import tkinter as tk
from tkinter import ttk

from finestra import stile
from finestra.stile import px
from lingua import t

LARGE = 380  # side of the large one, at 100%


def immagine(root, text, size):
    """The QR as a picture, not larger than size: black on white, with its white margin."""
    if not text:
        return None
    try:
        import qrcode
    except ImportError:
        return None
    code = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, border=2)
    code.add_data(text)
    code.make(fit=True)
    matrix = code.get_matrix()
    side = len(matrix)
    small = tk.PhotoImage(master=root, format="ppm", data=b"P6 %d %d 255\n" % (side, side) + b"".join(
        b"\0\0\0" if dark else b"\xff\xff\xff" for row in matrix for dark in row))
    return small.zoom(max(1, size // side))


def manca(text):
    """Why there is no QR."""
    return t("For the QR install:\npython -m pip install qrcode") if text else t("The QR appears when the page is on, at home or on the Internet.")


def grande(parent, url, link):
    """The window to scan from. link: what the QR holds (the address, perhaps with the password)."""
    win, body = stile.finestrella(parent, t("Scan with the phone"))
    win.picture = immagine(win, link, px(LARGE))
    tk.Label(body, bg="#ffffff", **({"image": win.picture} if win.picture else {"text": manca(link)})).pack(pady=(0, px(12)))
    ttk.Label(body, text=url).pack()
    ttk.Label(body, style="Hint.TLabel", wraplength=px(LARGE), justify="center", text=(
        t("With the password built in: scan it and the page connects on its own.") if link != url else
        t("Then write the encryption password on the phone: it is not in the QR."))).pack(pady=(px(4), 0))
    return win
