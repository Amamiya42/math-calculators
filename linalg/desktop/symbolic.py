# -*- coding: utf-8 -*-
"""
含参数（未知数）的符号线代内核。

只依赖标准库 + numpy（求高次模根的近似值），不引入 sympy：
    多项式 = 系数在有理数上的多变量多项式（字典存单项式）
    有理函数 = 多项式 / 多项式（分子分母都按单项式约掉公因子）
    矩阵运算在有理函数域上做，因此 a、k、λ 这类参数可以一路精确带下去。

对外接口（main.py 只用这些）：
    parse_cell(text)          解析单元格，返回 Fraction 或 Rat
    matrix_has_param(M)       矩阵里是否有参数
    det / inverse / rank / trace / rref / solve / add / sub / mul / transpose / scalar_mul / matpow
    singular_info(A)          解 |A| = 0：行列式、因式分解、参数取值
    fmt(v)                    转成界面上的字符串
"""

from fractions import Fraction
import re

import numpy as np

import linalg_core as la


class SymError(la.LinalgError):
    """符号运算里的用户级错误（中文提示）。"""


# --------------------------------------------------------------------------
# 单项式与多项式
# --------------------------------------------------------------------------

class Poly:
    """多变量多项式：{((名字, 次数), ...): 系数}，单项式按名字排序。"""

    __slots__ = ("t",)

    def __init__(self, terms=None):
        self.t = {}
        if terms:
            for mono, c in terms.items():
                c = Fraction(c)
                if c:
                    self.t[tuple(sorted(mono))] = c

    # -- 构造 -------------------------------------------------------------
    @staticmethod
    def zero():
        return Poly()

    @staticmethod
    def one():
        return Poly({(): Fraction(1)})

    @staticmethod
    def from_const(c):
        c = Fraction(c)
        return Poly({(): c}) if c else Poly()

    @staticmethod
    def symbol(name):
        return Poly({((name, 1),): Fraction(1)})

    # -- 查询 -------------------------------------------------------------
    def is_zero(self):
        return not self.t

    def is_const(self):
        return all(not mono for mono in self.t)

    def constant(self):
        return self.t.get((), Fraction(0))

    def symbols(self):
        out = set()
        for mono in self.t:
            for name, _e in mono:
                out.add(name)
        return out

    def total_degree(self):
        return max((sum(e for _n, e in mono) for mono in self.t), default=0)

    def degree_of(self, name):
        return max((dict(mono).get(name, 0) for mono in self.t), default=0)

    def eval(self, subs):
        total = Fraction(0)
        for mono, c in self.t.items():
            v = c
            for name, e in mono:
                v *= Fraction(subs[name]) ** e
            total += v
        return total

    def coeffs_of(self, name):
        """把多项式当成 name 的一元多项式，返回从 0 次到最高次的系数（Poly 列表）。"""
        deg = self.degree_of(name)
        out = [Poly() for _ in range(deg + 1)]
        for mono, c in self.t.items():
            d = dict(mono)
            e = d.pop(name, 0)
            out[e].t[tuple(sorted(d.items()))] = c
        return out

    # -- 运算 -------------------------------------------------------------
    def __add__(self, other):
        other = as_poly(other)
        t = dict(self.t)
        for mono, c in other.t.items():
            v = t.get(mono, Fraction(0)) + c
            if v:
                t[mono] = v
            else:
                t.pop(mono, None)
        return Poly(t)

    def __neg__(self):
        return Poly({m: -c for m, c in self.t.items()})

    def __sub__(self, other):
        return self + (-as_poly(other))

    def scale(self, c):
        c = Fraction(c)
        if not c:
            return Poly()
        return Poly({m: v * c for m, v in self.t.items()})

    def __mul__(self, other):
        other = as_poly(other)
        t = {}
        for m1, c1 in self.t.items():
            d1 = dict(m1)
            for m2, c2 in other.t.items():
                d = dict(d1)
                ok = True
                for name, e in m2:
                    d[name] = d.get(name, 0) + e
                if not ok:
                    continue
                mono = tuple(sorted(d.items()))
                v = t.get(mono, Fraction(0)) + c1 * c2
                if v:
                    t[mono] = v
                else:
                    t.pop(mono, None)
        return Poly(t)

    def __pow__(self, k):
        k = int(k)
        if k < 0:
            raise SymError("多项式不能取负次幂。")
        out = Poly.one()
        base = self
        while k:
            if k & 1:
                out = out * base
            base = base * base
            k >>= 1
        return out

    def __eq__(self, other):
        return isinstance(other, Poly) and self.t == other.t

    def __hash__(self):
        return hash(tuple(sorted(self.t.items())))

    def __repr__(self):
        return "Poly({})".format(poly_str(self))


def as_poly(v):
    if isinstance(v, Poly):
        return v
    if isinstance(v, Rat):
        if not v.d.is_const():
            raise SymError("这里需要一个整式，结果却是分式。")
        return v.n.scale(Fraction(1) / v.d.constant())
    return Poly.from_const(v)


# --------------------------------------------------------------------------
# 有理函数
# --------------------------------------------------------------------------

