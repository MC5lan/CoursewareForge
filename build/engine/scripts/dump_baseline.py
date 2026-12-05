#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
courseware-forge :: 导出基准图（真值图）

    python dump_baseline.py <源文件.pptx> <输出目录> [--w 1280] [--h 720]

用 PowerPoint COM 逐页导出 PNG。注意两点：
  1. Presentations.Open 必须 WithWindow=True，否则 Slide.Export 会报
     「PowerPoint 无法将 ^0 保存到 ^1」。
  2. 导出的是**某一个动画状态**，不是「最终态」也不是「初始态」。
     带页内动画的页面不要拿它做像素判据（见 SKILL.md §七.5）。

希沃 .enbx 不用这个脚本：包里自带 SlideThumbnails/Slide_<n>.png。
"""
import argparse
import os
import sys


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("out")
    ap.add_argument("--w", type=int, default=1280)
    ap.add_argument("--h", type=int, default=720)
    ap.add_argument("--pattern", default="s{i:02d}.png")
    args = ap.parse_args()

    try:
        import win32com.client as win32
    except ImportError:
        sys.exit("需要 pywin32：pip install pywin32")

    src = os.path.abspath(args.src).replace("/", "\\")
    out = os.path.abspath(args.out).replace("/", "\\")
    os.makedirs(out, exist_ok=True)

    app = win32.Dispatch("PowerPoint.Application")
    pres = app.Presentations.Open(src, WithWindow=True)
    n = pres.Slides.Count
    for i in range(1, n + 1):
        dst = os.path.join(out, args.pattern.format(i=i)).replace("/", "\\")
        pres.Slides(i).Export(dst, "PNG", args.w, args.h)
    pres.Close()
    print(f"[baseline] {n} 页 -> {out}")


if __name__ == "__main__":
    main()
