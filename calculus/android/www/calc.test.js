/*!
 * 微积分计算器 · 内核自测（node calc.test.js）
 * 覆盖 SPEC.md 的 8 组自测，另加：
 *   · 求导结果与中心差分对照（若干随机点）
 *   · 积分结果与数值积分对照
 *   · ∫₀¹ e^(−x²) dx ≈ 0.7468241328（误差 < 1e-9）
 *   · latex → parse 回环
 *   · 源码不含 eval / new Function / Function 构造器
 */
'use strict';

globalThis.window = globalThis;
const CALC = require('./calc.js');

let passCount = 0;
const failures = [];

function ok(cond, name, extra) {
  if (cond) {
    passCount++;
  } else {
    failures.push(name + (extra ? '  → ' + extra : ''));
  }
}

function close(a, b, tol, name) {
  const t = tol === undefined ? 1e-9 : tol;
  const bad = (typeof a !== 'number') || (typeof b !== 'number') ||
    !isFinite(a) || Math.abs(a - b) > t * (1 + Math.abs(b));
  ok(!bad, name, 'got ' + a + ' expect ' + b);
}

function throwsCN(fn, name) {
  try {
    fn();
  } catch (e) {
    ok(e && e.name === 'CalcError' && /[\u4e00-\u9fa5]/.test(e.message || ''),
      name, 'err=' + (e && e.name) + ':' + (e && e.message));
    return;
  }
  ok(false, name, '没有抛错');
}

const P = (s, v) => CALC.parse(s, v);
const pretty = (e) => CALC.pretty(e);
const num = (e, vals) => CALC.evaluate(e, vals || {});

/* ---------------- 1. 解析 ---------------- */
(function () {
  const a = P('\\frac{1}{2}x');
  close(num(a, { x: 4 }), 2, 1e-12, '解析 \\frac{1}{2}x');
  ok(pretty(P('x^{2}')) === 'x²', '解析 x^{2} → x²', pretty(P('x^{2}')));

  const r3 = P('\\sqrt[3]{x}');
  close(num(r3, { x: 8 }), 2, 1e-12, '解析 \\sqrt[3]{x}');

  const s2 = P('\\sin^2 x');
  close(num(s2, { x: Math.PI / 2 }), 1, 1e-12, '解析 \\sin^2 x');

  const t2 = P('2\\pi x');
  close(num(t2, { x: 3 }), 6 * Math.PI, 1e-12, '解析 2\\pi x');

  const ab = P('|x|');
  close(num(ab, { x: -3 }), 3, 1e-12, '解析 |x|');

  ok(pretty(P('e^x')).indexOf('eˣ') >= 0, '解析 e^x 并打印 eˣ', pretty(P('e^x')));
  close(num(P('3 sin x'), { x: Math.PI / 2 }), 3, 1e-12, '解析 3 sin x（隐式乘）');
  close(num(P('\\left( x + 1 \\right)^2'), { x: 1 }), 4, 1e-12, '解析 \\left( \\right)');

  throwsCN(() => P('(x+1'), '未闭合括号报中文错');
  throwsCN(() => P('x +'), '表达式不完整报中文错');
  throwsCN(() => P('\\foo{x}'), '未知命令报中文错');
})();

