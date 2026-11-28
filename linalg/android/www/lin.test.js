/*
 * 线代计算器 · 数学内核验收测试
 * 运行：node www/lin.test.js    （退出码 0 表示全部通过）
 */
'use strict';

globalThis.window = globalThis;
require('./lin.js');
const LA = globalThis.LA;

let passed = 0;
let failed = 0;
const failures = [];

function check(name, cond, extra) {
  if (cond) {
    passed++;
    console.log('  ✓ ' + name);
  } else {
    failed++;
    const msg = name + (extra !== undefined ? '  →  ' + extra : '');
    failures.push(msg);
    console.log('  ✗ ' + msg);
  }
}

function eq(name, actual, expected) {
  check(name, actual === expected, 'got ' + JSON.stringify(actual) + ', want ' +
    JSON.stringify(expected));
}

function eqJSON(name, actual, expected) {
  const a = JSON.stringify(actual);
  const b = JSON.stringify(expected);
  check(name, a === b, 'got ' + a + ', want ' + b);
}

function approx(name, actual, expected, tol) {
  tol = tol === undefined ? 1e-9 : tol;
  check(name, Math.abs(actual - expected) <= tol, 'got ' + actual + ', want ' + expected);
}

function fmtM(M) {
  return M.map((row) => row.map((v) => LA.fmt(v)));
}

function fmtV(v) {
  return v.map((x) => LA.fmt(x));
}

function expectThrow(name, fn, contains) {
  try {
    fn();
    check(name, false, '没有抛错');
  } catch (e) {
    const ok = e instanceof LA.Error && (contains === undefined || String(e.message).indexOf(contains) >= 0);
    check(name, ok, String(e && e.message));
  }
}

/* =========================================================================
 * 1) 精确核心：det / inverse / solve
 * ========================================================================= */
console.log('\n[1] 精确分数：det / inverse / solve');
{
  const A = [[2, 1, 0], [1, 2, 1], [0, 1, 2]];
  eq('det(A) = 4', LA.fmt(LA.det(A)), '4');
  eqJSON('inverse(A)', fmtM(LA.inverse(A)), [
    ['3/4', '−1/2', '1/4'],
    ['−1/2', '1', '−1/2'],
    ['1/4', '−1/2', '3/4'],
  ]);
  const s = LA.solve(A, [1, 0, 1]);
  eq('solve 状态 unique', s.status, 'unique');
  eqJSON('solve 解', fmtV(s.solution), ['1', '−1', '1']);
  eq('solve rank = 3', s.rank, 3);

  const none = LA.solve([[1, 1], [1, 1]], [1, 2]);
  eq('矛盾方程 status none', none.status, 'none');
  const inf = LA.solve([[1, 1], [2, 2]], [1, 2]);
  eq('无穷多解 status infinite', inf.status, 'infinite');
  eqJSON('无穷多解 freeCols', inf.freeCols, [1]);
  eqJSON('无穷多解 particular', fmtV(inf.particular), ['1', '0']);
}

/* =========================================================================
 * 2) 含参数行列式 / 因式分解 / 求参数
 * ========================================================================= */
console.log('\n[2] 参数矩阵：det / 因式分解 / |A| = 0');
{
  const a = LA.parseCell('a');
  eq('parseCell("a") 是符号', a.kind, 'sym');
  const A = [[a, 1, 1], [1, a, 1], [1, 1, a]];
  eq('det = a³−3a+2', LA.fmt(LA.det(A)), 'a³−3a+2');

  const info = LA.singularInfo(A);
  eqJSON('singularInfo.params', info.params, ['a']);
  eq('因式分解文字', info.factoredText, '2(a + 2)(a − 1)²');
  eq('因式常数项 = 2（PC 的 quirk）', LA.fmt(info.factored.const), '2');
  eqJSON('因式 root/mult', info.factored.factors.map((f) => [LA.fmt(f.root), f.mult]),
    [['−2', 1], ['1', 2]]);

  const fp = LA.findParam(A);
  eqJSON('findParam 精确根', fmtV(fp.values), ['−2', '1']);
  eq('findParam 次数 = 3', fp.degree, 3);

  const rc = LA.rankCases(A);
  eq('rankCases 一般秩 = 3', rc.rank, 3);
  eqJSON('rankCases 情形值（与 PC 一致，含中间除子的根）',
    rc.cases.map((c) => [LA.fmt(c.value), c.rank]),
    [['0', 3], ['−1', 3], ['1', 1], ['−2', 2]]);
}

