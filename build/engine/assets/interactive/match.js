/* ================= 互动模块运行时（依赖宿主：$ $$ toast） =================
   数据来自 globalThis.IC，由 inject_interactive.py 注入。
   必须插在宿主 IIFE 内部（脚本收尾的 })(); 之前）。注意 JS 注释里不要写 HTML
   的结束标签字面量，否则解析器会提前闭合 script。 */

/* ---------- 通用视图切换 ---------- */
var VIEW_IDS = ['summary','game','match','feedback'];
function showView(v){
  $$('.tab').forEach(function(x){ x.classList.toggle('on', x.dataset.view === v); });
  VIEW_IDS.forEach(function(id){
    var el = $('#view-'+id); if(el) el.classList.toggle('on', id === v);
  });
  if(v === 'game' && typeof S !== 'undefined' && !S.inited && typeof initGame === 'function') initGame();
  if(v === 'match' && !M.inited) initMatch();
  if(v === 'feedback' && !F.inited) initFeedback();
}
$$('.tab').forEach(function(t){
  t.addEventListener('click', function(){ showView(t.dataset.view); });
});

/* ---------- 音效（Web Audio 合成，零外链） ---------- */
var AC = null, muted = false;
function ac(){
  if(!AC){
    var C = window.AudioContext || window.webkitAudioContext;
    if(!C) return null;
    AC = new C();
  }
  if(AC.state === 'suspended') AC.resume();
  return AC;
}
function tone(freq, dur, type, vol, delay){
  if(muted) return;
  var c = ac(); if(!c) return;
  var t0 = c.currentTime + (delay || 0);
  var o = c.createOscillator(), g = c.createGain();
  o.type = type || 'sine'; o.frequency.setValueAtTime(freq, t0);
  g.gain.setValueAtTime(0.0001, t0);
  g.gain.exponentialRampToValueAtTime(vol || .13, t0 + .016);
  g.gain.exponentialRampToValueAtTime(0.0001, t0 + dur);
  o.connect(g); g.connect(c.destination);
  o.start(t0); o.stop(t0 + dur + .02);
}
function sfxOk(){ tone(659.25,.16,'sine',.13,0); tone(880,.20,'sine',.11,.08); tone(1318.5,.24,'sine',.08,.16); }
function sfxBad(){ tone(196,.22,'sawtooth',.045,0); tone(155,.26,'sawtooth',.035,.10); }
function sfxWin(){ [523.25,659.25,783.99,1046.5,1318.5].forEach(function(f,i){ tone(f,.30,'sine',.11,i*.11); }); }

/* ---------- 拖拽匹配 ---------- */
var GROUPS = IC.groups || [], CARDS = IC.cards || [];
var M = { inited:false, done:0, sel:null, key:false };
var ROTS = [-2.4,1.7,-1.1,2.5,-1.9,1.3,-2.1,1.9];
var DYS  = [3,-4,5,-2,4,-3,2,-5];

