(function () {
  'use strict';

  var MAX = 6;
  var MIN = 1;

  var state = {
    tab: 'a',
    a: { r: 3, c: 3, cells: [] },
    b: { r: 3, c: 3, cells: [] },
    bvec: { r: 3, c: 1, cells: [] },
    decimal: false,
    lastOp: null
  };

  var OPS = [
    { group: '常用运算', items: [
      { op: 'add', label: 'A + B' },
      { op: 'sub', label: 'A − B' },
      { op: 'mul', label: 'A × B' },
      { op: 'transpose', label: 'Aᵀ' },
      { op: 'scalar', label: 'k · A' },
      { op: 'pow2', label: 'A²' }
    ]},
    { group: '矩阵性质', items: [
      { op: 'det', label: '|A| 行列式' },
      { op: 'inverse', label: 'A⁻¹ 逆矩阵' },
      { op: 'rank', label: 'rank(A) 秩' },
      { op: 'trace', label: 'tr(A) 迹' },
      { op: 'rref', label: '行最简形' }
    ]},
    { group: '线性方程组', items: [
      { op: 'solve', label: '解 Ax = b' },
      { op: 'nullspace', label: '解 Ax = 0' },
      { op: 'augrref', label: '[A|b] 行最简形' }
    ]},
    { group: '含参数', items: [
      { op: 'param', label: '|A| = 0 求参数' }
    ]},
    { group: '特征值与分解', items: [
      { op: 'eigen', label: '特征值 / 特征向量' },
      { op: 'lu', label: 'LU 分解' },
      { op: 'qr', label: 'QR 分解' },
      { op: 'svd', label: 'SVD 分解' }
    ]}
  ];

  var EXAMPLES = [
    { name: '3×3 可逆矩阵', a: [[2,1,0],[1,2,1],[0,1,2]], bvec: [1,0,1] },
    { name: '奇异矩阵', a: [[1,2,3],[2,4,6],[1,1,1]], bvec: [1,1,1] },
    { name: '对称矩阵', a: [[2,1,1],[1,2,1],[1,1,2]], bvec: [1,1,1] },
    { name: '含参数 |A|=0', a: [['a',1,1],[1,'a',1],[1,1,'a']], bvec: [1,1,1] }
  ];

  var els = {};
  var toastTimer = null;

  // ---------- 配色（auto / light / dark） ----------
  var THEME_KEY = 'theme';
  var THEMES = ['auto', 'light', 'dark'];
  var THEME_TEXT = { auto: '自动', light: '浅色', dark: '深色' };

  function readTheme() {
    try {
      var t = localStorage.getItem(THEME_KEY);
      return THEMES.indexOf(t) >= 0 ? t : 'auto';
    } catch (e) {
      return 'auto';
    }
  }

  var hostDark = /[?&]hostDark=1/.test(location.search);
  var systemDark = hostDark || !!(window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches);
  var currentTheme = 'auto';

  function paintTheme(mode) {
    currentTheme = mode;
    var dark = mode === 'dark' || (mode === 'auto' && systemDark);
    document.documentElement.setAttribute('data-theme', dark ? 'dark' : 'light');
    var btn = document.getElementById('themeBtn');
    if (btn) {
      btn.textContent = THEME_TEXT[mode];
      btn.setAttribute('aria-label', '配色：' + THEME_TEXT[mode] + '，点击切换');
      btn.setAttribute('title', '配色：' + THEME_TEXT[mode]);
    }
  }

  function cycleTheme() {
    var next = THEMES[(THEMES.indexOf(readTheme()) + 1) % THEMES.length];
    try { localStorage.setItem(THEME_KEY, next); } catch (e) { /* 忽略 */ }
    paintTheme(next);
  }

  function initTheme() {
    paintTheme(readTheme());
    var btn = document.getElementById('themeBtn');
    if (btn) btn.addEventListener('click', cycleTheme);
  }

  initTheme();

  // 原生层（WebView 宿主）把系统的深浅色状态传进来，auto 模式据此切换
  window.App = window.App || {};
  window.App.setSystemDark = function (dark) {
    systemDark = !!dark;
    if (currentTheme === 'auto') paintTheme('auto');
  };

  // ---------- 小工具 ----------
  function $(id) { return document.getElementById(id); }

  function toast(msg) {
    els.toast.textContent = msg;
    els.toast.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { els.toast.hidden = true; }, 2200);
  }

  function emptyCells(r, c) {
    var out = [];
    for (var i = 0; i < r; i++) {
      var row = [];
      for (var j = 0; j < c; j++) row.push('');
      out.push(row);
    }
    return out;
  }

  function resizeCells(cells, r, c) {
    var out = emptyCells(r, c);
    for (var i = 0; i < r && i < cells.length; i++) {
      for (var j = 0; j < c && j < cells[i].length; j++) out[i][j] = cells[i][j];
    }
    return out;
  }

  function fmtValue(v) {
    try {
      return LA.fmt(v);
    } catch (e) {
      return String(v);
    }
  }

  function toNumber(v) {
    if (typeof v === 'number') return v;
    if (typeof v === 'string') return parseFloat(v.replace(/−/g, '-'));
    if (v && typeof v.toNumber === 'function') return v.toNumber();
    if (v && typeof v.n !== 'undefined' && typeof v.d !== 'undefined') {
      return Number(v.n) / Number(v.d);
    }
    return NaN;
  }

  function numText(v) {
    var x = toNumber(v);
    if (!isFinite(x)) return fmtValue(v);
    if (Math.abs(x) < 1e-12) x = 0;
    var s = x.toFixed(6).replace(/0+$/, '').replace(/\.$/, '');
    return s.replace('-', '−');
  }

  function cellText(v) {
    return state.decimal ? numText(v) : fmtValue(v);
  }

  // ---------- 矩阵读写 ----------
  function activeM() { return state[state.tab]; }

  function currentM(dim) {
    var m = state[dim];
    var rows = [];
    for (var i = 0; i < m.r; i++) {
      var row = [];
      for (var j = 0; j < m.c; j++) row.push(LA.parseCell(m.cells[i][j]));
      rows.push(row);
    }
    return rows;
  }

  function activeMatrix() { return currentM(state.tab); }

  function setMatrix(dim, rows) {
    var m = state[dim];
    m.r = rows.length;
    m.c = rows.length ? rows[0].length : 0;
    var cells = emptyCells(m.r, m.c);
    for (var i = 0; i < m.r; i++) {
      for (var j = 0; j < m.c; j++) {
        var v = rows[i][j];
        cells[i][j] = v === null || typeof v === 'undefined' ? '' : String(v);
      }
    }
    m.cells = cells;
  }

  function matrixToText(rows) {
    var lines = [];
    for (var i = 0; i < rows.length; i++) {
      var parts = [];
      for (var j = 0; j < rows[i].length; j++) parts.push(cellText(rows[i][j]));
      lines.push(parts.join('  '));
    }
    return lines.join('\n');
  }

  // ---------- MATLAB 文本解析 ----------
  function looksLikeMatrix(text) {
    var t = (text || '').trim();
    return t.indexOf(';') >= 0 || t.indexOf('\n') >= 0 ||
      (t.charAt(0) === '[' && t.indexOf(']') > 0);
  }

  function normalizeLatex(text) {
    var s = (text || '').trim();
    if (s.charAt(0) === '$' && s.charAt(s.length - 1) === '$' && s.length >= 2) {
      s = s.slice(1, -1).trim();
    }
    var eq = s.match(/^[A-Za-z_\u03bb][A-Za-z_0-9\u03bb]*\s*=\s*([\s\S]+)$/);
    if (eq) s = eq[1].trim();
    var env = s.match(/^\\begin\{(b|p|v|B|V)?matrix\}([\s\S]*)\\end\{\1?matrix\}$/);
    if (env) s = env[2];
    if (s.indexOf('\\begin{') >= 0 || s.indexOf('\\end{') >= 0) {
      throw new Error('LaTeX 矩阵只认 bmatrix / pmatrix / vmatrix 这三种环境。');
    }
    s = s.replace(/\\\\/g, ';').replace(/&/g, ' ');
    return s.trim();
  }

  // 把 [1 2 3 | 4; 5 6 7 | 8] 拆成左右两半；没有竖线返回 null
  function splitAugmented(text) {
    var inner = normalizeLatex(text);
    if (inner.charAt(0) === '[' || inner.charAt(0) === '(') {
      inner = inner.replace(/^[\[(]/, '').replace(/[\])]\s*$/, '');
    }
    if (inner.indexOf('|') < 0 && inner.indexOf('｜') < 0) return null;
    var rows = inner.split(/[;\n]+/).filter(function (r) { return r.trim().length; });
    var lefts = [], rights = [];
    for (var i = 0; i < rows.length; i++) {
      var row = rows[i];
      var pipes = (row.match(/\|/g) || []).length + (row.match(/｜/g) || []).length;
      if (pipes === 0) throw new Error('第 ' + (i + 1) + ' 行没有竖线：增广矩阵要求每行都写成 [系数 | 常数]。');
      if (pipes > 1) throw new Error('第 ' + (i + 1) + ' 行有 ' + pipes + ' 条竖线：每行只能有一条。');
      var cut = row.indexOf('|') >= 0 ? row.indexOf('|') : row.indexOf('｜');
      var a = row.slice(0, cut).trim(), b = row.slice(cut + 1).trim();
      if (!a || !b) throw new Error('第 ' + (i + 1) + ' 行竖线两边都要有内容。');
      lefts.push(a);
      rights.push(b);
    }
    return { left: lefts.join(';'), right: rights.join(';') };
  }

  function parseMatrixText(text) {
    var raw = normalizeLatex(text);
    if (!raw) throw new Error('输入框是空的，先写个矩阵，比如 [1 2 3; 4 5 6]。');

    if (raw.charAt(0) === '[') {
      if (raw.indexOf(']') < 0) throw new Error('开头的括号没有配对，补一个右括号试试。');
      raw = raw.replace(/^\[/, '').replace(/\]\s*$/, '');
    } else if (raw.indexOf(']') >= 0) {
      throw new Error('多了一个右括号，把 [ 和 ] 配成一对。');
    }

    var rowsRaw = raw.split(/[;\n]+/).map(function (s) { return s.trim(); })
      .filter(function (s) { return s.length > 0; });
    if (!rowsRaw.length) throw new Error('没读到任何元素，检查一下是不是只有标点。');

    var rows = [];
    for (var i = 0; i < rowsRaw.length; i++) {
      var parts = rowsRaw[i].indexOf(',') >= 0
        ? rowsRaw[i].split(',')
        : rowsRaw[i].split(/\s+/);
      parts = parts.map(function (s) { return s.trim(); })
        .filter(function (s) { return s.length > 0; });
      if (!parts.length) throw new Error('第 ' + (i + 1) + ' 行是空的。');
      rows.push(parts);
    }

    var c0 = rows[0].length;
    if (c0 > MAX) throw new Error('列数最多 ' + MAX + ' 列，现在是 ' + c0 + ' 列。');
    for (var r = 0; r < rows.length; r++) {
      if (rows[r].length !== c0) {
        throw new Error('第 ' + (r + 1) + ' 行有 ' + rows[r].length +
          ' 个元素，第 1 行有 ' + c0 + ' 个；每行的列数要一样。');
      }
    }
    if (rows.length > MAX) throw new Error('行数最多 ' + MAX + ' 行，现在是 ' + rows.length + ' 行。');

    for (var i2 = 0; i2 < rows.length; i2++) {
      for (var j = 0; j < rows[i2].length; j++) {
        LA.parseCell(rows[i2][j]); // 校验
      }
    }
    return rows;
  }

  // ---------- 输入卡渲染 ----------
  function renderGrid() {
    var m = activeM();
    var grid = els.grid;
    grid.className = 'grid bracket';
    grid.style.gridTemplateColumns = 'repeat(' + m.c + ', 46px)';
    grid.innerHTML = '';

    for (var i = 0; i < m.r; i++) {
      for (var j = 0; j < m.c; j++) {
        var inp = document.createElement('input');
        inp.className = 'cell';
        inp.type = 'text';
        inp.autocomplete = 'off';
        inp.spellcheck = false;
        inp.inputMode = 'text';
        inp.value = m.cells[i][j];
        inp.dataset.row = i;
        inp.dataset.col = j;
        if (inp.value.trim() !== '') inp.classList.add('filled');
        inp.addEventListener('input', onCellInput);
        inp.addEventListener('focus', function (e) { e.target.select(); });
        inp.addEventListener('keydown', onCellKey);
        inp.addEventListener('paste', onCellPaste);
        grid.appendChild(inp);
      }
    }

    $('rowsVal').textContent = m.r;
    $('colsVal').textContent = m.c;
    $('sizeHint').textContent = labelOf(state.tab) + ' ' + m.r + '×' + m.c;
    $('gridHint').textContent = state.tab === 'bvec'
      ? '向量 b 的行数会自动跟 A 对齐；空格按 0 计算。'
      : '空格按 0 计算，可填 a、k 这类参数。';
  }

  function labelOf(tab) {
    return tab === 'a' ? 'A' : (tab === 'b' ? 'B' : 'b');
  }

  function onCellInput(e) {
    var i = +e.target.dataset.row, j = +e.target.dataset.col;
    activeM().cells[i][j] = e.target.value;
    e.target.classList.toggle('filled', e.target.value.trim() !== '');
  }

  function onCellKey(e) {
    if (e.key !== 'Enter' && e.key !== 'Tab') return;
    e.preventDefault();
    var inputs = Array.prototype.slice.call(els.grid.querySelectorAll('.cell'));
    var idx = inputs.indexOf(e.target);
    var next = e.shiftKey ? idx - 1 : idx + 1;
    if (inputs[next]) {
      inputs[next].focus();
    } else {
      e.target.blur();
      runWithFeedback(els.lastOp);
    }
  }

  function onCellPaste(e) {
    var text = (e.clipboardData || window.clipboardData).getData('text');
    if (!text || !looksLikeMatrix(text)) return;
    e.preventDefault();
    try {
      var rows = parseMatrixText(text);
      setMatrix(state.tab, rows);
      renderGrid();
      flash('已粘贴 ' + labelOf(state.tab) + '：' + rows.length + '×' + rows[0].length + '。', 'ok');
    } catch (err) {
      flash(err.message, 'err');
    }
  }

  function flash(msg, kind) {
    var el = $('quickHint');
    el.textContent = msg;
    el.className = 'quick-hint' + (kind ? ' ' + kind : '');
  }

  function fillFromQuick() {
    var text = els.quickInput.value;
    try {
      var aug = state.tab === 'a' ? splitAugmented(text) : null;
      if (aug) {
        var rowsA = parseMatrixText(aug.left);
        var rowsB = parseMatrixText(aug.right);
        if (rowsB[0].length !== 1) throw new Error('竖线右边要写成一列，比如 [1|2; 3|4]。');
        if (rowsA.length !== rowsB.length) {
          throw new Error('增广矩阵竖线左右的行数要一样：A 有 ' + rowsA.length +
            ' 行，b 有 ' + rowsB.length + ' 行。');
        }
        setMatrix('a', rowsA);
        var bb = emptyCells(rowsA.length, 1);
        for (var bi = 0; bi < rowsA.length; bi++) bb[bi][0] = rowsB[bi][0];
        state.bvec.r = rowsA.length;
        state.bvec.c = 1;
        state.bvec.cells = bb;
        renderGrid();
        flash('已填入增广矩阵：A ' + rowsA.length + '×' + rowsA[0].length +
          '，b ' + rowsA.length + '×1。', 'ok');
        return;
      }
      var rows = parseMatrixText(text);
      var target = state.tab;
      if (target === 'bvec') {
        if (rows[0].length !== 1 && rows.length !== 1) {
          throw new Error('向量 b 要写成一列 [1;2;3]，或者一行 [1 2 3]。');
        }
        if (rows.length === 1 && rows[0].length > 1) {
          rows = rows[0].map(function (v) { return [v]; });
        }
        var n = rows.length;
        state.a.r = n;
        state.a.cells = resizeCells(state.a.cells, state.a.r, state.a.c);
        var bb = emptyCells(n, 1);
        for (var i = 0; i < n; i++) bb[i][0] = rows[i][0];
        state.bvec.r = n;
        state.bvec.c = 1;
        state.bvec.cells = bb;
        state.tab = 'a';
        setTab('a');
        flash('已填入 b：' + n + '×1（A 的行数也跟着改成 ' + n + '）。', 'ok');
      } else {
        setMatrix(target, rows);
        flash('已填入 ' + labelOf(target) + '：' + rows.length + '×' + rows[0].length + '。', 'ok');
      }
      renderGrid();
    } catch (err) {
      flash(err.message, 'err');
    }
  }

  function setTab(tab) {
    state.tab = tab;
    var btns = document.querySelectorAll('.seg-btn');
    for (var i = 0; i < btns.length; i++) {
      btns[i].classList.toggle('active', btns[i].dataset.target === tab);
    }
    renderGrid();
  }

  function clamp(v) { return Math.max(MIN, Math.min(MAX, v)); }

  function stepSize(kind, delta) {
    var m = activeM();
    if (kind === 'rows') {
      m.r = clamp(m.r + delta);
      m.cells = resizeCells(m.cells, m.r, m.c);
      if (state.tab === 'a') {
        var need = m.r;
        state.bvec.r = need;
        state.bvec.cells = resizeCells(state.bvec.cells, need, 1);
      }
      if (state.tab === 'bvec' && delta > 0) {
        state.a.r = m.r;
        state.a.cells = resizeCells(state.a.cells, state.a.r, state.a.c);
      }
    } else {
      m.c = clamp(m.c + delta);
      if (state.tab === 'bvec') {
        m.c = 1;
      }
      m.cells = resizeCells(m.cells, m.r, m.c);
    }
    renderGrid();
  }

  function clearCurrent() {
    var m = activeM();
    m.cells = emptyCells(m.r, m.c);
    renderGrid();
    flash('已清空 ' + labelOf(state.tab) + '。', null);
  }

  function loadExample(idx) {
    var ex = EXAMPLES[idx];
    if (!ex) return;
    setMatrix('a', ex.a.map(function (row) {
      return row.slice();
    }));
    setMatrix('bvec', ex.bvec.map(function (v) { return [v]; }));
    state.bvec.r = ex.bvec.length;
    state.bvec.c = 1;
    setMatrix('b', [[1,0,0],[0,1,0],[0,0,1]].slice(0, ex.a.length));
    if (state.a.c !== ex.a[0].length) state.a.c = ex.a[0].length;
    state.tab = 'a';
    setTab('a');
    flash('已载入示例：' + ex.name + '。', 'ok');
  }

  // ---------- 运算卡 ----------
  function renderOps() {
    var host = $('ops');
    host.innerHTML = '';
    OPS.forEach(function (g) {
      var box = document.createElement('div');
      box.className = 'op-group';
      var h = document.createElement('h4');
      h.textContent = g.group;
      box.appendChild(h);
      var chips = document.createElement('div');
      chips.className = 'chips';
      g.items.forEach(function (it) {
        var b = document.createElement('button');
        b.className = 'chip';
        b.textContent = it.label;
        b.addEventListener('click', function () { runWithFeedback(it.op); });
        chips.appendChild(b);
      });
      box.appendChild(chips);
      host.appendChild(box);
    });

    var exWrap = document.createElement('div');
    exWrap.className = 'chips';
    exWrap.style.marginTop = '14px';
    EXAMPLES.forEach(function (ex, i) {
      var b = document.createElement('button');
      b.className = 'chip';
      b.style.fontSize = '12.5px';
      b.textContent = '示例 · ' + ex.name;
      b.addEventListener('click', function () { loadExample(i); });
      exWrap.appendChild(b);
    });
    host.appendChild(exWrap);
  }

  // ---------- 结果渲染 ----------
  function clearResult() {
    els.result.innerHTML = '';
  }

  function emptyResult() {
    clearResult();
    var wrap = document.createElement('div');
    wrap.className = 'empty';
    wrap.innerHTML = '<div class="lam">λ</div>' +
      '<h3>结果会出现在这里</h3>' +
      '<p>左栏填上数字或字母，再点中间任意按钮。</p>';
    els.result.appendChild(wrap);
  }

  function rTitle(text) {
    var el = document.createElement('h3');
    el.className = 'r-title';
    el.textContent = text;
    els.result.appendChild(el);
  }

  function rSub(text) {
    var el = document.createElement('p');
    el.className = 'r-sub';
    el.textContent = text;
    els.result.appendChild(el);
  }

  function rLabel(text) {
    var el = document.createElement('p');
    el.className = 'label';
    el.textContent = text;
    els.result.appendChild(el);
  }

  // Unicode 数学文本转 KaTeX 能认的 LaTeX：负号、上标、分式。
  var SUP_LATEX = { '⁰': '0', '¹': '1', '²': '2', '³': '3', '⁴': '4', '⁵': '5',
    '⁶': '6', '⁷': '7', '⁸': '8', '⁹': '9', '⁺': '+', '⁻': '-', 'ⁿ': 'n', 'ⁱ': 'i' };

  function mathToLatex(text) {
    var s = String(text == null ? '' : text);
    s = s.replace(/−/g, '-');
    s = s.replace(/[⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻ⁿⁱ]+/g, function (m) {
      var out = '';
      for (var i = 0; i < m.length; i++) out += SUP_LATEX[m[i]] !== undefined ? SUP_LATEX[m[i]] : m[i];
      return '^{' + out + '}';
    });
    s = s.replace(/\((-?\d+(?:\.\d+)?)\/(\d+(?:\.\d+)?)\)/g, '\\frac{$1}{$2}');
    if (/^-?\d+(?:\.\d+)?\/\d+(?:\.\d+)?$/.test(s)) {
      s = s.replace(/^(-?)(\d+(?:\.\d+)?)\/(\d+(?:\.\d+)?)$/, '\\frac{$1$2}{$3}');
    }
    return s;
  }

  function rScalar(text) {
    var el = document.createElement('div');
    el.className = 'scalar';
    var raw = String(text == null ? '' : text);
    // 含中文或明显不是数学内容的保持原样；其余交给 KaTeX 排成公式。
    if (window.katex && typeof katex.renderToString === 'function' && raw && !/[\u4e00-\u9fff]/.test(raw)) {
      try {
        el.innerHTML = katex.renderToString(mathToLatex(raw), {
          throwOnError: false, displayMode: false, strict: false, trust: false
        });
      } catch (e) {
        el.textContent = raw;
      }
    } else {
      el.textContent = raw;
    }
    els.result.appendChild(el);
  }

  function isZeroVal(v) {
    try { return LA.fmt(v) === '0'; } catch (e) { return false; }
  }

  function rMatrix(label, rows, sep) {
    if (!rows || typeof rows.forEach !== 'function') {
      throw new Error('内核没有返回矩阵数据，这是个 bug，麻烦把这一步的矩阵报给我。');
    }
    if (label) rLabel(label);
    var box = document.createElement('div');
    box.className = 'matrix-box';
    var m = document.createElement('div');
    m.className = 'matrix';
    rows.forEach(function (row) {
      var r = document.createElement('div');
      r.className = 'mrow';
      for (var j = 0; j < row.length; j++) {
        if (sep && j === sep) {
          var dv = document.createElement('span');
          dv.className = 'mdiv';
          r.appendChild(dv);
        }
        var c = document.createElement('span');
        c.className = 'mcell';
        c.textContent = cellText(row[j]);
        r.appendChild(c);
      }
      m.appendChild(r);
    });
    box.appendChild(m);
    els.result.appendChild(box);
  }

  function rNote(text, warn) {
    var el = document.createElement('div');
    el.className = 'note' + (warn ? ' warn' : '');
    el.textContent = text;
    els.result.appendChild(el);
  }

  function rSteps(title, steps) {
    if (!steps || !steps.length) return;
    var d = document.createElement('details');
    d.className = 'steps';
    var s = document.createElement('summary');
    s.textContent = title + '（' + steps.length + ' 步）';
    var pre = document.createElement('pre');
    pre.className = 'steps-body';
    pre.textContent = steps.join('\n');
    d.appendChild(s);
    d.appendChild(pre);
    els.result.appendChild(d);
  }

  // ---------- 运算执行 ----------
  function runWithFeedback(op) {
    els.lastOp = op;
    try {
      runOp(op);
    } catch (err) {
      showError((err && err.message) ? err.message : String(err));
    }
  }

  function showError(msg) {
    clearResult();
    rTitle('这个运算暂时算不了');
    rNote(msg, true);
    rNote('检查一下矩阵大小和数字格式，改完再点一次按钮就好。');
  }

  function guard(fn) {
    if (typeof fn !== 'function') {
      throw new Error('内核还没装载这一项（LA.' + name + '）。');
    }
    return fn;
  }

  function hasParam(A) {
    for (var i = 0; i < A.length; i++) {
      for (var j = 0; j < A[i].length; j++) {
        var v = A[i][j];
        if (v && typeof v.symbols === 'function') {
          var s = v.symbols();
          if (s && s.length) return true;
        }
      }
    }
    return false;
  }

  function runOp(op) {
    var A = currentM('a');
    var B = currentM('b');
    var b = currentM('bvec');
    var kText = $('kInput').value;
    var k = LA.parseCell(kText);
    var symbol = hasParam(A) || hasParam(B);
    var numericOnly = ['eigen', 'lu', 'qr', 'svd'];

    if (symbol && numericOnly.indexOf(op) >= 0) {
      throw new Error('特征值、LU、QR、SVD 需要对具体数字计算。含参数时先把参数代成数字，或者先点“|A| = 0 求参数”。');
    }

    clearResult();
    var n = A.length, m = A[0] ? A[0].length : 0;

    switch (op) {
      case 'add':
      case 'sub': {
        var res = op === 'add' ? LA.add(A, B) : LA.sub(A, B);
        rTitle(op === 'add' ? 'A + B' : 'A − B');
        rSub(symbol ? '矩阵加法 · ' + n + '×' + m + '（含参数）' : '矩阵加法 · ' + n + '×' + m);
        rMatrix('', res);
        rNote('同型矩阵对应位置相加减。');
        rSteps('计算过程', ['逐元素相加：C[i][j] = A[i][j] ' + (op === 'add' ? '+' : '−') + ' B[i][j]']);
        break;
      }
      case 'mul': {
        var res2 = LA.mul(A, B);
        rTitle('A × B');
        rSub('矩阵乘法 · ' + n + '×' + m + ' × ' + B.length + '×' + (B[0] ? B[0].length : 0));
        rMatrix('', res2);
        rNote('要求 A 的列数等于 B 的行数，结果行数跟 A 一致、列数跟 B 一致。');
        break;
      }
      case 'transpose': {
        rTitle('Aᵀ');
        rSub('转置 · ' + m + '×' + n);
        rMatrix('', LA.transpose(A));
        rNote('把第 i 行写成第 i 列。');
        break;
      }
      case 'scalar': {
        rTitle(fmtValue(k) + ' · A');
        rSub('数乘 · 矩阵每个元素都乘 ' + fmtValue(k));
        rMatrix('', LA.scalarMul(A, k));
        break;
      }
      case 'pow2': {
        rTitle('A²');
        rSub('矩阵平方 · ' + n + '×' + m);
        rMatrix('', LA.mul(A, A));
        break;
      }
      case 'det': {
        var d = LA.det(A);
        rTitle(symbol ? '|A|' : 'A 的行列式');
        rSub('行列式 · ' + n + '×' + m + (symbol ? '（含参数）' : ''));
        rScalar(fmtValue(d));
        rNote('方阵才有行列式；|A| ≠ 0 时 A 可逆。');
        break;
      }
      case 'inverse': {
        var inv = LA.inverse(A);
        rTitle('A⁻¹');
        rSub('逆矩阵 · ' + n + '×' + m + (symbol ? '（含参数）' : ''));
        rMatrix('', inv);
        rNote('验算方法：把 A 和这个结果相乘，应该得到单位矩阵 I。');
        break;
      }
      case 'rank': {
        var r = LA.rank(A);
        var rankVal = (r && typeof r === 'object' && 'rank' in r) ? r.rank : r;
        rTitle('rank(A)');
        rSub('秩 · ' + n + '×' + m + (symbol ? '（含参数）' : ''));
        rScalar(fmtValue(rankVal));
        if (r && r.cases && r.cases.length) {
          r.cases.forEach(function (c) {
            rNote('当 ' + c.text + ' 时，秩只有 ' + c.rank + '。');
          });
        } else {
          rNote('秩等于行最简形里非零行的个数。');
        }
        break;
      }
      case 'trace': {
        rTitle('tr(A)');
        rSub('迹 · ' + n + '×' + m);
        rScalar(fmtValue(LA.trace(A)));
        rNote('主对角线元素之和。');
        break;
      }
      case 'rref': {
        if (symbol) {
          var ech = LA.echelon(A);
          var pend = ech.pending || [];
          var isEch = pend.length > 0;
          rTitle(isEch ? 'A 的行阶梯形' : 'A 的行最简形');
          rSub('行变换 · ' + n + '×' + m + (isEch ? '（保留参数）' : '（含参数）'));
          rMatrix('', ech.matrix || ech.m || ech.rows || ech.result);
          rNote('这张矩阵对任何参数取值都成立：全程只用“交换、乘非零常数、加倍数”，没有除以带参数的主元。');
          if (isEch) {
            rNote('矩阵里保留着 ' + pend.map(function (p) {
              return p.expr || p.value || '';
            }).filter(Boolean).join('、') + ' 这样的主元表达式。它可能等于 0，所以再往下要分情况。');
            var gen = LA.rref(A);
            var gm = gen.matrix || gen.m || gen.rows || gen.result;
            if (gm) {
              rLabel('参数取一般值时，继续化成最简形');
              rMatrix('', gm);
            }
          }
          rSteps('行变换过程', ech.steps || []);
        } else {
          var rr = LA.rref(A);
          rTitle('A 的行最简形');
          rSub('行变换 · ' + n + '×' + m);
          rMatrix('', rr.matrix || rr.m || rr.rows || rr.result);
          rNote('行最简形：每个主元都是 1，且主元所在列的其他元素都是 0。');
          rSteps('行变换过程', rr.steps || []);
        }
        break;
      }
      case 'solve': {
        var sol = LA.solve(A, b);
        rTitle('解 Ax = b');
        rSub('线性方程组 · ' + n + ' 个方程 · ' + (A[0] ? A[0].length : 0) + ' 个未知数' + (symbol ? '（含参数）' : ''));
        if (sol.status === 'unique') {
          rNote('唯一解：秩 = 未知数个数。');
          rLabel('x =');
          rMatrix('', sol.solution.map(function (v) { return [v]; }));
        } else if (sol.status === 'infinite') {
          rNote('有无穷多解：秩小于未知数个数。');
          if (sol.particular) {
            rLabel('特解 =');
            rMatrix('', sol.particular.map(function (v) { return [v]; }));
          }
        } else {
          rNote('无解：系数矩阵的秩小于增广矩阵的秩。', true);
        }
        if (sol.cases && sol.cases.length) {
          sol.cases.forEach(function (c) {
            rNote(c.text || ('当 ' + c.param + ' = ' + c.value + ' 时：' + c.result));
          });
        }
        rSteps('行变换过程', sol.steps || []);
        break;
      }
      case 'augrref': {
        var nAug = A[0] ? A[0].length : 0;
        var augM = A.map(function (row, i) { return row.concat([b[i][0]]); });
        var rr2 = LA.rref(augM);
        var resM = rr2.matrix || rr2.m || rr2;
        var zeroRows = 0, conflict = false;
        for (var zi2 = 0; zi2 < resM.length; zi2++) {
          var allZero = true;
          for (var zj = 0; zj < nAug; zj++) { if (!isZeroVal(resM[zi2][zj])) { allZero = false; break; } }
          if (allZero) {
            zeroRows++;
            if (!isZeroVal(resM[zi2][nAug])) conflict = true;
          }
        }
        var rk = LA.rank(A);
        rTitle('[A|b] 的行最简形');
        rSub('增广矩阵 · ' + augM.length + '×' + (nAug + 1));
        rLabel('');
        rMatrix('', resM, nAug);
        if (conflict) {
          rNote('出现 0 = 非零数 的行，方程组无解。', true);
        } else if (rk === nAug) {
          rNote('秩 = 未知数个数 = ' + nAug + '，方程组有唯一解（最简形右列就是解）。');
        } else {
          rNote('秩 = ' + rk + ' < 未知数个数 ' + nAug + '，方程组有无穷多解，有 ' + (nAug - rk) + ' 个自由变量。');
        }
        rNote('竖线左边是系数，右边是常数项；竖线位置对应原来的未知数个数。');
        rSteps('[A|b] 的行变换', rr2.steps || []);
        break;
      }
      case 'nullspace': {
        var ns = LA.nullspace(A);
        var cols = ns.cols || (A[0] ? A[0].length : 0);
        rTitle('Ax = 0 的解空间');
        rSub('零空间 · ' + cols + ' 个未知数' + (ns.generic ? '（含参数）' : ''));
        rNote('rank(A) = ' + ns.rank + '，未知数 ' + cols + ' 个，解空间维数 = ' + cols + ' − ' + ns.rank + ' = ' + ns.nullity + '。');
        if (!ns.basis || !ns.basis.length) {
          rNote('只有零解：x = 0 是唯一解，A 的列向量线性无关。');
          var zero = [];
          for (var zi = 0; zi < cols; zi++) zero.push([LA.parseCell('0')]);
          rLabel('x =');
          rMatrix('', zero);
        } else {
          rNote(ns.nullity === 1
            ? '基础解系（1 个向量，所有解都是它的倍数）：'
            : '基础解系（' + ns.nullity + ' 个向量，两两线性无关）：');
          ns.basis.forEach(function (vec, i) {
            rLabel('ξ' + sub(i + 1) + ' =');
            rMatrix('', vec.map(function (v) { return [v]; }));
          });
          var names = [];
          for (var ti = 0; ti < ns.basis.length; ti++) names.push('t' + sub(ti + 1) + 'ξ' + sub(ti + 1));
          rNote('通解：x = ' + names.join(' + ') + '，其中 t 是任意实数。');
          if (ns.freeCols && ns.freeCols.length) {
            rNote('自由变量在第 ' + ns.freeCols.map(function (j) { return j + 1; }).join('、') + ' 列。');
          }
          if (ns.generic) {
            rNote('按参数一般取值计算：消元时除过含参数的主元，假设它不为 0。参数取特殊值时秩会掉，解空间会变大。');
          }
        }
        rSteps('A 的行变换', ns.steps || []);
        break;
      }
      case 'param': {
        var info = LA.findParam(A);
        rTitle('解 |A| = 0');
        rSub('求使 A 奇异的参数 · ' + n + '×' + m);
        rLabel('|A| =');
        rScalar(fmtValue(info.det));
        if (info.factoredText) rNote('因式分解：' + info.factoredText);
        var paramName = (info.params && info.params.length === 1) ? info.params[0] : 'a';
        if (info.values && info.values.length) {
          rNote('令 |A| = 0，解得：' + info.values.map(function (v) {
            return paramName + ' = ' + fmtValue(v);
          }).join('、'));
          rNote('在这些取值下 A 不可逆（奇异矩阵）；取其他值时 A 可逆。');
        } else {
          rNote('这个 |A| 没有随参数变化的零点（或者不该含参数）。', true);
        }
        break;
      }
      case 'eigen': {
        var eg = LA.eigen(A);
        rTitle('特征值 / 特征向量');
        rSub('特征值 · ' + n + '×' + m);
        var vals = eg.values || [];
        var vecs = eg.vectors || [];
        for (var i = 0; i < vals.length; i++) {
          rLabel('λ' + sub(i + 1) + ' =');
          rScalar(numText(vals[i]) + (state.decimal ? '' : ''));
          if (vecs[i]) {
            rMatrix('对应特征向量：', vecs[i].map(function (x) { return [x]; }));
          }
        }
        break;
      }
      case 'lu': {
        var lu = LA.lu(A);
        rTitle('LU 分解');
        rSub('A = P·L·U · ' + n + '×' + m);
        rMatrix('P（置换矩阵）', lu.P);
        rMatrix('L（单位下三角）', lu.L);
        rMatrix('U（上三角）', lu.U);
        break;
      }
      case 'qr': {
        var qr = LA.qr(A);
        var Q = Array.isArray(qr) ? qr[0] : qr.Q;
        var R = Array.isArray(qr) ? qr[1] : qr.R;
        rTitle('QR 分解');
        rSub('A = Q·R · ' + n + '×' + m);
        rMatrix('Q（列正交）', Q);
        rMatrix('R（上三角）', R);
        break;
      }
      case 'svd': {
        var sv = LA.svd(A);
        var S = sv.singular_values || sv.S || [];
        rTitle('SVD 分解');
        rSub('A = U·Σ·Vᵀ · ' + n + '×' + m);
        rLabel('奇异值');
        rScalar(S.map(function (x) { return numText(x); }).join('、'));
        if (sv.U) rMatrix('U', sv.U);
        if (sv.S) rMatrix('Σ', sv.S);
        if (sv.Vt) rMatrix('Vᵀ', sv.Vt);
        break;
      }
      default:
        throw new Error('未知的运算：' + op);
    }

    if (state.decimal) {
      applyDecimal();
    }
  }

  var SUBS = ['₁','₂','₃','₄','₅','₆','₇','₈','₉'];
  function sub(n) { return SUBS[n - 1] || ('_' + n); }

  function applyDecimal() {
    // 已按 decimal 渲染；保留钩子，切换小数时重算
  }

  function copyResult() {
    var text = els.result.innerText.trim();
    if (!text) { toast('还没有结果可以复制'); return; }
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(function () {
        toast('已复制到剪贴板');
      }, function () { toast('复制失败，长按选中文本试试'); });
    } else {
      toast('这个环境不支持直接复制，长按选中文本试试');
    }
  }

  // ---------- 启动 ----------
  function handleBack() {
    if (!els.helpModal.hidden) {
      els.helpModal.hidden = true;
      return true;
    }
    return false;
  }

  function init() {
    els.grid = $('grid');
    els.result = $('result');
    els.toast = $('toast');
    els.quickInput = $('quickInput');
    els.helpModal = $('helpModal');

    state.a.cells = resizeCells([], 3, 3);
    state.b.cells = resizeCells([], 3, 3);
    state.bvec.cells = resizeCells([], 3, 1);

    renderOps();
    renderGrid();
    emptyResult();

    var tabs = document.querySelectorAll('.seg-btn');
    for (var i = 0; i < tabs.length; i++) {
      tabs[i].addEventListener('click', function (e) {
        setTab(e.currentTarget.dataset.target);
      });
    }

    $('fillBtn').addEventListener('click', fillFromQuick);
    els.quickInput.addEventListener('keydown', function (e) {
      if (e.key === 'Enter') { e.preventDefault(); fillFromQuick(); }
    });

    $('clearBtn').addEventListener('click', clearCurrent);
    $('copyBtn').addEventListener('click', copyResult);

    var steps = document.querySelectorAll('.step');
    for (var s = 0; s < steps.length; s++) {
      steps[s].addEventListener('click', function (e) {
        stepSize(e.currentTarget.dataset.size, +e.currentTarget.dataset.delta);
      });
    }

    $('decChk').addEventListener('change', function (e) {
      state.decimal = e.target.checked;
      if (state.lastOp) runWithFeedback(state.lastOp);
    });

    $('helpBtn').addEventListener('click', function () { els.helpModal.hidden = false; });
    $('helpClose').addEventListener('click', function () { els.helpModal.hidden = true; });
    els.helpModal.addEventListener('click', function (e) {
      if (e.target === els.helpModal) els.helpModal.hidden = true;
    });

    window.App = window.App || {};
    window.App.handleBack = handleBack;
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