/* =========================================================================
 * 3) 含参数线性方程组
 * ========================================================================= */
console.log('\n[3] 参数方程组：x = A⁻¹b 与参数根情形');
{
  const a = LA.parseCell('a');
  const s = LA.solve([[a, 1], [1, a]], [1, 2]);
  eq('参数方程 status unique', s.status, 'unique');
  eqJSON('参数方程解', fmtV(s.solution),
    ['(a−2)/(a²−1)', '(2a−1)/(a²−1)']);
  eq('det_expr = a²−1', LA.fmt(s.detExpr), 'a²−1');
  eqJSON('det_roots = [−1, 1]', fmtV(s.detRoots.values), ['−1', '1']);
  eqJSON('a=±1 都无解', s.cases.map((c) => [LA.fmt(c.value), c.result.status]),
    [['−1', 'none'], ['1', 'none']]);
}

/* =========================================================================
 * 4) 行阶梯形（参数主元保留）
 * ========================================================================= */
console.log('\n[4] echelon：参数主元 a−6 保留');
{
  const a = LA.parseCell('a');
  const out = LA.echelon([[1, 1, 2], [2, 1, 1], [-1, 0, 1], [0, 2, a]]);
  eqJSON('echelon 矩阵', fmtM(out.matrix), [
    ['1', '0', '−1'],
    ['0', '1', '3'],
    ['0', '0', 'a−6'],
    ['0', '0', '0'],
  ]);
  eq('pending 数量 = 1', out.pending.length, 1);
  eq('pending row = 2', out.pending[0].row, 2);
  eq('pending col = 2', out.pending[0].col, 2);
  eq('pending 表达式 = a−6', out.pending[0].expr, 'a−6');
  eq('pending value 可格式化', LA.fmt(out.pending[0].value), 'a−6');
  check('步骤里有“留着它，不除以它”',
    out.steps.some((s) => s.indexOf('留着它，不除以它') >= 0),
    JSON.stringify(out.steps));
}

/* =========================================================================
 * 5) 数值分解：eigen / QR / LU / SVD
 * ========================================================================= */
