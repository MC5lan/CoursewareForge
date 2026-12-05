import zipfile
import sys
import re
import xml.etree.ElementTree as ET

p = sys.argv[1]
page = sys.argv[2] if len(sys.argv) > 2 else None

z = zipfile.ZipFile(p)
slides = [n for n in z.namelist() if n.startswith("Slides/") and n.endswith(".xml")]
print("slides:", sorted(slides))

target = None
for n in sorted(slides):
    if page and n.endswith(page + ".xml"):
        target = n
        break

if not target:
    sys.exit("slide not found")

data = z.read(target).decode("utf-8", "replace")
print("\n=== ", target, " len=", len(data))

# 找出所有文本元素及其位置/尺寸
root = ET.fromstring(data)


def walk(el, depth=0):
    tag = el.tag.split("}")[-1]
    attrib = {k.split("}")[-1]: v for k, v in el.attrib.items()}
    text = (el.text or "").strip()
    keys = {k: v for k, v in attrib.items()
            if k.lower() in ("x", "y", "w", "h", "width", "height", "left", "top",
                             "fontsize", "size", "type", "id")}
    if keys or (text and len(text) > 20):
        print("  " * depth + tag + " " + str(keys))
        if text:
            print("  " * depth + "   TXT: " + text[:120])
    for c in el:
        walk(c, depth + 1)


walk(root)
