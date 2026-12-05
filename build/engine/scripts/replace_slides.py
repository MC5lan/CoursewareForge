#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""在已生成的单文件课件 HTML 里替换指定页，用于把静态页改成互动页。

用法：
  python scripts/replace_slides.py deck.html -o out.html --config config.json

config.json:
{
  "pages": {
    "5":  {"html": "page5.html"},
    "11": {"html": "page11.html"}
  },
  "css": ["extra.css"],
  "js":  ["extra.js"],
  "embed": [{"id":"embed3d-b64", "file":"embedded.html", "target":"frame3d"}]
}

关键坑（务必遵守）：
1. 页标题会重复，必须按 **索引** 替换，不要按 data-title 匹配。
2. 从后往前替换，否则前面的替换会让后面的偏移失效。
3. 互动区根节点要带 data-nogo，否则课件运行时的全局 click 会翻页。
4. 互动页自身的 data-steps 要去掉，否则 stepForward 会先吃掉点击。
5. 内嵌独立 HTML 要用 iframe + base64→Blob URL：
   - 直接内联会和宿主 #stage 等 id 冲突；
   - 用 <script type="text/plain"> 存 base64，避免 </script> 截断；
   - 运行时 atob → Uint8Array → Blob → URL.createObjectURL → iframe.src。
   这样零外链，且 iframe 内键盘不会触发宿主翻页。
"""
import argparse
import base64
import io
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))


def read(p):
    with io.open(p, encoding="utf-8") as f:
        return f.read()


def write(p, s):
    with io.open(p, "w", encoding="utf-8") as f:
        f.write(s)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("deck")
    ap.add_argument("-o", "--out", required=True)
    ap.add_argument("--config", required=True)
    a = ap.parse_args()

    cfg = json.loads(read(a.config))
    doc = read(a.deck)

    starts = [m.start() for m in re.finditer(r'<section class="slide"', doc)]
    pages = cfg.get("pages", {})
    for num in sorted((int(k) for k in pages), reverse=True):
        a0 = starts[num - 1]
        b0 = doc.find("</section>", a0) + len("</section>")
        html_path = pages[str(num)]["html"]
        if not os.path.isabs(html_path):
            html_path = os.path.join(os.path.dirname(os.path.abspath(a.config)), html_path)
        doc = doc[:a0] + read(html_path) + doc[b0:]

    css = "\n".join(read(p) for p in cfg.get("css", []))
    if css:
        doc = doc.replace("</style>", css + "\n</style>", 1)

    for e in cfg.get("embed", []):
        path = e["file"]
        if not os.path.isabs(path):
            path = os.path.join(os.path.dirname(os.path.abspath(a.config)), path)
        b64 = base64.b64encode(open(path, "rb").read()).decode("ascii")
        payload = '<script type="text/plain" id="%s">%s</script>\n' % (e["id"], b64)
        doc = doc.replace("<script>", payload + "<script>", 1)

    js = "\n".join(read(p) for p in cfg.get("js", []))
    if js:
        idx = doc.rfind("</script>")
        if re.search(r"</\s*script", js, re.I):
            raise SystemExit("[error] JS contains a literal </script tag")
        doc = doc[:idx] + "\n" + js + "\n" + doc[idx:]

    write(a.out, doc)
    print("[ok] %s (%d bytes)" % (a.out, len(doc)))


if __name__ == "__main__":
    main()