class Rat:
    """num / den（多项式），分母恒不为零多项式。"""

    __slots__ = ("n", "d")

    def __init__(self, num, den=None):
        num = as_poly(num)
        den = Poly.one() if den is None else as_poly(den)
        if den.is_zero():
            raise SymError("分母不能为 0。")
        if num.is_zero():
            self.n, self.d = Poly.zero(), Poly.one()
            return
        # 约掉分子分母的公单项式
        num, den = _cancel_monomial(num, den)
        # 约掉一元多项式的公因式（例如 (a−1)² / [(a+2)(a−1)²] → 1/(a+2)）
        num, den = _cancel_gcd(num, den)
        # 分母是常数：并进分子
        if den.is_const():
            c = den.constant()
            num, den = num.scale(Fraction(1) / c), Poly.one()
        # 让分母首项系数为正，看起来更顺
        if _lead_coef(den) < 0:
            num, den = -num, -den
        self.n, self.d = num, den

    # -- 查询 -------------------------------------------------------------
    def is_zero(self):
        return self.n.is_zero()

    def is_const(self):
        return self.d.is_const() and self.n.is_const()

    def const(self):
        return self.n.constant() / self.d.constant()

    def symbols(self):
        return self.n.symbols() | self.d.symbols()

    def eval(self, subs):
        return self.n.eval(subs) / self.d.eval(subs)

    # -- 运算 -------------------------------------------------------------
    def __add__(self, other):
        other = as_rat(other)
        num = self.n * other.d + other.n * self.d
        if num.is_zero():
            return Rat.zero()
        return Rat(num, self.d * other.d)

    def __neg__(self):
        return Rat(-self.n, self.d)

    def __sub__(self, other):
        return self + (-as_rat(other))

    def __mul__(self, other):
        other = as_rat(other)
        if self.is_zero() or other.is_zero():
            return Rat.zero()
        return Rat(self.n * other.n, self.d * other.d)

    def __truediv__(self, other):
        other = as_rat(other)
        if other.is_zero():
            raise SymError("不能除以 0。")
        return Rat(self.n * other.d, self.d * other.n)

    def __pow__(self, k):
        k = int(k)
        if k < 0:
            return Rat(self.d ** (-k), self.n ** (-k))
        return Rat(self.n ** k, self.d ** k)

    def __eq__(self, other):
        if not isinstance(other, Rat):
            return NotImplemented
        return self.n == other.n and self.d == other.d

    def __hash__(self):
        return hash((tuple(self.n.t.items()), tuple(self.d.t.items())))

    def __repr__(self):
        return "Rat({})".format(rat_str(self))

    @staticmethod
    def zero():
        return Rat(Poly.zero(), Poly.one())

    @staticmethod
    def one():
        return Rat(Poly.one(), Poly.one())


def as_rat(v):
    if isinstance(v, Rat):
        return v
    if isinstance(v, Poly):
        return Rat(v)
    return Rat(Poly.from_const(v))


def _lead_coef(p):
    mono = max(p.t, key=lambda m: (sum(e for _n, e in m), m))
    return p.t[mono]


def _mono_gcd(a, b):
    """两个多项式所有单项式的公共单项式部分。"""
    exps = {}
    for p in (a, b):
        per = None
        for mono in p.t:
            d = dict(mono)
            per = d if per is None else {k: min(per.get(k, 0), v) for k, v in d.items() if min(per.get(k, 0), v)}
        if per is None:
            return ()
        if not per:
            return ()
        exps = per if not exps else {k: min(exps.get(k, 0), v) for k, v in per.items()}
    return tuple(sorted(exps.items()))


def _cancel_monomial(num, den):
    g = _mono_gcd(num, den)
    if not g:
        return num, den
    gd = dict(g)

    def strip(p):
        out = {}
        for mono, c in p.t.items():
            d = dict(mono)
            for name, e in gd.items():
                d[name] = d.get(name, 0) - e
                if not d[name]:
                    del d[name]
            out[tuple(sorted(d.items()))] = c
        return Poly(out)

    return strip(num), strip(den)


def _u_coeffs(p, name):
    """把多项式当成 name 的一元多项式，返回从 0 次到最高次的 Fraction 系数。
    如果还含别的变量（不是一元），返回 None。"""
    out = []
    for c in p.coeffs_of(name):
        if not c.is_const():
            return None
        out.append(c.constant())
    while out and out[-1] == 0:
        out.pop()
    return out


def _u_trim(c):
    c = list(c)
    while c and c[-1] == 0:
        c.pop()
    return c


def _u_divmod(a, b):
    """一元多项式除法（系数低次在前），返回 (商, 余)。"""
    a = _u_trim(a)
    b = _u_trim(b)
    if not b:
        raise ZeroDivisionError("除式为零多项式")
    if len(a) < len(b):
        return [], a
    r = list(a)
    q = [Fraction(0)] * (len(a) - len(b) + 1)
    while len(r) >= len(b):
        shift = len(r) - len(b)
        coef = r[-1] / b[-1]
        q[shift] = coef
        for i in range(len(b)):
            r[shift + i] -= coef * b[i]
        r = _u_trim(r)
        if not r:
            break
    return _u_trim(q), r


def _u_gcd(a, b):
    """一元多项式最大公因式，首项归一为 1。"""
    a, b = _u_trim(a), _u_trim(b)
    while b:
        _q, r = _u_divmod(a, b)
        a, b = b, r
    if not a:
        return []
    lead = a[-1]
    return [x / lead for x in a]


def _poly_from_u(coeffs, name):
    t = {}
    for i, c in enumerate(coeffs):
        if c:
            # 0 次项是常数项，用空单项式，否则会渲染成 a⁰
            t[() if i == 0 else ((name, i),)] = c
    return Poly(t)


