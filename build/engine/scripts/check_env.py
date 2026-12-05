# -*- coding: utf-8 -*-
"""Environment check for courseware-forge.

    run.cmd check_env.py           # human readable
    run.cmd check_env.py --json    # machine readable

Exit code 0 = core pipeline runnable (pptx -> IR -> HTML -> verify).
Non-zero = something required is missing.
"""
import importlib
import json
import os
import shutil
import sys
from pathlib import Path

REQUIRED = [
    ("pptx", "python-pptx", "解析 .pptx（parse_pptx.py 必需）"),
    ("PIL", "Pillow", "图片解码 / EMF 栅格化（必需）"),
]
OPTIONAL = [
    ("numpy", "numpy", "probe_layout.py 反推行距、diff.py 像素比对"),
    ("playwright", "playwright", "anim_check.py / shot.py 浏览器截图与动画断言"),
    ("win32com", "pywin32", "dump_baseline.py 导出 PowerPoint 基准图"),
]


def probe_module(modname):
    try:
        m = importlib.import_module(modname)
    except Exception as exc:                     # noqa: BLE001 - report any failure
        return False, "%s: %s" % (type(exc).__name__, exc)
    ver = getattr(m, "__version__", "")
    return True, ver


def probe_ffmpeg():
    exe = os.environ.get("FFMPEG")
    if exe and Path(exe).is_file():
        return True, exe
    found = shutil.which("ffmpeg")
    return bool(found), found or ""


def probe_chromium():
    """shot.py / anim_check.py drive Playwright with channel="msedge"."""
    cands = [
        r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe",
        r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe",
        r"%ProgramFiles%\Google\Chrome\Application\chrome.exe",
        r"%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe",
    ]
    for c in cands:
        p = os.path.expandvars(c)
        if Path(p).is_file():
            return True, p
    return False, ""


def main(argv):
    as_json = "--json" in argv
    report = {
        "python": {
            "version": ".".join(str(x) for x in sys.version_info[:3]),
            "executable": sys.executable,
            "utf8_mode": bool(sys.flags.utf8_mode),
            "stdio": str(getattr(sys.stdout, "encoding", "")),
        },
        "required": {},
        "optional": {},
    }

    ok = True
    for mod, dist, why in REQUIRED:
        good, info = probe_module(mod)
        ok = ok and good
        report["required"][dist] = {"ok": good, "detail": info, "why": why}

    for mod, dist, why in OPTIONAL:
        good, info = probe_module(mod)
        report["optional"][dist] = {"ok": good, "detail": info, "why": why}

    ff_ok, ff_path = probe_ffmpeg()
    report["optional"]["ffmpeg"] = {
        "ok": ff_ok,
        "detail": ff_path or "未找到（视频保留原样，不影响出片）",
        "why": "compress_media.py 压缩视频",
    }
    br_ok, br_path = probe_chromium()
    report["optional"]["browser(msedge)"] = {
        "ok": br_ok,
        "detail": br_path or "未找到 Edge/Chrome（截图与动画断言不可用）",
        "why": "shot.py / anim_check.py",
    }
    report["ok"] = ok

    if as_json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0 if ok else 1

    py = report["python"]
    print("python  %s" % py["version"])
    print("  exe   %s" % py["executable"])
    print("  utf8  %s   stdio=%s" % (py["utf8_mode"], py["stdio"]))
    print()

    def dump(title, section):
        print(title)
        for name, item in section.items():
            mark = "ok  " if item["ok"] else "MISS"
            print("  [%s] %-18s %s" % (mark, name, item["detail"]))
            if not item["ok"]:
                print("         -> %s" % item["why"])
        print()

    dump("必需", report["required"])
    dump("可选", report["optional"])

    if not ok:
        print("结论：核心链路不可用，先装缺失的必需依赖（见 README-分发说明.md）。")
        return 1
    print("结论：核心链路可用（pptx -> IR -> HTML -> verify）。")
    missing = [k for k, v in report["optional"].items() if not v["ok"]]
    if missing:
        print("      可选能力缺失：%s" % "、".join(missing))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
