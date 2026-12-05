import json
import pathlib

ir = json.loads(pathlib.Path(r"build/deck_real/ir.json").read_text(encoding="utf-8"))
W = ir["canvas"]["w"]
H = ir["canvas"]["h"]

print("canvas %.0f x %.0f" % (W, H))
print()
total = 0
for si, sl in enumerate(ir["slides"], 1):
    over = []
    for b in sl.get("blocks", []):
        box = b.get("box", {})
        x, y = box.get("x", 0), box.get("y", 0)
        w, h = box.get("w", 0), box.get("h", 0)
        rx = x + w - W
        ry = y + h - H
        if rx > 0.5 or ry > 0.5:
            kind = b.get("kind", "?")
            txt = ""
            if kind == "text":
                paras = (b.get("content") or {}).get("paragraphs") or []
                if paras:
                    runs = paras[0].get("runs") or []
                    if runs:
                        txt = (runs[0].get("text") or "")[:22]
            over.append((kind, x, y, w, h, rx, ry, txt))
    if over:
        print("--- 第 %d 页: %d 个元素溢出 ---" % (si, len(over)))
        for kind, x, y, w, h, rx, ry, txt in over:
            flag = []
            if rx > 0.5:
                flag.append("右+%.1f" % rx)
            if ry > 0.5:
                flag.append("下+%.1f" % ry)
            print("   %-7s x=%-7.1f w=%-7.1f  %-14s %s" % (kind, x, w, " ".join(flag), txt))
        total += len(over)

print()
print("合计溢出元素:", total)