def _cancel_gcd(num, den):
    """分子分母都是同一个变量的一元多项式时，约掉公因式。"""
    vars_ = num.symbols() | den.symbols()
    if len(vars_) != 1:
        return num, den
    name = next(iter(vars_))
    na = _u_coeffs(num, name)
    da = _u_coeffs(den, name)
    if not na or not da:
        return num, den
    g = _u_gcd(na, da)
    if len(g) <= 1:
        return num, den
    qn, rn = _u_divmod(na, g)
    qd, rd = _u_divmod(da, g)
    if rn or rd:
        return num, den
    return _poly_from_u(qn, name), _poly_from_u(qd, name)


# --------------------------------------------------------------------------
# 显示
# --------------------------------------------------------------------------

SUPER = {"0": "⁰", "1": "¹", "2": "²", "3": "³", "4": "⁴",
         "5": "⁵", "6": "⁶", "7": "⁷", "8": "⁸", "9": "⁹"}


def _pow_text(name, e):
    if e == 1:
        return name
    return name + "".join(SUPER.get(ch, "^" + str(e)) for ch in str(e))


def _coef_text(c):
    """系数的显示：整数/分数。"""
    if c.denominator == 1:
        return str(c.numerator)
    return "{}/{}".format(c.numerator, c.denominator)


def poly_str(p, order=None):
    if p.is_zero():
        return "0"
    monomials = list(p.t)

    def key(mono):
        if order:
            rank = {name: i for i, name in enumerate(order)}
            degs = tuple(-dict(mono).get(name, 0) for name in order)
        else:
            degs = ()
        return (degs, -sum(e for _n, e in mono), tuple(n for n, _e in mono))

    monomials.sort(key=key)
    parts = []
    for mono in monomials:
        c = p.t[mono]
        sign = "-" if c < 0 else "+"
        mag = abs(c)
        body = "".join(_pow_text(name, e) for name, e in mono)
        if body:
            if mag == 1:
                piece = body
            elif mag.denominator == 1:
                piece = str(mag.numerator) + body
            else:
                piece = "({}){}".format(_coef_text(mag), body)
            piece = sign + piece
        else:
            piece = sign + _coef_text(mag)
        parts.append(piece)
    text = "".join(parts)
    if text.startswith("+"):
        text = text[1:]
    return text.replace("-", "−")


def rat_str(r):
    if r.d.is_const():
        if r.n.is_const():
            c = r.const()
            return _coef_text(c).replace("-", "−")
        return poly_str(r.n)
    top = poly_str(r.n)
    if len(r.n.t) > 1:
        top = "(" + top + ")"
    bottom = poly_str(r.d)
    if len(r.d.t) > 1:
        bottom = "(" + bottom + ")"
    return "{}/{}".format(top, bottom)


def fmt(v):
    """统一的显示入口；数字保持分数/小数风格。"""
    if isinstance(v, Rat):
        return rat_str(v)
    if isinstance(v, Fraction):
        return la.fmt_frac(v).replace("-", "−")
    if isinstance(v, (int, np.integer)):
        return str(int(v))
    if isinstance(v, float):
        return la.fmt_float(v).replace("-", "−")
    return str(v)


# --------------------------------------------------------------------------
# 解析：单元格里的 3、-2.5、1/2、a、2a、a^2-3a+2、k(a+b) 之类
# --------------------------------------------------------------------------

_GREEK = {
    "alpha": "α", "beta": "β", "gamma": "γ", "delta": "δ", "epsilon": "ε",
    "varepsilon": "ε", "zeta": "ζ", "eta": "η", "theta": "θ", "vartheta": "θ",
    "iota": "ι", "kappa": "κ", "lambda": "λ", "mu": "μ", "nu": "ν", "xi": "ξ",
    "omicron": "ο", "pi": "π", "varpi": "π", "rho": "ρ", "varrho": "ρ",
    "sigma": "σ", "varsigma": "ς", "tau": "τ", "upsilon": "υ", "phi": "φ",
    "varphi": "φ", "chi": "χ", "psi": "ψ", "omega": "ω",
    "Gamma": "Γ", "Delta": "Δ", "Theta": "Θ", "Lambda": "Λ", "Xi": "Ξ",
    "Pi": "Π", "Sigma": "Σ", "Upsilon": "Υ", "Phi": "Φ", "Psi": "Ψ",
    "Omega": "Ω",
}

SYMBOLS = set("abcdefghijklmnopqrstuvwxyz") | {"λ"} | set(_GREEK.values())

# LaTeX 里这些命令是纯排版用途，直接丢掉
_LATEX_DROP = ("left", "right", "big", "Big", "bigg", "Bigg", "displaystyle",
               "textstyle", "limits", "nolimits")


def _read_group(s, i):
    """从 s[i] 起读一个 {…}（或单个字符），返回 (内容, 下一个位置)。"""
    while i < len(s) and s[i] in " \t":
        i += 1
    if i >= len(s):
        return "", i
    if s[i] != "{":
        return s[i], i + 1
    depth = 0
    start = i + 1
    while i < len(s):
        if s[i] == "{":
            depth += 1
        elif s[i] == "}":
            depth -= 1
            if depth == 0:
                return s[start:i], i + 1
        i += 1
    raise SymError("花括号没有配对，检查一下 \\frac 或上标里的 { }。")


