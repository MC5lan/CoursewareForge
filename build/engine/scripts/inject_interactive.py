#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""把「拖拽匹配 + 玻璃自评」两个互动页注入已有的单文件 HTML 课件。

适用场景：课件里有一页是「问题 + 答案卡片」的静态页，想改成学生上台拖拽的游戏；
或者原课件带一张白底自评表，想融进深色玻璃风格。

用法：
  python scripts/inject_interactive.py base.html -o out.html --config config.json

config.json 结构：
{
  "tabs": [["match","任务五 · 拖拽匹配"],["feedback","成果反馈"]],
  "card_count": 8,
  "row_count": 4,
  "key_answer": "植被（生物）",
  "groups": [{"k":"soil","n":"土壤","icon":"土","hint":"..."}, ...],
  "cards":  [{"t":"减轻侵蚀","k":"soil"}, ...],
  "rows":   ["知识点1", ...],
  "opts":   ["不清楚","知道但不熟悉","基本掌握"]
}

注入点（按优先级自动探测）：
  CSS -> </style> 之前
  HTML -> </main> 之前（没有则用 <div id="toast"> 之前）
  JS  -> 宿主 IIFE 结束 ")();\n</script>" 之前；同时移除宿主旧的 tab 切换绑定，
         并替换 #back 的点击处理为 showView('summary')。
