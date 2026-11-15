"""Draw the program icon (FCK AFD in red on black, as static/favicon.svg) into laserportal/backend/static/favicon.ico.

    pip install pillow
    python packaging/make_icon.py

The .ico is the browser's /favicon.ico, the exe's icon (packaging/build.py) and, through the exe,
the tray icon. Only needed when the design changes; the .ico is committed. Windows (Arial Black).
"""

import os

from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "laserportal", "backend", "static", "favicon.ico")
FONT = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", "ariblk.ttf")
BLACK, RED = (0, 0, 0, 255), (0xE3, 0x06, 0x13, 255)
SIZES = (16, 24, 32, 48, 64, 128, 256)


def draw(size: int) -> Image.Image:
    """The SVG's 32x32 layout, drawn 4x larger and scaled down for clean edges."""
    big = size * 4
    s = big / 32.0
    im = Image.new("RGBA", (big, big), BLACK)
    d = ImageDraw.Draw(im)
    font = ImageFont.truetype(FONT, round(12.5 * s))
    for text, baseline in (("FCK", 14.5), ("AFD", 28)):
        # anchor "ms": x is the middle, y the baseline, as text-anchor="middle" in the SVG
        d.text((16 * s, baseline * s), text, font=font, fill=RED, anchor="ms")
    return im.resize((size, size), Image.LANCZOS)


def main() -> None:
    images = [draw(n) for n in SIZES]
    images[-1].save(OUT, format="ICO", sizes=[(n, n) for n in SIZES], append_images=images[:-1])
    print("wrote %s (%d bytes)" % (OUT, os.path.getsize(OUT)))


if __name__ == "__main__":
    main()
