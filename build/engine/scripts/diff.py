#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
courseware-forge :: 像素比对

    python diff.py <基准图目录> <截图目录> [--only 3,5,7] [--max 12]

判据：|Δ| > 40（0-255）的像素占比。经验阈值：
    < 5%   良好（字体抗锯齿 + 图片重采样造成的底噪）
    5-10%  可接受（断行位置有 1-2 个字差异，多半是源字体没装）
    > 10%  需要人眼看图定位

**只对没有页内动画的页面有效。** 带动画的页会被 PowerPoint 的导出状态
和截图状态之间的步差污染（实测可达 70-95%），那不是排版问题。
"""
import argparse
import glob
import os

import numpy as np
from PIL import Image


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("base")
    ap.add_argument("shots")
    ap.add_argument("--only", default="", help="只看这些页，逗号分隔，如 3,5,7")
    ap.add_argument("--max", type=float, default=12.0, help="超过此值单独列出")
    args = ap.parse_args()

    only = {int(x) for x in args.only.split(",") if x.strip().isdigit()}
    files = sorted(glob.glob(os.path.join(args.shots, "s*.png")))
    if not files:
        raise SystemExit("截图目录里没有 s*.png")

    vals = []
    worst = []
    for f in files:
        name = os.path.basename(f)
        num = int("".join(c for c in name if c.isdigit()) or 0)
        if only and num not in only:
            continue
        g = os.path.join(args.base, name)
        if not os.path.exists(g):
            continue
        a = np.asarray(Image.open(f).convert("RGB").resize((1280, 720)), dtype=np.int16)
        b = np.asarray(Image.open(g).convert("RGB").resize((1280, 720)), dtype=np.int16)
        d = np.abs(a - b).max(axis=2)
        pct = float((d > 40).mean() * 100)
        vals.append(pct)
        print("%s  %5.2f%%%s" % (name, pct, "   <<" if pct > args.max else ""))
        if pct > args.max:
            worst.append(name)

    if not vals:
        raise SystemExit("没有可比的页")
    print("-" * 40)
    print("mean %.2f%%  max %.2f%%  >%.0f%% 共 %d/%d 页"
          % (np.mean(vals), np.max(vals), args.max, len(worst), len(vals)))
    if worst:
        print("需要人眼看的页:", ", ".join(worst))


if __name__ == "__main__":
    main()