def latex_to_plain(text):
    """把常见 LaTeX 片段换成能算的写法。

    \\alpha → α，\\frac{a}{b} → ((a)/(b))，x^{2} → x^(2)，
    \\cdot / \\times → *，\\div → /，$…$ 外壳去掉。
    """
    s = text.strip()
    if s.startswith("$") and s.endswith("$") and len(s) >= 2:
        s = s[1:-1]
    out = []
    i = 0
    while i < len(s):
        ch = s[i]
        if ch == "\\" and i + 1 < len(s):
            j = i + 1
            name = ""
            while j < len(s) and s[j].isalpha():
                name += s[j]
                j += 1
            if not name:              # \ 后跟空格、{ 之类，当分隔符
                i += 1
                continue
            if name in _LATEX_DROP:
                while j < len(s) and s[j] == " ":
                    j += 1
                i = j
                continue
            if name == "frac":
                num, j = _read_group(s, j)
                den, j = _read_group(s, j)
                out.append("((" + latex_to_plain(num) + ")/(" + latex_to_plain(den) + "))")
                i = j
                continue
            if name == "sqrt":
                arg, j = _read_group(s, j)
                raise SymError("暂时不支持 \\sqrt：把根号换成 0.5 次方或小数。")
            if name in ("cdot", "times"):
                out.append("*")
            elif name == "div":
                out.append("/")
            elif name in _GREEK:
                out.append(_GREEK[name])
            elif name in ("lambda",):
                out.append("λ")
            elif name in ("pi",):
                out.append("π")
            else:
                raise SymError("不认识 LaTeX 命令 \\{}。".format(name))
            i = j
            continue
        if ch == "^":
            j = i + 1
            if j < len(s) and s[j] == "{":
                body, j = _read_group(s, j)
                inner = latex_to_plain(body).strip()
                if re.fullmatch(r"\d+", inner):
                    out.append("^" + inner)
                else:
                    out.append("^(" + inner + ")")
                i = j
                continue
            out.append("^")
            i += 1
            continue
        if ch == "{":
            body, j = _read_group(s, i)
            out.append("(" + latex_to_plain(body) + ")")
            i = j
            continue
        if ch in " \t\n\r":
            i += 1
            continue
        out.append(ch)
        i += 1
    return "".join(out)




_ALIAS = {
    "−": "-", "－": "-", "×": "*", "·": "*", "÷": "/",
    "（": "(", "）": ")", "^": "^", "＋": "+", "／": "/",
}


def _norm_text(text):
    s = text.strip()
    for k, v in _ALIAS.items():
        s = s.replace(k, v)
    s = s.replace(",", "")
    return s


_TOKEN = re.compile(r"\s*(\d+\.?\d*|\.\d+|[a-zA-Z\u0370-\u03ff]|\*\*|[+\-*/^()])")


def _tokenize(s):
    tokens = []
    pos = 0
    while pos < len(s):
        m = _TOKEN.match(s, pos)
        if not m:
            raise SymError("看不懂“{}”里的第 {} 个字符。".format(s, pos + 1))
        tok = m.group(1)
        pos = m.end()
        tokens.append(tok)
    return tokens


class _Parser:
    def __init__(self, tokens):
        self.toks = tokens
        self.i = 0

    def peek(self):
        return self.toks[self.i] if self.i < len(self.toks) else None

    def take(self):
        tok = self.peek()
        self.i += 1
        return tok

    def expect(self, tok):
        got = self.take()
        if got != tok:
            raise SymError("表达式里少了“{}”。".format(tok))

    # expr := term (('+'|'-') term)*
    def expr(self):
        node = self.term()
        while self.peek() in ("+", "-"):
            op = self.take()
            rhs = self.term()
            node = node + rhs if op == "+" else node - rhs
        return node

    # term := factor (('*'|'/') factor | 隐式乘法)*
    def term(self):
        node = self.factor()
        while True:
            tok = self.peek()
            if tok in ("*", "/"):
                self.take()
                rhs = self.factor()
                node = node * rhs if tok == "*" else node / rhs
            elif tok is not None and (tok[0].isdigit() or tok in ("(", "**") or tok[0].isalpha()) and tok not in ("+", "-", ")", "*", "/", "^"):
                rhs = self.factor()
                node = node * rhs
            else:
                break
        return node

    # factor := unary ('^' number)?
    def factor(self):
        base = self.unary()
        if self.peek() in ("^", "**"):
            self.take()
            tok = self.take()
            if tok is None or not tok.isdigit():
                raise SymError("指数只能是 0 到 9 的整数。")
            k = int(tok)
            if k > 9:
                raise SymError("指数太大了，最多 9 次。")
            base = base ** k
        return base

    # unary := ('+'|'-')* primary
    def unary(self):
        tok = self.peek()
        if tok == "+":
            self.take()
            return self.unary()
        if tok == "-":
            self.take()
            return -self.unary()
        return self.primary()

    def primary(self):
        tok = self.take()
        if tok is None:
            raise SymError("表达式不完整。")
        if tok == "(":
            node = self.expr()
            self.expect(")")
            return node
        if tok[0].isdigit() or tok[0] == ".":
            return Rat(Poly.from_const(_to_fraction(tok)))
        if tok[0].isalpha():
            name = tok
            if name not in SYMBOLS:
                raise SymError("暂不支持参数“{}”，可用的参数是 a–z 和 λ。".format(name))
            return Rat(Poly.symbol(name))
        raise SymError("表达式里有无法识别的内容：“{}”。".format(tok))


def _to_fraction(text):
    if "." in text:
        whole, _dot, frac = text.partition(".")
        if not whole:
            whole = "0"
        if not frac:
            frac = "0"
        digits = len(frac)
        return Fraction(int(whole + frac), 10 ** digits)
    return Fraction(int(text))


def is_param(v):
    return isinstance(v, (Rat, Poly))


def parse_cell(text):
    """数字走精确分数，带字母的走符号解析；支持 LaTeX 写法的希腊字母。"""
    s = _norm_text(latex_to_plain(text))
    if not s:
        return Fraction(0)
    has_letter = any(ch.isalpha() for ch in s)
    if not has_letter and "^" not in s and "(" not in s:
        return la.parse_cell(text)
    try:
        node = _Parser(_tokenize(s)).expr()
    except SymError:
        raise
    except ZeroDivisionError:
        raise SymError("不能除以 0。")
    if isinstance(node, Rat):
        if node.is_const():
            return node.const()
        return node
    return node


