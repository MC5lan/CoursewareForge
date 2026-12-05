import sys
from PIL import Image

src = sys.argv[1]
out = sys.argv[2]
left = int(sys.argv[3])
top = int(sys.argv[4])
right = int(sys.argv[5])
bottom = int(sys.argv[6])
scale = float(sys.argv[7]) if len(sys.argv) > 7 else 2.0

im = Image.open(src)
box = im.crop((left, top, right, bottom))
nw = int(box.width * scale)
nh = int(box.height * scale)
box = box.resize((nw, nh), Image.NEAREST)
box.save(out)
print("cropped", src, "->", out, box.size)
