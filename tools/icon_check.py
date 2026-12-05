# -*- coding: utf-8 -*-
"""把多尺寸图标按「同一显示尺寸」排开，检查小尺寸下的可读性"""
import sys

from PIL import Image, ImageDraw

src_dir, out = sys.argv[1], sys.argv[2]
sizes = [16, 24, 32, 48, 64, 128]
box = 120
pad = 16
cell = box + pad * 2

sheet = Image.new("RGB", (cell * len(sizes), cell + 24), (240, 240, 243))
d = ImageDraw.Draw(sheet)
for i, sz in enumerate(sizes):
    im = Image.open("%s/app-%d.png" % (src_dir, sz)).convert("RGBA")
    # 先按整数倍放大到接近 box，再用 LANCZOS 收到 box，避免锯齿失真
    k = max(1, box // sz)
    big = im.resize((sz * k, sz * k), Image.NEAREST)
    if big.width > box:
        big = big.resize((box, box), Image.LANCZOS)
    x = i * cell + (cell - big.width) // 2
    y = (cell - big.height) // 2
    sheet.paste(big, (x, y), big)
    d.text((i * cell + pad, cell + 4), "%dpx" % sz, fill=(40, 40, 46))
sheet.save(out)
print("saved", out, sheet.size)