# --------------------------------------------------------------------------
# 矩阵工具
# --------------------------------------------------------------------------

def matrix_has_param(M):
    for row in M:
        for v in row:
            if isinstance(v, Rat) and not v.is_const():
                return True
    return False


def _rat_matrix(M):
    return [[as_rat(v) for v in row] for row in M]


def _submatrix(M, skip_r, skip_c):
    return [[M[i][j] for j in range(len(M[0])) if j != skip_c]
            for i in range(len(M)) if i != skip_r]


def check_square(M, what="行列式"):
    if len(M) != len(M[0]):
        raise SymError("{}只对方阵有意义：现在这个矩阵是 {}×{}。".format(what, len(M), len(M[0])))


def det(M):
    check_square(M)
    R = _rat_matrix(M)
    return _det_rat(R)


def _det_rat(R):
    n = len(R)
    if n == 0:
        raise SymError("空矩阵没有行列式。")
    if n == 1:
        return R[0][0]
    if n == 2:
        return R[0][0] * R[1][1] - R[0][1] * R[1][0]
    # 选 0 最多的那一行展开
    best_r, best_zeros = 0, -1
    for i in range(n):
        zeros = sum(1 for v in R[i] if v.is_zero())
        if zeros > best_zeros:
            best_r, best_zeros = i, zeros
    if best_zeros == n:
        return Rat.zero()
    total = Rat.zero()
    for j in range(n):
        v = R[best_r][j]
        if v.is_zero():
            continue
        sub = [[R[i][k] for k in range(n) if k != j] for i in range(n) if i != best_r]
        term = v * _det_rat(sub)
        if (best_r + j) % 2:
            term = -term
        total = total + term
    return total


def trace(M):
    if len(M) != len(M[0]):
        raise SymError("只有方阵才有迹。")
    total = Rat.zero()
    for i in range(len(M)):
        total = total + as_rat(M[i][i])
    return total


def transpose(M):
    return [[as_rat(M[i][j]) for i in range(len(M))] for j in range(len(M[0]))]


def _same_shape(A, B, what):
    if (len(A), len(A[0])) != (len(B), len(B[0])):
        raise la.LinalgError("{}要求两个矩阵尺寸相同：A 是 {}×{}，B 是 {}×{}。".format(
            what, len(A), len(A[0]), len(B), len(B[0])))


def add(A, B):
    _same_shape(A, B, "矩阵加法")
    return [[as_rat(A[i][j]) + as_rat(B[i][j]) for j in range(len(A[0]))] for i in range(len(A))]


def sub(A, B):
    _same_shape(A, B, "矩阵减法")
    return [[as_rat(A[i][j]) - as_rat(B[i][j]) for j in range(len(A[0]))] for i in range(len(A))]


def mul(A, B):
    if len(A[0]) != len(B):
        raise la.LinalgError("矩阵乘法要求 A 的列数 = B 的行数：A 是 {}×{}，B 是 {}×{}。".format(
            len(A), len(A[0]), len(B), len(B[0])))
    out = []
    for i in range(len(A)):
        row = []
        for j in range(len(B[0])):
            acc = Rat.zero()
            for k in range(len(A[0])):
                acc = acc + as_rat(A[i][k]) * as_rat(B[k][j])
            row.append(acc)
        out.append(row)
    return out


def scalar_mul(A, k):
    k = as_rat(k)
    return [[as_rat(v) * k for v in row] for row in A]


def matpow(A, p):
    check_square(A, "矩阵的幂")
    out = [[Rat.one() if i == j else Rat.zero() for j in range(len(A))] for i in range(len(A))]
    base = _rat_matrix(A)
    for _ in range(int(p)):
        out = mul(out, base)
    return out


def inverse(M):
    check_square(M, "逆矩阵")
    R = _rat_matrix(M)
    n = len(R)
    D = _det_rat(R)
    if D.is_zero():
        raise la.LinalgError("A 不可逆：行列式恒为 0。")
    out = []
    for i in range(n):
        row = []
        for j in range(n):
            sub = _submatrix(R, j, i)     # 伴随矩阵要转置
            cof = _det_rat(sub) if sub else Rat.one()
            if (i + j) % 2:
                cof = -cof
            row.append(cof / D)
        out.append(row)
    return out


def rank(M):
    R = _rat_matrix(M)
    rows, cols = len(R), len(R[0])
    r = 0
    for c in range(cols):
        pivot = None
        for i in range(r, rows):
            if not R[i][c].is_zero():
                pivot = i
                break
        if pivot is None:
            continue
        R[r], R[pivot] = R[pivot], R[r]
        pv = R[r][c]
        R[r] = [v / pv for v in R[r]]
        for i in range(rows):
            if i != r and not R[i][c].is_zero():
                factor = R[i][c]
                R[i] = [a - factor * b for a, b in zip(R[i], R[r])]
        r += 1
        if r == rows:
            break
    return r


