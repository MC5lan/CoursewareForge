/* courseware-forge :: 放映运行时
   讲台目标：三键遥控器 / 翻页笔 / 鼠标 / 触摸 都能全程操作，不依赖任何键盘组合键。 */
(function () {
  "use strict";

  var body = document.body;
  var W = parseInt(body.getAttribute("data-cw"), 10) || 1280;
  var H = parseInt(body.getAttribute("data-ch"), 10) || 720;

  var stage = document.getElementById("stage");
  var slides = [].slice.call(document.querySelectorAll(".slide"));
  var N = slides.length;
  var cur = 0;
  var blankOn = false;

  // ---------- 工具 ----------

  function make(tag, cls, html) {
    var d = document.createElement(tag);
    if (cls) d.className = cls;
    if (html) d.innerHTML = html;
    return d;
  }

  function svg(d) {
    return '<svg viewBox="0 0 24 24" aria-hidden="true">' + d + "</svg>";
  }

  var ICON = {
    prev: svg('<path d="M14.5 5.5 8 12l6.5 6.5"/>'),
    next: svg('<path d="M9.5 5.5 16 12l-6.5 6.5"/>'),
    toc: svg('<path d="M4 6h2M9 6h11M4 12h2M9 12h11M4 18h2M9 18h11"/>'),
    blank: svg('<path d="M3.5 4.5 20.5 19.5"/><path d="M10.6 6.4A9.6 9.6 0 0 1 12 6.3c5 0 8.6 4 9 5.7a11 11 0 0 1-2.1 3.1M6.7 8.3C4.7 9.5 3.4 11.2 3 12c.4 1.7 4 5.7 9 5.7 1.3 0 2.5-.3 3.6-.8"/>'),
    fs: svg('<path d="M4 9V5.6A1.6 1.6 0 0 1 5.6 4H9M15 4h3.4A1.6 1.6 0 0 1 20 5.6V9M20 15v3.4a1.6 1.6 0 0 1-1.6 1.6H15M9 20H5.6A1.6 1.6 0 0 1 4 18.4V15"/>'),
    fsExit: svg('<path d="M9 4v3.4A1.6 1.6 0 0 1 7.4 9H4M20 9h-3.4A1.6 1.6 0 0 1 15 7.4V4M15 20v-3.4a1.6 1.6 0 0 1 1.6-1.6H20M4 15h3.4A1.6 1.6 0 0 1 9 16.6V20"/>')
  };

  // ---------- 控制条 ----------

  var hud = make("div");
  hud.id = "hud";
  hud.innerHTML =
    '<div class="hud-grp">' +
      '<button data-act="prev" title="上一页（← / PageUp）">' + ICON.prev + "</button>" +
      '<span id="num" title="目录（O）">1 / ' + N + "</span>" +
      '<span id="stp" title="本页第几步（空格继续 · A 全部显示）"></span>' +
      '<button data-act="next" title="下一页（→ / PageDown）">' + ICON.next + "</button>" +
    "</div>" +
    '<div id="bar" title="点击跳页"><u><i></i></u></div>' +
    '<div class="hud-grp">' +
      '<button data-act="toc" title="目录（O）">' + ICON.toc + "</button>" +
      '<button data-act="blank" title="黑屏（B），讲题时用">' + ICON.blank + "</button>" +
      '<button data-act="fs" title="全屏（F）">' + ICON.fs + "</button>" +
    "</div>";
  body.appendChild(hud);

  var numEl = hud.querySelector("#num");
  var barFill = hud.querySelector("#bar > u > i");
  var barEl = hud.querySelector("#bar");
  var fsBtn = hud.querySelector('[data-act="fs"]');

  var blankEl = make("div");
  blankEl.id = "blank";
  body.appendChild(blankEl);

  var zoomEl = make("div", "", "<img alt=\"\">");
  zoomEl.id = "zoom";
  body.appendChild(zoomEl);

  var tocEl = make("div");
  tocEl.id = "toc";
  tocEl.innerHTML = '<h4>目 录 · 共 ' + N + " 页</h4><ol></ol>";
  body.appendChild(tocEl);

  var tipEl = make("div");
  tipEl.id = "tip";
  body.appendChild(tipEl);

  // ---------- 缩放适配 ----------

  function fit() {
    var s = Math.min(window.innerWidth / W, window.innerHeight / H);
    stage.style.width = W + "px";
    stage.style.height = H + "px";
    stage.style.transform = "translate(-50%,-50%) scale(" + s + ")";
  }

  // ---------- 翻页 ----------

  function updateHud() {
    if (barFill) barFill.style.width = ((cur + 1) / N * 100) + "%";
    if (numEl) numEl.textContent = (cur + 1) + " / " + N;
    var items = tocEl.querySelectorAll("li");
    for (var i = 0; i < items.length; i++) {
      items[i].classList.toggle("cur", i === cur);
    }
  }

  function resetReveal(slide) {
    if (!slide) return;
    slide.querySelectorAll("[data-reveal]").forEach(function (el) {
      el.classList.remove("reveal-shown");
      el.classList.add("reveal-hidden");
    });
  }

  // ---------- 页内出场顺序（PPT 动画） ----------
  //
  // 源课件里一页常被拆成若干「步」：点一下出标题，再点出第一段材料，
  // 再点出图，再点出结论。少了这一层，老师讲课时就只剩「一张静态图」，
  // 所有答案提前暴露，这页也就没得讲了。
  //
  // 数据侧：每个元素带 data-when（第几步，0 表示随页显示）、data-fx、data-dur。
  // 隐藏一律用 opacity，不能改 display —— 缩字逻辑要量 offsetHeight。

  var step = 0;
  var steps = 0;
  var stepHinted = false;
  var animEls = [];
  var stepEl = hud.querySelector("#stp");

  function enterSlide(slide) {
    animEls = [].slice.call(slide.querySelectorAll("[data-when]"));
    steps = parseInt(slide.getAttribute("data-steps"), 10) || 0;
    step = 0;
    for (var i = 0; i < animEls.length; i++) {
      var el = animEls[i];
      var w = parseInt(el.getAttribute("data-when"), 10) || 0;
      el.style.transition = "none";
      el.classList.remove("anim-in", "shown");
      if (w > 0) el.classList.add("pre");
      else { el.classList.remove("pre"); el.classList.add("shown"); }
    }
    paintStep();
    // 整页元素全都带出场动画时，进入就是一屏空白——封面页最常见。
    // 自动放第一步，既不会白屏，后面的步骤仍留给老师掌控。
    if (steps > 0 && !slide.querySelectorAll(".blk:not([data-when])").length) {
      step = 1;
      paintStep();
    }
    // 整场只提示一次：老师第一次遇到分步页，不该以为课件坏了
    if (!stepHinted && steps > 0) {
      stepHinted = true;
      flash("本页分 " + steps + " 步显示 · 按 → 继续 · 按 A 一次全出");
    }
  }

  function reveal(el) {
    var dur = parseInt(el.getAttribute("data-dur"), 10) || 300;
    var dly = parseInt(el.getAttribute("data-delay"), 10) || 0;
    var ease = "cubic-bezier(.22,.68,.28,1)";
    el.style.transition = "none";
    void el.offsetWidth;               // 锁住 opacity:0 的起始态，否则直接跳到终值
    el.style.transition =
      "opacity " + dur + "ms " + ease + " " + dly + "ms," +
      "transform " + dur + "ms " + ease + " " + dly + "ms";
    el.classList.remove("pre");
    el.classList.add("shown", "anim-in");
  }

  function hide(el) {
    el.style.transition = "none";
    el.classList.remove("anim-in", "shown");
    el.classList.add("pre");
  }

  // 按当前 step 把整页状态对齐（前进只点亮新增的，后退立即收起）
  function paintStep() {
    for (var i = 0; i < animEls.length; i++) {
      var el = animEls[i];
      var w = parseInt(el.getAttribute("data-when"), 10) || 0;
      if (w <= step) {
        if (!el.classList.contains("shown")) reveal(el);
      } else if (!el.classList.contains("pre")) {
        hide(el);
      }
    }
    if (stepEl) {
      stepEl.textContent = steps ? step + "/" + steps : "";
      stepEl.classList.toggle("on", steps > 0);
    }
    body.classList.toggle("has-step", steps > 0 && step < steps);
  }

  function stepForward() {
    if (step >= steps) return false;
    step += 1;
    paintStep();
    return true;
  }

  function stepBack() {
    if (step <= 0) return false;
    step -= 1;
    paintStep();
    return true;
  }

  function showAll() {
    if (!steps) return;
    step = steps;
    paintStep();
    for (var i = 0; i < animEls.length; i++) {
      var el = animEls[i];
      el.style.transition = "none";
      el.classList.remove("pre");
      el.classList.add("shown");
    }
  }

  function pauseMedia(slide) {
    if (!slide) return;
    slide.querySelectorAll("video,audio").forEach(function (v) {
      try { v.pause(); } catch (e) {}
    });
  }

  // all=true：进入这一页时直接把所有出场动画播完（从后一页退回时用，
  // 否则退回去看到的是一张空白页，老师得再点十次才能回到刚才的画面）
  function show(n, all) {
    if (!N) return;
    n = Math.max(0, Math.min(N - 1, n));
    if (n === cur && slides[n].classList.contains("on")) return;
    if (slides[cur]) {
      slides[cur].classList.remove("on");
      resetReveal(slides[cur]);
      pauseMedia(slides[cur]);
    }
    cur = n;
    slides[cur].classList.add("on");
    enterSlide(slides[cur]);
    if (all) showAll();
    updateHud();
    try { history.replaceState(null, "", "#/" + (cur + 1)); } catch (e) {}
  }

  function next() {
    if (blankOn) { setBlank(false); return; }
    if (stepForward()) return;          // 本页还有没出场的，先出完
    if (cur < N - 1) show(cur + 1);
  }
  function prev() {
    if (blankOn) { setBlank(false); return; }
    if (stepBack()) return;
    if (cur > 0) show(cur - 1, true);
  }

  function flash(msg) {
    tipEl.textContent = msg;
    tipEl.classList.add("show");
    clearTimeout(flash._t);
    flash._t = setTimeout(function () { tipEl.classList.remove("show"); }, 1100);
  }

  // ---------- 黑屏 ----------

  function setBlank(on) {
    blankOn = !!on;
    blankEl.classList.toggle("on", blankOn);
    wake();
  }

  // ---------- 全屏 ----------

  function fullscreenEl() {
    return document.fullscreenElement || document.webkitFullscreenElement ||
           document.msFullscreenElement || null;
  }

  function syncFsBtn() {
    var on = !!fullscreenEl();
    fsBtn.innerHTML = on ? ICON.fsExit : ICON.fs;
    fsBtn.title = on ? "退出全屏（F / Esc）" : "全屏（F）";
  }

  function toggleFullscreen() {
    var de = document.documentElement;
    if (!fullscreenEl()) {
      var req = de.requestFullscreen || de.webkitRequestFullscreen || de.msRequestFullscreen;
      if (!req) { flash("此浏览器不支持全屏，请按 F11"); return; }
      try {
        var p = req.call(de);
        if (p && p.catch) {
          p.catch(function () { flash("全屏被拦截：请按 F11 或在新窗口打开"); });
        }
      } catch (e) {
        flash("全屏被拦截：请按 F11");
      }
    } else {
      var ex = document.exitFullscreen || document.webkitExitFullscreen || document.msExitFullscreen;
      if (ex) ex.call(document);
    }
  }

  document.addEventListener("fullscreenchange", syncFsBtn);
  document.addEventListener("webkitfullscreenchange", syncFsBtn);

  // ---------- 目录 ----------

  var tocBuilt = false;

  function buildToc() {
    if (tocBuilt) return;
    tocBuilt = true;
    var ol = tocEl.querySelector("ol");
    slides.forEach(function (s, i) {
      var t = s.getAttribute("data-title") || "";
      var li = make("li");
      li.innerHTML = "<b>" + (i + 1) + "</b><span></span>";
      li.querySelector("span").textContent = t || "（无标题）";
      li.addEventListener("click", function () {
        setToc(false);
        show(i);
      });
      ol.appendChild(li);
    });
  }

  function setToc(on) {
    buildToc();
    tocEl.classList.toggle("on", !!on);
    wake();
  }

  // ---------- 控制条自动隐藏 ----------

  var idleTimer = null;
  var nearBottom = false;

  function wake() {
    body.classList.remove("idle");
    clearTimeout(idleTimer);
    idleTimer = setTimeout(function () { body.classList.add("idle"); }, 4000);
  }

  // 平时让控制条彻底让位：只有鼠标移到底部一条窄带里才出现。
  // 课件是满屏的，控制条常驻会压住页脚文字（很多页的页脚正好在那里）。
  function onMove(e) {
    var bottom = e.clientY > (window.innerHeight || 720) * 0.86;
    if (bottom) {
      nearBottom = true;
      wake();
    } else if (nearBottom) {
      nearBottom = false;
      body.classList.add("idle");
      clearTimeout(idleTimer);
    }
  }

  window.addEventListener("mousemove", onMove, { passive: true });
  window.addEventListener("pointerdown", function (e) {
    if (e.clientY > (window.innerHeight || 720) * 0.86) wake();
  }, { passive: true });

  // ---------- 控制条事件 ----------

  hud.addEventListener("click", function (e) {
    var btn = e.target.closest("[data-act]");
    e.stopPropagation();
    if (!btn) {
      if (e.target.closest("#num")) setToc(true);
      return;
    }
    var act = btn.getAttribute("data-act");
    if (act === "prev") prev();
    else if (act === "next") next();
    else if (act === "toc") setToc(!tocEl.classList.contains("on"));
    else if (act === "blank") setBlank(!blankOn);
    else if (act === "fs") toggleFullscreen();
    btn.blur();
  }, true);

  barEl.addEventListener("click", function (e) {
    var r = barEl.getBoundingClientRect();
    var p = (e.clientX - r.left) / r.width;
    show(Math.round(p * (N - 1)));
    e.stopPropagation();
  }, true);

  blankEl.addEventListener("click", function () { setBlank(false); });
  zoomEl.addEventListener("click", function () { zoomEl.classList.remove("on"); });
  tocEl.addEventListener("click", function (e) {
    if (e.target === tocEl) setToc(false);
  }, true);

  // ---------- 键盘 / 翻页笔 ----------
  // 三种信号同时兜底：e.key（现代浏览器）、e.code（布局无关）、
  // e.keyCode（老式 USB 接收器，key 常常报 Unidentified）。

  var KEYMAP = Object.create(null);
  function bind(list, act) {
    for (var i = 0; i < list.length; i++) KEYMAP[list[i]] = act;
  }
  bind(["ArrowRight", "ArrowDown", "PageDown", "Next", " ", "Spacebar",
        "Enter", "n", "N"], "next");
  bind(["ArrowLeft", "ArrowUp", "PageUp", "Prior", "Backspace", "p", "P"], "prev");
  bind(["Home"], "first");
  bind(["End"], "last");
  bind(["f", "F"], "fs");
  bind(["b", "B"], "blank");
  bind(["o", "O", "m", "M"], "toc");
  bind(["Escape", "Esc"], "esc");
  bind(["?"], "help");
  bind(["h", "H"], "hud");
  bind(["a", "A"], "all");

  var CODEMAP = {
    33: "prev", 34: "next", 37: "prev", 38: "prev", 39: "next", 40: "next",
    32: "next", 13: "next", 8: "prev", 36: "first", 35: "last",
    70: "fs", 66: "blank", 79: "toc", 77: "toc", 27: "esc", 191: "help",
    78: "next", 80: "prev", 65: "all"
  };

  function resolve(e) {
    var k = e.key;
    var act = k ? KEYMAP[k] : null;
    if (!act && e.code) act = KEYMAP[e.code];
    if (!act) act = CODEMAP[e.keyCode || e.which || 0];
    return act || null;
  }

  document.addEventListener("keydown", function (e) {
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    if (e.isComposing) return;
    var act = resolve(e);
    if (!act) return;

    e.preventDefault();
    // 焦点若落在按钮/视频上，空格与回车会被它们吞掉，先移走
    var ae = document.activeElement;
    if (ae && (ae.tagName === "BUTTON" || ae.tagName === "VIDEO" || ae.tagName === "AUDIO")) {
      ae.blur();
    }
    if (act !== "esc" && e.repeat) return;

    if (act === "next") { wake(); next(); }
    else if (act === "prev") { wake(); prev(); }
    else if (act === "first") show(0);
    else if (act === "last") show(N - 1);
    else if (act === "fs") toggleFullscreen();
    else if (act === "blank") setBlank(!blankOn);
    else if (act === "toc") setToc(!tocEl.classList.contains("on"));
    else if (act === "esc") {
      if (zoomEl.classList.contains("on")) zoomEl.classList.remove("on");
      else if (tocEl.classList.contains("on")) setToc(false);
      else if (blankOn) setBlank(false);
    } else if (act === "help") {
      flash("→ 下一步 · ← 上一步 · A 全部显示 · F 全屏 · B 黑屏 · O 目录");
    } else if (act === "all") {
      showAll();
    } else if (act === "hud") {
      if (body.classList.contains("idle")) wake();
      else { body.classList.add("idle"); clearTimeout(idleTimer); }
    }
  });

  // ---------- 鼠标 / 触摸 ----------

  document.addEventListener("click", function (e) {
    if (e.target.closest("#hud,#toc,#zoom,#blank")) return;

    // 视频控件永远第一优先：老师点它就是要放片，不能被「继续」抢走
    if (e.target.closest("video,.vplay,.vbar")) return;

    // 本页还有没出场的元素时，点击优先推进剧情。
    // 否则满版插图页（图片块带 data-nogo 用于放大）会把每一次「继续」都吃掉，
    // 老师狂点也不出内容。讲完这页再点图片，放大才生效。
    if (steps && step < steps) {
      e.stopPropagation();
      if (e.clientX / window.innerWidth < 0.22) prev();
      else next();
      return;
    }

    var rv = e.target.closest("[data-reveal]");
    if (rv) {
      rv.classList.remove("reveal-hidden");
      rv.classList.add("reveal-shown");
      return;
    }
    if (e.target.closest("[data-nogo]")) return;

    if (e.clientX / window.innerWidth < 0.22) prev();
    else next();
  }, true);

  var tx = 0, ty = 0;
  document.addEventListener("touchstart", function (e) {
    tx = e.touches[0].clientX; ty = e.touches[0].clientY;
  }, { passive: true });
  document.addEventListener("touchend", function (e) {
    if (e.target.closest("#hud,#toc,#zoom,#blank,[data-nogo]")) return;
    var dx = e.changedTouches[0].clientX - tx;
    var dy = e.changedTouches[0].clientY - ty;
    if (Math.abs(dx) > 48 && Math.abs(dx) > Math.abs(dy)) {
      dx < 0 ? next() : prev();
    }
  }, { passive: true });

  // 鼠标侧键：不少翻页笔模拟的是浏览器前进/后退键
  document.addEventListener("mouseup", function (e) {
    if (e.target.closest("#hud,#toc,#zoom,#blank")) return;
    if (e.button === 3) { e.preventDefault(); prev(); }
    else if (e.button === 4) { e.preventDefault(); next(); }
  });

  // 滚轮翻页（节流）
  var lock = 0;
  document.addEventListener("wheel", function (e) {
    if (tocEl.classList.contains("on")) return;
    var now = Date.now();
    if (now - lock < 460) return;
    if (Math.abs(e.deltaY) < 14) return;
    lock = now;
    e.deltaY > 0 ? next() : prev();
  }, { passive: true });

  // ---------- 视频大播放键 ----------

  function setupVideos() {
    document.querySelectorAll(".blk.mbox").forEach(function (box) {
      var v = box.querySelector("video");
      if (!v || box.querySelector(".vplay")) return;

      var btn = make("button", "vplay");
      btn.type = "button";
      btn.setAttribute("data-nogo", "");
      btn.setAttribute("aria-label", "播放");
      btn.innerHTML = '<svg viewBox="0 0 24 24"><path d="M8 5.4v13.2L19 12z"/></svg>';
      btn.addEventListener("click", function (e) {
        e.stopPropagation();
        var p = v.play();
        if (p && p.catch) p.catch(function () {});
      });
      box.appendChild(btn);

      // 点画面任意处 = 播放/暂停（不依赖原生控件）
      v.addEventListener("click", function (e) {
        e.stopPropagation();
        if (v.paused) { var p = v.play(); if (p && p.catch) p.catch(function () {}); }
        else v.pause();
      });

      // 底部细化进度条：鼠标靠近时出现，点击可跳转
      var bar = box.querySelector(".vbar");
      var fill = bar ? bar.querySelector("i") : null;
      if (bar && fill) {
        bar.addEventListener("click", function (e) {
          e.stopPropagation();
          var r = bar.getBoundingClientRect();
          if (v.duration) v.currentTime = v.duration * Math.max(0, Math.min(1, (e.clientX - r.left) / r.width));
        });
        v.addEventListener("timeupdate", function () {
          if (v.duration) fill.style.width = (v.currentTime / v.duration * 100).toFixed(2) + "%";
        });
        box.addEventListener("mousemove", function () { box.classList.add("hover"); });
        box.addEventListener("mouseleave", function () {
          if (!v.paused) box.classList.remove("hover");
        });
      }

      v.addEventListener("play", function () { btn.classList.add("hide"); });
      v.addEventListener("pause", function () { btn.classList.remove("hide"); });
      v.addEventListener("ended", function () {
        btn.classList.remove("hide");
        if (fill) fill.style.width = "0%";
      });
    });
  }

  // ---------- 图片放大 ----------

  function enableZoom() {
    slides.forEach(function (s) {
      s.querySelectorAll(".blk.vector").forEach(function (b) {
        var w = parseFloat(b.style.width) || 0;
        if (w < W * 0.18) return;
        var img = b.querySelector("img");
        if (!img) return;
        b.classList.add("zoomable");
        b.setAttribute("data-nogo", "");
        b.addEventListener("click", function (ev) {
          ev.stopPropagation();
          zoomEl.querySelector("img").src = img.src;
          zoomEl.classList.add("on");
        });
      });
    });
  }

  // ---------- 文本溢出自适应 ----------
  // 浏览器与 PowerPoint / 希沃的字体度量不同，同一段文字可能多折一行。
  // 先按高度差估算需要的缩放比例直接跳过去，再小幅迭代校正；
  // 缩到 0.66 仍放不下就放开裁剪（.of），宁可溢出也不吞字。

  function fitEl(el) {
    var inner = el.firstElementChild;
    if (!inner) return;
    var box = el.clientHeight;
    if (!box) return;
    el.classList.remove("of");
    el.style.setProperty("--ts", "1");
    var over = inner.offsetHeight - box;
    if (over <= 1.5) return;

    // 轻微溢出（<10%）不缩字，直接放开裁剪。
    // 原课件里很多文本框本来就是刚好贴边的，缩字会让字号和换行都跟原版不一致，
    // 反而更难看。只有真的装不下才逐级缩小。
    if (over / box < 0.10) {
      el.classList.add("of");
      return;
    }

    var ts = Math.max(0.72, Math.min(1, box / inner.offsetHeight - 0.004));
    for (var i = 0; i < 12; i++) {
      el.style.setProperty("--ts", ts.toFixed(3));
      if (inner.offsetHeight <= box + 1.5) return;
      if (ts <= 0.721) break;
      ts = Math.max(0.72, ts - 0.016);
    }
    el.classList.add("of");
  }

  function fitAll() {
    var els = document.querySelectorAll(".txt, .txt-in");
    if (!els.length) return;
    // 测量期间所有页必须可见，否则 display:none 的元素量不到尺寸
    var wasOn = cur;
    slides.forEach(function (s) { s.classList.add("on"); });
    els.forEach(fitEl);
    slides.forEach(function (s, i) { if (i !== wasOn) s.classList.remove("on"); });
  }

  window.addEventListener("resize", fit);
  window.addEventListener("hashchange", function () {
    var m = location.hash.match(/#\/(\d+)/);
    if (m) show(parseInt(m[1], 10) - 1);
  });

  // ---------- 初始化 ----------

  fit();
  enableZoom();
  setupVideos();

  var m0 = location.hash.match(/#\/(\d+)/);
  var start = m0 ? parseInt(m0[1], 10) - 1 : 0;
  slides.forEach(function (s) { s.classList.remove("on"); });
  cur = Math.max(0, Math.min(N - 1, start || 0));
  if (slides[cur]) slides[cur].classList.add("on");
  if (slides[cur]) enterSlide(slides[cur]);
  updateHud();
  syncFsBtn();
  // 默认收起控制条：课件是满屏的，常驻会压住页脚和底部卡片。
  // 鼠标移到底部窄带、或按 H 键时才出现。
  body.classList.add("idle");

  if (document.fonts && document.fonts.ready) {
    document.fonts.ready.then(fitAll);
  }
  requestAnimationFrame(fitAll);
  setTimeout(fitAll, 120);
  window.addEventListener("beforeprint", fitAll);

  // 窗口失去焦点再回来时，补一次测量（字体可能刚加载完）
  window.addEventListener("focus", function () {
    try { window.focus(); } catch (e) {}
  });

  // ---------- 对外接口 ----------

  window.Deck = {
    go: function (n) { show(n - 1); },
    next: next,
    prev: prev,
    total: function () { return N; },
    blank: setBlank,
    toc: setToc,
    fullscreen: toggleFullscreen
  };
})();
