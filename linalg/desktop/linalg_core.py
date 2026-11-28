# -*- coding: utf-8 -*-
"""线代计算器 · 数学内核

精确部分（分数运算）：加减乘、转置、行列式、逆、秩、行最简形、线性方程组、LU。
数值部分（浮点）：特征值 / 特征向量、QR、SVD。

所有面向用户的错误都抛 LinalgError，消息为中文，可直接展示。
"""

from fractions import Fraction
from typing import List, Optional, Sequence, Tuple
import math

Matrix = List[List[Fraction]]

MAX_SIZE = 8


class LinalgError(Exception):
    """可以直接展示给用户的中文错误。"""


# --------------------------------------------------------------------------
# 基础
# --------------------------------------------------------------------------

def parse_cell(text: str) -> Fraction:
    """把输入框内容解析为分数。空 → 0；支持 3 / -2.5 / 1/2 / 3/4。"""
    s = (text or "").strip()
    s = s.replace("−", "-").replace("–", "-").replace("—", "-")
    s = s.replace(",", "").replace("，", "").replace(" ", "")
    if not s:
        return Fraction(0)
    try:
        return Fraction(s)
    except (ValueError, ZeroDivisionError):
        raise LinalgError(
            "“{}”不是合法数字。可以输入 3、-2.5、1/2 这样的写法。".format(s)
        )


def zeros(rows: int, cols: int) -> Matrix:
    return [[Fraction(0) for _ in range(cols)] for _ in range(rows)]


def identity(n: int) -> Matrix:
    m = zeros(n, n)
    for i in range(n):
        m[i][i] = Fraction(1)
    return m


def dims(m: Matrix) -> Tuple[int, int]:
    return len(m), len(m[0])


def _copy(m: Matrix) -> Matrix:
    # 一律转成 Fraction：否则传进来的 int 在做除法时会变成 float，分数精度就丢了
    out = []
    for row in m:
        out.append([v if isinstance(v, Fraction) else Fraction(v) for v in row])
    return out


def _check_matrix(m: Matrix, name: str) -> None:
    if not m or not m[0]:
        raise LinalgError("{} 是空的，请先输入数字。".format(name))
    cols = len(m[0])
    if cols == 0:
        raise LinalgError("{} 是空的，请先输入数字。".format(name))
    if len(m) > MAX_SIZE or cols > MAX_SIZE:
        raise LinalgError("矩阵最大支持 8×8。")
    for row in m:
        if len(row) != cols:
            raise LinalgError("{} 的行长度不一致。".format(name))


def _require_square(m: Matrix, name: str) -> int:
    _check_matrix(m, name)
    r, c = dims(m)
    if r != c:
        raise LinalgError(
            "{} 是 {}×{}，不是方阵，不能做这个运算。方阵要求行数 = 列数。".format(
                name, r, c
            )
        )
    return r


def fmt_frac(x: Fraction) -> str:
    if x.denominator == 1:
        return str(x.numerator)
    return "{}/{}".format(x.numerator, x.denominator)


def fmt_float(x: float, nd: int = 6) -> str:
    if math.isnan(x):
        return "NaN"
    if math.isinf(x):
        return "∞" if x > 0 else "-∞"
    if abs(x) < 5e-13:
        return "0"
    if abs(x - round(x)) < 1e-12:
        return str(int(round(x)))
    s = "{:.{}f}".format(x, nd)
    s = s.rstrip("0").rstrip(".")
    return s if s not in ("", "-0") else "0"


# --------------------------------------------------------------------------
# 基本运算
# --------------------------------------------------------------------------

def add(a: Matrix, b: Matrix, an: str = "A", bn: str = "B") -> Matrix:
    _check_matrix(a, an)
    _check_matrix(b, bn)
    ra, ca = dims(a)
    rb, cb = dims(b)
    if (ra, ca) != (rb, cb):
        raise LinalgError(
            "{} 是 {}×{}，{} 是 {}×{}，尺寸不同，不能相加或相减。".format(
                an, ra, ca, bn, rb, cb
            )
        )
    return [[a[i][j] + b[i][j] for j in range(ca)] for i in range(ra)]


def sub(a: Matrix, b: Matrix, an: str = "A", bn: str = "B") -> Matrix:
    _check_matrix(a, an)
    _check_matrix(b, bn)
    ra, ca = dims(a)
    rb, cb = dims(b)
    if (ra, ca) != (rb, cb):
        raise LinalgError(
            "{} 是 {}×{}，{} 是 {}×{}，尺寸不同，不能相加或相减。".format(
                an, ra, ca, bn, rb, cb
            )
        )
    return [[a[i][j] - b[i][j] for j in range(ca)] for i in range(ra)]


