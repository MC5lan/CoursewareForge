#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
courseware-forge :: 媒体压缩

把 IR 引用的视频转成适合内嵌的 H.264 720p，图片转 WebP。
产出 <原名>.cw.<ext> 供 build_html.py 自动选用（不覆盖原文件）。

用法:
    python compress_media.py <ir.json 或 ir.json 所在目录> [--crf 26] [--height 720]
"""
import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path


def find_ffmpeg():
    p = shutil.which("ffmpeg")
    if p:
        return p
    for cand in (r"D:\ffmpeg\bin\ffmpeg.exe", r"C:\ffmpeg\bin\ffmpeg.exe"):
        if Path(cand).exists():
            return cand
    return None


def compress_video(src: Path, crf=26, height=720, ffmpeg="ffmpeg",
                   preset="medium", fps=None):
    dst = src.with_name(src.stem + ".cw.mp4")
    if dst.exists() and dst.stat().st_mtime >= src.stat().st_mtime:
        return dst, dst.stat().st_size
    vf = [f"scale=-2:'min({height},ih)'"]
    if fps:
        vf.append(f"fps={fps}")
    cmd = [
        ffmpeg, "-y", "-i", str(src),
        "-vf", ",".join(vf),
        "-c:v", "libx264", "-preset", preset, "-crf", str(crf),
        "-profile:v", "high", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "96k", "-ac", "2",
        "-movflags", "+faststart",
        str(dst),
    ]
    r = subprocess.run(cmd, capture_output=True, text=True,
                       encoding="utf-8", errors="ignore")
    if r.returncode != 0 or not dst.exists():
        print(f"  [fail] {src.name}: {r.stderr[-300:]}", file=sys.stderr)
        return None, 0
    # 低码率素材在低 CRF 下反而会变大，这种情况回退原片
    if dst.stat().st_size >= src.stat().st_size * 0.98:
        dst.unlink(missing_ok=True)
        return src, src.stat().st_size
    return dst, dst.stat().st_size


def make_poster(video: Path, ffmpeg, at=1.5):
    """抽首帧作封面。没有 poster 的 <video> 在未播放时是全黑一块，
    讲台上看不出这一页是视频页，很容易以为课件坏了。"""
    dst = video.with_name(video.stem + ".poster.jpg")
    if dst.exists() and dst.stat().st_mtime >= video.stat().st_mtime:
        return dst
    for t in (at, 0):
        cmd = [ffmpeg, "-y", "-ss", str(t), "-i", str(video),
               "-frames:v", "1", "-q:v", "4", "-vf", "scale=-2:'min(720,ih)'",
               str(dst)]
        r = subprocess.run(cmd, capture_output=True, text=True,
                           encoding="utf-8", errors="ignore")
        if r.returncode == 0 and dst.exists() and dst.stat().st_size > 1024:
            return dst
    return None


def compress_image(src: Path, quality=82, max_w=2400):
    dst = src.with_name(src.stem + ".cw.webp")
    if dst.exists() and dst.stat().st_mtime >= src.stat().st_mtime:
        return dst, dst.stat().st_size
    try:
        from PIL import Image
        im = Image.open(src)
        has_alpha = im.mode in ("RGBA", "LA") or "transparency" in im.info
        im = im.convert("RGBA" if has_alpha else "RGB")
        if im.width > max_w:
            im = im.resize((max_w, int(im.height * max_w / im.width)), Image.LANCZOS)
        im.save(dst, "WEBP", quality=quality, method=5)
        return dst, dst.stat().st_size
    except Exception as e:
        print(f"  [fail] {src.name}: {e}", file=sys.stderr)
        return None, 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("target")
    ap.add_argument("--crf", type=int, default=26)
    ap.add_argument("--preset", default="medium",
                    help="x264 预设，slow/veryslow 更小但更慢")
    ap.add_argument("--fps", type=int, default=None,
                    help="降低帧率（如 25）可显著减小体积")
    ap.add_argument("--height", type=int, default=720)
    ap.add_argument("--quality", type=int, default=82)
    args = ap.parse_args()

    t = Path(args.target)
    irp = t if t.suffix == ".json" else t / "ir.json"
    ir = json.loads(irp.read_text(encoding="utf-8"))

    ff = find_ffmpeg()
    if not ff:
        print("[warn] 未找到 ffmpeg，视频将保持原样内嵌", file=sys.stderr)

    total_in = total_out = 0
    nv = ni = 0
    ir_dirty = False
    for aid, a in list(ir.get("assets", {}).items()):
        p = Path(a["path"])
        if not p.exists():
            continue
        if a["type"] == "video":
            if not ff:
                continue
            before = p.stat().st_size
            out, after = compress_video(p, args.crf, args.height, ff,
                                            args.preset, args.fps)
            if out:
                total_in += before
                total_out += after
                nv += 1
                print(f"  video {p.name[:22]:24s} {before/1048576:7.2f}MB -> {after/1048576:6.2f}MB")
                # 首帧封面：挂到引用它的 media 块上
                poster = make_poster(out, ff)
                if poster:
                    pid = "poster_" + aid[:10]
                    ir["assets"][pid] = {
                        "path": str(poster), "type": "image",
                        "size": poster.stat().st_size, "w": None, "h": None,
                        "orig": None, "role": "poster",
                    }
                    for s in ir.get("slides", []):
                        for b in s.get("blocks", []):
                            if (b.get("kind") == "media"
                                    and (b.get("content") or {}).get("asset") == aid):
                                b["content"]["poster"] = pid
                    ir_dirty = True
        elif a["type"] == "image" and p.suffix.lower() != ".svg":
            if p.stat().st_size < 120_000:
                continue
            before = p.stat().st_size
            out, after = compress_image(p, args.quality)
            if out:
                total_in += before
                total_out += after
                ni += 1
                print(f"  image {p.name[:22]:24s} {before/1048576:7.2f}MB -> {after/1048576:6.2f}MB")

    if ir_dirty:
        irp.write_text(json.dumps(ir, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"[ir] 已写入视频封面 -> {irp}")

    if total_in:
        print(f"[ok] 视频 {nv} 个 / 图片 {ni} 张  "
              f"{total_in/1048576:.1f}MB -> {total_out/1048576:.1f}MB "
              f"（压掉 {100*(1-total_out/total_in):.0f}%）")
    else:
        print("[ok] 无需压缩")


if __name__ == "__main__":
    main()
