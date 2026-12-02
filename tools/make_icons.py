"""生成喵居宠物管家的应用图标资源。

用法（在项目根目录）：
    python tools/make_icons.py

产物写入 static/icons/：
    favicon.ico, icon.svg, icon-192.png, icon-512.png,
    apple-touch-icon.png(180), icon-maskable-192.png, icon-maskable-512.png

依赖：Pillow（仅生成图标时需要，运行应用本身不需要）。
"""

import pathlib

from PIL import Image, ImageDraw

OUTPUT_DIR = pathlib.Path(__file__).resolve().parent.parent / "static" / "icons"
SUPERSAMPLE = 4
BG_TOP = (0xEF, 0x97, 0x65)
BG_BOTTOM = (0xCF, 0x67, 0x38)
PAW = (0xFF, 0xF8, 0xF0, 255)

# 100x100 设计坐标下的爪印（与前端内联图标保持一致）
PAD = (50.0, 67.0, 21.0, 15.0)          # cx, cy, rx, ry
TOES = [
    (28.0, 40.0, 7.2, 9.2),
    (44.0, 30.0, 7.4, 9.6),
    (61.0, 30.0, 7.4, 9.6),
    (75.0, 41.0, 7.2, 9.2),
]


def gradient(size: int) -> Image.Image:
    column = Image.new("RGB", (1, size))
    for y in range(size):
        t = y / max(size - 1, 1)
        column.putpixel(
            (0, y),
            tuple(int(BG_TOP[i] + (BG_BOTTOM[i] - BG_TOP[i]) * t) for i in range(3)),
        )
    return column.resize((size, size)).convert("RGBA")


def paste_paw(image: Image.Image, size: int, scale: float) -> None:
    draw = ImageDraw.Draw(image)
    factor = size / 100.0 * scale
    cx, cy, rx, ry = PAD[0] * factor + size * (1 - scale) / 2, PAD[1] * factor + size * (1 - scale) / 2, PAD[2] * factor, PAD[3] * factor
    draw.ellipse([cx - rx, cy - ry, cx + rx, cy + ry], fill=PAW)
    for tx, ty, trx, try_ in TOES:
        px = tx * factor + size * (1 - scale) / 2
        py = ty * factor + size * (1 - scale) / 2
        rx2, ry2 = trx * factor, try_ * factor
        draw.ellipse([px - rx2, py - ry2, px + rx2, py + ry2], fill=PAW)


def build_master(size: int, maskable: bool) -> Image.Image:
    background = gradient(size)
    if maskable:
        canvas = background
        paw_scale = 0.62  # 保持内容落在 maskable 安全区内
    else:
        canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        mask = Image.new("L", (size, size), 0)
        ImageDraw.Draw(mask).rounded_rectangle(
            [0, 0, size - 1, size - 1], radius=int(size * 0.22), fill=255
        )
        canvas.paste(background, (0, 0), mask)
        paw_scale = 0.78
    paste_paw(canvas, size, paw_scale)
    return canvas


def export(master: Image.Image, size: int, name: str) -> pathlib.Path:
    path = OUTPUT_DIR / name
    master.resize((size, size), Image.LANCZOS).save(path, "PNG", optimize=True)
    return path


ICON_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100" role="img" aria-label="喵居宠物管家">
  <defs>
    <linearGradient id="g" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="#ef9765"/>
      <stop offset="1" stop-color="#cf6738"/>
    </linearGradient>
  </defs>
  <rect width="100" height="100" rx="22" fill="url(#g)"/>
  <g fill="#fff8f0">
    <ellipse cx="50" cy="67" rx="21" ry="15"/>
    <ellipse cx="28" cy="40" rx="7.2" ry="9.2"/>
    <ellipse cx="44" cy="30" rx="7.4" ry="9.6"/>
    <ellipse cx="61" cy="30" rx="7.4" ry="9.6"/>
    <ellipse cx="75" cy="41" rx="7.2" ry="9.2"/>
  </g>
</svg>
"""


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    normal = build_master(512 * SUPERSAMPLE, maskable=False)
    maskable = build_master(512 * SUPERSAMPLE, maskable=True)

    written = [export(normal, 512, "icon-512.png"), export(normal, 192, "icon-192.png"),
               export(normal, 180, "apple-touch-icon.png")]
    written.append(export(maskable, 512, "icon-maskable-512.png"))
    written.append(export(maskable, 192, "icon-maskable-192.png"))

    ico = normal.resize((256, 256), Image.LANCZOS)
    ico_path = OUTPUT_DIR / "favicon.ico"
    ico.save(ico_path, sizes=[(16, 16), (32, 32), (48, 48), (64, 64)])
    written.append(ico_path)

    svg_path = OUTPUT_DIR / "icon.svg"
    svg_path.write_text(ICON_SVG, encoding="utf-8")
    written.append(svg_path)

    for path in written:
        print(f"{path.stat().st_size:>8}  {path.relative_to(OUTPUT_DIR.parent.parent)}")


if __name__ == "__main__":
    main()