def matmul(a: Matrix, b: Matrix, an: str = "A", bn: str = "B") -> Matrix:
    _check_matrix(a, an)
    _check_matrix(b, bn)
    ra, ca = dims(a)
    rb, cb = dims(b)
    if ca != rb:
        raise LinalgError(
            "{} 的列数（{}）和 {} 的行数（{}）不相等，不能相乘。".format(
                an, ca, bn, rb
            )
            + "矩阵乘法要求“左矩阵列数 = 右矩阵行数”。"
        )
    out = zeros(ra, cb)
    for i in range(ra):
        ai = a[i]
        for k in range(ca):
            x = ai[k]
            if x == 0:
                continue
            bk = b[k]
            oi = out[i]
            for j in range(cb):
                if bk[j] != 0:
                    oi[j] += x * bk[j]
    return out


def transpose(a: Matrix, name: str = "A") -> Matrix:
    _check_matrix(a, name)
    r, c = dims(a)
    return [[a[i][j] for i in range(r)] for j in range(c)]


def scalar_mul(a: Matrix, k: Fraction, name: str = "A") -> Matrix:
    _check_matrix(a, name)
    r, c = dims(a)
    return [[a[i][j] * k for j in range(c)] for i in range(r)]


def trace(a: Matrix, name: str = "A") -> Fraction:
    n = _require_square(a, name)
    return sum((a[i][i] for i in range(n)), Fraction(0))


def is_symmetric(a: Matrix) -> bool:
    r, c = dims(a)
    if r != c:
        return False
    return all(a[i][j] == a[j][i] for i in range(r) for j in range(c))


# --------------------------------------------------------------------------
# 行列式 / 逆 / 秩 / 行最简形
# --------------------------------------------------------------------------

def det(a: Matrix, name: str = "A") -> Fraction:
    n = _require_square(a, name)
    m = _copy(a)
    sign = Fraction(1)
    result = Fraction(1)
    for i in range(n):
        pivot = None
        for r in range(i, n):
            if m[r][i] != 0:
                pivot = r
                break
        if pivot is None:
            return Fraction(0)
        if pivot != i:
            m[i], m[pivot] = m[pivot], m[i]
            sign = -sign
        pv = m[i][i]
        result *= pv
        for r in range(i + 1, n):
            if m[r][i] == 0:
                continue
            f = m[r][i] / pv
            for c in range(i, n):
                m[r][c] -= f * m[i][c]
    return sign * result


def inverse(a: Matrix, name: str = "A") -> Matrix:
    n = _require_square(a, name)
    m = _copy(a)
    inv = identity(n)
    for i in range(n):
        pivot = None
        for r in range(i, n):
            if m[r][i] != 0:
                pivot = r
                break
        if pivot is None:
            raise LinalgError(
                "{} 不可逆：行列式为 0（第 {} 列找不到主元）。".format(name, i + 1)
            )
        if pivot != i:
            m[i], m[pivot] = m[pivot], m[i]
            inv[i], inv[pivot] = inv[pivot], inv[i]
        pv = m[i][i]
        if pv != 1:
            m[i] = [x / pv for x in m[i]]
            inv[i] = [x / pv for x in inv[i]]
        for r in range(n):
            if r == i or m[r][i] == 0:
                continue
            f = m[r][i]
            m[r] = [x - f * y for x, y in zip(m[r], m[i])]
            inv[r] = [x - f * y for x, y in zip(inv[r], inv[i])]
    return inv


def rank(a: Matrix, name: str = "A") -> int:
    _check_matrix(a, name)
    m = _copy(a)
    rows, cols = dims(m)
    row = 0
    for col in range(cols):
        pivot = None
        for r in range(row, rows):
            if m[r][col] != 0:
                pivot = r
                break
        if pivot is None:
            continue
        m[row], m[pivot] = m[pivot], m[row]
        pv = m[row][col]
        for r in range(row + 1, rows):
            if m[r][col] != 0:
                f = m[r][col] / pv
                for c in range(col, cols):
                    m[r][c] -= f * m[row][c]
        row += 1
        if row == rows:
            break
    return row


