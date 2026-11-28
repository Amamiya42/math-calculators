/*!
 * 微积分计算器 · 数学内核（JavaScript 无依赖实现，与 calc_core.py 同契约）
 * ---------------------------------------------------------------------------
 * 公共 API（全部挂在 window.CALC / globalThis.CALC，键名与 SPEC.md 一致）：
 *   parse(text, var)            latex(e)            pretty(e)
 *   simplify(e)                 expand(e)           factor(e)
 *   derivative(e, var, order)   integrate(e, var)   definite(e, a, b, var)
 *   limit(e, point, direction, var)                 taylor(e, point, order, var)
 *   evaluate(e, values)         sample(e, xmin, xmax, n, var)
 *   roots_numeric(e, xmin, xmax, var)               latex_of_value(text)
 *
 * 约定：
 *   · 所有面向用户的错误都抛 CalcError（继承 Error），message 为简体中文。
 *   · 数用 BigInt 分子/分母的 Frac 精确表示；π、e 保留为符号常量，不提前糊成小数。
 *   · 自己实现词法与语法分析，不使用 eval / new Function / Function 构造器。
 *   · 化简、积分、极限做不出来时返回 {ok:false, ...} 并说明原因，绝不编造结果。
 *   · log x 视作自然对数（与 ln x 同义），符合国内教材习惯。
 * ---------------------------------------------------------------------------
 */