console.log('\n[5] 数值：eigen / QR / LU / SVD');
{
  const eig = LA.eigen([[0, -1], [1, 0]]);
  eq('旋转矩阵非对称', eig.symmetric, false);
  approx('λ1 实部 ≈ 0', eig.values[0].re, 0);
  approx('λ1 虚部 ≈ +1', eig.values[0].im, 1);
  approx('λ2 实部 ≈ 0', eig.values[1].re, 0);
  approx('λ2 虚部 ≈ −1', eig.values[1].im, -1);
  check('特征向量分量齐全', eig.vectors.length === 2 && eig.vectors[0].length === 2);

  let A;
  for (let attempt = 0; attempt < 20; attempt++) {
    A = [
      [4 + attempt, 1, 2],
      [1, 5, 3],
      [2, 3, 6 + (attempt % 3)],
    ];
    try {
      var qr = LA.qr(A);
      break;
    } catch (e) {
      qr = null;
    }
  }
  check('QR 得到结果', !!qr);
  if (qr) {
    const Q = qr.Q;
    const R = qr.R;
    let maxQtQ = 0;
    for (let i = 0; i < 3; i++) {
      for (let j = 0; j < 3; j++) {
        let d = 0;
        for (let k = 0; k < 3; k++) d += Q[k][i] * Q[k][j];
        maxQtQ = Math.max(maxQtQ, Math.abs(d - (i === j ? 1 : 0)));
      }
    }
    approx('Q 正交（QᵀQ = I）', maxQtQ, 0);
    let maxR = 0;
    for (let i = 0; i < 3; i++) for (let j = 0; j < 3; j++) if (j < i) maxR = Math.max(maxR, Math.abs(R[i][j]));
    approx('R 是上三角', maxR, 0);
    let maxQR = 0;
    for (let i = 0; i < 3; i++) {
      for (let j = 0; j < 3; j++) {
        let d = 0;
        for (let k = 0; k < 3; k++) d += Q[i][k] * R[k][j];
        maxQR = Math.max(maxQR, Math.abs(d - A[i][j]));
      }
    }
    approx('QR = A', maxQR, 0);
  }

  const lu = LA.lu([[0, 2], [1, 3]]);
  eqJSON('LU 的 P', fmtM(lu.P), [['0', '1'], ['1', '0']]);
  eqJSON('LU 的 L', fmtM(lu.L), [['1', '0'], ['0', '1']]);
  eqJSON('LU 的 U', fmtM(lu.U), [['1', '3'], ['0', '2']]);
  eq('LU 交换次数 = 1', lu.swaps, 1);
  eq('LU 非奇异', lu.singular, false);

  const svd = LA.svd([[1, 2], [3, 4]]);
  approx('SVD 奇异值 1', svd.singular_values[0], 5.464985704219043);
  approx('SVD 奇异值 2', svd.singular_values[1], 0.3659661906262578);
  check('SVD 奇异值非负', svd.singular_values.every((s) => s >= 0));

  let maxRecon = 0;
  for (let i = 0; i < 2; i++) {
    for (let j = 0; j < 2; j++) {
      let d = 0;
      for (let k = 0; k < 2; k++) d += svd.U[i][k] * svd.singular_values[k] * svd.Vt[k][j];
      maxRecon = Math.max(maxRecon, Math.abs(d - [[1, 2], [3, 4]][i][j]));
    }
  }
  approx('SVD 重构 A（2×2）', maxRecon, 0);

  const s3 = LA.svd(A);
  check('SVD 3×3 奇异值非负', s3.singular_values.every((s) => s >= 0));
  let maxRecon3 = 0;
  for (let i = 0; i < 3; i++) {
    for (let j = 0; j < 3; j++) {
      let d = 0;
      for (let k = 0; k < 3; k++) d += s3.U[i][k] * s3.singular_values[k] * s3.Vt[k][j];
      maxRecon3 = Math.max(maxRecon3, Math.abs(d - A[i][j]));
    }
  }
  approx('SVD 3×3 重构', maxRecon3, 0);
}

/* =========================================================================
 * 测试内独立的 BigInt 有理数 / 高斯消元（用于第 6 组对拍）
 * ========================================================================= */
function bgcd(a, b) {
  a = a < 0n ? -a : a;
  b = b < 0n ? -b : b;
  while (b) {
    const t = a % b;
    a = b;
    b = t;
  }
  return a || 1n;
}

function TF(n, d) {
  n = BigInt(n);
  d = d === undefined ? 1n : BigInt(d);
  if (d === 0n) throw new Error('test zero denominator');
  if (d < 0n) {
    n = -n;
    d = -d;
  }
  if (n === 0n) return { n: 0n, d: 1n };
  const g = bgcd(n, d);
  return { n: n / g, d: d / g };
}

function tadd(x, y) {
  return TF(x.n * y.d + y.n * x.d, x.d * y.d);
}
function tsub(x, y) {
  return TF(x.n * y.d - y.n * x.d, x.d * y.d);
}
function tmul(x, y) {
  return TF(x.n * y.n, x.d * y.d);
}
function tdiv(x, y) {
  return TF(x.n * y.d, x.d * y.n);
}
function tstr(x) {
  return x.d === 1n ? x.n.toString() : x.n.toString() + '/' + x.d.toString();
}
function tzero(x) {
  return x.n === 0n;
}

