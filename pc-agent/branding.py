"""EdgeBridge branding: logo, window/tray/exe icons and the pairing QR code.

Everything is drawn with Pillow at run time, so the packaged app needs no
image files. `python branding.py --write-ico out.ico` is used by the build
scripts to give the Windows .exe its icon.
"""
import argparse
from pathlib import Path

from PIL import Image, ImageDraw

INK = (10, 14, 20, 255)
EDGE_LINE = (31, 42, 58, 255)
MINT = (92, 242, 192, 255)
VIOLET = (155, 140, 255, 255)


def _mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(4))


def make_logo(size: int = 256) -> Image.Image:
    """A mint 'edge' bar, three dots crossing over, and a violet phone."""
    s = size * 4
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((0, 0, s - 1, s - 1), radius=int(s * 0.23), fill=INK)
    d.rounded_rectangle(
        (s * 0.012, s * 0.012, s * 0.988, s * 0.988),
        radius=int(s * 0.22), outline=EDGE_LINE, width=max(2, int(s * 0.012)),
    )

    bar_w = s * 0.095
    x0 = s * 0.17
    d.rounded_rectangle((x0, s * 0.24, x0 + bar_w, s * 0.76),
                        radius=bar_w / 2, fill=MINT)

    for i, cx in enumerate((0.40, 0.495, 0.59)):
        r = s * (0.020 + 0.009 * i)
        colour = _mix(MINT, VIOLET, (i + 1) / 3)
        cy = s * 0.5
        d.ellipse((s * cx - r, cy - r, s * cx + r, cy + r), fill=colour)

    px0, px1, py0, py1 = s * 0.675, s * 0.83, s * 0.31, s * 0.69
    d.rounded_rectangle((px0, py0, px1, py1), radius=s * 0.045,
                        outline=VIOLET, width=max(3, int(s * 0.032)))
    d.rounded_rectangle((s * 0.724, s * 0.635, s * 0.781, s * 0.652),
                        radius=s * 0.01, fill=VIOLET)

    return img.resize((size, size), Image.LANCZOS)


def write_ico(path: str):
    logo = make_logo(256)
    logo.save(path, format="ICO",
              sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])


def make_qr_image(text: str) -> Image.Image:
    """Dark-on-white QR (best for phone scanners), as an RGB image."""
    import qrcode
    qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M,
                       box_size=10, border=2)
    qr.add_data(text)
    qr.make(fit=True)
    return qr.make_image(fill_color="#0A0D12", back_color="white").convert("RGB")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--write-ico")
    ap.add_argument("--write-png")
    args = ap.parse_args()
    if args.write_ico:
        Path(args.write_ico).parent.mkdir(parents=True, exist_ok=True)
        write_ico(args.write_ico)
    if args.write_png:
        Path(args.write_png).parent.mkdir(parents=True, exist_ok=True)
        make_logo(512).save(args.write_png)