/* ---------------- 2. 求导 ---------------- */
(function () {
  const D = (s, o) => CALC.derivative(P(s), 'x', o || 1);

  ok(pretty(D('x^3')) === '3x²', 'd/dx x³ = 3x²', pretty(D('x^3')));
  const d2 = D('sin(x^2)');
  close(num(d2, { x: 0.7 }), num(P('2x*cos(x^2)'), { x: 0.7 }), 1e-12, 'd/dx sin(x²) = 2x cos(x²)');
  ok(pretty(D('ln(x)')) === '1/x', 'd/dx ln x = 1/x', pretty(D('ln(x)')));

  const dq = D('x/(x+1)');
  close(num(dq, { x: 2 }), 1 / 9, 1e-12, 'd/dx x/(x+1) = 1/(x+1)²');

  const d3 = D('sin(x)', 2);
  close(num(d3, { x: 0.3 }), -Math.sin(0.3), 1e-12, '二阶 d²/dx² sin x = −sin x');
  close(num(D('x^4', 3), { x: 2 }), 24 * 2, 1e-12, '三阶 d³/dx³ x⁴ = 24x');

  // 各类函数的存在性 + 数值正确性
  close(num(D('tan(x)'), { x: 0.4 }), 1 / Math.pow(Math.cos(0.4), 2), 1e-9, 'd/dx tan x');
  close(num(D('asin(x)'), { x: 0.4 }), 1 / Math.sqrt(1 - 0.16), 1e-9, 'd/dx asin x');
  close(num(D('acos(x)'), { x: 0.4 }), -1 / Math.sqrt(1 - 0.16), 1e-9, 'd/dx acos x');
  close(num(D('atan(x)'), { x: 0.4 }), 1 / (1 + 0.16), 1e-9, 'd/dx atan x');
  close(num(D('sinh(x)'), { x: 0.4 }), Math.cosh(0.4), 1e-9, 'd/dx sinh x');
  close(num(D('cosh(x)'), { x: 0.4 }), Math.sinh(0.4), 1e-9, 'd/dx cosh x');
  close(num(D('tanh(x)'), { x: 0.4 }), 1 / Math.pow(Math.cosh(0.4), 2), 1e-9, 'd/dx tanh x');
  close(num(D('asinh(x)'), { x: 0.4 }), 1 / Math.sqrt(1 + 0.16), 1e-9, 'd/dx asinh x');
  close(num(D('atanh(x)'), { x: 0.4 }), 1 / (1 - 0.16), 1e-9, 'd/dx atanh x');
  close(num(D('e^(2x)'), { x: 0.4 }), 2 * Math.exp(0.8), 1e-9, 'd/dx e^(2x)');
  close(num(D('2^x'), { x: 0.4 }), Math.log(2) * Math.pow(2, 0.4), 1e-9, 'd/dx 2^x');
  close(num(D('|x|'), { x: -2 }), -1, 1e-9, 'd/dx |x| (x<0)');
  close(num(D('sqrt(x)'), { x: 4 }), 0.25, 1e-9, 'd/dx √x');
  close(num(D('x^x'), { x: 1.3 }), num(P('x^x*(ln(x)+1)'), { x: 1.3 }), 1e-9, 'd/dx x^x');

  // 随机点差分对照
  const cases = [
    ['x^3 - 2x^2 + x - 5', [-3, 3]],
    ['sin(x)*cos(2x)', [-2, 2]],
    ['e^(x/2)*x^2', [-1, 2]],
    ['ln(x^2+1)', [-2, 2]],
    ['sqrt(x^2+2)', [-2, 2]],
    ['1/(x^2+1)', [-2, 2]],
    ['tan(x)', [-1, 1]],
    ['x*sin(x)', [-3, 3]]
  ];
  for (const [src, range] of cases) {
    const f = P(src);
    const df = CALC.derivative(f, 'x', 1);
    let worst = 0;
    for (let i = 0; i < 7; i++) {
      const x = range[0] + (range[1] - range[0]) * (i + 0.5) / 7;
      const h = 1e-6;
      const numeric = (num(f, { x: x + h }) - num(f, { x: x - h })) / (2 * h);
      const sym = num(df, { x });
      const err = Math.abs(numeric - sym) / (1 + Math.abs(numeric));
      if (err > worst) worst = err;
    }
    ok(worst < 1e-5, '差分对照 d/dx ' + src, '最大相对误差 ' + worst.toExponential(3));
  }
})();