def _rref(m: Matrix, ncols: Optional[int] = None) -> Tuple[Matrix, List[str]]:
    """对 m 的前 ncols 列做行最简形；返回 (结果, 步骤说明)。"""
    r = _copy(m)
    rows, cols = dims(r)
    if ncols is None:
        ncols = cols
    steps: List[str] = []
    row = 0
    for col in range(ncols):
        pivot = None
        for i in range(row, rows):
            if r[i][col] != 0:
                pivot = i
                break
        if pivot is None:
            continue
        if pivot != row:
            r[row], r[pivot] = r[pivot], r[row]
            steps.append("交换第 {} 行与第 {} 行".format(row + 1, pivot + 1))
        pv = r[row][col]
        if pv != 1:
            r[row] = [x / pv for x in r[row]]
            steps.append("第 {} 行 除以 {}".format(row + 1, fmt_frac(pv)))
        for i in range(rows):
            if i == row or r[i][col] == 0:
                continue
            f = r[i][col]
            r[i] = [x - f * y for x, y in zip(r[i], r[row])]
            if f == 1:
                steps.append("第 {} 行 ← 第 {} 行 − 第 {} 行".format(i + 1, i + 1, row + 1))
            elif f == -1:
                steps.append("第 {} 行 ← 第 {} 行 + 第 {} 行".format(i + 1, i + 1, row + 1))
            else:
                steps.append(
                    "第 {} 行 ← 第 {} 行 − ({}) × 第 {} 行".format(
                        i + 1, i + 1, fmt_frac(f), row + 1
                    )
                )
        row += 1
        if row == rows:
            break
    return r, steps


def rref(a: Matrix, name: str = "A") -> Tuple[Matrix, List[str]]:
    _check_matrix(a, name)
    return _rref(a)


# --------------------------------------------------------------------------
# 线性方程组
# --------------------------------------------------------------------------

def solve(a: Matrix, b: Sequence[Fraction], bname: str = "b") -> dict:
    """解 Ax = b。

    返回 dict：
      status: "unique" | "infinite" | "none"
      solution: 唯一解时的 x（list[Fraction]）
      particular / basis: 无穷多解时的特解与基础解系
      rank / rank_aug / free_cols / rref / steps
    """
    _check_matrix(a, "A")
    rows, cols = dims(a)
    if len(b) != rows:
        raise LinalgError(
            "方程组要求 b 有 {} 个数（A 的行数），现在有 {} 个。".format(rows, len(b))
        )
    aug = [[Fraction(0)] * (cols + 1) for _ in range(rows)]
    for i in range(rows):
        aug[i][:cols] = a[i][:]
        aug[i][cols] = b[i]

    r, steps = _rref(aug, ncols=cols)

    # 矛盾行：A 部分全 0，常数项非 0
    for i in range(rows):
        if all(r[i][j] == 0 for j in range(cols)) and r[i][cols] != 0:
            return {
                "status": "none",
                "rref": r,
                "steps": steps,
                "rank": rank(a),
            }

    pivots: List[Tuple[int, int]] = []
    for i in range(rows):
        for j in range(cols):
            if r[i][j] != 0:
                pivots.append((i, j))
                break
    pivot_cols = [j for _, j in pivots]
    free_cols = [j for j in range(cols) if j not in pivot_cols]

    if not free_cols:
        x = [Fraction(0)] * cols
        for i, j in pivots:
            x[j] = r[i][cols]
        return {
            "status": "unique",
            "solution": x,
            "rref": r,
            "steps": steps,
            "rank": len(pivots),
        }

    particular = [Fraction(0)] * cols
    for i, j in pivots:
        particular[j] = r[i][cols]
    basis = []
    for f in free_cols:
        v = [Fraction(0)] * cols
        v[f] = Fraction(1)
        for i, j in pivots:
            v[j] = -r[i][f]
        basis.append(v)

    return {
        "status": "infinite",
        "particular": particular,
        "basis": basis,
        "free_cols": free_cols,
        "rref": r,
        "steps": steps,
        "rank": len(pivots),
    }


def nullspace(a: Matrix, name: str = "A") -> dict:
    """求 Ax = 0 的解空间（零空间）。

    返回 dict：
      basis: 基础解系（list[列向量]），空列表表示只有零解
      nullity: 解空间维数 = 列数 − 秩
      rank / cols / pivot_cols / free_cols / rref / steps
    """
    _check_matrix(a, name)
    rows, cols = dims(a)
    r, steps = _rref(a)

    pivots: List[Tuple[int, int]] = []
    for i in range(rows):
        for j in range(cols):
            if r[i][j] != 0:
                pivots.append((i, j))
                break
    pivot_cols = [j for _, j in pivots]
    free_cols = [j for j in range(cols) if j not in pivot_cols]

    basis = []
    for f in free_cols:
        v = [Fraction(0)] * cols
        v[f] = Fraction(1)
        for i, j in pivots:
            v[j] = -r[i][f]
        basis.append(v)

    return {
        "basis": basis,
        "nullity": len(free_cols),
        "rank": len(pivots),
        "cols": cols,
        "pivot_cols": pivot_cols,
        "free_cols": free_cols,
        "rref": r,
        "steps": steps,
    }


