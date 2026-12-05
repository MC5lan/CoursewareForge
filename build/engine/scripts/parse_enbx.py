#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
courseware-forge :: enbx (希沃白板5) -> IR JSON

用法:
    python parse_enbx.py <源文件.enbx> -o <输出目录> [--mode pixel|structured]

产出:
    <输出目录>/ir.json
    <输出目录>/assets/*        解包出的图片与视频
"""
import argparse
import json
import re
import shutil
import sys
import zipfile
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path

NAN = ("", "nan", "NaN", None)


# ---------- 基础工具 ----------

def txt(node, tag, default=None):
    if node is None:
        return default
    v = node.findtext(tag)
    return default if v is None else v


def num(node, tag, default=0.0):
    v = txt(node, tag)
    if v is None:
        return default
    try:
        f = float(v)
        return default if f != f else f  # NaN 检查
    except (TypeError, ValueError):
        return default


def r2(v):
    return round(float(v) + 0.0, 2)


def parse_color(node):
    """希沃颜色为 #AARRGGBB。返回 (rgb_hex 或 None, alpha)。"""
    if node is None:
        return None, 1.0
    brush = node.find(".//ColorBrush")
    if brush is None:
        return None, 1.0
    return parse_color_str(brush.text)


def parse_color_str(s):
    if not s:
        return None, 1.0
    s = s.strip().lstrip("#").upper()
    if len(s) == 8:
        a = int(s[:2], 16) / 255.0
        rgb = "#" + s[2:]
        # 全透明视为"无填充"
        return (None if a <= 0.001 else rgb), round(a, 3)
    if len(s) == 6:
        return "#" + s, 1.0
    return None, 1.0


def clean_text(s):
    if s is None:
        return ""
    s = s.replace("\r\n", "\n").replace("\r", "\n")
    s = s.replace("\u00a0", " ")
    return s


# ---------- 富文本 ----------

def parse_rich_text(text_node):
    """把 <Text><RichText> 解析为 {runs, align, valign, line_height}。"""
    rt = text_node.find("RichText")
    if rt is None:
        # 少数情况直接挂 TextRun
        rt = text_node

    valign_map = {"Top": "top", "Middle": "middle", "Bottom": "bottom",
                  "Center": "middle"}
    valign = valign_map.get(txt(rt, "VerticalTextAlignment", "Top"), "top")

    out_lines = []
    aligns = []
    sizes = []
    spacings = []

    for line in rt.iter("TextLine"):
        align = txt(line, "TextAlignment", "Left")
        aligns.append({"Left": "left", "Center": "center", "Right": "right",
                       "Justify": "justify"}.get(align, "left"))
        ls = num(line, "LineSpacing", 0)
        runs_el = line.find("TextRuns")
        if runs_el is not None:
            for run in runs_el:
                if run.tag != "TextRun":
                    continue
                t = clean_text(txt(run, "Text", ""))
                if not t.strip():
                    # 纯空白保留为分隔，但不单独成 run
                    if out_lines and t:
                        out_lines[-1]["runs"][-1]["text"] += t if out_lines[-1]["runs"] else t
                    continue
                fs = num(run, "FontSize", 0)
                if fs > 0:
                    sizes.append(fs)
                fam_el = run.find(".//FontFamily/Source")
                family = fam_el.text.strip() if fam_el is not None and fam_el.text else None
                weight = "Bold" if txt(run, "FontWeight", "Normal") == "Bold" else "Normal"
                style = txt(run, "FontStyle", "Normal")
                fg, alpha = parse_color(run.find("Foreground"))
                out_lines.append({"runs": [{
                    "text": t,
                    "style": {
                        "size": r2(fs) if fs > 0 else None,
                        "family": family,
                        "weight": 700 if weight == "Bold" else 400,
                        "color": fg or "#000000",
                        "italic": style == "Italic",
                        "underline": False,
                        "opacity": alpha,
                    },
                }]})
            spacings.append(ls)

    if not out_lines:
        return None

    # 合并：同一 TextLine 内的多个 run 应属于同一段落
    paragraphs = _merge_into_paragraphs(text_node, aligns, valign, sizes, spacings)
    return paragraphs


def dominant_size(runs):
    """按字数加权取该段的主字号。段首「材料二：」这种放大加粗的引题
    会污染最大值，用最大字号算行距会把整段撑开两倍。"""
    weight = {}
    for r in runs:
        s = (r.get("style") or {}).get("size") or 0
        if s > 0:
            weight[s] = weight.get(s, 0) + len(r.get("text", "").strip())
    if not weight:
        return 0.0
    return max(weight.items(), key=lambda kv: (kv[1], kv[0]))[0]


def _merge_into_paragraphs(text_node, aligns, valign, sizes, spacings):
    rt = text_node.find("RichText")
    if rt is None:
        rt = text_node
    paras = []
    for i, line in enumerate(rt.iter("TextLine")):
        runs = []
        max_size = 0
        ls = num(line, "LineSpacing", 0)
        for r in line.iter("TextRun"):
            t = clean_text(txt(r, "Text", ""))
            if not t:
                continue
            fs = num(r, "FontSize", 0)
            max_size = max(max_size, fs)
            fam_el = r.find(".//FontFamily/Source")
            family = fam_el.text.strip() if fam_el is not None and fam_el.text else "Microsoft YaHei"
            fg, alpha = parse_color(r.find("Foreground"))
            runs.append({
                "text": t,
                "style": {
                    "size": r2(fs) if fs > 0 else 24,
                    "family": family,
                    "weight": 700 if txt(r, "FontWeight", "Normal") == "Bold" else 400,
                    "color": fg or "#000000",
                    "italic": txt(r, "FontStyle", "Normal") == "Italic",
                    "underline": False,
                    "opacity": alpha,
                },
            })
        if not runs:
            continue
        al = txt(line, "TextAlignment", "Left")
        # 希沃的行距是「绝对行距」：同一段里混排大小字号时，行与行的间距
        # 只按基准字号算，大字号不会把行撑开。所以这里算成 px 而不是倍数。
        #
        # 标定方法：取 14 页基准图，把每个孤立文本框的实际行距回归到
        # (基准字号, LineSpacing) 上，得到  pitch ≈ 字号 × (1.20 + 0.1555 × LS)。
        #   LS≈0.13 → 1.22（贴排正文）   LS≈5.14 → 2.00（常规课件正文）
        #   LS≈7.36 → 2.34，实测仍按 2.0 走，故上限夹到 2.05。
        # 基准字号 = 该段里字数最多的那个字号（首字放大、引题加粗都不该带偏整段）。
        base = dominant_size(runs) or max_size or 24
        ratio = 1.20 + max(ls, 0.0) * 0.1555
        # -1.5px：Chromium 把中文字体的字面框算进行框，实测渲染行距总比
        # 设定的 line-height 多出 1~2px，这里预先扣掉。
        by_base = base * min(ratio, 1.98) - 1.5
        # 行框再小也塞不下比它高的字：封面大标题里有 128px 的隐形占位 run，
        # 整段的行框就是被它撑到 128×1.2 的，只看「字数最多的字号」会矮 40px。
        by_max = max_size * 1.2 if max_size > base * 1.35 else 0
        line_px = round(max(base * 1.05, by_base, by_max), 2)
        paras.append({
            "runs": runs,
            "align": {"Left": "left", "Center": "center", "Right": "right",
                      "Justify": "justify"}.get(al, "left"),
            "base_size": round(base, 2),
            "line_px": line_px,
            "line_height": round(line_px / base, 2),
        })
    if not paras:
        return None
    return {
        "paragraphs": paras,
        "valign": valign,
        "align": paras[0]["align"],
        "base_size": paras[0]["base_size"],
        "line_px": paras[0]["line_px"],
        "line_height": paras[0]["line_height"],
        "wrap": True,
    }


# 希沃把「墨迹」摆在行框底部（多出来的行距全在字上方），浏览器则上下各分一半。
# 实测：希沃墨迹顶 = 框顶 + (line_px - 1.05×基准字号)；
#       浏览器墨迹顶 = 框顶 + (0.5×line_px - 0.38×基准字号)。
# 两者相减得到把块整体下移多少，就与希沃的排法重合。
def text_metrics(base_size, line_px):
    dy = 0.5 * line_px - 0.67 * base_size
    # 左内缩：希沃文本框自带约 0.3em 边距，扣掉楷体/雅黑约 3px 的左侧字面留白
    pad = max(0.0, 0.30 * base_size - 3.0)
    return {"dy": round(dy, 2), "pad": round(pad, 2)}


# ---------- 各元素解析 ----------

def parse_text_el(el, ox, oy, assets):
    rt = parse_rich_text(el)
    if rt is None:
        return None
    b = base_block(el, "text", ox, oy, content=rt)
    b["fit"] = text_metrics(rt.get("base_size") or 24, rt.get("line_px") or 28)
    return b


ANIM_FX = {
    "FadeIn": "fade", "FadeOut": "fade-out",
    "FlyIn": "fly", "FlyInFromLeft": "fly-left", "FlyInFromRight": "fly-right",
    "FlyInFromTop": "fly-top", "FlyInFromBottom": "fly-bottom",
    "ZoomIn": "zoom", "GrowIn": "zoom", "ShrinkIn": "zoom",
    "WipeIn": "wipe", "WipeInFromLeft": "wipe-left",
    "FloatIn": "float", "RiseUp": "fly-bottom", "DropIn": "fly-top",
    "Appear": "appear", "Disappear": "disappear",
}


def read_anim(el):
    """读元素的入场动画。希沃把动画挂在元素自身的 <Animations> 下，
    一页内用 Number 排先后、Trigger 区分「点击推进」与「同上一步一起」。

    Duration 的单位是 100ns（WPF tick），5000000 即 0.5 秒。
    """
    box = el.find("Animations")
    if box is None:
        return None
    best = None
    for a in box.findall("Animation"):
        typ = (a.findtext("Type") or "").strip()
        cat = (a.findtext("Category") or "").strip()
        if cat and cat.lower() != "appearance":
            # 强调（强调色闪烁）与退场不做：课堂上退场动画几乎不用，
            # 误做成退场会让内容在讲完后消失，比不做更糟。
            continue
        dur = num(a, "Duration", 3000000)
        item = {
            "num": int(num(a, "Number", 0)),
            "trigger": (a.findtext("Trigger") or "Click").strip().lower(),
            "fx": ANIM_FX.get(typ, "fade"),
            "duration": int(round(dur / 10000.0)) or 300,
            "delay": int(round(num(a, "Delay", 0) / 10000.0)),
        }
        if best is None or item["num"] < best["num"]:
            best = item
    return best


def base_block(el, kind, ox, oy, content, style=None):
    b = {
        "id": (txt(el, "Id") or "").strip()[:16] or None,
        "kind": kind,
        "box": {
            "x": r2(num(el, "X") + ox),
            "y": r2(num(el, "Y") + oy),
            "w": r2(num(el, "Width")),
            "h": r2(num(el, "Height")),
            "rot": r2(num(el, "Rotation")),
        },
        "opacity": round(float(txt(el, "Opacity", 1) or 1), 3),
        "style": style or {},
        "content": content,
    }
    a = read_anim(el)
    if a:
        b["_anim_raw"] = a
    return b


def resolve_anims(blocks):
    """把各元素的原始动画序号，编成「第几次按键显示」的步号。

    规则对齐 PowerPoint/希沃的放映行为：
      · Click 开启新的一步；
      · Before/With 并入当前步（与上一个同时出现）；
      · 出现在第一个 Click 之前、且时长为 0.001s 的，是页面打开就该在的
        内容（题库页的题干就是这样），归为 step 0，进入即显示。
    """
    raws = [(b, b.get("_anim_raw")) for b in blocks if b.get("_anim_raw")]
    if not raws:
        return 0
    raws.sort(key=lambda p: (p[1]["num"], p[1]["fx"]))
    step = 0
    total = 0
    for b, a in raws:
        instant = a["duration"] <= 10
        if a["trigger"] == "click":
            step += 1
        elif step == 0:
            # 还没有任何点击步骤：这就是页面自带内容
            step = 0
        if step > 0:
            total = step
        b["anim"] = {
            "step": step,
            "fx": "appear" if instant else a["fx"],
            "duration": 1 if instant else a["duration"],
            "delay": a["delay"],
            "trigger": a["trigger"],
        }
        del b["_anim_raw"]
    for b in blocks:
        b.pop("_anim_raw", None)
    return total


def parse_shape_el(el, ox, oy, assets):
    geo = "rect"
    g = el.find(".//PresetGeometry/GeometryType")
    if g is not None and g.text:
        geo = {"Rectangle": "rect", "RoundedRectangle": "roundRect",
               "Ellipse": "ellipse", "Oval": "ellipse", "Triangle": "triangle",
               "Line": "line"}.get(g.text.strip(), "path")
    path = txt(el, "Path")
    fill, falpha = parse_color(el.find("Background"))
    stroke, salpha = parse_color(el.find("Foreground"))
    thickness = num(el, "Thickness", 0)

    # 连线（Custom_PPTX_Line）：<Path> 里是未缩放的原始坐标，和 Width/Height
    # 对不上（实测差 1.5 倍），照 viewBox 直接画会把线段拉长、方向拉歪。
    # 端点其实在 PresetGeometry/Adjusts 里：Id=0 是起点、Id=1 是终点，
    # ScaleX/ScaleY 是它们在包围盒内的归一化位置。只认 Id 为 0/1 的两项，
    # 圆角矩形用的是 Id=adj（值是圆角系数），不能混进来。
    adjusts = []
    adj_nodes = [a for a in el.findall(".//PresetGeometry/Adjusts/Adjust")
                 if (a.findtext("Id") or "").strip() in ("0", "1")]
    if len(adj_nodes) == 2:
        try:
            adjusts = [[float(a.findtext("ScaleX") or 0),
                        float(a.findtext("ScaleY") or 0)] for a in adj_nodes]
        except (TypeError, ValueError):
            adjusts = []
    if len(adjusts) != 2:
        adjusts = None

    # 箭头：LineType 只说「有没有」，在哪一端要看 HeadEnd/TailEnd 的 Type。
    arrows = {}
    line_node = el.find("Line")
    if line_node is not None:
        for tag, key in (("HeadEnd", "head"), ("TailEnd", "tail")):
            n = line_node.find(tag)
            if n is not None and (n.findtext("Type") or "").strip().lower() == "arrow":
                arrows[key] = (n.findtext("ArrowType") or "triangle").strip().lower()

    is_open = bool(path) and "</" not in path and not path.strip().lower().endswith("z")

    # 画笔端点：PenSetting/LineCap 给 Flat/Round/Square，浏览器对应 butt/round/square。
    # 粗线（8~9px）用圆头会比源课件两端各多出一个线宽。
    cap_node = el.find(".//PenSetting/LineCap")
    cap_raw = (cap_node.text or "").strip().lower() if cap_node is not None else ""
    cap = {"flat": "butt", "round": "round", "square": "square"}.get(cap_raw, "")

    content = {
        "geometry": geo,
        "path": path.strip() if path and "</" not in path else None,
        "open": is_open,
        "adjusts": adjusts,
        "arrows": arrows,
        "cap": cap,
        "fill": fill,
        "fill_opacity": falpha,
        "line": ({"color": stroke, "width": r2(thickness), "dash": "solid"}
                 if stroke and thickness > 0 else None),
        "radius": 0,
    }
    # 形状内文字
    inner_text = el.find("Text")
    if inner_text is not None:
        t = parse_rich_text(inner_text)
        if t:
            content["text"] = t
    # 空形状（无填充无描边）直接丢弃，避免生成无意义 DOM
    if not fill and not content["line"] and not content.get("text"):
        return None
    return base_block(el, "shape", ox, oy, content)


def parse_picture_el(el, ox, oy, assets):
    src = txt(el, "Source", "")
    aid = src.replace("id://", "").strip() if src.startswith("id://") else None
    if aid and aid not in assets:
        return None
    # 过滤希沃每页嵌入的 1×1 水印占位图
    if num(el, "Width") <= 3 and num(el, "Height") <= 3:
        return None
    crop = None
    reg = el.find(".//DisplayRegion/Rectangle")
    if reg is not None and reg.text:
        try:
            parts = [float(x) for x in reg.text.split(",")]
            if len(parts) == 4 and parts[0] == 0 and parts[1] == 0:
                crop = parts
        except ValueError:
            pass
    return base_block(el, "image", ox, oy,
                      {"asset": aid, "fit": "fill", "crop": crop})


def parse_video_el(el, ox, oy, assets):
    src = txt(el, "Source", "")
    aid = src.replace("id://", "").strip() if src.startswith("id://") else None
    if aid and aid not in assets:
        return None
    # 希沃给每个视频存了一张封面图（Thumbnail），比例常与视频本体不同。
    # 直接用视频首帧会撑满占位框，和原课件显示不一致，所以优先用这张图。
    poster = None
    th = txt(el, "Thumbnail", "")
    if th.startswith("id://"):
        pid = th.replace("id://", "").strip()
        if pid in assets:
            poster = pid
    return base_block(el, "media", ox, oy, {
        "asset": aid,
        "poster": poster,
        "controls": False,
        "autoplay": False,
        "loop": False,
        "volume": r2(num(el, "Volume", 1) * 100),
    })


def parse_table_el(el, ox, oy, assets):
    cols = [r2(float(i.text)) for i in el.findall(".//ColumnWidths/Item") if i.text]
    rows, heights = [], []
    for row in el.findall(".//Rows/Row"):
        heights.append(r2(num(row, "Height", 32)))
        cells = []
        for cell in row.findall("./Cells/Cell"):
            t = cell.find("Text")
            rt = parse_rich_text(t) if t is not None else None
            if rt is None:
                rt = {"paragraphs": [], "valign": "top", "align": "left"}
            # 单元格底色挂在 Cell/Background 上，不是挂在 Skin 上。
            # 丢掉它整张表会变成透明，背景图直接透出来（第 13 页就是这样）。
            fill, alpha = parse_color(cell.find("Background"))
            rt["fill"] = fill
            rt["fill_opacity"] = alpha
            rt["rowspan"] = int(num(cell, "RowSpan", 1) or 1)
            rt["colspan"] = int(num(cell, "ColumnSpan", 1) or 1)
            cells.append(rt)
        rows.append(cells)
    if not rows:
        return None
    skin = el.find("Skin")
    border, _ = parse_color(skin.find("Stroke")) if skin is not None else (None, 1)
    return base_block(el, "table", ox, oy, {
        "cols": cols,
        "row_heights": heights,
        "rows": rows,
        "header": True,
        "border": border or "#D0D0D0",
        "border_width": r2(num(skin, "StrokeThickness", 1)) if skin is not None else 1,
    })


PARSERS = {
    "Text": parse_text_el,
    "Shape": parse_shape_el,
    "Picture": parse_picture_el,
    "Video": parse_video_el,
    "Audio": parse_video_el,
    "Table": parse_table_el,
}


def walk(el_parent, ox, oy, assets, out, anchor=None, anim=None):
    for el in list(el_parent):
        if el.tag == "Group":
            gx, gy = num(el, "X"), num(el, "Y")
            inner = el.find("Elements")
            if inner is not None:
                # 组里「形状 + 挂在形状上的文字」成对出现时，文字的 X/Y 常写成 0,0，
                # 表示「跟形状同一个原点」。直接按 0,0 渲染会让正文掉到画布左上角。
                anc = None
                for sib in inner:
                    if sib.tag == "Shape":
                        anc = (num(sib, "X"), num(sib, "Y"))
                        break
                # 组级动画要下发给所有子元素：整组同时入场
                walk(inner, ox + gx, oy + gy, assets, out, anc, read_anim(el) or anim)
            continue
        fn = PARSERS.get(el.tag)
        if fn is None:
            continue
        if el.tag == "Text" and anchor is not None:
            lx, ly = num(el, "X"), num(el, "Y")
            if abs(lx) < 0.5 and abs(ly) < 0.5:
                b = fn(el, ox + anchor[0], oy + anchor[1], assets)
                if b is not None:
                    # 文字被形状兜住时，宽高也应以形状为准（文字框常写成整页宽）
                    b["fit"] = dict(b.get("fit") or {}, shape_bound=True)
                    if "_anim_raw" not in b and anim:
                        b["_anim_raw"] = dict(anim)
                    out.append(b)
                continue
        b = fn(el, ox, oy, assets)
        if b is not None:
            if "_anim_raw" not in b and anim:
                b["_anim_raw"] = dict(anim)
            out.append(b)



# ---------- 资源解包 ----------

EXT_TYPE = {".png": "image", ".jpg": "image", ".jpeg": "image", ".gif": "image",
            ".bmp": "image", ".webp": "image", ".svg": "image",
            ".mp4": "video", ".webm": "video", ".mov": "video",
            ".mp3": "audio", ".wav": "audio", ".m4a": "audio"}


def extract_assets(z, out_dir):
    adir = out_dir / "assets"
    adir.mkdir(parents=True, exist_ok=True)
    assets = {}
    for info in z.infolist():
        if not info.filename.startswith("Resources/"):
            continue
        base = Path(info.filename).name
        aid = base.split(".")[0]
        ext = Path(base).suffix.lower()
        kind = EXT_TYPE.get(ext)
        if kind is None:
            continue
        target = adir / base
        with z.open(info) as src, open(target, "wb") as dst:
            shutil.copyfileobj(src, dst)
        entry = {"path": str(target), "type": kind, "size": info.file_size,
                 "orig": info.filename}
        if kind == "image":
            try:
                from PIL import Image
                with Image.open(target) as im:
                    entry["w"], entry["h"] = im.size
            except Exception:
                entry["w"] = entry["h"] = None
        assets[aid] = entry
    return assets


def clamp_to_canvas(blocks, cw, ch, tolerance=2.0):
    """把横向越出画布的文本块拉回画布内。

    希沃里常见两种越界：
      1) 满版背景条/背景图本就比画布宽十几像素，属于设计，不能动；
      2) 文本块被塞在比画布宽的 Group 里（Rounded Rectangle 撑满整页），
         文字右端会跑到画布外，被 overflow:hidden 直接裁掉。
    只处理第 2 种：文本块，且越界超过 tolerance。
    宽度是整页宽的文本，说明它本来就该铺满，裁掉越界部分不影响换行。

    纵向的负坐标必须原样保留：课件标题常写成 Y=-17/-24（文字本来就探出
    画布顶部一点），.slide 的 overflow:hidden 会裁掉超出部分，这与希沃
    的观感一致。早先这里把负 y 强行归零，等于把整块文字往下推二十几像素，
    第 6 页标题就压到了下方的材料框上。
    """
    for b in blocks:
        if b.get("kind") != "text":
            continue
        box = b.get("box") or {}
        x = box.get("x", 0.0)
        w = box.get("w", 0.0)
        y = box.get("y", 0.0)
        h = box.get("h", 0.0)
        if w <= 0:
            continue

        # 左侧越界：把左边界抬到 0，宽度同步收缩
        if x < -tolerance:
            w += x
            x = 0.0
        # 右侧越界：收缩宽度，保证右边缘落在画布内
        if w > 0 and x + w > cw + tolerance:
            w = max(1.0, cw - x)
        # 底部越界：只收高度，保证底部落在画布内（顶部负值保留）
        if y + h > ch + tolerance and h > 0 and y < ch:
            h = max(1.0, ch - y)

        box["x"] = r2(x)
        box["y"] = r2(y)
        box["w"] = r2(w)
        box["h"] = r2(h)
    return blocks


# ---------- 主流程 ----------

def parse(src: Path, out_dir: Path, mode: str):
    z = zipfile.ZipFile(src)
    assets = extract_assets(z, out_dir)

    board = ET.fromstring(z.read("Board.xml").lstrip(b"\xef\xbb\xbf"))
    order = [i.text.strip() for i in board.findall(".//Slides/Item") if i.text]
    cw = num(board, "SlideWidth", 1280)
    ch = num(board, "SlideHeight", 720)

    # 建 GUID -> 文件映射
    guid_map = {}
    for n in z.namelist():
        if not re.match(r"Slides/Slide_\d+\.xml$", n):
            continue
        root = ET.fromstring(z.read(n).lstrip(b"\xef\xbb\xbf"))
        gid = txt(root, "Id")
        if gid:
            guid_map[gid.strip()] = (n, root)

    slides = []
    total_blocks = 0
    for idx, gid in enumerate(order):
        if gid not in guid_map:
            continue
        name, root = guid_map[gid]
        bg_color, _ = parse_color(root.find("Background"))
        bg = {"type": "color", "value": bg_color or "#FFFFFF"}
        blocks = []
        els = root.find("Elements")
        if els is not None:
            walk(els, 0.0, 0.0, assets, blocks)
        clamp_to_canvas(blocks, cw, ch)
        anim_steps = resolve_anims(blocks)
        total_blocks += len(blocks)
        notes = txt(root.find(".//Notes"), "Text", "") or ""
        slides.append({
            "index": idx,
            "id": gid,
            "source_file": name,
            "background": bg,
            "notes": clean_text(notes).strip(),
            "blocks": blocks,
            "anim_steps": anim_steps,
            "interactions": [],
        })

    doc = ET.fromstring(z.read("Document.xml").lstrip(b"\xef\xbb\xbf"))
    ir = {
        "version": "1.0",
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "source": {
            "kind": "enbx",
            "path": str(src),
            "title": txt(doc, "Name", src.stem),
            "app": "Seewo Whiteboard " + (txt(doc, "AppVersion", "") or ""),
        },
        "canvas": {"w": r2(cw), "h": r2(ch)},
        "mode": mode,
        "theme": {
            "bg": slides[0]["background"]["value"] if slides else "#FFFFFF",
            "font_family": "Microsoft YaHei",
            "palette": [],
        },
        "assets": assets,
        "slides": slides,
    }

    # 断言：元素数量守恒（Board 声明的页数 vs 实际解析页数）
    if len(slides) != len(order):
        print(f"[warn] 页数不一致: board={len(order)} parsed={len(slides)}", file=sys.stderr)

    return ir, total_blocks


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("input")
    ap.add_argument("-o", "--out", default=None)
    ap.add_argument("--mode", default="structured", choices=["pixel", "structured"])
    args = ap.parse_args()

    src = Path(args.input)
    if not src.exists():
        sys.exit(f"文件不存在: {src}")
    out = Path(args.out) if args.out else src.parent / (src.stem + "_build")
    out.mkdir(parents=True, exist_ok=True)

    ir, nblocks = parse(src, out, args.mode)
    (out / "ir.json").write_text(
        json.dumps(ir, ensure_ascii=False, indent=1), encoding="utf-8")

    print(f"[ok] {ir['source']['title']}  页数={len(ir['slides'])}  元素={nblocks}  资源={len(ir['assets'])}")
    print(f"[ir] {out / 'ir.json'}")
    return ir


if __name__ == "__main__":
    main()
