#!/usr/bin/env python3
"""ロゴ・ファビコン・OGP画像を作る（brand/ に出力）。Noto Sans CJK JP が必要。

  python3 tools/make_brand.py
"""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "brand"
ACCENT = (43, 76, 126)  # site.json の theme.accent（#2B4C7E）
BG = (240, 240, 241)
BOLD = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"
REG = "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"
# Noto がない環境では IPA ゴシックで代用する
if not Path(BOLD).exists():
    BOLD = REG = "/usr/share/fonts/opentype/ipafont-gothic/ipag.ttf"


def font(path: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(path, size, index=0)  # index 0 = JP


def center_text(d: ImageDraw.ImageDraw, box, lines):
    """lines: [(text, font)] を box の中央にそろえて縦に並べる。"""
    x0, y0, x1, y1 = box
    hs = [d.textbbox((0, 0), t, font=f) for t, f in lines]
    gap = (y1 - y0) * 0.06
    total = sum(b[3] - b[1] for b in hs) + gap * (len(lines) - 1)
    y = y0 + ((y1 - y0) - total) / 2
    for (t, f), b in zip(lines, hs):
        w = b[2] - b[0]
        d.text((x0 + ((x1 - x0) - w) / 2 - b[0], y - b[1]), t, font=f, fill="white")
        y += (b[3] - b[1]) + gap


def logo(size: int) -> Image.Image:
    im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((0, 0, size - 1, size - 1), radius=int(size * 0.09), fill=ACCENT)
    center_text(d, (0, 0, size, size), [("税理士試験", font(BOLD, int(size * 0.14))),
                                        ("対策マスター", font(BOLD, int(size * 0.14)))])
    return im


def mark(size: int) -> Image.Image:
    """ファビコン（小さい画像）は1文字だけにする。"""
    im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((0, 0, size - 1, size - 1), radius=max(2, int(size * 0.18)), fill=ACCENT)
    center_text(d, (0, 0, size, size), [("税", font(BOLD, int(size * 0.72)))])
    return im


def main() -> None:
    OUT.mkdir(exist_ok=True)
    for n in (192, 512):
        logo(n).save(OUT / f"icon-{n}.png")
    logo(180).convert("RGB").save(OUT / "apple-touch-icon.png")
    for n in (16, 32, 48):
        mark(n).save(OUT / f"favicon-{n}.png")
    mark(48).save(OUT / "favicon.ico", sizes=[(16, 16), (32, 32), (48, 48)])
    og = Image.new("RGB", (1200, 630), BG)
    og.paste(logo(260), (286, 185), logo(260))
    d = ImageDraw.Draw(og)
    d.text((580, 250), "税理士試験対策マスター", font=font(BOLD, 22), fill=(18, 18, 18))
    d.text((580, 292), "税理士試験の過去問対策", font=font(REG, 38), fill=(85, 85, 85))
    d.text((580, 356), "簿記論・財務諸表論", font=font(REG, 24), fill=(85, 85, 85))
    og.save(OUT / "og-image.png")


if __name__ == "__main__":
    main()