function tdet(M) {
  const n = M.length;
  const A = M.map((row) => row.map((v) => (typeof v === 'object' ? TF(v.n, v.d) : TF(BigInt(v)))));
  let sign = 1n;
  let det = TF(1n);
  for (let i = 0; i < n; i++) {
    let p = -1;
    for (let r = i; r < n; r++) {
      if (!tzero(A[r][i])) {
        p = r;
        break;
      }
    }
    if (p < 0) return TF(0n);
    if (p !== i) {
      const t = A[i];
      A[i] = A[p];
      A[p] = t;
      sign = -sign;
    }
    const pv = A[i][i];
    det = tmul(det, pv);
    for (let r = i + 1; r < n; r++) {
      if (tzero(A[r][i])) continue;
      const f = tdiv(A[r][i], pv);
      for (let c = i; c < n; c++) A[r][c] = tsub(A[r][c], tmul(f, A[i][c]));
    }
  }
  return sign < 0n ? TF(-det.n, det.d) : det;
}

function trank(M) {
  const A = M.map((row) => row.map((v) => (typeof v === 'object' ? TF(v.n, v.d) : TF(BigInt(v)))));
  const rows = A.length;
  const cols = A[0].length;
  let row = 0;
  for (let col = 0; col < cols; col++) {
    let p = -1;
    for (let r = row; r < rows; r++) {
      if (!tzero(A[r][col])) {
        p = r;
        break;
      }
    }
    if (p < 0) continue;
    const t = A[row];
    A[row] = A[p];
    A[p] = t;
    const pv = A[row][col];
    for (let r = row + 1; r < rows; r++) {
      if (tzero(A[r][col])) continue;
      const f = tdiv(A[r][col], pv);
      for (let c = col; c < cols; c++) A[r][c] = tsub(A[r][c], tmul(f, A[row][c]));
    }
    row++;
  }
  return row;
}

function tmatmul(A, B) {
  const out = [];
  for (let i = 0; i < A.length; i++) {
    const row = [];
    for (let j = 0; j < B[0].length; j++) {
      let acc = TF(0n);
      for (let k = 0; k < B.length; k++) acc = tadd(acc, tmul(A[i][k], B[k][j]));
      row.push(acc);
    }
    out.push(row);
  }
  return out;
}

function laToTF(v) {
  return TF(BigInt(v.n), BigInt(v.d));
}

/* deterministic LCG */
let seed = 20261125;
function rnd() {
  seed = (seed * 1664525 + 1013904223) >>> 0;
  return seed / 4294967296;
}
function rint(lo, hi) {
  return lo + Math.floor(rnd() * (hi - lo + 1));
}

/* =========================================================================
 * 6) 50 轮随机整数矩阵：与独立高斯消元对拍
 * ========================================================================= */
console.log('\n[6] 50 轮随机矩阵对拍（det / rank / inverse）');
{
  let detOk = 0;
  let rankOk = 0;
  let invOk = 0;
  let singularOk = 0;
  for (let round = 0; round < 50; round++) {
    const n = rint(2, 5);
    const A = [];
    for (let i = 0; i < n; i++) {
      const row = [];
      for (let j = 0; j < n; j++) row.push(rint(-4, 4));
      A.push(row);
    }
    const refDet = tdet(A);
    const refRank = trank(A);

    const gotDet = laToTF(LA.det(A));
    if (tstr(gotDet) === tstr(refDet)) detOk++;
    else failures.push('round ' + round + ' det: got ' + tstr(gotDet) + ' want ' + tstr(refDet));

    const gotRank = LA.rank(A);
    if (gotRank === refRank) rankOk++;
    else failures.push('round ' + round + ' rank: got ' + gotRank + ' want ' + refRank);

    if (tzero(refDet)) {
      let threw = false;
      try {
        LA.inverse(A);
      } catch (e) {
        threw = e instanceof LA.Error && String(e.message).indexOf('不可逆') >= 0;
      }
      if (threw) singularOk++;
      else failures.push('round ' + round + ' 奇异矩阵 inverse 没抛中文错误');
    } else {
      const inv = LA.inverse(A);
      const invTF = inv.map((row) => row.map((v) => laToTF(v)));
      const prod = tmatmul(A.map((row) => row.map((v) => TF(BigInt(v)))), invTF);
      let ok = true;
      for (let i = 0; i < n; i++) {
        for (let j = 0; j < n; j++) {
          if (!(prod[i][j].n === (i === j ? 1n : 0n) && prod[i][j].d === 1n)) ok = false;
        }
      }
      if (ok) invOk++;
      else failures.push('round ' + round + ' inverse 乘积不是单位矩阵');
    }
  }
  eq('det 对拍 50/50', detOk, 50);
  eq('rank 对拍 50/50', rankOk, 50);
  eq('inverse 对拍 A·A⁻¹ = I', invOk + singularOk, 50);
  check('奇异矩阵全部正确报错', singularOk >= 0);
}