/* ---------------- 3. 不定积分 ---------------- */
(function () {
  const I = (s) => CALC.integrate(P(s), 'x');

  let r = I('3x^2');
  ok(r.ok && pretty(r.result) === 'x³', '∫3x² = x³', pretty(r.result));
  ok(typeof r.method === 'string' && r.method.length > 0, 'integrate 返回中文 method', r.method);

  r = I('e^(2x)');
  ok(r.ok, '∫e^{2x} 成功');
  close(num(r.result, { x: 0.7 }), Math.exp(1.4) / 2, 1e-9, '∫e^{2x}');
  r = I('1/x');
  ok(r.ok, '∫1/x 成功');
  close(num(r.result, { x: 2 }), Math.log(2), 1e-9, '∫1/x = ln|x|');
  r = I('x*e^x');
  ok(r.ok && pretty(r.result).indexOf('ln') < 0, '∫x e^x 不含 ln', pretty(r.result));
  close(num(r.result, { x: 1 }), 0, 1e-9, '∫x e^x 在 x=1 处为 0（(x−1)e^x）');

  r = I('1/(x^2-1)');
  ok(r.ok && /部分分式/.test(r.method), '∫1/(x²−1) 用部分分式', r.method);

  r = I('e^(-x^2)');
  ok(!r.ok && /没有初等原函数/.test(r.note), '∫e^{−x²} 返回 ok:false 并说明原因', r.note);

  r = I('sin(3x+1)');
  ok(r.ok, '∫sin(3x+1)');
  close(num(r.result, { x: 0.2 }), -Math.cos(0.2 * 3 + 1) / 3, 1e-9, '∫sin(3x+1) 数值');
  r = I('sec(x)^2');
  ok(r.ok, '∫sec²x');
  close(num(r.result, { x: 0.3 }), Math.tan(0.3), 1e-9, '∫sec²x = tan x');
  r = I('sqrt(2x+1)');
  ok(r.ok, '∫√(2x+1)');
  close(num(r.result, { x: 1 }), Math.pow(3, 1.5) / 3, 1e-9, '∫√(2x+1) 数值');
  r = I('ln(x)');
  ok(r.ok, '∫ln x');
  close(num(r.result, { x: 2 }), 2 * Math.log(2) - 2, 1e-9, '∫ln x 数值');
  r = I('x^2*ln(x)');
  ok(r.ok, '∫x²ln x');
  r = I('x^2*e^x');
  ok(r.ok, '∫x²e^x');
  r = I('x*sin(2x)');
  ok(r.ok, '∫x sin 2x');
  r = I('1/(x^2+1)');
  ok(r.ok, '∫1/(x²+1)');
  close(num(r.result, { x: 1 }), Math.PI / 4, 1e-9, '∫1/(x²+1) = atan x');
  r = I('(x+1)/(x^2+1)');
  ok(r.ok, '∫(x+1)/(x²+1)');
  r = I('1/(x+1)^2');
  ok(r.ok, '∫1/(x+1)²');

  r = I('sin(x)^2');
  ok(r.ok, '∫sin²x');
  close(num(r.result, { x: 0.7 }) - num(r.result, { x: 0.2 }), 0.10099215, 1e-6, '∫sin²x 数值');
  r = I('cos(x)^2');
  ok(r.ok, '∫cos²x');
  close(num(r.result, { x: 0.7 }) - num(r.result, { x: 0.2 }), 0.39900785, 1e-6, '∫cos²x 数值');
  r = I('1/sqrt(1-x^2)');
  ok(r.ok, '∫1/√(1−x²) = asin x');
  close(num(r.result, { x: 0.6 }), Math.asin(0.6), 1e-9, '∫1/√(1−x²) 数值');
  r = I('1/sqrt(x^2+1)');
  ok(r.ok, '∫1/√(x²+1) = asinh x');
  close(num(r.result, { x: 0.6 }), Math.asinh(0.6), 1e-9, '∫1/√(x²+1) 数值');

  // 积分结果与数值积分（Simpson）对照
  const ref = (src, a, b) => {
    const f = P(src);
    const N = 2000;
    const h = (b - a) / N;
    let s = 0;
    for (let i = 0; i <= N; i++) {
      const x = a + i * h;
      const w = (i === 0 || i === N) ? 1 : (i % 2 ? 4 : 2);
      s += w * num(f, { x });
    }
    return s * h / 3;
  };
  const checks = [
    ['3x^2', 0, 2],
    ['e^(2x)', 0, 1],
    ['sin(3x+1)', 0, 2],
    ['x*sin(2x)', 0, 2],
    ['x^2*e^x', 0, 1],
    ['ln(x)', 1, 3],
    ['(x+1)/(x^2+1)', 0, 2]
  ];
  for (const [src, a, b] of checks) {
    const rr = I(src);
    const F = rr.result;
    const antideriv = num(F, { x: b }) - num(F, { x: a });
    const refv = ref(src, a, b);
    close(antideriv, refv, 1e-6, '积分对照 ' + src + ' [' + a + ',' + b + ']');
  }
})();

