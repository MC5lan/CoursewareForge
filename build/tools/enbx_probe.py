import zipfile
import sys
import pathlib
import collections

p = pathlib.Path(sys.argv[1])
with zipfile.ZipFile(p) as z:
    names = z.namelist()
    print("total entries:", len(names))
    print()
    ext = collections.Counter()
    size = collections.Counter()
    for i in z.infolist():
        e = pathlib.Path(i.filename).suffix.lower() or "(noext)"
        ext[e] += 1
        size[e] += i.file_size
    print("%-16s %6s %12s" % ("ext", "count", "raw size"))
    print("-" * 40)
    for e, c in ext.most_common():
        print("%-16s %6d %10.1f MB" % (e, c, size[e] / 1048576.0))
    print()
    print("top-level dirs:")
    tops = collections.Counter()
    for n in names:
        tops[n.split("/")[0]] += 1
    for t, c in tops.most_common(15):
        print("  %-30s %d" % (t, c))
