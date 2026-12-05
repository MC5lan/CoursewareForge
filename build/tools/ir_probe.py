import json
import pathlib
import sys

ir = json.loads(pathlib.Path(r"build/deck_real/ir.json").read_text(encoding="utf-8"))
idx = int(sys.argv[1]) - 1
sl = ir["slides"][idx]

print("slide keys:", list(sl.keys()))
b = sl.get("blocks", [])
if b:
    print("\nfirst block keys:", list(b[0].keys()))
    print(json.dumps(b[0], ensure_ascii=False, indent=2)[:1200])
