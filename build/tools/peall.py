import struct
import pathlib
import sys

def subsys(p):
    d = pathlib.Path(p).read_bytes()
    e = struct.unpack_from("<I", d, 0x3C)[0]
    opt = e + 24
    osv = struct.unpack_from("<HH", d, opt + 40)
    subv = struct.unpack_from("<HH", d, opt + 48)
    return osv, subv

root = pathlib.Path(sys.argv[1])
rows = []
for f in sorted(root.glob("*.dll")):
    try:
        osv, subv = subsys(f)
        rows.append((f.name, osv, subv))
    except Exception as ex:
        rows.append((f.name, None, str(ex)))

for name, osv, subv in rows:
    if osv is None:
        print("%-46s ERR %s" % (name, subv))
    else:
        flag = "" if subv[0] <= 6 else "   <== LOADER REJECTS ON WIN7"
        print("%-46s OS=%s.%s SUBSYS=%s.%s%s" % (name, osv[0], osv[1], subv[0], subv[1], flag))

bad = sum(1 for n, o, s in rows if o is not None and s[0] > 6)
print("\n%d files, %d with subsystem > 6 (Win7 rejects)" % (len(rows), bad))
