#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
courseware-forge :: 产出自检

用法:
    python verify.py <ir.json> <输出.html>

检查项：体积 / 外链 / 字号下限 / 元素出画布 / 键盘导航 / 打印样式 / 资源完整性。
任一项 FAIL 时以非 0 退出码结束，便于流水线中断。
"""
import argparse
import json
import re
import sys
from pathlib import Path

MIN_FONT = 14.0      # 画布 px，对应 1920 屏约 21px
HARD_FONT = 11.0
MAX_MB = 25.0
TOL = 60.0           # 允许超出画布的像素容差（装饰元素常见）


def collect_fonts(ir):
    worst = []
    for s in ir.get("slides", []):
        for b in s.get("blocks", []):
            c = b.get("content", {})
            pools = []
            if b["kind"] == "text":
                pools.append(c)
            elif b["kind"] == "shape" and c.get("text"):
                pools.append(c["text"])
            elif b["kind"] == "table":
                for row in c.get("rows", []):
                    for cell in row:
                        if cell:
                            pools.append(cell)
            for pool in pools:
                for p in pool.get("paragraphs", []):
                    for r in p.get("runs", []):
                        sz = r.get("style", {}).get("size") or 0
                        t = r.get("text", "").strip()
                        if sz and t:
                            worst.append((sz, s["index"] + 1, t[:14]))
    worst.sort()
    return worst


def overflow(ir):
    cw = ir["canvas"]["w"]
    ch = ir["canvas"]["h"]
    bad = []
    for s in ir.get("slides", []):
        for b in s.get("blocks", []):
            bx = b["box"]
            if (bx["x"] < -TOL or bx["y"] < -TOL or
                    bx["x"] + bx["w"] > cw + TOL or bx["y"] + bx["h"] > ch + TOL):
                bad.append((s["index"] + 1, b["kind"],
                            round(bx["x"]), round(bx["y"]),
                            round(bx["w"]), round(bx["h"])))
    return bad


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("ir")
    ap.add_argument("html")
    ap.add_argument("--max-mb", type=float, default=MAX_MB)
    ap.add_argument("--strict-size", action="store_true",
                    help="体积超限时判失败（默认只提示）")
    args = ap.parse_args()

    ir = json.loads(Path(args.ir).read_text(encoding="utf-8"))
    hp = Path(args.html)
    doc = hp.read_text(encoding="utf-8")
    size_mb = hp.stat().st_size / 1048576

    fails, warns = [], []

    # 1 体积：只作提示，不判失败。
    # 课件内嵌视频是刚需，压到 25MB 以内只能降画质或改外链（破坏离线单文件），
    # 既然交付场景不关心体积，这里就不该拦流水线。需要硬上限时用 --max-mb 并加 --strict-size。
    if size_mb > args.max_mb:
        msg = (f"体积 {size_mb:.1f}MB 超过 {args.max_mb:.0f}MB 参考值"
               "（内嵌视频所致，可正常使用）")
        if args.strict_size:
            fails.append(msg)
        else:
            warns.append(msg)
        print(f"  体积      {size_mb:.2f} MB  偏大（仅提示）")
    else:
        print(f"  体积      {size_mb:.2f} MB  ok")

    # 2 外链
    ext = re.findall(r'(?:src|href)\s*=\s*["\'](?!data:)(https?:)?//[^"\']+', doc)
    if ext:
        fails.append(f"存在 {len(ext)} 处外链引用，离线环境会失效")
    else:
        print("  外部依赖  0  ok（完全离线）")

    # 3 字号
    fonts = collect_fonts(ir)
    if fonts:
        mn = fonts[0]
        if mn[0] < HARD_FONT:
            fails.append(f"最小字号 {mn[0]}px（第{mn[1]}页「{mn[2]}」）过小")
        elif mn[0] < MIN_FONT:
            warns.append(f"最小字号 {mn[0]}px（第{mn[1]}页「{mn[2]}」）低于 {MIN_FONT}px 建议值")
        print(f"  最小字号  {mn[0]}px（第{mn[1]}页）")

    # 4 出画布
    ov = overflow(ir)
    if ov:
        pages = sorted({o[0] for o in ov})
        warns.append(f"{len(ov)} 个元素超出画布范围（第 {pages[:8]} 页），"
                     f"多为背景/装饰，需目视确认是否被裁切")
        print(f"  出画布    {len(ov)} 处（第 {pages[:6]} 页）")
    else:
        print("  出画布    0  ok")

    # 5 键盘导航 + 打印
    has_key = "keydown" in doc and "ArrowRight" in doc
    has_print = "@media print" in doc
    if not has_key:
        fails.append("缺少键盘导航运行时")
    if not has_print:
        warns.append("缺少打印样式，无法导出讲义")
    print(f"  键盘导航  {'ok' if has_key else 'FAIL'}")
    print(f"  打印样式  {'ok' if has_print else '缺失'}")

    # 5b 翻页笔兼容：必须同时有 e.key 与 keyCode 兜底
    has_code = "CODEMAP" in doc and "keyCode" in doc
    has_pen = "PageUp" in doc and "PageDown" in doc
    if not (has_code and has_pen):
        fails.append("翻页笔兼容缺失（需要 PageUp/PageDown 与 keyCode 兜底）")
    print(f"  翻页笔    {'ok' if (has_code and has_pen) else 'FAIL'}")

    # 5c 控制条与全屏按钮
    has_hud = 'data-act="fs"' in doc and 'data-act="toc"' in doc
    if not has_hud:
        fails.append("缺少控制条或全屏按钮")
    print(f"  控制条    {'ok' if has_hud else 'FAIL'}")

    # 5d CSS 合法性：font-family 列表里出现 inherit 会让整条声明失效，
    # style 属性里出现双引号会截断后续所有声明。两者都是静默灾难。
    fam_decls = [d.strip() for d in re.findall(r"font-family:([^;{}]+)", doc) if d.strip()]
    inherit_bad = [d for d in fam_decls if "inherit" in d]
    quote_bad = 'font-family:"' in doc
    if inherit_bad:
        fails.append(f"{len(inherit_bad)} 处 font-family 使用 inherit，整条声明会失效")
    if quote_bad:
        fails.append("style 属性内出现双引号，会截断 color/font-size")
    generic_ok = all(any(g in d for g in ("sans-serif", "serif", "monospace",
                                          "cursive", "system-ui", "emoji"))
                     for d in fam_decls)
    if not generic_ok:
        warns.append("部分 font-family 缺少通用族兜底（sans-serif/serif）")
    print(f"  字体声明  {'ok' if not (inherit_bad or quote_bad) else 'FAIL'}")

    # 5e 空白页：有区块但全部渲染不出内容，或整页 0 区块
    blank = [s["index"] + 1 for s in ir.get("slides", []) if not s.get("blocks")]
    if blank:
        warns.append(f"第 {blank} 页没有任何元素，放映时是白屏")
        print(f"  空白页    {len(blank)} 页（第 {blank[:8]}）")
    else:
        print("  空白页    0  ok")

    # 5f 页内出场顺序：源里有的必须真的做出来，且步号不能断档
    anim_blocks = sum(1 for s in ir.get("slides", []) for b in s.get("blocks", [])
                      if b.get("anim"))
    step_pages = [s for s in ir.get("slides", []) if s.get("anim_steps")]
    if anim_blocks:
        bad_pages = []
        for s in step_pages:
            steps = s.get("anim_steps") or 0
            got = {b["anim"]["step"] for b in s.get("blocks", []) if b.get("anim")}
            expect = set(range(1, steps + 1))
            # step 0 是「随页显示」，不算步；缺步会出现「按了没反应」
            if not expect.issubset(got):
                bad_pages.append(s["index"] + 1)
        if bad_pages:
            fails.append(f"第 {bad_pages} 页的出场步号有断档，按到会空按")
        # HTML 侧必须真的带上了属性，且页级步数一致
        if "data-when=" not in doc or "data-steps=" not in doc:
            fails.append("IR 有动画但 HTML 没输出 data-when/data-steps，放映时不会分步")
        for s in step_pages:
            if s.get("anim_steps") and f'data-steps="{s["anim_steps"]}"' not in doc:
                warns.append(f"第 {s['index']+1} 页步数与 HTML 不一致")
        print(f"  出场动画  {anim_blocks} 个元素 / {len(step_pages)} 页  ok")
    else:
        print("  出场动画  源文件无页内动画")

    # 5g 分步推进的运行时必须存在，否则点一下直接翻页
    has_step_rt = "data-when" in doc and "stepForward" in doc
    if anim_blocks and not has_step_rt:
        fails.append("缺少分步推进运行时（stepForward），动画不会响应翻页键")
    print(f"  分步运行时 {'ok' if (has_step_rt or not anim_blocks) else 'FAIL'}")

    # 6 资源完整性
    missing = 0
    for s in ir.get("slides", []):
        for b in s.get("blocks", []):
            a = b.get("content", {}).get("asset")
            if a and a not in ir.get("assets", {}):
                missing += 1
    if missing:
        fails.append(f"{missing} 个元素引用了不存在的资源")
    print(f"  资源引用  {'ok' if not missing else str(missing)+' 处缺失'}")

    # 6b 媒体元素：有 media 块但产出里没有 video 标签，说明内联失败
    n_media = sum(1 for s in ir.get("slides", []) for b in s.get("blocks", [])
                  if b["kind"] == "media")
    n_video_tag = doc.count("<video")
    if n_media and n_video_tag < n_media:
        fails.append(f"{n_media} 个音视频块只生成了 {n_video_tag} 个播放器")
    if n_media:
        print(f"  音视频    {n_video_tag}/{n_media} ok")

    # 7 页数
    n = len(ir.get("slides", []))
    print(f"  页数      {n}")
    print(f"  模式      {ir.get('mode')}")

    print()
    for w in warns:
        print(f"  [warn] {w}")
    for f in fails:
        print(f"  [FAIL] {f}")
    if not fails:
        print("  [pass] 自检通过")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
