import struct
import sys
import pathlib

# PE 可选头的 MajorSubsystemVersion 决定最低操作系统：
#   6.0 = Vista, 6.1 = Win7, 6.2 = Win8, 10.0 = Win10
NAMES = {5.0: "Win2000", 5.1: "XP", 5.2: "XP x64/2003", 6.0: "Vista", 6.1: "Win7",
         6.2: "Win8", 6.3: "Win8.1", 10.0: "Win10"}


def check(path: pathlib.Path):
    try:
        data = path.read_bytes()
    except Exception as e:
        return None, "read error: %s" % e
    if data[:2] != b"MZ":
        return None, "not PE"
    e_lfanew = struct.unpack_from("<I", data, 0x3C)[0]
    if data[e_lfanew:e_lfanew + 4] != b"PE\0\0":
        return None, "no PE sig"
    coff = e_lfanew + 4
    machine, nsec = struct.unpack_from("<HH", data, coff)
    opt_size_off = coff + 16
    opt_size = struct.unpack_from("<H", data, opt_size_off)[0]
    opt = coff + 20
    magic = struct.unpack_from("<H", data, opt)[0]
    if magic == 0x10b:      # PE32
        major = struct.unpack_from("<H", data, opt + 48)[0]
        minor = struct.unpack_from("<H", data, opt + 50)[0]
        subsys = struct.unpack_from("<H", data, opt + 52)[0]
    elif magic == 0x20b:    # PE32+
        major = struct.unpack_from("<H", data, opt + 48)[0]
        minor = struct.unpack_from("<H", data, opt + 50)[0]
        subsys = struct.unpack_from("<H", data, opt + 52)[0]
    else:
        return None, "unknown magic %x" % magic
    ver = major + minor / 100.0
    arch = {0x14c: "x86", 0x8664: "x64", 0xaa64: "arm64"}.get(machine, hex(machine))
    return ver, arch


def main(root):
    root = pathlib.Path(root)
    exts = {".exe", ".dll", ".pyd"}
    rows = []
    for f in sorted(root.rglob("*")):
        if f.suffix.lower() not in exts:
            continue
        ver, arch = check(f)
        if ver is None:
            continue
        rows.append((str(f.relative_to(root)), ver, arch))

    worst = 0.0
    print("%-46s %-8s %-6s %s" % ("file", "subsys", "arch", "min OS"))
    print("-" * 78)
    for name, ver, arch in rows:
        if isinstance(arch, str) and arch in ("x86", "x64", "arm64"):
            if ver > worst:
                worst = ver
            label = NAMES.get(round(ver, 1), "?")
            flag = "" if ver <= 6.1 else "  <== 高于 Win7"
            print("%-46s %-8s %-6s %s%s" % (name, ver, arch, label, flag))
        else:
            print("%-46s %-8s %-6s %s" % (name, ver, arch, "?"))
    print("-" * 78)
    print("最高要求: %s" % NAMES.get(round(worst, 1), worst))
    print("Win7 (6.1) 结论: %s" % ("全部可加载" if worst <= 6.1 else "存在 Win8+ 依赖"))


if __name__ == "__main__":
    main(sys.argv[1])
