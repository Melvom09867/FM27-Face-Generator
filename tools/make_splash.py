"""Startbild für FM27-Setup.exe (PyInstaller --splash): erscheint sofort, während die .exe entpackt wird."""
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


def font(size: int, bold: bool = False):
    for name in (("segoeuib.ttf" if bold else "segoeui.ttf"), ("arialbd.ttf" if bold else "arial.ttf"),
                 "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def main(out: str) -> None:
    w, h = 440, 150
    img = Image.new("RGB", (w, h), (246, 248, 247))
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, w, 6], fill=(30, 136, 72))
    d.rectangle([0, 0, w - 1, h - 1], outline=(200, 210, 205))
    d.text((24, 34), "FM27 Face Generator", font=font(26, True), fill=(30, 136, 72))
    d.text((24, 84), "Setup …", font=font(16), fill=(90, 100, 95))
    for i in range(3):
        d.ellipse([w - 70 + i * 16, 92, w - 62 + i * 16, 100], fill=(30, 136, 72))
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    img.save(out)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "build/splash.png")
