import sys, os
from playwright.sync_api import sync_playwright

html, outdir = sys.argv[1], sys.argv[2]
os.makedirs(outdir, exist_ok=True)
JS = """() => {
  document.querySelectorAll('.blk[data-when]').forEach(el => {
    el.classList.remove('shown'); el.classList.add('pre');
    el.style.opacity = '0';
  });
  document.querySelectorAll('.blk.reveal-hidden').forEach(el => el.style.opacity = '0');
}"""

with sync_playwright() as p:
    b = p.chromium.launch(channel="msedge")
    pg = b.new_page(viewport={"width": 1280, "height": 720}, device_scale_factor=1)
    pg.goto("file:///" + html.replace("\\", "/"))
    pg.wait_for_timeout(1500)
    n = pg.evaluate("Deck.total()")
    for i in range(1, n + 1):
        pg.evaluate(f"Deck.go({i})")
        pg.wait_for_timeout(120)
        pg.evaluate(JS)          # 回到「一步都没点」的初始态，等价于 PowerPoint 的静态导出
        pg.wait_for_timeout(250)
        pg.screenshot(path=os.path.join(outdir, f"s{i:02d}.png"))
    b.close()
print("done", n)
