#!/usr/bin/env python3
"""ロゴ・ファビコン・OGP画像を作る（brand/ に出力）。Pillow と Noto Sans CJK JP が必要。

  python3 tools/make_brand.py
"""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "brand"
ACCENT = (79, 74, 140)        # site.json の theme.accent（#4F4A8C）
BG = (240, 240, 241)
BOLD = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"
REG = "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"


def font(path: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(path, size, index=0)


def center(d: ImageDraw.ImageDraw, box, text, f, fill=(255, 255, 255), dy=0):
    x0, y0, x1, y1 = box
    l, t, r, b = d.textbbox((0, 0), text, font=f)
    d.text(((x0 + x1 - (r - l)) / 2 - l, (y0 + y1 - (b - t)) / 2 - t + dy), text, font=f, fill=fill)


def tile(size: int, two_lines: bool = True) -> Image.Image:
    im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((0, 0, size - 1, size - 1), radius=int(size * 0.1), fill=ACCENT)
    if two_lines:
        center(d, (0, 0, size, size * 0.5), "社労士試験", font(BOLD, int(size * 0.12)), dy=size * 0.15)
        center(d, (0, size * 0.5, size, size), "対策マスター", font(BOLD, int(size * 0.135)), dy=-size * 0.13)
    else:
        center(d, (0, 0, size, size), "社", font(BOLD, int(size * 0.72)))
    return im


def main() -> None:
    OUT.mkdir(exist_ok=True)
    for name, s in (("icon-512.png", 512), ("icon-192.png", 192), ("apple-touch-icon.png", 180)):
        tile(s).save(OUT / name)
    for s in (16, 32, 48):
        tile(s, two_lines=False).save(OUT / f"favicon-{s}.png")
    tile(256, two_lines=False).save(OUT / "favicon.ico", sizes=[(16, 16), (32, 32), (48, 48)])
    og = Image.new("RGB", (1200, 630), BG)
    t = tile(262)
    og.paste(t, (286, 184), t)
    d = ImageDraw.Draw(og)
    d.text((580, 258), "社労士試験対策マスター", font=font(BOLD, 21), fill=(18, 18, 18))
    d.text((578, 298), "社労士試験の過去問対策", font=font(REG, 36), fill=(85, 85, 85))
    d.text((580, 358), "選択式・択一式の過去問形式・一問一答", font=font(REG, 24), fill=(85, 85, 85))
    og.save(OUT / "og-image.png")


if __name__ == "__main__":
    main()
