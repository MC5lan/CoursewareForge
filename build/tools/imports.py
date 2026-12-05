import struct
import sys
import pathlib


def rva_to_off(data, nsec, sec_table, rva):
    for i in range(nsec):
        off = sec_table + i * 40
        vsize, vaddr = struct.unpack_from("<II", data, off + 8)
        rawsize, rawptr = struct.unpack_from("<II", data, off + 16)
        if vaddr <= rva < vaddr + max(vsize, rawsize):
            return rawptr + (rva - vaddr)
    return None


def imports(path):
    data = pathlib.Path(path).read_bytes()
    e = struct.unpack_from("<I", data, 0x3C)[0]
    coff = e + 4
    machine, nsec = struct.unpack_from("<HH", data, coff)
    optsize = struct.unpack_from("<H", data, coff + 16)[0]
    opt = coff + 20
    magic = struct.unpack_from("<H", data, opt)[0]
    ddoff = opt + (96 if magic == 0x10b else 112)
    imp_rva = struct.unpack_from("<I", data, ddoff + 8)[0]
    secoff = opt + optsize
    names = []
    if imp_rva == 0:
        return names
    off = rva_to_off(data, nsec, secoff, imp_rva)
    if off is None:
        return names
    while True:
        ent = data[off:off + 20]
        if len(ent) < 20 or ent == b"\0" * 20:
            break
        name_rva = struct.unpack_from("<I", ent, 12)[0]
        if name_rva == 0:
            break
        noff = rva_to_off(data, nsec, secoff, name_rva)
        if noff is None:
            break
        end = data.index(b"\0", noff)
        names.append(data[noff:end].decode("ascii", "replace"))
        off += 20
    return names


if __name__ == "__main__":
    for target in sys.argv[1:]:
        p = pathlib.Path(target)
        if not p.exists():
            print(p, "MISSING")
            continue
        try:
            deps = imports(p)
        except Exception as ex:
            print("%-30s ERROR %s" % (p.name, ex))
            continue
        print("%s" % p.name)
        for d in sorted(set(deps)):
            print("    " + d)