/* ---------------- 4. 定积分 ---------------- */
(function () {
  let r = CALC.definite(P('x^2'), '0', '1');
  ok(r.ok, '∫₀¹x² ok');
  close(r.numeric, 1 / 3, 1e-12, '∫₀¹x² = 1/3');
  ok(pretty(r.exact) === '1/3', '∫₀¹x² 精确值 1/3', pretty(r.exact));

  r = CALC.definite(P('sin(x)'), '0', '\\pi');
  close(r.numeric, 2, 1e-12, '∫₀^π sin = 2');

  r = CALC.definite(P('e^(-x^2)'), '0', '1');
  ok(r.ok && Math.abs(r.numeric - 0.7468241328) < 1e-9, '∫₀¹e^(−x²) ≈ 0.7468241328',
    String(r.numeric));

  r = CALC.definite(P('1/(1+x^2)'), '0', '1');
  close(r.numeric, Math.PI / 4, 1e-12, '∫₀¹1/(1+x²) = π/4');

  r = CALC.definite(P('1/sqrt(1-x^2)'), '0', '1');
  ok(r.ok, '∫₀¹1/√(1−x²) ok');
  close(r.numeric, Math.PI / 2, 1e-9, '∫₀¹1/√(1−x²) = π/2');

  r = CALC.definite(P('1/x'), '1', 'e');
  close(r.numeric, 1, 1e-12, '∫₁^e 1/x = 1');

  r = CALC.definite(P('e^(-x)'), '0', '\\infty');
  ok(r.ok, '∫₀^∞ e^{−x} ok');
  close(r.numeric, 1, 1e-6, '∫₀^∞ e^{−x} = 1');

  r = CALC.definite(P('1/x^2'), '1', '\\infty');
  close(r.numeric, 1, 1e-6, '∫₁^∞ 1/x² = 1');

  r = CALC.definite(P('1/x^2'), '-1', '1');
  ok(!r.ok, '∫₋₁¹1/x² 判为发散', r.note);

  ok(typeof r.value_text === 'string', 'definite 返回 value_text 字符串');
})();

