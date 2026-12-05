import struct
import pathlib
import sys

def info(p):
    d = pathlib.Path(p).read_bytes()
    if d[:2] != b"MZ":
        return "not PE"
    e = struct.unpack_from("<I", d, 0x3C)[0]
    machine, nsec = struct.unpack_from("<HH", d, e + 4)
    optsize = struct.unpack_from("<H", d, e + 20)[0]
    opt = e + 24
    magic = struct.unpack_from("<H", d, opt)[0]
    osv = struct.unpack_from("<HH", d, opt + 40)
    imgv = struct.unpack_from("<HH", d, opt + 44)
    subv = struct.unpack_from("<HH", d, opt + 48)
    return "OS=%d.%d IMG=%d.%d SUBSYS=%d.%d magic=%x" % (
        osv[0], osv[1], imgv[0], imgv[1], subv[0], subv[1], magic)

for p in sys.argv[1:]:
    print("%-56s %s" % (pathlib.Path(p).name, info(p)))
