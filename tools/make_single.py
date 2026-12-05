# -*- coding: utf-8 -*-
"""把 dist 里的 runtime 与 engine 打成归档，编译成单文件 exe。

归档格式（与 src/CoursewareForge/Bundle.cs 严格对应，改一边必须同步改另一边）：
    "CFPK1" | uint32 文件数 | uint64 解压总字节
    重复 { uint16 名长(utf8) | uint64 数据长 | 名 | 数据 }
整体再用 gzip 压一层。

用法：
    python tools/make_single.py [--dist dist] [--out 输出.exe] [--py build/py38/python.exe]

产物默认 dist-single/CoursewareForge.exe。exe 启动时把归档解压到
%LOCALAPPDATA%\\CoursewareForge\\rt-<指纹>，之后直接复用。
"""
import argparse
import gzip
import io
import os
import shutil
import struct
import subprocess
import sys
import tempfile

MAGIC = b"CFPK1"
CSC = os.path.join(os.environ.get("WINDIR", r"C:\Windows"),
                   r"Microsoft.NET\Framework\v3.5\csc.exe")

# 打进单文件的内容（相对 dist）。使用说明与 demo 也一起带上，解压后能看到。
INCLUDE = ["runtime", "engine", "app.ico", "使用说明.txt", "demo.pptx"]

# 解压缓存里不需要的东西：字节码、日志、测试目录
SKIP_DIRS = {"__pycache__", "test", "tests", ".git"}
SKIP_EXT = {".pyc", ".pyo", ".log", ".pdb"}


def collect(dist):
    """返回 [(相对路径, 绝对路径)]，路径统一用 / 分隔。"""
    if not os.path.isdir(dist):
        sys.exit("找不到文件夹版产物：%s\n请先运行 prepare_runtime.bat 和 build_app.bat。" % dist)

    rows = []
    for item in INCLUDE:
        src = os.path.join(dist, item)
        if not os.path.exists(src):
            print("[warn] 跳过不存在的项: %s" % src, file=sys.stderr)
            continue
        if os.path.isfile(src):
            rows.append((item, src))
            continue
        for dirpath, dirnames, filenames in os.walk(src):
            dirnames[:] = [d for d in dirnames if d.lower() not in SKIP_DIRS]
            for fn in filenames:
                if os.path.splitext(fn)[1].lower() in SKIP_EXT:
                    continue
                full = os.path.join(dirpath, fn)
                rel = os.path.relpath(full, dist).replace(os.sep, "/")
                rows.append((rel, full))
    rows.sort()
    return rows


def build_payload(rows):
    total = sum(os.path.getsize(p) for _, p in rows)
    buf = io.BytesIO()
    buf.write(MAGIC)
    buf.write(struct.pack("<IQ", len(rows), total))
    for rel, path in rows:
        name = rel.encode("utf-8")
        data_len = os.path.getsize(path)
        buf.write(struct.pack("<HQ", len(name), data_len))
        buf.write(name)
        with open(path, "rb") as f:
            while True:
                chunk = f.read(1 << 20)
                if not chunk:
                    break
                buf.write(chunk)
    raw = buf.getvalue()
    # mtime=0 让同样的输入得到同样的字节，便于比对
    return gzip.compress(raw, compresslevel=9, mtime=0), total, len(raw)


def resgen_compile(sources, out_exe, ico, payload_path, root):
    """把 payload 作为原始文件资源链进 exe。

    用 /resource:文件,资源名 时，csc 会把文件原样写进清单资源；
    运行期 Assembly.GetManifestResourceStream(name) 拿到就是原始字节，
    不需要自己拼 .resources 格式。
    """
    cmd = [CSC, "/nologo", "/target:winexe", "/platform:anycpu", "/optimize+",
           "/codepage:65001",
           "/win32icon:" + ico,
           "/out:" + out_exe,
           "/resource:" + payload_path + ",CoursewareForge.payload",
           ] + sources + ["/r:System.dll", "/r:System.Drawing.dll",
                          "/r:System.Windows.Forms.dll"]
    r = subprocess.run(cmd, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    if r.stdout.strip():
        print(r.stdout)
    if r.stderr.strip():
        print(r.stderr)
    return r.returncode


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dist", default="dist")
    ap.add_argument("--out", default=os.path.join("dist-single", "CoursewareForge.exe"))
    ap.add_argument("--keep-cache", action="store_true",
                    help="保留临时目录，便于排查")
    args = ap.parse_args()

    src_dir = os.path.join("src", "CoursewareForge")
    sources = [os.path.join(src_dir, n) for n in
               ("MainForm.cs", "Theme.cs", "Controls.cs", "Bundle.cs", "Splash.cs",
                "Payload.cs", "AssemblyInfo.cs", "Engine.cs", "Cli.cs")]
    ico = os.path.join(src_dir, "app.ico")

    for p in sources + [ico]:
        if not os.path.exists(p):
            sys.exit("缺少源文件: " + p)

    rows = collect(args.dist)
    blob, total, raw_len = build_payload(rows)
    print("[payload] %d 个文件, 原始 %.2f MB -> gzip %.2f MB"
          % (len(rows), raw_len / 1048576.0, len(blob) / 1048576.0))

    out_dir = os.path.dirname(os.path.abspath(args.out))
    if not os.path.isdir(out_dir):
        os.makedirs(out_dir)

    root = tempfile.mkdtemp(prefix="cf-single-")
    try:
        payload_path = os.path.join(root, "payload.bin")
        with open(payload_path, "wb") as f:
            f.write(blob)
        rc = resgen_compile(sources, os.path.abspath(args.out), ico, payload_path, root)
        if rc != 0:
            sys.exit("编译失败，退出码 %d" % rc)
    finally:
        if not args.keep_cache:
            shutil.rmtree(root, ignore_errors=True)

    size_mb = os.path.getsize(args.out) / 1048576.0
    print("[ok] %s  %.2f MB" % (args.out, size_mb))
    print("单文件版首次运行会把运行时解压到 %%LOCALAPPDATA%%\\CoursewareForge，"
          "之后启动不再解压。")


if __name__ == "__main__":
    main()
