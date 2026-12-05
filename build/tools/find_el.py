import re
import sys
import zipfile

p = sys.argv[1]
slide = sys.argv[2]
needle = sys.argv[3]

z = zipfile.ZipFile(p)
data = z.read("Slides/%s.xml" % slide).decode("utf-8", "replace")

i = data.find(needle)
print("found at", i)
if i < 0:
    sys.exit(1)

# 向前找元素起始，向后找结束
start = data.rfind("<Element", 0, i)
if start < 0:
    start = max(0, i - 4000)
end = data.find("</Element>", i)
if end < 0:
    end = min(len(data), i + 4000)

chunk = data[start:end + 10]
print("chunk len", len(chunk))
print()

# 打印所有属性名=值，特别是位置尺寸
for m in re.finditer(r'([A-Za-z][A-Za-z0-9_.]*)\s*=\s*"([^"]{0,80})"', chunk):
    k, v = m.group(1), m.group(2)
    if k.lower() in ("x", "y", "w", "h", "width", "height", "left", "top",
                     "angle", "rotate", "textmargin", "geometrytype", "id",
                     "originpptxname", "fontsize", "autofit", "wrap", "flow"):
        print("  %-20s = %s" % (k, v))

print()
print("--- first 1500 chars of element ---")
print(chunk[:1500])
