# -*- coding: utf-8 -*-
"""生成带安装器的分发包。

流程：
  1. 编译 Uninstall.exe（Uninstaller.cs）
  2. 编译 CoursewareForge.exe（主程序，文件夹版，不内嵌归档）
  3. 把 [主程序 exe + 卸载程序] 打成 app 归档
  4. 把 [runtime + engine + 图标 + 说明] 打成 payload 归档
  5. 编译 Setup.exe，把两个归档内嵌进去

产物：
  dist-installer/CoursewareForge-Setup.exe   安装器（约 14 MB）
  dist-installer/CoursewareForge.exe         免安装单文件版（顺带产出，方便一起发）

用法：
  build\\py38\\python.exe tools/make_installer.py
  build\\py38\\python.exe tools/make_installer.py --skip-single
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
SRC = os.path.join("src", "CoursewareForge")
INST = os.path.join(SRC, "Installer")

# 安装进目标目录的内容（相对 dist）
INCLUDE = ["runtime", "engine", "app.ico", "使用说明.txt", "demo.pptx"]
SKIP_DIRS = {"__pycache__", "test", "tests", ".git"}
SKIP_EXT = {".pyc", ".pyo", ".log", ".pdb"}

REF = ["/r:System.dll", "/r:System.Drawing.dll", "/r:System.Windows.Forms.dll"]
CSC_BASE = [CSC, "/nologo", "/target:winexe", "/platform:anycpu", "/optimize+",
            "/codepage:65001", "/win32icon:" + os.path.join(SRC, "app.ico")]


def csc(out_exe, sources, resources=None, refs=None):
    cmd = list(CSC_BASE) + ["/out:" + out_exe]
    for r in (resources or []):
        cmd.append("/resource:" + r)
    cmd += list(sources)
    cmd += refs or REF
    r = subprocess.run(cmd, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    if r.stdout.strip():
        print(r.stdout.strip())
    if r.stderr.strip():
        print(r.stderr.strip())
    if r.returncode != 0:
        sys.exit("编译失败：%s（退出码 %d）" % (out_exe, r.returncode))


def collect(dist):
    if not os.path.isdir(dist):
        sys.exit("找不到文件夹版产物：%s\n请先运行 prepare_runtime.bat 和 build_app.bat。"
                 % dist)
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
    blob = gzip.compress(raw, compresslevel=9, mtime=0)
    return blob, total, len(raw)


def rows_from_files(pairs):
    """[(归档内相对路径, 磁盘路径)] -> 排序后的行"""
    return sorted(pairs, key=lambda p: p[0])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dist", default="dist")
    ap.add_argument("--out-dir", default="dist-installer")
    ap.add_argument("--skip-single", action="store_true")
    args = ap.parse_args()

    if not os.path.isdir(args.out_dir):
        os.makedirs(args.out_dir)

    # 安装说明随安装包一起发出去，放在 exe 旁边
    readme = os.path.join("tools", "installer-readme.txt")
    if os.path.exists(readme):
        dst = os.path.join(args.out_dir, "安装说明.txt")
        shutil.copy(readme, dst)
        print("[readme] %s" % dst)

    root = tempfile.mkdtemp(prefix="cf-inst-")
    try:
        # ---------- 1. 卸载程序 ----------
        uninstaller = os.path.join(root, "Uninstall.exe")
        print("[1/5] 编译卸载程序")
        csc(uninstaller, [os.path.join(INST, "Uninstaller.cs"),
                          os.path.join(SRC, "Theme.cs")])

        # ---------- 2. 主程序（文件夹版，无内嵌归档）----------
        app_exe = os.path.join(root, "CoursewareForge.exe")
        print("[2/5] 编译主程序")
        csc(app_exe, [
            os.path.join(SRC, "MainForm.cs"),
            os.path.join(SRC, "Theme.cs"),
            os.path.join(SRC, "Controls.cs"),
            os.path.join(SRC, "Bundle.cs"),
            os.path.join(SRC, "Splash.cs"),
            os.path.join(SRC, "Payload.cs"),
            os.path.join(SRC, "AssemblyInfo.cs"),
            os.path.join(SRC, "Engine.cs"),
            os.path.join(SRC, "Cli.cs"),
        ])

        # ---------- 3. app 归档（主程序 + 卸载程序）----------
        print("[3/5] 打包程序文件")
        app_blob, _, _ = build_payload(rows_from_files([
            ("CoursewareForge.exe", app_exe),
            ("Uninstall.exe", uninstaller),
        ]))
        app_bin = os.path.join(root, "app.bin")
        with open(app_bin, "wb") as f:
            f.write(app_blob)

        # ---------- 4. 运行时归档 ----------
        print("[4/5] 打包运行时")
        rows = collect(args.dist)
        blob, total, raw_len = build_payload(rows)
        print("      %d 个文件, 原始 %.2f MB -> gzip %.2f MB"
              % (len(rows), raw_len / 1048576.0, len(blob) / 1048576.0))
        payload_bin = os.path.join(root, "payload.bin")
        with open(payload_bin, "wb") as f:
            f.write(blob)

        # ---------- 5. 安装器 ----------
        print("[5/5] 编译安装器")
        setup = os.path.join(os.path.abspath(args.out_dir), "CoursewareForge-Setup.exe")
        csc(setup, [
            os.path.join(INST, "InstallerProgram.cs"),
            os.path.join(INST, "InstallerForm.cs"),
            os.path.join(INST, "Silent.cs"),
            os.path.join(INST, "Shortcut.cs"),
            os.path.join(INST, "InstallerInfo.cs"),
            os.path.join(SRC, "Theme.cs"),
            os.path.join(SRC, "Controls.cs"),
            os.path.join(SRC, "Payload.cs"),
        ], resources=[
            payload_bin + ",CoursewareForge.installer.payload",
            app_bin + ",CoursewareForge.installer.app",
        ])

    finally:
        shutil.rmtree(root, ignore_errors=True)

    print()
    size = os.path.getsize(setup) / 1048576.0
    print("[ok] %s  %.2f MB" % (setup, size))

    # 顺带生成免安装单文件版，两者用同一份运行时
    if not args.skip_single:
        print("[附加] 生成免安装单文件版")
        rc = subprocess.run([sys.executable, os.path.join("tools", "make_single.py"),
                             "--dist", args.dist],
                            capture_output=True, text=True,
                            encoding="utf-8", errors="replace")
        if rc.returncode == 0:
            single = os.path.join("dist-single", "CoursewareForge.exe")
            if os.path.exists(single):
                dst = os.path.join(args.out_dir, "CoursewareForge.exe")
                shutil.copy(single, dst)
                print("       %s  %.2f MB"
                      % (dst, os.path.getsize(dst) / 1048576.0))
        else:
            print("       [warn] 单文件版生成失败：", rc.stderr[-300:])

    print()
    print("分发给别人时用：")
    print("  %s   安装器（可选本机 / U 盘，可指定位置）" % setup)
    print("  静默安装：Setup.exe /S /D=D:\\CoursewareForge")


if __name__ == "__main__":
    main()
