/* 微积分计算器 · 前端逻辑（WebView / 浏览器通用）
 * 依赖 calc.js 暴露的 window.CALC（接口见 SPEC.md）。
 */
(function () {
  "use strict";

  var $ = function (id) { return document.getElementById(id); };
  var exprInput, varInput, pointInput, aInput, bInput, limInput,
      taylorPointInput, orderSelect, dirSelect, resultEl, plotEl, plotNoteEl,
      helpOverlay, helpBody, exprEcho;

  var VERSION = "v1.1";
  var state = { expr: "", v: "x", lastOp: null, lastText: "" };

  /* ---------------- 配色（auto / light / dark） ---------------- */

  var THEME_KEY = "theme";
  var THEMES = ["auto", "light", "dark"];
  var THEME_TEXT = { auto: "自动", light: "浅色", dark: "深色" };
  var themeMode = "auto";
  var mediaDark = window.matchMedia ? window.matchMedia("(prefers-color-scheme: dark)") : null;

  function readTheme() {
    try {
      var t = localStorage.getItem(THEME_KEY);
      return THEMES.indexOf(t) >= 0 ? t : "auto";
    } catch (e) {
      return "auto";
    }
  }

  var hostDark = /[?&]hostDark=1/.test(location.search);
  var systemDark = hostDark || !!(mediaDark && mediaDark.matches);

  function paintTheme(mode) {
    themeMode = mode;
    var dark = mode === "dark" || (mode === "auto" && systemDark);
    document.documentElement.setAttribute("data-theme", dark ? "dark" : "light");
    var btn = $("themeBtn");
    if (btn) {
      btn.textContent = THEME_TEXT[mode];
      btn.setAttribute("aria-label", "配色：" + THEME_TEXT[mode] + "，点击切换");
      btn.setAttribute("title", "配色：" + THEME_TEXT[mode]);
    }
  }

  function redrawPlot() {
    if (plotEl && !plotEl.hidden) drawPlot();
  }

  function cycleTheme() {
    var next = THEMES[(THEMES.indexOf(readTheme()) + 1) % THEMES.length];
    try { localStorage.setItem(THEME_KEY, next); } catch (e) { /* 忽略 */ }
    paintTheme(next);
    redrawPlot();
  }

  function initTheme() {
    paintTheme(readTheme());
    var btn = $("themeBtn");
    if (btn) btn.addEventListener("click", cycleTheme);
    if (mediaDark && mediaDark.addEventListener) {
      mediaDark.addEventListener("change", function () {
        if (themeMode === "auto") redrawPlot();
      });
    }
  }

  initTheme();

  // 原生层（WebView 宿主）把系统的深浅色状态传进来，auto 模式据此切换
  window.App = window.App || {};
  window.App.setSystemDark = function (dark) {
    systemDark = !!dark;
    if (themeMode === "auto") {
      paintTheme("auto");
      redrawPlot();
    }
  };

  /* ---------------- 工具 ---------------- */

  function esc(s) {
    return String(s).replace(/[&<>"']/g, function (c) {
      return ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c];
    });
  }

  // 从 :root 读主题色，canvas 不能直接用 var()
  function cssVar(name, fallback) {
    var v = getComputedStyle(document.documentElement).getPropertyValue(name);
    v = v ? v.trim() : "";
    return v || fallback;
  }

  // 把 pretty 文本里的 ^n / ^{...} 转成上标，便于阅读
  function mathHTML(text) {
    var s = esc(text);
    s = s.replace(/\^\{([^}]*)\}/g, "<sup>$1</sup>");
    s = s.replace(/\^([0-9a-zA-Z\u0370-\u03ff]+)/g, "<sup>$1</sup>");
    return s;
  }

  function setExpr(text) {
    state.expr = text;
    exprInput.value = text;
    if (exprEcho) {
      var brief = text.length > 26 ? text.slice(0, 26) + "…" : text;
      exprEcho.textContent = brief ? "f(" + state.v + ") = " + brief : "";
    }
  }

  function readExpr() {
    var text = (exprInput.value || "").trim();
    if (!text) throw new CALC.CalcError("先把表达式写上，比如 x^3 - 3x + 1。");
    state.expr = text;
    return text;
  }

  function pointText(el, fallback) {
    var t = (el && el.value || "").trim();
    return t || fallback;
  }

  function fmtNum(v) {
    if (typeof v !== "number" || !isFinite(v)) return String(v);
    if (Math.abs(v) < 1e-12) return "0";
    var s = Math.abs(v) >= 1e6 || Math.abs(v) < 1e-4 ? v.toExponential(6) : String(Math.round(v * 1e9) / 1e9);
    return s;
  }

  /* ---------------- 结果渲染 ---------------- */

  function resetResult() {
    resultEl.innerHTML = "";
    plotEl.hidden = true;
    plotNoteEl.hidden = true;
  }

  function addTitle(t) {
    var el = document.createElement("div");
    el.className = "r-title";
    el.innerHTML = esc(t);
    resultEl.appendChild(el);
  }

  function addSub(t) {
    var el = document.createElement("div");
    el.className = "r-sub";
    el.innerHTML = esc(t);
    resultEl.appendChild(el);
  }

  function addMath(text, big) {
    var el = document.createElement("div");
    el.className = "math" + (big ? " big" : "");
    el.innerHTML = mathHTML(text);
    resultEl.appendChild(el);
    return el;
  }

  function addKV(k, v) {
    var row = document.createElement("div");
    row.className = "kv";
    row.innerHTML = '<span class="k">' + esc(k) + '</span><span class="v">' + mathHTML(v) + "</span>";
    resultEl.appendChild(row);
  }

  function addNote(t, warn) {
    var el = document.createElement("div");
    el.className = "note" + (warn ? " warn" : "");
    el.innerHTML = t;
    resultEl.appendChild(el);
  }

  function showError(msg) {
    resetResult();
    addTitle("这个运算暂时算不了");
    addNote(esc(msg), true);
    addNote("检查一下表达式写法（括号配平、函数名别拼错），改完再点一次按钮。");
  }

  // 记录可复制的纯文本
  function recordPlain(lines) {
    state.lastText = lines.filter(Boolean).join("\n");
  }

  /* ---------------- 运算 ---------------- */

  function ensureCalc() {
    if (!window.CALC || typeof CALC.parse !== "function") {
      throw new Error("计算内核没有加载（calc.js），请重新打开软件。");
    }
  }

  function niceError(err) {
    if (err && (err.name === "CalcError" ||
        (window.CALC && CALC.CalcError && err instanceof CALC.CalcError))) return err.message;
    if (err instanceof Error && err.message) return err.message;
    return String(err);
  }

  function runOp(op) {
    ensureCalc();
    state.lastOp = op;
    try {
      var text = readExpr();
      var v = state.v;
      var e = CALC.parse(text, v);

      if (op === "d1" || op === "d2" || op === "d3") {
        var order = op === "d1" ? 1 : op === "d2" ? 2 : 3;
        var d = CALC.derivative(e, v, order);
        resetResult();
        addTitle(order + " 阶导数");
        addSub("d" + (order === 1 ? "" : "^" + order) + "/d" + v + (order === 1 ? "" : "^" + order) + " · 对 " + v + " 求导");
        addMath(CALC.pretty(d), true);
        addNote("求导是按公式逐项来的，结果是精确表达式（能约分就约分）。");
        recordPlain([order + " 阶导数", CALC.pretty(d)]);
        plot([{ e: e, dash: false, color: "--plot-main" }, { e: d, dash: true, color: "--plot-accent" }],
             "虚线是导函数 " + CALC.pretty(d));
        setStatus("已计算：" + order + " 阶导数");
        return;
      }

      if (op === "dval") {
        var pt = pointText(pointInput, "0");
        var ptExpr = CALC.parse(pt, v);
        var pv = CALC.evaluate(ptExpr, {});
        var d1 = CALC.derivative(e, v, 1);
        var val = evaluateAt(d1, v, pv);
        var exactV = null;
        var exactIsNum = false;
        try {
          var rEx = CALC.evaluate_exact(d1, (function () { var o = {}; o[v] = ptExpr; return o; })());
          if (rEx && rEx.ok) {
            exactV = CALC.pretty(rEx.expr);
            exactIsNum = !!rEx.isNum;
          }
        } catch (ignored) { exactV = null; }
        resetResult();
        var ptTxt = CALC.pretty(ptExpr);
        addTitle("在 " + v + " = " + ptTxt + " 处的导数");
        addSub("先求导，再代入这个点");
        addMath(CALC.pretty(d1));
        if (exactV !== null) {
          addKV("f'(" + ptTxt + ") =", exactV);
          var needDec = !exactIsNum || exactV.indexOf("/") >= 0;
          if (needDec) addNote("小数形式约为 " + fmtNum(val) + "。");
        } else {
          addKV("f'(" + ptTxt + ") ≈", fmtNum(val));
        }
        addNote("导数值就是这个点的切线斜率，图像里金色切线就是它。");
        recordPlain(["f'(" + ptTxt + ") = " + (exactV !== null ? exactV : "≈ " + fmtNum(val)), CALC.pretty(d1)]);
        plot([{ e: e, color: "--plot-main" }, { e: d1, dash: true, color: "--plot-accent" }],
             "虚线是导函数，金色短线是 x₀ 处的切线", pv, val);
        setStatus("已计算：点导数");
        return;
      }

      if (op === "int") {
        var r = CALC.integrate(e, v);
        resetResult();
        addTitle("不定积分");
        addSub("对 " + v + " 积分 · 结果可以差一个常数");
        if (!r.ok) {
          addNote(esc(r.note || "这个积分目前做不出来。"), true);
          addNote("可以先化简再积分，或者改用定积分求数值。");
          setStatus("积分失败");
          return;
        }
        addMath(CALC.pretty(r.result) + " + C", true);
        if (r.method) addNote("方法：" + esc(methodText(r.method)) + "。");
        if (r.note) addNote(esc(r.note));
        recordPlain(["∫ " + CALC.pretty(e) + " d" + v + " = " + CALC.pretty(r.result) + " + C"]);
        plot([{ e: e, color: "--plot-main" }, { e: r.result, dash: true, color: "--plot-accent" }],
             "虚线是它的一个原函数");
        setStatus("已计算：不定积分");
        return;
      }

      if (op === "defint") {
        var a = pointText(aInput, "0"), b = pointText(bInput, "1");
        var df = CALC.definite(e, a, b, v);
        resetResult();
        addTitle("定积分");
        addSub("∫ 从 " + a + " 到 " + b + " · 对 " + v + " 积分");
        if (!df.ok) {
          addNote(esc(df.note || "这个定积分算不出来。"), true);
          setStatus("积分失败");
          return;
        }
        if (df.exact !== null && df.exact !== undefined) addKV("精确值 =", exprText(df.exact));
        if (df.numeric !== null && df.numeric !== undefined) addKV("数值 ≈", fmtNum(df.numeric));
        if (df.value_text) addMath(df.value_text, true);
        if (df.method) addNote("方法：" + esc(methodText(df.method)) + "。");
        if (df.note) addNote(esc(df.note));
        recordPlain(["∫[" + a + "," + b + "] " + CALC.pretty(e) + " d" + v,
                     df.value_text || (df.numeric != null ? fmtNum(df.numeric) : "")]);
        plotDefinite(e, a, b);
        setStatus("已计算：定积分");
        return;
      }

      if (op === "lim") {
        var lp = pointText(limInput, "0");
        var dirSel = dirSelect.value;
        var lm = CALC.limit(e, lp, dirSel, v);
        resetResult();
        addTitle("极限");
        addSub("lim (" + v + " → " + lp + (dirSel === "+" ? "⁺" : dirSel === "-" ? "⁻" : "") + ")");
        if (!lm.ok) {
          addNote(esc(lm.note || "这个极限算不出来。"), true);
          setStatus("极限失败");
          return;
        }
        if (lm.value_text) addMath(lm.value_text, true);
        else if (lm.numeric != null) addMath(fmtNum(lm.numeric), true);
        if (lm.method) addNote("方法：" + esc(methodText(lm.method)) + "。");
        if (lm.note) addNote(esc(lm.note));
        recordPlain(["lim " + v + "→" + lp + " " + CALC.pretty(e) + " = " + (lm.value_text || fmtNum(lm.numeric))]);
        plot([{ e: e, color: "--plot-main" }], "看看函数在这个点附近怎么走");
        setStatus("已计算：极限");
        return;
      }

      if (op === "taylor") {
        var tp = pointText(taylorPointInput, "0");
        var order2 = parseInt(orderSelect.value, 10) || 3;
        var ts = CALC.taylor(e, tp, order2, v);
        resetResult();
        addTitle("泰勒展开");
        addSub("在 " + v + " = " + tp + " 处展开到 " + order2 + " 阶");
        if (!ts.ok) {
          addNote(esc(ts.note || "这个展开做不出来。"), true);
          setStatus("展开失败");
          return;
        }
        addMath(CALC.pretty(ts.result), true);
        if (ts.text) addNote(esc(ts.text));
        recordPlain([CALC.pretty(ts.result)]);
        setStatus("已计算：泰勒展开");
        return;
      }

      if (op === "simplify" || op === "expand" || op === "factor") {
        var fn = op === "simplify" ? CALC.simplify : op === "expand" ? CALC.expand : CALC.factor;
        var out = fn(e);
        resetResult();
        addTitle(op === "simplify" ? "化简" : op === "expand" ? "展开" : "因式分解");
        addSub("原式：" + CALC.pretty(e));
        addMath(CALC.pretty(out), true);
        recordPlain([CALC.pretty(out)]);
        setStatus("已计算：" + (op === "simplify" ? "化简" : op === "expand" ? "展开" : "因式分解"));
        return;
      }

      if (op === "roots") {
        var rs = CALC.roots_numeric(e, -10, 10, v) || [];
        resetResult();
        addTitle("数值求根");
        addSub("在 [-10, 10] 里找 " + CALC.pretty(e) + " = 0 的解");
        if (!rs.length) {
          addNote("这个区间里没找到零点，可以把范围放大再试，或者先化简看看。");
        } else {
          var list = rs.map(function (x, i) { return "x" + ["₁", "₂", "₃", "₄", "₅", "₆", "₇", "₈"][i] + " ≈ " + fmtNum(x); }).join("\n");
          addMath(list, true);
          addNote("数值解保留 9 位有效数字，交给题目时按需要取整。");
        }
        recordPlain([rs.map(fmtNum).join(", ")]);
        plot([{ e: e, color: "--plot-main" }], "曲线与 x 轴的交点就是根");
        setStatus("已计算：数值求根");
        return;
      }

      throw new Error("不认识的运算：" + op);
    } catch (err) {
      showError(niceError(err));
      setStatus("计算失败");
    }
  }

  function exprText(v) {
    if (v === null || v === undefined) return "";
    if (typeof v === "string") return v;
    if (typeof v === "number") return String(v);
    try {
      if (window.CALC && CALC.pretty) return CALC.pretty(v);
    } catch (e) {}
    if (v.text) return String(v.text);
    return String(v);
  }

  function methodText(m) {
    var map = {
      power: "幂函数公式", poly: "多项式逐项积分", linear: "换元（一次式）",
      log: "对数公式", exp: "指数公式", trig: "三角公式", parts: "分部积分",
      rational: "有理式拆分", table: "基本积分表", unknown: "自动尝试"
    };
    return map[m] || m;
  }

  function numericVarsOf(e) {
    try {
      if (e && typeof e.free_symbols === "function") {
        var out = {};
        e.free_symbols().forEach(function (s) { out[s] = true; });
        return out;
      }
    } catch (e2) { /* 忽略 */ }
    return {};
  }

  function evaluateAt(e, v, x0) {
    var vals = {};
    vals[v] = x0;
    try { return CALC.evaluate(e, vals); } catch (err) { return NaN; }
  }

  function setStatus(t) { /* 结果区已有说明，状态栏在网页版无需显示 */ }

  /* ---------------- 作图 ---------------- */

  var plotSeries = null, plotExtra = null;

  function plot(series, note, x0, slope) {
    plotSeries = series;
    plotExtra = { note: note, x0: x0, slope: slope };
    drawPlot();
  }

  function plotDefinite(e, aText, bText) {
    plotSeries = [{ e: e, color: "--plot-main" }];
    plotExtra = { note: "蓝色区域就是积分面积", shadeA: aText, shadeB: bText };
    drawPlot();
  }

  function drawPlot() {
    if (!plotSeries || !plotSeries.length) return;
    var canvas = plotEl;
    var cssW = canvas.clientWidth || 360;
    var cssH = Math.round(cssW * 0.66);
    var dpr = window.devicePixelRatio || 1;
    canvas.style.height = cssH + "px";
    canvas.width = Math.round(cssW * dpr);
    canvas.height = Math.round(cssH * dpr);
    var ctx = canvas.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, cssW, cssH);

    var pad = { l: 34, r: 12, t: 12, b: 24 };
    var W = cssW - pad.l - pad.r, H = cssH - pad.t - pad.b;

    // 采样主曲线，决定范围
    var main = plotSeries[0].e;
    var xmin = -6, xmax = 6;
    var samples = CALC.sample(main, xmin, xmax, 360, state.v) || [];
    if (plotExtra && plotExtra.shadeA !== undefined) {
      var aa = parseFloat(plotExtra.shadeA), bb = parseFloat(plotExtra.shadeB);
      if (isFinite(aa) && isFinite(bb)) {
        var lo = Math.min(aa, bb), hi = Math.max(aa, bb);
        var span = Math.max(hi - lo, 1.5);
        xmin = lo - span * 0.35;
        xmax = hi + span * 0.35;
        samples = CALC.sample(main, xmin, xmax, 360, state.v) || [];
      }
    }
    var ys = samples.map(function (p) { return p[1]; })
                    .filter(function (y) { return y != null && isFinite(y); });
    if (!ys.length) { plotNoteEl.hidden = true; return; }
    ys.sort(function (a, b) { return a - b; });
    var q = function (p) { return ys[Math.min(ys.length - 1, Math.max(0, Math.round(p * (ys.length - 1))))]; };
    var y0 = q(0.02), y1 = q(0.98);
    if (!(y1 > y0)) { y1 = y0 + 1; y0 -= 1; }
    var yPad = (y1 - y0) * 0.12;
    y0 -= yPad; y1 += yPad;

    // 左侧刻度可能很长（像 -215.34），按实际宽度留边距，否则会被画布左缘裁掉
    ctx.font = "11px ui-monospace, Consolas, monospace";
    var labMax = Math.max(ctx.measureText(fmtTick(y1)).width, ctx.measureText(fmtTick(y0)).width);
    pad.l = Math.max(34, Math.ceil(labMax) + 10);
    W = cssW - pad.l - pad.r;
    H = cssH - pad.t - pad.b;

    var X = function (x) { return pad.l + (x - xmin) / (xmax - xmin) * W; };
    var Y = function (y) { return pad.t + (y1 - y) / (y1 - y0) * H; };

    // 网格
    ctx.strokeStyle = cssVar("--plot-grid", "#efeae0");
    ctx.lineWidth = 1;
    for (var i = 0; i <= 4; i++) {
      var gy = pad.t + (H * i) / 4;
      ctx.beginPath(); ctx.moveTo(pad.l, gy); ctx.lineTo(pad.l + W, gy); ctx.stroke();
    }
    for (var j = 0; j <= 4; j++) {
      var gx = pad.l + (W * j) / 4;
      ctx.beginPath(); ctx.moveTo(gx, pad.t); ctx.lineTo(gx, pad.t + H); ctx.stroke();
    }

    // 坐标轴
    ctx.strokeStyle = cssVar("--plot-axis", "#c9c1b1");
    ctx.lineWidth = 1.4;
    if (y0 < 0 && y1 > 0) {
      var zy = Y(0);
      ctx.beginPath(); ctx.moveTo(pad.l, zy); ctx.lineTo(pad.l + W, zy); ctx.stroke();
    }
    if (xmin < 0 && xmax > 0) {
      var zx = X(0);
      ctx.beginPath(); ctx.moveTo(zx, pad.t); ctx.lineTo(zx, pad.t + H); ctx.stroke();
    }

    // 定积分阴影
    if (plotExtra && plotExtra.shadeA !== undefined) {
      var a = parseFloat(plotExtra.shadeA), b = parseFloat(plotExtra.shadeB);
      if (isFinite(a) && isFinite(b)) {
        var lo2 = Math.min(a, b), hi2 = Math.max(a, b);
        var pts = CALC.sample(main, lo2, hi2, 200, state.v) || [];
        ctx.beginPath();
        ctx.moveTo(X(lo2), Y(0));
        pts.forEach(function (p) { if (p[1] != null && isFinite(p[1])) ctx.lineTo(X(p[0]), Y(p[1])); });
        ctx.lineTo(X(hi2), Y(0));
        ctx.closePath();
        ctx.fillStyle = cssVar("--plot-shade", "rgba(31,111,92,.16)");
        ctx.fill();
      }
    }

    // 曲线
    plotSeries.forEach(function (s, idx) {
      var sp = CALC.sample(s.e, xmin, xmax, 480, state.v) || [];
      ctx.strokeStyle = s.color ? cssVar(s.color, "#1f6f5c") : cssVar("--plot-accent", "#1f6f5c");
      ctx.lineWidth = s.dash ? 1.8 : 2.4;
      ctx.setLineDash(s.dash ? [6, 4] : []);
      ctx.beginPath();
      var started = false;
      sp.forEach(function (p) {
        var x = p[0], y = p[1];
        if (y == null || !isFinite(y) || Math.abs(y) > 1e6) { started = false; return; }
        if (!started) { ctx.moveTo(X(x), Y(y)); started = true; }
        else ctx.lineTo(X(x), Y(y));
      });
      ctx.stroke();
      ctx.setLineDash([]);
    });

    // 切线
    if (plotExtra && plotExtra.x0 !== undefined && isFinite(plotExtra.slope)) {
      var x0 = plotExtra.x0, k = plotExtra.slope;
      var yv = evaluateAt(main, state.v, x0);
      if (isFinite(yv)) {
        var L = (xmax - xmin) * 0.16;
        ctx.strokeStyle = cssVar("--plot-tangent", "#b08a3e");
        ctx.lineWidth = 1.8;
        ctx.beginPath();
        ctx.moveTo(X(x0 - L), Y(yv - k * L));
        ctx.lineTo(X(x0 + L), Y(yv + k * L));
        ctx.stroke();
        ctx.beginPath();
        ctx.arc(X(x0), Y(yv), 4, 0, Math.PI * 2);
        ctx.fillStyle = cssVar("--plot-tangent", "#b08a3e");
        ctx.fill();
      }
    }

    // 刻度标签
    ctx.fillStyle = cssVar("--plot-label", "#9a9384");
    ctx.font = "11px ui-monospace, Consolas, monospace";
    ctx.textAlign = "right";
    ctx.fillText(fmtTick(y1), pad.l - 6, pad.t + 10);
    ctx.fillText(fmtTick(y0), pad.l - 6, pad.t + H);
    ctx.textAlign = "center";
    ctx.fillText(fmtTick(xmin), pad.l + 10, pad.t + H + 16);
    ctx.fillText(fmtTick(xmax), pad.l + W - 14, pad.t + H + 16);

    plotEl.hidden = false;
    if (plotExtra && plotExtra.note) {
      plotNoteEl.textContent = plotExtra.note;
      plotNoteEl.hidden = false;
    } else {
      plotNoteEl.hidden = true;
    }
  }

  function fmtTick(v) {
    if (Math.abs(v) >= 1000) return v.toExponential(1);
    return String(Math.round(v * 100) / 100);
  }

  /* ---------------- 交互 ---------------- */

  function insertAtCursor(text) {
    var el = exprInput;
    var start = el.selectionStart == null ? el.value.length : el.selectionStart;
    var end = el.selectionEnd == null ? el.value.length : el.selectionEnd;
    var head = el.value.slice(0, start);
    var tail = el.value.slice(end);
    var caret = text.indexOf("}{") >= 0 ? text.length - 3 : text.indexOf("()") >= 0 ? text.length - 1 : text.length;
    el.value = head + text + tail;
    el.focus();
    var pos = start + caret;
    try { el.setSelectionRange(pos, pos); } catch (e) { /* 忽略 */ }
  }

  function bind() {
    exprInput = $("exprInput");
    varInput = $("varInput");
    pointInput = $("pointInput");
    aInput = $("aInput");
    bInput = $("bInput");
    limInput = $("limInput");
    taylorPointInput = $("taylorPointInput");
    orderSelect = $("orderSelect");
    dirSelect = $("dirSelect");
    resultEl = $("result");
    plotEl = $("plot");
    plotNoteEl = $("plotNote");
    helpOverlay = $("helpOverlay");
    helpBody = $("helpBody");
    exprEcho = $("exprEcho");

    $("verText").textContent = VERSION;

    varInput.addEventListener("input", function () {
      var v = (varInput.value || "x").trim();
      if (!/^[a-zA-Z\u0370-\u03ff]$/.test(v)) { varInput.value = state.v; return; }
      state.v = v;
      setExpr(state.expr);
    });

    $("runBtn").addEventListener("click", function () { runOp(state.lastOp || "d1"); });
    exprInput.addEventListener("keydown", function (ev) {
      if (ev.key === "Enter") { ev.preventDefault(); runOp(state.lastOp || "d1"); }
    });
    $("clearBtn").addEventListener("click", function () {
      setExpr("");
      resetResult();
      resultEl.innerHTML = '<div class="empty"><div class="empty-badge">∫</div>' +
        '<p class="empty-title">结果会出现在这里</p>' +
        '<p class="empty-sub">在上面写表达式，点一个运算按钮。</p></div>';
      plotSeries = null;
    });

    Array.prototype.forEach.call(document.querySelectorAll(".chip.op"), function (btn) {
      btn.addEventListener("click", function () {
        Array.prototype.forEach.call(document.querySelectorAll(".chip.op"), function (b) { b.classList.remove("active"); });
        btn.classList.add("active");
        runOp(btn.getAttribute("data-op"));
      });
    });

    Array.prototype.forEach.call(document.querySelectorAll("[data-ins]"), function (btn) {
      btn.addEventListener("click", function () { insertAtCursor(btn.getAttribute("data-ins")); });
    });

    Array.prototype.forEach.call(document.querySelectorAll("[data-ex]"), function (btn) {
      btn.addEventListener("click", function () { setExpr(btn.getAttribute("data-ex")); });
    });

    $("copyBtn").addEventListener("click", function () {
      var text = state.lastText || resultEl.innerText;
      if (!text) return;
      var done = function () {
        var b = $("copyBtn");
        var old = b.textContent;
        b.textContent = "已复制";
        setTimeout(function () { b.textContent = old; }, 1200);
      };
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(text).then(done, function () { fallbackCopy(text); done(); });
      } else { fallbackCopy(text); done(); }
    });

    $("helpBtn").addEventListener("click", function () {
      helpBody.innerHTML = helpHTML();
      helpOverlay.hidden = false;
    });
    $("helpClose").addEventListener("click", function () { helpOverlay.hidden = true; });
    helpOverlay.addEventListener("click", function (ev) {
      if (ev.target === helpOverlay) helpOverlay.hidden = true;
    });

    window.addEventListener("resize", function () {
      if (!plotEl.hidden) drawPlot();
    });

    setExpr("");
    state.lastOp = "d1";
  }

  function fallbackCopy(text) {
    var ta = document.createElement("textarea");
    ta.value = text;
    ta.style.position = "fixed";
    ta.style.opacity = "0";
    document.body.appendChild(ta);
    ta.select();
    try { document.execCommand("copy"); } catch (e) { /* 忽略 */ }
    document.body.removeChild(ta);
  }

  function helpHTML() {
    return [
      "<h3>三步上手</h3>",
      "<p>① 在输入框写表达式（LaTeX 或普通写法都行）。<br>",
      "② 中间点一个运算按钮，定积分/极限/泰勒的额外参数在按钮旁边填。<br>",
      "③ 右边立刻出结果，能画图的会顺手画出来。</p>",

      "<h3>输入怎么写</h3>",
      "<ul>",
      "<li>乘方用 <code>^</code>：<code>x^2</code>、<code>e^{x}</code>。</li>",
      "<li>分数：<code>\\frac{x+1}{x-1}</code> 或 <code>(x+1)/(x-1)</code>。</li>",
      "<li>根号：<code>\\sqrt{x}</code>、<code>\\sqrt[3]{x}</code>。</li>",
      "<li>三角函数：<code>\\sin x</code>、<code>\\cos(2x)</code>、<code>\\tan x</code>；反三角 <code>\\arcsin x</code>。</li>",
      "<li>对数与指数：<code>\\ln x</code>、<code>\\log x</code>（自然对数）、<code>e^{x}</code>。</li>",
      "<li>常数：<code>\\pi</code>、<code>e</code>；希腊字母：<code>\\alpha</code>、<code>\\lambda</code> 等。</li>",
      "<li>绝对值：<code>|x|</code>。</li>",
      "</ul>",

      "<h3>每个按钮算什么</h3>",
      "<table>",
      "<tr><td>一阶导 / 二阶导 / 三阶导</td><td>求第 1/2/3 阶导数，结果是精确表达式</td></tr>",
      "<tr><td>某点导数</td><td>先求导，再把点代进去，得到斜率（图像里画切线）</td></tr>",
      "<tr><td>不定积分</td><td>给出一个原函数，后面记得加 C</td></tr>",
      "<tr><td>定积分</td><td>精确值优先，算不出精确值时给数值（并标注）</td></tr>",
      "<tr><td>求极限</td><td>先代入，再化简，必要时用洛必达；极限不存在会说明</td></tr>",
      "<tr><td>泰勒展开</td><td>在指定点展开到指定阶数</td></tr>",
      "<tr><td>化简 / 展开 / 因式分解</td><td>整理表达式，方便看结构</td></tr>",
      "<tr><td>数值求根</td><td>在 [-10, 10] 里找零点</td></tr>",
      "</table>",

      "<h3>关于精确与近似</h3>",
      "<p>能用分数和根号写出来的，一律给精确值；做不出闭式结果的积分会给明确的数值并标注「数值」，不会假装精确。</p>",

      "<h3>常见问题</h3>",
      "<ul>",
      "<li><b>说「括号没配平」</b>：数一下左右括号数量，别把 <code>\\sin</code> 的斜杠漏了。</li>",
      "<li><b>积分算不出来</b>：先试试「化简」，或者改成定积分要数值。</li>",
      "<li><b>极限写不出来</b>：趋近点支持 <code>0</code>、<code>\\infty</code>、<code>-\\infty</code>、<code>\\pi/2</code> 这类写法。</li>",
      "</ul>"
    ].join("");
  }

  var appApi = {
    handleBack: function () {
      if (helpOverlay && !helpOverlay.hidden) { helpOverlay.hidden = true; return true; }
      return false;
    },
    version: VERSION
  };
  window.App = Object.assign(window.App || {}, appApi);

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", bind);
  } else {
    bind();
  }
})();