注入后务必跑 verify.py + 浏览器实测。
"""
import argparse
import io
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(os.path.dirname(HERE), "assets", "interactive")


def read(p):
    with io.open(p, encoding="utf-8") as f:
        return f.read()


def write(p, s):
    with io.open(p, "w", encoding="utf-8") as f:
        f.write(s)


def old_tab_block(doc):
    """匹配宿主原来的 $$('.tab').forEach(...) 绑定块（含 view-summary 的那一段）。"""
    start = doc.find("  $$('.tab').forEach(function(t){")
    if start < 0:
        return None
    end = doc.find("\n  });", start)
    if end < 0:
        return None
    block = doc[start:end + len("\n  });")]
    if "view-summary" not in block and "view-game" not in block:
        return None
    return block


def old_back_block(doc):
    start = doc.find("  $('#back').addEventListener('click', function(){")
    if start < 0:
        return None
    end = doc.find("\n  });", start)
    if end < 0:
        return None
    return doc[start:end + len("\n  });")]


def inject(base, cfg, out):
    doc = read(base)
    css = read(os.path.join(ASSETS, "match.css"))
    html = read(os.path.join(ASSETS, "match.html"))
    runtime = read(os.path.join(ASSETS, "match.js"))

    tabs = cfg.get("tabs", [["match", "任务五 · 拖拽匹配"], ["feedback", "成果反馈"]])
    count_match = cfg.get("card_count", 8)
    count_rows = cfg.get("row_count", 4)

    # 用配置里的数字替换模板里写死的计数，避免.json 与 DOM 不一致
    html = html.replace('id="mCount">0</b> / 8', 'id="mCount">0</b> / %d' % count_match)
    html = html.replace('id="mDoneN">0</b> / 8', 'id="mDoneN">0</b> / %d' % count_match)
    html = html.replace('id="fbDone">0</b> / 4', 'id="fbDone">0</b> / %d' % count_rows)
    html = html.replace('任务五 · <b>归衡：推动正向复苏</b>',
                        cfg.get("match_title_html", '任务五 · <b>归衡：推动正向复苏</b>'))
    html = html.replace('<h2>五、归衡：推动正向复苏</h2>',
                        '<h2>' + cfg.get("qcard_title", '五、归衡：推动正向复苏') + '</h2>')
    if cfg.get("material"):
        html = re.sub(r'(<div class="mat">).*?(</div>)',
                      lambda m: m.group(1) + cfg["material"] + m.group(2),
                      html, count=1, flags=re.S)
    if cfg.get("question"):
        html = re.sub(r'(<div class="task"><small>.*?</small>).*?(</div>)',
                      lambda m: m.group(1) + cfg["question"] + m.group(2),
                      html, count=1, flags=re.S)
    if cfg.get("stats"):
        cells = "".join('<div><b>%s</b><i>%s</i></div>' % (a, b) for a, b in cfg["stats"])
        html = re.sub(r'(<div class="mini-stats">).*?(</div>\s*</div>\s*<div class="task")',
                      lambda m: m.group(1) + cells + m.group(2),
                      html, count=1, flags=re.S)
    if cfg.get("win_text"):
        html = re.sub(r'(<div class="mwin" id="mWin"><span class="cc">✓</span><span>).*?(</span></div>)',
                      lambda m: m.group(1) + cfg["win_text"] + m.group(2),
                      html, count=1, flags=re.S)
    if cfg.get("slogan"):
        html = html.replace('一处受扰，整体连锁 · 一处修复，整体复苏', cfg["slogan"])
    if cfg.get("chain"):
        parts = cfg["chain"]
        chain_html = "".join('<i>%s</i>' % p if i % 2 == 0 else '<b>%s</b>' % p
                             for i, p in enumerate(parts))
        html = re.sub(r'(<div class="chain">).*?(</div>)',
                      lambda m: m.group(1) + chain_html + m.group(2),
                      html, count=1, flags=re.S)

    # 1) CSS
    if "</style>" not in doc:
        raise SystemExit("[error] no </style> anchor")
    doc = doc.replace("</style>", css + "\n</style>", 1)

    # 2) tabs
    nav = re.search(r'(<nav class="tabs">)(.*?)(</nav>)', doc, re.S)
    if not nav:
        raise SystemExit("[error] no <nav class=tabs> anchor")
    added = "".join('<button class="tab" data-view="%s">%s</button>' % (v, label) for v, label in tabs)
    doc = doc[:nav.end(2)] + "    " + added + "\n  " + doc[nav.end(2):]

    # 3) HTML
    if "</main>" in doc:
        doc = doc.replace("</main>", html + "\n</main>", 1)
    elif '<div id="toast">' in doc:
        doc = doc.replace('<div id="toast">', html + '\n\n<div id="toast">', 1)
    else:
        raise SystemExit("[error] no </main> or #toast anchor")

    # 4) 移除旧 tab 绑定（否则新 tab 点击后旧页不会隐藏）
    old = old_tab_block(doc)
    if old:
        doc = doc.replace(old, "", 1)
    else:
        print("[warn] old tab binding not found; check for conflicts", file=sys.stderr)

    ob = old_back_block(doc)
    if ob:
        doc = doc.replace(ob, "  $('#back').addEventListener('click', function(){ showView('summary'); });", 1)

    # 5) 数据 + 运行时，插到宿主 IIFE 结尾前
    js_anchor = "})();\n</script>"
    idx = doc.rfind(js_anchor)
    if idx < 0:
        raise SystemExit("[error] no IIFE </script> anchor")
    # 防止 JS 里出现 HTML 结束标签导致 script 被提前闭合（注释里也算）。
    if re.search(r"</\s*script", runtime, re.I):
        raise SystemExit("[error] runtime JS contains a literal </script tag")
    payload = {
        "groups": cfg.get("groups", []),
        "cards": cfg.get("cards", []),
        "rows": cfg.get("rows", []),
        "opts": cfg.get("opts", ["不清楚", "知道但不熟悉", "基本掌握"]),
        "keyAnswer": cfg.get("key_answer", "—"),
    }
    block = ("\n  /* ==== injected interactive module ==== */\n"
             "  window.IC = " + json.dumps(payload, ensure_ascii=False) + ";\n"
             + runtime + "\n")
    doc = doc[:idx] + block + doc[idx:]

    write(out, doc)
    print("[ok] %s (%d bytes)" % (out, len(doc)))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("base", help="宿主单文件 HTML")
    ap.add_argument("-o", "--out", required=True, help="输出 HTML")
    ap.add_argument("--config", required=True, help="JSON 配置")
    a = ap.parse_args()
    cfg = json.loads(read(a.config))
    inject(a.base, cfg, a.out)


if __name__ == "__main__":
    main()
