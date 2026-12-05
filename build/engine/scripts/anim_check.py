"""逐页步进：进入某页后按 steps 次右方向键，记录每次可见块数。
判据：末态必须全显；中间每次点击都要有变化（不能空按）。"""
import sys, json
from playwright.sync_api import sync_playwright

html, ir = sys.argv[1], sys.argv[2]
d = json.load(open(ir, encoding="utf-8"))
pages = [(s["index"] + 1, s.get("anim_steps") or 0,
          sum(1 for b in s["blocks"] if b.get("anim"))) for s in d["slides"]]

COUNT = """() => [...document.querySelectorAll('.slide.on .blk')]
   .filter(e => parseFloat(getComputedStyle(e).opacity) > 0.5).length"""
TOTAL = "() => document.querySelectorAll('.slide.on .blk').length"
CUR = "() => [...document.querySelectorAll('.slide')].findIndex(s=>s.classList.contains('on'))+1"

with sync_playwright() as p:
    b = p.chromium.launch(channel="msedge")
    pg = b.new_page(viewport={"width": 1280, "height": 720})
    pg.goto("file:///" + html.replace("\\", "/"))
    pg.wait_for_timeout(1500)
    bad = []
    for num, steps, anims in pages:
        if steps <= 0:
            continue
        pg.evaluate(f"Deck.go({num})")
        pg.wait_for_timeout(320)
        if pg.evaluate(CUR) != num:
            print(f"!! p{num} 未能定位到该页")
            continue
        seq = [pg.evaluate(COUNT)]
        jumped = False
        for _ in range(steps):
            pg.keyboard.press("ArrowRight")
            pg.wait_for_timeout(180)
            if pg.evaluate(CUR) != num:
                jumped = True
                break
            seq.append(pg.evaluate(COUNT))
        total = pg.evaluate(TOTAL)
        empty = sum(1 for i in range(1, len(seq)) if seq[i] == seq[i - 1])
        ok = (not jumped) and seq[-1] >= total - 1 and len(seq) == steps + 1
        if not ok or empty:
            bad.append(num)
        print(f"{'ok ' if ok and not empty else '!! '}p{num:<3} steps={steps:<3} anim={anims:<3} "
              f"块={total:<3} 可见={seq}{' 翻页了' if jumped else ''}")
    print("\n问题页:", bad if bad else "无")
    b.close()
