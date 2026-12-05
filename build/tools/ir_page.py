import json
import pathlib
import sys

irp = sys.argv[1]
idx = int(sys.argv[2]) - 1

ir = json.loads(pathlib.Path(irp).read_text(encoding="utf-8"))
W = ir["canvas"]["w"]
H = ir["canvas"]["h"]

sl = ir["slides"][idx]
print("canvas %.0f x %.0f, slide %d, blocks %d" % (W, H, idx + 1, len(sl.get("blocks", []))))
print()
print("%-8s %7s %7s %7s %7s  %s" % ("kind", "x", "y", "w", "h", "note"))
print("-" * 96)

bad = 0
for b in sl.get("blocks", []):
    box = b.get("box", {})
    x, y = box.get("x", 0), box.get("y", 0)
    w, h = box.get("w", 0), box.get("h", 0)
    note = ""
    if x + w > W + 0.5:
        note += "RIGHT+%.1f " % (x + w - W)
        bad += 1
    if y + h > H + 0.5:
        note += "BOTTOM+%.1f " % (y + h - H)
        bad += 1
    if x < -0.5:
        note += "LEFT%.1f " % x
        bad += 1

    kind = b.get("kind", "?")
    c = b.get("content", {})
    txt = ""
    if kind == "text":
        paras = c.get("paragraphs") or []
        if paras:
            runs = paras[0].get("runs") or []
            if runs:
                txt = (runs[0].get("text") or "")[:30]
        txt = "[%d段] %s" % (len(paras), txt)
    elif kind == "image":
        txt = c.get("asset", "")[:14]

    print("%-8s %7.1f %7.1f %7.1f %7.1f  %s%s" % (kind, x, y, w, h, note, txt))

print()
print("溢出项:", bad)