def rref_ex(M):
    """通用行最简形，返回 (R, steps, divisors)。

    divisors 记录消元过程中“除过”的非常数主元：它们取 0 时，这张行最简形
    就不成立（那一行不能再除），需要单独代入重算。
    """
    R = _rat_matrix(M)
    rows, cols = len(R), len(R[0])
    steps = []
    divisors = []
    r = 0
    for c in range(cols):
        pivot = None
        for i in range(r, rows):
            if not R[i][c].is_zero():
                pivot = i
                break
        if pivot is None:
            continue
        if pivot != r:
            R[r], R[pivot] = R[pivot], R[r]
            steps.append("交换第 {} 行和第 {} 行".format(r + 1, pivot + 1))
        pv = R[r][c]
        if not (pv.is_const() and pv.const() == 1):
            if not pv.is_const():
                divisors.append(pv)
            R[r] = [v / pv for v in R[r]]
            steps.append("第 {} 行除以 {}".format(r + 1, rat_str(pv)))
        for i in range(rows):
            if i == r:
                continue
            factor = R[i][c]
            if factor.is_zero():
                continue
            R[i] = [a - factor * b for a, b in zip(R[i], R[r])]
            steps.append("第 {} 行 ← 第 {} 行 − ({}) × 第 {} 行".format(
                i + 1, i + 1, rat_str(factor), r + 1))
        r += 1
        if r == rows:
            break
    return R, steps, divisors


def rref(M):
    """通用行最简形（假设所有主元不为零），附带中文步骤。"""
    R, steps, _divisors = rref_ex(M)
    return R, steps


def echelon(M):
    """只做安全的行变换：交换、乘非零常数、加倍数。

    不除以含参数的主元，也不用它去消别的行，所以结果对任何参数取值都成立，
    参数原样留在矩阵里。返回 (R, steps, pending)；
    pending 是没能参与消元的参数主元 [(行, 列, 表达式)]。
    """
    R = _rat_matrix(M)
    rows, cols = len(R), len(R[0])
    steps = []
    pending = []
    r = 0
    for c in range(cols):
        if r >= rows:
            break
        const_pivot = None
        for i in range(r, rows):
            if R[i][c].is_const() and not R[i][c].is_zero():
                const_pivot = i
                break
        if const_pivot is not None:
            if const_pivot != r:
                R[r], R[const_pivot] = R[const_pivot], R[r]
                steps.append("交换第 {} 行和第 {} 行".format(r + 1, const_pivot + 1))
            pv = R[r][c]
            if pv.const() != 1:
                R[r] = [v / pv for v in R[r]]
                steps.append("第 {} 行除以 {}".format(r + 1, rat_str(pv)))
            for i in range(r + 1, rows):
                f = R[i][c]
                if f.is_zero():
                    continue
                R[i] = [a - f * b for a, b in zip(R[i], R[r])]
                steps.append("第 {} 行 ← 第 {} 行 − ({}) × 第 {} 行".format(
                    i + 1, i + 1, rat_str(f), r + 1))
            r += 1
            continue
        nz = None
        for i in range(r, rows):
            if not R[i][c].is_zero():
                nz = i
                break
        if nz is None:
            continue
        if nz != r:
            R[r], R[nz] = R[nz], R[r]
            steps.append("交换第 {} 行和第 {} 行".format(r + 1, nz + 1))
        pending.append((r, c, R[r][c]))
        steps.append("第 {} 行第 {} 列是 {}：留着它，不除以它（否则要先假设它不为 0）".format(
            r + 1, c + 1, rat_str(R[r][c])))
        r += 1

    for c in range(cols):
        for i in range(rows):
            row = R[i]
            first = None
            for j in range(cols):
                if not row[j].is_zero():
                    first = j
                    break
            if first != c:
                continue
            if not (row[c].is_const() and row[c].const() == 1):
                continue
            for k in range(rows):
                if k == i:
                    continue
                f = R[k][c]
                if f.is_zero():
                    continue
                R[k] = [a - f * b for a, b in zip(R[k], row)]
                steps.append("第 {} 行 ← 第 {} 行 − ({}) × 第 {} 行".format(
                    k + 1, k + 1, rat_str(f), i + 1))
    return R, steps, pending


# --------------------------------------------------------------------------
# 主元为零的特殊取值（含参数时，行最简形 / 秩会分情况）
# --------------------------------------------------------------------------

def _divisor_conditions(divisors):
    """把除过的主元转成 (参数名, 精确取值) 列表，顺带收集近似值和没展开的因子。"""
    exact, approx, skipped = [], [], []
    for d in divisors:
        if d.is_const():
            continue
        try:
            info = roots_of(d)
        except SymError:
            text = poly_str(as_rat(d).n)
            if text not in skipped:
                skipped.append(text)
            continue
        for v in info["values"]:
            item = (info["name"], v)
            if item not in exact:
                exact.append(item)
        for v in info["approx"]:
            if not isinstance(v, complex) or abs(v.imag) < 1e-12:
                item = (info["name"], v.real if isinstance(v, complex) else v)
                if item not in approx:
                    approx.append(item)
    return exact, approx, skipped


def _cases_for(M, divisors):
    exact, approx, skipped = _divisor_conditions(divisors)
    cases = []
    for name, val in exact:
        env = {name: val}
        try:
            num = [[as_rat(v).eval(env) for v in row] for row in M]
        except Exception:
            continue
        cases.append({
            "param": name,
            "value": val,
            "rank": la.rank(num),
            "rref": la.rref(num)[0],
        })
    return cases, approx, skipped


def rref_cases(M):
    """返回 (R, steps, cases, approx, skipped)。

    cases   每项含 param / value / rank / rref，是该取值下真实的数值行最简形。
    approx  没求出精确值的参数取值（只给近似）。
    skipped 含多个参数、无法逐个列举的因子（例如 a−b）。
    """
    R, steps, divisors = rref_ex(M)
    cases, approx, skipped = _cases_for(M, divisors)
    return R, steps, cases, approx, skipped