function shuffle(a){
  for(var i=a.length-1;i>0;i--){ var j=Math.floor(Math.random()*(i+1)); var x=a[i];a[i]=a[j];a[j]=x; }
  return a;
}
function mRender(){
  $('#mZones').innerHTML = GROUPS.map(function(g){
    var tot = CARDS.filter(function(c){ return c.k===g.k; }).length;
    return '<div class="zone" data-k="'+g.k+'" tabindex="0">'+
      '<div class="zh"><span class="zi">'+g.icon+'</span><span class="zn">'+g.n+'</span><span class="zc">0/'+tot+'</span></div>'+
      '<div class="zhint">'+(g.hint||'')+'</div><div class="zlist"></div></div>';
  }).join('');
  var arr = shuffle(CARDS.slice());
  $('#mCards').innerHTML = arr.map(function(c,i){
    return '<div class="dcard" tabindex="0" data-k="'+c.k+'" style="--r:'+ROTS[i%ROTS.length]+'deg;--dy:'+DYS[i%DYS.length]+'px">'+c.t+'</div>';
  }).join('');
  M.done = 0; M.sel = null;
  $('#mCount').textContent = '0';
  $('#mDoneN').textContent = '0';
  $('#mTrack').style.width = '0';
  $('#mWin').classList.remove('on');
  bindCards();
}
function mUpdateCount(zone){
  var cards = CARDS.filter(function(c){ return c.k===zone.dataset.k; }).length;
  zone.querySelector('.zc').textContent = zone.querySelectorAll('.chip').length + '/' + cards;
}
function mPlace(card, zone){
  if(!card || card.classList.contains('gone')) return;
  if(card.dataset.k === zone.dataset.k){
    var list = zone.querySelector('.zlist');
    var chip = document.createElement('div');
    chip.className = 'chip';
    chip.innerHTML = '<span class="ck">✓</span><span>' + card.textContent + '</span>';
    list.appendChild(chip);
    mUpdateCount(zone);
    card.classList.remove('sel','ghosting');
    card.classList.add('gone');
    M.sel = null;
    M.done++;
    $('#mCount').textContent = String(M.done);
    $('#mDoneN').textContent = String(M.done);
    $('#mTrack').style.width = (M.done / CARDS.length * 100) + '%';
    sfxOk();
    toast('归位正确 · ' + zone.querySelector('.zn').textContent, 'good');
    if(M.done === CARDS.length){
      $('#mWin').classList.add('on');
      sfxWin();
      toast('全部归位 —— 整体复苏', 'good');
    }
  } else {
    zone.classList.add('wrong');
    setTimeout(function(){ zone.classList.remove('wrong'); }, 420);
    sfxBad();
    toast('再想想：这条变化属于哪个要素？', 'bad');
  }
}
function bindCards(){
  $$('#mCards .dcard').forEach(function(card){
    var sx=0, sy=0, moved=false, host=null, active=false;
    card.addEventListener('pointerdown', function(e){
      active = true; moved = false; sx = e.clientX; sy = e.clientY;
      if(card.setPointerCapture){ try{ card.setPointerCapture(e.pointerId); }catch(err){} }
    });
    card.addEventListener('pointermove', function(e){
      if(!active) return;
      if(!moved && Math.abs(e.clientX-sx) + Math.abs(e.clientY-sy) < 7) return;
      if(!moved){
        moved = true;
        host = document.createElement('div');
        host.className = 'draghost';
        host.textContent = card.textContent;
        document.body.appendChild(host);
        card.classList.add('ghosting');
      }
      host.style.left = (e.clientX - host.offsetWidth/2) + 'px';
      host.style.top  = (e.clientY - host.offsetHeight/2) + 'px';
      var el = document.elementFromPoint(e.clientX, e.clientY);
      var z = el && el.closest ? el.closest('.zone') : null;
      $$('#mZones .zone').forEach(function(q){ q.classList.toggle('over', q === z); });
    });
    function endDrag(e){
      if(!active) return;
      active = false;
      if(host){ host.remove(); host = null; }
      card.classList.remove('ghosting');
      $$('#mZones .zone').forEach(function(q){ q.classList.remove('over'); });
      if(moved){
        var el = document.elementFromPoint(e.clientX, e.clientY);
        var z = el && el.closest ? el.closest('.zone') : null;
        if(z) mPlace(card, z);
      } else {
        var prev = $('#mCards .dcard.sel');
        if(prev && prev !== card) prev.classList.remove('sel');
        card.classList.toggle('sel');
        M.sel = card.classList.contains('sel') ? card : null;
        $$('#mZones .zone').forEach(function(q){ q.classList.toggle('sel', !!M.sel); });
      }
    }
    card.addEventListener('pointerup', endDrag);
    card.addEventListener('pointercancel', endDrag);
    card.addEventListener('keydown', function(e){
      if(e.key === 'Enter' || e.key === ' '){
        e.preventDefault();
        $$('#mCards .dcard.sel').forEach(function(x){ if(x!==card) x.classList.remove('sel'); });
        card.classList.toggle('sel');
        M.sel = card.classList.contains('sel') ? card : null;
        $$('#mZones .zone').forEach(function(q){ q.classList.toggle('sel', !!M.sel); });
      }
    });
  });
  $$('#mZones .zone').forEach(function(z){
    z.addEventListener('click', function(){
      if(!M.sel){ toast('先点一张变化卡片，或直接拖过来', ''); return; }
      mPlace(M.sel, z);
      $$('#mZones .zone').forEach(function(q){ q.classList.remove('sel'); });
    });
    z.addEventListener('keydown', function(e){
      if(e.key === 'Enter' || e.key === ' '){
        e.preventDefault();
        if(!M.sel){ toast('先点一张变化卡片', ''); return; }
        mPlace(M.sel, z);
        $$('#mZones .zone').forEach(function(q){ q.classList.remove('sel'); });
      }
    });
  });
}
function initMatch(){
  M.inited = true;
  if(!M.key){ $('#mKey').textContent = '？'; }
  mRender();
}
$('#mReset').addEventListener('click', function(){ mRender(); toast('卡片已重新打乱', ''); });
$('#mSound').addEventListener('click', function(){
  muted = !muted;
  this.textContent = muted ? '音效：关' : '音效：开';
  if(!muted) sfxOk();
});
$('#mKeyBtn').addEventListener('click', function(){
  M.key = true;
  $('#mKey').textContent = IC.keyAnswer || '—';
  this.textContent = '已显示';
  sfxOk();
});
/* 遥控器 / 键盘：选中卡片后按 1 / 2 / 3 投到对应要素 */
document.addEventListener('keydown', function(e){
  if(!$('#view-match').classList.contains('on')) return;
  if(!M.sel) return;
  var idx = -1;
  if(e.key === '1') idx = 0;
  if(e.key === '2') idx = 1;
  if(e.key === '3') idx = 2;
  if(idx >= 0){
    e.preventDefault();
    mPlace(M.sel, $$('#mZones .zone')[idx]);
    $$('#mZones .zone').forEach(function(q){ q.classList.remove('sel'); });
  }
});

/* ---------- 玻璃自评 ---------- */
var QROWS = IC.rows || [], OPTS = IC.opts || ['不清楚','知道但不熟悉','基本掌握'];
var F = { inited:false, picks:{} };
function fUpdate(){
  var n = Object.keys(F.picks).length;
  $('#fbDone').textContent = String(n);
  $('#fbTrack').style.width = (n / QROWS.length * 100) + '%';
  $$('#fbRows .fb-opt').forEach(function(b){
    b.classList.toggle('on', F.picks[b.dataset.q] === b.dataset.l);
  });
}
function initFeedback(){
  F.inited = true;
  $('#fbRows').innerHTML = QROWS.map(function(q,i){
    return '<div class="fb-row"><div class="q"><b>'+(i+1)+'.</b>'+q+'</div>'+
      OPTS.map(function(o,j){
        return '<button type="button" class="fb-opt lv'+j+'" data-q="'+i+'" data-l="'+j+'">'+o+'</button>';
      }).join('')+'</div>';
  }).join('');
  fUpdate();
}
$('#fbRows').addEventListener('click', function(e){
  var b = e.target.closest('.fb-opt'); if(!b) return;
  var q = b.dataset.q, l = b.dataset.l;
  if(F.picks[q] === l){ delete F.picks[q]; }
  else { F.picks[q] = l; sfxOk(); }
  fUpdate();
});
$('#fbReset').addEventListener('click', function(){
  F.picks = {}; fUpdate(); toast('自评已清空', '');
});
