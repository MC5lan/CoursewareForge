import pathlib
import shutil
import sys

# 从 Windows6.1-KB2999226-x86.cab 解出的目录里选出 Win7 (6.1.7601) 版 UCRT，
# 放进 Python 运行时目录做 app-local 部署。
# 必须用 6.1.7601 的版本：子系统版本高于 6.1 的镜像会被 Win7 加载器拒绝。
CAB = pathlib.Path(r"C:\Users\（MC5lan）\WIN7Harness-Workspace\build\kbcab")
DST = pathlib.Path(sys.argv[1])

# 优先取 23175（较新分支），缺失时回落到 18972
groups = [
    "x86_microsoft-windows-ucrt_31bf3856ad364e35_6.1.7601.23175_none_ae1225b1910fa4d9",
    "x86_microsoft-windows-ucrt_31bf3856ad364e35_6.1.7601.18972_none_ad85afe677f485c8",
]
apifwd = [
    "x86_microsoft-windows-u..rsalcrt-apifwd-win7_31bf3856ad364e35_6.1.7601.23175_none_4e12eb8b85dd5f41",
    "x86_microsoft-windows-u..rsalcrt-apifwd-win7_31bf3856ad364e35_6.1.7601.18972_none_4d8675c06cc24030",
]

copied = []

for grp in groups:
    d = CAB / grp
    if d.is_dir():
        for f in d.glob("*.dll"):
            shutil.copy2(f, DST / f.name)
            copied.append(f.name)
        break

for grp in apifwd:
    d = CAB / grp
    if d.is_dir():
        for f in d.glob("*.dll"):
            shutil.copy2(f, DST / f.name)
            copied.append(f.name)
        break

print("copied", len(copied), "UCRT files ->", DST)
for n in sorted(copied):
    print("   ", n)
