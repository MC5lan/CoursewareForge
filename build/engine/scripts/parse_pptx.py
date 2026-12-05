#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
courseware-forge :: pptx -> IR JSON

用法:
    python parse_pptx.py <源文件.pptx> -o <输出目录> [--mode pixel|structured]

产出:
    <输出目录>/ir.json
    <输出目录>/assets/*        从 pptx 中抽出的图片与视频
"""
import argparse
import colorsys
import hashlib
import json
import re
import sys
from datetime import datetime
from pathlib import Path

from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE
from pptx.opc.constants import RELATIONSHIP_TYPE as RT
from pptx.oxml.ns import qn

EMU_PER_PX = 9525.0
PT_TO_PX = 96.0 / 72.0


def r2(v):
    try:
        return round(float(v) + 0.0, 2)
    except (TypeError, ValueError):
        return 0.0


def emu2px(v):
    return r2((v or 0) / EMU_PER_PX)


def rgb_of(fmt):
    """安全取 RGB，主题色/继承色返回 None。"""
    if fmt is None:
        return None
    try:
        if fmt.type is None:
            return None
        v = fmt.rgb
        return "#" + str(v).upper() if v is not None else None
    except Exception:
        return None


def alpha_of(fmt):
    try:
        c = fmt.fore_color if hasattr(fmt, "fore_color") else fmt
        return 1.0
    except Exception:
        return 1.0


# ---------- 颜色（含主题色与亮度变换）----------
# PowerPoint 里「深灰字」常常写成 <a:srgbClr val="EEECE1"><a:lumMod val="25000"/></a:srgbClr>
# 只读基础色会得到一块几乎看不见的米白（实测数学课件第 35 页整片链接变浅）。
# 主题色（schemeClr）同理，必须查 theme1.xml 的 clrScheme。

# <a:prstClr val="black"/> 这类预定义颜色给的是名字而不是 6 位十六进制，
# 直接丢给 _hex2rgb 会把 "bl" 当成十六进制解析并抛 ValueError，整份课件解析中断。
# 这里补一张常用预定义色表 + 兜底，让任何非法色值都退化成黑色而不是崩掉。
PRST_COLORS = {
    "black": "#000000", "white": "#FFFFFF", "red": "#FF0000", "green": "#008000",
    "blue": "#0000FF", "yellow": "#FFFF00", "orange": "#FFA500", "purple": "#800080",
    "gray": "#808080", "grey": "#808080", "silver": "#C0C0C0", "maroon": "#800000",
    "olive": "#808000", "navy": "#000080", "teal": "#008080", "fuchsia": "#FF00FF",
    "aqua": "#00FFFF", "lime": "#00FF00", "transparent": "#000000",
}


def _hex2rgb(h):
    h = h.lstrip("#")
    if h.lower() in PRST_COLORS:
        h = PRST_COLORS[h.lower()].lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    if len(h) != 6:
        return (0.0, 0.0, 0.0)
    try:
        return tuple(int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4))
    except ValueError:
        return (0.0, 0.0, 0.0)


def _rgb2hex(r, g, b):
    return "#%02X%02X%02X" % (
        max(0, min(255, int(round(r * 255)))),
        max(0, min(255, int(round(g * 255)))),
        max(0, min(255, int(round(b * 255)))),)


def apply_color_mods(hexv, mods):
    """mods: [(tag, val)]，val 为千分之一。按 PowerPoint 的 HSL 语义逐条应用。"""
    if not mods:
        return hexv
    r, g, b = _hex2rgb(hexv)
    h, l, s = colorsys.rgb_to_hls(r, g, b)
    for tag, v in mods:
        f = v / 100000.0
        if tag == "lumMod":
            l *= f
        elif tag == "lumOff":
            l += f
        elif tag == "satMod":
            s *= f
        elif tag == "shade":
            # shade 是整体压暗（RGB 线性），不是 HSL
            r, g, b = r * f, g * f, b * f
            h, l, s = colorsys.rgb_to_hls(r, g, b)
        elif tag == "tint":
            r, g, b = r + (1 - r) * (1 - f), g + (1 - g) * (1 - f), b + (1 - b) * (1 - f)
            h, l, s = colorsys.rgb_to_hls(r, g, b)
    l = max(0.0, min(1.0, l))
    s = max(0.0, min(1.0, s))
    r, g, b = colorsys.hls_to_rgb(h, l, s)
    return _rgb2hex(r, g, b)


def parse_color_node(node, theme_colors=None):
    """从一个 <a:srgbClr>/<a:schemeClr> 节点解析出 (#RRGGBB, alpha)。"""
    if node is None:
        return None, None
    tag = node.tag.rsplit("}", 1)[-1]
    if tag == "srgbClr":
        base = "#" + (node.get("val") or "").upper()
    elif tag == "schemeClr":
        key = node.get("val") or ""
        base = (theme_colors or {}).get(key)
        if not base:
            return None, None
    elif tag == "sysClr":
        base = "#" + (node.get("lastClr") or "000000").upper()
    elif tag == "prstClr":
        base = PRST_COLORS.get((node.get("val") or "").lower(), "#000000")
    else:
        return None, None
    mods, alpha = [], None
    for ch in node:
        t = ch.tag.rsplit("}", 1)[-1]
        if t == "alpha":
            try:
                alpha = int(ch.get("val")) / 100000.0
            except (TypeError, ValueError):
                pass
        elif ch.get("val"):
            try:
                mods.append((t, int(ch.get("val"))))
            except ValueError:
                pass
    return apply_color_mods(base, mods), alpha


# ---------- 文本 ----------

ALIGN_MAP = {1: "left", 2: "center", 3: "right", 4: "justify"}
VALIGN_MAP = {1: "top", 3: "middle", 4: "bottom"}
A_NS = "http://schemas.openxmlformats.org/drawingml/2006/main"
P_NS = "http://schemas.openxmlformats.org/presentationml/2006/main"

# 占位符没写 sz 时，字号来自 版式 → 母版 txStyles。这是绝大多数 PPT 的写法：
# 标题占位符 44pt、正文占位符 32/28pt 都只存在母版里，run 上什么都没有。
# 不解析这条继承链，整份课件会一律退回 18pt —— 字小一半、页面全空一半。
DEFAULT_TITLE_PT = 44.0
DEFAULT_BODY_PT = 28.0
DEFAULT_OTHER_PT = 18.0


def _lvl_sizes(style_el):
    """从 <p:titleStyle>/<p:bodyStyle>/<p:lstStyle> 读 lvl1..9 的 defRPr@sz（pt）。"""
    out = {}
    if style_el is None:
        return out
    for i in range(1, 10):
        el = style_el.find("{%s}lvl%dpPr" % (A_NS, i))
        if el is None:
            continue
        d = el.find("{%s}defRPr" % A_NS)
        if d is not None and d.get("sz"):
            try:
                out[i - 1] = int(d.get("sz")) / 100.0
            except ValueError:
                pass
    return out


def _ph_cat(type_str):
    t = (type_str or "").upper()
    if "TITLE" in t:
        return "title"
    if any(k in t for k in ("BODY", "OBJECT", "SUBTITLE", "CONTENT")):
        return "body"
    return "other"


ANCHOR_MAP = {"t": "top", "ctr": "middle", "b": "bottom",
              "just": "top", "dist": "top"}


def _anchor(bodyPr):
    if bodyPr is None:
        return None
    return ANCHOR_MAP.get(bodyPr.get("anchor") or "")


class Inherit(object):
    """字号继承：run.sz > 段落 defRPr > 本形状 lstStyle > 版式占位符 > 母版 txStyles。"""

    def __init__(self, slide):
        self.title = {}
        self.body = {}
        self.other = {}
        self.by_idx = {}
        self.anchor_idx = {}
        self.anchor_cat = {}
        self.title_family = None
        self.body_family = None
        self.colors = {}
        try:
            tx = slide.slide_layout.slide_master.element.find(
                "{%s}txStyles" % P_NS)
            if tx is not None:
                self.title = _lvl_sizes(tx.find("{%s}titleStyle" % P_NS))
                self.body = _lvl_sizes(tx.find("{%s}bodyStyle" % P_NS))
                self.other = _lvl_sizes(tx.find("{%s}otherStyle" % P_NS))
        except Exception:
            pass
        # 版式里对该占位符的覆盖（很多模板把正文字号写在版式而不是母版里）
        try:
            for ph in slide.slide_layout.placeholders:
                pf = ph.placeholder_format
                el = ph._element
                bp = el.find(".//{%s}bodyPr" % A_NS)
                anc = _anchor(bp)
                if anc and pf.idx is not None:
                    self.anchor_idx[int(pf.idx)] = anc
                lst = el.find(".//{%s}lstStyle" % A_NS)
                sz = _lvl_sizes(lst) if lst is not None else {}
                if not sz:
                    # 版式占位符自身 run 上可能带 sz
                    for rpr in el.iter("{%s}rPr" % A_NS):
                        if rpr.get("sz"):
                            sz = {0: int(rpr.get("sz")) / 100.0}
                            break
                if sz and pf.idx is not None:
                    self.by_idx[int(pf.idx)] = sz
        except Exception:
            pass
        # 母版里的占位符 bodyPr 才是 anchor="ctr" 的真正来源：
        # 版式的 <a:bodyPr/> 是空元素，表示「沿用母版」。
        try:
            master = slide.slide_layout.slide_master
            for sp in master.element.iter("{%s}sp" % P_NS):
                ph = sp.find(".//{%s}nvPr/{%s}ph" % (P_NS, P_NS))
                if ph is None:
                    continue
                bp = sp.find(".//{%s}bodyPr" % A_NS)
                anc = _anchor(bp)
                if not anc:
                    continue
                cat = _ph_cat(ph.get("type") or
                              ("body" if ph.get("idx") not in (None, "0") else "title"))
                self.anchor_cat.setdefault(cat, anc)
                if ph.get("idx") is not None:
                    self.anchor_idx.setdefault(int(ph.get("idx")), anc)
        except Exception:
            pass
        # 字体同样来自主题：majorFont 管标题、minorFont 管正文。
        # 中文必须优先取 <a:ea>（等线 / 等线 Light），取 latin 会把中文落到英文字体上。
        try:
            tp = slide.slide_layout.slide_master.part.part_related_by(RT.THEME)
            txml = tp.blob.decode("utf-8", "ignore")

            def pick(name):
                m = re.search(r"<a:%s>(.*?)</a:%s>" % (name, name), txml, re.S)
                if not m:
                    return None
                seg = m.group(1)
                for tag in ("ea", "latin"):
                    mm = re.search(r'<a:%s typeface="([^"]+)"' % tag, seg)
                    if mm and mm.group(1).strip():
                        return mm.group(1).strip()
                return None

            self.title_family = pick("majorFont")
            self.body_family = pick("minorFont")
            cs = re.search(r"<a:clrScheme.*?</a:clrScheme>", txml, re.S)
            if cs:
                for k in ("dk1", "lt1", "dk2", "lt2", "accent1", "accent2",
                          "accent3", "accent4", "accent5", "accent6",
                          "hlink", "folHlink"):
                    mm = re.search(r"<a:%s>(.*?)</a:%s>" % (k, k), cs.group(0), re.S)
                    if not mm:
                        continue
                    seg = mm.group(1)
                    c = re.search(r'srgbClr val="([0-9A-Fa-f]{6})"', seg)
                    if not c:
                        c = re.search(r'lastClr="([0-9A-Fa-f]{6})"', seg)
                    if c:
                        self.colors[k] = "#" + c.group(1).upper()
                # bg1/tx1/bg2/tx2 这些别名走的是母版的 <p:clrMap>，不是固定对应 dk1/lt1。
                # 这套模板就是反的（bg1="dk1" tx1="lt1"），把 tx1 硬当 dk1 会把
                # 白色卡片填成深灰，整页看起来像黑底（植被第 37 页）。
                cmap = {}
                try:
                    cm = slide.slide_layout.element.find(f"{{{P_NS}}}clrMap")
                    if cm is None:
                        cm = slide.slide_layout.slide_master.element.find(
                            f"{{{P_NS}}}clrMap")
                    if cm is not None:
                        cmap = dict(cm.attrib)
                except Exception:
                    cmap = {}
                if not cmap:
                    cmap = {"bg1": "lt1", "tx1": "dk1", "bg2": "lt2", "tx2": "dk2"}
                for alias, src in cmap.items():
                    if src in self.colors:
                        self.colors[alias] = self.colors[src]
        except Exception:
            pass

    def resolve_anchor(self, idx, type_str):
        try:
            if idx is not None and int(idx) in self.anchor_idx:
                return self.anchor_idx[int(idx)]
        except (TypeError, ValueError):
            pass
        return self.anchor_cat.get(_ph_cat(type_str))

    def resolve_family(self, idx, type_str):
        return (self.title_family if _ph_cat(type_str) == "title"
                else (self.body_family or self.title_family))

    def resolve(self, idx, type_str):
        """返回 (pt, lvls dict 或 None)。"""
        cat = _ph_cat(type_str)
        if idx is not None:
            try:
                hit = self.by_idx.get(int(idx))
            except (TypeError, ValueError):
                hit = None
            if hit:
                return hit.get(0, DEFAULT_OTHER_PT), dict(hit)
        lv = self.title if cat == "title" else (self.body if cat == "body" else self.other)
        if lv:
            base = lv.get(0)
            if base is None:
                base = {"title": DEFAULT_TITLE_PT}.get(cat, DEFAULT_BODY_PT)
            return base, dict(lv)
        return (DEFAULT_TITLE_PT if cat == "title" else
                (DEFAULT_BODY_PT if cat == "body" else DEFAULT_OTHER_PT)), None


def autofit_scale(tf):
    """读 <a:bodyPr>：normAutofit 的 fontScale 作用于整框字号，
    lnSpcReduction 是行距缩减百分比（150% 行距 + 10% 缩减 = 135%）。"""
    fs, lr = 1.0, 0.0
    try:
        bodyPr = tf._txBody.find("{%s}bodyPr" % A_NS)
        if bodyPr is None:
            return fs, lr
        na = bodyPr.find("{%s}normAutofit" % A_NS)
        if na is None:
            return fs, lr
        if na.get("fontScale"):
            fs = int(na.get("fontScale")) / 100000.0
        if na.get("lnSpcReduction"):
            lr = int(na.get("lnSpcReduction")) / 100000.0
    except Exception:
        pass
    return fs, lr


def run_style(run, default_size, default_family="Microsoft YaHei", theme=None,
              fonts=None):
    f = run.font
    size = f.size.pt * PT_TO_PX if f.size is not None else default_size
    rPr = run._r.find(qn("a:rPr"))
    color, calpha = None, None
    if rPr is not None:
        sf = rPr.find(qn("a:solidFill"))
        if sf is not None and len(sf):
            color, calpha = parse_color_node(sf[0], theme)
        # 超链接文字没写颜色时用主题的 hlink 色（1ppt 那类模板整页都是链接）
        if not color and rPr.find(qn("a:hlinkClick")) is not None:
            color = (theme or {}).get("hlink")
    if not color:
        color = rgb_of(f.color) or "#000000"
    # 主题字体引用写成 "+mn-ea" / "+mj-lt" 这种符号，直接塞进 CSS 就是一条废声明
    # （浏览器找不到名为 "+mn-ea" 的字体，整段退回默认衬线）。
    fam = f.name or default_family
    if fam.startswith("+"):
        key = fam.lower()
        if fonts:
            fam = (fonts[0] if "mj" in key else fonts[1]) or default_family
        else:
            fam = default_family
    st = {
        "size": r2(size),
        "family": fam,
        "weight": 700 if f.bold else 400,
        "color": color,
        "italic": bool(f.italic),
        "underline": bool(f.underline),
        "opacity": r2(calpha) if calpha is not None else 1.0,
    }
    # baseline 上标/下标：python-pptx 没有对应属性，只能读 XML。
    # 30% 上标在数学课件里随处可见（sin²30°），丢了就变成 "sin230°"。
    try:
        if rPr is not None and rPr.get("baseline"):
            bl = int(rPr.get("baseline"))
            if bl:
                st["baseline"] = bl
    except Exception:
        pass
    return st


def _br_style(prev, psize, family="Microsoft YaHei"):
    if prev:
        return dict(prev)
    return {"size": r2(psize), "family": family, "weight": 400,
            "color": "#000000", "italic": False, "underline": False, "opacity": 1.0}


def textframe_to_ir(tf, shape_default_size, wrap=True, lvls=None, anchor=None,
                    family=None, theme=None, fonts=None):
    fam = family or "Microsoft YaHei"
    if tf is None:
        return None
    paras = []
    max_size = 0
    for p in tf.paragraphs:
        runs = []
        lvl = 0
        try:
            pPr = p._p.find("{%s}pPr" % A_NS)
            if pPr is not None and pPr.get("lvl"):
                lvl = int(pPr.get("lvl"))
        except Exception:
            lvl = 0
        base = shape_default_size
        if lvls and lvl in lvls:
            base = lvls[lvl]
        psize = p.font.size.pt * PT_TO_PX if p.font.size is not None else base
        # 按 XML 子元素顺序走，保留 a:br 软换行。
        # python-pptx 的 paragraph.runs 不含 br，只用它会丢掉段内换行，
        # 把"问题"和"答："粘成一行。
        rlist = list(p.runs)
        ri = 0
        for ch in p._p:
            tag = ch.tag.rsplit("}", 1)[-1]
            if tag == "r" and ri < len(rlist):
                r = rlist[ri]
                ri += 1
                t = r.text
                if not t:
                    continue
                st = run_style(r, psize, fam, theme, fonts)
                max_size = max(max_size, st["size"])
                runs.append({"text": t, "style": st})
            elif tag == "br":
                runs.append({"text": "\n", "br": True,
                             "style": _br_style(runs[-1]["style"] if runs else None, psize, fam)})
        if not runs:
            # 空段落不是噪声：PowerPoint 大量用空行撑段间距
            # （植被第 37 页一个框 8 段里有 5 段是空的，丢掉后三段题目全挤在一起）。
            epr = p._p.find(qn("a:endParaRPr"))
            esz = psize
            if epr is not None and epr.get("sz"):
                try:
                    esz = int(epr.get("sz")) / 100.0 * PT_TO_PX
                except ValueError:
                    pass
            runs = [{"text": "\u00a0", "style": {
                "size": r2(esz), "family": fam, "weight": 400,
                "color": "#000000", "italic": False, "underline": False,
                "opacity": 1.0}}]
        align = ALIGN_MAP.get(int(p.alignment), "left") if p.alignment is not None else "left"
        ls = p.line_spacing
        if isinstance(ls, float):
            # PowerPoint 的 spcPct 是相对「单倍行高」，而单倍行高 ≈ 字号 × 1.2。
            # 直接当 CSS 倍数用会整体偏紧 17%（150% 行距排出来像 125%）。
            lh = round(ls * 1.2, 2)
        elif ls is not None and hasattr(ls, "pt"):
            # 精确行距（磅值）→ 相对倍数
            px = ls.pt * PT_TO_PX
            lh = round(px / psize, 2) if psize else 1.32
        else:
            lh = 1.32
        # 下限 1.2：低于此值字形会溢出文本框，造成行间重叠
        lh = max(1.2, min(lh, 3.0))
        sb = 0.0
        try:
            if p.space_before is not None:
                sb = r2(float(p.space_before.pt) * PT_TO_PX)
        except Exception:
            sb = 0.0
        # 段后距同样要读：PPT 的问答排版普遍是 spcBef + spcAft 各 12pt，
        # 只读段前会让每段之间少一半间距，三十行下来整页往上收一屏。
        sa = 0.0
        try:
            if p.space_after is not None:
                sa = r2(float(p.space_after.pt) * PT_TO_PX)
        except Exception:
            sa = 0.0
        paras.append({"runs": runs, "align": align, "line_height": lh,
                      "space_before": sb, "space_after": sa})
    if not paras:
        return None
    fs, lr = autofit_scale(tf)
    if fs != 1.0 or lr:
        for pa in paras:
            if lr:
                pa["line_height"] = round(max(1.05, pa["line_height"] * (1 - lr)), 3)
            if fs != 1.0:
                for rn in pa["runs"]:
                    rn["style"]["size"] = r2(rn["style"]["size"] * fs)
    return {
        "paragraphs": paras,
        "align": paras[0]["align"],
        "valign": (VALIGN_MAP.get(int(tf.vertical_anchor), "top")
                   if tf.vertical_anchor else (anchor or "top")),
        "line_height": paras[0]["line_height"],
        "wrap": bool(wrap),
        "padding": [emu2px(tf.margin_top), emu2px(tf.margin_right),
                    emu2px(tf.margin_bottom), emu2px(tf.margin_left)],
    }


# ---------- 组合形状变换 ----------

def fill_hex(shape):
    """从 FillFormat 取纯色。渐变取首色。无填充返回 None。"""
    try:
        f = shape.fill
        if f.type is None:
            return None
        try:
            c = rgb_of(f.fore_color)
            if c:
                return c
        except Exception:
            pass
        try:
            stops = list(f.gradient_stops)
            if stops:
                return rgb_of(stops[0].color)
        except Exception:
            pass
    except Exception:
        pass
    return None


def _local(tag):
    return tag.rsplit("}", 1)[-1] if "}" in tag else tag


def _num(v, d=0.0):
    try:
        return float(v)
    except (TypeError, ValueError):
        return d


def cust_paths(cg):
    """把 custGeom 的 pathLst 转成 SVG path 片段。

    这是像素还原的关键：自定义多边形的包围盒（xfrm）经常远大于它真正
    画出来的图形。例如"顶部一条 4px 细线"的包围盒可以是 888x85，
    按矩形填充会整块盖住下面的卡片。
    """
    out = []
    for path in cg.iter():
        if _local(path.tag) != "path":
            continue
        pw = _num(path.get("w"), 0.0)
        ph = _num(path.get("h"), 0.0)
        d = []
        for seg in path:
            name = _local(seg.tag)
            pts = []
            for pt in seg:
                if _local(pt.tag) == "pt":
                    pts.append((_num(pt.get("x")), _num(pt.get("y"))))
            if name == "moveTo" and pts:
                d.append("M%.2f %.2f" % pts[0])
            elif name == "lnTo" and pts:
                d.append("L%.2f %.2f" % pts[0])
            elif name == "cubicBezTo" and len(pts) >= 3:
                d.append("C" + " ".join("%.2f %.2f" % p for p in pts[:3]))
            elif name == "quadBezTo" and len(pts) >= 2:
                d.append("Q" + " ".join("%.2f %.2f" % p for p in pts[:2]))
            elif name == "close":
                d.append("Z")
        if d:
            out.append({"w": pw, "h": ph, "d": " ".join(d)})
    return out


_PRST = {
    "rect": "rect",
    "roundRect": "roundRect",
    "ellipse": "ellipse",
    "circle": "ellipse",
    "flowChartProcess": "rect",
    "rightArrow": "rect",
    "leftArrow": "rect",
    "upArrow": "rect",
    "downArrow": "rect",
}


def shape_geo(shape, w, h):
    """返回几何描述 dict。

    geometry: rect | roundRect | ellipse | path
    path 类型额外带 paths=[{w,h,d}]，按 viewBox 缩放到包围盒。
    """
    res = {"geometry": "rect", "radius": 0.0, "paths": None}
    try:
        spPr = shape._element.find(qn("p:spPr"))
    except Exception:
        return res
    if spPr is None:
        return res

    cg = spPr.find(qn("a:custGeom"))
    if cg is not None:
        paths = cust_paths(cg)
        if paths:
            res["geometry"] = "path"
            res["paths"] = paths
            return res
        # 空路径的多边形什么都不画，直接丢掉比填成矩形安全
        res["geometry"] = "path"
        res["paths"] = []
        return res

    pg = spPr.find(qn("a:prstGeom"))
    if pg is None:
        return res
    prst = pg.get("prst") or "rect"
    adj = None
    av = pg.find(qn("a:avLst"))
    if av is not None:
        for gd in av.findall(qn("a:gd")):
            if gd.get("name") in ("adj", "adj1"):
                f = gd.get("fmla") or ""
                try:
                    adj = int(f.split()[-1]) / 100000.0
                except (ValueError, IndexError):
                    pass
    geo = _PRST.get(prst, "rect")
    res["geometry"] = geo
    if geo == "roundRect":
        ratio = adj if adj is not None else 0.16667
        res["radius"] = round(min(w, h) * ratio, 2)
    return res


def fill_info(shape, theme=None):
    """返回 (hex, alpha)。读 spPr/solidFill；主题色与 lumMod 必须一起解析，
    否则深蓝色横条会渲染成浅白（第 35 页整条标题带消失）。"""
    try:
        spPr = shape._element.find(qn("p:spPr"))
    except Exception:
        return None, 1.0
    if spPr is None:
        return None, 1.0
    if spPr.find(qn("a:noFill")) is not None:
        return None, 1.0
    sf = spPr.find(qn("a:solidFill"))
    if sf is None:
        return fill_hex(shape), 1.0
    for ch in sf:
        color, alpha = parse_color_node(ch, theme)
        if color:
            return color, round(alpha if alpha is not None else 1.0, 3)
    return fill_hex(shape), 1.0


def group_map(shape):
    """返回 (off_x, off_y, sx, sy) 用于把组合内子元素坐标还原到 slide 坐标。"""
    grp = shape._element.find(qn("p:grpSpPr"))
    if grp is None:
        return None
    xfrm = grp.find(qn("a:xfrm"))
    if xfrm is None:
        return None
    choff = xfrm.find(qn("a:chOff"))
    chext = xfrm.find(qn("a:chExt"))
    if choff is None or chext is None:
        return None
    cx, cy = float(chext.get("cx", 0) or 0), float(chext.get("cy", 0) or 0)
    gw = float(shape.width or 0)
    gh = float(shape.height or 0)
    sx = gw / cx if cx else 1.0
    sy = gh / cy if cy else 1.0
    return (float(choff.get("x", 0) or 0), float(choff.get("y", 0) or 0), sx, sy)


def abs_box(shape, gmap, base=(0.0, 0.0)):
    ox, oy = base
    if gmap is None:
        return (emu2px(shape.left) + ox, emu2px(shape.top) + oy)
    choff_x, choff_y, sx, sy = gmap
    x = emu2px(shape.left) - r2(choff_x / EMU_PER_PX)
    y = emu2px(shape.top) - r2(choff_y / EMU_PER_PX)
    return (r2(x * sx) + ox, r2(y * sy) + oy)


# ---------- 资源 ----------

R_NS = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
SVG_NS = "{http://schemas.microsoft.com/office/drawing/2016/SVG/main}"
P14_NS = "{http://schemas.microsoft.com/office/powerpoint/2010/main}"

MEDIA_EXT = {
    "video/mp4": ".mp4", "video/quicktime": ".mov", "video/x-msvideo": ".avi",
    "video/x-ms-wmv": ".wmv", "video/webm": ".webm",
    "audio/mpeg": ".mp3", "audio/wav": ".wav", "audio/x-wav": ".wav",
    "audio/mp4": ".m4a",
}


def media_blob(shape):
    """取视频/音频数据。

    PowerPoint 把嵌入的媒体放在 p14:media 的 r:embed 上（Office 2010+），
    老文件则只有 a:videoFile 的 r:link 指向外部文件。python-pptx 对
    MSO_SHAPE_TYPE.MEDIA 没有任何高层接口，只能读 XML。
    """
    el = shape._element
    rid = None
    node = el.find(".//" + P14_NS + "media")
    if node is not None:
        rid = node.get(R_NS + "embed")
    if not rid:
        for tag in ("a:videoFile", "a:audioFile", "a:quickTimeFile"):
            n = el.find(".//" + qn(tag))
            if n is not None:
                rid = n.get(R_NS + "link") or n.get(R_NS + "embed")
                if rid:
                    break
    if not rid:
        return None, None
    try:
        part = shape.part.related_part(rid)
        blob = part.blob
    except Exception:
        return None, None
    ctype = (getattr(part, "content_type", "") or "").split(";")[0].strip().lower()
    return blob, MEDIA_EXT.get(ctype, ".mp4")


def save_media(blob, ext, assets, adir):
    h = hashlib.md5(blob).hexdigest()[:16]
    if h in assets:
        return h
    adir.mkdir(parents=True, exist_ok=True)
    target = adir / f"{h}{ext}"
    target.write_bytes(blob)
    kind = "audio" if ext in (".mp3", ".wav", ".m4a") else "video"
    assets[h] = {"path": str(target), "type": kind, "size": len(blob),
                 "w": None, "h": None, "orig": None}
    return h


def pic_blob(shape):
    """取图片数据，优先 SVG 矢量源（Office 2016+ 把 svg 存在 asvg:svgBlip 里，
    python-pptx 的标准 image 接口读不到，会抛 no embedded image）。"""
    el = shape._element
    svg = el.find(".//" + SVG_NS + "svgBlip")
    if svg is not None:
        rid = svg.get(R_NS + "embed")
        if rid:
            try:
                return shape.part.related_part(rid).blob, "svg"
            except Exception:
                pass
    blip = el.find(".//" + qn("a:blip"))
    if blip is not None:
        rid = blip.get(R_NS + "embed")
        if rid:
            try:
                return shape.part.related_part(rid).blob, "raster"
            except Exception:
                pass
    try:
        return shape.image.blob, "raster"
    except Exception:
        return None, None


def _is_emf(blob):
    """EMF: 文件头 type=1，且偏移 40 处是 ' EMF'；WMF: D7 CD C6 9A 或 placeable 头。"""
    if len(blob) < 44:
        return False
    if blob[40:44] == b" EMF":
        return True
    return blob[:4] in (b"\xd7\xcd\xc6\x9a", b"\x01\x00\x09\x00", b"\x02\x00\x09\x00")


def _emf_to_png(blob):
    """浏览器不认 EMF/WMF。用 GDI+ 渲染成 PNG（公式、嵌入的 Word 都靠这条路径）。"""
    import os
    import tempfile
    try:
        import emf2png
    except Exception:
        return None, None
    fd, src = tempfile.mkstemp(suffix=".emf")
    os.close(fd)
    dst = src + ".png"
    try:
        with open(src, "wb") as fh:
            fh.write(blob)
        w, h = emf2png.convert(src, dst, 1.0)
        with open(dst, "rb") as fh:
            return fh.read(), (w, h)
    except Exception:
        return None, None
    finally:
        for p in (src, dst):
            try:
                os.remove(p)
            except OSError:
                pass


def save_blob(blob, assets, adir, kind, hint=None):
    h = hashlib.md5(blob).hexdigest()[:16]
    if h in assets:
        return h
    head = blob[:400].lower()
    is_svg = hint == "svg" or b"<svg" in head
    w = hgt = None
    if is_svg:
        ext = ".svg"
    elif _is_emf(blob):
        # 矢量预览图（公式、嵌入 Word、老剪贴画）全是 EMF，必须先栅格化，
        # 否则 HTML 里是一张打不开的图（Excel 课件里的公式会整页空白）。
        png, size = _emf_to_png(blob)
        if png:
            blob = png
            w, hgt = size
            ext = ".png"
        else:
            return None
    else:
        ext = ".png"
        try:
            from PIL import Image
            import io
            im = Image.open(io.BytesIO(blob))
            ext = "." + (im.format or "PNG").lower().replace("jpeg", "jpg")
            w, hgt = im.size
        except Exception:
            pass
    target = adir / f"{h}{ext}"
    adir.mkdir(parents=True, exist_ok=True)
    target.write_bytes(blob)
    assets[h] = {"path": str(target), "type": "image", "size": len(blob),
                 "w": w, "h": hgt, "orig": None, "vector": is_svg}
    return h



# ---------- 表格样式 ----------
# 表格的表头底色 / 隔行浅色 / 白字，几乎全部来自 ppt/tableStyles.xml 的
# <a:tblStyle>，单元格自己的 tcPr 是空的。不解析这张表，表格就会变成
# 一张全白格 + 灰线，跟原版完全不是一个东西（植被第 37 页表头绿色全丢）。

_TABLE_STYLES = {}
_CUR_SRC = [None]

_TBL_PARTS = ("wholeTbl", "band1H", "band2H", "band1V", "band2V",
              "firstRow", "lastRow", "firstCol", "lastCol")


def load_table_styles(src):
    key = str(src)
    if key in _TABLE_STYLES:
        return _TABLE_STYLES[key]
    out = {}
    try:
        import zipfile
        from lxml import etree
        with zipfile.ZipFile(key) as z:
            xml = z.read("ppt/tableStyles.xml")
        root = etree.fromstring(xml)
    except Exception:
        _TABLE_STYLES[key] = out
        return out
    t = "{%s}" % A_NS
    for st in root.iter(t + "tblStyle"):
        sid = st.get("styleId")
        if not sid:
            continue
        d = {}
        for part in _TBL_PARTS:
            node = st.find(t + part)
            if node is None:
                continue
            sf = node.find("%stcStyle/%sfill/%ssolidFill" % (t, t, t))
            fill_node = sf[0] if (sf is not None and len(sf)) else None
            tx = node.find("%stcTxStyle" % t)
            tx_node = None
            if tx is not None:
                for tag in ("schemeClr", "srgbClr"):
                    tx_node = tx.find(t + tag)
                    if tx_node is not None:
                        break
            d[part] = (fill_node, tx_node)
        if d:
            out[sid] = d
    _TABLE_STYLES[key] = out
    return out


def table_cell_style(shape, row, col, theme):
    """按 tblPr 的 firstRow / bandRow 选出这一格用哪个样式分区。"""
    styles = load_table_styles(_CUR_SRC[0]) if _CUR_SRC[0] else {}
    if not styles:
        return None, None
    el = shape._element
    tblPr = el.find(".//{%s}tblPr" % A_NS)
    sid = None
    if tblPr is not None:
        sn = tblPr.find("{%s}tableStyleId" % A_NS)
        sid = sn.text if sn is not None else None
    style = styles.get(sid or "") or next(iter(styles.values()), {})
    if not style:
        return None, None
    first_row = tblPr is not None and tblPr.get("firstRow") in ("1", "true")
    band = tblPr is not None and tblPr.get("bandRow") in ("1", "true")
    part = "wholeTbl"
    if first_row and row == 0:
        part = "firstRow"
    elif band and row >= (1 if first_row else 0):
        base = 1 if first_row else 0
        part = "band1H" if ((row - base) % 2 == 0) else "band2H"
    fill_node, tx_node = style.get(part) or style.get("wholeTbl") or (None, None)
    if fill_node is None and part != "wholeTbl":
        fill_node, tx_node = style.get("wholeTbl") or (None, None)
    bg, alpha = parse_color_node(fill_node, theme) if fill_node is not None else (None, None)
    fg, _ = parse_color_node(tx_node, theme) if tx_node is not None else (None, None)
    return bg, fg


# ---------- 形状 ----------

def shape_to_block(shape, assets, adir, gmap=None, base=(0.0, 0.0), inh=None):
    theme_x = inh.colors if inh else None
    st = shape.shape_type
    x, y = abs_box(shape, gmap, base)
    w = r2(emu2px(shape.width) * (gmap[2] if gmap else 1))
    h = r2(emu2px(shape.height) * (gmap[3] if gmap else 1))
    box = {"x": x, "y": y, "w": w, "h": h,
           "rot": r2(getattr(shape, "rotation", 0) or 0)}

    def mk(kind, content, style=None):
        return {"id": str(shape.shape_id), "kind": kind, "box": box,
                "opacity": 1.0, "style": style or {}, "content": content}

    if st == MSO_SHAPE_TYPE.GROUP:
        return None  # 由调用方递归展开

    # 视频 / 音频（MSO_SHAPE_TYPE.MEDIA）。整页铺满的视频很常见，
    # 漏掉这一类会让整页变成白屏。
    if str(st).startswith("MEDIA"):
        blob, ext = media_blob(shape)
        if blob is None:
            return None
        aid = save_media(blob, ext, assets, adir)
        return mk("media", {"asset": aid, "poster": None, "controls": True,
                            "autoplay": False, "loop": False, "volume": 100})

    if st == MSO_SHAPE_TYPE.PICTURE:
        blob, hint = pic_blob(shape)
        if blob is None:
            return None
        aid = save_blob(blob, assets, adir, "image", hint)
        if not aid:
            return None
        return mk("image", {"asset": aid, "fit": "fill", "crop": None})

    if getattr(shape, "has_table", False):
        tbl = shape.table
        cols = [r2(emu2px(c.width)) for c in tbl.columns]
        rows = []
        for ri, r in enumerate(tbl.rows):
            cells = []
            for ci, c in enumerate(r.cells):
                try:
                    cell = textframe_to_ir(c.text_frame, 16,
                                           theme=theme_x,
                                           fonts=((inh.title_family, inh.body_family)
                                                  if inh else None))
                except Exception:
                    cell = {"paragraphs": [{"runs": [
                        {"text": c.text or "", "style": {"size": 16, "family": "Microsoft YaHei",
                                                         "weight": 400, "color": "#333333",
                                                         "italic": False, "underline": False,
                                                         "opacity": 1.0}}],
                        "align": "left", "line_height": 1.3}]}
                if cell is None:
                    cell = {"paragraphs": []}
                bg, fg = table_cell_style(shape, ri, ci, theme_x)
                if bg:
                    cell["fill"] = bg
                    cell["fill_opacity"] = 1.0
                if fg:
                    # 表头白字就来自样式里的 tcTxStyle
                    for pp in cell.get("paragraphs") or []:
                        for rn in pp.get("runs") or []:
                            rn["style"]["color"] = fg
                cells.append(cell)
            rows.append(cells)
        return mk("table", {"cols": cols, "rows": rows, "header": True,
                            "border": "#D0D0D0", "border_width": 1})

    # 嵌入对象（Word 文档 / 公式 / Excel 表格）：pptx 里没有可渲染的几何，
    # 唯一的可视化载体是 <p:oleObj> 的 Fallback <p:pic> 里那张 EMF 预览图。
    # 不处理的话，整块内容在 HTML 里凭空消失（数学课件的例题就是这样丢的）。
    if shape._element.tag == qn("p:graphicFrame"):
        rid = None
        for blip in shape._element.iter(qn("a:blip")):
            rid = blip.get(R_NS + "embed")
            if rid:
                break
        if rid:
            blob = None
            try:
                blob = shape.part.related_part(rid).blob
            except Exception:
                blob = None
            if blob:
                aid = save_blob(blob, assets, adir, "image",
                                "emf" if _is_emf(blob) else "raster")
                if aid:
                    return mk("image", {"asset": aid, "fit": "fill", "crop": None})
        return None

    if getattr(shape, "has_text_frame", False) and shape.text_frame.text.strip():
        ds, lvls, anc, fam = 18.0 * PT_TO_PX, None, None, None
        try:
            if inh is not None and getattr(shape, "is_placeholder", False):
                pf = shape.placeholder_format
                pt, lv = inh.resolve(pf.idx, str(pf.type))
                ds = pt * PT_TO_PX
                anc = inh.resolve_anchor(pf.idx, str(pf.type))
                fam = inh.resolve_family(pf.idx, str(pf.type))
                if lv:
                    lvls = {k: v * PT_TO_PX for k, v in lv.items()}
        except Exception:
            pass
        ir = textframe_to_ir(shape.text_frame, ds,
                             wrap=shape.text_frame.word_wrap is not False,
                             lvls=lvls, anchor=anc, family=fam,
                             theme=(inh.colors if inh else None),
                             fonts=((inh.title_family, inh.body_family)
                                    if inh else None))
        if ir is None:
            return None
        # 判断是否为纯文本（无填充无描边）→ text；否则 shape + 内嵌文字
        fill, falpha = fill_info(shape, theme_x)
        line_fmt = getattr(shape, "line", None)
        has_line = False
        lw = 0
        if line_fmt is not None:
            try:
                lw = float(line_fmt.width.pt) if line_fmt.width else 0
                has_line = lw > 0
            except Exception:
                has_line = False
        if fill is None and not has_line:
            return mk("text", ir)
        g = shape_geo(shape, w, h)
        return mk("shape", {
            "geometry": g["geometry"], "paths": g["paths"], "path": None,
            "fill": fill, "fill_opacity": falpha,
            "line": ({"color": rgb_of(line_fmt.color) or "#CCCCCC",
                      "width": r2(lw * PT_TO_PX), "dash": "solid"} if has_line else None),
            "radius": g["radius"], "text": ir,
        })

    # 纯形状 / 线条
    fill, falpha = fill_info(shape, theme_x)
    line_fmt = getattr(shape, "line", None)
    lc, lw = None, 0
    if line_fmt is not None:
        try:
            lw = float(line_fmt.width.pt) * PT_TO_PX if line_fmt.width else 0
            lc = rgb_of(line_fmt.color)
        except Exception:
            lw = 0
    g = shape_geo(shape, w, h)
    if fill is None and lw <= 0 and not g["paths"]:
        return None
    return mk("shape", {
        "geometry": g["geometry"], "paths": g["paths"], "path": None,
        "fill": fill, "fill_opacity": falpha,
        "line": ({"color": lc or "#CCCCCC", "width": r2(lw), "dash": "solid"} if lw > 0 else None),
        "radius": g["radius"],
    })


def master_bg_image(slide):
    """抓母版背景图：pptx 里 <p:bg><a:blipFill r:embed=...> 挂在 slideMaster 上，
    slide 本身通常没有 p:bg。python-pptx 的高层接口读不到，必须走 XML 关系链。

    返回 (asset_id, alpha)：asset_id 已存进全局 _MASTER_BG[0] 的 assets 字典。
    """
    try:
        layout = slide.slide_layout
        master = layout.slide_master
        for part in (layout, master):
            el = part._element
            bg = el.find(qn("p:cSld") + "/" + qn("p:bg"))
            if bg is None:
                bg = el.find(".//" + qn("p:bg"))
            if bg is None:
                continue
            blip = bg.find(".//" + qn("a:blip"))
            if blip is None:
                continue
            rid = blip.get(R_NS + "embed")
            if not rid:
                continue
            related = part.part.related_part(rid)
            blob = related.blob
            ctype = (getattr(related, "content_type", "") or "").lower()
            ext = ".png" if "png" in ctype else (".jpg" if "jpeg" in ctype or "jpg" in ctype else ".png")
            assets, adir = _MASTER_BG[0]
            if assets is None:
                return None, None
            h = save_media(blob, ext, assets, adir)
            # 母版背景图属于 image 而非 video，纠正 type 供渲染器识别
            assets[h]["type"] = "image"
            # <a:alphaModFix amt="71000"/> -> 0.71
            alpha = None
            amt = bg.find(".//" + qn("a:alphaModFix"))
            if amt is not None and amt.get("amt"):
                try:
                    alpha = round(int(amt.get("amt")) / 100000.0, 3)
                except ValueError:
                    pass
            return h, alpha
    except Exception:
        pass
    return None, None


_MASTER_BG = [None, None]


def slide_bg(slide):
    try:
        bg = slide.background
        f = bg.fill
        if f.type is not None:
            c = rgb_of(f.fore_color)
            if c:
                return {"type": "color", "value": c}
    except Exception:
        pass
    # 页面没有自己的背景时，回落到母版背景图
    h, alpha = master_bg_image(slide)
    if h:
        bg = {"type": "image", "asset": h, "value": h}
        if alpha is not None and alpha < 1:
            bg["opacity"] = alpha
        return bg
    return {"type": "color", "value": "#FFFFFF"}


# PowerPoint 的动画编号（presetID）到效果的映射。只收课堂上最常见的几个，
# 其余一律按淡入处理——宁可效果朴素，也不要把飞入方向做反。
PRESET_FX = {
    1: "appear", 2: "fly-bottom", 3: "wipe", 4: "wipe-left", 5: "fly-left",
    6: "zoom", 7: "fly-top", 8: "fly-right", 9: "zoom", 10: "fade",
    11: "zoom", 12: "zoom", 13: "fade", 14: "zoom", 17: "wipe",
    18: "wipe-left", 22: "wipe", 23: "zoom", 26: "zoom", 53: "wipe",
}

P_NS = "http://schemas.openxmlformats.org/presentationml/2006/main"


def slide_group_map(slide):
    """cNvPr id -> 祖先组合 id。用于把「组合整体进场」的动画下发给子元素。"""
    out = {}
    try:
        tree = slide._element.find(f".//{{{P_NS}}}spTree")
    except Exception:
        return out
    if tree is None:
        return out
    tags = ("sp", "pic", "graphicFrame", "grpSp", "cxnSp")

    def walk(node, parent=None):
        for ch in node:
            tag = ch.tag.rsplit("}", 1)[-1]
            if tag not in tags:
                continue
            cnv = ch.find(f"{{{P_NS}}}cNvPr")
            if cnv is None:
                cnv = ch.find(f".//{{{P_NS}}}cNvPr")
            cid = cnv.get("id") if cnv is not None else None
            if cid and parent and cid != parent:
                out[cid] = parent
            if tag == "grpSp":
                walk(ch, cid or parent)

    walk(tree)
    return out


def parse_timing(slide, blocks, group_of=None):
    """把 <p:timing> 里的入场动画翻译成「第几次点击出什么」。

    结构是四层 par 套娃：mainSeq → 每个 click 组 → 效果 → 目标形状。
    click 组的分界看 stCondLst/cond@delay：indefinite = 等老师点击，
    0 = 与上一动画同时（PowerPoint 的 With Previous）。
    """
    if not blocks:
        return 0
    by_id = {str(b.get("id")): b for b in blocks if b.get("id")}
    try:
        el = slide._element
    except Exception:
        return 0
    main = el.find(f".//{{{P_NS}}}timing//{{{P_NS}}}cTn[@nodeType='mainSeq']")
    if main is None:
        return 0
    holder = main.find(f"{{{P_NS}}}childTnLst")
    if holder is None:
        return 0

    # 先按 spid 收集，再统一回填。中间不能直接写块：
    # PowerPoint 会反复给同一个 spid 挂效果（进入 + 强调 + 分组级联），
    # 边解析边写会把「组合」上的那次进入记到第一个碰巧匹配的子块上。
    seq = []          # [(click?, [spid...])]
    info = {}         # spid -> (presetID, dur, click)
    for grp in holder.findall(f"{{{P_NS}}}par"):
        cond = grp.find(f".//{{{P_NS}}}stCondLst/{{{P_NS}}}cond")
        click = (cond is not None and cond.get("delay") == "indefinite")
        ids = []
        for ctn in grp.iter(f"{{{P_NS}}}cTn"):
            # 只取入场。强调/退场不做：课堂上退场动画几乎不用，
            # 做错会让讲完的内容凭空消失，比不做更糟。
            if ctn.get("presetClass") != "entr":
                continue
            tgt = ctn.find(f".//{{{P_NS}}}spTgt")
            if tgt is None:
                continue
            spid = str(tgt.get("spid"))
            ids.append(spid)
            if spid in info:
                continue
            try:
                pid = int(ctn.get("presetID") or 10)
            except ValueError:
                pid = 10
            try:
                dur = int(float(ctn.get("dur") or 500))
            except ValueError:
                dur = 500
            info[spid] = (pid, dur, click)
        # 没有任何本页形状的组（点击播放视频这类 mediacall）不占一步，
        # 否则「第 1 步」会是个空步，老师按一下什么都不出。
        if ids:
            seq.append((click, ids))

    if not seq:
        return 0

    # 把 spid 上的步号摊到块上：块自己的 id 可能不在动画里（组合被拆成了子块），
    # 那就沿祖先链往上找最近的那个动画目标。
    raw_step = {}
    cur = 0
    for click, ids in seq:
        if click or cur == 0:
            cur += 1
        for spid in ids:
            raw_step.setdefault(spid, cur)

    def chain_of(bid):
        out, node, n = [], bid, 0
        while node and n < 12:
            out.append(node)
            node = (group_of or {}).get(node)
            n += 1
        return out

    hit_step = {}
    for b in blocks:
        bid = str(b.get("id"))
        for anc in chain_of(bid):
            if anc in raw_step:
                hit_step[bid] = raw_step[anc]
                break

    # 压缩步号：压缩掉「只挂了音频/视频调用」的空步，
    # 否则 HUD 上会出现按一下什么都不变的空档（verify 会报断档）。
    used = sorted(set(hit_step.values()))
    remap = {v: i + 1 for i, v in enumerate(used)}

    for b in blocks:
        bid = str(b.get("id"))
        if bid not in hit_step:
            continue
        # 归到哪个 spid 的动画上，就用那个 spid 的效果参数
        key = next((x for x in chain_of(bid) if x in info), None)
        if key is None:
            continue
        pid, dur, click = info[key]
        b["anim"] = {
            "step": remap[hit_step[bid]],
            "fx": PRESET_FX.get(pid, "fade"),
            "duration": max(1, min(dur, 3000)),
            "delay": 0,
            "trigger": "click" if click else "with",
        }
    return len(used)


def parse(src: Path, out_dir: Path, mode: str):
    _CUR_SRC[0] = src
    pr = Presentation(str(src))
    adir = out_dir / "assets"
    assets = {}
    _MASTER_BG[0] = (assets, adir)
    cw = r2(pr.slide_width / EMU_PER_PX)
    ch = r2(pr.slide_height / EMU_PER_PX)

    slides = []
    nblocks = 0
    for i, s in enumerate(pr.slides):
        blocks = []
        try:
            inh = Inherit(s)
        except Exception:
            inh = None

        def walk(shapes, gmap=None, base=(0.0, 0.0)):
            for sh in shapes:
                if sh.shape_type == MSO_SHAPE_TYPE.GROUP:
                    gm = group_map(sh)
                    # 空组合（组框 ext 为 0）在 PowerPoint 里根本不渲染，
                    # 里面的形状是编辑残留。照搬会渲染出一整块盖住页面的色块
                    # （植被第 37 页的深灰底就是这么来的）。
                    if gm is None or float(sh.width or 0) <= 0 or float(sh.height or 0) <= 0:
                        continue
                    gx, gy = abs_box(sh, gmap, base)
                    # 组合子元素坐标是相对 chOff 的，先归零再加组偏移
                    if gm:
                        child_base = (gx - emu2px(gm[0] * gm[2]) + 0, gy)
                    else:
                        child_base = (gx, gy)
                    walk(sh.shapes, gm, (gx, gy))
                    continue
                b = shape_to_block(sh, assets, adir, gmap, base, inh)
                if b:
                    blocks.append(b)

        walk(s.shapes)
        anim_steps = parse_timing(s, blocks, slide_group_map(s))
        nblocks += len(blocks)
        notes = ""
        try:
            if s.has_notes_slide:
                notes = (s.notes_slide.notes_text_frame.text or "").strip()
        except Exception:
            pass
        slides.append({
            "index": i, "id": str(i),
            "background": slide_bg(s),
            "notes": notes,
            "blocks": blocks,
            "anim_steps": anim_steps,
            "interactions": [],
        })

    ir = {
        "version": "1.0",
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "source": {"kind": "pptx", "path": str(src), "title": src.stem, "app": "PowerPoint"},
        "canvas": {"w": cw, "h": ch},
        "mode": mode,
        "theme": {"bg": "#FFFFFF", "font_family": "Microsoft YaHei", "palette": []},
        "assets": assets,
        "slides": slides,
    }
    return ir, nblocks


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("input")
    ap.add_argument("-o", "--out", default=None)
    ap.add_argument("--mode", default="pixel", choices=["pixel", "structured"])
    args = ap.parse_args()

    src = Path(args.input)
    if not src.exists():
        sys.exit(f"文件不存在: {src}")
    out = Path(args.out) if args.out else src.parent / (src.stem + "_build")
    out.mkdir(parents=True, exist_ok=True)

    ir, n = parse(src, out, args.mode)
    (out / "ir.json").write_text(json.dumps(ir, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"[ok] {ir['source']['title']}  页数={len(ir['slides'])}  元素={n}  资源={len(ir['assets'])}")
    print(f"[ir] {out / 'ir.json'}")


if __name__ == "__main__":
    main()
