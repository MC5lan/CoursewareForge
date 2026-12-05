import json
import subprocess
import sys
import pathlib

EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
html = sys.argv[1]
js = sys.argv[2]

# 用 Chrome DevTools Protocol 跑脚本拿 console 输出：直接 --dump-dom 拿不到 video 状态，
# 改用 headless + virtual-time + --enable-logging 的 console 回显并不可靠，
# 这里换一个简单可靠的办法：注入脚本把结果写进 document.title，再 dump DOM。
script = pathlib.Path(js).read_text(encoding="utf-8")
inject = """
<script>
window.addEventListener('load', function(){
  setTimeout(function(){
    var out = [];
    var vids = document.querySelectorAll('video');
    for (var i=0;i<vids.length;i++){
      var v=vids[i];
      out.push('v'+i+' rs='+v.readyState+' dur='+(isFinite(v.duration)?v.duration.toFixed(2):v.duration)+
               ' wh='+v.videoWidth+'x'+v.videoHeight+' err='+(v.error?v.error.code:'none'));
    }
    var d=document.createElement('div');
    d.id='VPROBE';
    d.textContent=out.join(' | ');
    document.body.appendChild(d);
  }, 6000);
});
</script>
"""

src = pathlib.Path(html).read_text(encoding="utf-8", errors="replace")
if "</body>" in src:
    src = src.replace("</body>", inject + "</body>", 1)
else:
    src += inject

tmp = pathlib.Path(r"C:\cwt\probe.html")
tmp.write_text(src, encoding="utf-8")
print("wrote", tmp)

r = subprocess.run([EDGE, "--headless=new", "--disable-gpu", "--dump-dom",
                    "--virtual-time-budget=20000", "--window-size=1280,720",
                    tmp.as_uri()],
                   capture_output=True, timeout=180)
dom = r.stdout.decode("utf-8", "replace")
i = dom.find('id="VPROBE"')
if i < 0:
    print("VPROBE not found")
    print(dom[:500])
else:
    seg = dom[i:i + 700]
    print(seg)