def rank_cases(M):
    """返回 (一般取值下的秩, cases, approx, skipped)。"""
    _R, _steps, divisors = rref_ex(M)
    cases, approx, skipped = _cases_for(M, divisors)
    return rank(M), cases, approx, skipped



# --------------------------------------------------------------------------
# 解方程组（含参数分类）
# --------------------------------------------------------------------------

def solve(A, b):
    """返回 dict：
        status  : unique / infinite / none
        generic : True 表示结果在“参数一般取值”下成立
        solution / particular+basis
        param, det_expr, det_roots, cases   —— 单参数方阵时的分类讨论
    """
    if len(A) != len(b):
        raise la.LinalgError("方程组不匹配：A 有 {} 行，b 有 {} 个分量。".format(len(A), len(b)))
    params = sorted({name for row in (list(A) + [[v] for v in b]) for v in row
                     if isinstance(v, Rat) for name in v.symbols()})
    square = len(A) == len(A[0])
    D = det(A) if square else None

    info = {"generic": True, "param": None, "det_expr": None, "det_roots": [], "cases": []}

    if square and D is not None and not D.is_zero():
        # 用伴随矩阵求 x = A⁻¹b：形式最干净，不带消元产生的杂因子
        n = len(A)
        R = _rat_matrix(A)
        sol = []
        for i in range(n):
            acc = Rat.zero()
            for j in range(n):
                sub = _submatrix(R, j, i)
                cof = _det_rat(sub) if sub else Rat.one()
                if (i + j) % 2:
                    cof = -cof
                acc = acc + cof * as_rat(b[j])
            sol.append(acc / D)
        info.update(status="unique", solution=sol)

        if len(params) == 1:
            name = params[0]
            info.update(param=name, det_expr=D)
            roots = roots_of(D, name)
            info["det_roots"] = roots
            for r in roots["values"]:
                M = _substitute(A, {name: r})
                vb = _substitute([[v] for v in b], {name: r})
                case = la.solve(_to_fractions(M), [v[0] for v in _to_fractions(vb)])
                info["cases"].append({"value": r, "result": case})
        return info

    # 通用消元（可能无解或无穷多解）
    rows, cols = len(A), len(A[0])
    aug = [[as_rat(A[i][j]) for j in range(cols)] + [as_rat(b[i])] for i in range(rows)]
    pivots = []
    r = 0
    for c in range(cols):
        pivot = None
        for i in range(r, rows):
            if not aug[i][c].is_zero():
                pivot = i
                break
        if pivot is None:
            continue
        aug[r], aug[pivot] = aug[pivot], aug[r]
        pv = aug[r][c]
        aug[r] = [v / pv for v in aug[r]]
        for i in range(rows):
            if i != r and not aug[i][c].is_zero():
                factor = aug[i][c]
                aug[i] = [x - factor * y for x, y in zip(aug[i], aug[r])]
        pivots.append(c)
        r += 1
        if r == rows:
            break
    # 矛盾行：0 = 非零
    for i in range(r, rows):
        if all(v.is_zero() for v in aug[i][:cols]) and not aug[i][cols].is_zero():
            info.update(status="none")
            if square and D is not None and not D.is_zero():
                pass
            return info
    free = [c for c in range(cols) if c not in pivots]
    particular = [Rat.zero() for _ in range(cols)]
    for k, c in enumerate(pivots):
        particular[c] = aug[k][cols]
    basis = []
    for f in free:
        vec = [Rat.zero() for _ in range(cols)]
        vec[f] = Rat.one()
        for k, c in enumerate(pivots):
            vec[c] = -aug[k][f]
        basis.append(vec)
    info.update(status="infinite" if free else "unique",
                particular=particular, basis=basis, rank=len(pivots))
    if not free:
        info["solution"] = [particular[c] for c in range(cols)]

    if square:
        info.update(param=params[0] if len(params) == 1 else None,
                    det_expr=D)
        if len(params) == 1:
            roots = roots_of(D, params[0])
            info["det_roots"] = roots
    return info


def _substitute(M, subs):
    out = []
    for row in M:
        new = []
        for v in row:
            if isinstance(v, Rat):
                if subs:
                    new.append(Rat(Poly.from_const(v.eval(subs))))
                else:
                    new.append(v)
            else:
                new.append(v)
        out.append(new)
    return out


def _to_fractions(M):
    return [[v.const() if isinstance(v, Rat) else Fraction(v) for v in row] for row in M]


# --------------------------------------------------------------------------
# 求 |A| = 0 的参数
# --------------------------------------------------------------------------

def singular_info(A):
    check_square(A)
    D = det(A)
    params = sorted(D.symbols())
    info = {"det": D, "params": params, "factored": None, "roots": None}
    if not params:
        info["numeric"] = D.const()
        return info
    if len(params) > 1:
        return info
    name = params[0]
    info["factored"] = factor_univariate(D, name)
    info["roots"] = roots_of(D, name)
    return info


def factor_univariate(rat_like, name):
    """把关于 name 的有理函数（实际是多项式）尽量分解成 (因式, 重数)。"""
    r = as_rat(rat_like)
    if not r.d.is_const():
        return None
    p = r.n
    coeffs = [c for c in p.coeffs_of(name)]
    if any((not c.is_const()) for c in coeffs):
        return None
    poly_coeffs = [c.constant() for c in coeffs]
    while poly_coeffs and poly_coeffs[-1] == 0:
        poly_coeffs.pop()
    if len(poly_coeffs) <= 1:
        return None
    factor, rest = _factor_rational(list(poly_coeffs))
    if rest is not None and len(rest) > 1:
        return None
    return factor


