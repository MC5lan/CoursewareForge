// 在页面里逐个检查 <video> 的真实可加载状态
const out = [];
const vids = document.querySelectorAll('video');
for (let i = 0; i < vids.length; i++) {
  const v = vids[i];
  out.push(`video[${i}] readyState=${v.readyState} duration=${isFinite(v.duration) ? v.duration.toFixed(2) : v.duration} ` +
           `videoWidth=${v.videoWidth} videoHeight=${v.videoHeight} srcLen=${(v.currentSrc || '').length}`);
}
console.log('VIDEODUMP_BEGIN');
out.forEach(l => console.log(l));
console.log('VIDEODUMP_END');