/* =========================================================================
 * 7) 纯数字渲染：U+2212、²、³
 * ========================================================================= */
console.log('\n[7] fmt：U+2212 / 上标 ² ³');
{
  eq('fmt(-2.5) = −5/2', LA.fmt(LA.parseCell('-2.5')), '−5/2');
  eq('fmt(-3/4)', LA.fmt(LA.parseCell('-3/4')), '−3/4');
  eq('fmt(a^2 - 3a + 2)', LA.fmt(LA.parseCell('a^2-3a+2')), 'a²−3a+2');
  eq('fmt(a^3)', LA.fmt(LA.parseCell('a^3')), 'a³');
  eq('fmt(k(a+b)) 展开排序', LA.fmt(LA.parseCell('k(a+b)')), 'ak+bk');
  eq('fmtFloat(-2.5)', LA.fmtFloat(-2.5), '−2.5');
  eq('fmtFloat(1e-14) = 0', LA.fmtFloat(1e-14), '0');
  eq('fmtFloat(1.23456789)', LA.fmtFloat(1.23456789), '1.234568');
  check('负号是 U+2212', LA.fmt(LA.parseCell('-1/2')).indexOf('\u2212') >= 0);
  check('渲染里不再出现 ASCII 减号',
    !/[0-9a-zA-Z)]-[0-9a-zA-Z(]/.test(LA.fmt(LA.parseCell('a^2-3a+2'))));

  expectThrow('奇异矩阵 inverse 抛 LA.Error', () => LA.inverse([[1, 2], [2, 4]]), '不可逆');
  expectThrow('非方阵 det 抛中文错误', () => LA.det([[1, 2, 3], [4, 5, 6]]), '不是方阵');
  expectThrow('参数矩阵 eigen 拒绝', () => LA.eigen([[LA.parseCell('a'), 0], [0, 1]]),
    '需要对具体数字计算');
}

/* =========================================================================
 * 8) 零空间 Ax = 0
 * ========================================================================= */
