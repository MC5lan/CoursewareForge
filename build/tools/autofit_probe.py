import re
import sys
import zipfile

p = sys.argv[1]
slide = sys.argv[2]
needle = sys.argv[3]

z = zipfile.ZipFile(p)
data = z.read("Slides/%s.xml" % slide).decode("utf-8", "replace")

i = data.find(needle)
if i < 0:
    sys.exit("not found")

# 找包住这段文字的最外层 <Shape>
start = data.rfind("<Shape>", 0, i)
if start < 0:
    start = data.rfind("<Element", 0, i)
end = data.find("</Shape>", i)
if end < 0:
    end = min(len(data), i + 20000)
chunk = data[start:end + 8]

print("chunk len", len(chunk))
print()

# 打印关键字段
for key in ("TextWidth", "TextHeight", "TextMargin", "TextContainerMargin",
            "IsTextLocationCustomize", "X", "Y", "Width", "Height",
            "AutoFit", "FontScale", "TextFit", "Overflow", "Wrap",
            "IsAutoFit", "Shrink", "Scale"):
    for m in re.finditer(r"<%s>([^<]*)</%s>" % (key, key), chunk):
        print("%-24s = %s" % (key, m.group(1)))
    for m in re.finditer(r'%s\s*=\s*"([^"]*)"' % key, chunk):
        print("%-24s = %s (attr)" % (key, m.group(1)))

print()
print("--- 所有含 Fit/Scale/Wrap/Overflow 的标签 ---")
for m in re.finditer(r"<([A-Za-z0-9_]*?(?:Fit|Scale|Wrap|Overflow|Shrink)[A-Za-z0-9_]*)>([^<]{0,60})</\1>", chunk):
    print("  %-28s %s" % (m.group(1), m.group(2)))