/* ---------------- 4b. 广义积分（无穷限 / 瑕点） ---------------- */
(function () {
  const CN = t => /[\u4e00-\u9fa5]/.test(t || '');

  let r = CALC.definite(P('1/x'), '1', '\\infty');
  ok(!r.ok && CN(r.note), '∫₁^∞1/x 判为发散', JSON.stringify(r));
  ok(r.numeric === null && r.exact === null, '发散时 numeric/exact 为 null', String(r.numeric));

  r = CALC.definite(P('1/x^2'), '1', '\\infty');
  ok(r.ok, '∫₁^∞1/x² ok', r.note);
  close(r.numeric, 1, 1e-9, '∫₁^∞1/x² = 1');
  ok(r.exact && pretty(r.exact) === '1', '∫₁^∞1/x² 精确值 1', r.exact && pretty(r.exact));

  r = CALC.definite(P('1/sqrt(x)'), '0', '\\infty');
  ok(!r.ok && CN(r.note), '∫₀^∞1/√x 判为发散', JSON.stringify(r));

  r = CALC.definite(P('x'), '-\\infty', '\\infty');
  ok(!r.ok && CN(r.note), '∫₋∞^∞x 判为发散', JSON.stringify(r));

  r = CALC.definite(P('1/(1+x^2)'), '-\\infty', '\\infty');
  ok(r.ok, '∫₋∞^∞1/(1+x²) ok', r.note);
  close(r.numeric, Math.PI, 1e-9, '∫₋∞^∞1/(1+x²) = π');
  ok(r.exact && pretty(r.exact) === 'π', '∫₋∞^∞1/(1+x²) 精确值 π', r.exact && pretty(r.exact));

  r = CALC.definite(P('1/(1+x^2)'), '0', '\\infty');
  close(r.numeric, Math.PI / 2, 1e-9, '∫₀^∞1/(1+x²) = π/2');

  r = CALC.definite(P('e^(-x)'), '0', '\\infty');
  close(r.numeric, 1, 1e-9, '∫₀^∞e^(−x) = 1');

  r = CALC.definite(P('x^2*e^(-x)'), '0', '\\infty');
  close(r.numeric, 2, 1e-9, '∫₀^∞x²e^(−x) = 2');

  r = CALC.definite(P('e^(-x^2)'), '0', '\\infty');
  ok(r.ok, '∫₀^∞e^(−x²) ok', r.note);
  close(r.numeric, 0.886226925452758, 1e-9, '∫₀^∞e^(−x²) ≈ 0.8862269254');

  r = CALC.definite(P('1/(1+x^4)'), '-\\infty', '\\infty');
  close(r.numeric, 2.2214414690791831, 1e-8, '∫₋∞^∞1/(1+x⁴) = π/√2');

  r = CALC.definite(P('1/(1+x)'), '0', '\\infty');
  ok(!r.ok && CN(r.note), '∫₀^∞1/(1+x) 判为发散', JSON.stringify(r));

  r = CALC.definite(P('1/sqrt(abs(x))'), '-1', '1');
  ok(r.ok, '∫₋₁¹1/√|x| ok（内部瑕点但收敛）', r.note);
  close(r.numeric, 4, 1e-6, '∫₋₁¹1/√|x| = 4');

  r = CALC.definite(P('1/sqrt(x)'), '0', '1');
  close(r.numeric, 2, 1e-9, '∫₀¹1/√x = 2');

  r = CALC.definite(P('ln(x)'), '0', '1');
  close(r.numeric, -1, 1e-9, '∫₀¹ln x = −1');

  r = CALC.definite(P('ln(x)/sqrt(x)'), '0', '1');
  close(r.numeric, -4, 1e-6, '∫₀¹ln(x)/√x = −4');

  r = CALC.definite(P('1/abs(x)^0.9'), '-1', '1');
  ok(r.ok, '∫₋₁¹1/|x|^0.9 ok（p<1 收敛）', r.note);
  close(r.numeric, 20, 1e-6, '∫₋₁¹1/|x|^0.9 = 20');

  r = CALC.definite(P('1/x'), '-1', '1');
  ok(!r.ok && CN(r.note), '∫₋₁¹1/x 判为发散', JSON.stringify(r));

  r = CALC.definite(P('1/(x-1)'), '0', '2');
  ok(!r.ok && CN(r.note), '∫₀²1/(x−1) 判为发散', JSON.stringify(r));

  r = CALC.definite(P('tan(x)'), '0', '\\pi/2');
  ok(!r.ok && CN(r.note), '∫₀^{π/2}tan x 判为发散', JSON.stringify(r));

  r = CALC.definite(P('1/sqrt(1-x^2)'), '-1', '1');
  close(r.numeric, Math.PI, 1e-9, '∫₋₁¹1/√(1−x²) = π');

  r = CALC.definite(P('1/(1+x^2)'), '-1', '1');
  close(r.numeric, Math.PI / 2, 1e-9, '∫₋₁¹1/(1+x²) = π/2');

  r = CALC.definite(P('x^2'), '2', '2');
  ok(r.ok && r.numeric === 0, '上下限相同时结果为 0');

  throwsCN(() => CALC.definite(P('x'), '\\infty', '1'), '下限为 +∞ 报中文错误');
  throwsCN(() => CALC.definite(P('x'), '0', '-\\infty'), '上限为 −∞ 报中文错误');
})();

/* ---------------- 5. 极限 ---------------- */
(function () {
  let r = CALC.limit(P('(x^2-1)/(x-1)'), '1');
  close(r.numeric, 2, 1e-9, 'lim (x²−1)/(x−1) @1 = 2');
  ok(r.ok && r.exact !== null, '极限返回精确值');

  r = CALC.limit(P('sin(x)/x'), '0');
  close(r.numeric, 1, 1e-9, 'lim sin x/x @0 = 1');

  r = CALC.limit(P('(1+1/x)^x'), '\\infty');
  ok(r.ok && Math.abs(r.numeric - Math.E) < 1e-6, 'lim (1+1/x)^x @∞ = e', String(r.numeric));

  r = CALC.limit(P('(3x^2+2)/(x^2-1)'), '\\infty');
  close(r.numeric, 3, 1e-9, 'lim (3x²+2)/(x²−1) @∞ = 3');

  r = CALC.limit(P('1/x'), '0');
  ok(!r.ok, 'lim 1/x @0 判为不存在');

  r = CALC.limit(P('|x|/x'), '0', 'right');
  close(r.numeric, 1, 1e-9, '右极限 |x|/x @0⁺ = 1');
  r = CALC.limit(P('|x|/x'), '0', 'left');
  close(r.numeric, -1, 1e-9, '左极限 |x|/x @0⁻ = −1');
  r = CALC.limit(P('|x|/x'), '0', 'both');
  ok(!r.ok, '两侧极限不等 → 不存在');

  ok(typeof CALC.limit(P('sin(x)/x'), '0', '').numeric === 'number', 'limit 空方向别名 both');
  ok(typeof CALC.limit(P('sin(x)/x'), '0', null).numeric === 'number', 'limit null 方向别名 both');
})();

