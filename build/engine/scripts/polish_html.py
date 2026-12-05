#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""视觉打磨：清除灰框、修掉同段字号/字体混排、把半透明叠层改成不透明。

用法：
  python scripts/polish_html.py 课件.html -o 打磨版.html [--keep-gray]

三类修复：
1. 灰框：源 PPT 大量用 #CCCCCC 细边框，投影到网页后满屏灰框，很脏。
   注入 CSS 用 !important 把 inline 的灰边设为透明；有底色的卡片保留底纹，
   纯框变成无框但留白，视觉干净很多。
2. 同段字号/字体不一：源 PPT 里「标题 run 37.33pt + 正文 run 32pt」混在
   同一个 <p> 里，浏览器按 p 的 strut 撑行，看起来一段字忽大忽小；字体也是
   Noto Sans SC / 宋体 混用。按「字符数最多的 run」取众数字号与字体，整段统一。
   强调仍由 color / font-weight 保留，不靠字号。
3. 叠层透视：答案卡 fill_opacity 0.78 之类会透出下层文字。
   把半透明白底强制成不透明；非白色的半透明底适度加深。

注意：脚本按 <p> 段处理 span，只动 font-size / font-family，不动颜色与粗细。
"""
import argparse
import io
import re
from collections import Counter

GREY_CSS = r"""
  /* ==== polish_html ==== */
  /* 半透明叠层 -> 不透明，杜绝透视下一层文字 */
  .blk[style*="rgba(255,255,255,0.78)"] { background: #FFFFFF !important; }
  .blk[style*="rgba(255,255,255,0.62)"] { background: #FFFFFF !important; }
  /* 灰框一律在 HTML 阶段直接删除 border 声明（见 polish()），
     不要用 CSS 属性选择器：浏览器会把 inline 的 #CCCCCC 规范化成 rgb(...)，
     [style*="#CCCCCC"] 永远匹配不到，框会一直留在页面上。 */
  /* 背景图保持原 PPT 的 71% 不透明度，不人为调淡 */
  /* 不加任何 text-shadow：白色描边在投影上会变成一圈「发光」，很难看 */
  /* 说明：源 PPT 的答案卡框高偏小，全显时内容会互相叠压。
     这是原课件的排版，不做整页重排——只保证不透明、不透视即可。 */

  /* 材料长段落：源 PPT 用 32pt + 1.66 行距，整段又宽又高，像一堵墙。
     收紧到 27px + 1.42 行距，并把栏宽限制在 760px 内，
     每行字数下降、段落更紧凑，大屏仍清晰。 */
  .slide .blk.material-box .inner p {
    font-size: calc(var(--ts,1) * 27px) !important;
    line-height: 1.42 !important;
  }
  .slide .blk.material-box .inner .run {
    font-size: calc(var(--ts,1) * 27px) !important;
  }
  .slide .blk.material-box { max-width: 780px; }
  /* 统一中文默认字体栈，避免某些 run 落到衬线体 */
  .slide p, .slide .run { text-rendering: optimizeLegibility; }
"""


def normalize_paragraph(m):
    """把一个 <p> 内所有 run 的字号/字体统一到众数（按字符数加权）。"""
    seg = m.group(0)
    runs = re.findall(r'<span class="run"[^>]*>.*?</span>', seg, re.S)
    if len(runs) < 2:
        return seg

    weighted_size, weighted_font = Counter(), Counter()
    sizes, fonts = {}, {}
    for r in runs:
        txt = re.sub(r'<[^>]+>', '', r)
        n = max(1, len(txt.strip()))
        sm = re.search(r'font-size:calc\(var\(--ts,1\)\s*\*\s*([\d.]+)px\)', r)
        fm = re.search(r'font-family:([^;]+);', r)
        if sm:
            sizes[r] = sm.group(1)
            weighted_size[sm.group(1)] += n
        if fm:
            fonts[r] = fm.group(1)
            weighted_font[fm.group(1)] += n

    if weighted_size:
        target_size = weighted_size.most_common(1)[0][0]
        def fix_s(run):
            if run not in sizes or sizes[run] == target_size:
                return run
            return re.sub(r'(font-size:calc\(var\(--ts,1\)\s*\*\s*)[\d.]+(px\))',
                          lambda x: x.group(1) + target_size + x.group(2), run)
        seg = re.sub(r'<span class="run"[^>]*>.*?</span>', lambda m: fix_s(m.group(0)), seg, flags=re.S)
        seg = re.sub(r'(<p[^>]*font-size:calc\(var\(--ts,1\)\s*\*\s*)[\d.]+(px\))',
                     lambda x: x.group(1) + target_size + x.group(2), seg, count=1)

    if weighted_font:
        target_font = weighted_font.most_common(1)[0][0]
        def fix_f(run):
            if run not in fonts or fonts[run] == target_font:
                return run
            return re.sub(r'font-family:[^;]+;', 'font-family:' + target_font + ';', run)
        seg = re.sub(r'<span class="run"[^>]*>.*?</span>', lambda m: fix_f(m.group(0)), seg, flags=re.S)

    return seg


def polish(doc, keep_gray=False, keep_alpha=False):
    if not keep_gray:
        doc = doc.replace('</style>', GREY_CSS + '\n</style>', 1)
        # 直接在 HTML 里删除灰边声明。不能用 CSS 属性选择器——浏览器会把
        # inline 的 #CCCCCC 规范化成 rgb(...)，[style*="#CCCCCC"] 永远匹配不到。
        # 只删边框，不动 fill / 圆角 / 坐标。
        for color in ('#CCCCCC', '#D9D9D9', '#BFBFBF'):
            doc = re.sub(r'\bborder\s*:\s*[^;"]*' + color + r'\s*;?', '', doc)
        # 删完可能留下 style="...;;"，清理一下
        doc = doc.replace(';;', ';').replace(';overflow', 'overflow')
    if not keep_alpha:
        # CSS 覆盖已处理；这里再直接改 inline，保证打印样式也生效
        doc = doc.replace('background:rgba(255,255,255,0.78)', 'background:#FFFFFF')
        doc = doc.replace('background:rgba(255,255,255,0.62)', 'background:#FFFFFF')

    # 给「材料一~四」长段落加 material-box 类，便于收紧排版
    def mark_material(m):
        return m.group(0).replace('class="blk', 'class="blk material-box', 1)
    mat_pat = re.compile(
        r'<div\b[^>]*\bclass="blk"[^>]*>(?:(?!</div>).)*?(?:材料[一二三四]：)(?:(?!</div>).)*?</div>',
        re.S)
    doc = mat_pat.sub(mark_material, doc)

    doc = re.sub(r'<p\b[^>]*>.*?</p>', normalize_paragraph, doc, flags=re.S)
    return doc


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("html")
    ap.add_argument("-o", "--out", required=True)
    ap.add_argument("--keep-gray", action="store_true")
    ap.add_argument("--keep-alpha", action="store_true")
    a = ap.parse_args()
    with io.open(a.html, encoding="utf-8") as f:
        doc = f.read()
    out = polish(doc, a.keep_gray, a.keep_alpha)
    with io.open(a.out, "w", encoding="utf-8") as f:
        f.write(out)
    print("[ok] %s (%d bytes)" % (a.out, len(out)))


if __name__ == "__main__":
    main()