def _factor_rational(coeffs):
    """从低次到高次的有理系数；返回 (常数, [(一次因式常数项, 重数)]) 和残余系数。"""
    c = list(coeffs)
    while c and c[0] == 0:
        c.pop(0)            # 抽出 x 的幂，界面里不常见，直接放弃分解
    if not c:
        return None, None
    const = c[0]
    c = [v / const for v in c]
    factors = []
    roots = _rational_roots(c)
    for r in roots:
        mult = 0
        while len(c) > 1 and _eval_coeffs(c, r) == 0:
            c = _deflate(c, r)
            mult += 1
        factors.append((r, mult))
    return (const, factors), c


def _eval_coeffs(c, x):
    acc = Fraction(0)
    for v in reversed(c):
        acc = acc * x + v
    return acc


def _deflate(c, r):
    """已知 r 是根，用综合除法除以 (x − r)。"""
    n = len(c) - 1
    out = [Fraction(0)] * n
    carry = Fraction(0)
    for i in range(n - 1, -1, -1):
        carry = c[i + 1] + carry * r
        out[i] = carry
    while len(out) > 1 and out[-1] == 0:
        out.pop()
    return out


def _rational_roots(coeffs):
    """有理根定理：枚举 p/q。"""
    c = [Fraction(v) for v in coeffs]
    integ = 1
    for v in c:
        integ = integ * v.denominator // _gcd(integ, v.denominator)
    ints = [int(v * integ) for v in c]
    if not ints:
        return []
    lead = abs(ints[-1])
    const = abs(ints[0])
    if const == 0:
        return [Fraction(0)]
    ps = _divisors(const)
    qs = _divisors(lead)
    seen = []
    for p in ps:
        for q in qs:
            for sign in (1, -1):
                r = Fraction(sign * p, q)
                if r in seen:
                    continue
                if _eval_coeffs(c, r) == 0:
                    seen.append(r)
    seen.sort()
    return seen


def _gcd(a, b):
    a, b = abs(a), abs(b)
    while b:
        a, b = b, a % b
    return a or 1


def _divisors(n):
    n = abs(int(n))
    if n == 0:
        return [1]
    out = set()
    i = 1
    while i * i <= n:
        if n % i == 0:
            out.add(i)
            out.add(n // i)
        i += 1
    return sorted(out)


def roots_of(rat_like, name=None):
    """求一个关于 name 的多项式的全部根：先有理根，再二次/高次近似。"""
    r = as_rat(rat_like)
    p = r.n
    if name is None:
        syms = sorted(p.symbols())
        if len(syms) != 1:
            raise SymError("要解的参数应只有一个，现在检测到 {}。".format("、".join(syms) or "0"))
        name = syms[0]
    coeffs = [c.constant() if c.is_const() else None for c in p.coeffs_of(name)]
    if any(v is None for v in coeffs):
        raise SymError("行列式里除了 {} 还有别的参数，请先把其他参数代成数字。".format(name))
    while len(coeffs) > 1 and coeffs[-1] == 0:
        coeffs.pop()
    exact = _rational_roots(coeffs) if len(coeffs) > 1 else []
    rest = list(coeffs)
    for root in exact:
        while len(rest) > 1 and _eval_coeffs(rest, root) == 0:
            rest = _deflate(rest, root)
    while len(rest) > 1 and rest[-1] == 0:
        rest.pop()
    approx = []
    if len(rest) > 1:
        # 剩余部分：二次用求根公式，三次以上用 numpy 给近似
        if len(rest) == 3:
            a, b, c = rest[2], rest[1], rest[0]
            disc = b * b - 4 * a * c
            if disc >= 0:
                sq = _sqrt_fraction(disc)
                if sq is not None:
                    r1 = (-b + sq) / (2 * a)
                    r2 = (-b - sq) / (2 * a)
                    for v in (r1, r2):
                        if v not in exact:
                            exact.append(v)
                else:
                    sd = float(disc) ** 0.5
                    approx.extend([(-b + sd) / (2 * a), (-b - sd) / (2 * a)])
            else:
                approx.extend([complex((-b) / (2 * a), (float(-disc) ** 0.5) / (2 * a)),
                               complex((-b) / (2 * a), -(float(-disc) ** 0.5) / (2 * a))])
        else:
            roots = np.roots([float(v) for v in reversed(rest)])
            approx.extend(list(roots))
    exact.sort()
    return {"name": name, "values": exact, "approx": approx, "degree": len(coeffs) - 1}


def _sqrt_fraction(v):
    v = Fraction(v)
    if v < 0:
        return None
    n = int(v.numerator) ** 0.5
    if int(v.numerator) != int(round(n)) ** 2:
        return None
    d = int(v.denominator) ** 0.5
    if int(v.denominator) != int(round(d)) ** 2:
        return None
    return Fraction(int(round(n)), int(round(d)))


def factored_text(info):
    """把 singular_info 里的因式分解写成字符串。"""
    if not info.get("factored"):
        return None
    const, factors = info["factored"]
    name = info["params"][0]
    if not factors:
        return None
    parts = []
    if const != 1:
        if const.denominator == 1:
            parts.append(str(const.numerator))
        else:
            parts.append("({}/{})".format(const.numerator, const.denominator))
    for root, mult in factors:
        body = "({} − {})".format(name, _coef_text(root)) if root >= 0 else "({} + {})".format(name, _coef_text(-root))
        parts.append(body if mult == 1 else body + "".join(SUPER[d] for d in str(mult)))
    return "".join(parts).replace("-", "−")
