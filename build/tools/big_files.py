# -*- coding: utf-8 -*-
"""检查已暂存文件的体积分布"""
import os
import subprocess

out = subprocess.run(["git", "ls-files", "-s"], capture_output=True)
text = out.stdout.decode("utf-8", "replace")

rows = []
for line in text.splitlines():
    if "\t" not in line:
        continue
    p = line.split("\t", 1)[1]
    if p.startswith('"'):
        # git 对非 ASCII 路径加了引号并转义，跳过（这些是源码，体积小）
        p = p.strip('"')
    if os.path.exists(p):
        rows.append((os.path.getsize(p), p))

rows.sort(reverse=True)
total = sum(r[0] for r in rows)
for sz, p in rows[:15]:
    print('%9.2f MB  %s' % (sz / 1048576.0, p))
print('-' * 56)
print('total %.2f MB, %d files' % (total / 1048576.0, len(rows)))