/* ---------------- 6. 泰勒展开 ---------------- */
(function () {
  let r = CALC.taylor(P('e^x'), '0', 4);
  ok(r.ok, 'taylor e^x ok');
  ok(r.text === '1 + x + x²/2 + x³/6 + x⁴/24 + …', 'taylor e^x 文本', r.text);
  close(num(r.result, { x: 0.3 }), 1 + 0.3 + 0.09 / 2 + 0.027 / 6 + 0.0081 / 24, 1e-12,
    'taylor e^x 数值');

  r = CALC.taylor(P('sin(x)'), '0', 5);
  close(num(r.result, { x: 0.4 }), Math.sin(0.4), 1e-6, 'taylor sin x 5 阶近似（截断误差 3.2e-7）');

  r = CALC.taylor(P('1/(1-x)'), '0', 4);
  ok(r.ok && /^1 \+ x \+ x² \+ x³ \+ x⁴/.test(r.text), 'taylor 1/(1−x)', r.text);

  r = CALC.taylor(P('cos(x)'), '0', 4);
  ok(r.ok, 'taylor cos x');

  r = CALC.taylor(P('ln(1+x)'), '0', 3);
  ok(r.ok, 'taylor ln(1+x)');

  // 非 0 点的泰勒：系数退化为小数近似，但取值应当可信
  const r1 = CALC.taylor(P('e^x'), '1', 3);
  ok(r1.ok && r1.text.indexOf('(x − 1)') >= 0, 'taylor 在 x=1 处展开', r1.text);
  close(CALC.evaluate(r1.result, { x: 1.001 }), Math.exp(1.001), 1e-5, 'taylor e^x @1 在 x=1.001 的近似');
})();

/* ---------------- 7. 求值 / 采样 / 求根 ---------------- */
(function () {
  close(num(P('sin(x)'), { x: Math.PI / 6 }), 0.5, 1e-12, 'evaluate sin(π/6) = 0.5');
  close(num(P('a*x^2'), { x: 2, a: 3 }), 12, 1e-12, 'evaluate 多变量');

  const pts = CALC.sample(P('1/x'), -1, 1, 4, 'x');
  ok(Array.isArray(pts) && pts.length === 5, 'sample 返回 n+1 个点', String(pts.length));
  const zero = pts.filter(p => Math.abs(p[0]) < 1e-12)[0];
  ok(zero && zero[1] === null, 'sample 在 x=0 处对 1/x 返回 null');

  let roots = CALC.roots_numeric(P('x^2-1'), -3, 3);
  ok(roots.length === 2 && Math.abs(roots[0] + 1) < 1e-9 && Math.abs(roots[1] - 1) < 1e-9,
    'roots_numeric x²−1 → [−1, 1]', JSON.stringify(roots));
  roots = CALC.roots_numeric(P('x^2+1'), -3, 3);
  ok(roots.length === 0, 'roots_numeric x²+1 → []');
  roots = CALC.roots_numeric(P('sin(x)'), -7, 7);
  ok(roots.length === 5, 'roots_numeric sin x 在 (−7,7) 有 5 个根', JSON.stringify(roots));

  throwsCN(() => CALC.evaluate(P('1/x'), { x: 0 }), 'evaluate 在无定义点抛中文错');
})();