(function () {
  'use strict';

  /* ======================================================================
   * 1. 错误类型与整数工具
   * ==================================================================== */

  function CalcError(msg) {
    if (!(this instanceof CalcError)) return new CalcError(msg);
    this.message = msg;
    this.name = 'CalcError';
    if (typeof Error.captureStackTrace === 'function') {
      Error.captureStackTrace(this, CalcError);
    } else {
      var e = new Error(msg);
      this.stack = e.stack || (this.name + ': ' + msg);
    }
  }
  CalcError.prototype = Object.create(Error.prototype);
  CalcError.prototype.constructor = CalcError;
  CalcError.prototype.name = 'CalcError';

  function fail(msg) {
    throw new CalcError(msg);
  }

  function bigAbs(a) { return a < 0n ? -a : a; }

  function bigGcd(a, b) {
    a = bigAbs(a);
    b = bigAbs(b);
    while (b !== 0n) {
      var t = a % b;
      a = b;
      b = t;
    }
    return a;
  }

  function bigLcm(a, b) {
    if (a === 0n || b === 0n) return 0n;
    var g = bigGcd(a, b);
    var r = (a / g) * b;
    return r < 0n ? -r : r;
  }

  // 开平方；不是完全平方数时返回 null
  function bigSqrtExact(n) {
    if (n < 0n) return null;
    if (n < 2n) return n;
    var x = n;
    var y = (x + n / x) >> 1n;
    var guard = 0;
    while (y < x) {
      x = y;
      y = (x + n / x) >> 1n;
      guard++;
      if (guard > 100000) return null;
    }
    return x * x === n ? x : null;
  }

  // base 的 k 次方（k >= 0）
  function bigPowExact(base, k) {
    var r = 1n;
    var b = base;
    var e = k;
    while (e > 0n) {
      if (e & 1n) r = r * b;
      b = b * b;
      e = e >> 1n;
    }
    return r;
  }

  function bigFact(n) {
    var r = 1n;
    for (var i = 2n; i <= n; i++) r = r * i;
    return r;
  }

  /* ======================================================================
   * 2. 精确有理数 Frac（BigInt 分子分母，始终约分、分母为正）
   * ==================================================================== */

  function Frac(n, d) {
    if (!(this instanceof Frac)) return new Frac(n, d);
    if (typeof n === 'number') n = BigInt(n);
    if (d === undefined || d === null) d = 1n;
    if (typeof d === 'number') d = BigInt(d);
    if (typeof n !== 'bigint' || typeof d !== 'bigint') {
      fail('内部错误：有理数需要整数');
    }
    if (d === 0n) fail('除数为零：分母不能为 0');
    if (d < 0n) {
      n = -n;
      d = -d;
    }
    var g = bigGcd(n, d);
    if (g > 1n) {
      n = n / g;
      d = d / g;
    }
    this.n = n;
    this.d = d;
  }

  var FZERO = new Frac(0n);
  var FONE = new Frac(1n);
  var FNEG1 = new Frac(-1n);
  var FHALF = new Frac(1n, 2n);
  var FTWO = new Frac(2n);
  var FTHREE = new Frac(3n);

  function fAdd(a, b) { return new Frac(a.n * b.d + b.n * a.d, a.d * b.d); }
  function fSub(a, b) { return new Frac(a.n * b.d - b.n * a.d, a.d * b.d); }
  function fMul(a, b) { return new Frac(a.n * b.n, a.d * b.d); }
  function fDiv(a, b) {
    if (b.n === 0n) fail('除数为零：分母不能为 0');
    return new Frac(a.n * b.d, a.d * b.n);
  }
  function fNeg(a) { return new Frac(-a.n, a.d); }
  function fInv(a) {
    if (a.n === 0n) fail('除数为零：分母不能为 0');
    return new Frac(a.d, a.n);
  }
  function fEq(a, b) { return a.n === b.n && a.d === b.d; }
  function fIsZero(a) { return a.n === 0n; }
  function fIsOne(a) { return a.n === 1n && a.d === 1n; }
  function fIsNegOne(a) { return a.n === -1n && a.d === 1n; }
  function fIsInt(a) { return a.d === 1n; }
  function fIsPos(a) { return a.n > 0n; }
  function fIsNeg(a) { return a.n < 0n; }
  function fCmp(a, b) {
    var l = a.n * b.d;
    var r = b.n * a.d;
    return l < r ? -1 : (l > r ? 1 : 0);
  }
  function fModInt(a, m) { // m 是整数（number/BigInt），结果在 [0, m) 内
    var mm = BigInt(m);
    var q = a.d * mm;
    var t = a.n / q;
    if (a.n < 0n && a.n % q !== 0n) t = t - 1n;
    return new Frac(a.n - t * q, a.d);
  }

  // 转 double；大整数时用十进制前缀换算，避免溢出成 NaN
  function fToNum(f) {
    if (f.d === 1n) {
      var i = Number(f.n);
      if (isFinite(i)) return i;
    }
    var a = Number(f.n);
    var b = Number(f.d);
    if (isFinite(a) && isFinite(b) && b !== 0) return a / b;
    var sn = f.n.toString().replace('-', '');
    var sd = f.d.toString();
    var sign = f.n < 0n ? -1 : 1;
    var k = 17;
    var vn = Number('0.' + sn.slice(0, k)) * Math.pow(10, sn.length);
    var vd = Number('0.' + sd.slice(0, k)) * Math.pow(10, sd.length);
    if (!isFinite(vn) || !isFinite(vd) || vd === 0) return sign * Infinity;
    return sign * (vn / vd);
  }

  // 精确开平方；不是完全平方有理数时返回 null
  function fSqrtExact(f) {
    if (f.n < 0n) return null;
    var sn = bigSqrtExact(f.n);
    var sd = bigSqrtExact(f.d);
    if (sn === null || sd === null) return null;
    return new Frac(sn, sd);
  }

  /* ======================================================================
   * 3. 表达式对象
   *
   *   {t:'num',   v:Frac}                 精确有理数
   *   {t:'const', name:'pi'|'e'}          符号常量
   *   {t:'var',   name:'x'}               自变量 / 参数
   *   {t:'add',   args:[...]}             和（已展平、已合并同类项）
   *   {t:'mul',   args:[...]}             积（已展平、常数在最前）
   *   {t:'pow',   base, exp}              幂
   *   {t:'fn',    name, arg}              一元函数
   *   {t:'abs',   arg}                    绝对值
   *
   * 所有节点都由下面的“智能构造器”生成，构造时即完成局部化简；
   * 因此任何由公共 API 返回的表达式都处于规范形。
   * ==================================================================== */

  function exNum(f) { return { t: 'num', v: f }; }
  function exInt(n) { return { t: 'num', v: new Frac(BigInt(n)) }; }
  function exFrac(n, d) { return { t: 'num', v: new Frac(BigInt(n), BigInt(d)) }; }
  function exVar(name) { return { t: 'var', name: name }; }
  function exConst(name) { return { t: 'const', name: name }; }
  function exAddRaw(args) { return { t: 'add', args: args }; }
  function exMulRaw(args) { return { t: 'mul', args: args }; }
  function exPowRaw(b, e) { return { t: 'pow', base: b, exp: e }; }
  function exFnRaw(n, a) { return { t: 'fn', name: n, arg: a }; }
  function exAbsRaw(a) { return { t: 'abs', arg: a }; }

  var NUM0 = exInt(0);
  var NUM1 = exInt(1);
  var NUM2 = exInt(2);
  var NUM3 = exInt(3);
  var NEG1 = exInt(-1);
  var E_CONST = exConst('e');
  var PI_CONST = exConst('pi');
  var X_VAR = exVar('x');

  function isNum(e) { return e.t === 'num'; }
  function isZeroE(e) { return e.t === 'num' && e.v.n === 0n; }
  function isOneE(e) { return e.t === 'num' && e.v.n === 1n && e.v.d === 1n; }
  function isNegOneE(e) { return e.t === 'num' && e.v.n === -1n && e.v.d === 1n; }
  function isPi(e) { return e.t === 'const' && e.name === 'pi'; }
  function isEConst(e) { return e.t === 'const' && e.name === 'e'; }
  function isVarE(e, name) { return e.t === 'var' && (name === undefined || e.name === name); }

  function numSign(e) {
    if (e.t === 'num') return e.v.n < 0n ? -1 : (e.v.n > 0n ? 1 : 0);
    if (e.t === 'mul' && e.args.length > 0 && isNum(e.args[0])) {
      return e.args[0].v.n < 0n ? -1 : 1;
    }
    if (e.t === 'mul' && e.args.length > 0) return 1;
    return 1;
  }

  function containsVar(e, name) {
    if (e.t === 'var') return name === undefined || e.name === name;
    if (e.t === 'num' || e.t === 'const') return false;
    if (e.t === 'add' || e.t === 'mul') {
      for (var i = 0; i < e.args.length; i++) {
        if (containsVar(e.args[i], name)) return true;
      }
      return false;
    }
    if (e.t === 'pow') return containsVar(e.base, name) || containsVar(e.exp, name);
    if (e.t === 'fn') return containsVar(e.arg, name);
    if (e.t === 'abs') return containsVar(e.arg, name);
    return false;
  }

  function collectVars(e, out) {
    out = out || [];
    if (e.t === 'var') {
      if (out.indexOf(e.name) < 0) out.push(e.name);
    } else if (e.t === 'add' || e.t === 'mul') {
      for (var i = 0; i < e.args.length; i++) collectVars(e.args[i], out);
    } else if (e.t === 'pow') {
      collectVars(e.base, out);
      collectVars(e.exp, out);
    } else if (e.t === 'fn' || e.t === 'abs') {
      collectVars(e.arg, out);
    }
    return out;
  }

  // 总和次数：用于把多项式按降幂排列
  function degOf(e) {
    if (e.t === 'var') return 1;
    if (e.t === 'num' || e.t === 'const') return 0;
    if (e.t === 'mul') {
      var s = 0;
      for (var i = 0; i < e.args.length; i++) s += degOf(e.args[i]);
      return s;
    }
    if (e.t === 'pow') {
      if (isNum(e.exp)) return degOf(e.base) * fToNum(e.exp.v);
      return 0;
    }
    if (e.t === 'add') {
      var m = 0;
      for (var j = 0; j < e.args.length; j++) m = Math.max(m, degOf(e.args[j]));
      return m;
    }
    if (e.t === 'abs') return degOf(e.arg);
    return 0;
  }

  /* ---------------------- 结构键与排序 ---------------------- */

  function ekey(e) {
    if (e.t === 'num') return 'n' + e.v.n.toString() + '/' + e.v.d.toString();
    if (e.t === 'const') return 'c' + e.name;
    if (e.t === 'var') return 'v' + e.name;
    if (e.t === 'abs') return 'b' + ekey(e.arg);
    if (e.t === 'fn') return 'f' + e.name + '(' + ekey(e.arg) + ')';
    if (e.t === 'pow') return 'p(' + ekey(e.base) + ')^(' + ekey(e.exp) + ')';
    var i, parts = [];
    for (i = 0; i < e.args.length; i++) parts.push(ekey(e.args[i]));
    if (e.t === 'add') return 'a[' + parts.join(',') + ']';
    return 'm[' + parts.join(',') + ']';
  }

  var RANK_NUM = 0, RANK_CONST = 1, RANK_VAR = 2, RANK_POW = 3,
      RANK_FN = 4, RANK_ABS = 5, RANK_MUL = 6, RANK_ADD = 7;

  function rankOf(e) {
    if (e.t === 'num') return RANK_NUM;
    if (e.t === 'const') return RANK_CONST;
    if (e.t === 'var') return RANK_VAR;
    if (e.t === 'pow') return RANK_POW;
    if (e.t === 'fn') return RANK_FN;
    if (e.t === 'abs') return RANK_ABS;
    if (e.t === 'mul') return RANK_MUL;
    return RANK_ADD;
  }

  function cmpStr(a, b) { return a < b ? -1 : (a > b ? 1 : 0); }

  // 加法项：先按次数降幂，再按结构键
  function cmpTerm(a, b) {
    var da = degOf(a), db = degOf(b);
    if (da !== db) return db - da;
    return cmpStr(ekey(a), ekey(b));
  }

  // 乘法因子：常数已提出，仍按类型与结构键排
  function cmpFactor(a, b) {
    var ra = rankOf(a), rb = rankOf(b);
    if (ra !== rb) return ra - rb;
    return cmpStr(ekey(a), ekey(b));
  }

  /* ---------------------- 项拆分 ---------------------- */

  // 把一项拆成 系数 × 基础 的形式；基础为 null 表示纯常数项
  function termSplit(e) {
    if (e.t === 'num') return { coef: e.v, base: null };
    if (e.t !== 'mul') return { coef: FONE, base: e };
    var c = FONE, rest = [], i;
    for (i = 0; i < e.args.length; i++) {
      var f = e.args[i];
      if (f.t === 'num') c = fMul(c, f.v);
      else rest.push(f);
    }
    if (rest.length === 0) return { coef: c, base: null };
    var base = rest.length === 1 ? rest[0] : exMulRaw(rest);
    return { coef: c, base: base };
  }

  function buildTerm(coef, base) {
    if (base === null) return exNum(coef);
    if (fIsOne(coef)) return base;
    return exMulRaw([exNum(coef), base]);
  }

  /* ---------------------- 智能构造器 ---------------------- */

  // 加法：展平、合并同类项、常数合并
  function add() {
    var flat = [], i, j;
    for (i = 0; i < arguments.length; i++) {
      var a = arguments[i];
      if (a === null || a === undefined) continue;
      if (a.t === 'add') {
        for (j = 0; j < a.args.length; j++) flat.push(a.args[j]);
      } else {
        flat.push(a);
      }
    }
    var c = FZERO;
    var groups = {};
    var order = [];
    for (i = 0; i < flat.length; i++) {
      var sp = termSplit(flat[i]);
      if (sp.base === null) {
        c = fAdd(c, sp.coef);
        continue;
      }
      var k = ekey(sp.base);
      if (!groups[k]) {
        groups[k] = { base: sp.base, coef: sp.coef };
        order.push(k);
      } else {
        groups[k].coef = fAdd(groups[k].coef, sp.coef);
      }
    }
    var terms = [];
    for (i = 0; i < order.length; i++) {
      var g = groups[order[i]];
      if (g.coef.n === 0n) continue;
      terms.push(buildTerm(g.coef, g.base));
    }
    if (c.n !== 0n) terms.push(exNum(c));
    if (terms.length === 0) return NUM0;
    if (terms.length === 1) return terms[0];
    terms.sort(cmpTerm);
    return exAddRaw(terms);
  }

  // 乘法：展平、常数合并、同底数幂相加
  function mul() {
    var flat = [], i, j;
    for (i = 0; i < arguments.length; i++) {
      var a = arguments[i];
      if (a === null || a === undefined) continue;
      if (a.t === 'mul') {
        for (j = 0; j < a.args.length; j++) flat.push(a.args[j]);
      } else {
        flat.push(a);
      }
    }
    var c = FONE;
    var groups = {};
    var order = [];
    for (i = 0; i < flat.length; i++) {
      var f = flat[i];
      if (f.t === 'num') {
        c = fMul(c, f.v);
        if (c.n === 0n) return NUM0;
        continue;
      }
      var base, expo;
      if (f.t === 'pow') {
        base = f.base;
        expo = f.exp;
      } else {
        base = f;
        expo = NUM1;
      }
      var k = ekey(base);
      if (!groups[k]) {
        groups[k] = { base: base, exp: expo };
        order.push(k);
      } else {
        groups[k].exp = add(groups[k].exp, expo);
      }
    }
    if (c.n === 0n) return NUM0;
    var facs = [];
    for (i = 0; i < order.length; i++) {
      var g = groups[order[i]];
      if (isNum(g.exp) && g.exp.v.n === 0n) continue;
      var p = pow_(g.base, g.exp);
      if (p.t === 'num') {
        c = fMul(c, p.v);
        if (c.n === 0n) return NUM0;
        continue;
      }
      facs.push(p);
    }
    if (facs.length === 0) return exNum(c);
    facs.sort(cmpFactor);
    if (!fIsOne(c)) {
      return exMulRaw([exNum(c)].concat(facs));
    }
    if (facs.length === 1) return facs[0];
    return exMulRaw(facs);
  }

  function neg(e) { return mul(NEG1, e); }
  function sub(a, b) { return add(a, neg(b)); }
  function div(a, b) { return mul(a, pow_(b, NEG1)); }

  // 幂：能精确算的就精确算，算不了的保持符号形
  function pow_(b, e) {
    if (b === null || e === null) fail('内部错误：幂的参数为空');
    if (isNum(e)) {
      if (e.v.n === 0n) return NUM1;
      if (e.v.n === 1n && e.v.d === 1n) return b;
    }
    if (isOneE(b)) return NUM1;
    if (isNum(b)) {
      if (b.v.n === 0n) {
        if (isNum(e) && e.v.n > 0n) return NUM0;
        if (isNum(e) && e.v.n < 0n) fail('0 不能做负数次幂（除数为零）');
        return exPowRaw(b, e);
      }
      if (isNum(e)) {
        var k = e.v.n;
        if (e.v.d === 1n) {
          if (k > 4096n || k < -4096n) return exPowRaw(b, e);
          var pos = k < 0n ? -k : k;
          var pn = bigPowExact(b.v.n, pos);
          var pd = bigPowExact(b.v.d, pos);
          var pf = new Frac(pn, pd);
          if (k < 0n) {
            if (pf.n === 0n) fail('0 不能做负数次幂（除数为零）');
            pf = fInv(pf);
          }
          return exNum(pf);
        }
        if (e.v.d === 2n) {
          var sq = fSqrtExact(b.v);
          if (sq !== null) return pow_(exNum(sq), exInt(Number(e.v.n)));
          // -1/2 等仍保持符号
          return exPowRaw(b, e);
        }
      }
      return exPowRaw(b, e);
    }
    if (b.t === 'pow' && isNum(e) && e.v.d === 1n) {
      return pow_(b.base, mul(b.exp, e));
    }
    if (isEConst(b) && e.t === 'fn' && e.name === 'ln') {
      return e.arg;
    }
    if (isEConst(b) && e.t === 'mul') {
      // e^(k·ln u) = u^k，k 可以是任意不含 ln 的因子
      var lnPart = null, rest = [], i, ok = true;
      for (i = 0; i < e.args.length; i++) {
        var f = e.args[i];
        if (f.t === 'fn' && f.name === 'ln' && lnPart === null) lnPart = f;
        else if (f.t === 'fn' && f.name === 'ln') ok = false;
        else rest.push(f);
      }
      if (ok && lnPart !== null) {
        var kk = rest.length === 0 ? NUM1 : mul.apply(null, rest);
        return pow_(lnPart.arg, kk);
      }
    }
    if (b.t === 'abs' && isNum(e) && e.v.d === 1n && e.v.n % 2n === 0n) {
      return pow_(b.arg, e);
    }
    return exPowRaw(b, e);
  }

  var FN_NAMES = ['sin', 'cos', 'tan', 'cot', 'sec', 'csc',
    'asin', 'acos', 'atan', 'sinh', 'cosh', 'tanh',
    'asinh', 'acosh', 'atanh', 'ln', 'exp'];

  function fnF(name, arg) {
    if (name === 'log') name = 'ln';
    if (name === 'exp') return pow_(E_CONST, arg);
    if (name === 'ln') {
      if (isOneE(arg)) return NUM0;
      if (isEConst(arg)) return NUM1;
      if (arg.t === 'pow' && isEConst(arg.base)) return arg.exp;
      if (arg.t === 'abs' && arg.arg.t === 'pow' && isEConst(arg.arg.base)) {
        return arg.arg.exp;
      }
      return exFnRaw('ln', arg);
    }
    if (isNum(arg)) {
      var v = arg.v;
      if (name === 'sin' || name === 'tan' || name === 'sinh' || name === 'tanh' ||
          name === 'asin' || name === 'atan' || name === 'asinh' || name === 'atanh') {
        if (v.n === 0n) return NUM0;
      }
      if (name === 'cos' || name === 'cosh') {
        if (v.n === 0n) return NUM1;
      }
      if (name === 'acos') {
        if (v.n === 0n && v.d === 1n) return mul(exFrac(1, 2), PI_CONST);
        if (v.n === 1n && v.d === 1n) return NUM0;
      }
      if (name === 'asin') {
        if (v.n === 1n && v.d === 1n) return mul(exFrac(1, 2), PI_CONST);
      }
      if (name === 'atan') {
        if (v.n === 1n && v.d === 1n) return mul(exFrac(1, 4), PI_CONST);
      }
    }
    return exFnRaw(name, arg);
  }

  function absF(arg) {
    if (isEConst(arg) || isPi(arg)) return arg;
    if (isNum(arg)) {
      if (arg.v.n < 0n) return exNum(fNeg(arg.v));
      return arg;
    }
    if (arg.t === 'abs') return arg;
    if (arg.t === 'pow' && isNum(arg.exp) && arg.exp.v.d === 1n &&
        arg.exp.v.n % 2n === 0n) {
      return arg; // 偶次幂本身非负
    }
    if (arg.t === 'mul') {
      var c = FONE, rest = [], i, negCount = 0;
      for (i = 0; i < arg.args.length; i++) {
        if (arg.args[i].t === 'num') c = fMul(c, arg.args[i].v);
        else rest.push(arg.args[i]);
      }
      if (c.n < 0n) c = fNeg(c);
      if (rest.length === 0) return exNum(c);
      return mul(exNum(c), exAbsRaw(rest.length === 1 ? rest[0] :
        exMulRaw(rest)));
    }
    return exAbsRaw(arg);
  }

  /* ---------------------- 深度化简 / 代入 ---------------------- */

  function simp(e) {
    if (e === null || e === undefined) fail('内部错误：表达式为空');
    var i, arr;
    switch (e.t) {
      case 'num':
      case 'const':
      case 'var':
        return e;
      case 'abs':
        return absF(simp(e.arg));
      case 'fn':
        var argS = simp(e.arg);
        if (e.name !== undefined && (e.name === 'sin' || e.name === 'cos' || e.name === 'tan' || e.name === 'cot')) {
          var pm = piMultiple(argS);
          if (pm !== null) {
            var tr = trigExact(e.name, pm);
            if (tr !== null) return tr;
          }
        }
        if (e.name === 'ln' && isEConst(argS)) return NUM1;
        return fnF(e.name, argS);
      case 'pow':
        return pow_(simp(e.base), simp(e.exp));
      case 'add':
        arr = [];
        for (i = 0; i < e.args.length; i++) arr.push(simp(e.args[i]));
        return add.apply(null, arr);
      case 'mul':
        arr = [];
        for (i = 0; i < e.args.length; i++) arr.push(simp(e.args[i]));
        return mul.apply(null, arr);
    }
    return e;
  }

  function subst(e, name, val) {
    if (e.t === 'var') return e.name === name ? val : e;
    if (e.t === 'num' || e.t === 'const') return e;
    if (e.t === 'add' || e.t === 'mul') {
      var arr = [];
      for (var i = 0; i < e.args.length; i++) arr.push(subst(e.args[i], name, val));
      return e.t === 'add' ? add.apply(null, arr) : mul.apply(null, arr);
    }
    if (e.t === 'pow') return pow_(subst(e.base, name, val), subst(e.exp, name, val));
    if (e.t === 'fn') return fnF(e.name, subst(e.arg, name, val));
    if (e.t === 'abs') return absF(subst(e.arg, name, val));
    return e;
  }

  function substMap(e, map) {
    if (e.t === 'var') {
      return map.hasOwnProperty(e.name) ? map[e.name] : e;
    }
    if (e.t === 'num' || e.t === 'const') return e;
    if (e.t === 'add' || e.t === 'mul') {
      var arr = [];
      for (var i = 0; i < e.args.length; i++) arr.push(substMap(e.args[i], map));
      return e.t === 'add' ? add.apply(null, arr) : mul.apply(null, arr);
    }
    if (e.t === 'pow') return pow_(substMap(e.base, map), substMap(e.exp, map));
    if (e.t === 'fn') return fnF(e.name, substMap(e.arg, map));
    if (e.t === 'abs') return absF(substMap(e.arg, map));
    return e;
  }

  // 把 varName 统一改名为 'x'（内部一律用 x），返回 {expr, back}
  function toInternalVar(e, varName) {
    if (!varName || varName === 'x') return { expr: e, back: null };
    if (!/^[A-Za-z][A-Za-z0-9]*$/.test(varName)) fail('变量名不合法：' + varName);
    if (containsVar(e, 'x')) {
      fail('变量名冲突：表达式里同时出现了 x 和 ' + varName);
    }
    return { expr: subst(e, varName, X_VAR), back: varName };
  }

  function fromInternalVar(e, back) {
    if (!back) return e;
    return subst(e, 'x', exVar(back));
  }

  /* ======================================================================
   * 4. 展开 / 多项式工具（系数为 Frac，下标即次数）
   * ==================================================================== */

  var MAX_TERMS = 6000;
  var MAX_POLY_DEG = 64;

  function expand(e) { return expandNode(simp(e)); }

  // 把若干因子相乘并分配展开；因子必须已经是展开过的（不再含“积里套和”）
  function expandProduct(parts) {
    var acc = [NUM1];
    var i, j, k;
    for (i = 0; i < parts.length; i++) {
      var f = parts[i];
      var ps = f.t === 'add' ? f.args : [f];
      var next = [];
      for (j = 0; j < acc.length; j++) {
        for (k = 0; k < ps.length; k++) {
          next.push(mul(acc[j], ps[k]));
          if (next.length > MAX_TERMS) {
            fail('展开后项数过多（超过 ' + MAX_TERMS + ' 项），已放弃');
          }
        }
      }
      acc = next;
    }
    return add.apply(null, acc);
  }

  function expandNode(e) {
    var i;
    if (e.t === 'add') {
      var arr = [];
      for (i = 0; i < e.args.length; i++) arr.push(expandNode(e.args[i]));
      return add.apply(null, arr);
    }
    if (e.t === 'mul') {
      var parts = [];
      for (i = 0; i < e.args.length; i++) parts.push(expandNode(e.args[i]));
      return expandProduct(parts);
    }
    if (e.t === 'pow') {
      var b = expandNode(e.base);
      if (isNum(e.exp) && e.exp.v.d === 1n && e.exp.v.n > 0n &&
          e.exp.v.n <= 64n) {
        var n = Number(e.exp.v.n);
        var r = NUM1;
        for (i = 0; i < n; i++) r = expandProduct([r, b]);
        return r;
      }
      return pow_(b, expandNode(e.exp));
    }
    if (e.t === 'fn') return fnF(e.name, expandNode(e.arg));
    if (e.t === 'abs') return absF(expandNode(e.arg));
    return e;
  }

  function pTrim(p) {
    var n = p.length;
    while (n > 1 && p[n - 1].n === 0n) n--;
    return p.slice(0, n);
  }
  function pIsZero(p) { return p.length === 0 || (p.length === 1 && p[0].n === 0n); }
  function pIsConst(p) { return p.length <= 1; }
  function pDeg(p) { return p.length === 0 ? -1 : p.length - 1; }
  function pConstExpr(f) { return [f]; }

  function pAdd(a, b) {
    var n = Math.max(a.length, b.length), out = [], i;
    for (i = 0; i < n; i++) {
      out.push(fAdd(i < a.length ? a[i] : FZERO, i < b.length ? b[i] : FZERO));
    }
    return pTrim(out);
  }

  function pSub(a, b) {
    var n = Math.max(a.length, b.length), out = [], i;
    for (i = 0; i < n; i++) {
      out.push(fSub(i < a.length ? a[i] : FZERO, i < b.length ? b[i] : FZERO));
    }
    return pTrim(out);
  }

  function pScale(a, f) {
    var out = [];
    for (var i = 0; i < a.length; i++) out.push(fMul(a[i], f));
    return pTrim(out);
  }

  function pMul(a, b) {
    if (pIsZero(a) || pIsZero(b)) return [FZERO];
    var out = [];
    for (var i = 0; i < a.length + b.length - 1; i++) out.push(FZERO);
    for (i = 0; i < a.length; i++) {
      if (a[i].n === 0n) continue;
      for (var j = 0; j < b.length; j++) {
        if (b[j].n === 0n) continue;
        out[i + j] = fAdd(out[i + j], fMul(a[i], b[j]));
      }
    }
    return pTrim(out);
  }

  function pPow(a, n) {
    var r = [FONE];
    for (var i = 0; i < n; i++) r = pMul(r, a);
    return r;
  }

  // 返回 {q, r}，a = q*b + r
  function pDivMod(a, b) {
    a = pTrim(a);
    b = pTrim(b);
    if (pIsZero(b)) fail('多项式除法：除式为零');
    if (pDeg(a) < pDeg(b)) return { q: [FZERO], r: a };
    var q = [], i;
    for (i = 0; i <= pDeg(a) - pDeg(b); i++) q.push(FZERO);
    var r = a.slice();
    var lb = b[pDeg(b)];
    var d = pDeg(b);
    for (i = pDeg(a); i >= d; i--) {
      if (r[i] === undefined || r[i].n === 0n) continue;
      var c = fDiv(r[i], lb);
      q[i - d] = c;
      for (var j = 0; j <= d; j++) {
        r[i - d + j] = fSub(r[i - d + j], fMul(c, b[j]));
      }
    }
    return { q: pTrim(q), r: pTrim(r) };
  }

  function pDeriv(p) {
    if (p.length <= 1) return [FZERO];
    var out = [];
    for (var i = 1; i < p.length; i++) {
      out.push(fMul(p[i], new Frac(BigInt(i))));
    }
    return pTrim(out);
  }

  function pEval(p, f) {
    var r = FZERO;
    for (var i = p.length - 1; i >= 0; i--) r = fAdd(fMul(r, f), p[i]);
    return r;
  }

  function pToExpr(p) {
    var terms = [], i;
    for (i = 0; i < p.length; i++) {
      if (p[i].n === 0n) continue;
      if (i === 0) terms.push(exNum(p[i]));
      else {
        var pw = i === 1 ? exVar('x') : pow_(exVar('x'), exInt(i));
        terms.push(mul(exNum(p[i]), pw));
      }
    }
    if (terms.length === 0) return NUM0;
    return add.apply(null, terms);
  }

  function pGcd(a, b) {
    a = pTrim(a);
    b = pTrim(b);
    while (!pIsZero(b)) {
      var r = pDivMod(a, b).r;
      a = b;
      b = r;
    }
    if (pIsZero(a)) return [FZERO];
    var lead = a[pDeg(a)];
    return pScale(a, fInv(lead)); // 首一化
  }

  // 表达式 → 多项式（系数必须是有理数）；不行返回 null
  function exprToPoly(e) {
    if (e.t === 'num') return [e.v];
    if (e.t === 'var') {
      if (e.name === 'x') return [FZERO, FONE];
      return null;
    }
    if (e.t === 'const' || e.t === 'fn' || e.t === 'abs') return null;
    if (e.t === 'add') {
      var acc = [FZERO];
      for (var i = 0; i < e.args.length; i++) {
        var q = exprToPoly(e.args[i]);
        if (q === null) return null;
        acc = pAdd(acc, q);
        if (pDeg(acc) > MAX_POLY_DEG) return null;
      }
      return acc;
    }
    if (e.t === 'mul') {
      var m = [FONE];
      for (var j = 0; j < e.args.length; j++) {
        var qj = exprToPoly(e.args[j]);
        if (qj === null) return null;
        m = pMul(m, qj);
        if (pDeg(m) > MAX_POLY_DEG) return null;
      }
      return m;
    }
    if (e.t === 'pow') {
      var base = exprToPoly(e.base);
      if (base === null) return null;
      if (!isNum(e.exp) || e.exp.v.d !== 1n) return null;
      var k = e.exp.v.n;
      if (k < 0n || k > 64n) return null;
      return pPow(base, Number(k));
    }
    return null;
  }

  // 表达式 → 有理函数 {ok:true, n, d}；不行返回 null
  function exprToRat(e) {
    if (e.t === 'num') return { n: [e.v], d: [FONE] };
    if (e.t === 'var') {
      if (e.name === 'x') return { n: [FZERO, FONE], d: [FONE] };
      return null;
    }
    if (e.t === 'const' || e.t === 'fn' || e.t === 'abs') return null;
    if (e.t === 'add') {
      var acc = { n: [FZERO], d: [FONE] };
      for (var i = 0; i < e.args.length; i++) {
        var q = exprToRat(e.args[i]);
        if (q === null) return null;
        acc = {
          n: pAdd(pMul(acc.n, q.d), pMul(q.n, acc.d)),
          d: pMul(acc.d, q.d)
        };
        if (pDeg(acc.n) > MAX_POLY_DEG || pDeg(acc.d) > MAX_POLY_DEG) return null;
      }
      return ratReduce(acc.n, acc.d);
    }
    if (e.t === 'mul') {
      var m = { n: [FONE], d: [FONE] };
      for (var j = 0; j < e.args.length; j++) {
        var qj = exprToRat(e.args[j]);
        if (qj === null) return null;
        m = {
          n: pMul(m.n, qj.n),
          d: pMul(m.d, qj.d)
        };
        if (pDeg(m.n) > MAX_POLY_DEG || pDeg(m.d) > MAX_POLY_DEG) return null;
      }
      return ratReduce(m.n, m.d);
    }
    if (e.t === 'pow') {
      var base = exprToRat(e.base);
      if (base === null) return null;
      if (!isNum(e.exp) || e.exp.v.d !== 1n) return null;
      var k = e.exp.v.n;
      if (k > 64n || k < -64n) return null;
      var an = Number(k < 0n ? -k : k);
      var bp = { n: pPow(base.n, an), d: pPow(base.d, an) };
      if (k < 0n) {
        var t2 = bp.n;
        bp.n = bp.d;
        bp.d = t2;
      }
      if (pIsZero(bp.d)) return null;
      return ratReduce(bp.n, bp.d);
    }
    return null;
  }

  function ratReduce(n, d) {
    n = pTrim(n);
    d = pTrim(d);
    if (pIsZero(d)) return null;
    if (pIsZero(n)) return { n: [FZERO], d: [FONE] };
    var g = pGcd(n, d);
    if (!pIsConst(g)) {
      n = pDivMod(n, g).r; // 余式应为 0
      d = pDivMod(d, g).q;
    }
    // 分母首项归一化
    var lead = d[pDeg(d)];
    if (!fIsOne(lead)) {
      n = pScale(n, fInv(lead));
      d = pScale(d, fInv(lead));
    }
    return { n: pTrim(n), d: pTrim(d) };
  }

  /* ---------------------- 因式分解 ---------------------- */

  function polyToIntPrimitive(p) {
    var lcm = 1n, i;
    for (i = 0; i < p.length; i++) lcm = bigLcm(lcm, p[i].d);
    var ints = [];
    for (i = 0; i < p.length; i++) {
      ints.push(p[i].n * (lcm / p[i].d));
    }
    var g = 0n;
    for (i = 0; i < ints.length; i++) g = bigGcd(g, ints[i]);
    if (g > 1n) {
      for (i = 0; i < ints.length; i++) ints[i] = ints[i] / g;
    }
    if (ints[ints.length - 1] < 0n) {
      for (i = 0; i < ints.length; i++) ints[i] = -ints[i];
    }
    return ints;
  }

  function divisorList(n, cap) {
    n = bigAbs(n);
    var out = [];
    if (n === 0n) return out;
    for (var d = 1n; d * d <= n && d <= 20000n; d++) {
      if (n % d === 0n) {
        out.push(d);
        if (d * d !== n) out.push(n / d);
        if (out.length > cap) break;
      }
    }
    out.sort(function (a, b) { return a < b ? -1 : (a > b ? 1 : 0); });
    return out;
  }

  // 找出多项式的一个有理根（Frac），没有则返回 null
  function findRationalRoot(p) {
    p = pTrim(p);
    if (pDeg(p) < 1) return null;
    if (p[0].n === 0n) return FZERO;
    var c = polyToIntPrimitive(p);
    var a0 = bigAbs(c[0]);
    var an = bigAbs(c[c.length - 1]);
    if (an === 0n) return null;
    var ps = divisorList(a0, 40);
    var qs = divisorList(an, 24);
    if (ps.length === 0) ps = [1n];
    if (qs.length === 0) qs = [1n];
    var deg = c.length - 1;
    var tried = 0;
    for (var i = 0; i < ps.length; i++) {
      for (var j = 0; j < qs.length; j++) {
        var pp = ps[i], qq = qs[j];
        var signs = [1n, -1n];
        for (var s = 0; s < 2; s++) {
          var pi = pp * signs[s];
          var qj = qq;
          // 判断 Σ c_k pi^k qj^(deg-k) == 0
          var sum = 0n, ok = true;
          for (var k = 0; k <= deg; k++) {
            var pw = 1n;
            var e1 = BigInt(k), e2 = BigInt(deg - k);
            var t = 1n, base = pi, ee = e1;
            while (ee > 0n) {
              if (ee & 1n) t = t * base;
              base = base * base;
              ee = ee >> 1n;
            }
            var t2 = 1n;
            base = qj;
            ee = e2;
            while (ee > 0n) {
              if (ee & 1n) t2 = t2 * base;
              base = base * base;
              ee = ee >> 1n;
            }
            sum = sum + c[k] * t * t2;
          }
          tried++;
          if (sum === 0n) return new Frac(pi, qj);
          if (tried > 400) return null;
          ok = true;
        }
      }
    }
    return null;
  }

  function pDivLinear(p, r) { // 除以 (x - r)
    var d = pDeg(p);
    var q = [];
    for (var i = 0; i < d; i++) q.push(FZERO);
    var carry = p[d];
    for (i = d - 1; i >= 0; i--) {
      q[i] = carry;
      carry = fAdd(p[i], fMul(carry, r));
    }
    return { q: pTrim(q), rem: carry };
  }

  function quadraticRoots(p) {
    if (pDeg(p) !== 2) return null;
    var a = p[2], b = p[1], c = p[0];
    var D = fSub(fMul(b, b), fMul(fMul(exFour(), a), c));
    var sq = fSqrtExact(D);
    if (sq === null) return null;
    var twoA = fMul(new Frac(2n), a);
    return [fDiv(fAdd(fNeg(b), sq), twoA), fDiv(fSub(fNeg(b), sq), twoA)];
  }

  function exFour() { return new Frac(4n); }

  function factor(e) {
    e = simp(e);
    var vars = collectVars(e);
    if (vars.length > 1) return e;
    var internal = e;
    var back = null;
    if (vars.length === 1 && vars[0] !== 'x') {
      internal = subst(e, vars[0], X_VAR);
      back = vars[0];
    }
    var p = exprToPoly(internal);
    if (p === null || pDeg(p) < 1) return e;

    var outFactors = [];
    var coeff = FONE;
    var cur = pTrim(p);

    // 先提出 x^k
    var k = 0;
    while (cur.length > 1 && cur[0].n === 0n) {
      cur = cur.slice(1);
      k++;
    }

    // 提出首项系数，使剩下的是首一多项式
    var lead = cur[pDeg(cur)];
    coeff = fMul(coeff, lead);
    cur = pScale(cur, fInv(lead));

    var roots = [];
    var guard = 0;
    while (pDeg(cur) > 0 && guard < 64) {
      guard++;
      var r = null;
      if (pDeg(cur) === 2) {
        var qr = quadraticRoots(cur);
        if (qr !== null) {
          roots.push(qr[0]);
          roots.push(qr[1]);
          cur = [FONE];
          break;
        }
      }
      r = findRationalRoot(cur);
      if (r === null) break;
      roots.push(r);
      var dv = pDivLinear(cur, r);
      cur = dv.q;
      if (pDeg(cur) === 0) break;
    }

    if (roots.length === 0 && k === 0) {
      // 无法分解，原样返回（不报错）
      return e;
    }

    // 合并重根
    var uniq = [], mults = [];
    for (var i = 0; i < roots.length; i++) {
      var found = -1;
      for (var j = 0; j < uniq.length; j++) {
        if (fEq(uniq[j], roots[i])) { found = j; break; }
      }
      if (found < 0) {
        uniq.push(roots[i]);
        mults.push(1);
      } else {
        mults[found]++;
      }
    }

    var mulArgs = [];
    if (!fIsOne(coeff)) mulArgs.push(exNum(coeff));
    if (k > 0) mulArgs.push(pow_(X_VAR, exInt(k)));
    for (i = 0; i < uniq.length; i++) {
      var lin = add(X_VAR, exNum(fNeg(uniq[i])));
      mulArgs.push(mults[i] === 1 ? lin : pow_(lin, exInt(mults[i])));
    }
    if (pDeg(cur) > 0) mulArgs.push(pToExpr(cur));

    var out = mulArgs.length === 0 ? NUM1 : mul.apply(null, mulArgs);
    if (back) out = subst(out, 'x', exVar(back));
    return out;
  }

  /* ======================================================================
   * 5. 词法分析 + 语法分析（自己写，不用 eval / new Function）
   * ==================================================================== */

  var SUPERSCRIPT_DIGITS = {
    '\u2070': '0', '\u00b9': '1', '\u00b2': '2', '\u00b3': '3', '\u2074': '4',
    '\u2075': '5', '\u2076': '6', '\u2077': '7', '\u2078': '8', '\u2079': '9',
    '\u207a': '+', '\u207b': '-'
  };

  var FN_WORDS = {
    sin: 'sin', cos: 'cos', tan: 'tan', cot: 'cot', sec: 'sec', csc: 'csc',
    arcsin: 'asin', arccos: 'acos', arctan: 'atan',
    asin: 'asin', acos: 'acos', atan: 'atan',
    sinh: 'sinh', cosh: 'cosh', tanh: 'tanh',
    asinh: 'asinh', acosh: 'acosh', atanh: 'atanh',
    ln: 'ln', log: 'ln', lg: 'ln', exp: 'exp', abs: 'abs'
  };

  function describeTok(tk) {
    if (!tk) return '（结尾）';
    if (tk.k === 'num') return String(fToNum(tk.v));
    if (tk.k === 'var') return tk.v;
    if (tk.k === 'const') return tk.v === 'pi' ? 'π' : 'e';
    if (tk.k === 'fn') return tk.v + '（函数）';
    if (tk.k === 'op') return tk.v;
    if (tk.k === 'frac') return '\\frac';
    if (tk.k === 'sqrt') return '\\sqrt';
    return tk.k;
  }

  function tokenize(src) {
    var s = String(src);
    var toks = [];
    var i = 0;
    var n = s.length;

    function pushNum(v) { toks.push({ k: 'num', v: v }); }

    while (i < n) {
      var ch = s.charAt(i);

      if (/\s/.test(ch)) { i++; continue; }

      // ---- 十进制数 ----
      if (/[0-9]/.test(ch) || (ch === '.' && /[0-9]/.test(s.charAt(i + 1)))) {
        var ip = '';
        while (i < n && /[0-9]/.test(s.charAt(i))) { ip += s.charAt(i); i++; }
        var fp = '';
        if (s.charAt(i) === '.') {
          i++;
          while (i < n && /[0-9]/.test(s.charAt(i))) { fp += s.charAt(i); i++; }
        }
        if (ip === '' && fp === '') fail('表达式里有孤立的小数点');
        var digits = (ip === '' ? '0' : ip) + fp;
        var den = '1';
        for (var z = 0; z < fp.length; z++) den += '0';
        var numStr = digits.replace(/^0+(?=\d)/, '');
        if (numStr === '') numStr = '0';
        pushNum(new Frac(BigInt(numStr), BigInt(den)));
        continue;
      }

      // ---- 反斜杠命令 ----
      if (ch === '\\') {
        i++;
        var nm = '';
        while (i < n && /[A-Za-z]/.test(s.charAt(i))) { nm += s.charAt(i); i++; }
        if (nm === '') {
          var c2 = s.charAt(i);
          i++;
          if (c2 === '{' || c2 === '}') { toks.push({ k: c2 }); continue; }
          if (c2 === ',' || c2 === ';' || c2 === ':' || c2 === '!' ||
              c2 === ' ' || c2 === '\\') { continue; }
          fail('表达式里有多余的反斜杠');
        }
        if (nm === 'frac' || nm === 'dfrac' || nm === 'tfrac') {
          toks.push({ k: 'frac' });
          continue;
        }
        if (nm === 'sqrt') { toks.push({ k: 'sqrt' }); continue; }
        if (nm === 'cdot' || nm === 'times' || nm === 'ast' || nm === 'circ') {
          toks.push({ k: 'op', v: '*' });
          continue;
        }
        if (nm === 'div') { toks.push({ k: 'op', v: '/' }); continue; }
        if (nm === 'pi') { toks.push({ k: 'const', v: 'pi' }); continue; }
        if (nm === 'infty' || nm === 'inf') { toks.push({ k: 'inf' }); continue; }
        if (nm === 'left' || nm === 'right') {
          while (i < n && /\s/.test(s.charAt(i))) i++;
          var delim = s.charAt(i);
          i++;
          if (delim === '.') continue;
          if (delim === '\\') {
            var nm2 = '';
            while (i < n && /[A-Za-z]/.test(s.charAt(i))) { nm2 += s.charAt(i); i++; }
            if (nm2 === '{' || nm2 === '}') delim = nm2;
            else fail('\\' + nm + ' 后面的括号无法识别');
          }
          if (delim === '(' || delim === '[') { toks.push({ k: '(' }); continue; }
          if (delim === '[') { toks.push({ k: '[' }); continue; }
          if (delim === ')') { toks.push({ k: ')' }); continue; }
          if (delim === ']') { toks.push({ k: ']' }); continue; }
          if (delim === '|') { toks.push({ k: '|' }); continue; }
          if (delim === '{') { toks.push({ k: '{' }); continue; }
          if (delim === '}') { toks.push({ k: '}' }); continue; }
          fail('\\' + nm + ' 后面的括号无法识别');
        }
        if (nm === 'lbrace') { toks.push({ k: '{' }); continue; }
        if (nm === 'rbrace') { toks.push({ k: '}' }); continue; }
        if (nm === 'quad' || nm === 'qquad' || nm === 'limits' ||
            nm === 'displaystyle' || nm === 'mathrm') { continue; }
        if (nm === 'operatorname') {
          // \operatorname{sin} 之类
          while (i < n && /\s/.test(s.charAt(i))) i++;
          if (s.charAt(i) === '{') {
            i++;
            var opname = '';
            while (i < n && s.charAt(i) !== '}') { opname += s.charAt(i); i++; }
            i++;
            var canon = FN_WORDS[opname];
            if (!canon) fail('不认识的函数 \\' + opname);
            toks.push({ k: 'fn', v: canon });
            continue;
          }
          fail('\\operatorname 后面缺少 {…}');
        }
        if (FN_WORDS.hasOwnProperty(nm)) {
          toks.push({ k: 'fn', v: FN_WORDS[nm] });
          continue;
        }
        fail('不认识的函数 \\' + nm);
      }

      // ---- 字母标识符 ----
      if (/[A-Za-z]/.test(ch)) {
        var w = '';
        while (i < n && /[A-Za-z]/.test(s.charAt(i))) { w += s.charAt(i); i++; }
        if (w === 'pi') { toks.push({ k: 'const', v: 'pi' }); continue; }
        if (w === 'e') { toks.push({ k: 'const', v: 'e' }); continue; }
        if (w === 'inf' || w === 'infty') { toks.push({ k: 'inf' }); continue; }
        if (w === 'sqrt') { toks.push({ k: 'sqrt' }); continue; }
        if (FN_WORDS.hasOwnProperty(w)) { toks.push({ k: 'fn', v: FN_WORDS[w] }); continue; }
        toks.push({ k: 'var', v: w });
        continue;
      }

      // ---- 括号 ----
      if (ch === '(') { toks.push({ k: '(' }); i++; continue; }
      if (ch === '[') { toks.push({ k: '[' }); i++; continue; }
      if (ch === ')') { toks.push({ k: ')' }); i++; continue; }
      if (ch === ']') { toks.push({ k: ']' }); i++; continue; }
      if (ch === '{') { toks.push({ k: '{' }); i++; continue; }
      if (ch === '}') { toks.push({ k: '}' }); i++; continue; }
      if (ch === '|') { toks.push({ k: '|' }); i++; continue; }

      // ---- 运算符与常量符号 ----
      if (ch === '+' || ch === '-') { toks.push({ k: 'op', v: ch }); i++; continue; }
      if (ch === '-' || ch === '\u2212' || ch === '\u2013' || ch === '\u2014') {
        toks.push({ k: 'op', v: '-' }); i++; continue;
      }
      if (ch === '*' || ch === '\u00d7' || ch === '\u00b7' || ch === '\u22c5' ||
          ch === '\u2217' || ch === '\u2219') {
        toks.push({ k: 'op', v: '*' }); i++; continue;
      }
      if (ch === '/' || ch === '\u00f7') { toks.push({ k: 'op', v: '/' }); i++; continue; }
      if (ch === '^') { toks.push({ k: 'op', v: '^' }); i++; continue; }
      if (ch === '\u221a') { toks.push({ k: 'sqrt' }); i++; continue; }
      if (ch === '\u03c0') { toks.push({ k: 'const', v: 'pi' }); i++; continue; }
      if (ch === '\u221e') { toks.push({ k: 'inf' }); i++; continue; }
      if (ch === ',') { i++; continue; }

      // ---- 上标字符 ----
      if (SUPERSCRIPT_DIGITS.hasOwnProperty(ch)) {
        var sup = '';
        while (i < n && SUPERSCRIPT_DIGITS.hasOwnProperty(s.charAt(i))) {
          sup += SUPERSCRIPT_DIGITS[s.charAt(i)];
          i++;
        }
        toks.push({ k: 'op', v: '^' });
        var sign = 1;
        if (sup.charAt(0) === '-') { sign = -1; sup = sup.slice(1); }
        else if (sup.charAt(0) === '+') sup = sup.slice(1);
        pushNum(new Frac(BigInt(sign) * BigInt(sup === '' ? '0' : sup), 1n));
        continue;
      }

      if (ch === '=') fail('表达式里不能有等号');
      fail('表达式里有无法识别的字符「' + ch + '」');
    }
    return toks;
  }

  /* ---------------------- 语法分析 ---------------------- */

  function peekTok(st) { return st.i < st.toks.length ? st.toks[st.i] : null; }
  function nextTok(st) { return st.toks[st.i++]; }

  function startsFactor(tk) {
    if (!tk) return false;
    if (tk.k === 'num' || tk.k === 'const' || tk.k === 'var' ||
        tk.k === 'fn' || tk.k === 'frac' || tk.k === 'sqrt') return true;
    if (tk.k === '(' || tk.k === '[' || tk.k === '{' || tk.k === '|') return true;
    return false;
  }

  function parseAddExpr(st) {
    var e = parseMulExpr(st);
    for (;;) {
      var tk = peekTok(st);
      if (tk && tk.k === 'op' && (tk.v === '+' || tk.v === '-')) {
        nextTok(st);
        var r = parseMulExpr(st);
        e = tk.v === '+' ? add(e, r) : sub(e, r);
      } else break;
    }
    return e;
  }

  function parseMulExpr(st) {
    var e = parseUnaryExpr(st);
    for (;;) {
      var tk = peekTok(st);
      if (!tk) break;
      if (tk.k === 'op' && (tk.v === '*' || tk.v === '/')) {
        nextTok(st);
        var r = parseUnaryExpr(st);
        e = tk.v === '*' ? mul(e, r) : div(e, r);
        continue;
      }
      if (tk.k === '|' && st.barDepth > 0) break;
      if (startsFactor(tk)) {
        var r2 = parseUnaryExprNoSign(st);
        e = mul(e, r2);
        continue;
      }
      break;
    }
    return e;
  }

  function parseUnaryExpr(st) {
    var tk = peekTok(st);
    if (tk && tk.k === 'op' && (tk.v === '-' || tk.v === '+')) {
      nextTok(st);
      var e = parseUnaryExpr(st);
      return tk.v === '-' ? neg(e) : e;
    }
    return parsePowerExpr(st);
  }

  function parseUnaryExprNoSign(st) { return parsePowerExpr(st); }

  function parsePowerExpr(st) {
    var b = parseAtom(st);
    var tk = peekTok(st);
    if (tk && tk.k === 'op' && tk.v === '^') {
      nextTok(st);
      var e = parseUnaryExpr(st);
      return pow_(b, e);
    }
    return b;
  }

  var CLOSE_OF = { '(': ')', '[': ']', '{': '}' };

  function expectClose(st, openCh) {
    var want = CLOSE_OF[openCh];
    var tk = peekTok(st);
    if (!tk) fail('没有写完的括号：缺少「' + want + '」');
    if (tk.k !== want) {
      fail('括号不匹配：这里需要「' + want + '」，却遇到「' + describeTok(tk) + '」');
    }
    nextTok(st);
  }

  function isOpenTok(tk) { return !!tk && (tk.k === '(' || tk.k === '[' || tk.k === '{'); }

  function parseBracketGroup(st) {
    var tk = peekTok(st);
    if (!isOpenTok(tk)) fail('这里需要一个括号里的表达式');
    var open = tk.k;
    nextTok(st);
    var t2 = peekTok(st);
    if (t2 && t2.k === CLOSE_OF[open]) fail('括号里是空的');
    var e = parseAddExpr(st);
    expectClose(st, open);
    return e;
  }

  function parseFuncArg(st) {
    var tk = peekTok(st);
    if (!tk) fail('函数后面缺少自变量');
    if (isOpenTok(tk)) return parseBracketGroup(st);
    if (tk.k === 'op' && (tk.v === '-' || tk.v === '+')) {
      // 例如 \ln -x 不常见，按单目处理
      var e0 = parseUnaryExpr(st);
      return e0;
    }
    var a = parsePowerExpr(st);
    // \sin 2x 这类：紧跟数字时把后续紧邻因子并入参数
    if (isNum(a)) {
      while (startsFactor(peekTok(st))) {
        var f = parseUnaryExprNoSign(st);
        a = mul(a, f);
      }
    }
    return a;
  }

  function parseAtom(st) {
    var tk = peekTok(st);
    if (!tk) fail('表达式没有写完');

    if (tk.k === 'num') { nextTok(st); return exNum(tk.v); }
    if (tk.k === 'const') { nextTok(st); return exConst(tk.v); }
    if (tk.k === 'var') { nextTok(st); return exVar(tk.v); }

    if (isOpenTok(tk)) return parseBracketGroup(st);

    if (tk.k === '|') {
      nextTok(st);
      st.barDepth = (st.barDepth || 0) + 1;
      var inner = parseAddExpr(st);
      st.barDepth--;
      var close = peekTok(st);
      if (!close) fail('没有写完的绝对值：缺少「|」');
      if (close.k !== '|') fail('绝对值没有闭合：缺少「|」');
      nextTok(st);
      return absF(inner);
    }

    if (tk.k === 'fn') {
      nextTok(st);
      var fname = tk.v;
      var pw = null;
      var t2 = peekTok(st);
      if (t2 && t2.k === 'op' && t2.v === '^') {
        nextTok(st);
        pw = parseUnaryExpr(st);
      }
      if (fname === 'abs') {
        var av = parseFuncArg(st);
        var ab = absF(av);
        return pw ? pow_(ab, pw) : ab;
      }
      var arg = parseFuncArg(st);
      var fv = fnF(fname, arg);
      return pw ? pow_(fv, pw) : fv;
    }

    if (tk.k === 'frac') {
      nextTok(st);
      var num = parseBracketGroup(st);
      var den = parseBracketGroup(st);
      if (isZeroE(den)) fail('分数的分母不能为 0');
      return div(num, den);
    }

    if (tk.k === 'sqrt') {
      nextTok(st);
      var deg = null;
      if (peekTok(st) && peekTok(st).k === '[') {
        nextTok(st);
        deg = parseAddExpr(st);
        var clb = peekTok(st);
        if (!clb) fail('根号的根指数没有写完：缺少「]」');
        if (clb.k !== ']') fail('根号的根指数后面缺少「]」');
        nextTok(st);
      }
      var bt = peekTok(st);
      if (!bt) fail('根号后面缺少被开方数');
      var body;
      if (isOpenTok(bt)) body = parseBracketGroup(st);
      else body = parsePowerExpr(st);
      if (deg === null) {
        if (isNum(body) && fCmp(body.v, FZERO) >= 0) {
          var sv = fSqrtExact(body.v);
          if (sv !== null) return exNum(sv);
        }
        return pow_(body, exFrac(1, 2));
      }
      if (isZeroE(deg)) fail('根号的根指数不能为 0');
      return pow_(body, div(NUM1, deg));
    }

    if (tk.k === 'inf') {
      fail('表达式里不能出现无穷大（∞ 只能用在上下限或极限点里）');
    }

    fail('表达式里有看不懂的部分：「' + describeTok(tk) + '」');
  }

  function parse(text, varName) {
    if (text === null || text === undefined) fail('表达式是空的');
    var src = String(text);
    if (src.replace(/\s/g, '') === '') fail('表达式是空的');
    var toks = tokenize(src);
    if (toks.length === 0) fail('表达式是空的');
    var st = { toks: toks, i: 0 };
    var e = parseAddExpr(st);
    if (st.i < toks.length) {
      fail('表达式里有看不懂的部分：「' + describeTok(toks[st.i]) + '」');
    }
    if (varName !== undefined && varName !== null && varName !== '') {
      if (!/^[A-Za-z][A-Za-z0-9]*$/.test(varName)) fail('变量名不合法：' + varName);
    }
    return simp(e);
  }

  /* ======================================================================
   * 6. 印刷：pretty（Unicode 单行）与 latex
   * ==================================================================== */

  var PREC_ADD = 1, PREC_MUL = 2, PREC_NEG = 3, PREC_POW = 4, PREC_ATOM = 5;

  var SUP_MAP = {
    '0': '\u2070', '1': '\u00b9', '2': '\u00b2', '3': '\u00b3', '4': '\u2074',
    '5': '\u2075', '6': '\u2076', '7': '\u2077', '8': '\u2078', '9': '\u2079',
    '-': '\u207b', '+': '\u207a'
  };

  function supStr(s) {
    var out = '';
    for (var i = 0; i < s.length; i++) {
      var ch = s.charAt(i);
      out += SUP_MAP.hasOwnProperty(ch) ? SUP_MAP[ch] : ch;
    }
    return out;
  }

  function asExpr(e) {
    if (typeof e === 'string') return parse(e);
    return e;
  }

  function precOf(e) {
    if (e.t === 'add') return PREC_ADD;
    if (e.t === 'mul') return PREC_MUL;
    if (e.t === 'pow') return PREC_POW;
    return PREC_ATOM;
  }

  function maybeParen(s, need) { return need ? '(' + s + ')' : s; }

  // 打印“因子”：和式必须加括号
  function prPrettyFactor(e) {
    var s = prPretty(e, PREC_MUL, false);
    return (e.t === 'add') ? '(' + s + ')' : s;
  }

  // 用于打印时的符号拆分：返回 {neg:boolean, body:正数性质的表达式}
  function splitSign(e) {
    if (e.t === 'num') {
      if (e.v.n < 0n) return { neg: true, body: exNum(fNeg(e.v)) };
      return { neg: false, body: e };
    }
    if (e.t === 'mul' && e.args.length > 0 && isNum(e.args[0]) && e.args[0].v.n < 0n) {
      var c = exNum(fNeg(e.args[0].v));
      var rest = e.args.slice(1);
      var parts = [c].concat(rest);
      return { neg: true, body: parts.length === 1 ? c : exMulRaw(parts) };
    }
    return { neg: false, body: e };
  }

  function needsParenBase(e) {
    return e.t === 'add' || e.t === 'mul';
  }

  /* ------------------------- pretty ------------------------- */

  function prPretty(e, prec, isNumCtx) {
    var s;
    if (e.t === 'num') {
      s = prPrettyNum(e.v);
      if (prec === 0 && s.charAt(0) === '-') s = '\u2212' + s.slice(1);
      return s;
    }
    if (e.t === 'const') return e.name === 'pi' ? '\u03c0' : 'e';
    if (e.t === 'var') return e.name;
    if (e.t === 'abs') {
      return '|' + prPretty(e.arg, 0) + '|';
    }
    if (e.t === 'fn') {
      var nm = e.name;
      if (nm === 'ln' && e.arg.t === 'abs') return 'ln|' + prPretty(e.arg.arg, 0) + '|';
      s = nm + '(' + prPretty(e.arg, 0) + ')';
      return s;
    }
    if (e.t === 'pow') {
      var b0 = prPretty(e.base, PREC_POW + 1, false);
      var b = (e.base.t === 'add' || e.base.t === 'mul') ? '(' + b0 + ')' : b0;
      var exp = e.exp;
      if (isNum(exp)) {
        var f = exp.v;
        if (f.n === -1n && f.d === 1n) {
          return '1/' + b;
        }
        if (f.n < -1n && f.d === 1n) {
          return '1/' + b + supStr((-f.n).toString());
        }
        if (f.n === 1n && f.d > 1n) {
          var dd = f.d.toString();
          if (dd === '2') return '\u221a' + b;
          if (dd === '3') return '\u221b' + b;
          if (dd === '4') return '\u221c' + b;
          return supStr(dd) + '\u221a' + b;
        }
        if (f.d === 1n) {
          var es = f.n.toString();
          s = b + supStr(es);
          return s;
        }
        // 有理指数
        s = b + '^(' + prPrettyNum(f) + ')';
        return s;
      }
      if (isEConst(e.base)) {
        if (exp.t === 'var' && exp.name === 'x') return 'e\u02e3';
        if (exp.t === 'mul') {
          var co = null, hasX = false, other = false, i2;
          for (i2 = 0; i2 < exp.args.length; i2++) {
            var aa = exp.args[i2];
            if (isNum(aa) && aa.v.d === 1n) co = aa.v;
            else if (aa.t === 'var' && aa.name === 'x') hasX = true;
            else other = true;
          }
          if (hasX && !other) {
            if (co === null || co.n === 1n) return 'e\u02e3';
            if (co.n === -1n) return 'e\u207b\u02e3';
            return 'e' + supStr(co.n.toString()) + '\u02e3';
          }
        }
      }
      s = b + '^' + maybeParen(prPretty(exp, PREC_POW, false),
        precOf(exp) <= PREC_POW);
      return s;
    }
    if (e.t === 'mul') {
      return prPrettyMul(e);
    }
    // add
    var out = '';
    for (var i = 0; i < e.args.length; i++) {
      var sg = splitSign(e.args[i]);
      var bodyStr = prPretty(sg.body, PREC_MUL, false);
      if (i === 0) out += (sg.neg ? '\u2212' : '') + bodyStr;
      else out += (sg.neg ? ' \u2212 ' : ' + ') + bodyStr;
    }
    void prec; void isNumCtx;
    return out;
  }

  function prPrettyNum(f) {
    if (f.d === 1n) return f.n.toString();
    if (f.d > 10000n) return approxText(Number(f.n) / Number(f.d));
    return f.n.toString() + '/' + f.d.toString();
  }

  // 精确值里是否含无理成分（π、e、根式、ln/三角等），用于决定要不要附近似小数
  function hasIrrational(e) {
    if (!e) return false;
    if (e.t === 'num' || e.t === 'var') return false;
    if (e.t === 'const') return true;
    if (e.t === 'add' || e.t === 'mul') {
      for (var i = 0; i < e.args.length; i++) if (hasIrrational(e.args[i])) return true;
      return false;
    }
    if (e.t === 'pow') {
      if (!isNum(e.exp) || e.exp.v.d !== 1n) return true;
      return hasIrrational(e.base);
    }
    return true;
  }

  // 近似值文本：保留 10 位小数并去掉末尾 0（与 Python 版对齐）
  function approxText(x) {
    if (x === null || x === undefined || !isFinite(x)) return '';
    var ax = Math.abs(x), t;
    if (ax !== 0 && (ax < 1e-4 || ax >= 1e12)) t = x.toPrecision(10);
    else t = x.toFixed(10).replace(/0+$/, '').replace(/\.$/, '');
    if (t === '-0') return '0';
    return t.replace(/^-/, '\u2212');
  }

  function isReciprocal(e) {
    return e.t === 'pow' && isNum(e.exp) && e.exp.v.n === -1n && e.exp.v.d === 1n;
  }

  function joinPairs(items, mode) {
    // items: [{s:string, plain:bool}]，plain 表示数字/常量，可与后面的字母并排
    var out = '';
    for (var i = 0; i < items.length; i++) {
      if (i > 0) {
        var sep;
        if (mode === 'pretty') sep = items[i - 1].plain ? '' : '\u00b7';
        else sep = items[i - 1].plain ? ' ' : ' \\cdot ';
        out += sep;
      }
      out += items[i].s;
    }
    return out;
  }

  function prPrettyMul(e) {
    var args = e.args;
    var c = null;
    var neg = false;
    var rest = args;
    var i;
    if (isNum(args[0])) {
      c = args[0].v;
      if (c.n < 0n) { neg = true; c = fNeg(c); }
      rest = args.slice(1);
    }
    var head = neg ? '\u2212' : '';
    if (rest.length === 0) return head + prPrettyNum(c === null ? FONE : c);

    // 分母极大的系数（多半来自浮点近似）按小数显示，避免出现 2718281828459/1000000000000 这类分数
    if (c !== null && c.d > 10000n) {
      var ds = approxText(Number(c.n) / Number(c.d));
      var dits0 = [{ s: ds, plain: false }];
      for (i = 0; i < rest.length; i++) {
        dits0.push({ s: prPrettyFactor(rest[i]), plain: rest[i].t === 'num' || rest[i].t === 'const' });
      }
      return head + joinPairs(dits0, 'pretty');
    }

    var pos = [], negs = [];
    for (i = 0; i < rest.length; i++) {
      if (isReciprocal(rest[i])) negs.push(rest[i].base);
      else pos.push(rest[i]);
    }

    if (negs.length > 0) {
      // a/(b) 形式
      var numS, numNeedsP = false;
      if (pos.length === 0) {
        numS = c === null ? '1' : prPrettyNum(c);
      } else if (pos.length === 1 && (c === null || fEq(c, FONE))) {
        numS = prPretty(pos[0], PREC_MUL);
        numNeedsP = pos[0].t === 'add';
      } else {
        var nitems = [];
        if (c !== null && !fEq(c, FONE)) {
          nitems.push({ s: prPrettyNum(c), plain: c.d === 1n });
        }
        for (i = 0; i < pos.length; i++) {
          nitems.push({ s: prPrettyFactor(pos[i]), plain: pos[i].t === 'num' || pos[i].t === 'const' });
        }
        numS = joinPairs(nitems, 'pretty');
      }
      var denS, denNeedsP = false;
      if (negs.length === 1) {
        denS = prPretty(negs[0], PREC_MUL);
        denNeedsP = negs[0].t === 'add';
      } else {
        var ditems = [];
        for (i = 0; i < negs.length; i++) {
          ditems.push({ s: prPrettyFactor(negs[i]), plain: false });
        }
        denS = joinPairs(ditems, 'pretty');
      }
      if (c !== null && c.d > 1n && pos.length > 0) {
        denS = denS + '\u00b7' + c.d.toString();
      }
      return head + maybeParen(numS, numNeedsP) + '/' + maybeParen(denS, denNeedsP);
    }

    if (c === null || fEq(c, FONE)) {
      var items0 = [];
      for (i = 0; i < rest.length; i++) {
        items0.push({ s: prPrettyFactor(rest[i]), plain: rest[i].t === 'num' || rest[i].t === 'const' });
      }
      return head + joinPairs(items0, 'pretty');
    }
    if (c.d === 1n) {
      var items1 = [];
      items1.push({ s: c.n.toString(), plain: true });
      for (i = 0; i < rest.length; i++) {
        items1.push({ s: prPrettyFactor(rest[i]), plain: rest[i].t === 'num' || rest[i].t === 'const' });
      }
      return head + joinPairs(items1, 'pretty');
    }
    // 分数系数：x²/2、2x/3、(x + 1)/2
    var numer, needP2 = false;
    if (rest.length === 1) {
      var inner1 = prPretty(rest[0], PREC_MUL);
      if (c.n !== 1n) {
        numer = (rest[0].t === 'add')
          ? c.n.toString() + '(' + inner1 + ')'
          : c.n.toString() + inner1;
      } else {
        numer = inner1;
        needP2 = rest[0].t === 'add';
      }
    } else {
      var items2 = [];
      if (c.n !== 1n) items2.push({ s: c.n.toString(), plain: true });
      for (i = 0; i < rest.length; i++) {
        items2.push({ s: prPrettyFactor(rest[i]), plain: rest[i].t === 'num' || rest[i].t === 'const' });
      }
      numer = joinPairs(items2, 'pretty');
    }
    return head + maybeParen(numer, needP2) + '/' + c.d.toString();
  }

  /* ------------------------- latex ------------------------- */

  function ltNum(f) {
    if (f.d === 1n) return f.n.toString();
    var sign = f.n < 0n ? '-' : '';
    var nn = f.n < 0n ? -f.n : f.n;
    return sign + '\\frac{' + nn.toString() + '}{' + f.d.toString() + '}';
  }

  function ltParen(s) { return '\\left(' + s + '\\right)'; }

  function prLatex(e, prec) {
    var s;
    if (e.t === 'num') return ltNum(e.v);
    if (e.t === 'const') return e.name === 'pi' ? '\\pi' : 'e';
    if (e.t === 'var') return /^[A-Za-z]+$/.test(e.name) ? e.name : '\\mathrm{' + e.name + '}';
    if (e.t === 'abs') {
      return '\\left|' + prLatex(e.arg, 0) + '\\right|';
    }
    if (e.t === 'fn') {
      return '\\' + e.name + ltParen(prLatex(e.arg, 0));
    }
    if (e.t === 'pow') {
      var bStr = prLatex(e.base, PREC_POW + 1);
      if (e.base.t === 'add' || e.base.t === 'mul' || e.base.t === 'num') {
        bStr = ltParen(bStr);
      }
      var exp = e.exp;
      if (isNum(exp)) {
        var f = exp.v;
        if (f.n === -1n && f.d === 1n) {
          return '\\frac{1}{' + prLatex(e.base, 0) + '}';
        }
        if (f.n === 1n && f.d > 1n) {
          if (f.d === 2n) return '\\sqrt{' + prLatex(e.base, 0) + '}';
          return '\\sqrt[' + f.d.toString() + ']{' + prLatex(e.base, 0) + '}';
        }
        if (f.d === 1n) {
          return bStr + '^{' + f.n.toString() + '}';
        }
        return bStr + '^{' + ltNum(f) + '}';
      }
      return bStr + '^{' + prLatex(exp, 0) + '}';
    }
    if (e.t === 'mul') {
      return prLatexMul(e);
    }
    // add
    var out = '';
    for (var i = 0; i < e.args.length; i++) {
      var sg = splitSign(e.args[i]);
      var bodyStr = prLatex(sg.body, PREC_MUL);
      if (i === 0) out += (sg.neg ? '-' : '') + bodyStr;
      else out += (sg.neg ? ' - ' : ' + ') + bodyStr;
    }
    void prec;
    return out;
  }

  function prLatexMul(e) {
    var args = e.args;
    var c = null;
    var neg = false;
    var rest = args;
    var i;
    if (isNum(args[0])) {
      c = args[0].v;
      if (c.n < 0n) { neg = true; c = fNeg(c); }
      rest = args.slice(1);
    }
    var head = neg ? '-' : '';
    if (rest.length === 0) return head + ltNum(c === null ? FONE : c);

    var pos = [], negs = [];
    for (i = 0; i < rest.length; i++) {
      if (isReciprocal(rest[i])) negs.push(rest[i].base);
      else pos.push(rest[i]);
    }

    function joinL(items) {
      var out = '';
      for (var j = 0; j < items.length; j++) {
        if (j > 0) out += items[j - 1].plain ? ' ' : ' \\cdot ';
        out += items[j].s;
      }
      return out;
    }

    if (negs.length > 0) {
      var numItems = [], denItems = [];
      if (pos.length === 0) {
        numItems.push({ s: c === null ? '1' : ltNum(c), plain: true });
      } else if (c !== null && !fEq(c, FONE)) {
        numItems.push({ s: ltNum(c), plain: c.d === 1n });
      }
      for (i = 0; i < pos.length; i++) {
        numItems.push({ s: prLatex(pos[i], PREC_MUL), plain: pos[i].t === 'const' || pos[i].t === 'num' });
      }
      for (i = 0; i < negs.length; i++) {
        denItems.push({ s: prLatex(negs[i], PREC_MUL), plain: false });
      }
      if (c !== null && c.d > 1n && pos.length > 0) {
        denItems.push({ s: c.d.toString(), plain: false });
      }
      return head + '\\frac{' + joinL(numItems) + '}{' + joinL(denItems) + '}';
    }

    var items = [];
    if (c !== null && !fEq(c, FONE)) {
      if (c.d === 1n) items.push({ s: c.n.toString(), plain: true });
    }
    for (i = 0; i < rest.length; i++) {
      items.push({ s: prLatex(rest[i], PREC_MUL), plain: rest[i].t === 'const' || rest[i].t === 'num' });
    }
    var body = joinL(items);
    if (c !== null && c.d > 1n) {
      var fixed = [];
      if (c.n !== 1n) fixed.push({ s: c.n.toString(), plain: true });
      for (i = 0; i < rest.length; i++) {
        fixed.push({ s: prLatex(rest[i], PREC_MUL), plain: rest[i].t === 'const' || rest[i].t === 'num' });
      }
      return head + '\\frac{' + joinL(fixed) + '}{' + c.d.toString() + '}';
    }
    return head + body;
  }

  function pretty(e) { return prPretty(asExpr(e), 0, false); }
  function latex(e) { return prLatex(asExpr(e), 0); }

  function latex_of_value(text) {
    var t = String(text === null || text === undefined ? '' : text).trim();
    if (t === '') fail('数值是空的');
    if (t === '\u221e' || t === '\\infty' || t === 'inf' || t === 'infty') return '\\infty';
    if (t === '-\u221e' || t === '-\\infty' || t === '-inf' || t === '-infty') return '-\\infty';
    var e = parse(t);
    return prLatex(e, 0);
  }

  /* ======================================================================
   * 7. 求导
   * ==================================================================== */

  function dNode(e, v) {
    if (e.t === 'num' || e.t === 'const') return NUM0;
    if (e.t === 'var') return e.name === v ? NUM1 : NUM0;

    if (e.t === 'add') {
      var ds = [];
      for (var i = 0; i < e.args.length; i++) ds.push(dNode(e.args[i], v));
      return add.apply(null, ds);
    }

    if (e.t === 'mul') {
      // 商的形式：P * D^{-1}，直接用 (P'D − P D')/D²
      var idx = -1, cnt = 0, k;
      for (k = 0; k < e.args.length; k++) {
        if (isReciprocal(e.args[k])) { cnt++; idx = k; }
      }
      if (cnt === 1 && e.args.length >= 2) {
        var den = e.args[idx].base;
        var rest = [];
        for (k = 0; k < e.args.length; k++) {
          if (k !== idx) rest.push(e.args[k]);
        }
        var P = rest.length === 1 ? rest[0] : exMulRaw(rest);
        var dP = dNode(P, v);
        var dD = dNode(den, v);
        return div(sub(mul(dP, den), mul(P, dD)), pow_(den, NUM2));
      }
      // 乘积法则
      var terms = [];
      for (k = 0; k < e.args.length; k++) {
        var da = dNode(e.args[k], v);
        if (isZeroE(da)) continue;
        var parts = e.args.slice();
        parts[k] = da;
        terms.push(mul.apply(null, parts));
      }
      return add.apply(null, terms);
    }

    if (e.t === 'pow') {
      var B = e.base, E = e.exp;
      var dB = dNode(B, v);
      var dE = dNode(E, v);
      if (isZeroE(dE)) {
        if (isZeroE(dB)) return NUM0;
        return mul(mul(E, pow_(B, sub(E, NUM1))), dB);
      }
      if (!containsVar(B, v)) {
        // B 是常数：d(B^E) = B^E · ln B · E'
        var lnB = (isEConst(B)) ? NUM1 : fnF('ln', B);
        return mul(mul(pow_(B, E), lnB), dE);
      }
      // 一般幂指函数：B^E · (E' ln B + E·B'/B)
      return mul(pow_(B, E),
        add(mul(dE, fnF('ln', B)), div(mul(E, dB), B)));
    }

    if (e.t === 'fn') {
      var u = e.arg;
      var du = dNode(u, v);
      var nm = e.name;
      var g;
      switch (nm) {
        case 'sin': g = fnF('cos', u); break;
        case 'cos': g = neg(fnF('sin', u)); break;
        case 'tan': g = div(NUM1, pow_(fnF('cos', u), NUM2)); break;
        case 'cot': g = neg(div(NUM1, pow_(fnF('sin', u), NUM2))); break;
        case 'sec': g = mul(fnF('sec', u), fnF('tan', u)); break;
        case 'csc': g = neg(mul(fnF('csc', u), fnF('cot', u))); break;
        case 'asin': g = div(NUM1, pow_(sub(NUM1, pow_(u, NUM2)), exFrac(1, 2))); break;
        case 'acos': g = neg(div(NUM1, pow_(sub(NUM1, pow_(u, NUM2)), exFrac(1, 2)))); break;
        case 'atan': g = div(NUM1, add(NUM1, pow_(u, NUM2))); break;
        case 'sinh': g = fnF('cosh', u); break;
        case 'cosh': g = fnF('sinh', u); break;
        case 'tanh': g = div(NUM1, pow_(fnF('cosh', u), NUM2)); break;
        case 'asinh': g = div(NUM1, pow_(add(pow_(u, NUM2), NUM1), exFrac(1, 2))); break;
        case 'acosh': g = div(NUM1, pow_(sub(pow_(u, NUM2), NUM1), exFrac(1, 2))); break;
        case 'atanh': g = div(NUM1, sub(NUM1, pow_(u, NUM2))); break;
        case 'ln': g = div(NUM1, u); break;
        default: fail('暂时不会求这个函数的导数：' + nm);
      }
      return mul(g, du);
    }

    if (e.t === 'abs') {
      // d|u| = (u/|u|)·u'；在 u = 0 处不可导
      return mul(div(e.arg, absF(e.arg)), dNode(e.arg, v));
    }

    fail('遇到了无法求导的表达式');
  }

  function derivative(e, varName, order) {
    var v = (varName === undefined || varName === null || varName === '') ? 'x' : String(varName);
    var n = (order === undefined || order === null) ? 1 : order;
    if (typeof n !== 'number' || !isFinite(n) || n < 0 || Math.floor(n) !== n) {
      fail('求导阶数必须是 0 或正整数');
    }
    var cur = simp(asExpr(e));
    for (var i = 0; i < n; i++) cur = simp(dNode(cur, v));
    return cur;
  }

  /* ======================================================================
   * 8. 不定积分
   * ==================================================================== */

  var INT_DEPTH_LIMIT = 12;

  function fAbsFrac(f) { return new Frac(f.n < 0n ? -f.n : f.n, f.d); }

  function fPow(a, k) { // Frac 的整数幂（k 是 BigInt）
    if (k >= 0n) return new Frac(bigPowExact(a.n, k), bigPowExact(a.d, k));
    var kk = -k;
    return new Frac(bigPowExact(a.d, kk), bigPowExact(a.n, kk));
  }

  function sqrtExpr(f) {
    var s = fSqrtExact(f);
    if (s !== null) return exNum(s);
    return pow_(exNum(f), exFrac(1, 2));
  }

  function lnAbs(u) { return fnF('ln', absF(u)); }

  // 线性式判定：a*x + b（内部变量恒为 x）
  function linearOf(e, v) {
    if (!containsVar(e, v)) return { a: FZERO, b: e };
    if (v !== 'x') return null;
    var p = exprToPoly(expand(e));
    if (!p) return null;
    if (pDeg(p) > 1) return null;
    var a = p.length > 1 ? p[1] : FZERO;
    var b = p.length > 0 ? p[0] : FZERO;
    if (a.n === 0n) return { a: FZERO, b: e };
    return { a: a, b: exNum(b) };
  }

  function methodForPower(base, v) {
    if (isVarE(base, v)) return '幂函数公式';
    return '换元 u = ' + pretty(base);
  }

  /* --------------------------- 有理函数积分 --------------------------- */

  function solveFractionSystem(A, b) {
    var n = A.length;
    var M = [], y = [], i, j;
    for (i = 0; i < n; i++) { M.push(A[i].slice()); y.push(b[i]); }
    for (var col = 0; col < n; col++) {
      var piv = -1;
      for (i = col; i < n; i++) if (!fIsZero(M[i][col])) { piv = i; break; }
      if (piv < 0) return null;
      var tmp = M[col]; M[col] = M[piv]; M[piv] = tmp;
      var ty = y[col]; y[col] = y[piv]; y[piv] = ty;
      var pv = M[col][col];
      for (j = col; j < n; j++) M[col][j] = fDiv(M[col][j], pv);
      y[col] = fDiv(y[col], pv);
      for (var r2 = 0; r2 < n; r2++) {
        if (r2 === col || fIsZero(M[r2][col])) continue;
        var fac = M[r2][col];
        for (j = col; j < n; j++) M[r2][j] = fSub(M[r2][j], fMul(fac, M[col][j]));
        y[r2] = fSub(y[r2], fMul(fac, y[col]));
      }
    }
    return y;
  }

  // 把分母分解为一次因式（含重数）+ 剩下的低次不可约式
  function factorDenom(d) {
    var cur = pTrim(d);
    var factors = [];
    for (var guard = 0; guard < 40; guard++) {
      var deg = pDeg(cur);
      if (deg <= 0) return { factors: factors, resid: [FONE] };
      if (deg === 1) {
        var root = fDiv(fNeg(cur[0]), cur[1]);
        factors.push({ root: root, mult: 1 });
        return { factors: factors, resid: [FONE] };
      }
      if (deg === 2) {
        var rs = quadraticRoots(cur);
        if (rs) {
          factors.push({ root: rs[0], mult: 1 });
          factors.push({ root: rs[1], mult: 1 });
          return { factors: factors, resid: [FONE] };
        }
        return { factors: factors, resid: cur };
      }
      var r2 = findRationalRoot(cur);
      if (r2 === null) return null;
      var mult = 0;
      while (pDeg(cur) > 0 && fIsZero(pEval(cur, r2))) {
        cur = pDivLinear(cur, r2).q;
        mult++;
      }
      factors.push({ root: r2, mult: mult });
    }
    return null;
  }

  function polyIntExpr(p, v) {
    var terms = [];
    for (var i = 0; i < p.length; i++) {
      if (p[i].n === 0n) continue;
      var f = fDiv(p[i], new Frac(BigInt(i + 1)));
      terms.push(i === 0 ? mul(exNum(f), exVar(v)) : mul(exNum(f), pow_(exVar(v), exInt(i + 1))));
    }
    if (terms.length === 0) return NUM0;
    return add.apply(null, terms);
  }

  // 处理 (B1 x + B0)/q，q 是二次不可约（或判别式非完全平方）
  function quadTermIntegral(B1, B0, q, v) {
    var a2 = q[2], a1 = q[1], a0 = q[0];
    var disc = fSub(fMul(a1, a1), fMul(fMul(new Frac(4n), a2), a0));
    var terms = [];
    var qExpr = pToExpr(q, v);
    if (!fIsZero(B1)) {
      var k1 = fDiv(B1, fMul(new Frac(2n), a2));
      terms.push(mul(exNum(k1), lnAbs(qExpr)));
    }
    var k0 = fSub(B0, fDiv(fMul(B1, a1), fMul(new Frac(2n), a2)));
    if (!fIsZero(k0)) {
      var S = sqrtExpr(fAbsFrac(disc));
      var lin = pToExpr([a1, fMul(new Frac(2n), a2)], v); // 2a2 x + a1
      if (disc.n < 0n) {
        terms.push(mul(div(mul(exNum(k0), NUM2), S), fnF('atan', div(lin, S))));
      } else {
        terms.push(mul(div(exNum(k0), S),
          lnAbs(div(sub(lin, S), add(lin, S)))));
      }
    }
    if (terms.length === 0) return { expr: NUM0, method: '部分分式' };
    return { expr: add.apply(null, terms), method: '部分分式' };
  }

  function intRational(rat, v) {
    var n = pTrim(rat.n), d = pTrim(rat.d);
    if (pIsZero(d)) fail('分母是零多项式，无法积分');
    if (pIsZero(n)) return { expr: NUM0, method: '零函数' };
    var out = NUM0;
    if (pDeg(n) >= pDeg(d)) {
      var qr = pDivMod(n, d);
      out = polyIntExpr(qr.q, v);
      n = pTrim(qr.r);
      if (pDeg(n) < 0) return { expr: simp(out), method: '多项式积分' };
    }
    var fd = factorDenom(d);
    if (fd === null) {
      fail('分母无法在有理数范围内分解成一次因式，暂不支持这个有理式');
    }
    var factors = fd.factors, resid = fd.resid;
    // 合并相同根
    var merged = [];
    for (var i = 0; i < factors.length; i++) {
      var found = false;
      for (var j = 0; j < merged.length; j++) {
        if (fEq(merged[j].root, factors[i].root)) {
          merged[j].mult += factors[i].mult;
          found = true;
          break;
        }
      }
      if (!found) merged.push({ root: factors[i].root, mult: factors[i].mult });
    }
    var residDeg = pDeg(resid);
    var hasResid = !(residDeg <= 0);
    var unknowns = [];
    for (i = 0; i < merged.length; i++) {
      for (var k = 1; k <= merged[i].mult; k++) unknowns.push({ kind: 'lin', idx: i, k: k });
    }
    if (hasResid) {
      unknowns.push({ kind: 'quad', idx: 0 });
      unknowns.push({ kind: 'quad', idx: 1 });
    }
    var M = unknowns.length;

    // 采样点
    var samples = [];
    var attempts = 0;
    while (samples.length < M && attempts < 200) {
      var s = new Frac(BigInt(2 * attempts + 1), 2n);
      attempts++;
      var bad = false;
      for (i = 0; i < merged.length; i++) if (fEq(s, merged[i].root)) bad = true;
      if (bad) continue;
      if (fIsZero(pEval(d, s))) continue;
      samples.push(s);
    }
    if (samples.length < M) fail('部分分式方程组无法求解');

    // 每个一次因式的“其余部分”多项式
    var othersPoly = [];
    for (i = 0; i < merged.length; i++) {
      var cur = d;
      for (var t = 0; t < merged[i].mult; t++) cur = pDivLinear(cur, merged[i].root).q;
      othersPoly.push(pTrim(cur));
    }
    var qlin = null;
    if (hasResid) qlin = pDivMod(d, resid).q;

    var A = [], rhs = [];
    for (i = 0; i < M; i++) {
      var sp = samples[i];
      var row = [];
      for (var u = 0; u < unknowns.length; u++) {
        var un = unknowns[u];
        if (un.kind === 'lin') {
          var f0 = merged[un.idx];
          var w = pEval(othersPoly[un.idx], sp);
          var pw = fPow(fSub(sp, f0.root), BigInt(f0.mult - un.k));
          row.push(fMul(w, pw));
        } else {
          var base = pEval(qlin, sp);
          row.push(un.idx === 1 ? fMul(base, sp) : base);
        }
      }
      A.push(row);
      rhs.push(pEval(n, sp));
    }
    var sol = solveFractionSystem(A, rhs);
    if (sol === null) fail('部分分式系数求解失败');

    var terms = [out];
    for (var u2 = 0; u2 < unknowns.length; u2++) {
      var un2 = unknowns[u2];
      if (un2.kind !== 'lin') continue;
      var f1 = merged[un2.idx];
      var c = sol[u2];
      if (fIsZero(c)) continue;
      var baseVar = sub(exVar(v), exNum(f1.root));
      if (un2.k === 1) {
        terms.push(mul(exNum(c), lnAbs(baseVar)));
      } else {
        var denom = fMul(new Frac(BigInt(-(un2.k - 1))), FONE);
        var coef = fDiv(c, new Frac(BigInt(-(un2.k - 1))));
        terms.push(mul(exNum(coef), pow_(baseVar, exInt(-(un2.k - 1)))));
        void denom;
      }
    }
    if (hasResid) {
      var B0 = sol[unknowns.length - 2];
      var B1 = sol[unknowns.length - 1];
      var qt = quadTermIntegral(B1, B0, resid, v);
      terms.push(qt.expr);
    }
    var res = add.apply(null, terms);
    return { expr: simp(res), method: '部分分式' };
  }

  /* --------------------------- 各类规则 --------------------------- */

  function intPow(e, v) {
    var b = e.base, ex = e.exp;
    if (!isNum(ex)) {
      // 例如 e^x（exp 被规范成 pow(e, x)），指数含变量
      if (isEConst(b)) {
        var linE = linearOf(ex, v);
        if (linE && linE.a.n !== 0n) {
          return {
            expr: mul(div(pow_(b, ex), exNum(linE.a)), NUM1),
            method: '指数函数公式'
          };
        }
      }
      if (isNum(b)) {
        var linN = linearOf(ex, v);
        if (linN && linN.a.n !== 0n) {
          var lnb = fnF('ln', b);
          return { expr: div(pow_(b, ex), mul(exNum(linN.a), lnb)), method: '指数函数公式' };
        }
      }
      if (isEConst(b)) {
        fail('e 的指数不是一次式，没有初等原函数（例如 e^(-x²) 无法用初等函数表示）');
      }
      fail('暂时求不出这个幂的初等原函数');
    }
    var c = ex.v;
    // 三角函数的特殊幂
    if (b.t === 'fn' && (b.name === 'sec' || b.name === 'cos' || b.name === 'sin')) {
      var lu = linearOf(b.arg, v);
      if (lu && lu.a.n !== 0n) {
        if (b.name === 'sec' && fEq(c, FTWO)) {
          return { expr: div(fnF('tan', b.arg), exNum(lu.a)), method: '三角积分公式' };
        }
        if (b.name === 'cos' && fEq(c, exInt(-2).v)) {
          return { expr: div(fnF('tan', b.arg), exNum(lu.a)), method: '三角积分公式' };
        }
        if (b.name === 'sin' && fEq(c, exInt(-2).v)) {
          return { expr: neg(div(fnF('cot', b.arg), exNum(lu.a))), method: '三角积分公式' };
        }
        if (fEq(c, FTWO) && (b.name === 'sin' || b.name === 'cos')) {
          // ∫ sin²u dx = x/2 − sin(2u)/(4a)；∫ cos²u dx = x/2 + sin(2u)/(4a)
          var xLin = div(sub(b.arg, lu.b), exNum(lu.a));
          var sin2u = div(fnF('sin', mul(NUM2, b.arg)), exNum(fMul(new Frac(4n), lu.a)));
          var F2 = (b.name === 'sin') ? sub(div(xLin, NUM2), sin2u) : add(div(xLin, NUM2), sin2u);
          return { expr: F2, method: '三角积分公式' };
        }
      }
    }
    var NEG_HALF = new Frac(-1n, 2n);
    if (fEq(c, NEG_HALF)) {
      var bp = exprToPoly(expand(b));
      if (bp && pDeg(bp) === 2 && fIsZero(bp[1])) {
        var A0 = bp[0];
        if (fEq(bp[2], FNEG1) && fIsPos(A0)) {
          // ∫ dx/√(A² − x²) = asin(x/A)
          return { expr: fnF('asin', div(exVar(v), sqrtExpr(A0))), method: '反三角函数公式' };
        }
        if (fEq(bp[2], FONE) && fIsPos(A0)) {
          // ∫ dx/√(x² + A²) = asinh(x/A)
          return { expr: fnF('asinh', div(exVar(v), sqrtExpr(A0))), method: '反双曲函数公式' };
        }
      }
    }
    var lin = linearOf(b, v);
    if (lin && lin.a.n !== 0n) {
      if (fEq(c, NEG1.v)) {
        return { expr: div(lnAbs(b), exNum(lin.a)), method: '对数公式' };
      }
      var np1 = fAdd(c, FONE);
      var coef = fMul(lin.a, np1);
      var m = methodForPower(b, v);
      return { expr: div(pow_(b, exNum(np1)), exNum(coef)), method: m };
    }
    fail('暂时求不出这个幂的初等原函数');
  }

  function intFn(e, v) {
    var u = e.arg;
    var lin = linearOf(u, v);
    if (!lin || lin.a.n === 0n) {
      fail('函数 ' + e.name + ' 里面的东西不是一次式，暂时求不出初等原函数');
    }
    var inv = exNum(fInv(lin.a));
    var nm = e.name;
    var F = null, method = '三角公式';
    switch (nm) {
      case 'sin': F = neg(fnF('cos', u)); break;
      case 'cos': F = fnF('sin', u); break;
      case 'tan': F = neg(lnAbs(fnF('cos', u))); method = '对数公式'; break;
      case 'cot': F = lnAbs(fnF('sin', u)); method = '对数公式'; break;
      case 'sec': F = lnAbs(add(fnF('sec', u), fnF('tan', u))); method = '对数公式'; break;
      case 'csc': F = lnAbs(sub(fnF('csc', u), fnF('cot', u))); method = '对数公式'; break;
      case 'ln': F = sub(mul(u, fnF('ln', u)), u); method = '分部积分'; break;
      case 'exp': F = pow_(E_CONST, u); method = '指数公式'; break;
      case 'sinh': F = fnF('cosh', u); break;
      case 'cosh': F = fnF('sinh', u); break;
      case 'tanh': F = fnF('ln', fnF('cosh', u)); method = '对数公式'; break;
      case 'asin':
        F = add(mul(u, fnF('asin', u)), pow_(sub(NUM1, pow_(u, NUM2)), exFrac(1, 2)));
        method = '分部积分';
        break;
      case 'atan':
        F = sub(mul(u, fnF('atan', u)), mul(exFrac(1, 2), fnF('ln', add(NUM1, pow_(u, NUM2)))));
        method = '分部积分';
        break;
      default:
        fail('暂时不会对这个函数求不定积分：' + nm);
    }
    return { expr: mul(inv, F), method: method };
  }

  // 把含变量因子列表整理成 {powx:n, lnv:bool, expArgs:[], trig:[], other:[]}
  function classifyDeps(deps, v) {
    var info = { powxSum: FZERO, lnv: false, expArg: null, trig: null, other: [] };
    for (var i = 0; i < deps.length; i++) {
      var f = deps[i];
      if (isVarE(f, v)) { info.powxSum = fAdd(info.powxSum, FONE); continue; }
      if (f.t === 'pow' && isVarE(f.base, v) && isNum(f.exp) && f.exp.v.d === 1n) {
        info.powxSum = fAdd(info.powxSum, f.exp.v);
        continue;
      }
      if (f.t === 'fn' && f.name === 'ln' && isVarE(f.arg, v)) { info.lnv = true; continue; }
      if (f.t === 'pow' && isEConst(f.base)) {
        var l1 = linearOf(f.exp, v);
        if (l1 && l1.a.n !== 0n) { info.expArg = f; continue; }
      }
      if (f.t === 'fn' && (f.name === 'sin' || f.name === 'cos')) {
        var l2 = linearOf(f.arg, v);
        if (l2 && l2.a.n !== 0n) { info.trig = f; continue; }
      }
      info.other.push(f);
    }
    return info;
  }

  // ∫ x^n e^{ax+b}：解 P' + aP = x^n，结果 e^{ax+b}·P(x)（精确有理系数）
  function intXnExp(nF, expFactor, v) {
    var lin = linearOf(expFactor.exp, v);
    var a = lin.a;
    var n = nF.n;
    if (n < 0n || nF.d !== 1n) return null;
    var N = Number(n);
    var c = [];
    var k;
    for (k = 0; k <= N + 1; k++) c.push(FZERO);
    for (var j = N; j >= 0; j--) {
      var rhs = (j === N) ? FONE : FZERO;
      var next = (j + 1 <= N) ? c[j + 1] : FZERO;
      c[j] = fDiv(fSub(rhs, fMul(new Frac(BigInt(j + 1)), next)), a);
    }
    var P = [];
    for (k = 0; k <= N; k++) {
      if (fIsZero(c[k])) continue;
      var term = mul(exNum(c[k]), k === 0 ? NUM1 : (k === 1 ? exVar(v) : pow_(exVar(v), exInt(k))));
      P.push(term);
    }
    if (P.length === 0) return null;
    return mul(expFactor, P.length === 1 ? P[0] : add.apply(null, P));
  }

  // ∫ x^n sin(ax+b) / cos(ax+b)，递归
  function intXnTrig(nF, trigName, arg, v) {
    var lin = linearOf(arg, v);
    var a = lin.a;
    var n = nF.n;
    if (n < 0n || nF.d !== 1n) return null;
    var xn = n === 0n ? NUM1 : (n === 1n ? exVar(v) : pow_(exVar(v), exInt(Number(n))));
    if (trigName === 'sin') {
      var t1 = neg(div(mul(xn, fnF('cos', arg)), exNum(a)));
      if (n === 0n) return t1;
      var p1 = intXnTrig(fSub(nF, FONE), 'cos', arg, v);
      if (p1 === null) return null;
      return add(t1, mul(exNum(fDiv(nF, a)), p1));
    }
    var t2 = div(mul(xn, fnF('sin', arg)), exNum(a));
    if (n === 0n) return t2;
    var p2 = intXnTrig(fSub(nF, FONE), 'sin', arg, v);
    if (p2 === null) return null;
    return sub(t2, mul(exNum(fDiv(nF, a)), p2));
  }

  function intComposite(e, v) {
    // 1) 有理式
    var rat = exprToRat(e);
    if (rat !== null) {
      var r = intRational(rat, v);
      if (r) return r;
    }
    var deps = [], consts = [];
    for (var i = 0; i < e.args.length; i++) {
      if (containsVar(e.args[i], v)) deps.push(e.args[i]);
      else consts.push(e.args[i]);
    }
    var cExpr = consts.length === 0 ? NUM1 : (consts.length === 1 ? consts[0] : exMulRaw(consts));
    var info = classifyDeps(deps, v);

    if (info.lnv && info.other.length === 0 && !info.expArg && !info.trig) {
      // ∫ x^m ln x
      var m = info.powxSum;
      if (fEq(m, NEG1)) {
        return { expr: mul(exNum(FHALF), pow_(fnF('ln', exVar(v)), NUM2)), method: '换元 u = ln x' };
      }
      var mp1 = fAdd(m, FONE);
      var xmp1 = pow_(exVar(v), exNum(mp1));
      var t1 = div(mul(xmp1, fnF('ln', exVar(v))), exNum(mp1));
      var t2 = div(xmp1, exNum(fMul(mp1, mp1)));
      return { expr: mul(cExpr, sub(t1, t2)), method: '分部积分' };
    }
    if (info.expArg && info.other.length === 0 && !info.lnv && !info.trig) {
      var re = intXnExp(info.powxSum, info.expArg, v);
      if (re !== null) return { expr: mul(cExpr, re), method: '分部积分' };
    }
    if (info.trig && info.other.length === 0 && !info.lnv && !info.expArg) {
      var rt = intXnTrig(info.powxSum, info.trig.name, info.trig.arg, v);
      if (rt !== null) return { expr: mul(cExpr, rt), method: '分部积分' };
    }
    fail('暂时求不出这个函数的初等原函数');
  }

  function intNode(e, v, depth) {
    if (depth === undefined) depth = INT_DEPTH_LIMIT;
    if (depth <= 0) fail('积分链条太长，已放弃');
    e = simp(e);

    if (!containsVar(e, v)) {
      return { expr: mul(e, exVar(v)), method: '常数公式' };
    }

    if (e.t === 'add') {
      var terms = [], ms = [];
      for (var i = 0; i < e.args.length; i++) {
        var r = intNode(e.args[i], v, depth - 1);
        terms.push(r.expr);
        if (ms.indexOf(r.method) < 0) ms.push(r.method);
      }
      return { expr: add.apply(null, terms), method: ms.join('；') };
    }

    if (e.t === 'mul') {
      var consts = [], deps = [];
      for (var j = 0; j < e.args.length; j++) {
        if (containsVar(e.args[j], v)) deps.push(e.args[j]);
        else consts.push(e.args[j]);
      }
      if (deps.length === 1) {
        var rr = intNode(deps[0], v, depth - 1);
        var cE = consts.length === 0 ? NUM1 :
          (consts.length === 1 ? consts[0] : exMulRaw(consts));
        return { expr: mul(cE, rr.expr), method: rr.method };
      }
      return intComposite(e, v);
    }

    if (e.t === 'pow' || e.t === 'fn') {
      var firstErr = null;
      try {
        return e.t === 'pow' ? intPow(e, v) : intFn(e, v);
      } catch (er) {
        if (!er || er.name !== 'CalcError') throw er;
        firstErr = er;
      }
      // 公式不对路时，再按有理函数处理（例如 1/(x²−1)）
      var rat0 = exprToRat(e);
      if (rat0 !== null) {
        var rq0 = intRational(rat0, v);
        if (rq0) return rq0;
      }
      throw firstErr;
    }

    fail('暂时求不出这个函数的初等原函数');
  }

  function integrate(e, varName) {
    var v = (varName === undefined || varName === null || varName === '') ? 'x' : String(varName);
    var t = toInternalVar(simp(asExpr(e)), v);
    try {
      var out = intNode(t.expr, 'x');
      return {
        ok: true,
        result: fromInternalVar(simp(out.expr), t.back),
        method: out.method,
        note: ''
      };
    } catch (err) {
      if (err && err.name === 'CalcError') {
        return { ok: false, result: null, method: '', note: err.message };
      }
      throw err;
    }
  }

  /* ======================================================================
   * 7. 定积分（先符号，失败再自适应 Simpson）
   * ==================================================================== */

  function parseBound(text) {
    var s = String(text == null ? '' : text).trim();
    s = s.replace(/\\left|\\right/g, '').replace(/\$/g, '').trim();
    if (/^[+]?\s*(\\?infty|\\?inf|∞)$/.test(s)) return { inf: true, sign: 1 };
    if (/^[-−]\s*(\\?infty|\\?inf|∞)$/.test(s)) return { inf: true, sign: -1 };
    if (s === '') fail('积分上下限不能为空');
    return { inf: false, expr: parse(s, 'x') };
  }

  function piMultiple(e) {
    if (isPi(e)) return FONE;
    if (e.t === 'num') return fIsZero(e.v) ? FZERO : null;
    if (e.t === 'pow' && isPi(e.base) && isNum(e.exp) && fIsOne(e.exp.v)) return FONE;
    if (e.t === 'mul') {
      var coef = FONE, sawPi = false;
      for (var i = 0; i < e.args.length; i++) {
        var a = e.args[i];
        if (isPi(a)) { if (sawPi) return null; sawPi = true; }
        else if (a.t === 'pow' && isPi(a.base) && isNum(a.exp) && fIsOne(a.exp.v)) {
          if (sawPi) return null; sawPi = true;
        } else if (isNum(a)) coef = fMul(coef, a.v);
        else return null;
      }
      return sawPi ? coef : null;
    }
    if (e.t === 'add') {
      var s = FZERO;
      for (var j = 0; j < e.args.length; j++) {
        var t2 = piMultiple(e.args[j]);
        if (t2 === null) return null;
        s = fAdd(s, t2);
      }
      return s;
    }
    return null;
  }

  var TRIG_SIN_D = null, TRIG_COS_D = null;

  function trigKeys() {
    if (TRIG_SIN_D) return;
    var s45 = div(sqrtExpr(FTWO), NUM2);
    var s30 = div(sqrtExpr(FTHREE), NUM2);
    TRIG_SIN_D = { 0: NUM0, 30: exNum(FHALF), 45: s45, 60: s30, 90: NUM1 };
    TRIG_COS_D = { 0: NUM1, 30: s30, 45: s45, 60: exNum(FHALF), 90: NUM0 };
  }

  function trigExact(name, f) {
    trigKeys();
    var deg = fMul(f, new Frac(180n));
    if (!fIsInt(deg)) return null;
    var kk = fModInt(deg, 360n);
    var d = Number(kk.n);
    if (d < 0) d += 360;
    var sinSign = FONE, cosSign = FONE;
    if (d > 180) { d = 360 - d; sinSign = FNEG1; }
    if (d > 90) { d = 180 - d; cosSign = FNEG1; }
    var sv = TRIG_SIN_D[d], cv = TRIG_COS_D[d];
    if (sv === undefined || cv === undefined) return null;
    var S = simp(mul(exNum(sinSign), sv));
    var C = simp(mul(exNum(cosSign), cv));
    if (name === 'sin') return S;
    if (name === 'cos') return C;
    if (name === 'tan' || name === 'cot') {
      var dd = d % 180;
      var sgn = FONE;
      if (dd > 90) { dd = 180 - dd; sgn = FNEG1; }
      var tv = null;
      if (dd === 0) tv = NUM0;
      else if (dd === 30) tv = div(sqrtExpr(FTHREE), NUM3);
      else if (dd === 45) tv = NUM1;
      else if (dd === 60) tv = sqrtExpr(FTHREE);
      else if (dd === 90) tv = null;
      if (tv === null) return null;
      if (name === 'cot') {
        if (isZeroE(tv)) return null;
        if (dd === 0) return null;
        tv = dd === 30 ? sqrtExpr(FTHREE)
          : dd === 45 ? NUM1
            : dd === 60 ? div(sqrtExpr(FTHREE), NUM3)
              : NUM0;
      }
      return simp(mul(exNum(sgn), tv));
    }
    return null;
  }

  function reduceExact(e) {
    var i, a;
    switch (e.t) {
      case 'num':
      case 'const':
      case 'var':
        return e;
      case 'add':
        a = [];
        for (i = 0; i < e.args.length; i++) a.push(reduceExact(e.args[i]));
        return add.apply(null, a);
      case 'mul':
        a = [];
        for (i = 0; i < e.args.length; i++) a.push(reduceExact(e.args[i]));
        return mul.apply(null, a);
      case 'pow':
        var B = reduceExact(e.base), E = reduceExact(e.exp);
        if (isEConst(B) && E.t === 'fn' && E.name === 'ln') return E.arg;
        if (isEConst(B) && isNum(E)) return pow_(B, E);
        if (E.t === 'num' && fIsInt(E.v) && fIsOne(E.v) === false && isNum(B) === false && fIsNegOne(E.v)) return div(NUM1, B);
        return pow_(B, E);
      case 'fn':
        var u = reduceExact(e.arg);
        if (e.name === 'ln') {
          if (isEConst(u)) return NUM1;
          if (u.t === 'pow' && isEConst(u.base) && isNum(u.exp)) return u.exp;
          return fnF('ln', u);
        }
        if (e.name === 'sin' || e.name === 'cos' || e.name === 'tan' || e.name === 'cot') {
          var m = piMultiple(u);
          if (m !== null) {
            var r = trigExact(e.name, m);
            if (r !== null) return r;
          }
          return fnF(e.name, u);
        }
        if (e.name === 'atan' || e.name === 'asin' || e.name === 'acos') {
          var av = tryEval(u, {});
          if (av.ok && isFinite(av.value)) {
            var key = null;
            if (Math.abs(av.value) < 1e-12) key = 0;
            else if (Math.abs(av.value - 1) < 1e-12) key = 1;
            else if (Math.abs(av.value + 1) < 1e-12) key = -1;
            if (key !== null) {
              var pn = null, pd = 1;
              if (e.name === 'atan') { pn = key; pd = 4; }
              else if (e.name === 'asin') { pn = key * 2; pd = 4; }
              else { pn = (key === 0 ? 1 : (key > 0 ? 0 : 4)); pd = (key === 0 ? 2 : 4); }
              if (pn === 0) return NUM0;
              return mul(exNum(new Frac(BigInt(pn), BigInt(pd))), PI_CONST);
            }
          }
          return fnF(e.name, u);
        }
        return fnF(e.name, u);
      case 'abs':
        return absF(reduceExact(e.arg));
    }
    return e;
  }

  /* ---------- 自适应 Simpson ---------- */

  function makeFunc(ex, v) {
    return function (x) {
      var env = {};
      env[v] = x;
      var r = tryEval(ex, env);
      if (!r.ok || !isFinite(r.value)) return null;
      return r.value;
    };
  }

  function simpsonAt(f, a, b) {
    var m = (a + b) / 2;
    var fa = f(a), fm = f(m), fb = f(b);
    return { m: m, fa: fa, fm: fm, fb: fb, S: (b - a) / 6 * (fa + 4 * fm + fb) };
  }

  function adaptSimpson(f, a, b, fa, fm, fb, whole, eps, depth, ctx) {
    var m = (a + b) / 2;
    var lm = (a + m) / 2, rm = (m + b) / 2;
    var flm = f(lm), frm = f(rm);
    if (flm === null || frm === null) { ctx.bad = true; return whole; }
    var left = (m - a) / 6 * (fa + 4 * flm + fm);
    var right = (b - m) / 6 * (fm + 4 * frm + fb);
    var delta = left + right - whole;
    if (depth <= 0 || Math.abs(delta) <= 15 * eps) return left + right + delta / 15;
    return adaptSimpson(f, a, m, fa, flm, fm, left, eps / 2, depth - 1, ctx) +
      adaptSimpson(f, m, b, fm, frm, fb, right, eps / 2, depth - 1, ctx);
  }

  function numericIntegral(ex, v, a, b, eps) {
    var f = makeFunc(ex, v);
    var ctx = { bad: false };
    var fa = f(a), fb = f(b);
    // 端点不可求值时（可积奇点）向内挪一点点
    var AA = a, BB = b;
    if (fa === null) { AA = a + (b - a) * 1e-12; fa = f(AA); }
    if (fb === null) { BB = b - (b - a) * 1e-12; fb = f(BB); }
    if (fa === null || fb === null) return null;
    var s = simpsonAt(f, AA, BB);
    if (s.fa === null || s.fm === null || s.fb === null) return null;
    var r = adaptSimpson(f, AA, BB, s.fa, s.fm, s.fb, s.S, eps, 32, ctx);
    if (ctx.bad && !isFinite(r)) return null;
    if (!isFinite(r)) return null;
    return r;
  }

  /* ---------------- 广义积分：收敛判定 + 分段求积 ---------------- */

  function fBad(y) {
    return y === null || !isFinite(y) || Math.abs(y) > 1e11;
  }

  function polyValNum(p, x) {
    var r = 0;
    for (var i = p.length - 1; i >= 0; i--) r = r * x + fToNum(p[i]);
    return r;
  }

  // 分母的实根（数值）：先取有理根，再解二次，最后扫描变号
  function realPolesOf(rat) {
    var out = [], guard = 0;
    var cur = pTrim(rat.d);
    while (pDeg(cur) >= 3 && guard++ < 12) {
      var r0 = findRationalRoot(cur);
      if (r0 === null) break;
      out.push(fToNum(r0));
      cur = pTrim(pDivLinear(cur, r0).q);
    }
    var dg = pDeg(cur), i;
    if (dg === 1) {
      out.push(fToNum(fDiv(fNeg(cur[0]), cur[1])));
    } else if (dg === 2) {
      var A = fToNum(cur[2]), B = fToNum(cur[1]), C = fToNum(cur[0]);
      var disc = B * B - 4 * A * C;
      if (disc > 1e-18) {
        var sq = Math.sqrt(disc);
        out.push((-B + sq) / (2 * A));
        out.push((-B - sq) / (2 * A));
      } else if (Math.abs(disc) <= 1e-18) {
        out.push(-B / (2 * A));
      }
    } else if (dg > 2) {
      var K = 400, px = -50, py = polyValNum(cur, px);
      for (i = 1; i <= K; i++) {
        var x = -50 + 100 * i / K;
        var y = polyValNum(cur, x);
        if (isFinite(py) && isFinite(y) && py * y < 0) {
          var a = px, b = x, ya = py;
          for (var it = 0; it < 200; it++) {
            var m = (a + b) / 2, ym = polyValNum(cur, m);
            if (ym === 0) break;
            if (ya * ym < 0) b = m; else { a = m; ya = ym; }
          }
          out.push((a + b) / 2);
        }
        px = x; py = y;
      }
    }
    out.sort(function (p, q) { return p - q; });
    var res = [];
    for (i = 0; i < out.length; i++) {
      if (!isFinite(out[i])) continue;
      if (res.length > 0 && Math.abs(res[res.length - 1] - out[i]) < 1e-9 * (1 + Math.abs(out[i]))) continue;
      res.push(out[i]);
    }
    return res;
  }

  // 采样网格：无穷区间用 t/(1−t) 映射（靠近端点密、远处疏），有限区间用等距
  function sampleGrid(lo, hi, n) {
    var out = [], i, t;
    if (lo === -Infinity && hi === Infinity) {
      out.push(0);
      for (i = 1; i < n; i++) {
        t = i / n;
        out.push(t / (1 - t));
        out.push(-t / (1 - t));
      }
    } else if (hi === Infinity) {
      for (i = 1; i < n; i++) {
        t = i / n;
        out.push(lo + t / (1 - t));
      }
    } else if (lo === -Infinity) {
      for (i = 1; i < n; i++) {
        t = i / n;
        out.push(hi - t / (1 - t));
      }
    } else {
      for (i = 0; i <= n; i++) out.push(lo + (hi - lo) * i / n);
    }
    out.sort(function (p, q) { return p - q; });
    return out;
  }

  function snapPoint(x) {
    if (Math.abs(x) < 1e-12) return 0;
    var r = Math.round(x * 1e12) / 1e12;
    return r;
  }

  function dedupePts(pts) {
    var out = [], i, j;
    for (i = 0; i < pts.length; i++) {
      if (!isFinite(pts[i])) continue;
      var cand = snapPoint(pts[i]);
      var dup = false;
      for (j = 0; j < out.length; j++) {
        if (Math.abs(out[j] - cand) < 1e-7 * (1 + Math.abs(cand))) { dup = true; break; }
      }
      if (!dup) out.push(cand);
    }
    out.sort(function (p, q) { return p - q; });
    return out;
  }

  // 数值扫描找瑕点（含把「很窄的尖峰」用三分搜索定位）
  function scanSingulars(f, lo, hi) {
    var grid = sampleGrid(lo, hi, 900);
    var flag = [], i;
    for (i = 0; i < grid.length; i++) flag.push(fBad(f(grid[i])));
    var runs = [], cur = null;
    for (i = 0; i < grid.length; i++) {
      if (flag[i]) {
        if (cur === null) cur = { i0: i, i1: i };
        else cur.i1 = i;
      } else if (cur !== null) {
        runs.push(cur);
        cur = null;
      }
    }
    if (cur !== null) runs.push(cur);

    var pts = [], badInterval = false, endBad = { lo: false, hi: false };

    function score(x) {
      var y = f(x);
      return (y === null || !isFinite(y)) ? Infinity : Math.abs(y);
    }

    // 在 [left,right] 上最大化 |f|，定位真正的发散点
    function refine(left, right) {
      for (var it = 0; it < 200; it++) {
        if (right - left <= 1e-14 * (1 + Math.abs(right))) break;
        var m1 = left + (right - left) / 3, m2 = right - (right - left) / 3;
        if (score(m1) >= score(m2)) right = m2; else left = m1;
      }
      return (left + right) / 2;
    }

    for (var r = 0; r < runs.length; r++) {
      var run = runs[r];
      if (run.i0 === 0 && lo !== -Infinity) { endBad.lo = true; }
      if (run.i1 === grid.length - 1 && hi !== Infinity) { endBad.hi = true; }
      var interior = !(run.i0 === 0 || run.i1 === grid.length - 1);
      if (!interior) continue;
      if (run.i1 - run.i0 > 5) { badInterval = true; continue; }
      var xa = grid[run.i0], xb = grid[run.i1];
      var left = run.i0 > 0 ? grid[run.i0 - 1] : xa - Math.abs(xa || 1) * 1e-9;
      var right = run.i1 + 1 < grid.length ? grid[run.i1 + 1] : xb + Math.abs(xb || 1) * 1e-9;
      pts.push(refine(left, right));
    }

    // 第二遍：窄尖峰（网格恰好没落在发散处）
    for (i = 1; i + 1 < grid.length; i++) {
      var y = f(grid[i]);
      if (y === null || !isFinite(y) || Math.abs(y) < 1e4) continue;
      var g1 = f(grid[i - 1]), g2 = f(grid[i + 1]);
      var vals = [Math.abs(y)];
      if (g1 !== null && isFinite(g1)) vals.push(Math.abs(g1));
      if (g2 !== null && isFinite(g2)) vals.push(Math.abs(g2));
      var vmax = Math.max.apply(null, vals), vmin = Math.min.apply(null, vals);
      if (!(vmax > 20 * (vmin + 1))) continue;
      var L = grid[i - 1], R = grid[i + 1];
      for (var k = 0; k < 160; k++) {
        var m1 = L + (R - L) / 3, m2 = R - (R - L) / 3;
        var y1 = f(m1), y2 = f(m2);
        var s1 = (y1 === null || !isFinite(y1)) ? Infinity : Math.abs(y1);
        var s2 = (y2 === null || !isFinite(y2)) ? Infinity : Math.abs(y2);
        if (s1 >= s2) R = m2; else L = m1;
      }
      var mp = (L + R) / 2;
      var yv = f(mp);
      if (fBad(yv)) pts.push(mp);
    }

    return { pts: dedupePts(pts), badInterval: badInterval, endBad: endBad };
  }

  // 端点幂次：f ~ C·|x−x0|^(−p)；dir=+1 从右侧逼近，−1 从左侧逼近
  function endpointPower(f, x0, dir) {
    var vals = [], i;
    for (i = 0; i < 6; i++) {
      var h = Math.pow(10, -(i + 3));
      var y = f(x0 + dir * h);
      vals.push((y === null || !isFinite(y) || Math.abs(y) > 1e300) ? null : Math.abs(y));
    }
    var ps = [];
    for (i = 0; i + 1 < vals.length; i++) {
      var v1 = vals[i], v2 = vals[i + 1];
      if (v1 === null || v2 === null) continue;
      if (v2 === 0) { if (v1 > 0) ps.push(Infinity); continue; }
      if (v1 === 0) continue;
      var p = Math.log(v2 / v1) / Math.log(10);
      if (isFinite(p)) ps.push(p);
    }
    if (ps.length === 0) return { p: null, ok: false };
    var mx = ps[0], mn = ps[0];
    for (i = 1; i < ps.length; i++) {
      if (ps[i] > mx) mx = ps[i];
      if (ps[i] < mn) mn = ps[i];
    }
    return { p: mx, min: mn, ok: (mx - mn < 1.3) };
  }

  // 无穷远处的幂次：f ~ C·|x|^(−α)
  function infinityPower(f, dir) {
    var scales = [1e2, 1e3, 1e4, 1e5], alphas = [], i, sawZero = false;
    for (i = 0; i < scales.length; i++) {
      var R = scales[i] * dir;
      var y1 = f(R), y2 = f(10 * R);
      if (y1 === null || !isFinite(y1) || y2 === null || !isFinite(y2)) continue;
      var a1 = Math.abs(y1), a2 = Math.abs(y2);
      if (a1 === 0) { sawZero = true; continue; }
      if (a2 === 0) { alphas.push(Infinity); continue; }
      var al = -Math.log(a2 / a1) / Math.log(10);
      if (isFinite(al)) alphas.push(al);
    }
    if (alphas.length === 0) {
      if (sawZero) return { alpha: Infinity, ok: true };
      return { alpha: null, ok: false };
    }
    var mn = alphas[0], mx = alphas[0];
    for (i = 1; i < alphas.length; i++) {
      if (alphas[i] < mn) mn = alphas[i];
      if (alphas[i] > mx) mx = alphas[i];
    }
    if (mn === Infinity && mx === Infinity) return { alpha: Infinity, ok: true };
    // 超指数衰减（例如 e^(-x^2)）：alpha 随 R 增大，最小值也已经很大 → 必然收敛
    if (mn > 3) return { alpha: Infinity, ok: true };
    var spread = mx - mn;
    return { alpha: mn, ok: (spread === spread) && spread < 0.7 };
  }

  // 分析积分是否为（以及是否为发散的）广义积分
  function analyzeImproper(ex, exI, v, lo, hi) {
    var f = makeFunc(ex, v);
    var res = {
      ok: true, hasImproper: false, note: '', sings: [],
      startSing: false, endSing: false, alphaLo: null, alphaHi: null
    };
    var i, s;

    // 有理式：用分母实根精确定位瑕点
    var rat = null;
    try { rat = exprToRat(exI); } catch (err) { if (!(err instanceof CalcError)) throw err; rat = null; }
    if (rat && !pIsZero(rat.d) && pDeg(rat.d) > 0) {
      var poles = realPolesOf(rat);
      for (i = 0; i < poles.length; i++) {
        s = poles[i];
        if (!isFinite(s)) continue;
        if (lo !== -Infinity && s < lo - 1e-9 * (1 + Math.abs(s))) continue;
        if (hi !== Infinity && s > hi + 1e-9 * (1 + Math.abs(s))) continue;
        if (lo !== -Infinity && Math.abs(s - lo) < 1e-8 * (1 + Math.abs(s))) { res.startSing = true; continue; }
        if (hi !== Infinity && Math.abs(s - hi) < 1e-8 * (1 + Math.abs(s))) { res.endSing = true; continue; }
        res.sings.push(s);
      }
    }

    var scan = scanSingulars(f, lo, hi);
    if (scan.badInterval) {
      return { ok: false, note: '被积函数在积分区间的一段上没有定义（分母为零或超出实数范围），这个积分本内核不处理' };
    }
    if (scan.endBad.lo) res.startSing = true;
    if (scan.endBad.hi) res.endSing = true;
    res.sings = dedupePts(res.sings.concat(scan.pts));

    // 无穷限收敛性
    if (lo === -Infinity) {
      var al = infinityPower(f, -1);
      if (!al.ok) {
        return { ok: false, note: '无法判断这个广义积分的收敛性（被积函数在 x → −∞ 时变化太快）' };
      }
      if (al.alpha <= 1.02) {
        return { ok: false, note: '当 x → −∞ 时被积函数衰减得不够快，这个广义积分发散' };
      }
      if (al.alpha < 1.35) {
        return { ok: false, note: '被积函数在 x → −∞ 时按接近 1/x 的速度衰减，可能带对数因子，数值上无法可靠判断收敛性（不给出结果）' };
      }
      res.alphaLo = al.alpha;
    }
    if (hi === Infinity) {
      var ah = infinityPower(f, 1);
      if (!ah.ok) {
        return { ok: false, note: '无法判断这个广义积分的收敛性（被积函数在 x → +∞ 时变化太快）' };
      }
      if (ah.alpha <= 1.02) {
        return { ok: false, note: '当 x → +∞ 时被积函数衰减得不够快，这个广义积分发散' };
      }
      if (ah.alpha < 1.35) {
        return { ok: false, note: '被积函数在 x → +∞ 时按接近 1/x 的速度衰减，可能带对数因子，数值上无法可靠判断收敛性（不给出结果）' };
      }
      res.alphaHi = ah.alpha;
    }

    // 有限瑕点：两侧都必须是可积的（p < 1）
    for (i = 0; i < res.sings.length; i++) {
      s = res.sings[i];
      var pl = endpointPower(f, s, -1), pr = endpointPower(f, s, 1);
      var bad = null;
      if (pl.p !== null && pl.p >= 0.98) bad = '左';
      else if (pr.p !== null && pr.p >= 0.98) bad = '右';
      else if (pl.p === null && pr.p === null) bad = '?';
      else if (!pl.ok || !pr.ok) {
        if ((pl.p !== null && pl.p > 0.2) || (pr.p !== null && pr.p > 0.2)) bad = '?';
      }
      if (bad === '?') {
        return { ok: false, note: '无法判断这个广义积分的收敛性（被积函数在 x = ' + formatNum(s) + ' 附近变化太快）' };
      }
      if (bad !== null) {
        return { ok: false, note: '被积函数在 x = ' + formatNum(s) + ' 附近无界且不可积，这个广义积分发散' };
      }
    }

    // 有限端点处的瑕点
    if (res.startSing) {
      var ps = endpointPower(f, lo, 1);
      if (ps.p !== null && ps.p >= 0.98) {
        return { ok: false, note: '被积函数在积分下限 x = ' + formatNum(lo) + ' 附近无界且不可积，这个广义积分发散' };
      }
      if (ps.p === null) {
        return { ok: false, note: '无法判断这个广义积分的收敛性（被积函数在积分下限附近变化太快）' };
      }
    }
    if (res.endSing) {
      var pe = endpointPower(f, hi, -1);
      if (pe.p !== null && pe.p >= 0.98) {
        return { ok: false, note: '被积函数在积分上限 x = ' + formatNum(hi) + ' 附近无界且不可积，这个广义积分发散' };
      }
      if (pe.p === null) {
        return { ok: false, note: '无法判断这个广义积分的收敛性（被积函数在积分上限附近变化太快）' };
      }
    }

    res.hasImproper = (lo === -Infinity) || (hi === Infinity) || res.startSing || res.endSing || res.sings.length > 0;
    return res;
  }

  /* ---------- 数值求积：换元 + 自适应 Simpson ---------- */

  function simpsonFinite(f, a, b) {
    if (!(b > a)) return 0;
    var ctx = { bad: false };
    var span = b - a;
    var fa = f(a), fb = f(b);
    if (fa === null || !isFinite(fa)) fa = f(a + span * 1e-13);
    if (fb === null || !isFinite(fb)) fb = f(b - span * 1e-13);
    if (fa === null || !isFinite(fa) || fb === null || !isFinite(fb)) return null;
    var m = (a + b) / 2;
    var fm = f(m);
    if (fm === null || !isFinite(fm)) fm = f(m + span * 1e-13);
    if (fm === null || !isFinite(fm)) return null;
    var S = span / 6 * (fa + 4 * fm + fb);
    var r = adaptSimpson(f, a, b, fa, fm, fb, S, 1e-12, 32, ctx);
    if (ctx.bad || !isFinite(r)) return null;
    return r;
  }

  // [0,1] 上左端幂型奇点：x = u³ 换元
  function smoothLeftEdge(g) {
    return function (u) {
      if (u <= 0) return 0;
      var x = u * u * u;
      if (x === 0) return 0;
      var y = g(x);
      if (y === null || !isFinite(y)) return u < 1e-9 ? 0 : null;
      return y * 3 * u * u;
    };
  }

  function smoothRightEdge(g) {
    return function (u) {
      var s = 1 - u;
      if (s <= 0) return 0;
      var x = 1 - s * s * s;
      if (x === 1) return 0;
      var y = g(x);
      if (y === null || !isFinite(y)) return s < 1e-9 ? 0 : null;
      return y * 3 * s * s;
    };
  }

  function finishUnit(g, pLo, pHi) {
    var A = (pLo !== null && pLo > 0.02) ? smoothLeftEdge(g) : g;
    var B = (pHi !== null && pHi > 0.02) ? smoothRightEdge(A) : A;
    return simpsonFinite(B, 0, 1);
  }

  function mapRightInf(f, a) {
    return function (u) {
      var s = 1 - u;
      if (s <= 1e-13) s = 1e-13;
      var y = f(a + u / s);
      if (y === null || !isFinite(y)) return null;
      return y / (s * s);
    };
  }

  function mapLeftInf(f, b) {
    return function (u) {
      var s = 1 - u;
      if (s <= 1e-13) s = 1e-13;
      var y = f(b - u / s);
      if (y === null || !isFinite(y)) return null;
      return y / (s * s);
    };
  }

  function endPower(f, x, dir) {
    var r = endpointPower(f, x, dir);
    if (r.p === null) return 0;
    return Math.max(0, r.p);
  }

  // 有限区间上的单元积分：端点为幂型奇点时按「到端点的距离」参数化，
  // 避免 A + d 在浮点下被舍入回端点本身（会把可积奇点误判成取不到值）。
  function unitIntegral(f, A, B) {
    if (!(B > A)) return 0;
    var L = B - A;
    var pA = endPower(f, A, 1), pB = endPower(f, B, -1);
    var i;
    if (pA > 0.02 && pB > 0.02) {
      var mid = (A + B) / 2;
      var s0 = unitIntegral(f, A, mid), s1 = unitIntegral(f, mid, B);
      if (s0 === null || s1 === null) return null;
      return s0 + s1;
    }
    if (pB > 0.02) {
      // 取 k 使 k(1−p) ≥ 1，换元后integrand 在端点仍有界且光滑
      var kB = Math.max(3, Math.min(30, Math.ceil(1 / Math.max(0.02, 1 - pB)) + 1));
      return simpsonFinite(function (u) {
        var t = 1 - u;
        if (t <= 0) return 0;
        var d = L * Math.pow(t, kB);
        var x = B - d;
        if (x === B) return 0;
        var y = f(x);
        if (y === null || !isFinite(y)) return t < 1e-12 ? 0 : null;
        return y * kB * L * Math.pow(t, kB - 1);
      }, 0, 1);
    }
    if (pA > 0.02) {
      var kA = Math.max(3, Math.min(30, Math.ceil(1 / Math.max(0.02, 1 - pA)) + 1));
      return simpsonFinite(function (u) {
        if (u <= 0) return 0;
        var d = L * Math.pow(u, kA);
        var x = A + d;
        if (x === A) return 0;
        var y = f(x);
        if (y === null || !isFinite(y)) return u < 1e-12 ? 0 : null;
        return y * kA * L * Math.pow(u, kA - 1);
      }, 0, 1);
    }
    return simpsonFinite(function (u) {
      var y = f(A + L * u);
      return (y === null || !isFinite(y)) ? null : y * L;
    }, 0, 1);
  }

  function oneSegment(f, A, B, ana) {
    if (B <= A) return 0;
    if (A === -Infinity && B === Infinity) {
      var s0 = oneSegment(f, -Infinity, 0, ana);
      var s1 = oneSegment(f, 0, Infinity, ana);
      if (s0 === null || s1 === null) return null;
      return s0 + s1;
    }
    if (A === -Infinity) {
      if (ana.alphaLo === null) return null;
      var stepL = Math.max(1, Math.abs(B));
      var finL = unitIntegral(f, B - stepL, B);
      var qLo = (!isFinite(ana.alphaLo) || ana.alphaLo > 3) ? 0 : 2 - ana.alphaLo;
      var mapL = finishUnit(mapLeftInf(f, B - stepL), 0, qLo);
      if (finL === null || mapL === null) return null;
      return finL + mapL;
    }
    if (B === Infinity) {
      if (ana.alphaHi === null) return null;
      var stepR = Math.max(1, Math.abs(A));
      var finR = unitIntegral(f, A, A + stepR);
      var qHi = (!isFinite(ana.alphaHi) || ana.alphaHi > 3) ? 0 : 2 - ana.alphaHi;
      var mapR = finishUnit(mapRightInf(f, A + stepR), 0, qHi);
      if (finR === null || mapR === null) return null;
      return finR + mapR;
    }
    return unitIntegral(f, A, B);
  }

  function improperNumeric(ex, v, lo, hi, ana) {
    var f = makeFunc(ex, v);
    var cuts = [lo], i;
    for (i = 0; i < ana.sings.length; i++) {
      if (ana.sings[i] > lo && ana.sings[i] < hi) cuts.push(ana.sings[i]);
    }
    cuts.push(hi);
    var total = 0;
    for (i = 0; i + 1 < cuts.length; i++) {
      var val = oneSegment(f, cuts[i], cuts[i + 1], ana);
      if (val === null || !isFinite(val)) return null;
      total += val;
    }
    return total;
  }

  /* ---------- 精确值：端点极限 ---------- */

  function snapConstExpr(x) {
    if (x === null || x === undefined || !isFinite(x)) return null;
    var tol = 1e-9 * (1 + Math.abs(x));
    var d, q, n;
    if (Math.abs(x - Math.round(x)) < tol) return exInt(Math.round(x));
    for (d = 2; d <= 12; d++) {
      q = x * d;
      if (Math.abs(q - Math.round(q)) < 1e-9 * (1 + Math.abs(q))) {
        return exNum(new Frac(BigInt(Math.round(q)), BigInt(d)));
      }
    }
    for (n = -60; n <= 60; n++) {
      if (n === 0) continue;
      if (Math.abs(x - n * Math.PI / 6) < tol) {
        return mul(exNum(new Frac(BigInt(n), 6n)), PI_CONST);
      }
    }
    for (n = -10; n <= 10; n++) {
      if (n === 0) continue;
      if (Math.abs(x - n * Math.E) < tol) return mul(exInt(n), E_CONST);
    }
    return null;
  }

  function exactImproper(F, v, lo, hi, ana) {
    var it = toInternalVar(F, v);
    var Fi = it.expr, back = it.back;

    function finiteAt(p, dirSing) {
      if (!dirSing) {
        try {
          var val = simp(reduceExact(subst(Fi, 'x', exNum(fFromNumber(p)))));
          var rv = tryEval(val, {});
          if (rv.ok && isFinite(rv.value)) return { expr: val, num: rv.value };
        } catch (err) {
          if (!(err instanceof CalcError)) throw err;
        }
      }
      var rr = limit(Fi, String(p), dirSing ? (dirSing > 0 ? 'right' : 'left') : 'both', 'x');
      if (!rr.ok) return null;
      var ex2 = rr.exact !== null && rr.exact !== undefined ? rr.exact : snapConstExpr(rr.numeric);
      return { expr: ex2, num: rr.numeric };
    }

    function infAt(sign) {
      var rr = limit(Fi, sign > 0 ? 'inf' : '-inf', 'both', 'x');
      if (!rr.ok) return null;
      var ex2 = rr.exact !== null && rr.exact !== undefined ? rr.exact : snapConstExpr(rr.numeric);
      return { expr: ex2, num: rr.numeric };
    }

    var loV, hiV;
    if (lo === -Infinity) loV = infAt(-1);
    else loV = finiteAt(lo, ana.startSing ? 1 : 0);
    if (loV === null) return null;
    if (hi === Infinity) hiV = infAt(1);
    else hiV = finiteAt(hi, ana.endSing ? -1 : 0);
    if (hiV === null) return null;

    var out = { exact: null, numeric: null };
    if (loV.expr !== null && hiV.expr !== null) {
      var val2 = simp(reduceExact(simp(sub(hiV.expr, loV.expr))));
      out.exact = fromInternalVar(val2, back);
    }
    if (loV.num !== null && hiV.num !== null && isFinite(loV.num) && isFinite(hiV.num)) {
      out.numeric = hiV.num - loV.num;
    }
    if (out.numeric === null && out.exact !== null) {
      var t = tryEval(out.exact, {});
      if (t.ok) out.numeric = t.value;
    }
    return out;
  }

  function definite(e, aText, bText, varName) {
    var ex = asExpr(e);
    var v = (varName === undefined || varName === null || varName === '') ? 'x' : String(varName);
    var A = parseBound(aText), B = parseBound(bText);
    var out = { ok: false, exact: null, numeric: null, value_text: '', method: '', note: '' };
    var lo, hi;
    try {
      if (A.inf) lo = A.sign > 0 ? Infinity : -Infinity;
      else {
        var ab = tryEval(A.expr, {});
        if (!ab.ok) fail('积分下限必须是常数');
        lo = ab.value;
      }
      if (B.inf) hi = B.sign > 0 ? Infinity : -Infinity;
      else {
        var bb = tryEval(B.expr, {});
        if (!bb.ok) fail('积分上限必须是常数');
        hi = bb.value;
      }
    } catch (err) {
      if (!(err instanceof CalcError)) throw err;
      out.note = err.message;
      return out;
    }
    if (lo === Infinity) fail('积分下限不能是 +∞');
    if (hi === -Infinity) fail('积分上限不能是 −∞');
    if (lo === hi) {
      out.ok = true;
      out.exact = NUM0;
      out.numeric = 0;
      out.value_text = '0';
      out.method = '区间长度为 0';
      return out;
    }

    var I = null;
    try {
      I = integrate(ex, v);
    } catch (err2) {
      if (!(err2 instanceof CalcError)) throw err2;
      I = { ok: false };
    }

    var exI = toInternalVar(ex, v).expr;
    var ana = analyzeImproper(ex, exI, v, lo, hi);
    if (!ana.ok) {
      out.ok = false;
      out.note = ana.note;
      return out;
    }

    if (!ana.hasImproper) {
      // 寻常定积分：符号优先，再用数值核对
      if (I && I.ok) {
        try {
          var t0 = toInternalVar(ex, v);
          var back0 = t0.back;
          var F0 = toInternalVar(I.result, v).expr;
          var value = simp(sub(subst(F0, 'x', B.expr), subst(F0, 'x', A.expr)));
          try { value = simp(expand(simp(reduceExact(value)))); } catch (eRed) { value = simp(reduceExact(value)); }
          var num0 = tryEval(value, {});
          if (num0.ok && isFinite(num0.value)) {
            out.ok = true;
            out.exact = fromInternalVar(value, back0);
            out.numeric = num0.value;
            out.value_text = pretty(out.exact);
            if (hasIrrational(out.exact) && isFinite(num0.value)) {
              out.value_text = pretty(out.exact) + ' ≈ ' + approxText(num0.value);
            }
            out.method = '牛顿-莱布尼茨公式（原函数代入上下限）';
            out.note = I.note || '';
            var chk0 = numericIntegral(ex, v, lo, hi, 1e-10);
            if (chk0 !== null && isFinite(chk0)) {
              var sc0 = 1 + Math.abs(num0.value);
              if (Math.abs(chk0) > 1e6 && Math.abs(num0.value) < 1e6) {
                out.ok = false; out.exact = null; out.numeric = null; out.value_text = '';
                out.note = '积分区间内有奇点（函数在该点无界），这个积分发散，或者需要分段计算';
                return out;
              }
              if (Math.abs(chk0 - num0.value) > 0.05 * sc0) {
                out.ok = false; out.exact = null; out.numeric = null; out.value_text = '';
                out.note = '符号结果与数值结果不一致，这个积分可能发散，或者需要分段计算';
                return out;
              }
            }
            return out;
          }
        } catch (err3) {
          if (!(err3 instanceof CalcError)) throw err3;
        }
      }
      var numA = numericIntegral(ex, v, lo, hi, 1e-12);
      if (numA === null || !isFinite(numA)) {
        out.ok = false;
        out.note = '数值积分失败：被积函数在这个区间上有奇点或发散';
        return out;
      }
      out.ok = true;
      out.numeric = numA;
      out.value_text = '≈ ' + approxText(numA);
      out.method = '自适应 Simpson 数值积分';
      out.note = '符号积分没有成功，这里给出的是数值近似值';
      return out;
    }

    // 广义积分：先判发散（已在上面的分析里做完），再取精确值，最后数值
    var exactInfo = (I && I.ok) ? exactImproper(I.result, v, lo, hi, ana) : null;
    var numVal = improperNumeric(ex, v, lo, hi, ana);

    if (exactInfo !== null && exactInfo.exact !== null) {
      out.ok = true;
      out.exact = exactInfo.exact;
      out.numeric = exactInfo.numeric;
      if (out.numeric === null) {
        var t2 = tryEval(out.exact, {});
        if (t2.ok) out.numeric = t2.value;
      }
      out.value_text = pretty(out.exact);
      if (hasIrrational(out.exact) && out.numeric !== null && isFinite(out.numeric)) {
        out.value_text = pretty(out.exact) + ' ≈ ' + approxText(out.numeric);
      }
      out.method = '牛顿-莱布尼茨公式（广义积分：取端点极限）';
      out.note = (lo === -Infinity || hi === Infinity)
        ? '这是广义积分，无穷远处的值按极限处理'
        : '这是广义积分，瑕点处的值按极限处理';
      if (numVal !== null && out.numeric !== null) {
        var sc2 = 1 + Math.abs(out.numeric);
        if (Math.abs(numVal - out.numeric) > 1e-3 * sc2) {
          out.ok = false;
          out.exact = null;
          out.numeric = null;
          out.value_text = '';
          out.note = '符号结果与数值结果不一致，这个广义积分可能发散';
          return out;
        }
      }
      return out;
    }

    if (numVal === null || !isFinite(numVal)) {
      out.ok = false;
      out.note = '数值积分没有收敛：这个积分可能发散';
      return out;
    }
    out.ok = true;
    out.numeric = numVal;
    out.value_text = '≈ ' + approxText(numVal);
    out.method = '广义积分（换元后自适应 Simpson）';
    out.note = (lo === -Infinity || hi === Infinity)
      ? '包含无穷限的广义积分，这里只给出数值近似值'
      : '区间内有瑕点的广义积分，这里只给出数值近似值';
    return out;
  }

  function formatNum(x) {
    if (x === null || x === undefined || !isFinite(x)) return '未定义';
    if (x === 0) return '0';
    if (Math.abs(x - Math.round(x)) < 1e-12 && Math.abs(x) < 1e15) return String(Math.round(x));
    var s = x.toPrecision(12);
    if (s.indexOf('e') < 0) {
      s = s.replace(/\.?0+$/, '');
    }
    return s;
  }

  /* ======================================================================
   * 8. 极限
   * ==================================================================== */

  function normDirection(d) {
    if (d === undefined || d === null) return 'both';
    var s = String(d).trim().toLowerCase();
    if (s === '' || s === 'both' || s === 'two-sided' || s === 'twosided' ||
        s === 'two sided' || s === '双侧') return 'both';
    if (s === 'right' || s === '+' || s === '→+' || s === '右') return 'right';
    if (s === 'left' || s === '-' || s === '−' || s === '→-' || s === '左') return 'left';
    fail('极限方向只能是 both、left、right');
  }

  function splitFactors(e) {
    var num = [], den = [], i;
    var flat = [];
    if (e.t === 'mul') {
      for (i = 0; i < e.args.length; i++) flat.push(e.args[i]);
    } else {
      flat.push(e);
    }
    for (i = 0; i < flat.length; i++) {
      var f = flat[i];
      if (f.t === 'pow' && isNum(f.exp) && fIsInt(f.exp.v)) {
        if (f.exp.v.n < 0n) {
          den.push(pow_(f.base, exNum(fNeg(f.exp.v))));
          continue;
        }
        if (f.exp.v.n === 0n) continue;
      }
      num.push(f);
    }
    return { num: num, den: den };
  }

  function asQuotient(e) {
    var parts = splitFactors(e);
    if (parts.den.length === 0) return null;
    return {
      num: parts.num.length === 0 ? NUM1 : mul.apply(null, parts.num),
      den: parts.den.length === 1 ? parts.den[0] : mul.apply(null, parts.den)
    };
  }

  function probeAt(e, p, h) {
    var env = {};
    env.x = p + h;
    var r = tryEval(e, env);
    if (!r.ok || !isFinite(r.value)) return null;
    return r.value;
  }

  // 数值逼近单侧极限；失败返回 null
  function sideLimitNumeric(e, p, sign) {
    var A = [];
    for (var k = 3; k <= 8; k++) {
      var h = Math.pow(10, -k);
      A.push(probeAt(e, p, sign * h));
    }
    var tab = [];
    var i, j;
    for (i = 0; i < A.length; i++) if (A[i] !== null) tab.push(A[i]);
    if (tab.length < 4) return null;
    var levels = [tab];
    for (j = 1; j <= 3; j++) {
      var prev = levels[j - 1], nxt = [];
      var denom = Math.pow(10, j) - 1;
      for (i = 0; i + 1 < prev.length; i++) {
        nxt.push(prev[i + 1] + (prev[i + 1] - prev[i]) / denom);
      }
      levels.push(nxt);
    }
    var top = levels[levels.length - 1];
    var last = top[top.length - 1];
    var prevTop = levels[levels.length - 2];
    var cmp = prevTop[prevTop.length - 1];
    if (!isFinite(last)) return null;
    var scale = 1 + Math.abs(last);
    if (Math.abs(last - cmp) > 1e-4 * scale) {
      if (Math.abs(last) > 1e6) return null;
      return null;
    }
    return last;
  }

  function infiniteLimit(e, sign) {
    var rat = exprToRat(e);
    if (rat) {
      var dn = pDeg(rat.n), dd = pDeg(rat.d);
      if (dn < dd) return { ok: true, exact: NUM0, numeric: 0, method: '无穷远处理：分母次数更高' };
      if (dn > dd) {
        return {
          ok: false, exact: null, numeric: null, value_text: '',
          method: '无穷远处理：分子次数更高',
          note: '当 x → ' + (sign > 0 ? '+∞' : '−∞') + ' 时函数发散（极限为无穷大）'
        };
      }
      var leadN = rat.n[dn], leadD = rat.d[dd];
      if (fIsZero(leadD)) return { ok: false, exact: null, numeric: null, note: '极限不存在' };
      var q = fDiv(leadN, leadD);
      return {
        ok: true, exact: exNum(q), numeric: fToNum(q),
        method: '无穷远处理：比较最高次项'
      };
    }
    // 数值逼近：在 h = 1/x 上做 Richardson 外推
    var A = [];
    for (var k = 3; k <= 10; k++) {
      var xv = sign * Math.pow(10, k);
      var env = {}; env.x = xv;
      var r = tryEval(e, env);
      A.push(r.ok && isFinite(r.value) ? r.value : null);
    }
    var tab = [];
    var i, j;
    for (i = 0; i < A.length; i++) if (A[i] !== null) tab.push(A[i]);
    if (tab.length < 4) return null;
    var levels = [tab];
    for (j = 1; j <= 3; j++) {
      var prev = levels[j - 1], nxt = [];
      var denom = Math.pow(10, j) - 1;
      for (i = 0; i + 1 < prev.length; i++) {
        nxt.push(prev[i + 1] + (prev[i + 1] - prev[i]) / denom);
      }
      levels.push(nxt);
    }
    var top = levels[levels.length - 1];
    var last = top[top.length - 1];
    var prevTop = levels[levels.length - 2];
    var cmp = prevTop[prevTop.length - 1];
    if (!isFinite(last)) return null;
    var scale = 1 + Math.abs(last);
    if (Math.abs(last - cmp) > 1e-4 * scale) {
      // 不收敛：可能是无穷大
      if (Math.abs(last) > 1e6) return null;
      return null;
    }
    var exact = null, note = '符号方法没有求出精确值，这里给出数值逼近结果（近似值）';
    if (Math.abs(last) < 1e-8) { exact = NUM0; last = 0; note = '极限为 0（数值逼近确认）'; }
    else if (Math.abs(last - Math.round(last)) < 1e-8 && Math.abs(last) < 1e12) {
      var ia = Math.round(last);
      exact = exNum(new Frac(BigInt(ia)));
      last = ia;
      note = '极限为整数（数值逼近确认）';
    }
    if (exact) return { ok: true, exact: exact, numeric: last, value_text: pretty(exact), method: '数值逼近', note: note };
    if (Math.abs(last - Math.E) < 1e-6) {
      exact = E_CONST; last = Math.E;
      note = '1^∞ 型极限，取对数后得到 e';
    }
    if (exact) return { ok: true, exact: exact, numeric: last, method: '数值逼近', note: note };
    return {
      ok: true, exact: null, numeric: last, method: '数值逼近（Richardson 外推）',
      note: note
    };
  }

  function limit(e, pointText, direction, varName) {
    var ex = asExpr(e);
    var v = (varName === undefined || varName === null || varName === '') ? 'x' : String(varName);
    var dir = normDirection(direction);
    var P = parseBound(pointText);
    var t = toInternalVar(ex, v);
    var body = t.expr, back = t.back;

    function wrap(res) {
      res.exact = res.exact === undefined ? null : res.exact;
      res.numeric = res.numeric === undefined ? null : res.numeric;
      if (!res.value_text) {
        if (res.exact) {
          var et = pretty(fromInternalVar(res.exact, back));
          res.value_text = (hasIrrational(res.exact) && res.numeric !== null && isFinite(res.numeric))
            ? et + ' ≈ ' + approxText(res.numeric) : et;
        } else {
          res.value_text = res.numeric !== null ? '≈ ' + approxText(res.numeric) : '';
        }
      }
      res.method = res.method || '';
      res.note = res.note || '';
      return res;
    }

    if (P.inf) {
      var rInf = infiniteLimit(body, P.sign);
      if (rInf) return wrap(rInf);
      return wrap({
        ok: false, exact: null, numeric: null, value_text: '',
        method: '无穷远处理', note: '无法求出这个无穷远极限'
      });
    }

    // 有限点
    var pv = tryEval(P.expr, {});
    if (!pv.ok) fail('极限点必须是常数');
    var p = pv.value;
    var pExpr = P.expr;
    var cur = simp(body);
    var led = false;
    for (var round = 0; round <= 6; round++) {
      // 直接代入（符号）；代入 0 到分母会抛错，这时转到商式判定
      var sub = null, r0 = null;
      try {
        sub = simp(reduceExact(simp(subst(cur, 'x', pExpr))));
        r0 = tryEval(sub, {});
      } catch (e1) {
        if (!(e1 instanceof CalcError)) throw e1;
        sub = null;
      }
      if (sub !== null && r0 && r0.ok && isFinite(r0.value)) {
        return wrap({
          ok: true, exact: sub, numeric: r0.value,
          method: round === 0 ? '直接代入' : ('洛必达法则（' + round + ' 轮）'),
          note: ''
        });
      }
      var q = asQuotient(cur);
      if (!q) break;
      // 判定是否 0/0、∞/∞
      var hprobe = 1e-7;
      var nv = probeAt(q.num, p, hprobe);
      var dv = probeAt(q.den, p, hprobe);
      if (nv === null || dv === null) break;
      var nSmall = Math.abs(nv) < 1e-5, dSmall = Math.abs(dv) < 1e-5;
      var nBig = Math.abs(nv) > 1e5, dBig = Math.abs(dv) > 1e5;
      if (!((nSmall && dSmall) || (nBig && dBig))) break;
      cur = simp(div(dNode(q.num, 'x'), dNode(q.den, 'x')));
      led = true;
    }

    // 数值逼近
    var needLeft = (dir === 'both' || dir === 'left');
    var needRight = (dir === 'both' || dir === 'right');
    var vR = needRight ? sideLimitNumeric(cur, p, 1) : null;
    var vL = needLeft ? sideLimitNumeric(cur, p, -1) : null;
    if (dir === 'both') {
      if (vL === null || vR === null) {
        return wrap({
          ok: false, exact: null, numeric: null, value_text: '',
          method: '数值逼近',
          note: '数值上无法稳定逼近（左右两侧行为不一致或发散），极限可能不存在'
        });
      }
      if (Math.abs(vL - vR) > 1e-5 * (1 + Math.abs(vR))) {
        return wrap({
          ok: false, exact: null, numeric: null, value_text: '',
          method: '数值逼近',
          note: '左右极限不相等，极限不存在'
        });
      }
      if (Math.abs(vR - Math.E) < 1e-6) {
        return wrap({ ok: true, exact: E_CONST, numeric: Math.E, method: '数值逼近',
          note: '1^∞ 型极限，结果是 e（数值逼近确认）' });
      }
      return wrap({
        ok: true, exact: null, numeric: vR, method: '数值逼近',
        note: '符号方法没有求出精确值，这里给出数值逼近结果（近似值）'
      });
    }
    var one = needRight ? vR : vL;
    if (one === null) {
      return wrap({
        ok: false, exact: null, numeric: null, value_text: '',
        method: '数值逼近', note: '数值上无法稳定逼近，该单侧极限可能不存在'
      });
    }
    if (Math.abs(one - Math.E) < 1e-6) {
      return wrap({ ok: true, exact: E_CONST, numeric: Math.E, method: '数值逼近',
        note: '1^∞ 型极限，结果是 e（数值逼近确认）' });
    }
    if (led) {
      return wrap({
        ok: true, exact: null, numeric: one, method: '洛必达法则 + 数值确认',
        note: '这里给出的是数值逼近结果（近似值）'
      });
    }
    return wrap({
      ok: true, exact: null, numeric: one, method: '数值逼近',
      note: '符号方法没有求出精确值，这里给出数值逼近结果（近似值）'
    });
  }

  /* ======================================================================
   * 10. 泰勒展开
   * ==================================================================== */

  function fFromNumber(v) {
    if (!isFinite(v)) fail('系数不是有限数');
    var scaled = Math.round(v * 1e12);
    return new Frac(BigInt(scaled), 1000000000000n);
  }

  function taylor(e, pointText, order, varName) {
    var ex = asExpr(e);
    var v = (varName === undefined || varName === null || varName === '') ? 'x' : String(varName);
    var n = Number(order);
    if (!isFinite(n) || n < 0 || Math.floor(n) !== n) fail('泰勒展开的阶数必须是非负整数');
    var P = parseBound(pointText);
    if (P.inf) fail('泰勒展开点必须是有限点');

    var t = toInternalVar(ex, v);
    var body = t.expr, back = t.back;
    var pExpr = toInternalVar(P.expr, v).expr;

    var terms = [];
    var texts = [];
    var fact = FONE;
    for (var k = 0; k <= n; k++) {
      if (k > 0) fact = fMul(fact, new Frac(BigInt(k)));
      var dk = derivative(body, 'x', k);
      var at = simp(reduceExact(simp(subst(dk, 'x', pExpr))));
      var r = tryEval(at, {});
      if (!r.ok || !isFinite(r.value)) {
        return {
          ok: false, result: null, text: '',
          note: '在展开点 ' + pretty(fromInternalVar(pExpr, back)) + ' 处函数或它的导数没有定义，无法展开'
        };
      }
      var coef;
      var coefExpr;
      if (isNum(at)) {
        coef = fDiv(at.v, fact);
        if (fIsZero(coef)) continue;
        coefExpr = exNum(coef);
      } else {
        // 系数是 π、e、√3 这类无法化成有理数的精确值，就按原样保留，不换成小数
        coefExpr = simp(mul(at, exNum(fDiv(FONE, fact))));
        if (isZeroE(coefExpr)) continue;
      }
      // (x − p)^k
      var shift = sub(X_VAR, pExpr);
      var base = k === 0 ? null : (k === 1 ? shift : pow_(shift, exInt(k)));
      var term = k === 0 ? coefExpr : mul(coefExpr, base);
      terms.push(term);
      texts.push({ k: k, term: term });
    }
    var result = terms.length === 0 ? NUM0 : add.apply(null, terms);
    result = simp(result);
    if (back) result = fromInternalVar(result, back);

    // 文本：按升幂写出
    var txt = '';
    for (var i = 0; i < texts.length; i++) {
      var s = pretty(back ? fromInternalVar(texts[i].term, back) : texts[i].term);
      if (i === 0) {
        txt = s;
      } else if (s.charAt(0) === '−' || s.charAt(0) === '-') {
        txt += ' − ' + s.slice(1);
      } else {
        txt += ' + ' + s;
      }
    }
    if (txt === '') txt = '0';
    txt += ' + …';

    var pTxt = pretty(fromInternalVar(pExpr, back));
    return {
      ok: true,
      result: result,
      text: txt,
      note: (pTxt === '0' ? '在 x = 0 处的麦克劳林展开' : '在 x = ' + pTxt + ' 处的泰勒展开') +
        '（截断到 ' + n + ' 阶，余项省略）'
    };
  }

  /* ======================================================================
   * 9. 数值求值 / 采样 / 数值求根
   * ==================================================================== */

  var FN_NUM = {
    sin: Math.sin, cos: Math.cos, tan: Math.tan,
    asin: Math.asin, acos: Math.acos, atan: Math.atan,
    sinh: Math.sinh, cosh: Math.cosh, tanh: Math.tanh,
    asinh: Math.asinh, acosh: Math.acosh, atanh: Math.atanh,
    ln: Math.log
  };

  function tryEval(e, env) {
    var a, b, i, s;
    switch (e.t) {
      case 'num': return { ok: true, value: fToNum(e.v) };
      case 'const': return { ok: true, value: e.name === 'pi' ? Math.PI : Math.E };
      case 'var':
        if (!env.hasOwnProperty(e.name)) return { ok: false };
        s = Number(env[e.name]);
        if (!isFinite(s)) return { ok: false };
        return { ok: true, value: s };
      case 'add':
        s = 0;
        for (i = 0; i < e.args.length; i++) {
          var ra = tryEval(e.args[i], env);
          if (!ra.ok) return ra;
          s += ra.value;
        }
        return { ok: true, value: s };
      case 'mul':
        s = 1;
        for (i = 0; i < e.args.length; i++) {
          var rm = tryEval(e.args[i], env);
          if (!rm.ok) return rm;
          s *= rm.value;
        }
        return { ok: true, value: s };
      case 'pow':
        var rb = tryEval(e.base, env);
        if (!rb.ok) return rb;
        var re = tryEval(e.exp, env);
        if (!re.ok) return re;
        a = rb.value; b = re.value;
        if (a < 0 && Math.floor(b) !== b) return { ok: false };
        if (a === 0 && b < 0) return { ok: false };
        // 底数接近 1 时用 log1p 提高精度（例如 (1+1/x)^x）
        var vp;
        if (a > 0 && Math.abs(a - 1) < 0.5) vp = Math.exp(b * Math.log1p(a - 1));
        else vp = Math.pow(a, b);
        if (vp !== vp || !isFinite(vp)) return { ok: false };
        return { ok: true, value: vp };
      case 'fn':
        var ru = tryEval(e.arg, env);
        if (!ru.ok) return ru;
        a = ru.value;
        var f = FN_NUM[e.name];
        if (!f) return { ok: false };
        if (e.name === 'ln' && a <= 0) return { ok: false };
        if (e.name === 'cot') {
          var st = Math.sin(a);
          if (st === 0) return { ok: false };
          return { ok: true, value: Math.cos(a) / st };
        }
        if (e.name === 'sec') {
          var cs = Math.cos(a);
          if (cs === 0) return { ok: false };
          return { ok: true, value: 1 / cs };
        }
        if (e.name === 'csc') {
          var sn = Math.sin(a);
          if (sn === 0) return { ok: false };
          return { ok: true, value: 1 / sn };
        }
        var vf = f(a);
        if (vf !== vf || !isFinite(vf)) return { ok: false };
        return { ok: true, value: vf };
      case 'abs':
        var rab = tryEval(e.arg, env);
        if (!rab.ok) return rab;
        return { ok: true, value: Math.abs(rab.value) };
    }
    return { ok: false };
  }

  function evaluate(e, values) {
    var ex = asExpr(e);
    var env = {};
    var k;
    if (values && typeof values === 'object') {
      for (k in values) {
        if (values.hasOwnProperty(k)) env[k] = Number(values[k]);
      }
    }
    var vars = collectVars(ex);
    for (var i = 0; i < vars.length; i++) {
      if (!env.hasOwnProperty(vars[i])) {
        fail('求值时缺少变量 ' + vars[i] + ' 的值');
      }
    }
    var r = tryEval(ex, env);
    if (!r.ok) fail('在这一点没有定义（可能超出定义域或分母为 0）');
    return r.value;
  }

  function evaluate_exact(e, values) {
    var ex = asExpr(e);
    var s = ex;
    var k;
    if (values && typeof values === 'object') {
      for (k in values) {
        if (!values.hasOwnProperty(k)) continue;
        var raw = values[k];
        var ve = (raw && typeof raw === 'object' && raw.t) ? raw : exNum(fFromNumber(Number(raw)));
        s = subst(s, k, ve);
      }
    }
    s = simp(s);
    // 只剩常数（表达式本身不含变量）就认为拿到了精确值，可能是 √3/2、cos(1/2)、e 这样的结构
    if (collectVars(s).length > 0) return { ok: false };
    if (isNum(s)) return { ok: true, value: s.v, expr: s, isNum: true };
    return { ok: true, expr: s, isNum: false };
  }

  function sample(e, xmin, xmax, n, varName) {
    var ex = simp(asExpr(e));
    var v = (varName === undefined || varName === null || varName === '') ? 'x' : String(varName);
    var a = Number(xmin), b = Number(xmax);
    var cnt = (n === undefined || n === null) ? 480 : Number(n);
    if (!isFinite(a) || !isFinite(b)) fail('作图区间的端点必须是有限数');
    if (!isFinite(cnt) || cnt < 1) fail('采样点数量必须是正整数');
    cnt = Math.floor(cnt);
    if (b < a) fail('作图区间的终点不能小于起点');
    var out = [];
    for (var i = 0; i <= cnt; i++) {
      var x = cnt === 0 ? a : a + (b - a) * i / cnt;
      if (i === 0) x = a;
      if (i === cnt) x = b;
      var env = {};
      env[v] = x;
      var r = tryEval(ex, env);
      out.push([x, (r.ok && isFinite(r.value)) ? r.value : null]);
    }
    return out;
  }

  function bisectRoot(ex, v, lo, hi, flo, fhi) {
    var a = lo, b = hi, fa = flo, fb = fhi;
    for (var i = 0; i < 200; i++) {
      var m = (a + b) / 2;
      var env = {}; env[v] = m;
      var r = tryEval(ex, env);
      if (!r.ok) return null;
      var fm = r.value;
      if (fm === 0) return m;
      if (Math.abs(b - a) < 1e-14) return m;
      if ((fa < 0) === (fm < 0)) { a = m; fa = fm; } else { b = m; fb = fm; }
    }
    void fb;
    return (a + b) / 2;
  }

  function roots_numeric(e, xmin, xmax, varName) {
    var ex = simp(asExpr(e));
    var v = (varName === undefined || varName === null || varName === '') ? 'x' : String(varName);
    var a = Number(xmin), b = Number(xmax);
    if (!isFinite(a) || !isFinite(b)) fail('求根区间必须是有限区间');
    if (b <= a) fail('求根区间的终点必须大于起点');
    var N = 4000;
    var roots = [];
    var prevX = a, prevY = null;

    function valAt(x) {
      var env = {}; env[v] = x;
      var r = tryEval(ex, env);
      if (!r.ok || !isFinite(r.value)) return null;
      return r.value;
    }

    var x0 = a, y0 = valAt(a);
    // 端点恰好是根
    if (y0 !== null && Math.abs(y0) < 1e-12) roots.push(a);
    for (var i = 1; i <= N; i++) {
      var x1 = a + (b - a) * i / N;
      var y1 = valAt(x1);
      if (y1 !== null && Math.abs(y1) < 1e-12) {
        roots.push(x1);
      } else if (prevY !== null && y1 !== null && ((prevY < 0) !== (y1 < 0))) {
        var r = bisectRoot(ex, v, prevX, x1, prevY, y1);
        if (r !== null && isFinite(r) && r >= a && r <= b) {
          var yr = valAt(r);
          // 剔除极点造成的“假变号”
          if (yr !== null && Math.abs(yr) < 1e-6) {
            var nearA = valAt(r - (b - a) * 1e-7);
            var nearB = valAt(r + (b - a) * 1e-7);
            var pole = false;
            if (nearA !== null && Math.abs(nearA) > 1e6) pole = true;
            if (nearB !== null && Math.abs(nearB) > 1e6) pole = true;
            if (!pole) roots.push(r);
          }
        }
      }
      prevX = x1; prevY = y1;
    }
    // 去重 + 升序
    var out = [];
    roots.sort(function (p, q) { return p - q; });
    for (var j = 0; j < roots.length; j++) {
      if (out.length === 0 || Math.abs(roots[j] - out[out.length - 1]) > 1e-6) {
        out.push(Math.round(roots[j] * 1e12) / 1e12);
      }
    }
    return out;
  }

  /* ======================================================================
   * 11. 对外接口
   * ==================================================================== */

  function simplify(e) { return simp(asExpr(e)); }
  function expandPublic(e) { return simp(expand(asExpr(e))); }
  function factorPublic(e) {
    var ex = simp(asExpr(e));
    try {
      return simp(factor(ex));
    } catch (err) {
      if (!(err instanceof CalcError)) throw err;
      return ex; // 分解不出来就原样返回（SPEC 要求不报错）
    }
  }
  function parsePublic(text, varName) { return parse(text, varName); }
  function prettyPublic(e) { return pretty(e); }
  function latexPublic(e) { return latex(e); }

  var CALC = {
    version: '1.0.0',
    CalcError: CalcError,
    parse: parsePublic,
    latex: latexPublic,
    pretty: prettyPublic,
    simplify: simplify,
    expand: expandPublic,
    factor: factorPublic,
    derivative: derivative,
    integrate: integrate,
    definite: definite,
    limit: limit,
    taylor: taylor,
    evaluate: evaluate,
    evaluate_exact: evaluate_exact,
    sample: sample,
    roots_numeric: roots_numeric,
    latex_of_value: latex_of_value
  };

  if (typeof window !== 'undefined') { window.CALC = CALC; }
  if (typeof globalThis !== 'undefined') { globalThis.CALC = CALC; }
  if (typeof module !== 'undefined' && module.exports) { module.exports = CALC; }
})();
