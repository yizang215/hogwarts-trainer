"""生成暗金/墨绿魔法纹章风格多尺寸 .ico 图标。"""

from __future__ import annotations

import math
from pathlib import Path
from PIL import Image, ImageDraw


def draw_crest(size: int = 512) -> Image.Image:
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    cx, cy = size // 2, size // 2

    # 外圆徽章底（深墨绿）
    pad = int(size * 0.04)
    d.ellipse([pad, pad, size - pad, size - pad], fill=(11, 27, 23, 255), outline=(201, 162, 75, 255), width=int(size * 0.032))
    inner_pad = int(size * 0.09)
    d.ellipse([inner_pad, inner_pad, size - inner_pad, size - inner_pad], fill=(16, 38, 32, 255), outline=(145, 114, 48, 220), width=int(size * 0.012))

    # 盾牌轮廓
    sx = size * 0.28
    top_y = size * 0.20
    mid_y = size * 0.56
    bot_y = size * 0.80
    shield = [
        (cx - sx, top_y),
        (cx + sx, top_y),
        (cx + sx, mid_y),
        (cx + sx * 0.55, size * 0.70),
        (cx, bot_y),
        (cx - sx * 0.55, size * 0.70),
        (cx - sx, mid_y),
    ]
    d.polygon(shield, fill=(20, 48, 40, 255), outline=(227, 197, 123, 255), width=int(size * 0.02))

    # 盾牌内部四分金线（象征四学院）
    d.line([(cx, top_y + size * 0.03), (cx, bot_y - size * 0.04)], fill=(201, 162, 75, 160), width=int(size * 0.012))
    d.line([(cx - sx + size * 0.03, size * 0.45), (cx + sx - size * 0.03, size * 0.45)], fill=(201, 162, 75, 160), width=int(size * 0.012))

    # 四角星芒（古代魔法符号意象）
    star_pts = []
    outer_r = size * 0.20
    inner_r = size * 0.062
    for i in range(8):
        ang = -math.pi / 2 + i * math.pi / 4
        r = outer_r if i % 2 == 0 else inner_r
        star_pts.append((cx + math.cos(ang) * r, size * 0.45 + math.sin(ang) * r))
    d.polygon(star_pts, fill=(232, 200, 122, 255), outline=(255, 240, 195, 255), width=max(2, int(size * 0.006)))

    # 中心宝石菱形
    gr = size * 0.052
    diamond = [(cx, size * 0.45 - gr), (cx + gr * 0.75, size * 0.45), (cx, size * 0.45 + gr), (cx - gr * 0.75, size * 0.45)]
    d.polygon(diamond, fill=(38, 126, 98, 255), outline=(255, 244, 210, 255), width=max(2, int(size * 0.005)))

    # 顶部小星点（置于盾牌上方拱形空隙，避免压线）
    for dx, dy, rr in [(-0.18, -0.34, 0.016), (0.18, -0.34, 0.016), (0.0, -0.365, 0.020)]:
        px, py, r = cx + dx * size, cy + dy * size, rr * size
        d.ellipse([px - r, py - r, px + r, py + r], fill=(240, 214, 145, 235))

    return img


def main() -> None:
    out_dir = Path(__file__).resolve().parent
    out_dir.mkdir(parents=True, exist_ok=True)
    master = draw_crest(512)
    ico_path = out_dir / "hogwarts_trainer.ico"
    png_path = out_dir / "hogwarts_trainer_preview.png"
    master.resize((256, 256), Image.LANCZOS).save(png_path)
    master.save(
        ico_path,
        format="ICO",
        sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)],
    )
    print(f"ICON_OK: {ico_path} ({ico_path.stat().st_size} B)")


if __name__ == "__main__":
    main()