/* ---------------- 8. 化简 / 展开 / 因式分解 / 打印 ---------------- */
(function () {
  ok(pretty(CALC.simplify(P('x + x'))) === '2x', 'simplify x+x = 2x', pretty(CALC.simplify(P('x + x'))));
  const ex = CALC.expand(P('(x+1)^2'));
  close(num(ex, { x: 3 }), 16, 1e-12, 'expand (x+1)² 数值');
  ok(pretty(ex) === 'x² + 2x + 1', 'expand (x+1)² 形状', pretty(ex));

  const fa = CALC.factor(P('x^2-1'));
  ok(pretty(fa).indexOf('x − 1') >= 0 && pretty(fa).indexOf('x + 1') >= 0,
    'factor x²−1 = (x−1)(x+1)', pretty(fa));
  const fa2 = CALC.factor(P('x^2+1'));
  ok(fa2 !== null && pretty(fa2).indexOf('x² + 1') >= 0, 'factor x²+1 原样返回', pretty(fa2));

  ok(pretty(P('2*(x+1)/3')) === '2(x + 1)/3', 'pretty 分数系数保留括号', pretty(P('2*(x+1)/3')));
  ok(pretty(P('1/(x+1)^2')) === '1/(x + 1)²', 'pretty 1/(x+1)²', pretty(P('1/(x+1)^2')));
  ok(pretty(P('e^(2x)')) === 'e²ˣ', 'pretty e^(2x) → e²ˣ', pretty(P('e^(2x)')));
  ok(CALC.latex(P('1/(x+1)')).indexOf('\\frac') >= 0, 'latex 输出 \\frac');
  ok(pretty(P('-1')).indexOf('−') >= 0, 'pretty 用 U+2212 负号', pretty(P('-1')));

  const lv = CALC.latex_of_value('3/4');
  ok(lv.indexOf('frac') >= 0, 'latex_of_value 3/4', lv);
  CALC.latex_of_value('-1.5');
  CALC.latex_of_value('\\pi/2');
  ok(true, 'latex_of_value 不抛异常');
})();

/* ---------------- 9. latex → parse 回环 ---------------- */
(function () {
  const srcs = [
    'x^2 + 2x + 1', 'sin(x)/x', 'e^(-x^2)', '1/(x^2+1)', 'sqrt(x)',
    '2*pi*x', 'ln(x)', '|x|', 'x^3 - 3x + 1', 'cos(2x)', '1/(x+1)',
    'x*e^x', 'tan(x)', 'sqrt[3]{x}'
  ];
  for (const s of srcs) {
    const e1 = P(s);
    const l = CALC.latex(e1);
    let e2;
    try {
      e2 = P(l);
    } catch (err) {
      ok(false, 'latex 回环 parse: ' + s, 'latex=' + l + ' err=' + err.message);
      continue;
    }
    let worst = 0;
    for (let i = 0; i < 3; i++) {
      const x = 0.7 + i * 0.9;
      let v1, v2;
      try { v1 = num(e1, { x }); } catch (e) { v1 = null; }
      try { v2 = num(e2, { x }); } catch (e) { v2 = null; }
      if (v1 === null && v2 === null) continue;
      if (v1 === null || v2 === null) { worst = Infinity; continue; }
      worst = Math.max(worst, Math.abs(v1 - v2) / (1 + Math.abs(v1)));
    }
    ok(worst < 1e-9, 'latex 回环: ' + s, 'latex=' + l + ' 误差=' + worst);
  }
})();

/* ---------------- 10. 安全性：源码里没有 eval ---------------- */
(function () {
  const fs = require('fs');
  const path = require('path');
  const src = fs.readFileSync(path.join(__dirname, 'calc.js'), 'utf8');
  ok(!/\beval\s*\(/.test(src), '源码不含 eval(');
  ok(!/new\s+Function\s*\(/.test(src), '源码不含 new Function(');
  ok(!/(^|[^.\w])Function\s*\(/.test(src), '源码不含 Function 构造器调用');
})();

/* ---------------- 结果 ---------------- */
if (failures.length === 0) {
  console.log('ALL PASS（' + passCount + ' 项）');
} else {
  for (const f of failures) console.log('✗ ' + f);
  console.log('');
  console.log('FAILED：' + failures.length + ' 项失败，' + passCount + ' 项通过');
  process.exitCode = 1;
}
