import json
import pathlib

ir = json.loads(pathlib.Path(r"build/deck_real/ir.json").read_text(encoding="utf-8"))
sl = ir["slides"][4]  # 第5页

for b in sl["blocks"]:
    c = b.get("content") or {}
    if b.get("kind") != "text":
        continue
    paras = c.get("paragraphs") or []
    for p in paras:
        runs = p.get("runs") or []
        text = "".join(r.get("text", "") for r in runs)
        if "材料一" not in text:
            continue
        box = b["box"]
        print("box: x=%.2f y=%.2f w=%.2f h=%.2f" % (box["x"], box["y"], box["w"], box["h"]))
        print("base_size=%.2f line_px=%.2f wrap=%s" % (
            c.get("base_size", 0), c.get("line_px", 0), c.get("wrap")))
        print("段落数:", len(paras))
        print()
        print("全文:")
        print(text)
