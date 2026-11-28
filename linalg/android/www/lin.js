/*!
 * 线代计算器 · 数学内核（JavaScript 无依赖移植）
 * ---------------------------------------------------------------------------
 * 移植自 PC 版的 linalg_core.py（精确分数 + 数值分解）与 symbolic.py
 * （多变量多项式 / 有理函数 + 含参数线代）。
 *
 * 约定：
 *   · 分数是普通对象 {kind:'frac', n:BigInt, d:BigInt}（d > 0、已约分）。
 *   · 符号是普通对象 {kind:'sym', num:Poly, den:Poly}，
 *     其中 Poly = {kind:'poly', terms:[{m:[[名字, 次数], ...], c:分数}, ...]}。
 *   · 矩阵是二维数组，元素是上面两种普通对象之一。
 *   · 所有错误都是 LA.Error（中文消息，可直接展示）。
 *   · 不依赖任何第三方库，不使用 import/export/fetch。
 * ---------------------------------------------------------------------------
 */
(function () {
  'use strict';

  var MAX_SIZE = 8;

  /* =========================================================================
   * 错误
   * ========================================================================= */

  class LAError extends Error {
    constructor(message) {
      super(message);
      this.name = 'LAError';
    }
  }

  const LA = {};
  LA.Error = LAError;
  LA.LAError = LAError;
  LA.MAX_SIZE = MAX_SIZE;
  LA.version = '1.0.0';

  function fail(msg) {
    throw new LAError(msg);
  }

  /* =========================================================================
   * BigInt 小工具
   * ========================================================================= */

  function bAbs(x) {
    return x < 0n ? -x : x;
  }

  function bGcd(a, b) {
    a = bAbs(a);
    b = bAbs(b);
    while (b) {
      const t = a % b;
      a = b;
      b = t;
    }
    return a || 1n;
  }

  function bSign(x) {
    return x < 0n ? -1 : x > 0n ? 1 : 0;
  }

  function bSqrtFloor(n) {
    if (n < 0n) fail('负数不能开平方。');
    if (n < 2n) return n;
    let x = n;
    let y = (x + 1n) / 2n;
    while (y < x) {
      x = y;
      y = (x + n / x) / 2n;
    }
    return x;
  }

  /* =========================================================================
   * 分数（BigInt 有理数）
   * ========================================================================= */

  class Frac {
    constructor(n, d) {
      n = BigInt(n);
      d = d === undefined ? 1n : BigInt(d);
      if (d === 0n) fail('分母不能为 0。');
      if (d < 0n) {
        n = -n;
        d = -d;
      }
      if (n === 0n) {
        this.n = 0n;
        this.d = 1n;
        return;
      }
      const g = bGcd(n, d);
      if (g !== 1n) {
        n /= g;
        d /= g;
      }
      this.n = n;
      this.d = d;
    }

    static fromNumber(x) {
      if (typeof x === 'bigint') return new Frac(x, 1n);
      x = Number(x);
      if (!Number.isFinite(x)) fail('“' + x + '”不是合法数字。');
      if (Number.isInteger(x) && Math.abs(x) <= Number.MAX_SAFE_INTEGER) {
        return new Frac(BigInt(x), 1n);
      }
      return fracFromString(String(x));
    }

    static fromString(s) {
      return fracFromString(s);
    }

    add(o) {
      return new Frac(this.n * o.d + o.n * this.d, this.d * o.d);
    }

    sub(o) {
      return new Frac(this.n * o.d - o.n * this.d, this.d * o.d);
    }

    mul(o) {
      return new Frac(this.n * o.n, this.d * o.d);
    }

    div(o) {
      if (o.n === 0n) fail('分母不能为 0。');
      return new Frac(this.n * o.d, this.d * o.n);
    }

    inv() {
      if (this.n === 0n) fail('分母不能为 0。');
      return new Frac(this.d, this.n);
    }

    neg() {
      return new Frac(-this.n, this.d);
    }

    abs() {
      return new Frac(bAbs(this.n), this.d);
    }

    isZero() {
      return this.n === 0n;
    }

    isOne() {
      return this.n === 1n && this.d === 1n;
    }

    eq(o) {
      return this.n === o.n && this.d === o.d;
    }

    cmp(o) {
      const a = this.n * o.d;
      const b = o.n * this.d;
      return a < b ? -1 : a > b ? 1 : 0;
    }

    sign() {
      return this.n < 0n ? -1 : this.n > 0n ? 1 : 0;
    }

    powInt(k) {
      k = Number(k);
      if (!Number.isInteger(k)) fail('指数必须是整数。');
      if (k < 0) return this.inv().powInt(-k);
      let out = new Frac(1n, 1n);
      let base = this;
      while (k > 0) {
        if (k & 1) out = out.mul(base);
        base = base.mul(base);
        k >>= 1;
      }
      return out;
    }

    toNumber() {
      return Number(this.n) / Number(this.d);
    }
  }

  const F_ZERO = new Frac(0n, 1n);
  const F_ONE = new Frac(1n, 1n);
  const F_MINUS_ONE = new Frac(-1n, 1n);

  function fpow(a, k) {
    return a.powInt(k);
  }

  function invalidNumber(s) {
    return new LAError('“' + s + '”不是合法数字。可以输入 3、-2.5、1/2 这样的写法。');
  }

  /* 解析整数 / 小数 / 分数 / 科学计数法字符串（不带符号由调用方处理也行）。 */
  function fracFromString(raw) {
    let s = String(raw).trim();
    s = s.replace(/[−–—]/g, '-').replace(/[,，\s]/g, '');
    if (!s) return F_ZERO;

    let m = /^([+-]?\d+)\/([+-]?\d+)$/.exec(s);
    if (m) {
      if (BigInt(m[2]) === 0n) throw invalidNumber(s);
      return new Frac(BigInt(m[1]), BigInt(m[2]));
    }

    m = /^([+-]?)(\d*)(?:\.(\d*))?(?:[eE]([+-]?\d+))?$/.exec(s);
    if (!m || (m[2] === '' && (m[3] === undefined || m[3] === ''))) {
      throw invalidNumber(s);
    }
    const sign = m[1] === '-' ? -1n : 1n;
    const intPart = m[2] || '';
    const fracPart = m[3] || '';
    const expPart = m[4] === undefined ? 0 : parseInt(m[4], 10);
    if (!intPart && !fracPart) throw invalidNumber(s);
    let n = BigInt((intPart + fracPart) || '0') * sign;
    let d = 10n ** BigInt(fracPart.length);
    if (expPart > 0) n *= 10n ** BigInt(expPart);
    else if (expPart < 0) d *= 10n ** BigInt(-expPart);
    return new Frac(n, d);
  }

  function coefText(c) {
    return c.d === 1n ? c.n.toString() : c.n.toString() + '/' + c.d.toString();
  }

  function coefTextPretty(c) {
    return coefText(c).replace(/-/g, '−');
  }

  function plainFrac(f) {
    return { kind: 'frac', n: f.n, d: f.d };
  }

  /* =========================================================================
   * 多变量多项式
   * ========================================================================= */

  function cmpStr(a, b) {
    return a < b ? -1 : a > b ? 1 : 0;
  }

  function compareMonoList(a, b) {
    const n = Math.min(a.length, b.length);
    for (let i = 0; i < n; i++) {
      const c = cmpStr(a[i][0], b[i][0]);
      if (c) return c;
      if (a[i][1] !== b[i][1]) return a[i][1] - b[i][1];
    }
    return a.length - b.length;
  }

  function normMono(m) {
    return m
      .filter((p) => p[1] > 0)
      .sort((x, y) => cmpStr(x[0], y[0]));
  }

  function monoKey(m) {
    return m.map((p) => p[0] + '^' + p[1]).join('*');
  }

  function expOf(m, name) {
    for (let i = 0; i < m.length; i++) if (m[i][0] === name) return m[i][1];
    return 0;
  }

  function monoTotal(m) {
    let s = 0;
    for (let i = 0; i < m.length; i++) s += m[i][1];
    return s;
  }

  class Poly {
    constructor() {
      this.t = new Map();
    }

    static zero() {
      return new Poly();
    }

    static one() {
      const p = new Poly();
      p.t.set('', { m: [], c: F_ONE });
      return p;
    }

    static fromConst(c) {
      const p = new Poly();
      if (!c.isZero()) p.t.set('', { m: [], c: c });
      return p;
    }

    static symbol(name) {
      const p = new Poly();
      p.t.set(name + '^1', { m: [[name, 1]], c: F_ONE });
      return p;
    }

    static fromList(list) {
      const p = new Poly();
      for (const item of list) {
        p._addTerm(item.m, item.c);
      }
      return p;
    }

    _addTerm(m, c) {
      if (c.isZero()) return;
      m = normMono(m);
      const key = monoKey(m);
      const old = this.t.get(key);
      const v = old ? old.c.add(c) : c;
      if (v.isZero()) this.t.delete(key);
      else this.t.set(key, { m: m, c: v });
    }

    clone() {
      const p = new Poly();
      for (const [k, v] of this.t) p.t.set(k, { m: v.m, c: v.c });
      return p;
    }

    isZero() {
      return this.t.size === 0;
    }

    isConst() {
      for (const k of this.t.keys()) if (k !== '') return false;
      return true;
    }

    constant() {
      const v = this.t.get('');
      return v ? v.c : F_ZERO;
    }

    symbols() {
      const out = new Set();
      for (const term of this.t.values()) {
        for (const p of term.m) out.add(p[0]);
      }
      return out;
    }

    totalDegree() {
      let d = 0;
      for (const term of this.t.values()) d = Math.max(d, monoTotal(term.m));
      return d;
    }

    degreeOf(name) {
      let d = 0;
      for (const term of this.t.values()) d = Math.max(d, expOf(term.m, name));
      return d;
    }

    eval(subs) {
      let total = F_ZERO;
      for (const term of this.t.values()) {
        let v = term.c;
        for (const p of term.m) v = v.mul(fpow(subs[p[0]], p[1]));
        total = total.add(v);
      }
      return total;
    }

    /* 把多项式当成 name 的一元多项式，返回 0..最高次 的 Poly 系数。 */
    coeffsOf(name) {
      const deg = this.degreeOf(name);
      const out = [];
      for (let i = 0; i <= deg; i++) out.push(new Poly());
      for (const term of this.t.values()) {
        const e = expOf(term.m, name);
        const rest = term.m.filter((p) => p[0] !== name);
        out[e]._addTerm(rest, term.c);
      }
      return out;
    }

    add(other) {
      const out = this.clone();
      for (const term of other.t.values()) out._addTerm(term.m, term.c);
      return out;
    }

    neg() {
      const out = new Poly();
      for (const [k, term] of this.t) out.t.set(k, { m: term.m, c: term.c.neg() });
      return out;
    }

    sub(other) {
      return this.add(other.neg());
    }

    scale(c) {
      if (c.isZero()) return new Poly();
      const out = new Poly();
      for (const [k, term] of this.t) out.t.set(k, { m: term.m, c: term.c.mul(c) });
      return out;
    }

    mul(other) {
      const acc = new Map();
      for (const t1 of this.t.values()) {
        for (const t2 of other.t.values()) {
          const exps = new Map();
          for (const p of t1.m) exps.set(p[0], (exps.get(p[0]) || 0) + p[1]);
          for (const p of t2.m) exps.set(p[0], (exps.get(p[0]) || 0) + p[1]);
          const m = normMono(Array.from(exps.entries()));
          const key = monoKey(m);
          const c = t1.c.mul(t2.c);
          const old = acc.get(key);
          const v = old ? old.c.add(c) : c;
          if (v.isZero()) acc.delete(key);
          else acc.set(key, { m: m, c: v });
        }
      }
      const out = new Poly();
      for (const [k, v] of acc) out.t.set(k, v);
      return out;
    }

    powInt(k) {
      k = Number(k);
      if (!Number.isInteger(k)) fail('指数必须是整数。');
      if (k < 0) fail('多项式不能取负次幂。');
      let out = Poly.one();
      let base = this;
      while (k > 0) {
        if (k & 1) out = out.mul(base);
        base = base.mul(base);
        k >>= 1;
      }
      return out;
    }
  }

  function asPoly(v) {
    if (v instanceof Poly) return v;
    if (v instanceof Rat) {
      if (!v.d.isConst()) fail('这里需要一个整式，结果却是分式。');
      return v.n.scale(v.d.constant().inv());
    }
    if (v instanceof Frac) return Poly.fromConst(v);
    return Poly.fromConst(Frac.fromNumber(v));
  }

  /* =========================================================================
   * 有理函数 num/den
   * ========================================================================= */

  function leadCoef(p) {
    let best = null;
    for (const term of p.t.values()) {
      if (best === null) {
        best = term;
        continue;
      }
      const dt = monoTotal(term.m) - monoTotal(best.m);
      if (dt > 0) best = term;
      else if (dt === 0 && compareMonoList(term.m, best.m) > 0) best = term;
    }
    return best === null ? F_ZERO : best.c;
  }

  /* 两个多项式所有单项式的公共单项式部分（名字 -> 最小次数）。 */
  function monoIntersectionOfPoly(p) {
    let per = null;
    for (const term of p.t.values()) {
      const d = new Map(term.m);
      if (per === null) {
        per = d;
      } else {
        const nw = new Map();
        for (const [name, e] of per) {
          const f = d.get(name) || 0;
          const mn = Math.min(e, f);
          if (mn > 0) nw.set(name, mn);
        }
        per = nw;
      }
      if (per.size === 0) return new Map();
    }
    return per === null ? new Map() : per;
  }

  function monoGcd(a, b) {
    const ma = monoIntersectionOfPoly(a);
    if (ma.size === 0) return [];
    const mb = monoIntersectionOfPoly(b);
    if (mb.size === 0) return [];
    const out = [];
    for (const [name, e] of ma) {
      const f = mb.get(name) || 0;
      const mn = Math.min(e, f);
      if (mn > 0) out.push([name, mn]);
    }
    out.sort((x, y) => cmpStr(x[0], y[0]));
    return out;
  }

  function cancelMonomial(num, den) {
    const g = monoGcd(num, den);
    if (g.length === 0) return [num, den];
    const gd = new Map(g);
    const strip = (p) => {
      const list = [];
      for (const term of p.t.values()) {
        const d = new Map(term.m);
        for (const [name, e] of gd) {
          const v = (d.get(name) || 0) - e;
          if (v) d.set(name, v);
          else d.delete(name);
        }
        list.push({ m: Array.from(d.entries()), c: term.c });
      }
      return Poly.fromList(list);
    };
    return [strip(num), strip(den)];
  }

  /* 把多项式当成 name 的一元多项式，取有理系数；含其它变量则返回 null。 */
  function uCoeffs(p, name) {
    const out = [];
    for (const c of p.coeffsOf(name)) {
      if (!c.isConst()) return null;
      out.push(c.constant());
    }
    while (out.length && out[out.length - 1].isZero()) out.pop();
    return out;
  }

  function uTrim(c) {
    const out = c.slice();
    while (out.length && out[out.length - 1].isZero()) out.pop();
    return out;
  }

  function uDivMod(a, b) {
    a = uTrim(a);
    b = uTrim(b);
    if (b.length === 0) fail('除式为零多项式。');
    if (a.length < b.length) return [[], a];
    const r = a.slice();
    const q = [];
    for (let i = 0; i < a.length - b.length + 1; i++) q.push(F_ZERO);
    while (r.length >= b.length) {
      const shift = r.length - b.length;
      const coef = r[r.length - 1].div(b[b.length - 1]);
      q[shift] = coef;
      for (let i = 0; i < b.length; i++) {
        r[shift + i] = r[shift + i].sub(coef.mul(b[i]));
      }
      const trimmed = uTrim(r);
      r.length = 0;
      for (const v of trimmed) r.push(v);
      if (r.length === 0) break;
    }
    return [uTrim(q), r];
  }

  function uGcd(a, b) {
    a = uTrim(a);
    b = uTrim(b);
    while (b.length) {
      const qr = uDivMod(a, b);
      a = b;
      b = qr[1];
    }
    if (a.length === 0) return [];
    const lead = a[a.length - 1];
    return a.map((x) => x.div(lead));
  }

  function polyFromU(coeffs, name) {
    const list = [];
    for (let i = 0; i < coeffs.length; i++) {
      if (!coeffs[i].isZero()) {
        list.push({ m: i === 0 ? [] : [[name, i]], c: coeffs[i] });
      }
    }
    return Poly.fromList(list);
  }

  /* 分子分母都是同一个变量的一元多项式时，约掉公因式。 */
  function cancelGcd(num, den) {
    const vars = new Set();
    for (const s of num.symbols()) vars.add(s);
    for (const s of den.symbols()) vars.add(s);
    if (vars.size !== 1) return [num, den];
    const name = vars.values().next().value;
    const na = uCoeffs(num, name);
    const da = uCoeffs(den, name);
    if (!na || !da || na.length === 0 || da.length === 0) return [num, den];
    const g = uGcd(na, da);
    if (g.length <= 1) return [num, den];
    const qn = uDivMod(na, g);
    const qd = uDivMod(da, g);
    if (qn[1].length || qd[1].length) return [num, den];
    return [polyFromU(qn[0], name), polyFromU(qd[0], name)];
  }

  class Rat {
    constructor(num, den) {
      num = asPoly(num);
      den = den === undefined ? Poly.one() : asPoly(den);
      if (den.isZero()) fail('分母不能为 0。');
      if (num.isZero()) {
        this.n = Poly.zero();
        this.d = Poly.one();
        return;
      }
      const mc = cancelMonomial(num, den);
      const gc = cancelGcd(mc[0], mc[1]);
      num = gc[0];
      den = gc[1];
      if (den.isConst()) {
        const c = den.constant();
        num = num.scale(c.inv());
        den = Poly.one();
      }
      if (leadCoef(den).sign() < 0) {
        num = num.neg();
        den = den.neg();
      }
      this.n = num;
      this.d = den;
    }

    static zero() {
      return new Rat(Poly.zero(), Poly.one());
    }

    static one() {
      return new Rat(Poly.one(), Poly.one());
    }

    isZero() {
      return this.n.isZero();
    }

    isConst() {
      return this.d.isConst() && this.n.isConst();
    }

    const() {
      return this.n.constant().div(this.d.constant());
    }

    symbols() {
      const out = new Set();
      for (const s of this.n.symbols()) out.add(s);
      for (const s of this.d.symbols()) out.add(s);
      return out;
    }

    eval(subs) {
      return this.n.eval(subs).div(this.d.eval(subs));
    }

    add(other) {
      other = asRat(other);
      const num = this.n.mul(other.d).add(other.n.mul(this.d));
      if (num.isZero()) return Rat.zero();
      return new Rat(num, this.d.mul(other.d));
    }

    neg() {
      return new Rat(this.n.neg(), this.d);
    }

    sub(other) {
      return this.add(asRat(other).neg());
    }

    mul(other) {
      other = asRat(other);
      if (this.isZero() || other.isZero()) return Rat.zero();
      return new Rat(this.n.mul(other.n), this.d.mul(other.d));
    }

    div(other) {
      other = asRat(other);
      if (other.isZero()) fail('不能除以 0。');
      return new Rat(this.n.mul(other.d), this.d.mul(other.n));
    }

    powInt(k) {
      k = Number(k);
      if (!Number.isInteger(k)) fail('指数必须是整数。');
      if (k < 0) {
        return new Rat(this.d.powInt(-k), this.n.powInt(-k));
      }
      return new Rat(this.n.powInt(k), this.d.powInt(k));
    }
  }

  function asRat(v) {
    if (v instanceof Rat) return v;
    if (v instanceof Poly) return new Rat(v);
    if (v instanceof Frac) return new Rat(Poly.fromConst(v));
    return new Rat(Poly.fromConst(Frac.fromNumber(v)));
  }

  const SUPER = {
    '0': '⁰',
    '1': '¹',
    '2': '²',
    '3': '³',
    '4': '⁴',
    '5': '⁵',
    '6': '⁶',
    '7': '⁷',
    '8': '⁸',
    '9': '⁹',
  };

  function powText(name, e) {
    if (e === 1) return name;
    let sup = '';
    for (const ch of String(e)) sup += SUPER[ch] !== undefined ? SUPER[ch] : '^' + e;
    return name + sup;
  }

  function sortedMonomials(p, order) {
    const arr = Array.from(p.t.values());
    arr.sort((x, y) => {
      if (order && order.length) {
        for (const name of order) {
          const dx = expOf(x.m, name);
          const dy = expOf(y.m, name);
          if (dx !== dy) return dy - dx;
        }
      }
      const tx = monoTotal(x.m);
      const ty = monoTotal(y.m);
      if (tx !== ty) return ty - tx;
      return compareMonoList(x.m, y.m);
    });
    return arr;
  }

  function polyStr(p, order) {
    if (p.isZero()) return '0';
    const monomials = sortedMonomials(p, order);
    const parts = [];
    for (const term of monomials) {
      const c = term.c;
      const sign = c.sign() < 0 ? '-' : '+';
      const mag = c.abs();
      let body = '';
      for (const pp of term.m) body += powText(pp[0], pp[1]);
      let piece;
      if (body) {
        if (mag.isOne()) piece = body;
        else if (mag.d === 1n) piece = mag.n.toString() + body;
        else piece = '(' + coefText(mag) + ')' + body;
        piece = sign + piece;
      } else {
        piece = sign + coefText(mag);
      }
      parts.push(piece);
    }
    let text = parts.join('');
    if (text.startsWith('+')) text = text.slice(1);
    return text.replace(/-/g, '−');
  }

  function ratStr(r) {
    if (r.d.isConst()) {
      if (r.n.isConst()) return coefTextPretty(r.const());
      return polyStr(r.n);
    }
    let top = polyStr(r.n);
    if (r.n.t.size > 1) top = '(' + top + ')';
    let bottom = polyStr(r.d);
    if (r.d.t.size > 1) bottom = '(' + bottom + ')';
    return top + '/' + bottom;
  }

  /* =========================================================================
   * 显示
   * ========================================================================= */

  function fmtFloat(x, nd) {
    x = Number(x);
    nd = nd === undefined ? 6 : nd;
    if (Number.isNaN(x)) return 'NaN';
    if (!Number.isFinite(x)) return x > 0 ? '∞' : '−∞';
    if (Math.abs(x) < 5e-13) return '0';
    const rounded = Math.round(x);
    if (Math.abs(x - rounded) < 1e-12) return String(rounded);
    let s = x.toFixed(nd);
    s = s.replace(/0+$/, '').replace(/\.$/, '');
    if (s === '' || s === '-0') return '0';
    return s.replace(/-/g, '−');
  }

  function fmtComplex(z, nd) {
    const re = Number(z.re);
    const im = Number(z.im);
    if (Math.abs(im) < 1e-9) return fmtFloat(re, nd);
    const ims = fmtFloat(Math.abs(im), nd);
    if (Math.abs(re) < 1e-9) return (im < 0 ? '−' : '') + ims + 'i';
    return fmtFloat(re, nd) + ' ' + (im < 0 ? '−' : '+') + ' ' + ims + 'i';
  }

  function fmt(v) {
    if (v instanceof Rat) return ratStr(v);
    if (v instanceof Frac) return coefTextPretty(v);
    if (typeof v === 'bigint') return v.toString();
    if (typeof v === 'number') return fmtFloat(v);
    if (typeof v === 'string') return v;
    if (v && typeof v === 'object') {
      if (v.kind === 'frac') return coefTextPretty(new Frac(v.n, v.d));
      if (v.kind === 'sym') {
        return ratStr(new Rat(polyFromPlain(v.num), polyFromPlain(v.den)));
      }
      if (typeof v.n === 'bigint' && typeof v.d === 'bigint') {
        return coefTextPretty(new Frac(v.n, v.d));
      }
      if (typeof v.re === 'number' && typeof v.im === 'number') return fmtComplex(v);
    }
    return String(v);
  }

  function fmtMatrix(M) {
    return M.map((row) => row.map((v) => fmt(v)));
  }

  /* =========================================================================
   * 普通对象 <-> 内部对象
   * ========================================================================= */

  function plainPoly(p) {
    const terms = [];
    const keys = Array.from(p.t.keys()).sort();
    for (const key of keys) {
      const term = p.t.get(key);
      terms.push({
        m: term.m.map((q) => [q[0], q[1]]),
        c: plainFrac(term.c),
      });
    }
    return { kind: 'poly', terms: terms };
  }

  function polyFromPlain(p) {
    if (!p || p.kind !== 'poly' || !Array.isArray(p.terms)) return Poly.zero();
    const list = [];
    for (const term of p.terms) {
      const m = (term.m || []).map((q) => [q[0], q[1]]);
      const c = term.c && term.c.kind === 'frac'
        ? new Frac(term.c.n, term.c.d)
        : new Frac(term.c.n, term.c.d);
      list.push({ m: m, c: c });
    }
    return Poly.fromList(list);
  }

  function plainSym(r) {
    return { kind: 'sym', num: plainPoly(r.n), den: plainPoly(r.d) };
  }

  function plainScalar(v) {
    if (v instanceof Frac) return plainFrac(v);
    if (v instanceof Rat) {
      return v.isConst() ? plainFrac(v.const()) : plainSym(v);
    }
    if (typeof v === 'number' || typeof v === 'bigint') {
      return plainFrac(Frac.fromNumber(v));
    }
    return v;
  }

  function plainMatrix(M) {
    return M.map((row) => row.map((v) => plainScalar(v)));
  }

  function plainRoots(info) {
    return {
      name: info.name,
      values: info.values.map((v) => plainFrac(v)),
      approx: info.approx.map((z) => ({ re: z.re, im: z.im })),
      degree: info.degree,
    };
  }

  function plainFactored(f) {
    if (!f) return null;
    return {
      const: plainFrac(f.const),
      factors: f.factors.map((x) => ({ root: plainFrac(x.root), mult: x.mult })),
    };
  }

  function plainToInternal(v) {
    if (v && v.kind === 'frac') return new Frac(v.n, v.d);
    if (v && v.kind === 'sym') return new Rat(polyFromPlain(v.num), polyFromPlain(v.den));
    if (v && typeof v.n === 'bigint' && typeof v.d === 'bigint') {
      return new Frac(v.n, v.d);
    }
    fail('矩阵里的元素必须是数字或参数表达式。');
  }

  function toInternal(v) {
    if (v instanceof Frac || v instanceof Rat) return v;
    if (typeof v === 'number' || typeof v === 'bigint') return Frac.fromNumber(v);
    if (typeof v === 'string') return plainToInternal(parseCell(v));
    if (v && typeof v === 'object') {
      if (v.kind === 'frac' || v.kind === 'sym' ||
          (typeof v.n === 'bigint' && typeof v.d === 'bigint')) {
        return plainToInternal(v);
      }
    }
    fail('矩阵里的元素必须是数字或参数表达式。');
  }

  function isSymbolic(v) {
    return v instanceof Rat && !v.isConst();
  }

  function matrixHasSymbol(M) {
    for (const row of M) for (const v of row) if (isSymbolic(v)) return true;
    return false;
  }

  /* =========================================================================
   * 解析单元格：3 / -2.5 / 1/2 / a / k / λ / a^2-3a+2 / k(a+b)
   * ========================================================================= */

  var GREEK_LETTERS = {
    alpha: 'α', beta: 'β', gamma: 'γ', delta: 'δ', epsilon: 'ε',
    varepsilon: 'ε', zeta: 'ζ', eta: 'η', theta: 'θ', vartheta: 'θ',
    iota: 'ι', kappa: 'κ', lambda: 'λ', mu: 'μ', nu: 'ν', xi: 'ξ',
    omicron: 'ο', pi: 'π', varpi: 'π', rho: 'ρ', varrho: 'ρ',
    sigma: 'σ', varsigma: 'ς', tau: 'τ', upsilon: 'υ', phi: 'φ',
    varphi: 'φ', chi: 'χ', psi: 'ψ', omega: 'ω',
    Gamma: 'Γ', Delta: 'Δ', Theta: 'Θ', Lambda: 'Λ', Xi: 'Ξ',
    Pi: 'Π', Sigma: 'Σ', Upsilon: 'Υ', Phi: 'Φ', Psi: 'Ψ', Omega: 'Ω',
  };

  var SYMBOL_SET = new Set('abcdefghijklmnopqrstuvwxyz'.split('')
    .concat(['λ'], Object.keys(GREEK_LETTERS).map((k) => GREEK_LETTERS[k])));

  /* LaTeX 里这些命令是纯排版用途，直接丢掉。 */
  var LATEX_DROP = new Set(['left', 'right', 'big', 'Big', 'bigg', 'Bigg',
    'displaystyle', 'textstyle', 'limits', 'nolimits']);

  function readGroup(s, i) {
    while (i < s.length && (s[i] === ' ' || s[i] === '\t')) i++;
    if (i >= s.length) return ['', i];
    if (s[i] !== '{') return [s[i], i + 1];
    let depth = 0;
    const start = i + 1;
    while (i < s.length) {
      if (s[i] === '{') {
        depth++;
      } else if (s[i] === '}') {
        depth--;
        if (depth === 0) return [s.slice(start, i), i + 1];
      }
      i++;
    }
    fail('花括号没有配对，检查一下 \\frac 或上标里的 { }。');
  }

  function latexToPlain(text) {
    let s = String(text == null ? '' : text).trim();
    if (s.length >= 2 && s[0] === '$' && s[s.length - 1] === '$') s = s.slice(1, -1);
    const out = [];
    let i = 0;
    while (i < s.length) {
      const ch = s[i];
      if (ch === '\\' && i + 1 < s.length) {
        let j = i + 1;
        let name = '';
        while (j < s.length && /[A-Za-z]/.test(s[j])) {
          name += s[j];
          j++;
        }
        if (!name) {
          i += 1;
          continue;
        }
        if (LATEX_DROP.has(name)) {
          while (j < s.length && s[j] === ' ') j++;
          i = j;
          continue;
        }
        if (name === 'frac') {
          let g = readGroup(s, j);
          const num = g[0];
          j = g[1];
          g = readGroup(s, j);
          const den = g[0];
          j = g[1];
          out.push('((' + latexToPlain(num) + ')/(' + latexToPlain(den) + '))');
          i = j;
          continue;
        }
        if (name === 'sqrt') {
          readGroup(s, j);
          fail('暂时不支持 \\sqrt：把根号换成 0.5 次方或小数。');
        }
        if (name === 'cdot' || name === 'times') {
          out.push('*');
        } else if (name === 'div') {
          out.push('/');
        } else if (Object.prototype.hasOwnProperty.call(GREEK_LETTERS, name)) {
          out.push(GREEK_LETTERS[name]);
        } else {
          fail('不认识 LaTeX 命令 \\' + name + '。');
        }
        i = j;
        continue;
      }
      if (ch === '^') {
        let j = i + 1;
        if (j < s.length && s[j] === '{') {
          const g = readGroup(s, j);
          const inner = latexToPlain(g[0]).trim();
          j = g[1];
          out.push(/^\d+$/.test(inner) ? '^' + inner : '^(' + inner + ')');
          i = j;
          continue;
        }
        out.push('^');
        i += 1;
        continue;
      }
      if (ch === '{') {
        const g = readGroup(s, i);
        out.push('(' + latexToPlain(g[0]) + ')');
        i = g[1];
        continue;
      }
      if (/\s/.test(ch)) {
        i++;
        continue;
      }
      out.push(ch);
      i++;
    }
    return out.join('');
  }

  function normText(text) {
    let s = String(text == null ? '' : text).trim();
    s = s
      .replace(/[−－]/g, '-')
      .replace(/[×·]/g, '*')
      .replace(/[÷／]/g, '/')
      .replace(/[（]/g, '(')
      .replace(/[）]/g, ')')
      .replace(/＋/g, '+')
      .replace(/[,，]/g, '');
    return s;
  }

  var TOKEN_RE = /\s*(\d+\.?\d*|\.\d+|[a-zA-Z\u0370-\u03FF]|\*\*|[+\-*/^()])/y;

  function tokenize(s) {
    const tokens = [];
    let pos = 0;
    while (pos < s.length) {
      TOKEN_RE.lastIndex = pos;
      const m = TOKEN_RE.exec(s);
      if (!m) fail('看不懂“' + s + '”里的第 ' + (pos + 1) + ' 个字符。');
      tokens.push(m[1]);
      pos = TOKEN_RE.lastIndex;
    }
    return tokens;
  }

  function toFractionToken(text) {
    if (text.indexOf('.') >= 0) {
      const parts = text.split('.');
      let whole = parts[0];
      let frac = parts[1] === undefined ? '' : parts[1];
      if (!whole) whole = '0';
      if (!frac) frac = '0';
      const digits = partDigits(text);
      return new Frac(BigInt(whole + frac), 10n ** BigInt(digits));
    }
    return new Frac(BigInt(text), 1n);
  }

  function partDigits(text) {
    const i = text.indexOf('.');
    return i < 0 ? 0 : text.length - i - 1;
  }

  class Parser {
    constructor(tokens) {
      this.toks = tokens;
      this.i = 0;
    }

    peek() {
      return this.i < this.toks.length ? this.toks[this.i] : null;
    }

    take() {
      const tok = this.peek();
      this.i++;
      return tok;
    }

    expect(tok) {
      const got = this.take();
      if (got !== tok) fail('表达式里少了“' + tok + '”。');
    }

    expr() {
      let node = this.term();
      while (this.peek() === '+' || this.peek() === '-') {
        const op = this.take();
        const rhs = this.term();
        node = op === '+' ? node.add(rhs) : node.sub(rhs);
      }
      return node;
    }

    term() {
      let node = this.factor();
      for (;;) {
        const tok = this.peek();
        if (tok === '*' || tok === '/') {
          this.take();
          const rhs = this.factor();
          node = tok === '*' ? node.mul(rhs) : node.div(rhs);
        } else if (tok !== null && startsFactor(tok) && !isExcluded(tok)) {
          const rhs = this.factor();
          node = node.mul(rhs);
        } else {
          break;
        }
      }
      return node;
    }

    factor() {
      let base = this.unary();
      if (this.peek() === '^' || this.peek() === '**') {
        this.take();
        const tok = this.take();
        if (tok === null || !/^\d+$/.test(tok)) fail('指数只能是 0 到 9 的整数。');
        const k = parseInt(tok, 10);
        if (k > 9) fail('指数太大了，最多 9 次。');
        base = base.powInt(k);
      }
      return base;
    }

    unary() {
      const tok = this.peek();
      if (tok === '+') {
        this.take();
        return this.unary();
      }
      if (tok === '-') {
        this.take();
        return this.unary().neg();
      }
      return this.primary();
    }

    primary() {
      const tok = this.take();
      if (tok === null) fail('表达式不完整。');
      if (tok === '(') {
        const node = this.expr();
        this.expect(')');
        return node;
      }
      if (/^\d/.test(tok) || tok[0] === '.') {
        return new Rat(Poly.fromConst(toFractionToken(tok)));
      }
      if (/^[a-zA-Z\u0370-\u03FF]$/.test(tok)) {
        if (!SYMBOL_SET.has(tok)) {
          fail('暂不支持参数“' + tok + '”，可用的参数是 a–z 和 λ。');
        }
        return new Rat(Poly.symbol(tok));
      }
      fail('表达式里有无法识别的内容：“' + tok + '”。');
    }
  }

  function startsFactor(tok) {
    return /^\d/.test(tok) || tok === '(' || tok === '**' || /^[a-zA-Z\u0370-\u03FF]$/.test(tok);
  }

  function isExcluded(tok) {
    return tok === '+' || tok === '-' || tok === ')' || tok === '*' ||
      tok === '/' || tok === '^';
  }

  function parseCoreNumber(text) {
    let s = String(text == null ? '' : text).trim();
    s = s.replace(/[−–—]/g, '-').replace(/[,，\s]/g, '');
    if (!s) return F_ZERO;
    try {
      return fracFromString(s);
    } catch (e) {
      if (e instanceof LAError) throw invalidNumber(s);
      throw e;
    }
  }

  function parseCell(text) {
    const s = normText(latexToPlain(text));
    if (!s) return plainFrac(F_ZERO);
    const hasLetter = /[a-zA-Z\u0370-\u03FF]/.test(s);
    if (!hasLetter && s.indexOf('^') < 0 && s.indexOf('(') < 0) {
      return plainFrac(parseCoreNumber(s));
    }
    let node;
    try {
      node = new Parser(tokenize(s)).expr();
    } catch (e) {
      if (e instanceof LAError) throw e;
      throw new LAError('不能除以 0。');
    }
    if (node instanceof Rat) {
      if (node.isConst()) return plainFrac(node.const());
      return plainSym(node);
    }
    return plainScalar(node);
  }

  /* =========================================================================
   * 矩阵准备 / 校验
   * ========================================================================= */

  function prepMatrix(M, name) {
    if (!Array.isArray(M) || M.length === 0 || !Array.isArray(M[0]) || M[0].length === 0) {
      fail(name + ' 是空的，请先输入数字。');
    }
    const rows = M.length;
    const cols = M[0].length;
    for (const row of M) {
      if (!Array.isArray(row) || row.length !== cols) {
        fail(name + ' 的行长度不一致。');
      }
    }
    const out = [];
    for (const row of M) {
      const r = [];
      for (const v of row) r.push(toInternal(v));
      out.push(r);
    }
    return out;
  }

  function checkCoreSize(Mi) {
    if (Mi.length > MAX_SIZE || Mi[0].length > MAX_SIZE) fail('矩阵最大支持 8×8。');
  }

  function requireSquareCore(Mi, name) {
    checkCoreSize(Mi);
    const r = Mi.length;
    const c = Mi[0].length;
    if (r !== c) {
      fail(name + ' 是 ' + r + '×' + c + '，不是方阵，不能做这个运算。方阵要求行数 = 列数。');
    }
  }

  function requireSquareSym(Mi, what) {
    const r = Mi.length;
    const c = Mi[0].length;
    if (r !== c) {
      fail(what + '只对方阵有意义：现在这个矩阵是 ' + r + '×' + c + '。');
    }
  }

  function requireSameShapeSym(A, B, what) {
    if (A.length !== B.length || A[0].length !== B[0].length) {
      fail(what + '要求两个矩阵尺寸相同：A 是 ' + A.length + '×' + A[0].length +
        '，B 是 ' + B.length + '×' + B[0].length + '。');
    }
  }

  function requireMulSym(A, B) {
    if (A[0].length !== B.length) {
      fail('矩阵乘法要求 A 的列数 = B 的行数：A 是 ' + A.length + '×' + A[0].length +
        '，B 是 ' + B.length + '×' + B[0].length + '。');
    }
  }

  function numericOnly(Mi) {
    if (matrixHasSymbol(Mi)) {
      fail('特征值、LU、QR、SVD 需要对具体数字计算。含参数时先把参数代成数字，' +
        '或者先用“|A| = 0 求参数”把参数求出来。');
    }
  }

  /* =========================================================================
   * 精确核心：加减乘、转置、数乘、迹
   * ========================================================================= */

  function coreAdd(A, B, an, bn) {
    if (A.length !== B.length || A[0].length !== B[0].length) {
      fail(an + ' 是 ' + A.length + '×' + A[0].length + '，' + bn + ' 是 ' +
        B.length + '×' + B[0].length + '，尺寸不同，不能相加或相减。');
    }
    const out = [];
    for (let i = 0; i < A.length; i++) {
      const row = [];
      for (let j = 0; j < A[0].length; j++) row.push(A[i][j].add(B[i][j]));
      out.push(row);
    }
    return out;
  }

  function coreSub(A, B, an, bn) {
    if (A.length !== B.length || A[0].length !== B[0].length) {
      fail(an + ' 是 ' + A.length + '×' + A[0].length + '，' + bn + ' 是 ' +
        B.length + '×' + B[0].length + '，尺寸不同，不能相加或相减。');
    }
    const out = [];
    for (let i = 0; i < A.length; i++) {
      const row = [];
      for (let j = 0; j < A[0].length; j++) row.push(A[i][j].sub(B[i][j]));
      out.push(row);
    }
    return out;
  }

  function coreMul(A, B, an, bn) {
    if (A[0].length !== B.length) {
      fail(an + ' 的列数（' + A[0].length + '）和 ' + bn + ' 的行数（' + B.length +
        '）不相等，不能相乘。矩阵乘法要求“左矩阵列数 = 右矩阵行数”。');
    }
    const ra = A.length;
    const cb = B[0].length;
    const out = [];
    for (let i = 0; i < ra; i++) {
      const row = [];
      for (let j = 0; j < cb; j++) row.push(F_ZERO);
      out.push(row);
    }
    for (let i = 0; i < ra; i++) {
      for (let k = 0; k < A[0].length; k++) {
        const x = A[i][k];
        if (x.isZero()) continue;
        for (let j = 0; j < cb; j++) {
          if (!B[k][j].isZero()) out[i][j] = out[i][j].add(x.mul(B[k][j]));
        }
      }
    }
    return out;
  }

  function coreTranspose(A) {
    const out = [];
    for (let j = 0; j < A[0].length; j++) {
      const row = [];
      for (let i = 0; i < A.length; i++) row.push(A[i][j]);
      out.push(row);
    }
    return out;
  }

  function coreScalarMul(A, k) {
    return A.map((row) => row.map((v) => v.mul(k)));
  }

  function coreTrace(A, name) {
    requireSquareCore(A, name);
    let total = F_ZERO;
    for (let i = 0; i < A.length; i++) total = total.add(A[i][i]);
    return total;
  }

  function identityFrac(n) {
    const out = [];
    for (let i = 0; i < n; i++) {
      const row = [];
      for (let j = 0; j < n; j++) row.push(i === j ? F_ONE : F_ZERO);
      out.push(row);
    }
    return out;
  }

  /* =========================================================================
   * 精确核心：行列式 / 逆 / 秩 / 行最简形
   * ========================================================================= */

  function detFrac(a) {
    const n = a.length;
    const m = a.map((row) => row.slice());
    let sign = F_ONE;
    let result = F_ONE;
    for (let i = 0; i < n; i++) {
      let pivot = -1;
      for (let r = i; r < n; r++) {
        if (!m[r][i].isZero()) {
          pivot = r;
          break;
        }
      }
      if (pivot < 0) return F_ZERO;
      if (pivot !== i) {
        const t = m[i];
        m[i] = m[pivot];
        m[pivot] = t;
        sign = sign.neg();
      }
      const pv = m[i][i];
      result = result.mul(pv);
      for (let r = i + 1; r < n; r++) {
        if (m[r][i].isZero()) continue;
        const f = m[r][i].div(pv);
        for (let c = i; c < n; c++) {
          m[r][c] = m[r][c].sub(f.mul(m[i][c]));
        }
      }
    }
    return sign.mul(result);
  }

  function inverseFrac(a, name) {
    const n = a.length;
    const m = a.map((row) => row.slice());
    const inv = identityFrac(n);
    for (let i = 0; i < n; i++) {
      let pivot = -1;
      for (let r = i; r < n; r++) {
        if (!m[r][i].isZero()) {
          pivot = r;
          break;
        }
      }
      if (pivot < 0) {
        fail(name + ' 不可逆：行列式为 0（第 ' + (i + 1) + ' 列找不到主元）。');
      }
      if (pivot !== i) {
        let t = m[i];
        m[i] = m[pivot];
        m[pivot] = t;
        t = inv[i];
        inv[i] = inv[pivot];
        inv[pivot] = t;
      }
      const pv = m[i][i];
      if (!pv.isOne()) {
        for (let j = 0; j < n; j++) {
          m[i][j] = m[i][j].div(pv);
          inv[i][j] = inv[i][j].div(pv);
        }
      }
      for (let r = 0; r < n; r++) {
        if (r === i || m[r][i].isZero()) continue;
        const f = m[r][i];
        for (let j = 0; j < n; j++) {
          m[r][j] = m[r][j].sub(f.mul(m[i][j]));
          inv[r][j] = inv[r][j].sub(f.mul(inv[i][j]));
        }
      }
    }
    return inv;
  }

  function rankFrac(a) {
    const m = a.map((row) => row.slice());
    const rows = m.length;
    const cols = m[0].length;
    let row = 0;
    for (let col = 0; col < cols; col++) {
      let pivot = -1;
      for (let r = row; r < rows; r++) {
        if (!m[r][col].isZero()) {
          pivot = r;
          break;
        }
      }
      if (pivot < 0) continue;
      const t = m[row];
      m[row] = m[pivot];
      m[pivot] = t;
      const pv = m[row][col];
      for (let r = row + 1; r < rows; r++) {
        if (m[r][col].isZero()) continue;
        const f = m[r][col].div(pv);
        for (let c = col; c < cols; c++) {
          m[r][c] = m[r][c].sub(f.mul(m[row][c]));
        }
      }
      row++;
      if (row === rows) break;
    }
    return row;
  }

  function rrefFrac(m, ncols) {
    const r = m.map((row) => row.slice());
    const rows = r.length;
    const cols = r[0].length;
    if (ncols === undefined || ncols === null) ncols = cols;
    const steps = [];
    let row = 0;
    for (let col = 0; col < ncols; col++) {
      let pivot = -1;
      for (let i = row; i < rows; i++) {
        if (!r[i][col].isZero()) {
          pivot = i;
          break;
        }
      }
      if (pivot < 0) continue;
      if (pivot !== row) {
        const t = r[row];
        r[row] = r[pivot];
        r[pivot] = t;
        steps.push('交换第 ' + (row + 1) + ' 行与第 ' + (pivot + 1) + ' 行');
      }
      const pv = r[row][col];
      if (!pv.isOne()) {
        for (let j = 0; j < cols; j++) r[row][j] = r[row][j].div(pv);
        steps.push('第 ' + (row + 1) + ' 行 除以 ' + fmt(pv));
      }
      for (let i = 0; i < rows; i++) {
        if (i === row || r[i][col].isZero()) continue;
        const f = r[i][col];
        for (let j = 0; j < cols; j++) r[i][j] = r[i][j].sub(f.mul(r[row][j]));
        if (f.isOne()) {
          steps.push('第 ' + (i + 1) + ' 行 ← 第 ' + (i + 1) + ' 行 − 第 ' + (row + 1) + ' 行');
        } else if (f.eq(F_MINUS_ONE)) {
          steps.push('第 ' + (i + 1) + ' 行 ← 第 ' + (i + 1) + ' 行 + 第 ' + (row + 1) + ' 行');
        } else {
          steps.push('第 ' + (i + 1) + ' 行 ← 第 ' + (i + 1) + ' 行 − (' + fmt(f) +
            ') × 第 ' + (row + 1) + ' 行');
        }
      }
      row++;
      if (row === rows) break;
    }
    return { R: r, steps: steps };
  }

  /* =========================================================================
   * 精确核心：线性方程组
   * ========================================================================= */

  function solveFrac(a, b) {
    const rows = a.length;
    const cols = a[0].length;
    if (b.length !== rows) {
      fail('方程组要求 b 有 ' + rows + ' 个数（A 的行数），现在有 ' + b.length + ' 个。');
    }
    const aug = [];
    for (let i = 0; i < rows; i++) {
      const row = a[i].slice();
      row.push(b[i]);
      aug.push(row);
    }
    const rr = rrefFrac(aug, cols);
    const r = rr.R;
    const steps = rr.steps;

    for (let i = 0; i < rows; i++) {
      let allZero = true;
      for (let j = 0; j < cols; j++) {
        if (!r[i][j].isZero()) {
          allZero = false;
          break;
        }
      }
      if (allZero && !r[i][cols].isZero()) {
        return {
          status: 'none',
          rref: r,
          steps: steps,
          rank: rankFrac(a),
        };
      }
    }

    const pivots = [];
    for (let i = 0; i < rows; i++) {
      for (let j = 0; j < cols; j++) {
        if (!r[i][j].isZero()) {
          pivots.push([i, j]);
          break;
        }
      }
    }
    const pivotCols = pivots.map((p) => p[1]);
    const freeCols = [];
    for (let j = 0; j < cols; j++) if (pivotCols.indexOf(j) < 0) freeCols.push(j);

    if (freeCols.length === 0) {
      const x = [];
      for (let j = 0; j < cols; j++) x.push(F_ZERO);
      for (const p of pivots) x[p[1]] = r[p[0]][cols];
      return {
        status: 'unique',
        solution: x,
        rref: r,
        steps: steps,
        rank: pivots.length,
      };
    }

    const particular = [];
    for (let j = 0; j < cols; j++) particular.push(F_ZERO);
    for (const p of pivots) particular[p[1]] = r[p[0]][cols];

    const basis = [];
    for (const f of freeCols) {
      const v = [];
      for (let j = 0; j < cols; j++) v.push(F_ZERO);
      v[f] = F_ONE;
      for (const p of pivots) v[p[1]] = r[p[0]][f].neg();
      basis.push(v);
    }

    return {
      status: 'infinite',
      particular: particular,
      basis: basis,
      freeCols: freeCols,
      rref: r,
      steps: steps,
      rank: pivots.length,
    };
  }

  function plainCoreSolve(res) {
    const out = { status: res.status };
    if (res.solution) out.solution = plainMatrix([res.solution])[0];
    if (res.particular) out.particular = plainMatrix([res.particular])[0];
    if (res.basis) out.basis = plainMatrix(res.basis);
    if (res.freeCols) out.freeCols = res.freeCols.slice();
    out.rref = plainMatrix(res.rref);
    out.steps = res.steps.slice();
    out.rank = res.rank;
    return out;
  }

  /* =========================================================================
   * 精确核心：矩阵幂
   * ========================================================================= */

  function coreMatpow(a, k, name) {
    const n = a.length;
    requireSquareCore(a, name);
    k = Number(k);
    if (!Number.isInteger(k)) fail('幂次必须是整数。');
    if (k < 0) return coreMatpow(inverseFrac(a, name), -k, name);
    let result = identityFrac(n);
    let base = a.map((row) => row.slice());
    while (k > 0) {
      if (k & 1) result = coreMul(result, base);
      base = coreMul(base, base);
      k = Math.floor(k / 2);
    }
    return result;
  }

  /* =========================================================================
   * 符号矩阵基础运算
   * ========================================================================= */

  function ratMatrix(M) {
    return M.map((row) => row.map((v) => asRat(v)));
  }

  function symAdd(A, B) {
    requireSameShapeSym(A, B, '矩阵加法');
    const out = [];
    for (let i = 0; i < A.length; i++) {
      const row = [];
      for (let j = 0; j < A[0].length; j++) row.push(A[i][j].add(B[i][j]));
      out.push(row);
    }
    return out;
  }

  function symSub(A, B) {
    requireSameShapeSym(A, B, '矩阵减法');
    const out = [];
    for (let i = 0; i < A.length; i++) {
      const row = [];
      for (let j = 0; j < A[0].length; j++) row.push(A[i][j].sub(B[i][j]));
      out.push(row);
    }
    return out;
  }

  function symMul(A, B) {
    requireMulSym(A, B);
    const out = [];
    for (let i = 0; i < A.length; i++) {
      const row = [];
      for (let j = 0; j < B[0].length; j++) {
        let acc = Rat.zero();
        for (let k = 0; k < A[0].length; k++) acc = acc.add(A[i][k].mul(B[k][j]));
        row.push(acc);
      }
      out.push(row);
    }
    return out;
  }

  function symScalar(A, k) {
    return A.map((row) => row.map((v) => v.mul(k)));
  }

  function symTrace(A) {
    if (A.length !== A[0].length) fail('只有方阵才有迹。');
    let total = Rat.zero();
    for (let i = 0; i < A.length; i++) total = total.add(A[i][i]);
    return total;
  }

  function symTranspose(A) {
    const out = [];
    for (let j = 0; j < A[0].length; j++) {
      const row = [];
      for (let i = 0; i < A.length; i++) row.push(A[i][j]);
      out.push(row);
    }
    return out;
  }

  function symMatpow(A, p) {
    requireSquareSym(A, '矩阵的幂');
    p = Number(p);
    if (!Number.isInteger(p)) fail('幂次必须是整数。');
    if (p < 0) return symMatpow(symInverse(A), -p);
    const n = A.length;
    const out = [];
    for (let i = 0; i < n; i++) {
      const row = [];
      for (let j = 0; j < n; j++) row.push(i === j ? Rat.one() : Rat.zero());
      out.push(row);
    }
    let result = out;
    for (let i = 0; i < p; i++) result = symMul(result, A);
    return result;
  }

  function submatrixRat(M, skipR, skipC) {
    const out = [];
    for (let i = 0; i < M.length; i++) {
      if (i === skipR) continue;
      const row = [];
      for (let j = 0; j < M[0].length; j++) {
        if (j === skipC) continue;
        row.push(M[i][j]);
      }
      out.push(row);
    }
    return out;
  }

  function symDetRat(R) {
    const n = R.length;
    if (n === 0) fail('空矩阵没有行列式。');
    if (n === 1) return R[0][0];
    if (n === 2) return R[0][0].mul(R[1][1]).sub(R[0][1].mul(R[1][0]));
    let bestR = 0;
    let bestZeros = -1;
    for (let i = 0; i < n; i++) {
      let zeros = 0;
      for (let j = 0; j < n; j++) if (R[i][j].isZero()) zeros++;
      if (zeros > bestZeros) {
        bestR = i;
        bestZeros = zeros;
      }
    }
    if (bestZeros === n) return Rat.zero();
    let total = Rat.zero();
    for (let j = 0; j < n; j++) {
      const v = R[bestR][j];
      if (v.isZero()) continue;
      const sub = submatrixRat(R, bestR, j);
      let term = v.mul(symDetRat(sub));
      if ((bestR + j) % 2) term = term.neg();
      total = total.add(term);
    }
    return total;
  }

  function symDet(M) {
    requireSquareSym(M, '行列式');
    return symDetRat(ratMatrix(M));
  }

  function symInverse(M) {
    requireSquareSym(M, '逆矩阵');
    const R = ratMatrix(M);
    const n = R.length;
    const D = symDetRat(R);
    if (D.isZero()) fail('A 不可逆：行列式恒为 0。');
    const out = [];
    for (let i = 0; i < n; i++) {
      const row = [];
      for (let j = 0; j < n; j++) {
        const sub = submatrixRat(R, j, i);
        let cof = sub.length === 0 ? Rat.one() : symDetRat(sub);
        if ((i + j) % 2) cof = cof.neg();
        row.push(cof.div(D));
      }
      out.push(row);
    }
    return out;
  }

  function symRank(M) {
    const R = ratMatrix(M);
    const rows = R.length;
    const cols = R[0].length;
    let r = 0;
    for (let c = 0; c < cols; c++) {
      let pivot = -1;
      for (let i = r; i < rows; i++) {
        if (!R[i][c].isZero()) {
          pivot = i;
          break;
        }
      }
      if (pivot < 0) continue;
      const t = R[r];
      R[r] = R[pivot];
      R[pivot] = t;
      const pv = R[r][c];
      for (let j = 0; j < cols; j++) R[r][j] = R[r][j].div(pv);
      for (let i = 0; i < rows; i++) {
        if (i === r || R[i][c].isZero()) continue;
        const f = R[i][c];
        for (let j = 0; j < cols; j++) R[i][j] = R[i][j].sub(f.mul(R[r][j]));
      }
      r++;
      if (r === rows) break;
    }
    return r;
  }

  function symRrefEx(M) {
    const R = ratMatrix(M);
    const rows = R.length;
    const cols = R[0].length;
    const steps = [];
    const divisors = [];
    let r = 0;
    for (let c = 0; c < cols; c++) {
      let pivot = -1;
      for (let i = r; i < rows; i++) {
        if (!R[i][c].isZero()) {
          pivot = i;
          break;
        }
      }
      if (pivot < 0) continue;
      if (pivot !== r) {
        const t = R[r];
        R[r] = R[pivot];
        R[pivot] = t;
        steps.push('交换第 ' + (r + 1) + ' 行和第 ' + (pivot + 1) + ' 行');
      }
      const pv = R[r][c];
      if (!(pv.isConst() && pv.const().isOne())) {
        if (!pv.isConst()) divisors.push(pv);
        for (let j = 0; j < cols; j++) R[r][j] = R[r][j].div(pv);
        steps.push('第 ' + (r + 1) + ' 行除以 ' + ratStr(pv));
      }
      for (let i = 0; i < rows; i++) {
        if (i === r) continue;
        const factor = R[i][c];
        if (factor.isZero()) continue;
        for (let j = 0; j < cols; j++) R[i][j] = R[i][j].sub(factor.mul(R[r][j]));
        steps.push('第 ' + (i + 1) + ' 行 ← 第 ' + (i + 1) + ' 行 − (' + ratStr(factor) +
          ') × 第 ' + (r + 1) + ' 行');
      }
      r++;
      if (r === rows) break;
    }
    return { R: R, steps: steps, divisors: divisors };
  }

  function symRref(M) {
    const out = symRrefEx(M);
    return { matrix: out.R, steps: out.steps };
  }

  /* =========================================================================
   * 符号：行阶梯形（只做安全行变换，保留参数主元）
   * ========================================================================= */

  function symEchelon(M) {
    const R = ratMatrix(M);
    const rows = R.length;
    const cols = R[0].length;
    const steps = [];
    const pending = [];
    let r = 0;
    for (let c = 0; c < cols; c++) {
      if (r >= rows) break;
      let constPivot = -1;
      for (let i = r; i < rows; i++) {
        if (R[i][c].isConst() && !R[i][c].isZero()) {
          constPivot = i;
          break;
        }
      }
      if (constPivot >= 0) {
        if (constPivot !== r) {
          const t = R[r];
          R[r] = R[constPivot];
          R[constPivot] = t;
          steps.push('交换第 ' + (r + 1) + ' 行和第 ' + (constPivot + 1) + ' 行');
        }
        const pv = R[r][c];
        if (!pv.const().isOne()) {
          for (let j = 0; j < cols; j++) R[r][j] = R[r][j].div(pv);
          steps.push('第 ' + (r + 1) + ' 行除以 ' + ratStr(pv));
        }
        for (let i = r + 1; i < rows; i++) {
          const f = R[i][c];
          if (f.isZero()) continue;
          for (let j = 0; j < cols; j++) R[i][j] = R[i][j].sub(f.mul(R[r][j]));
          steps.push('第 ' + (i + 1) + ' 行 ← 第 ' + (i + 1) + ' 行 − (' + ratStr(f) +
            ') × 第 ' + (r + 1) + ' 行');
        }
        r++;
        continue;
      }
      let nz = -1;
      for (let i = r; i < rows; i++) {
        if (!R[i][c].isZero()) {
          nz = i;
          break;
        }
      }
      if (nz < 0) continue;
      if (nz !== r) {
        const t = R[r];
        R[r] = R[nz];
        R[nz] = t;
        steps.push('交换第 ' + (r + 1) + ' 行和第 ' + (nz + 1) + ' 行');
      }
      pending.push({ row: r, col: c, value: R[r][c] });
      steps.push('第 ' + (r + 1) + ' 行第 ' + (c + 1) + ' 列是 ' + ratStr(R[r][c]) +
        '：留着它，不除以它（否则要先假设它不为 0）');
      r++;
    }

    for (let c = 0; c < cols; c++) {
      for (let i = 0; i < rows; i++) {
        const row = R[i];
        let first = -1;
        for (let j = 0; j < cols; j++) {
          if (!row[j].isZero()) {
            first = j;
            break;
          }
        }
        if (first !== c) continue;
        if (!(row[c].isConst() && row[c].const().isOne())) continue;
        for (let k = 0; k < rows; k++) {
          if (k === i) continue;
          const f = R[k][c];
          if (f.isZero()) continue;
          for (let j = 0; j < cols; j++) R[k][j] = R[k][j].sub(f.mul(row[j]));
          steps.push('第 ' + (k + 1) + ' 行 ← 第 ' + (k + 1) + ' 行 − (' + ratStr(f) +
            ') × 第 ' + (i + 1) + ' 行');
        }
      }
    }
    return { matrix: R, steps: steps, pending: pending };
  }

  /* =========================================================================
   * 求根 / 因式分解
   * ========================================================================= */

  function isqrtBig(n) {
    if (n < 0n) fail('负数不能开平方。');
    return bSqrtFloor(n);
  }

  function sqrtFraction(v) {
    if (v.sign() < 0) return null;
    const n = isqrtBig(v.n);
    if (n * n !== v.n) return null;
    const d = isqrtBig(v.d);
    if (d * d !== v.d) return null;
    return new Frac(n, d);
  }

  function rationalGCD(a, b) {
    a = bAbs(a);
    b = bAbs(b);
    while (b) {
      const t = a % b;
      a = b;
      b = t;
    }
    return a || 1n;
  }

  function divisorsBig(n) {
    n = bAbs(n);
    if (n === 0n) return [1n];
    const out = [];
    const seen = new Set();
    let i = 1n;
    let guard = 0;
    while (i * i <= n) {
      if (n % i === 0n) {
        const j = n / i;
        for (const v of [i, j]) {
          const key = v.toString();
          if (!seen.has(key)) {
            seen.add(key);
            out.push(v);
          }
        }
      }
      i++;
      guard++;
      if (guard > 2000000) break;
    }
    if (i * i <= n) {
      const key = n.toString();
      if (!seen.has(key)) out.push(n);
    }
    out.sort((a, b) => (a < b ? -1 : a > b ? 1 : 0));
    return out;
  }

  function evalCoeffs(c, x) {
    let acc = F_ZERO;
    for (let i = c.length - 1; i >= 0; i--) acc = acc.mul(x).add(c[i]);
    return acc;
  }

  function deflate(c, r) {
    const n = c.length - 1;
    const out = [];
    for (let i = 0; i < n; i++) out.push(F_ZERO);
    let carry = F_ZERO;
    for (let i = n - 1; i >= 0; i--) {
      carry = c[i + 1].add(carry.mul(r));
      out[i] = carry;
    }
    while (out.length > 1 && out[out.length - 1].isZero()) out.pop();
    return out;
  }

  function rationalRoots(coeffs) {
    const c = coeffs.map((v) => v);
    let integ = 1n;
    for (const v of c) {
      const den = v.d;
      integ = integ * den / rationalGCD(integ, den);
    }
    const ints = c.map((v) => v.n * (integ / v.d));
    if (ints.length === 0) return [];
    const lead = bAbs(ints[ints.length - 1]);
    const konst = bAbs(ints[0]);
    if (konst === 0n) return [F_ZERO];
    const ps = divisorsBig(konst);
    const qs = divisorsBig(lead);
    const seen = [];
    for (const p of ps) {
      for (const q of qs) {
        for (const sign of [1n, -1n]) {
          const r = new Frac(sign * p, q);
          let dup = false;
          for (const s of seen) {
            if (s.eq(r)) {
              dup = true;
              break;
            }
          }
          if (dup) continue;
          if (evalCoeffs(c, r).isZero()) seen.push(r);
        }
      }
    }
    seen.sort((a, b) => a.cmp(b));
    return seen;
  }

  function factorRational(coeffs) {
    const c = coeffs.slice();
    while (c.length && c[0].isZero()) c.shift();
    if (c.length === 0) return { factor: null, rest: null };
    const konst = c[0];
    const normalized = c.map((v) => v.div(konst));
    const factors = [];
    const roots = rationalRoots(normalized);
    let work = normalized;
    for (const r of roots) {
      let mult = 0;
      while (work.length > 1 && evalCoeffs(work, r).isZero()) {
        work = deflate(work, r);
        mult++;
      }
      factors.push({ root: r, mult: mult });
    }
    return { factor: { const: konst, factors: factors }, rest: work };
  }

  function factorUnivariate(ratLike, name) {
    const r = asRat(ratLike);
    if (!r.d.isConst()) return null;
    const p = r.n;
    const coeffPolys = p.coeffsOf(name);
    const polyCoeffs = [];
    for (const c of coeffPolys) {
      if (!c.isConst()) return null;
      polyCoeffs.push(c.constant());
    }
    while (polyCoeffs.length && polyCoeffs[polyCoeffs.length - 1].isZero()) polyCoeffs.pop();
    if (polyCoeffs.length <= 1) return null;
    const fr = factorRational(polyCoeffs);
    if (fr.rest !== null && fr.rest.length > 1) return null;
    return fr.factor;
  }

  function factoredTextInternal(factored, name) {
    if (!factored) return null;
    if (!factored.factors.length) return null;
    const parts = [];
    const konst = factored.const;
    if (!konst.isOne()) {
      parts.push(konst.d === 1n ? konst.n.toString() : '(' + coefText(konst) + ')');
    }
    for (const item of factored.factors) {
      const root = item.root;
      const body = root.sign() >= 0
        ? '(' + name + ' − ' + coefText(root.abs()) + ')'
        : '(' + name + ' + ' + coefText(root.abs()) + ')';
      if (item.mult === 1) {
        parts.push(body);
      } else {
        let sup = '';
        for (const ch of String(item.mult)) sup += SUPER[ch] !== undefined ? SUPER[ch] : ch;
        parts.push(body + sup);
      }
    }
    return parts.join('').replace(/-/g, '−');
  }

  /* 数值多项式求根：Durand–Kerner。coeffs 低次在前。 */
  function polyRootsNumeric(coeffsFrac) {
    let c = coeffsFrac.slice();
    while (c.length && c[c.length - 1].isZero()) c.pop();
    if (c.length <= 1) return [];
    const n = c.length - 1;
    const lead = c[n].toNumber();
    const co = c.map((v) => v.toNumber() / lead);
    if (n === 1) return [{ re: -co[0], im: 0 }];

    let maxC = 0;
    for (let i = 0; i < n; i++) maxC = Math.max(maxC, Math.abs(co[i]));
    const radius = 1 + maxC;
    const roots = [];
    for (let k = 0; k < n; k++) {
      const ang = (2 * Math.PI * k) / n + 0.4;
      roots.push({ re: radius * Math.cos(ang), im: radius * Math.sin(ang) });
    }

    function peval(z) {
      let acc = { re: 0, im: 0 };
      for (let i = n; i >= 0; i--) {
        acc = cmul(acc, z);
        acc = { re: acc.re + co[i], im: acc.im };
      }
      return acc;
    }

    for (let iter = 0; iter < 1000; iter++) {
      let maxDelta = 0;
      for (let k = 0; k < n; k++) {
        let num = peval(roots[k]);
        let den = { re: 1, im: 0 };
        for (let j = 0; j < n; j++) {
          if (j === k) continue;
          den = cmul(den, csub(roots[k], roots[j]));
        }
        if (Math.abs(den.re) + Math.abs(den.im) < 1e-300) continue;
        const delta = cdiv(num, den);
        roots[k] = csub(roots[k], delta);
        maxDelta = Math.max(maxDelta, Math.hypot(delta.re, delta.im));
      }
      if (maxDelta < 1e-14) break;
    }
    return roots.map((z) => ({ re: z.re, im: z.im }));
  }

  function rootsOfInternal(ratLike, name) {
    const r = asRat(ratLike);
    const p = r.n;
    if (name === undefined || name === null) {
      const syms = Array.from(p.symbols()).sort();
      if (syms.length !== 1) {
        fail('要解的参数应只有一个，现在检测到 ' + (syms.join('、') || '0') + '。');
      }
      name = syms[0];
    }
    const coeffPolys = p.coeffsOf(name);
    const coeffs = [];
    for (const c of coeffPolys) {
      if (!c.isConst()) {
        fail('行列式里除了 ' + name + ' 还有别的参数，请先把其他参数代成数字。');
      }
      coeffs.push(c.constant());
    }
    while (coeffs.length > 1 && coeffs[coeffs.length - 1].isZero()) coeffs.pop();
    const exact = coeffs.length > 1 ? rationalRoots(coeffs) : [];
    let rest = coeffs.slice();
    for (const root of exact) {
      while (rest.length > 1 && evalCoeffs(rest, root).isZero()) rest = deflate(rest, root);
    }
    while (rest.length > 1 && rest[rest.length - 1].isZero()) rest.pop();

    const approx = [];
    if (rest.length > 1) {
      if (rest.length === 3) {
        const a = rest[2];
        const b = rest[1];
        const cc = rest[0];
        const disc = b.mul(b).sub(a.mul(cc).mul(new Frac(4n, 1n)));
        if (disc.sign() >= 0) {
          const sq = sqrtFraction(disc);
          if (sq) {
            const r1 = b.neg().add(sq).div(a.mul(new Frac(2n, 1n)));
            const r2 = b.neg().sub(sq).div(a.mul(new Frac(2n, 1n)));
            for (const v of [r1, r2]) {
              let dup = false;
              for (const e of exact) if (e.eq(v)) dup = true;
              if (!dup) exact.push(v);
            }
          } else {
            const sd = Math.sqrt(disc.toNumber());
            const den = a.toNumber() * 2;
            approx.push({ re: (-b.toNumber() + sd) / den, im: 0 });
            approx.push({ re: (-b.toNumber() - sd) / den, im: 0 });
          }
        } else {
          const re = b.neg().div(a.mul(new Frac(2n, 1n))).toNumber();
          const im = Math.sqrt(-disc.toNumber()) / (a.toNumber() * 2);
          approx.push({ re: re, im: im });
          approx.push({ re: re, im: -im });
        }
      } else {
        for (const z of polyRootsNumeric(rest)) approx.push(z);
      }
    }
    exact.sort((a, b) => a.cmp(b));
    return {
      name: name,
      values: exact,
      approx: approx,
      degree: coeffs.length - 1,
    };
  }

  /* =========================================================================
   * 参数取值导致的分情况（行最简形 / 秩）
   * ========================================================================= */

  function divisorConditions(divisors) {
    const exact = [];
    const approx = [];
    const skipped = [];
    for (const d of divisors) {
      if (d.isConst()) continue;
      let info;
      try {
        info = rootsOfInternal(d);
      } catch (e) {
        if (!(e instanceof LAError)) throw e;
        const text = polyStr(asRat(d).n);
        if (skipped.indexOf(text) < 0) skipped.push(text);
        continue;
      }
      for (const v of info.values) {
        let dup = false;
        for (const item of exact) {
          if (item[0] === info.name && item[1].eq(v)) {
            dup = true;
            break;
          }
        }
        if (!dup) exact.push([info.name, v]);
      }
      for (const z of info.approx) {
        if (Math.abs(z.im) < 1e-12) {
          let dup = false;
          for (const item of approx) {
            if (item[0] === info.name && Math.abs(item[1] - z.re) < 1e-12) {
              dup = true;
              break;
            }
          }
          if (!dup) approx.push([info.name, z.re]);
        }
      }
    }
    return { exact: exact, approx: approx, skipped: skipped };
  }

  function evalCellAt(v, env) {
    if (v instanceof Frac) return v;
    return v.eval(env);
  }

  function casesFor(M, divisors) {
    const cond = divisorConditions(divisors);
    const cases = [];
    for (const item of cond.exact) {
      const name = item[0];
      const val = item[1];
      const env = {};
      env[name] = val;
      let num;
      try {
        num = M.map((row) => row.map((v) => evalCellAt(v, env)));
      } catch (e) {
        continue;
      }
      cases.push({
        param: name,
        value: val,
        rank: rankFrac(num),
        rref: rrefFrac(num, undefined).R,
      });
    }
    return { cases: cases, approx: cond.approx, skipped: cond.skipped };
  }

  function symRrefCases(M) {
    const ex = symRrefEx(M);
    const cf = casesFor(M, ex.divisors);
    return {
      matrix: ex.R,
      steps: ex.steps,
      cases: cf.cases,
      approx: cf.approx,
      skipped: cf.skipped,
    };
  }

  function symRankCases(M) {
    const ex = symRrefEx(M);
    const cf = casesFor(M, ex.divisors);
    return {
      rank: symRank(M),
      cases: cf.cases,
      approx: cf.approx,
      skipped: cf.skipped,
    };
  }

  /* =========================================================================
   * 含参数的线性方程组
   * ========================================================================= */

  function symSolve(A, b) {
    if (A.length !== b.length) {
      fail('方程组不匹配：A 有 ' + A.length + ' 行，b 有 ' + b.length + ' 个分量。');
    }
    const R = ratMatrix(A);
    const bR = b.map((v) => asRat(v));
    const params = [];
    const paramSet = new Set();
    for (const row of R) {
      for (const v of row) {
        for (const name of v.symbols()) paramSet.add(name);
      }
    }
    for (const v of bR) {
      for (const name of v.symbols()) paramSet.add(name);
    }
    for (const name of Array.from(paramSet).sort()) params.push(name);

    const square = R.length === R[0].length;
    const D = square ? symDetRat(R) : null;
    const info = {
      generic: true,
      param: null,
      detExpr: null,
      detRoots: null,
      cases: [],
    };

    if (square && D !== null && !D.isZero()) {
      const n = R.length;
      const sol = [];
      for (let i = 0; i < n; i++) {
        let acc = Rat.zero();
        for (let j = 0; j < n; j++) {
          const sub = submatrixRat(R, j, i);
          let cof = sub.length === 0 ? Rat.one() : symDetRat(sub);
          if ((i + j) % 2) cof = cof.neg();
          acc = acc.add(cof.mul(bR[j]));
        }
        sol.push(acc.div(D));
      }
      info.status = 'unique';
      info.solution = sol;
      if (params.length === 1) {
        const name = params[0];
        info.param = name;
        info.detExpr = D;
        const roots = rootsOfInternal(D, name);
        info.detRoots = roots;
        for (const root of roots.values) {
          const env = {};
          env[name] = root;
          const M = substituteRats(A, env);
          const vb = substituteRats(b.map((v) => [v]), env);
          const caseRes = solveFrac(
            M.map((row) => row.map((v) => (v instanceof Rat ? v.const() : v))),
            vb.map((row) => (row[0] instanceof Rat ? row[0].const() : row[0]))
          );
          info.cases.push({ value: root, result: caseRes });
        }
      }
      return info;
    }

    const rows = R.length;
    const cols = R[0].length;
    const aug = [];
    for (let i = 0; i < rows; i++) {
      const row = R[i].slice();
      row.push(bR[i]);
      aug.push(row);
    }
    const pivots = [];
    let r = 0;
    for (let c = 0; c < cols; c++) {
      let pivot = -1;
      for (let i = r; i < rows; i++) {
        if (!aug[i][c].isZero()) {
          pivot = i;
          break;
        }
      }
      if (pivot < 0) continue;
      const t = aug[r];
      aug[r] = aug[pivot];
      aug[pivot] = t;
      const pv = aug[r][c];
      for (let j = 0; j < cols + 1; j++) aug[r][j] = aug[r][j].div(pv);
      for (let i = 0; i < rows; i++) {
        if (i === r || aug[i][c].isZero()) continue;
        const factor = aug[i][c];
        for (let j = 0; j < cols + 1; j++) aug[i][j] = aug[i][j].sub(factor.mul(aug[r][j]));
      }
      pivots.push(c);
      r++;
      if (r === rows) break;
    }
    for (let i = r; i < rows; i++) {
      let allZero = true;
      for (let j = 0; j < cols; j++) {
        if (!aug[i][j].isZero()) {
          allZero = false;
          break;
        }
      }
      if (allZero && !aug[i][cols].isZero()) {
        info.status = 'none';
        return info;
      }
    }
    const free = [];
    for (let c = 0; c < cols; c++) if (pivots.indexOf(c) < 0) free.push(c);

    const particular = [];
    for (let c = 0; c < cols; c++) particular.push(Rat.zero());
    for (let k = 0; k < pivots.length; k++) particular[pivots[k]] = aug[k][cols];

    const basis = [];
    for (const f of free) {
      const vec = [];
      for (let c = 0; c < cols; c++) vec.push(Rat.zero());
      vec[f] = Rat.one();
      for (let k = 0; k < pivots.length; k++) vec[pivots[k]] = aug[k][f].neg();
      basis.push(vec);
    }

    info.status = free.length > 0 ? 'infinite' : 'unique';
    info.particular = particular;
    info.basis = basis;
    info.rank = pivots.length;
    if (free.length === 0) {
      const solution = [];
      for (let c = 0; c < cols; c++) solution.push(particular[c]);
      info.solution = solution;
    }

    if (square) {
      info.param = params.length === 1 ? params[0] : null;
      info.detExpr = D;
      if (params.length === 1) {
        info.detRoots = rootsOfInternal(D, params[0]);
      }
    }
    return info;
  }

  function substituteRats(M, subs) {
    return M.map((row) => row.map((v) => {
      if (v instanceof Rat) {
        if (v.symbols().size === 0) return v;
        return new Rat(Poly.fromConst(v.eval(subs)));
      }
      return v;
    }));
  }

  function plainSymSolve(info) {
    const out = {
      status: info.status,
      generic: info.generic,
      param: info.param,
      detExpr: info.detExpr ? plainScalar(info.detExpr) : null,
      detRoots: info.detRoots ? plainRoots(info.detRoots) : null,
      cases: info.cases.map((c) => ({
        value: plainFrac(c.value),
        result: plainCoreSolve(c.result),
      })),
    };
    if (info.solution) out.solution = plainMatrix([info.solution])[0];
    if (info.particular) out.particular = plainMatrix([info.particular])[0];
    if (info.basis) out.basis = plainMatrix(info.basis);
    if (info.freeCols) out.freeCols = info.freeCols.slice();
    if (info.rank !== undefined) out.rank = info.rank;
    return out;
  }

  /* =========================================================================
   * 数值：特征值 / QR / SVD / LU
   * ========================================================================= */

  function toNumberMatrix(M) {
    return M.map((row) => row.map((v) => {
      if (v instanceof Rat) return v.const().toNumber();
      return v.toNumber();
    }));
  }

  function identityNum(n) {
    const out = [];
    for (let i = 0; i < n; i++) {
      const row = [];
      for (let j = 0; j < n; j++) row.push(i === j ? 1 : 0);
      out.push(row);
    }
    return out;
  }

  function matMulNum(A, B) {
    const out = [];
    for (let i = 0; i < A.length; i++) {
      const row = [];
      for (let j = 0; j < B[0].length; j++) {
        let s = 0;
        for (let k = 0; k < B.length; k++) s += A[i][k] * B[k][j];
        row.push(s);
      }
      out.push(row);
    }
    return out;
  }

  function isSymmetricNum(A) {
    const n = A.length;
    for (let i = 0; i < n; i++) {
      for (let j = 0; j < n; j++) {
        const d = Math.abs(A[i][j] - A[j][i]);
        const scale = Math.max(1, Math.abs(A[i][j]), Math.abs(A[j][i]));
        if (d > 1e-12 * scale) return false;
      }
    }
    return true;
  }

  /* 实对称矩阵：Jacobi 旋转。返回 values（number[]）与 vectors（列向量）。 */
  function jacobiEigen(A) {
    const n = A.length;
    const D = A.map((row) => row.slice());
    const V = identityNum(n);
    const maxSweeps = 100;
    for (let sweep = 0; sweep < maxSweeps; sweep++) {
      let off = 0;
      for (let p = 0; p < n; p++) {
        for (let q = p + 1; q < n; q++) off += D[p][q] * D[p][q];
      }
      if (off < 1e-26) break;
      for (let p = 0; p < n; p++) {
        for (let q = p + 1; q < n; q++) {
          if (Math.abs(D[p][q]) < 1e-16) continue;
          const theta = (D[q][q] - D[p][p]) / (2 * D[p][q]);
          const t = theta >= 0
            ? 1 / (theta + Math.sqrt(theta * theta + 1))
            : 1 / (theta - Math.sqrt(theta * theta + 1));
          const cs = 1 / Math.sqrt(t * t + 1);
          const sn = t * cs;
          for (let k = 0; k < n; k++) {
            if (k === p || k === q) continue;
            const dkp = D[k][p];
            const dkq = D[k][q];
            D[k][p] = D[p][k] = cs * dkp - sn * dkq;
            D[k][q] = D[q][k] = sn * dkp + cs * dkq;
          }
          const dpp = D[p][p];
          const dqq = D[q][q];
          const dpq = D[p][q];
          D[p][p] = cs * cs * dpp - 2 * sn * cs * dpq + sn * sn * dqq;
          D[q][q] = sn * sn * dpp + 2 * sn * cs * dpq + cs * cs * dqq;
          D[p][q] = D[q][p] = 0;
          for (let k = 0; k < n; k++) {
            const vkp = V[k][p];
            const vkq = V[k][q];
            V[k][p] = cs * vkp - sn * vkq;
            V[k][q] = sn * vkp + cs * vkq;
          }
        }
      }
    }
    const values = [];
    for (let i = 0; i < n; i++) values.push(D[i][i]);
    return { values: values, vectors: V };
  }

  function charPoly(A) {
    const n = A.length;
    const c = [];
    for (let i = 0; i <= n; i++) c.push(0);
    c[n] = 1;
    let B = identityNum(n);
    for (let k = 1; k <= n; k++) {
      const AB = matMulNum(A, B);
      let tr = 0;
      for (let i = 0; i < n; i++) tr += AB[i][i];
      c[n - k] = -tr / k;
      B = AB.map((row, i) => row.map((v, j) => v + (i === j ? c[n - k] : 0)));
    }
    return c;
  }

  /* 复数的普通对象小工具（仅数值部分内部使用） */
  function cadd(a, b) {
    return { re: a.re + b.re, im: a.im + b.im };
  }
  function csub(a, b) {
    return { re: a.re - b.re, im: a.im - b.im };
  }
  function cmul(a, b) {
    return { re: a.re * b.re - a.im * b.im, im: a.re * b.im + a.im * b.re };
  }
  function cdiv(a, b) {
    const den = b.re * b.re + b.im * b.im;
    return {
      re: (a.re * b.re + a.im * b.im) / den,
      im: (a.im * b.re - a.re * b.im) / den,
    };
  }

  function eigenvectorFor(A, lambda) {
    const n = A.length;
    const M = A.map((row, i) => row.map((v, j) => {
      let re = v;
      let im = 0;
      if (i === j) {
        re -= lambda.re;
        im -= lambda.im;
      }
      return { re: re, im: im };
    }));

    let maxAbs = 0;
    for (const row of M) for (const z of row) maxAbs = Math.max(maxAbs, Math.hypot(z.re, z.im));
    const tol = Math.max(1e-10, maxAbs * 1e-8);

    const pivotCols = [];
    let row = 0;
    for (let col = 0; col < n && row < n; col++) {
      let pivot = -1;
      let best = 0;
      for (let i = row; i < n; i++) {
        const mag = Math.hypot(M[i][col].re, M[i][col].im);
        if (mag > best) {
          best = mag;
          pivot = i;
        }
      }
      if (pivot < 0 || best < tol) continue;
      const t = M[row];
      M[row] = M[pivot];
      M[pivot] = t;
      const pv = M[row][col];
      for (let j = col; j < n; j++) M[row][j] = cdiv(M[row][j], pv);
      for (let i = 0; i < n; i++) {
        if (i === row) continue;
        const f = M[i][col];
        if (Math.hypot(f.re, f.im) < 1e-14) continue;
        for (let j = col; j < n; j++) {
          M[i][j] = csub(M[i][j], cmul(f, M[row][j]));
        }
      }
      pivotCols.push(col);
      row++;
    }

    let free = -1;
    for (let c = n - 1; c >= 0; c--) {
      if (pivotCols.indexOf(c) < 0) {
        free = c;
        break;
      }
    }
    if (free < 0) free = 0;

    const v = [];
    for (let i = 0; i < n; i++) v.push({ re: 0, im: 0 });
    v[free] = { re: 1, im: 0 };
    for (let k = 0; k < pivotCols.length; k++) {
      const f = M[k][free];
      v[pivotCols[k]] = { re: -f.re, im: -f.im };
    }
    let norm = 0;
    for (const z of v) norm += z.re * z.re + z.im * z.im;
    norm = Math.sqrt(norm);
    if (norm < 1e-300) return v;
    for (let i = 0; i < n; i++) v[i] = { re: v[i].re / norm, im: v[i].im / norm };
    return v;
  }

  function eigenNum(A) {
    const n = A.length;
    const symmetric = isSymmetricNum(A);
    const values = [];
    const vectors = [];

    if (symmetric) {
      const je = jacobiEigen(A);
      const order = [];
      for (let i = 0; i < n; i++) order.push(i);
      order.sort((a, b) => {
        const ka = { re: r10(je.values[a]), im: 0 };
        const kb = { re: r10(je.values[b]), im: 0 };
        if (kb.re !== ka.re) return kb.re - ka.re;
        return a - b;
      });
      for (const idx of order) {
        values.push({ re: cleanNum(je.values[idx]), im: 0 });
      }
      for (let i = 0; i < n; i++) {
        const row = [];
        for (const idx of order) {
          row.push({ re: cleanNum(je.vectors[i][idx]), im: 0 });
        }
        vectors.push(row);
      }
      return { values: values, vectors: vectors, symmetric: true };
    }

    let roots;
    if (n === 1) {
      roots = [{ re: A[0][0], im: 0 }];
    } else if (n === 2) {
      const tr = A[0][0] + A[1][1];
      const dt = A[0][0] * A[1][1] - A[0][1] * A[1][0];
      const disc = tr * tr - 4 * dt;
      if (disc >= 0) {
        const sq = Math.sqrt(disc);
        roots = [{ re: (tr + sq) / 2, im: 0 }, { re: (tr - sq) / 2, im: 0 }];
      } else {
        const sq = Math.sqrt(-disc);
        roots = [{ re: tr / 2, im: sq / 2 }, { re: tr / 2, im: -sq / 2 }];
      }
    } else {
      roots = polyRootsNumeric(charPoly(A).map((v) => Frac.fromString(v.toFixed(15))));
    }

    const order = [];
    for (let i = 0; i < roots.length; i++) order.push(i);
    order.sort((a, b) => {
      const ka = roots[a];
      const kb = roots[b];
      const ra = r10(ka.re);
      const rb = r10(kb.re);
      if (ra !== rb) return rb - ra;
      const ia = r10(ka.im);
      const ib = r10(kb.im);
      if (ia !== ib) return ib - ia;
      return a - b;
    });
    const sorted = order.map((i) => roots[i]);
    const vecs = sorted.map((z) => eigenvectorFor(A, z));
    for (let i = 0; i < n; i++) {
      const row = [];
      for (let k = 0; k < n; k++) {
        row.push({ re: cleanNum(vecs[k][i].re), im: cleanNum(vecs[k][i].im) });
      }
      vectors.push(row);
    }
    for (const z of sorted) {
      values.push({ re: cleanNum(z.re), im: cleanNum(z.im) });
    }
    return { values: values, vectors: vectors, symmetric: false };
  }

  function r10(x) {
    const v = Math.round(x * 1e10) / 1e10;
    return v === 0 ? 0 : v;
  }

  function cleanNum(x) {
    if (Math.abs(x) < 1e-14) return 0;
    const r = Math.round(x);
    if (Math.abs(x - r) < 1e-13) return r;
    return x;
  }

  function qrNum(A) {
    const m = A.length;
    const n = A[0].length;
    if (m < n) fail('QR 分解要求行数 ≥ 列数（现在是 ' + m + '×' + n + '）。');
    const q = [];
    for (let i = 0; i < m; i++) {
      const row = [];
      for (let j = 0; j < n; j++) row.push(0);
      q.push(row);
    }
    const r = [];
    for (let i = 0; i < n; i++) {
      const row = [];
      for (let j = 0; j < n; j++) row.push(0);
      r.push(row);
    }
    for (let j = 0; j < n; j++) {
      const v = [];
      for (let i = 0; i < m; i++) v.push(A[i][j]);
      for (let i = 0; i < j; i++) {
        let dot = 0;
        for (let k = 0; k < m; k++) dot += q[k][i] * A[k][j];
        r[i][j] = dot;
        for (let k = 0; k < m; k++) v[k] -= dot * q[k][i];
      }
      let norm = 0;
      for (let k = 0; k < m; k++) norm += v[k] * v[k];
      norm = Math.sqrt(norm);
      if (norm < 1e-12) fail('A 的列向量线性相关，QR 分解需要各列线性无关。');
      for (let k = 0; k < m; k++) q[k][j] = v[k] / norm;
      r[j][j] = norm;
    }
    return { Q: q, R: r };
  }

  function svdNum(A) {
    const m = A.length;
    const n = A[0].length;
    const B = A.map((row) => row.slice());
    const V = identityNum(n);

    for (let sweep = 0; sweep < 80; sweep++) {
      let changed = false;
      for (let p = 0; p < n; p++) {
        for (let q = p + 1; q < n; q++) {
          let alpha = 0;
          let beta = 0;
          let gamma = 0;
          for (let i = 0; i < m; i++) {
            alpha += B[i][p] * B[i][p];
            beta += B[i][q] * B[i][q];
            gamma += B[i][p] * B[i][q];
          }
          if (gamma === 0) continue;
          if (Math.abs(gamma) <= 1e-16 * Math.sqrt(alpha * beta)) continue;
          const zeta = (beta - alpha) / (2 * gamma);
          const t = zeta >= 0
            ? 1 / (zeta + Math.sqrt(1 + zeta * zeta))
            : 1 / (zeta - Math.sqrt(1 + zeta * zeta));
          const cs = 1 / Math.sqrt(1 + t * t);
          const sn = cs * t;
          for (let i = 0; i < m; i++) {
            const bp = B[i][p];
            const bq = B[i][q];
            B[i][p] = cs * bp - sn * bq;
            B[i][q] = sn * bp + cs * bq;
          }
          for (let i = 0; i < n; i++) {
            const vp = V[i][p];
            const vq = V[i][q];
            V[i][p] = cs * vp - sn * vq;
            V[i][q] = sn * vp + cs * vq;
          }
          changed = true;
        }
      }
      if (!changed) break;
    }

    const sv = [];
    for (let j = 0; j < n; j++) {
      let s = 0;
      for (let i = 0; i < m; i++) s += B[i][j] * B[i][j];
      sv.push(Math.sqrt(s));
    }
    const order = [];
    for (let j = 0; j < n; j++) order.push(j);
    order.sort((a, b) => sv[b] - sv[a]);

    const Bs = B.map((row) => order.map((j) => row[j]));
    const Vs = [];
    for (let i = 0; i < n; i++) Vs.push(order.map((j) => V[i][j]));

    const k = Math.min(m, n);
    const U = [];
    for (let i = 0; i < m; i++) {
      const row = [];
      for (let j = 0; j < k; j++) {
        row.push(sv[order[j]] > 1e-14 ? Bs[i][j] / sv[order[j]] : 0);
      }
      U.push(row);
    }
    const S = [];
    for (let i = 0; i < m; i++) {
      const row = [];
      for (let j = 0; j < n; j++) row.push(0);
      S.push(row);
    }
    for (let j = 0; j < k; j++) S[j][j] = sv[order[j]];

    const Vt = [];
    for (let j = 0; j < k; j++) {
      const row = [];
      for (let i = 0; i < n; i++) row.push(Vs[i][j]);
      Vt.push(row);
    }
    const singular = [];
    for (let j = 0; j < k; j++) singular.push(sv[order[j]]);
    return { U: U, S: S, Vt: Vt, singular_values: singular };
  }

  function luFrac(a, name) {
    const n = a.length;
    const u = a.map((row) => row.slice());
    const l = identityFrac(n);
    const p = identityFrac(n);
    let swaps = 0;
    for (let k = 0; k < n; k++) {
      let pivot = -1;
      for (let i = k; i < n; i++) {
        if (!u[i][k].isZero()) {
          pivot = i;
          break;
        }
      }
      if (pivot < 0) continue;
      if (pivot !== k) {
        let t = u[k];
        u[k] = u[pivot];
        u[pivot] = t;
        t = p[k];
        p[k] = p[pivot];
        p[pivot] = t;
        for (let j = 0; j < k; j++) {
          t = l[k][j];
          l[k][j] = l[pivot][j];
          l[pivot][j] = t;
        }
        swaps++;
      }
      for (let i = k + 1; i < n; i++) {
        if (u[i][k].isZero()) continue;
        const f = u[i][k].div(u[k][k]);
        l[i][k] = f;
        for (let j = k; j < n; j++) u[i][j] = u[i][j].sub(f.mul(u[k][j]));
      }
    }
    let singular = false;
    for (let i = 0; i < n; i++) if (u[i][i].isZero()) singular = true;
    return { P: p, L: l, U: u, swaps: swaps, singular: singular };
  }

  /* =========================================================================
   * 公开：基础运算
   * ========================================================================= */

  function add(A, B, an, bn) {
    an = an || 'A';
    bn = bn || 'B';
    const Ai = prepMatrix(A, an);
    const Bi = prepMatrix(B, bn);
    if (matrixHasSymbol(Ai) || matrixHasSymbol(Bi)) {
      return plainMatrix(symAdd(ratMatrix(Ai), ratMatrix(Bi)));
    }
    checkCoreSize(Ai);
    checkCoreSize(Bi);
    return plainMatrix(coreAdd(Ai, Bi, an, bn));
  }

  function sub(A, B, an, bn) {
    an = an || 'A';
    bn = bn || 'B';
    const Ai = prepMatrix(A, an);
    const Bi = prepMatrix(B, bn);
    if (matrixHasSymbol(Ai) || matrixHasSymbol(Bi)) {
      return plainMatrix(symSub(ratMatrix(Ai), ratMatrix(Bi)));
    }
    checkCoreSize(Ai);
    checkCoreSize(Bi);
    return plainMatrix(coreSub(Ai, Bi, an, bn));
  }

  function mul(A, B, an, bn) {
    an = an || 'A';
    bn = bn || 'B';
    const Ai = prepMatrix(A, an);
    const Bi = prepMatrix(B, bn);
    if (matrixHasSymbol(Ai) || matrixHasSymbol(Bi)) {
      return plainMatrix(symMul(ratMatrix(Ai), ratMatrix(Bi)));
    }
    checkCoreSize(Ai);
    checkCoreSize(Bi);
    return plainMatrix(coreMul(Ai, Bi, an, bn));
  }

  function transpose(A, name) {
    name = name || 'A';
    const Ai = prepMatrix(A, name);
    if (matrixHasSymbol(Ai)) return plainMatrix(symTranspose(ratMatrix(Ai)));
    checkCoreSize(Ai);
    return plainMatrix(coreTranspose(Ai));
  }

  function scalarMul(A, k, name) {
    name = name || 'A';
    const Ai = prepMatrix(A, name);
    const ki = toInternal(k);
    if (matrixHasSymbol(Ai) || isSymbolic(ki)) {
      return plainMatrix(symScalar(ratMatrix(Ai), asRat(ki)));
    }
    checkCoreSize(Ai);
    return plainMatrix(coreScalarMul(Ai, ki));
  }

  function trace(A, name) {
    name = name || 'A';
    const Ai = prepMatrix(A, name);
    if (matrixHasSymbol(Ai)) return plainScalar(symTrace(ratMatrix(Ai)));
    return plainScalar(coreTrace(Ai, name));
  }

  function det(A, name) {
    name = name || 'A';
    const Ai = prepMatrix(A, name);
    if (matrixHasSymbol(Ai)) return plainScalar(symDet(ratMatrix(Ai)));
    if (Ai.length === 0) fail('空矩阵没有行列式。');
    requireSquareCore(Ai, name);
    return plainScalar(detFrac(Ai));
  }

  function inverse(A, name) {
    name = name || 'A';
    const Ai = prepMatrix(A, name);
    if (matrixHasSymbol(Ai)) return plainMatrix(symInverse(ratMatrix(Ai)));
    requireSquareCore(Ai, name);
    return plainMatrix(inverseFrac(Ai, name));
  }

  function rank(A, name) {
    name = name || 'A';
    const Ai = prepMatrix(A, name);
    if (matrixHasSymbol(Ai)) return symRank(ratMatrix(Ai));
    checkCoreSize(Ai);
    return rankFrac(Ai);
  }

  function rref(A, name) {
    name = name || 'A';
    const Ai = prepMatrix(A, name);
    if (matrixHasSymbol(Ai)) {
      const out = symRref(ratMatrix(Ai));
      return { matrix: plainMatrix(out.matrix), steps: out.steps };
    }
    checkCoreSize(Ai);
    const out = rrefFrac(Ai);
    return { matrix: plainMatrix(out.R), steps: out.steps };
  }

  /* 零空间（Ax = 0 的基础解系）：自由变量取 1，主元变量取 −R[i][f]。 */
  function nullspace(A, name) {
    name = name || 'A';
    const Ai = prepMatrix(A, name);
    const cols = Ai[0].length;
    const symbolic = matrixHasSymbol(Ai);
    let R;
    let steps;
    if (symbolic) {
      const out = symRref(ratMatrix(Ai));
      R = out.matrix;
      steps = out.steps;
    } else {
      checkCoreSize(Ai);
      const out = rrefFrac(Ai);
      R = out.R;
      steps = out.steps;
    }

    const pivotCols = [];
    const freeCols = [];
    let row = 0;
    for (let c = 0; c < cols; c++) {
      if (row < R.length && !R[row][c].isZero()) {
        pivotCols.push(c);
        row++;
      } else {
        freeCols.push(c);
      }
    }

    const basis = [];
    for (const f of freeCols) {
      const v = [];
      for (let c = 0; c < cols; c++) v.push(new Frac(0n, 1n));
      v[f] = new Frac(1n, 1n);
      for (let i = 0; i < pivotCols.length; i++) {
        v[pivotCols[i]] = R[i][f].neg();
      }
      basis.push(v);
    }

    const result = {
      basis: plainMatrix(basis),
      nullity: freeCols.length,
      rank: pivotCols.length,
      cols: cols,
      pivotCols: pivotCols,
      freeCols: freeCols,
      rref: plainMatrix(R),
      steps: steps,
    };
    if (symbolic) result.generic = true;
    return result;
  }

  function echelon(A) {
    const Ai = prepMatrix(A, 'A');
    const out = symEchelon(Ai);
    return {
      matrix: plainMatrix(out.matrix),
      steps: out.steps,
      pending: out.pending.map((p) => ({
        row: p.row,
        col: p.col,
        value: plainScalar(p.value),
        expr: ratStr(p.value),
      })),
    };
  }

  function solve(A, b) {
    const Ai = prepMatrix(A, 'A');
    if (!Array.isArray(b)) fail('b 必须是一个数组。');
    const bi = b.map((v) => toInternal(v));
    if (matrixHasSymbol(Ai) || bi.some((v) => isSymbolic(v))) {
      if (bi.length !== Ai.length) {
        fail('方程组不匹配：A 有 ' + Ai.length + ' 行，b 有 ' + bi.length + ' 个分量。');
      }
      return plainSymSolve(symSolve(Ai, bi));
    }
    checkCoreSize(Ai);
    return plainCoreSolve(solveFrac(Ai, bi));
  }

  function matpow(A, k, name) {
    name = name || 'A';
    const Ai = prepMatrix(A, name);
    if (matrixHasSymbol(Ai)) {
      return plainMatrix(symMatpow(ratMatrix(Ai), k));
    }
    requireSquareCore(Ai, name);
    return plainMatrix(coreMatpow(Ai, k, name));
  }

  /* =========================================================================
   * 公开：数值分解
   * ========================================================================= */

  function eigen(A, name) {
    name = name || 'A';
    const Ai = prepMatrix(A, name);
    numericOnly(Ai);
    requireSquareCore(Ai, name);
    return eigenNum(toNumberMatrix(Ai));
  }

  function qr(A, name) {
    name = name || 'A';
    const Ai = prepMatrix(A, name);
    numericOnly(Ai);
    checkCoreSize(Ai);
    return qrNum(toNumberMatrix(Ai));
  }

  function svd(A, name) {
    name = name || 'A';
    const Ai = prepMatrix(A, name);
    numericOnly(Ai);
    checkCoreSize(Ai);
    return svdNum(toNumberMatrix(Ai));
  }

  function lu(A, name) {
    name = name || 'A';
    const Ai = prepMatrix(A, name);
    numericOnly(Ai);
    requireSquareCore(Ai, name);
    return plainLu(luFrac(Ai, name));
  }

  function plainLu(res) {
    return {
      P: plainMatrix(res.P),
      L: plainMatrix(res.L),
      U: plainMatrix(res.U),
      swaps: res.swaps,
      singular: res.singular,
    };
  }

  /* =========================================================================
   * 公开：|A| = 0 / 求参数 / 因式分解
   * ========================================================================= */

  function singularInfo(A) {
    const Ai = prepMatrix(A, 'A');
    requireSquareSym(Ai, '行列式');
    const D = symDetRat(ratMatrix(Ai));
    const params = Array.from(D.symbols()).sort();
    const info = {
      det: plainScalar(D),
      params: params,
      factored: null,
      factoredText: null,
      roots: null,
    };
    if (params.length === 0) {
      info.numeric = plainScalar(D.const());
      return info;
    }
    if (params.length > 1) return info;
    const name = params[0];
    const factored = factorUnivariate(D, name);
    info.factored = plainFactored(factored);
    info.factoredText = factoredTextInternal(factored, name);
    info.roots = plainRoots(rootsOfInternal(D, name));
    return info;
  }

  function findParam(A) {
    const info = singularInfo(A);
    const out = info;
    if (info.roots) {
      out.values = info.roots.values;
      out.approx = info.roots.approx;
      out.degree = info.roots.degree;
    } else {
      out.values = [];
      out.approx = [];
    }
    return out;
  }

  function rootsOf(value, name) {
    const v = typeof value === 'string' ? plainToInternal(parseCell(value)) : toInternal(value);
    const info = rootsOfInternal(v, name);
    return plainRoots(info);
  }

  function factor(value, name) {
    const v = typeof value === 'string' ? plainToInternal(parseCell(value)) : toInternal(value);
    if (name === undefined || name === null) {
      const syms = Array.from(asRat(v).n.symbols()).sort();
      if (syms.length !== 1) {
        fail('要解的参数应只有一个，现在检测到 ' + (syms.join('、') || '0') + '。');
      }
      name = syms[0];
    }
    return plainFactored(factorUnivariate(v, name));
  }

  function factoredText(factoredOrInfo, name) {
    let factored = factoredOrInfo;
    let param = name;
    if (factoredOrInfo && factoredOrInfo.factored !== undefined) {
      factored = factoredOrInfo.factored;
      if (!param && factoredOrInfo.params && factoredOrInfo.params.length === 1) {
        param = factoredOrInfo.params[0];
      }
    }
    if (!factored) return null;
    if (!param) fail('请给出因式分解里用的参数名。');
    if (!(factored.const instanceof Frac)) {
      factored = {
        const: toInternal(factored.const),
        factors: (factored.factors || []).map((x) => ({
          root: toInternal(x.root),
          mult: x.mult,
        })),
      };
    }
    return factoredTextInternal(factored, param);
  }

  function matrixHasParam(A) {
    const Ai = prepMatrix(A, 'A');
    return matrixHasSymbol(Ai);
  }

  function isParam(value) {
    const v = toInternal(value);
    return v instanceof Rat && !v.isConst();
  }

  function rankCases(A, name) {
    name = name || 'A';
    const Ai = prepMatrix(A, name);
    const out = symRankCases(ratMatrix(Ai));
    return {
      rank: out.rank,
      cases: plainCases(out.cases),
      approx: plainApprox(out.approx),
      skipped: out.skipped,
    };
  }

  function rrefCases(A, name) {
    name = name || 'A';
    const Ai = prepMatrix(A, name);
    const out = symRrefCases(ratMatrix(Ai));
    return {
      matrix: plainMatrix(out.matrix),
      steps: out.steps,
      cases: plainCases(out.cases),
      approx: plainApprox(out.approx),
      skipped: out.skipped,
    };
  }

  function plainCases(cases) {
    return cases.map((c) => ({
      param: c.param,
      value: plainScalar(c.value),
      rank: c.rank,
      rref: plainMatrix(c.rref),
    }));
  }

  function plainApprox(list) {
    return list.map((item) => [item[0], item[1]]);
  }

  /* =========================================================================
   * 导出
   * ========================================================================= */

  LA.parseCell = parseCell;
  LA.fmt = fmt;
  LA.fmtFloat = fmtFloat;
  LA.fmtComplex = fmtComplex;
  LA.fmtMatrix = fmtMatrix;

  LA.add = add;
  LA.sub = sub;
  LA.mul = mul;
  LA.matmul = mul;
  LA.transpose = transpose;
  LA.scalarMul = scalarMul;
  LA.scalar_mul = scalarMul;
  LA.trace = trace;
  LA.det = det;
  LA.inverse = inverse;
  LA.rank = rank;
  LA.rref = rref;
  LA.nullspace = nullspace;
  LA.echelon = echelon;
  LA.solve = solve;
  LA.matpow = matpow;

  LA.eigen = eigen;
  LA.qr = qr;
  LA.svd = svd;
  LA.lu = lu;

  LA.singularInfo = singularInfo;
  LA.findParam = findParam;
  LA.factor = factor;
  LA.factoredText = factoredText;
  LA.rootsOf = rootsOf;

  LA.matrixHasParam = matrixHasParam;
  LA.isParam = isParam;
  LA.rankCases = rankCases;
  LA.rrefCases = rrefCases;

  if (typeof window === 'undefined') {
    globalThis.window = globalThis;
  }
  window.LA = LA;
})();