# --------------------------------------------------------------------------
# 矩阵幂
# --------------------------------------------------------------------------

def matpow(a: Matrix, k: int, name: str = "A") -> Matrix:
    n = _require_square(a, name)
    if k < 0:
        return matpow(inverse(a, name), -k, name)
    result = identity(n)
    base = _copy(a)
    while k:
        if k & 1:
            result = matmul(result, base)
        base = matmul(base, base)
        k >>= 1
    return result


# --------------------------------------------------------------------------
# 数值部分
# --------------------------------------------------------------------------

def _to_numpy(a: Matrix):
    try:
        import numpy as np
    except ImportError:
        raise LinalgError("缺少 numpy 组件，无法进行数值计算。")
    return np.array([[float(x) for x in row] for row in a], dtype=float)


def eigen(a: Matrix, name: str = "A") -> dict:
    import numpy as np
    n = _require_square(a, name)
    arr = _to_numpy(a)
    if is_symmetric(a):
        vals, vecs = np.linalg.eigh(arr)
        symmetric = True
    else:
        vals, vecs = np.linalg.eig(arr)
        symmetric = False
    # 按实部从大到小排（对称矩阵 eigh 是升序，统一一下更符合阅读习惯）
    order = sorted(
        range(n),
        key=lambda i: (round(float(np.real(vals[i])), 10), round(float(np.imag(vals[i])), 10)),
        reverse=True,
    )
    vals = [vals[i] for i in order]
    vecs = [[vecs[i][j] for j in order] for i in range(n)]
    return {
        "values": [complex(v) for v in vals],
        "vectors": vecs,
        "symmetric": symmetric,
    }


def qr(a: Matrix, name: str = "A") -> Tuple[List[List[float]], List[List[float]]]:
    import numpy as np
    _check_matrix(a, name)
    m, n = dims(a)
    if m < n:
        raise LinalgError("QR 分解要求行数 ≥ 列数（现在是 {}×{}）。".format(m, n))
    arr = _to_numpy(a)
    q = np.zeros((m, n))
    rmat = np.zeros((n, n))
    for j in range(n):
        v = np.array(arr[:, j], dtype=float)
        for i in range(j):
            rmat[i][j] = float(np.dot(q[:, i], arr[:, j]))
            v = v - rmat[i][j] * q[:, i]
        norm = float(np.linalg.norm(v))
        if norm < 1e-12:
            raise LinalgError("A 的列向量线性相关，QR 分解需要各列线性无关。")
        q[:, j] = v / norm
        rmat[j][j] = norm
    return q.tolist(), rmat.tolist()


def svd(a: Matrix, name: str = "A") -> dict:
    import numpy as np
    _check_matrix(a, name)
    arr = _to_numpy(a)
    u, s, vt = np.linalg.svd(arr, full_matrices=False)
    m, n = dims(a)
    sigma = np.zeros((m, n))
    for i in range(min(m, n)):
        sigma[i][i] = s[i]
    return {
        "U": u.tolist(),
        "S": sigma.tolist(),
        "Vt": vt.tolist(),
        "singular_values": [float(x) for x in s],
    }


def lu(a: Matrix, name: str = "A") -> dict:
    n = _require_square(a, name)
    u = _copy(a)
    l = identity(n)
    p = identity(n)
    swaps = 0
    for k in range(n):
        pivot = None
        for i in range(k, n):
            if u[i][k] != 0:
                pivot = i
                break
        if pivot is None:
            continue
        if pivot != k:
            u[k], u[pivot] = u[pivot], u[k]
            p[k], p[pivot] = p[pivot], p[k]
            for j in range(k):
                l[k][j], l[pivot][j] = l[pivot][j], l[k][j]
            swaps += 1
        for i in range(k + 1, n):
            if u[i][k] != 0:
                f = u[i][k] / u[k][k]
                l[i][k] = f
                for j in range(k, n):
                    u[i][j] -= f * u[k][j]
    singular = any(u[i][i] == 0 for i in range(n))
    return {"P": p, "L": l, "U": u, "swaps": swaps, "singular": singular}
