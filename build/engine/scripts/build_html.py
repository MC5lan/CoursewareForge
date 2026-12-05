#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
courseware-forge :: IR -> 单文件 HTML

用法:
    python build_html.py <ir.json> [-o 输出.html] [--quality 82] [--max-width 2880]

资源全部 base64 内联，产出可离线放映的单个 HTML 文件。
"""
import argparse
import base64
import html as H
import io
import json
import re
import sys
from pathlib import Path

ASSETS_DIR = Path(__file__).resolve().parent.parent / "assets"

VALIGN = {"top": "flex-start", "middle": "center", "bottom": "flex-end",
          "center": "center"}


def esc(s):
    return H.escape(str(s), quote=False)


def esc_attr(s):
    return H.escape(str(s), quote=True)


# ---------- 字体 ----------
# 源课件的字体名多是中文名，不能直接写进 CSS，必须给出跨平台回退链。
# 关键：绝不能把 inherit 写进 font-family 的列表里 —— 它只能作为整条属性的
# 值，混在列表里会让整条声明被判无效而被丢弃，于是所有字体统一退回父级，
# 表现为"标题和正文字体一模一样"。这就是字体不一致的根因。

DEFAULT_FONT = ('"Microsoft YaHei","PingFang SC","Hiragino Sans GB",'
                '"Noto Sans CJK SC","Source Han Sans SC",sans-serif')

FONT_STACK = {
    "微软雅黑": '"Microsoft YaHei","PingFang SC","Hiragino Sans GB","Noto Sans CJK SC",sans-serif',
    "microsoftyahei": '"Microsoft YaHei","PingFang SC","Hiragino Sans GB","Noto Sans CJK SC",sans-serif',
    "雅黑": '"Microsoft YaHei","PingFang SC","Noto Sans CJK SC",sans-serif',
    "宋体": '"SimSun","Songti SC","STSong","Noto Serif CJK SC",serif',
    "simsun": '"SimSun","Songti SC","STSong","Noto Serif CJK SC",serif',
    "新宋体": '"NSimSun","SimSun","Songti SC",monospace,serif',
    "华文中宋": '"STZhongsong","SimSun","Songti SC","Noto Serif CJK SC",serif',
    "stzhongsong": '"STZhongsong","SimSun","Songti SC",serif',
    "华文细黑": '"STXihei","Microsoft YaHei","PingFang SC",sans-serif',
    "stxihei": '"STXihei","Microsoft YaHei","PingFang SC",sans-serif',
    "华文楷体": '"STKaiti","KaiTi","Kaiti SC",serif',
    "stkaiti": '"STKaiti","KaiTi","Kaiti SC",serif',
    "华文仿宋": '"STFangsong","FangSong","FangSong_GB2312",serif',
    "黑体": '"SimHei","Heiti SC","STHeiti","Noto Sans CJK SC",sans-serif',
    "simhei": '"SimHei","Heiti SC","STHeiti","Noto Sans CJK SC",sans-serif',
    "楷体": '"KaiTi","Kaiti SC","STKaiti","TW-Kai",serif',
    "楷体gb2312": '"KaiTi","Kaiti_GB2312","STKaiti",serif',
    "kaiti": '"KaiTi","Kaiti SC","STKaiti",serif',
    "仿宋": '"FangSong","FangSong_GB2312","STFangsong",serif',
    "仿宋gb2312": '"FangSong","FangSong_GB2312","STFangsong",serif',
    "fangsong": '"FangSong","FangSong_GB2312","STFangsong",serif',
    "等线": '"DengXian","Microsoft YaHei","PingFang SC",sans-serif',
    "dengxian": '"DengXian","Microsoft YaHei","PingFang SC",sans-serif',
    "幼圆": '"YouYuan","Microsoft YaHei",sans-serif',
    "隶书": '"LiSu","STLiti","STKaiti",serif',
    "方正舒体": '"FZShuTi","STXingkai",cursive',
    "方正姚体": '"FZYaoTi","STKaiti",serif',
    "思源黑体": '"Source Han Sans SC","Noto Sans CJK SC","Microsoft YaHei",sans-serif',
    "思源宋体": '"Source Han Serif SC","Noto Serif CJK SC","SimSun",serif',
    "arial": 'Arial,Helvetica,"Microsoft YaHei",sans-serif',
    "helvetica": 'Helvetica,Arial,"Microsoft YaHei",sans-serif',
    "timesnewroman": '"Times New Roman",Times,"SimSun",serif',
    "times": 'Times,"Times New Roman","SimSun",serif',
    "calibri": 'Calibri,"Microsoft YaHei",sans-serif',
    "cambria": 'Cambria,"SimSun",serif',
    "georgia": 'Georgia,"SimSun",serif',
    "verdana": 'Verdana,Arial,"Microsoft YaHei",sans-serif',
    "tahoma": 'Tahoma,Arial,"Microsoft YaHei",sans-serif',
    "segoeui": '"Segoe UI","Microsoft YaHei",sans-serif',
    "couriernew": '"Courier New",Courier,monospace',
    "consolas": 'Consolas,"Courier New",monospace',
    "monaco": 'Monaco,Consolas,monospace',
    "impact": 'Impact,Arial,sans-serif',
    "symbol": '"Segoe UI Symbol","Microsoft YaHei",sans-serif',
    "wingdings": 'Wingdings,"Segoe UI Symbol",sans-serif',
}

# 含子串匹配，按长度倒序，避免"华文中宋"被"宋体"截走
_FUZZY_KEYS = sorted(FONT_STACK.keys(), key=len, reverse=True)


def _norm_font(s):
    return re.sub(r"[\s_\-]+", "", str(s)).lower()


FONT_INDEX = {_norm_font(k): v for k, v in FONT_STACK.items()}


def _resolve_font(name):
    if not name:
        return DEFAULT_FONT
    raw = str(name).strip()
    if not raw:
        return DEFAULT_FONT
    cleaned = re.sub(r"[（(].*?[)）]", "", raw)
    cleaned = re.sub(
        r"\s*(Regular|Bold|Italic|Light|Medium|Semibold|Black|Heavy)$",
        "", cleaned, flags=re.I).strip()
    n = _norm_font(cleaned)
    if n in FONT_INDEX:
        return FONT_INDEX[n]
    for k in _FUZZY_KEYS:
        if k and len(k) >= 2 and k in n:
            return FONT_INDEX[k]
    # 未知字体：保留原名（本机装了就能用），再挂通用兜底
    return f'"{raw}",' + DEFAULT_FONT


def font_stack(name):
    """把源字体名映射为带完整回退链的 CSS font-family 值。

    返回值会写进 style="..." 属性，所以字体名必须用单引号 ——
    用双引号会提前闭合 style 属性，后面所有声明（color / font-weight /
    font-size）全部失效，表现为"字体颜色不对、粗细不对、字体不生效"。
    """
    return _resolve_font(name).replace('"', "'")


# ---------- 资源内联 ----------

def to_data_uri(asset, quality=82, max_w=2880, base_dir=None):
    p = Path(asset["path"])
    if not p.exists() and base_dir is not None:
        # ir.json 里的路径是解析时相对当时工作目录记下的，换目录构建就会找不到。
        # 回落到 ir.json 同级的 assets/ 目录，构建脚本在任何位置跑都能出完整文件。
        alt = Path(base_dir) / "assets" / p.name
        if alt.exists():
            p = alt
    if not p.exists():
        return None
    ext = p.suffix.lower()
    if ext == ".svg":
        b = p.read_bytes()
        return "data:image/svg+xml;base64," + base64.b64encode(b).decode()
    if asset["type"] == "video" or asset["type"] == "audio":
        cp = p.with_name(p.stem + ".cw" + p.suffix)
        data = cp.read_bytes() if cp.exists() else p.read_bytes()
        mime = "video/mp4" if ext in (".mp4", ".m4v") else "audio/mpeg"
        return f"data:{mime};base64," + base64.b64encode(data).decode()
    if asset["type"] != "image":
        return None
    try:
        from PIL import Image
        im = Image.open(p)
        has_alpha = im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info)
        im = im.convert("RGBA" if has_alpha else "RGB")
        if max_w and im.width > max_w:
            h = int(im.height * max_w / im.width)
            im = im.resize((max_w, h), Image.LANCZOS)
        buf = io.BytesIO()
        im.save(buf, "WEBP", quality=quality, method=4)
        data = buf.getvalue()
        if len(data) >= p.stat().st_size and p.stat().st_size < 400_000:
            data = p.read_bytes()
            mime = "image/png" if ext == ".png" else "image/jpeg"
            return f"data:{mime};base64," + base64.b64encode(data).decode()
        return "data:image/webp;base64," + base64.b64encode(data).decode()
    except Exception as e:
        print(f"[warn] 图片处理失败 {p.name}: {e}", file=sys.stderr)
        try:
            mime = "image/png" if ext == ".png" else "image/jpeg"
            return f"data:{mime};base64," + base64.b64encode(p.read_bytes()).decode()
        except Exception:
            return None


# ---------- 片段渲染 ----------

def runs_html(runs):
    """字号写成 calc(var(--ts,1)*Npx)，供运行时做溢出自适应缩字。"""
    out = []
    for r in runs:
        st = r.get("style", {})
        # 段内软换行（a:br）：直接输出 br，字号由所在 span 继承
        if r.get("br"):
            out.append("<br>")
            continue
        css = [f"font-size:calc(var(--ts,1) * {st.get('size', 20)}px)"]
        css.append("font-family:" + font_stack(st.get("family")))
        if st.get("weight") == 700:
            css.append("font-weight:700")
        if st.get("italic"):
            css.append("font-style:italic")
        if st.get("underline"):
            css.append("text-decoration:underline")
        if st.get("color"):
            css.append(f"color:{st['color']}")
        op = st.get("opacity", 1)
        if op is not None and op < 0.99:
            css.append(f"opacity:{op}")
        # 上标 / 下标：数学课的 sin²30°、化学的 H₂O 全靠这个属性。
        # 丢了 baseline 只会看到 "sin230°"，公式直接错。
        bl = st.get("baseline") or 0
        if bl > 0:
            css.append(f"font-size:calc(var(--ts,1) * {round(st.get('size', 20) * 0.62, 2)}px)")
            css.append("vertical-align:super")
            css.append("line-height:0")
        elif bl < 0:
            css.append(f"font-size:calc(var(--ts,1) * {round(st.get('size', 20) * 0.62, 2)}px)")
            css.append("vertical-align:sub")
            css.append("line-height:0")
        out.append(f'<span class="run" style="{";".join(css)}">{esc(r.get("text", ""))}</span>')
    return "".join(out)


def paras_html(content):
    """段落自身必须带上字号，否则 line-height 倍数按继承的 16px 计算，
    会出现「行高 19px 装 31px 的字」的严重重叠。

    行高一律用绝对 px（希沃/PPT 的行距本身就是绝对行距）：
    同一段里混排 30.67px 引题和 25.33px 正文时，倍数行高会让行框取大值，
    整段被撑高、断行全乱；写死 px 则与源课件一致，大字号只会溢出到
    相邻行框里（源课件本来就是这么排的）。"""
    parts = []
    for i, p in enumerate(content.get("paragraphs", [])):
        lh_px = p.get("line_px")
        al = p.get("align", "left")
        runs = p.get("runs", [])
        mx = max([(r.get("style", {}).get("size") or 0) for r in runs] or [0])
        # 段落自身的字号必须是「基准字号」而不是最大字号：浏览器把段落的
        # strut 行框按这个字号的字面高度撑开（中文字体的字面高度约 1.8em），
        # 段首放一个 30.67px 的引题而正文是 25.33px 时，整段每一行都会被
        # 撑高 4px，八行下来歪出三十多像素。run 自己带字号，不影响显示大小。
        pfs = p.get("base_size") or mx
        fs = f";font-size:calc(var(--ts,1) * {pfs}px)" if pfs else ""
        if lh_px:
            lh = f"calc(var(--ts,1) * {lh_px}px)"
        else:
            lh = p.get("line_height", 1.35)
        # 段前距 / 段后距：PPT 的 spcBef、spcAft，用于分隔问答等段落。
        # 相邻 margin 会塌陷（max 而不是相加），所以把 spcBef+spcAft 合并到
        # margin-top 上，否则段间空隙只有 PowerPoint 里的一半。
        sb = p.get("space_before") or 0
        sa = p.get("space_after") or 0
        mt = f";margin-top:calc(var(--ts,1) * {sb + sa}px)" if i and (sb + sa) else ""
        mb = f";margin-bottom:calc(var(--ts,1) * {sa}px)" if sa else ""
        parts.append(
            f'<p style="text-align:{al};line-height:{lh}{fs}{mt}{mb}">{runs_html(runs)}</p>')
    return "".join(parts)


def box_css(box, extra=""):
    css = (f"left:{box['x']}px;top:{box['y']}px;"
           f"width:{box['w']}px;height:{box['h']}px;")
    if box.get("rot"):
        css += f"transform:rotate({box['rot']}deg);"
    if extra:
        css += extra.rstrip(";") + ";"
    return css


def max_size_of(content):
    mx = 0
    for p in content.get("paragraphs", []):
        for r in p.get("runs", []):
            mx = max(mx, r.get("style", {}).get("size") or 0)
    return mx


def svg_num_list(d):
    """抓出路径里的数字（够用即可：连线都是 M x,y L x,y 这种两段直笔）。"""
    return [float(v) for v in re.findall(r"-?\d+\.?\d*(?:[eE][-+]?\d+)?", d or "")]


def arrow_polygon(x1, y1, ux, uy, alen, half):
    bx, by = x1 - ux * alen, y1 - uy * alen
    px, py = -uy * half, ux * half
    return "%.2f,%.2f %.2f,%.2f %.2f,%.2f" % (
        x1, y1, bx + px, by + py, bx - px, by - py)


def line_html(box, content, opcss):
    """连线（开放路径）。

    希沃/PPT 的 <Path> 是「未缩放」的原始坐标，和元素 Width/Height 不成比例
    （实测 39.96×48.19 的框里写着 M0,0L50.133,88.867），照 viewBox 直接套会被
    preserveAspectRatio=none 拉长、拉歪——这就是箭头指向错位的原因。
    真实端点写在 PresetGeometry/Adjusts：Id=0 起点、Id=1 终点，值是包围盒内的
    归一化坐标，用它还原端点，再按线宽单独补一个三角箭头（PPT 的 TailEnd）。
    """
    w, h = float(box["w"]), float(box["h"])
    adj = content.get("adjusts")
    if adj and len(adj) == 2:
        x0, y0 = adj[0][0] * w, adj[0][1] * h
        x1, y1 = adj[1][0] * w, adj[1][1] * h
    else:
        nums = svg_num_list(content.get("path"))
        if len(nums) < 4:
            return ""
        px, py, qx, qy = nums[0], nums[1], nums[2], nums[3]
        # 路径坐标没有尺度信息时，按包围盒等比映射回元素坐标
        rx, ry = abs(qx - px), abs(qy - py)
        kx = (w / rx) if rx > 0.01 else 1.0
        ky = (h / ry) if ry > 0.01 else 1.0
        x0, x1 = min(px, qx) * kx, max(px, qx) * kx
        y0, y1 = min(py, qy) * ky, max(py, qy) * ky

    line = content.get("line") or {}
    sw = float(line.get("width") or 0)
    color = line.get("color") or "#4E9AB3"
    arrows = content.get("arrows") or {}

    dx, dy = x1 - x0, y1 - y0
    dist = (dx * dx + dy * dy) ** 0.5 or 1.0
    ux, uy = dx / dist, dy / dist

    # PPT「中等」三角箭头：长约 3.4 倍线宽，半宽约 1.65 倍线宽（按希沃原版实测）。
    alen = sw * 3.4
    half = sw * 1.65
    parts = []
    cap = content.get("cap") or ("round" if not arrows else "butt")
    parts.append(
        f'<line x1="{x0:.2f}" y1="{y0:.2f}" x2="{x1:.2f}" y2="{y1:.2f}" '
        f'stroke="{color}" stroke-width="{sw}" stroke-linecap="{cap}"/>')
    if alen > 0:
        if "tail" in arrows:
            parts.append(f'<polygon points="{arrow_polygon(x1, y1, ux, uy, alen, half)}" '
                         f'fill="{color}"/>')
        if "head" in arrows:
            parts.append(f'<polygon points="{arrow_polygon(x0, y0, -ux, -uy, alen, half)}" '
                         f'fill="{color}"/>')

    return (f'<div class="blk" style="{box_css(box)}{opcss}">'
            f'<svg viewBox="0 0 {w:.2f} {h:.2f}" preserveAspectRatio="none" '
            f'style="position:absolute;inset:0;width:100%;height:100%;overflow:visible">'
            f'{"".join(parts)}</svg></div>')


def render_block(b, uris, mode, canvas=None):
    box = b["box"]
    kind = b["kind"]
    op = b.get("opacity", 1)
    opcss = f";opacity:{op}" if op is not None and op < 0.99 else ""
    ch = (canvas or {}).get("h", 720)
    reveal = (b.get("interaction") or {}).get("reveal") == "click"

    if kind == "text":
        c = b["content"]
        va = VALIGN.get(c.get("valign", "top"), "flex-start")
        box = dict(box)
        # 文本块的定位由解析阶段给出的 fit 决定：希沃把墨迹压在行框底部，
        # 浏览器上下平分行距，两者差 dy；负坐标不再硬归零——源课件里
        # 顶部标题本来就贴着/超出上边界，归零会把标题整体推低近一个字。
        fit = b.get("fit") or {}
        box["y"] = box["y"] + fit.get("dy", 0)
        pad = fit.get("pad") or 0
        pad_css = f"padding-left:{pad}px;padding-right:{pad}px;" if pad else ""
        biggest = max_size_of(c)
        # 高度至少能装下一行时才锁高（锁高才能做溢出检测与缩字），
        # 否则给 min-height 让内容自然撑开，避免把单行标签裁掉。
        lock = box["h"] >= biggest * 1.2
        height_css = (f"height:{box['h']}px;overflow:hidden;" if lock
                      else f"min-height:{box['h']}px;")
        extra = "cursor:pointer;" if reveal else ""
        attrs = ' data-reveal class="blk txt reveal-hidden"' if reveal else ' class="blk txt"'
        return (f'<div{attrs} style="left:{box["x"]}px;top:{box["y"]}px;'
                f'width:{box["w"]}px;{height_css}{pad_css}justify-content:{va}{opcss};{extra}">'
                f'<div class="inner">{paras_html(c)}</div></div>')

    if kind == "image":
        uri = uris.get(b["content"].get("asset"))
        if not uri:
            return ""
        fitv = b["content"].get("fit", "fill")
        return (f'<div class="blk vector" style="{box_css(box)}{opcss}">'
                f'<img class="img" src="{uri}" alt="" style="object-fit:{fitv}"></div>')

    if kind == "media":
        uri = uris.get(b["content"].get("asset"))
        if not uri:
            return ""
        c = b["content"]
        # 不用原生 controls：课件里露出播放器皮肤（时间轴、音量、全屏图标）
        # 非常难看。改成点击画面播放/暂停 + 底部细化进度条。
        attrs = 'playsinline preload="metadata" tabindex="-1" data-nogo'
        poster = uris.get(c.get("poster"))
        if poster:
            attrs += f' poster="{poster}"'
        if c.get("autoplay"):
            attrs += " autoplay"
        if c.get("loop"):
            attrs += " loop"
        return (f'<div class="blk mbox" style="{box_css(box)}{opcss}" data-nogo>'
                f'<video class="media-box" src="{uri}" {attrs}></video>'
                f'<div class="vbar" aria-hidden="true"><i></i></div></div>')

    if kind == "table":
        c = b["content"]
        cols = c.get("cols") or []
        colgroup = "".join(f'<col style="width:{x}px">' for x in cols)
        bd = c.get("border", "#D0D0D0")
        bw = c.get("border_width", 1)
        rows = []
        for ri, row in enumerate(c.get("rows", [])):
            tds = []
            for cell in row:
                if not cell:
                    tds.append(f'<td style="border:{bw}px solid {bd}"></td>')
                    continue
                va = VALIGN.get(cell.get("valign", "middle"), "center")
                # 单元格底色是半透明 ARGB（如 #C2123C52 = 76% 深蓝），
                # 不铺的话背景图会直接透出来，整张表和原版完全不像。
                fill = cell.get("fill")
                cell_bg = ""
                if fill:
                    fo = cell.get("fill_opacity", 1)
                    fo = 1 if fo is None else fo
                    r_, g_, b_ = (int(fill[i:i + 2], 16) for i in (1, 3, 5))
                    cell_bg = f";background:rgba({r_},{g_},{b_},{round(fo, 3)})"
                span = ""
                if cell.get("colspan", 1) > 1:
                    span += f' colspan="{cell["colspan"]}"'
                if cell.get("rowspan", 1) > 1:
                    span += f' rowspan="{cell["rowspan"]}"'
                tds.append(
                    f'<td{span} style="border:{bw}px solid {bd}{cell_bg}">'
                    f'<div class="txt-in" style="position:relative;overflow:visible;'
                    f'justify-content:{va}"><div class="inner">'
                    f'{paras_html(cell)}</div></div></td>')
            rows.append("<tr>" + "".join(tds) + "</tr>")
        return (f'<div class="blk" style="{box_css(box)}{opcss}">'
                f'<table class="tbl"><colgroup>{colgroup}</colgroup>'
                f'{"".join(rows)}</table></div>')

    if kind == "shape":
        c = b["content"]
        geo = c.get("geometry", "rect")
        fill = c.get("fill")
        fop = c.get("fill_opacity", 1) or 1
        line = c.get("line")
        if geo == "ellipse":
            radius = "50%"
        elif geo == "roundRect":
            radius = c.get("radius") or min(box["w"], box["h"]) * 0.12
        else:
            radius = c.get("radius") or 0
        border = ""
        if line and line.get("width"):
            border = f"border:{line['width']}px solid {line.get('color', '#ccc')};"

        inner_html = ""
        if c.get("text"):
            va = VALIGN.get(c["text"].get("valign", "middle"), "center")
            inner_html = (f'<div class="txt-in" style="justify-content:{va}">'
                          f'<div class="inner">{paras_html(c["text"])}</div></div>')

        # 连线：开放路径（无填充）一律走专用渲染（还原真实端点 + 三角箭头）。
        if c.get("open") and c.get("path") and not c.get("paths") and not c.get("fill"):
            out = line_html(box, c, opcss)
            if out:
                return out

        # 自定义几何：按真实路径画成 SVG。绝不能退化成矩形填充，
        # 否则包围盒远大于实际图形时会整块盖住下面的内容。
        # 兼容两种 IR 写法：pptx 出 paths 数组，enbx 出单条 path 字符串。
        paths = c.get("paths")
        if geo == "path" or paths:
            items = list(paths) if paths else ([{"w": box["w"], "h": box["h"], "d": c["path"]}]
                                               if c.get("path") else [])
            if not items:
                return ""
            fill_attr = fill or "none"
            stroke_attr = (line or {}).get("color") or "none"
            sw = (line or {}).get("width") or 0
            svgs = []
            for p in items:
                pw = p.get("w") or box["w"] or 1
                ph = p.get("h") or box["h"] or 1
                svgs.append(
                    f'<svg viewBox="0 0 {pw} {ph}" preserveAspectRatio="none" '
                    f'style="position:absolute;inset:0;width:100%;height:100%;'
                    f'overflow:visible">'
                    f'<path d="{p["d"]}" fill="{fill_attr}" fill-opacity="{fop}" '
                    f'stroke="{stroke_attr}" stroke-width="{sw}" '
                    f'stroke-linecap="round" stroke-linejoin="round"/></svg>')
            return (f'<div class="blk" style="{box_css(box)}{opcss}">'
                    f'{"".join(svgs)}{inner_html}</div>')

        bg = f"background:{fill};" if fill else ""
        if fill and fop < 0.99:
            m = re.match(r"#([0-9a-fA-F]{6})", fill)
            if m:
                r, g, bl = (int(m.group(1)[i:i + 2], 16) for i in (0, 2, 4))
                bg = f"background:rgba({r},{g},{bl},{fop});"
        rad = (f"border-radius:{radius}px;" if isinstance(radius, (int, float))
               else f"border-radius:{radius};")
        # 有底色的形状必须裁切，否则溢出文字会压到圆角外面
        clip = "overflow:hidden;" if (fill or border) else ""
        return (f'<div class="blk" style="{box_css(box)}{opcss}{bg}{rad}{border}{clip}">'
                f'{inner_html}</div>')

    return ""


def slide_title(s):
    """取本页最大字号的那段文字作目录标题。"""
    best = None
    best_size = -1
    for b in s.get("blocks", []):
        c = b.get("content") or {}
        paragraphs = c.get("paragraphs") if b["kind"] == "text" else None
        if not paragraphs and b["kind"] == "shape":
            paragraphs = (c.get("text") or {}).get("paragraphs")
        if not paragraphs:
            continue
        text = "".join(r.get("text", "") for p in paragraphs for r in p.get("runs", []))
        text = re.sub(r"\s+", " ", text).strip()
        if len(text) < 1:
            continue
        sz = max([(r.get("style", {}).get("size") or 0)
                  for p in paragraphs for r in p.get("runs", [])] or [0])
        # 名字更像标题的块优先：字号最大，其次位置靠上
        if sz > best_size or (sz == best_size and best and b["box"]["y"] < best[1]):
            best_size = sz
            best = (text, b["box"]["y"])
    if not best:
        return ""
    t = best[0]
    return t if len(t) <= 34 else t[:33] + "…"


def render_slide(s, uris, mode, canvas=None):
    bg = s.get("background") or {}
    style = ""
    bg_layer = ""
    if bg.get("type") == "color":
        style = f"background:{bg.get('value', '#fff')}"
    elif bg.get("type") in ("image", "video"):
        uri = uris.get(bg.get("asset") or bg.get("value"))
        if uri:
            op = bg.get("opacity")
            if op is not None and op < 1:
                # 母版背景常带 alpha（如 71%）。用 ::before 铺底，
                # 这样 opacity 只作用于背景，不会把前景文字一起淡化。
                style = "background:#fff"
                bg_layer = (f'<div class="bg-layer" style="background-image:url(\'{uri}\');'
                            f'opacity:{op}"></div>')
            else:
                style = (f"background-image:url('{uri}');background-size:cover;"
                         f"background-position:center;background-repeat:no-repeat")
    title = esc_attr(slide_title(s))
    steps = s.get("anim_steps") or 0
    step_attr = f' data-steps="{steps}"' if steps else ""
    parts = [f'<section class="slide"{step_attr} data-title="{title}" style="{style}">{bg_layer}']
    for b in s.get("blocks", []):
        h = render_block(b, uris, mode, canvas)
        a = b.get("anim")
        # 出场动画属性挂在块的最外层 div 上，运行时按 data-when 逐级点亮
        if a and h.startswith("<div"):
            attrs = (f' data-when="{a.get("step", 0)}"'
                     f' data-fx="{a.get("fx", "fade")}"'
                     f' data-dur="{a.get("duration", 300)}"'
                     f' data-delay="{a.get("delay", 0)}"')
            h = h[:4] + attrs + h[4:]
        parts.append(h)
    parts.append("</section>")
    return "".join(parts)


def build(ir, quality=82, max_w=2880, base_dir=None):
    uris = {}
    for aid, a in ir.get("assets", {}).items():
        u = to_data_uri(a, quality, max_w, base_dir)
        if u:
            uris[aid] = u

    css = (ASSETS_DIR / "base.css").read_text(encoding="utf-8")
    js = (ASSETS_DIR / "runtime.js").read_text(encoding="utf-8")
    mode = ir.get("mode", "pixel")
    body_cls = ' class="readable"' if mode == "structured" else ""
    canvas = ir.get("canvas", {"w": 1280, "h": 720})

    slides = "".join(render_slide(s, uris, mode, canvas) for s in ir.get("slides", []))
    title = esc(ir.get("source", {}).get("title", "课件"))

    tpl = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta name="generator" content="courseware-forge">
<meta name="theme-color" content="#0d0f12">
<title>{title}</title>
<style>{css}</style>
</head>
<body data-cw="{w}" data-ch="{ch}"{body_cls}>
<div id="stage">
{slides}
</div>
<script>{js}</script>
</body>
</html>"""

    return (tpl.replace("{title}", title)
               .replace("{css}", css)
               .replace("{w}", str(int(canvas["w"])))
               .replace("{ch}", str(int(canvas["h"])))
               .replace("{body_cls}", body_cls)
               .replace("{slides}", slides)
               .replace("{js}", js))