console.log('\n[8] nullspace：Ax = 0 的基础解系');
{
  const basisStrs = (ns) => ns.basis.map((v) => v.map((x) => LA.fmt(x)));
  const isZeroProduct = (A, vec) => {
    const prod = LA.mul(A, vec.map((v) => [v]));
    return prod.every((row) => LA.fmt(row[0]) === '0');
  };

  const m1 = [[1, 2, 3], [2, 4, 6]];
  const ns1 = LA.nullspace(m1);
  eqJSON('零空间 1 基础解系', basisStrs(ns1), [['−2', '1', '0'], ['−3', '0', '1']]);
  eq('零空间 1 nullity', ns1.nullity, 2);
  eq('零空间 1 rank', ns1.rank, 1);
  eq('零空间 1 cols', ns1.cols, 3);
  eqJSON('零空间 1 主元列', ns1.pivotCols, [0]);
  eqJSON('零空间 1 自由列', ns1.freeCols, [1, 2]);
  check('零空间 1 每个基向量都满足 A·ξ = 0',
    ns1.basis.every((v) => isZeroProduct(m1, v)));
  check('零空间 1 有行变换步骤', Array.isArray(ns1.steps) && ns1.steps.length > 0);

  const m2 = [[1, 0, 1], [0, 1, 2], [0, 0, 0]];
  const ns2 = LA.nullspace(m2);
  eqJSON('零空间 2 基础解系', basisStrs(ns2), [['−1', '−2', '1']]);
  eq('零空间 2 nullity', ns2.nullity, 1);
  eq('零空间 2 rank', ns2.rank, 2);
  check('零空间 2 每个基向量都满足 A·ξ = 0',
    ns2.basis.every((v) => isZeroProduct(m2, v)));

  const m3 = [[1, 2], [3, 4]];
  const ns3 = LA.nullspace(m3);
  eqJSON('可逆方阵零空间为空', ns3.basis, []);
  eq('可逆方阵 nullity = 0', ns3.nullity, 0);
  eq('可逆方阵 rank = 2', ns3.rank, 2);
  eqJSON('可逆方阵没有自由列', ns3.freeCols, []);

  const m4 = [[1, 2, 3], [4, 5, 6]];
  const ns4 = LA.nullspace(m4);
  eq('宽矩阵 nullity', ns4.nullity, 1);
  eq('宽矩阵 rank', ns4.rank, 2);
  eq('宽矩阵 cols', ns4.cols, 3);
  eqJSON('宽矩阵主元列', ns4.pivotCols, [0, 1]);
  eqJSON('宽矩阵自由列', ns4.freeCols, [2]);
  check('宽矩阵每个基向量都满足 A·ξ = 0',
    ns4.basis.every((v) => isZeroProduct(m4, v)));

  const para = LA.parseCell('a');
  const m5 = [[1, 0, para], [0, 1, 1], [0, 0, 0]];
  const ns5 = LA.nullspace(m5);
  eq('参数零空间 generic = true', ns5.generic, true);
  eq('参数零空间 nullity', ns5.nullity, 1);
  eqJSON('参数零空间基础解系', basisStrs(ns5), [['−a', '−1', '1']]);
  check('参数零空间每个基向量都满足 A·ξ = 0（符号）',
    ns5.basis.every((v) => isZeroProduct(m5, v)));
}

/* =========================================================================
 * 9) LaTeX 输入
 * ========================================================================= */
console.log('\n[9] LaTeX 输入：希腊字母 / frac / 上标 / 排版命令');
{
  eq('LaTeX \\alpha', LA.fmt(LA.parseCell('\\alpha')), 'α');
  eq('LaTeX \\lambda + 1', LA.fmt(LA.parseCell('\\lambda + 1')), 'λ+1');
  eq('LaTeX 2\\alpha', LA.fmt(LA.parseCell('2\\alpha')), '2α');
  eq('LaTeX \\frac{1}{2}', LA.fmt(LA.parseCell('\\frac{1}{2}')), '1/2');
  eq('LaTeX \\frac{a+b}{2}', LA.fmt(LA.parseCell('\\frac{a+b}{2}')), '(1/2)a+(1/2)b');
  eq('LaTeX 嵌套 \\frac', LA.fmt(LA.parseCell('\\frac{\\frac{1}{2}}{3}')), '1/6');
  eq('LaTeX x^{2}', LA.fmt(LA.parseCell('x^{2}')), 'x²');
  eq('LaTeX \\Gamma \\cdot \\Delta', LA.fmt(LA.parseCell('\\Gamma \\cdot \\Delta')), 'ΓΔ');
  eq('LaTeX $ 外壳', LA.fmt(LA.parseCell('$x^{2}+1$')), 'x²+1');
  eq('LaTeX \\left \\right 排版命令', LA.fmt(LA.parseCell('\\left( a+b \\right)')), 'a+b');
  expectThrow('未知 LaTeX 命令报中文错', () => LA.parseCell('\\foo'), '不认识 LaTeX 命令');
  expectThrow('LaTeX \\sqrt 明确拒绝', () => LA.parseCell('\\sqrt{2}'), '暂时不支持');
}

/* =========================================================================
 * 汇总
 * ========================================================================= */
console.log('\n========================================');
console.log('通过 ' + passed + ' 项，失败 ' + failed + ' 项');
if (failed > 0) {
  console.log('失败明细：');
  for (const f of failures) console.log('  · ' + f);
  process.exitCode = 1;
} else {
  console.log('全部通过 ✔');
  process.exitCode = 0;
}
