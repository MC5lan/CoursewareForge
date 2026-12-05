# -*- coding: utf-8 -*-
"""生成 CoursewareForge 的图标（多尺寸 ico + 预览 png）

设计语汇：
  · 墨黑 squircle 底 —— 与界面「白底黑字」同一套黑白骨架
  · 白色「课件页」+ 右上折角 —— 折角用琥珀色，既是 forge 的火色，
    也是界面里唯一强调色，小尺寸下仍能一眼分辨
  · 页面中央墨色播放三角 —— 「课件 → 可放映」，图形本身就是产品语义

关键点：白色页与折角必须共用同一个「页面形状」蒙版，否则橙色三角会盖到
圆角外面，看起来像贴纸而不是折角。
"""
import os
import sys

from PIL import Image, ImageChops, ImageDraw, ImageFilter

S = 4096
INK_TOP = (28, 28, 33)
INK_BOT = (9, 9, 11)
PAGE = (255, 255, 255)
AMBER = (233, 165, 60)


def lerp(a, b, t):
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))


def squircle_mask(size, radius_ratio=0.2237):
    m = Image.new("L", (size, size), 0)
    ImageDraw.Draw(m).rounded_rectangle(
        [0, 0, size - 1, size - 1], radius=int(size * radius_ratio), fill=255)
    return m


def build():
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))

    # ---------- 墨色底：极轻的垂直渐变 ----------
    bg = Image.new("RGB", (1, S))
    bp = bg.load()
    for y in range(S):
        bp[0, y] = lerp(INK_TOP, INK_BOT, (y / float(S - 1)) ** 0.85)
    bg = bg.resize((S, S)).convert("RGBA")
    bg.putalpha(squircle_mask(S))
    img.alpha_composite(bg)

    # 顶部内高光，给纯色块一点体积
    gloss = Image.new("L", (S, S), 0)
    gd = ImageDraw.Draw(gloss)
    band = int(S * 0.09)
    for i in range(band):
        gd.line([(0, i), (S, i)], fill=int(24 * (1 - i / float(band))))
    # 只保留 squircle 内的部分（相乘后仍是 L 单通道）
    gloss = ImageChops.multiply(gloss, bg.split()[3])
    white = Image.new("RGBA", (S, S), (255, 255, 255, 255))
    white.putalpha(gloss)
    img.alpha_composite(white)

    # ---------- 页面几何 ----------
    pw, ph = S * 0.605, S * 0.720
    px0 = (S - pw) / 2.0
    py0 = (S - ph) / 2.0 - S * 0.004
    radius = S * 0.052
    fold = S * 0.150

    # 页面形状 = 圆角矩形 − 右上三角
    page_mask = Image.new("L", (S, S), 0)
    ImageDraw.Draw(page_mask).rounded_rectangle(
        [px0, py0, px0 + pw, py0 + ph], radius=radius, fill=255)

    cut = Image.new("L", (S, S), 255)
    ImageDraw.Draw(cut).polygon(
        [(px0 + pw - fold, py0 - S), (px0 + pw + S, py0 - S),
         (px0 + pw + S, py0 + fold)], fill=0)
    page_mask = Image.composite(page_mask, Image.new("L", (S, S), 0), cut)

    # 很浅的落影，避免小尺寸糊成一团
    shadow = Image.new("L", (S, S), 0)
    ImageDraw.Draw(shadow).rounded_rectangle(
        [px0, py0 + S * 0.018, px0 + pw, py0 + ph + S * 0.018],
        radius=radius, fill=70)
    shadow = Image.composite(shadow, Image.new("L", (S, S), 0), cut)
    shadow = shadow.filter(ImageFilter.GaussianBlur(S * 0.018))
    layer = Image.new("RGBA", (S, S), (0, 0, 0, 255))
    layer.putalpha(shadow)
    img.alpha_composite(layer)

    # 白色页面
    page = Image.new("RGBA", (S, S), PAGE + (255,))
    page.putalpha(page_mask)
    img.alpha_composite(page)

    # ---------- 折角：同一三角 ∩ 页面圆角内 ----------
    tri = Image.new("L", (S, S), 0)
    ImageDraw.Draw(tri).polygon(
        [(px0 + pw - fold, py0), (px0 + pw - fold, py0 + fold),
         (px0 + pw, py0 + fold)], fill=255)
    amber_mask = Image.composite(tri, Image.new("L", (S, S), 0), page_mask)

    amber = Image.new("RGBA", (S, S), AMBER + (255,))
    amber.putalpha(amber_mask)
    img.alpha_composite(amber)

    # 折痕不再画墨线：橙块与白页本身对比足够，多一条线会把三角劈成两半。
    d = ImageDraw.Draw(img)

    # ---------- 播放三角（墨色） ----------
    # 顶点圆角用「模糊再阈值」实现：多边形本身是尖的，靠模糊+二值化把三个角
    # 磨圆，不会像叠小圆那样在顶点留下凸出的圆点毛刺。
    t = S * 0.108
    cx = px0 + pw * 0.512
    cy = py0 + ph * 0.560
    left = cx - t * 0.74
    tri_mask = Image.new("L", (S, S), 0)
    ImageDraw.Draw(tri_mask).polygon(
        [(left, cy - t), (left, cy + t), (cx + t * 1.20, cy)], fill=255)
    tri_mask = tri_mask.filter(ImageFilter.GaussianBlur(t * 0.075))
    tri_mask = tri_mask.point(lambda v: 255 if v > 127 else 0)

    play = Image.new("RGBA", (S, S), (11, 11, 13, 255))
    play.putalpha(tri_mask)
    img.alpha_composite(play)

    return img


def main():
    out_dir = sys.argv[1] if len(sys.argv) > 1 else "."
    if not os.path.isdir(out_dir):
        os.makedirs(out_dir)

    big = build()
    big.save(os.path.join(out_dir, "app-1024.png"))

    sizes = [16, 24, 32, 48, 64, 128, 256]
    for sz in sizes:
        big.resize((sz, sz), Image.LANCZOS).save(
            os.path.join(out_dir, "app-%d.png" % sz))

    ico = os.path.join(out_dir, "app.ico")
    big.resize((256, 256), Image.LANCZOS).save(
        ico, format="ICO", sizes=[(s, s) for s in sizes])
    print("ico ->", ico, os.path.getsize(ico))

    pad, cell = 20, 150
    sheet = Image.new("RGBA", (pad * 2 + cell * len(sizes), 230), (246, 246, 248, 255))
    for i, sz in enumerate(sizes):
        im = big.resize((sz, sz), Image.LANCZOS)
        sheet.alpha_composite(im, (pad + i * cell, 30))
    sheet.save(os.path.join(out_dir, "app-preview.png"))
    print("preview ->", os.path.join(out_dir, "app-preview.png"))


if __name__ == "__main__":
    main()