def report_fonts(ir):
    """列出本套课件用到的字体与映射结果，字体缺失一眼可见。"""
    seen = {}
    for s in ir.get("slides", []):
        for b in s.get("blocks", []):
            c = b.get("content") or {}
            groups = []
            if b["kind"] == "text":
                groups = [c]
            elif b["kind"] == "shape" and c.get("text"):
                groups = [c["text"]]
            for g in groups:
                for p in g.get("paragraphs", []):
                    for r in p.get("runs", []):
                        f = (r.get("style") or {}).get("family")
                        if f:
                            seen[f] = seen.get(f, 0) + 1
    if not seen:
        return
    print("[font] 源字体 -> CSS 回退链")
    for name, cnt in sorted(seen.items(), key=lambda x: -x[1]):
        print(f"   {name:<22s} x{cnt:<5d} -> {font_stack(name)[:76]}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("ir")
    ap.add_argument("-o", "--out", default=None)
    ap.add_argument("--quality", type=int, default=82)
    ap.add_argument("--max-width", type=int, default=2880)
    args = ap.parse_args()

    irp = Path(args.ir)
    ir = json.loads(irp.read_text(encoding="utf-8"))
    report_fonts(ir)
    doc = build(ir, args.quality, args.max_width, irp.parent)

    out = Path(args.out) if args.out else irp.parent / (irp.parent.name + ".html")
    out.write_text(doc, encoding="utf-8")

    # 兜底断言：style="..." 内一旦出现双引号就会提前闭合属性，
    # 后面的 color / font-weight / font-size 全部失效，属于静默灾难，必须拦住。
    if 'font-family:"' in doc:
        print("[error] style 属性内出现双引号，会截断后续 CSS 声明", file=sys.stderr)
        sys.exit(2)

    mb = out.stat().st_size / 1048576
    print(f"[ok] {out}  {mb:.2f} MB  页数={len(ir.get('slides', []))}  模式={ir.get('mode')}")
    if mb > 25:
        print("[warn] 单文件超过 25MB，教室机器加载可能变慢，建议降低 --max-width 或压缩视频")


if __name__ == "__main__":
    main()
