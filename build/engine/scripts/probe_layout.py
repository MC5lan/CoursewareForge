#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
courseware-forge :: 用基准图反推文本落点（可选步骤，但有基准图就应该跑）

    python probe_layout.py <ir.json> --baseline <导出图目录> [--suffix .png]

为什么需要这一步：
    希沃/PPT 的行距字段不是统一语义——同一个 .enbx 里，正文的 LineSpacing≈7.4
    折算成 1.95 倍，而大标题的 LineSpacing≈1.48 却对应 1.94 倍，还有一个
    42.67px 的段落 LineSpacing≈0.13 又落到 1.25 倍。任何单一公式都会在
    某几页上歪出几十像素，而这些页恰恰是封面、标题页。

    所以：能从基准图量出「行距」和「首行墨迹位置」，就不要用公式。
    公式只作为没有基准图时的兜底。

产出：
    覆盖写回 ir.json —— 每个文本块补 fit.ink / fit.pad，每段补 line_px。
"""
import argparse
import json
import statistics
import sys
from pathlib import Path

import numpy as np
from PIL import Image

# 浏览器墨迹相对块顶的偏移：ink = top + 0.5×line_px − 0.38×字号
# （在 assets/base.css 下用 Edge 实测 9 档字号 × 6 档行高的回归结果）
CSS_A, CSS_B = 0.5, 0.38
# Chromium 会额外多给 1~2px，写入 line_px 时预先扣掉
PITCH_FUDGE = 1.5


def bands_in(img, x0, x1, y0, y1, polarity):
    """返回该矩形内的墨迹行带 [(top, bottom, left)]。polarity: 'dark' 取暗字，'light' 取亮字。"""
    x0 = max(0, int(x0)); x1 = min(img.shape[1], int(x1))
    y0 = max(0, int(y0)); y1 = min(img.shape[0], int(y1))
    if x1 - x0 < 24 or y1 - y0 < 12:
        return []
    a = img[y0:y1, x0:x1]
    base = float(np.median(a))
    mask = (a < base - 45) if polarity == "dark" else (a > base + 45)
    prof = mask.sum(1)
    thr = max(2, (x1 - x0) // 260)
    out, st = [], None
    for i, v in enumerate(prof):
        if v > thr and st is None:
            st = i
        elif v <= thr and st is not None:
            out.append((st + y0, i - 1 + y0))
            st = None
    if st is not None:
        out.append((st + y0, y1 - 1))
    res = []
    for t, b in out:
        if b - t < 5:          # 太薄，多半是分隔线
            continue
        seg = mask[t - y0:b - y0 + 1, :]
        cols = np.where(seg.sum(0) > 0)[0]
        if not len(cols) or cols.max() - cols.min() < 8:
            continue
        res.append((t, b, int(cols.min() + x0)))
    return res


def probe_block(img, b, para0, base):
    box = b["box"]
    est = para0.get("line_px") or (para0.get("line_height") or 0) * base or 0
    max_run = max([(r.get("style") or {}).get("size") or 0
                   for p in b["content"]["paragraphs"] for r in p["runs"]] or [base])
    # 横向要放宽 40px 再找：邻行的长句会探进本框顶部，只有先看见它
    # 那条行带的左端在本框之外，才能把它排除掉。
    x0, x1 = box["x"] - 40, box["x"] + box["w"] + 40
    y0, y1 = box["y"] - 6, box["y"] + box["h"] + 10
    # 背景是复杂图片时（封面大标题压在台风旋涡上），单一极性会把云层当成文字。
    # 两种极性都试，取「行带高度像这个字号」的那个。
    best = None
    for pol in ("dark", "light"):
        bs = bands_in(img, x0, x1, y0, y1, pol)
        if not bs:
            continue
        # 行带必须落在本框的横向范围里：上一行的长句会探进框顶，
        # 只按高度筛会把邻行的墨迹当成自己的（第 7 页小标题就是这样被拉高了 30px）。
        ok = [x for x in bs
              if 0.45 * base <= x[1] - x[0] <= 1.35 * base
              and box["x"] - 2 <= x[2] <= box["x"] + box["w"]]
        if not ok:
            continue
        score = (len(ok), -abs((ok[0][1] - ok[0][0]) - 0.72 * base))
        if best is None or score > best[0]:
            best = (score, bs, ok)
    if best is None:
        return None
    _, bs, ok = best
    ink_top = ok[0][0]
    ink_left = min(x[2] for x in ok)
    pitch = None
    if len(bs) >= 3:
        diffs = [bs[i + 1][0] - bs[i][0] for i in range(len(bs) - 1)]
        p = statistics.median(diffs)
        # 行框不可能比最高的字还矮；偏离估值为离谱值说明量到了别的元素
        if p >= 1.02 * max_run and (not est or 0.6 * est <= p <= 1.6 * est):
            pitch = p
    return {"ink_top": ink_top, "ink_left": ink_left, "pitch": pitch, "n": len(bs)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("ir")
    ap.add_argument("--baseline", required=True, help="基准图目录，文件名 Slide_<n>.png")
    ap.add_argument("--suffix", default=".png")
    ap.add_argument("--pattern", default="Slide_{i}{suf}")
    ap.add_argument("--i-offset", type=int, default=0,
                    help="基准图编号相对页序的偏移：希沃导出从 0 起用 0，PowerPoint 从 1 起用 1")
    ap.add_argument("--include-pptx", action="store_true",
                    help="实验性：对 pptx 也做锚点回写（未经充分标定，默认关闭）")
    ap.add_argument("--dry", action="store_true")
    args = ap.parse_args()

    irp = Path(args.ir)
    ir = json.loads(irp.read_text(encoding="utf-8"))
    bdir = Path(args.baseline)
    touched = 0

    for s in ir.get("slides", []):
        idx = s.get("index", 0)
        f = bdir / args.pattern.format(i=idx + args.i_offset, suf=args.suffix)
        if not f.exists():
            continue
        img = np.array(Image.open(f).convert("L")).astype(int)
        for b in s.get("blocks", []):
            if b.get("kind") != "text":
                continue
            paras = (b.get("content") or {}).get("paragraphs") or []
            if not paras:
                continue
            # 默认只处理希沃（enbx 解析器会写 base_size）。
            # PPTX 的墨迹锚点不同：等线/雅黑在行框里压得更低，用希沃标定的
            # CSS_A/CSS_B 反算 dy 会把整块再推低 5–6px。实测太阳课件
            # 30 页平均差异 5.30% → 6.29%，反而更差。除非逐页人工核验，
            # 不要开 --include-pptx。
            base = paras[0].get("base_size")
            if not base:
                if not args.include_pptx:
                    continue
                sizes = [(r.get("style") or {}).get("size") or 0
                         for p in paras for r in p["runs"]]
                sizes = [x for x in sizes if x > 0]
                if not sizes:
                    continue
                base = statistics.mode([round(x, 1) for x in sizes])
            pr = probe_block(img, b, paras[0], base)
            if not pr:
                continue
            if pr["pitch"]:
                for p in paras:
                    p["line_px"] = round(max(base * 1.02, pr["pitch"] - PITCH_FUDGE), 2)
                    p["line_height"] = round(p["line_px"] / base, 2)
            line_px = paras[0].get("line_px") or base * 1.5
            dy = pr["ink_top"] - b["box"]["y"] - CSS_A * line_px + CSS_B * base
            pad = max(0.0, pr["ink_left"] - b["box"]["x"] - 3.0)
            old = b.get("fit") or {}
            # 量出来的落点如果离模型太远，多半是量到了页脚/邻块，宁可退回模型。
            # 第 11 页最下面那道选项就曾被页脚墨迹带偏 58px，直接压住了下一行。
            if "dy" in old and abs(dy - old["dy"]) > 1.0 * base:
                continue
            b["fit"] = {"dy": round(dy, 2), "pad": round(pad, 2)}
            touched += 1

    print(f"[probe] 对齐 {touched} 个文本块")
    if not args.dry:
        irp.write_text(json.dumps(ir, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"[probe] 写回 {irp}")


if __name__ == "__main__":
    main()
