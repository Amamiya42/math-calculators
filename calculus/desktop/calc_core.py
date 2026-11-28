# -*- coding: utf-8 -*-
"""微积分计算器符号内核（纯标准库实现）。

对外 API 与 SPEC.md 完全一致：
    parse, latex, pretty, simplify, expand, factor, derivative,
    integrate, definite, limit, taylor, evaluate, sample,
    roots_numeric, latex_of_value

安全约定：本模块不使用 eval()/exec()，用户输入一律先经过自写的
词法分析与递归下降语法分析。所有面向用户的错误信息均为简体中文。
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from fractions import Fraction
from math import gcd

__all__ = [
    "CalcError",
    "Expr",
    "parse",
    "latex",
    "pretty",
    "simplify",
    "expand",
    "factor",
    "derivative",
    "integrate",
    "definite",
    "limit",
    "taylor",
    "evaluate",
    "sample",
    "roots_numeric",
    "latex_of_value",
]


class CalcError(Exception):
    """面向用户的错误，消息一律为简体中文。"""


# ===========================================================================
# 表达式树
# ===========================================================================


@dataclass(frozen=True)
class Expr:
    """所有表达式的基类，不可变值对象。"""


@dataclass(frozen=True)
class Num(Expr):
    """精确有理数。"""

    val: Fraction


@dataclass(frozen=True)
class Var(Expr):
    name: str


@dataclass(frozen=True)
class Const(Expr):
    """数学常数：pi、e、inf。"""

    name: str


@dataclass(frozen=True)
class Add(Expr):
    terms: tuple


@dataclass(frozen=True)
class Mul(Expr):
    factors: tuple


@dataclass(frozen=True)
class Pow(Expr):
    base: Expr
    exp: Expr


@dataclass(frozen=True)
class Func(Expr):
    name: str
    arg: Expr


@dataclass(frozen=True)
class AbsE(Expr):
    arg: Expr


ZERO = Num(Fraction(0))
ONE = Num(Fraction(1))
NEG_ONE = Num(Fraction(-1))
PI = Const("pi")
E = Const("e")
INF = Const("inf")


def num(v) -> Num:
    """把 int / Fraction / float / 十进制字符串转成 Num。"""
    if isinstance(v, Num):
        return v
    if isinstance(v, Fraction):
        return Num(v)
    if isinstance(v, int):
        return Num(Fraction(v))
    if isinstance(v, float):
        return Num(Fraction(v).limit_denominator(10 ** 12))
    if isinstance(v, str):
        return Num(Fraction(v))
    raise TypeError("无法转换为有理数")


def is_num(e) -> bool:
    return isinstance(e, Num)


def is_zero(e) -> bool:
    return isinstance(e, Num) and e.val == 0


def is_one(e) -> bool:
    return isinstance(e, Num) and e.val == 1


def _split_coeff(t):
    """把一个项拆成 (有理系数, 其余部分)。"""
    if isinstance(t, Num):
        return t.val, ONE
    if isinstance(t, Mul) and t.factors and isinstance(t.factors[0], Num):
        c = t.factors[0].val
        rest = t.factors[1:]
        if not rest:
            return c, ONE
        if len(rest) == 1:
            return c, rest[0]
        return c, Mul(rest)
    return Fraction(1), t


# ---------------------------------------------------------------------------
# 构造器（带化简）
# ---------------------------------------------------------------------------


def _decompose_factors(t):
    """把一项拆成 {底: 指数} 的字典，用于提取公因式。"""
    fs = list(t.factors) if isinstance(t, Mul) else [t]
    out = {}
    for f in fs:
        if isinstance(f, Num):
            continue
        if isinstance(f, Pow):
            b, ex = f.base, f.exp
        else:
            b, ex = f, ONE
        if b in out:
            out[b] = add(out[b], ex)
        else:
            out[b] = ex
    return out


def _pullable(base) -> bool:
    """该底能否从和式中提取为公因式（纯单项式不提取，保持多项式外观）。"""
    if isinstance(base, (Var, Num)):
        return False
    if isinstance(base, Pow):
        return False
    return True


def _reduce_item(t, common: dict):
    fs = list(t.factors) if isinstance(t, Mul) else [t]
    out = []
    for f in fs:
        if isinstance(f, Num):
            out.append(f)
            continue
        if isinstance(f, Pow):
            b, ex = f.base, f.exp
        else:
            b, ex = f, ONE
        if b in common:
            ne = add(ex, mul(NEG_ONE, common[b]))
            if not is_zero(ne):
                out.append(pw(b, ne))
        else:
            out.append(f)
    if not out:
        return ONE
    return mul(*out)


def _extract_common(items):
    """若所有项共享一个“非单项式”公因式，则提取出来。"""
    decs = [_decompose_factors(t) for t in items]
    common = {}
    for base, ex0 in decs[0].items():
        if not _pullable(base):
            continue
        exps = []
        ok = True
        for d in decs[1:]:
            if base not in d:
                ok = False
                break
            exps.append(d[base])
        if not ok:
            continue
        exps = [ex0] + exps
        if all(isinstance(x, Num) for x in exps):
            m = min(x.val for x in exps)
            if m == 0:
                continue
            common[base] = Num(m)
        elif all(x == exps[0] for x in exps):
            common[base] = exps[0]
    if not common:
        return None
    reduced = [_reduce_item(t, common) for t in items]
    factor = mul(*[pw(b, ex) for b, ex in sorted(common.items(), key=lambda kv: _key(kv[0]))])
    return factor, reduced


def _degree(e) -> Fraction:
    if isinstance(e, Var):
        return Fraction(1)
    if isinstance(e, (Num, Const)):
        return Fraction(0)
    if isinstance(e, Pow):
        if isinstance(e.exp, Num):
            return _degree(e.base) * e.exp.val
        return Fraction(0)
    if isinstance(e, Mul):
        s = Fraction(0)
        for f in e.factors:
            s += _degree(f)
        return s
    return Fraction(0)


def _key(e):
    """稳定的结构排序键（元组首元素为整数，保证可比较）。"""
    if isinstance(e, Num):
        return (0, str(e.val))
    if isinstance(e, Const):
        return (1, e.name)
    if isinstance(e, Var):
        return (2, e.name)
    if isinstance(e, Pow):
        return (3, _key(e.base), _key(e.exp))
    if isinstance(e, Func):
        return (4, e.name, _key(e.arg))
    if isinstance(e, AbsE):
        return (5, _key(e.arg))
    if isinstance(e, Mul):
        return (6, tuple(_key(f) for f in e.factors))
    return (7, tuple(_key(t) for t in e.terms))


def _add_sort_key(t):
    return (-_degree(t), _key(t))


def add(*args) -> Expr:
    flat = []
    for a in args:
        if not isinstance(a, Expr):
            a = num(a)
        if isinstance(a, Add):
            flat.extend(a.terms)
        elif is_zero(a):
            continue
        else:
            flat.append(a)
    if not flat:
        return ZERO
    const = Fraction(0)
    groups = {}
    order = []
    for t in flat:
        if isinstance(t, Num):
            const += t.val
            continue
        c, rest = _split_coeff(t)
        if isinstance(rest, Num):
            const += c * rest.val
            continue
        if is_one(rest):
            const += c
            continue
        if rest in groups:
            groups[rest] += c
        else:
            groups[rest] = c
            order.append(rest)
    items = []
    for rest in order:
        c = groups[rest]
        if c == 0:
            continue
        items.append(rest if c == 1 else mul(Num(c), rest))
    if const != 0:
        items.append(Num(const))
    if not items:
        return ZERO
    if len(items) == 1:
        return items[0]
    if const == 0:
        ex = _extract_common(items)
        if ex is not None:
            factor, reduced = ex
            return mul(factor, add(*reduced))
    items.sort(key=_add_sort_key)
    return Add(tuple(items))


def _num_pow(base: Fraction, ex: Fraction):
    """尝试把有理数的有理次幂算成精确有理数，做不到返回 None。"""
    if ex.denominator == 1:
        n = int(ex)
        if n >= 0:
            return base ** n
        if base == 0:
            return None
        return Fraction(1, 1) / (base ** (-n))
    if base == 0:
        return Fraction(0) if ex.numerator > 0 else None
    sign = 1
    b = base
    if b < 0:
        if ex.denominator % 2 == 0:
            return None
        if ex.numerator % 2 == 1:
            sign = -1
        b = -b
    root = _root_exact(b, ex.denominator)
    if root is None:
        return None
    n = abs(ex.numerator)
    res = root ** n
    if ex.numerator < 0:
        if res == 0:
            return None
        res = Fraction(1, 1) / res
    return sign * res


def _iroot(n: int, k: int) -> int:
    if n < 0:
        return -1
    if n in (0, 1):
        return n
    x = int(round(n ** (1.0 / k)))
    if x < 1:
        x = 1
    while x ** k > n:
        x -= 1
    while (x + 1) ** k <= n:
        x += 1
    return x


def _root_exact(f: Fraction, k: int):
    p = _iroot(f.numerator, k)
    q = _iroot(f.denominator, k)
    if p ** k == f.numerator and q ** k == f.denominator:
        return Fraction(p, q)
    return None


def pw(base, ex) -> Expr:
    if not isinstance(base, Expr):
        base = num(base)
    if not isinstance(ex, Expr):
        ex = num(ex)
    if isinstance(ex, Num):
        if ex.val == 0:
            return ONE
        if ex.val == 1:
            return base
    if isinstance(base, Num):
        if base.val == 0:
            if isinstance(ex, Num):
                if ex.val > 0:
                    return ZERO
                if ex.val == 0:
                    return ONE
                return Pow(base, ex)  # 0 的负数次幂：保留，求值时报错
            return Pow(base, ex)
        if base.val == 1:
            return ONE
        if isinstance(ex, Num):
            r = _num_pow(base.val, ex.val)
            if r is not None:
                return Num(r)
        return Pow(base, ex)
    if isinstance(ex, Num) and ex.val.denominator == 1:
        n = int(ex.val)
        if isinstance(base, Pow) and isinstance(base.exp, Num):
            return pw(base.base, mul(base.exp, ex))
        if isinstance(base, Mul) and n != 1:
            return mul(*[pw(f, ex) for f in base.factors])
    return Pow(base, ex)


def mul(*args) -> Expr:
    coef = Fraction(1)
    powers = {}
    order = []

    def take(f):
        nonlocal coef
        if not isinstance(f, Expr):
            f = num(f)
        if isinstance(f, Num):
            coef *= f.val
            return
        if isinstance(f, Mul):
            for g in f.factors:
                take(g)
            return
        if isinstance(f, Pow):
            b, ex = f.base, f.exp
        else:
            b, ex = f, ONE
        if b in powers:
            powers[b] = add(powers[b], ex)
        else:
            powers[b] = ex
            order.append(b)

    for a in args:
        take(a)
    if coef == 0:
        return ZERO
    items = []
    for b in order:
        p = pw(b, powers[b])
        if isinstance(p, Num):
            coef *= p.val
        elif not is_one(p):
            items.append(p)
    if coef == 0:
        return ZERO
    if coef != 1 or not items:
        items.insert(0, Num(coef))
    if len(items) == 1:
        return items[0]
    head = items[0] if isinstance(items[0], Num) else None
    rest = items[1:] if head is not None else items
    rest.sort(key=_key)
    return Mul(tuple(([head] if head is not None else []) + rest))


def abs_(a) -> Expr:
    if isinstance(a, Num):
        return Num(abs(a.val))
    if is_zero(a):
        return ZERO
    if isinstance(a, Const) and a.name in ("e", "pi", "inf"):
        return a
    return AbsE(a)


# --- 三角函数精确值表（以 π 的倍数为参数）---------------------------------

_SQ2_2 = None
_SQ3_2 = None
_TRIG_TABLE = None


def _init_trig_table():
    global _SQ2_2, _SQ3_2, _TRIG_TABLE
    _SQ2_2 = mul(Num(Fraction(1, 2)), pw(Num(Fraction(2)), Num(Fraction(1, 2))))
    _SQ3_2 = mul(Num(Fraction(1, 2)), pw(Num(Fraction(3)), Num(Fraction(1, 2))))
    _TRIG_TABLE = [
        (0.0, ZERO),
        (0.5, Num(Fraction(1, 2))),
        (-0.5, Num(Fraction(-1, 2))),
        (1.0, ONE),
        (-1.0, NEG_ONE),
        (math.sqrt(2) / 2, _SQ2_2),
        (-math.sqrt(2) / 2, mul(NEG_ONE, _SQ2_2)),
        (math.sqrt(3) / 2, _SQ3_2),
        (-math.sqrt(3) / 2, mul(NEG_ONE, _SQ3_2)),
    ]


def _pi_multiple(arg):
    """若 arg 恰好是 k·π（k 为有理数），返回 k，否则 None。"""
    if arg == PI:
        return Fraction(1)
    if isinstance(arg, Mul):
        k = Fraction(1)
        found = False
        for f in arg.factors:
            if f == PI:
                found = True
            elif isinstance(f, Num):
                k *= f.val
            else:
                return None
        return k if found else None
    if isinstance(arg, Pow) and arg.base == PI and isinstance(arg.exp, Num):
        return None
    return None


def _snap_trig(val: float):
    for ref, expr in _TRIG_TABLE:
        if abs(val - ref) < 1e-12:
            return expr
    return None


def func(name: str, arg) -> Expr:
    if not isinstance(arg, Expr):
        arg = num(arg)
    name = _NORMALIZE_FUNC.get(name, name)
    if name == "abs":
        return abs_(arg)
    if name == "exp":
        return pw(E, arg)
    if name == "sqrt":
        return pw(arg, Num(Fraction(1, 2)))
    if name in ("sin", "cos", "tan") and isinstance(arg, Num) and arg.val == 0:
        return {"sin": ZERO, "cos": ONE, "tan": ZERO}[name]
    if name == "ln":
        if isinstance(arg, Num):
            if arg.val == 1:
                return ZERO
            if arg.val <= 0:
                return Func(name, arg)
        if arg == E:
            return ONE
    if name == "log":
        if isinstance(arg, Num):
            if arg.val == 1:
                return ZERO
            if arg.val == 10:
                return ONE
    k = _pi_multiple(arg)
    if k is not None and name in ("sin", "cos", "tan"):
        kk = k % 2 if k.denominator == 1 else k % 2
        if name == "sin":
            out = _snap_trig(math.sin(float(kk) * math.pi))
            if out is not None:
                return out
        elif name == "cos":
            out = _snap_trig(math.cos(float(kk) * math.pi))
            if out is not None:
                return out
        else:
            if kk.denominator == 1:
                return ZERO
    if name == "asin" and isinstance(arg, Num):
        if arg.val == Fraction(1, 2):
            return mul(Num(Fraction(1, 6)), PI)
        if arg.val == 1:
            return mul(Num(Fraction(1, 2)), PI)
        if arg.val == Fraction(-1, 2):
            return mul(Num(Fraction(-1, 6)), PI)
        if arg.val == -1:
            return mul(Num(Fraction(-1, 2)), PI)
        if arg.val == 0:
            return ZERO
    if name == "atan" and isinstance(arg, Num):
        if arg.val == 1:
            return mul(Num(Fraction(1, 4)), PI)
        if arg.val == -1:
            return mul(Num(Fraction(-1, 4)), PI)
        if arg.val == 0:
            return ZERO
    if name == "acos" and isinstance(arg, Num):
        if arg.val == 0:
            return mul(Num(Fraction(1, 2)), PI)
    return Func(name, arg)


_NORMALIZE_FUNC = {"arcsin": "asin", "arccos": "acos", "arctan": "atan", "lg": "log"}


# ===========================================================================
# 词法分析
# ===========================================================================

_FUNC_NAMES = {
    "sin": "sin",
    "cos": "cos",
    "tan": "tan",
    "sec": "sec",
    "csc": "csc",
    "cot": "cot",
    "asin": "asin",
    "acos": "acos",
    "atan": "atan",
    "arcsin": "asin",
    "arccos": "acos",
    "arctan": "atan",
    "sinh": "sinh",
    "cosh": "cosh",
    "tanh": "tanh",
    "sech": "sech",
    "csch": "csch",
    "ln": "ln",
    "log": "log",
    "lg": "log",
    "exp": "exp",
}

_PLAIN_NAMES = sorted(
    list(_FUNC_NAMES.keys())
    + ["sqrt", "infty", "infinity", "inf", "pi", "e", "abs", "sign"],
    key=len,
    reverse=True,
)

_UNICODE_MAP = {
    "\u2212": "-",  # −
    "\u2013": "-",
    "\u2014": "-",
    "\u00d7": "*",  # ×
    "\u00b7": "*",  # ·
    "\u22c5": "*",
    "\u00f7": "/",  # ÷
    "\uff0b": "+",
    "\uff0d": "-",
    "\uff08": "(",
    "\uff09": ")",
    "\uff0c": ",",
    "\u3002": ".",
}

_SUP_CHARS = {
    "0": "⁰", "1": "¹", "2": "²", "3": "³", "4": "⁴",
    "5": "⁵", "6": "⁶", "7": "⁷", "8": "⁸", "9": "⁹",
    "+": "⁺", "-": "⁻", "(": "⁽", ")": "⁾",
    "a": "ᵃ", "b": "ᵇ", "c": "ᶜ", "d": "ᵈ", "e": "ᵉ", "f": "ᶠ",
    "g": "ᵍ", "h": "ʰ", "i": "ⁱ", "j": "ʲ", "k": "ᵏ", "l": "ˡ",
    "m": "ᵐ", "n": "ⁿ", "o": "ᵒ", "p": "ᵖ", "r": "ʳ", "s": "ˢ",
    "t": "ᵗ", "u": "ᵘ", "v": "ᵛ", "w": "ʷ", "x": "ˣ", "y": "ʸ",
    "z": "ᶻ", "/": "ᐟ",
}

_SUP_DIGITS = "⁰¹²³⁴⁵⁶⁷⁸⁹⁻"


def _cmd_token(word):
    if word in ("frac", "dfrac", "tfrac"):
        return ("frac", None)
    if word == "sqrt":
        return ("sqrt", None)
    if word in ("left", "right", "bigl", "bigr", "Bigl", "Bigr", "big", "Big"):
        return ("skip", None)
    if word in ("cdot", "times", "ast"):
        return ("op", "*")
    if word == "div":
        return ("op", "/")
    if word == "pi":
        return ("const", "pi")
    if word in ("infty", "inf", "infinity"):
        return ("inf", None)
    if word in ("quad", "qquad"):
        return ("skip", None)
    if word == "abs":
        return ("func", "abs")
    if word in _FUNC_NAMES:
        return ("func", _FUNC_NAMES[word])
    if word in ("mathrm", "text", "operatorname"):
        return ("skipgroup", None)
    return None


def _lex(text: str):
    toks = []
    i = 0
    n = len(text)
    while i < n:
        c = text[i]
        if c == "\u03c0":
            toks.append(("const", "pi"))
            i += 1
            continue
        if c == "\u221a":
            toks.append(("sqrt", None))
            i += 1
            continue
        if c in _UNICODE_MAP:
            text = text[:i] + _UNICODE_MAP[c] + text[i + 1:]
            n = len(text)
            continue
        if c in " \t\r\n":
            i += 1
            continue
        if c == "\\":
            i += 1
            if i >= n:
                raise CalcError("表达式不能以反斜杠结尾")
            if text[i].isalpha():
                j = i
                while j < n and text[j].isalpha():
                    j += 1
                word = text[i:j]
                i = j
                tok = _cmd_token(word)
                if tok is None:
                    raise CalcError("不认识的函数 \\" + word)
                if tok[0] == "skipgroup":
                    if i < n and text[i] == "{":
                        depth = 0
                        while i < n:
                            if text[i] == "{":
                                depth += 1
                            elif text[i] == "}":
                                depth -= 1
                                if depth == 0:
                                    i += 1
                                    break
                            i += 1
                    continue
                if tok[0] == "skip":
                    continue
                toks.append(tok)
                continue
            ch = text[i]
            i += 1
            if ch == "{":
                toks.append(("lbrace", None))
            elif ch == "}":
                toks.append(("rbrace", None))
            elif ch == "|":
                toks.append(("bar", None))
            elif ch in ",;:! ":
                continue
            elif ch == "%":
                continue
            else:
                raise CalcError("不认识的命令 \\" + ch)
            continue
        if c.isdigit() or (c == "." and i + 1 < n and text[i + 1].isdigit()):
            j = i
            while j < n and (text[j].isdigit() or text[j] == "."):
                j += 1
            s = text[i:j]
            if s.count(".") > 1:
                raise CalcError("数字写法有误：" + s)
            if s.startswith("."):
                s = "0" + s
            if s.endswith("."):
                s = s + "0"
            try:
                v = Fraction(s)
            except (ValueError, ZeroDivisionError):
                raise CalcError("数字写法有误：" + s)
            toks.append(("num", v))
            i = j
            continue
        if c in _SUP_DIGITS:
            j = i
            buf = ""
            while j < n and text[j] in _SUP_DIGITS:
                buf += "⁻" if text[j] == "⁻" else "0123456789"[_SUP_DIGITS.index(text[j])]
                j += 1
            neg = buf.startswith("⁻")
            digits = buf[1:] if neg else buf
            if not digits.isdigit():
                raise CalcError("上标写法有误")
            toks.append(("sup", -int(digits) if neg else int(digits)))
            i = j
            continue
        if c.isalpha():
            matched = None
            for name in _PLAIN_NAMES:
                if text.startswith(name, i):
                    matched = name
                    break
            if matched is None:
                toks.append(("name", c))
                i += 1
                continue
            i += len(matched)
            if matched in _FUNC_NAMES:
                toks.append(("func", _FUNC_NAMES[matched]))
            elif matched == "sqrt":
                toks.append(("sqrt", None))
            elif matched == "pi":
                toks.append(("const", "pi"))
            elif matched == "e":
                toks.append(("const", "e"))
            elif matched in ("infty", "infinity", "inf"):
                toks.append(("inf", None))
            elif matched == "abs":
                toks.append(("func", "abs"))
            elif matched == "sign":
                toks.append(("func", "sign"))
            else:
                toks.append(("name", matched))
            continue
        if c in "+-*/^":
            toks.append(("op", c))
            i += 1
            continue
        if c == "(":
            toks.append(("lparen", None))
            i += 1
            continue
        if c == ")":
            toks.append(("rparen", None))
            i += 1
            continue
        if c == "[":
            toks.append(("lbrack", None))
            i += 1
            continue
        if c == "]":
            toks.append(("rbrack", None))
            i += 1
            continue
        if c == "{":
            toks.append(("lbrace", None))
            i += 1
            continue
        if c == "}":
            toks.append(("rbrace", None))
            i += 1
            continue
        if c == "|":
            toks.append(("bar", None))
            i += 1
            continue
        if c == "!":
            toks.append(("op", "!"))
            i += 1
            continue
        if c in ",;":
            toks.append(("op", ","))
            i += 1
            continue
        raise CalcError("看不懂的符号：" + c)
    return toks


# ===========================================================================
# 语法分析（递归下降）
# ===========================================================================


class _Parser:
    def __init__(self, toks, var):
        self.toks = toks
        self.i = 0
        self.var = var
        self.bar_depth = 0

    def _peek(self, k=0):
        j = self.i + k
        if j < len(self.toks):
            return self.toks[j]
        return ("eof", None)

    def _advance(self):
        t = self._peek()
        self.i += 1
        return t

    def _expect(self, kind, msg):
        t = self._peek()
        if t[0] != kind:
            raise CalcError(msg)
        self.i += 1
        return t

    def run(self):
        if self._peek()[0] == "eof":
            raise CalcError("表达式为空")
        e = self.parse_add()
        if self._peek()[0] != "eof":
            raise CalcError("表达式末尾有多余的符号")
        return e

    def _starts_primary(self):
        k = self._peek()[0]
        if k == "bar":
            return self.bar_depth == 0
        return k in (
            "num", "name", "const", "func", "lparen", "lbrace", "sqrt", "frac", "inf",
        )

    def parse_add(self):
        terms = [self.parse_mul()]
        while True:
            t = self._peek()
            if t == ("op", "+"):
                self._advance()
                terms.append(self.parse_mul())
            elif t == ("op", "-"):
                self._advance()
                terms.append(mul(NEG_ONE, self.parse_mul()))
            else:
                break
        return add(*terms)

    def parse_mul(self):
        factors = [self.parse_unary()]
        while True:
            t = self._peek()
            if t[0] == "op" and t[1] == "*":
                self._advance()
                factors.append(self.parse_unary())
            elif t[0] == "op" and t[1] == "/":
                self._advance()
                factors.append(pw(self.parse_unary(), NEG_ONE))
            elif self._starts_primary():
                factors.append(self.parse_unary())
            else:
                break
        return mul(*factors)

    def parse_unary(self):
        t = self._peek()
        if t == ("op", "-"):
            self._advance()
            return mul(NEG_ONE, self.parse_unary())
        if t == ("op", "+"):
            self._advance()
            return self.parse_unary()
        return self.parse_power()

    def parse_power(self):
        base = self.parse_postfix()
        if self._peek() == ("op", "^"):
            self._advance()
            ex = self.parse_exp()
            return pw(base, ex)
        return base

    def parse_exp(self):
        t = self._peek()
        if t == ("op", "-"):
            self._advance()
            return mul(NEG_ONE, self.parse_exp())
        if t == ("op", "+"):
            self._advance()
            return self.parse_exp()
        return self.parse_power()

    def parse_postfix(self):
        e = self.parse_atom()
        while True:
            t = self._peek()
            if t[0] == "sup":
                self._advance()
                e = pw(e, Num(Fraction(t[1])))
            elif t == ("op", "!"):
                self._advance()
                if isinstance(e, Num) and e.val.denominator == 1 and 0 <= e.val <= 200:
                    e = Num(Fraction(math.factorial(int(e.val))))
                else:
                    raise CalcError("阶乘只支持非负整数")
            else:
                break
        return e

    def parse_group(self, lk, rk):
        self._advance()
        e = self.parse_add()
        self._expect(rk, "没有写完的括号")
        return e

    def _arg(self):
        t = self._peek()[0]
        if t == "lparen":
            return self.parse_group("lparen", "rparen")
        if t == "lbrace":
            return self.parse_group("lbrace", "rbrace")
        return self.parse_atom()

    def parse_atom(self):
        t = self._advance()
        kind, val = t
        if kind == "num":
            return Num(val)
        if kind == "name":
            return Var(val)
        if kind == "const":
            return PI if val == "pi" else E
        if kind == "inf":
            return INF
        if kind == "lparen":
            e = self.parse_add()
            self._expect("rparen", "没有写完的括号")
            return e
        if kind == "lbrace":
            e = self.parse_add()
            self._expect("rbrace", "没有写完的括号")
            return e
        if kind == "bar":
            self.bar_depth += 1
            try:
                e = self.parse_add()
            finally:
                self.bar_depth -= 1
            if self._peek()[0] != "bar":
                raise CalcError("绝对值缺少右边的 |")
            self._advance()
            return abs_(e)
        if kind == "frac":
            a = self._arg()
            b = self._arg()
            return mul(a, pw(b, NEG_ONE))
        if kind == "sqrt":
            idx = None
            if self._peek()[0] == "lbrack":
                self._advance()
                idx = self.parse_add()
                self._expect("rbrack", "没有写完的根指数")
            arg = self._arg()
            if idx is None:
                return pw(arg, Num(Fraction(1, 2)))
            if isinstance(idx, Num) and idx.val.denominator == 1 and idx.val > 0:
                return pw(arg, Num(Fraction(1, int(idx.val))))
            return pw(arg, pw(idx, NEG_ONE))
        if kind == "func":
            exp = None
            if self._peek() == ("op", "^"):
                self._advance()
                exp = self.parse_exp()
            arg = self.parse_func_arg()
            f = func(val, arg)
            return pw(f, exp) if exp is not None else f
        raise CalcError("表达式不完整")

    def parse_func_arg(self):
        t = self._peek()[0]
        if t == "lparen":
            return self.parse_group("lparen", "rparen")
        if t == "lbrace":
            return self.parse_group("lbrace", "rbrace")
        arg = self.parse_unary()
        while self._peek()[0] in ("num", "name"):
            arg = mul(arg, self.parse_unary())
        return arg


def parse(text: str, var: str = "x") -> Expr:
    if not isinstance(text, str):
        raise CalcError("表达式必须是文本")
    s = text.strip()
    if not s:
        raise CalcError("表达式为空")
    toks = _lex(s)
    if not toks:
        raise CalcError("表达式为空")
    return _Parser(toks, var).run()


# ===========================================================================
# 代入 / 判断
# ===========================================================================


def _subst(e, name, rep):
    if isinstance(e, Var):
        return rep if e.name == name else e
    if isinstance(e, (Num, Const)):
        return e
    if isinstance(e, Add):
        return add(*[_subst(t, name, rep) for t in e.terms])
    if isinstance(e, Mul):
        return mul(*[_subst(f, name, rep) for f in e.factors])
    if isinstance(e, Pow):
        return pw(_subst(e.base, name, rep), _subst(e.exp, name, rep))
    if isinstance(e, Func):
        return func(e.name, _subst(e.arg, name, rep))
    if isinstance(e, AbsE):
        return abs_(_subst(e.arg, name, rep))
    return e


def subst_var(e, var, rep):
    return _subst(e, var, rep)


def _subst_expr(e, target, rep):
    if e == target:
        return rep
    if isinstance(e, (Num, Var, Const)):
        return e
    if isinstance(e, Add):
        return add(*[_subst_expr(t, target, rep) for t in e.terms])
    if isinstance(e, Mul):
        return mul(*[_subst_expr(f, target, rep) for f in e.factors])
    if isinstance(e, Pow):
        return pw(_subst_expr(e.base, target, rep), _subst_expr(e.exp, target, rep))
    if isinstance(e, Func):
        return func(e.name, _subst_expr(e.arg, target, rep))
    if isinstance(e, AbsE):
        return abs_(_subst_expr(e.arg, target, rep))
    return e


def _contains_var(e, name) -> bool:
    if isinstance(e, Var):
        return e.name == name
    if isinstance(e, (Num, Const)):
        return False
    if isinstance(e, Add):
        return any(_contains_var(t, name) for t in e.terms)
    if isinstance(e, Mul):
        return any(_contains_var(f, name) for f in e.factors)
    if isinstance(e, Pow):
        return _contains_var(e.base, name) or _contains_var(e.exp, name)
    if isinstance(e, Func):
        return _contains_var(e.arg, name)
    if isinstance(e, AbsE):
        return _contains_var(e.arg, name)
    return False


def _var_names(e):
    if isinstance(e, Var):
        return {e.name}
    if isinstance(e, (Num, Const)):
        return set()
    if isinstance(e, Add):
        s = set()
        for t in e.terms:
            s |= _var_names(t)
        return s
    if isinstance(e, Mul):
        s = set()
        for f in e.factors:
            s |= _var_names(f)
        return s
    if isinstance(e, Pow):
        return _var_names(e.base) | _var_names(e.exp)
    if isinstance(e, Func):
        return _var_names(e.arg)
    if isinstance(e, AbsE):
        return _var_names(e.arg)
    return set()


def _node_count(e) -> int:
    if isinstance(e, (Num, Var, Const)):
        return 1
    if isinstance(e, Add):
        return 1 + sum(_node_count(t) for t in e.terms)
    if isinstance(e, Mul):
        return 1 + sum(_node_count(f) for f in e.factors)
    if isinstance(e, Pow):
        return 1 + _node_count(e.base) + _node_count(e.exp)
    if isinstance(e, Func):
        return 1 + _node_count(e.arg)
    if isinstance(e, AbsE):
        return 1 + _node_count(e.arg)
    return 1


# ===========================================================================
# 数值求值
# ===========================================================================


def _ev(e, values: dict) -> float:
    if isinstance(e, Num):
        return float(e.val)
    if isinstance(e, Var):
        if e.name in values:
            return float(values[e.name])
        raise CalcError("没有给出变量 " + e.name + " 的值")
    if isinstance(e, Const):
        if e.name == "pi":
            return math.pi
        if e.name == "e":
            return math.e
        if e.name == "inf":
            return math.inf
        raise CalcError("未知常数 " + e.name)
    if isinstance(e, Add):
        return math.fsum(_ev(t, values) for t in e.terms)
    if isinstance(e, Mul):
        r = 1.0
        for f in e.factors:
            r *= _ev(f, values)
        return r
    if isinstance(e, Pow):
        b = _ev(e.base, values)
        ex = _ev(e.exp, values)
        if b < 0 and not float(ex).is_integer():
            raise CalcError("负数开偶次方在实数范围内无定义")
        try:
            return b ** ex
        except (OverflowError, ZeroDivisionError):
            raise CalcError("幂运算定义域错误")
    if isinstance(e, Func):
        x = _ev(e.arg, values)
        name = e.name
        try:
            if name == "sin":
                return math.sin(x)
            if name == "cos":
                return math.cos(x)
            if name == "tan":
                return math.tan(x)
            if name == "sec":
                return 1.0 / math.cos(x)
            if name == "csc":
                return 1.0 / math.sin(x)
            if name == "cot":
                return 1.0 / math.tan(x)
            if name == "asin":
                return math.asin(x)
            if name == "acos":
                return math.acos(x)
            if name == "atan":
                return math.atan(x)
            if name == "sinh":
                return math.sinh(x)
            if name == "cosh":
                return math.cosh(x)
            if name == "tanh":
                return math.tanh(x)
            if name == "sech":
                return 1.0 / math.cosh(x)
            if name == "csch":
                return 1.0 / math.sinh(x)
            if name == "ln":
                if x <= 0:
                    raise CalcError("ln 的定义域是正数")
                return math.log(x)
            if name == "log":
                if x <= 0:
                    raise CalcError("log 的定义域是正数")
                return math.log10(x)
            if name == "sign":
                return 0.0 if x == 0 else (1.0 if x > 0 else -1.0)
        except (ValueError, ZeroDivisionError, OverflowError):
            raise CalcError("函数在定义域外取值")
        raise CalcError("未知函数 " + name)
    if isinstance(e, AbsE):
        return abs(_ev(e.arg, values))
    raise CalcError("无法求值的表达式")


def evaluate(e: Expr, values: dict) -> float:
    return _ev(e, values)


def exact_at(e: Expr, values: dict):
    """把变量按精确值代入并化简，返回常数表达式（含 π、e、√、sin(1/2) 这类）。

    代不进去（还剩变量）或化不出来时返回 None。不经过浮点，所以 cos(π/6) 得到 √3/2。
    """
    s = e
    for name, v in values.items():
        if isinstance(v, Expr):
            rep = v
        elif isinstance(v, Fraction):
            rep = Num(v)
        elif isinstance(v, int):
            rep = Num(Fraction(v))
        elif isinstance(v, float):
            rep = Num(Fraction(v).limit_denominator(10 ** 12))
        else:
            rep = num(v)
        s = subst_var(s, name, rep)
    try:
        s = simplify(s)
    except Exception:
        return None
    if _var_names(s):
        return None
    return s


def evaluate_exact(e: Expr, values: dict):
    """exact_at 的有理数版本：能化成 Fraction 就返回 Fraction，否则 None。"""
    s = exact_at(e, values)
    if s is not None and is_num(s):
        return s.val
    return None


def _try_float(e):
    """对不含变量的表达式求浮点值，失败返回 None。"""
    try:
        y = _ev(e, {})
    except Exception:
        return None
    if y is None or math.isnan(y):
        return None
    return y


def _eval_point(e, var, pt):
    x = _try_float(pt)
    if x is None:
        return None
    try:
        y = _ev(e, {var: x})
    except Exception:
        return None
    if y is None or math.isnan(y) or math.isinf(y):
        return None
    return y


def _eval_allow_inf(e, var, pt):
    x = _try_float(pt)
    if x is None:
        return None
    try:
        y = _ev(e, {var: x})
    except Exception:
        return None
    if y is None or math.isnan(y):
        return None
    return y


# ===========================================================================
# 化简 / 展开 / 因式分解
# ===========================================================================


def _has_neg_power(e) -> bool:
    if isinstance(e, Pow) and isinstance(e.exp, Num) and e.exp.val < 0:
        return True
    if isinstance(e, (Num, Var, Const)):
        return False
    if isinstance(e, Add):
        return any(_has_neg_power(t) for t in e.terms)
    if isinstance(e, Mul):
        return any(_has_neg_power(f) for f in e.factors)
    if isinstance(e, Pow):
        return _has_neg_power(e.base) or _has_neg_power(e.exp)
    if isinstance(e, Func):
        return _has_neg_power(e.arg)
    if isinstance(e, AbsE):
        return _has_neg_power(e.arg)
    return False


def _ratio_expr(n, d, v):
    num = _poly_to_expr(n, v)
    if _poly_deg(d) == 0:
        lead = d[0]
        if lead == 1:
            return num
        return mul(num, Num(Fraction(1, 1) / lead))
    return mul(num, pw(_poly_to_expr(d, v), NEG_ONE))


def _simplify_rational(e, v):
    try:
        r = _to_ratio(e, v)
    except Exception:
        return e
    if r is None:
        return e
    n, d = r
    if len(n) > 16 or len(d) > 16 or _poly_deg(d) < 1:
        return e
    try:
        g = _poly_gcd(n, d)
    except Exception:
        return e
    if _poly_deg(g) >= 1:
        n2 = _poly_trim(_poly_divmod(n, g)[0])
        d2 = _poly_trim(_poly_divmod(d, g)[0])
        return _ratio_expr(n2, d2, v)
    if isinstance(e, Add) and len(e.terms) >= 2 and _has_neg_power(e):
        return _ratio_expr(n, d, v)
    return e


def _simplify_struct(e: Expr) -> Expr:
    if isinstance(e, (Num, Var, Const)):
        return e
    if isinstance(e, Add):
        return add(*[_simplify_struct(t) for t in e.terms])
    if isinstance(e, Mul):
        return mul(*[_simplify_struct(f) for f in e.factors])
    if isinstance(e, Pow):
        return pw(_simplify_struct(e.base), _simplify_struct(e.exp))
    if isinstance(e, Func):
        return func(e.name, _simplify_struct(e.arg))
    if isinstance(e, AbsE):
        return abs_(_simplify_struct(e.arg))
    return e


def simplify(e: Expr) -> Expr:
    res = _simplify_struct(e)
    names = _var_names(res)
    if len(names) == 1:
        v = next(iter(names))
        res2 = _simplify_rational(res, v)
        if res2 is not None:
            res = res2
    return res


def _mul_expanded(a, b):
    if isinstance(a, Add):
        if len(a.terms) * (len(b.terms) if isinstance(b, Add) else 1) > 400:
            return mul(a, b)
        return add(*[_mul_expanded(t, b) for t in a.terms])
    if isinstance(b, Add):
        return add(*[_mul_expanded(a, t) for t in b.terms])
    return mul(a, b)


def expand(e: Expr) -> Expr:
    if isinstance(e, (Num, Var, Const)):
        return e
    if isinstance(e, Add):
        return add(*[expand(t) for t in e.terms])
    if isinstance(e, Mul):
        acc = ONE
        for f in e.factors:
            acc = _mul_expanded(acc, expand(f))
        return acc
    if isinstance(e, Pow):
        base = expand(e.base)
        if isinstance(e.exp, Num) and e.exp.val.denominator == 1 and 0 <= e.exp.val <= 12:
            n = int(e.exp.val)
            acc = ONE
            for _ in range(n):
                acc = _mul_expanded(acc, base)
            return acc
        return pw(base, expand(e.exp))
    if isinstance(e, Func):
        return func(e.name, expand(e.arg))
    if isinstance(e, AbsE):
        return abs_(expand(e.arg))
    return e


def _poly_trim(p):
    p = list(p)
    while len(p) > 1 and p[-1] == 0:
        p.pop()
    return p


def _poly_add(a, b):
    n = max(len(a), len(b))
    out = [Fraction(0)] * n
    for i in range(n):
        out[i] = (a[i] if i < len(a) else Fraction(0)) + (b[i] if i < len(b) else Fraction(0))
    return _poly_trim(out)


def _poly_mul(a, b):
    if (len(a) == 1 and a[0] == 0) or (len(b) == 1 and b[0] == 0):
        return [Fraction(0)]
    out = [Fraction(0)] * (len(a) + len(b) - 1)
    for i, x in enumerate(a):
        if x == 0:
            continue
        for j, y in enumerate(b):
            if y != 0:
                out[i + j] += x * y
    return _poly_trim(out)


def _poly_pow(a, n):
    if n < 0:
        return None
    out = [Fraction(1)]
    for _ in range(n):
        out = _poly_mul(out, a)
        if len(out) > 80:
            return None
    return out


def _poly_divmod(a, b):
    a = _poly_trim(a)
    b = _poly_trim(b)
    if len(b) == 1 and b[0] == 0:
        raise ZeroDivisionError
    if len(a) < len(b):
        return [Fraction(0)], a
    q = [Fraction(0)] * (len(a) - len(b) + 1)
    r = a[:]
    while len(r) >= len(b) and not (len(r) == 1 and r[0] == 0):
        d = len(r) - len(b)
        coef = r[-1] / b[-1]
        q[d] = coef
        for i in range(len(b)):
            r[d + i] -= coef * b[i]
        r = _poly_trim(r)
    return _poly_trim(q), _poly_trim(r)


def _poly_deg(p):
    p = _poly_trim(p)
    return len(p) - 1


def _poly_eval(p, x: Fraction):
    acc = Fraction(0)
    for c in reversed(p):
        acc = acc * x + c
    return acc


def _poly_deriv(p):
    if len(p) <= 1:
        return [Fraction(0)]
    return _poly_trim([p[i] * i for i in range(1, len(p))])


def _poly_gcd(a, b):
    a = _poly_trim(a)
    b = _poly_trim(b)
    while not (len(b) == 1 and b[0] == 0):
        _, r = _poly_divmod(a, b)
        a, b = b, _poly_trim(r)
    lead = a[-1]
    if lead != 0:
        a = [c / lead for c in a]
    return a


def _poly_from_expr(e, v, maxdeg=40):
    if isinstance(e, Num):
        return [e.val]
    if isinstance(e, Var):
        if e.name == v:
            return [Fraction(0), Fraction(1)]
        return None
    if isinstance(e, Const):
        return None
    if isinstance(e, Add):
        res = [Fraction(0)]
        for t in e.terms:
            p = _poly_from_expr(t, v, maxdeg)
            if p is None:
                return None
            res = _poly_add(res, p)
            if len(res) > maxdeg + 1:
                return None
        return _poly_trim(res)
    if isinstance(e, Mul):
        res = [Fraction(1)]
        for f in e.factors:
            p = _poly_from_expr(f, v, maxdeg)
            if p is None:
                return None
            res = _poly_mul(res, p)
            if len(res) > maxdeg + 1:
                return None
        return _poly_trim(res)
    if isinstance(e, Pow):
        if isinstance(e.exp, Num) and e.exp.val.denominator == 1 and e.exp.val >= 0:
            n = int(e.exp.val)
            if n > 20:
                return None
            p = _poly_from_expr(e.base, v, maxdeg)
            if p is None:
                return None
            out = _poly_pow(p, n)
            if out is None or len(out) > maxdeg + 1:
                return None
            return out
        return None
    return None


def _poly_to_expr(p, v):
    terms = []
    for k, c in enumerate(p):
        if c == 0:
            continue
        if k == 0:
            terms.append(Num(c))
        else:
            terms.append(mul(Num(c), pw(Var(v), Num(k))))
    if not terms:
        return ZERO
    return add(*terms)


def _to_ratio(e, v, maxdeg=24):
    if isinstance(e, Add):
        n = [Fraction(0)]
        d = [Fraction(1)]
        for t in e.terms:
            r = _to_ratio(t, v, maxdeg)
            if r is None:
                return None
            tn, td = r
            n = _poly_add(_poly_mul(n, td), _poly_mul(tn, d))
            d = _poly_mul(d, td)
            if len(n) > maxdeg + 1 or len(d) > maxdeg + 1:
                return None
        return _poly_trim(n), _poly_trim(d)
    if isinstance(e, Mul):
        n = [Fraction(1)]
        d = [Fraction(1)]
        for f in e.factors:
            r = _to_ratio(f, v, maxdeg)
            if r is None:
                return None
            n = _poly_mul(n, r[0])
            d = _poly_mul(d, r[1])
            if len(n) > maxdeg + 1 or len(d) > maxdeg + 1:
                return None
        return _poly_trim(n), _poly_trim(d)
    if isinstance(e, Pow) and isinstance(e.exp, Num) and e.exp.val.denominator == 1:
        n = int(e.exp.val)
        base = _to_ratio(e.base, v, maxdeg)
        if base is None:
            return None
        bn, bd = base
        if n >= 0:
            pn = _poly_pow(bn, n)
            pd = _poly_pow(bd, n)
        else:
            pn = _poly_pow(bd, -n)
            pd = _poly_pow(bn, -n)
        if pn is None or pd is None:
            return None
        return _poly_trim(pn), _poly_trim(pd)
    p = _poly_from_expr(e, v, maxdeg)
    if p is None:
        return None
    return p, [Fraction(1)]


def _find_rational_root(p):
    p = _poly_trim(p)
    if len(p) < 2:
        return None
    if p[0] == 0:
        return Fraction(0)
    L = 1
    for c in p:
        L = L * c.denominator // gcd(L, c.denominator)
    ints = [int(c * L) for c in p]
    g = 0
    for c in ints:
        g = gcd(g, abs(c))
    if g == 0:
        return None
    ints = [c // g for c in ints]
    a0 = abs(ints[0])
    an = abs(ints[-1])
    nums = _divisors(a0)
    dens = _divisors(an)
    if len(nums) * len(dens) > 4000:
        return None
    for pnum in nums:
        for qden in dens:
            for s in (1, -1):
                r = Fraction(s * pnum, qden)
                if _poly_eval(p, r) == 0:
                    return r
    return None


def _divisors(n):
    if n == 0:
        return [1]
    out = []
    i = 1
    while i * i <= n:
        if n % i == 0:
            out.append(i)
            if i != n // i:
                out.append(n // i)
        i += 1
    out.sort()
    return out


def _sqrt_fraction(f: Fraction):
    if f < 0:
        return None
    r = _root_exact(f, 2)
    return r


def _factor_denominator(d):
    """把分母多项式分解为一次因式（可能重根）与不可约二次因式。"""
    d = _poly_trim(d)
    if d[-1] == 0:
        return None
    lead = d[-1]
    d = [c / lead for c in d]
    roots = []
    rem = d
    guard = 0
    while _poly_deg(rem) >= 1:
        guard += 1
        if guard > 20:
            return None
        rt = _find_rational_root(rem)
        if rt is None:
            break
        q, _ = _poly_divmod(rem, [-rt, Fraction(1)])
        roots.append(rt)
        rem = _poly_trim(q)
    grouped = []
    for rt in roots:
        for item in grouped:
            if item[0] == rt:
                grouped[grouped.index(item)] = (rt, item[1] + 1)
                break
        else:
            grouped.append((rt, 1))
    quads = []
    if _poly_deg(rem) == 1:
        rt = Fraction(-rem[0], rem[1])
        for item in grouped:
            if item[0] == rt:
                break
        else:
            grouped.append((rt, 1))
    elif _poly_deg(rem) == 2:
        disc = rem[1] * rem[1] - 4 * rem[2] * rem[0]
        if disc < 0:
            quads.append(rem)
        else:
            s = _sqrt_fraction(disc)
            if s is None:
                return None  # 无理根，超出部分分式范围
            r1 = (-rem[1] + s) / 2
            r2 = (-rem[1] - s) / 2
            for rt in (r1, r2):
                for i, item in enumerate(grouped):
                    if item[0] == rt:
                        grouped[i] = (rt, item[1] + 1)
                        break
                else:
                    grouped.append((rt, 1))
            rem = [Fraction(1)]
    elif _poly_deg(rem) > 2:
        return None
    return grouped, quads


def _solve_linear(A, b):
    n = len(A)
    if n == 0:
        return []
    m = len(A[0])
    M = [list(A[i]) + [b[i]] for i in range(n)]
    row = 0
    pivots = []
    for col in range(m):
        piv = None
        for r in range(row, n):
            if M[r][col] != 0:
                piv = r
                break
        if piv is None:
            continue
        M[row], M[piv] = M[piv], M[row]
        pv = M[row][col]
        M[row] = [x / pv for x in M[row]]
        for r in range(n):
            if r != row and M[r][col] != 0:
                f = M[r][col]
                M[r] = [M[r][j] - f * M[row][j] for j in range(m + 1)]
        pivots.append(col)
        row += 1
        if row == n:
            break
    for r in range(row, n):
        if all(M[r][j] == 0 for j in range(m)) and M[r][m] != 0:
            return None
    if len(pivots) < m:
        return None
    sol = [Fraction(0)] * m
    for r, col in enumerate(pivots):
        sol[col] = M[r][m]
    return sol


def _integrate_poly_expr(p, v):
    terms = []
    for k, c in enumerate(p):
        if c == 0:
            continue
        terms.append(mul(Num(c / Fraction(k + 1)), pw(Var(v), Num(k + 1))))
    if not terms:
        return ZERO
    return add(*terms)


def _integrate_rational_full(n, d, v):
    n = _poly_trim(n)
    d = _poly_trim(d)
    if len(d) == 1:
        if d[0] == 0:
            return None
        return _integrate_poly_expr([c / d[0] for c in n], v), "幂函数公式"
    lead = d[-1]
    n = [c / lead for c in n]
    d = [c / lead for c in d]
    q, r = _poly_divmod(n, d)
    pieces = []
    method = "部分分式"
    if not (len(q) == 1 and q[0] == 0):
        pieces.append(_integrate_poly_expr(q, v))
    if not (len(r) == 1 and r[0] == 0):
        fac = _factor_denominator(d)
        if fac is None:
            return None
        grouped, quads = fac
        unknowns = []
        for rt, m in grouped:
            f = [-rt, Fraction(1)]
            for k in range(1, m + 1):
                unknowns.append(("lin", f, k, [Fraction(1)]))
        for qd in quads:
            unknowns.append(("quadB", qd, 1, [Fraction(0), Fraction(1)]))
            unknowns.append(("quadC", qd, 1, [Fraction(1)]))
        deg = _poly_deg(d)
        if len(unknowns) != deg:
            return None
        A = [[Fraction(0)] * len(unknowns) for _ in range(deg)]
        rhs = [Fraction(0)] * deg
        for i in range(deg):
            rhs[i] = r[i] if i < len(r) else Fraction(0)
        for j, (kind, f, k, g) in enumerate(unknowns):
            fk = _poly_pow(f, k)
            if fk is None:
                return None
            quot, rem2 = _poly_divmod(d, fk)
            if not (len(rem2) == 1 and rem2[0] == 0):
                return None
            contrib = _poly_mul(g, quot)
            for i in range(min(len(contrib), deg)):
                A[i][j] = contrib[i]
        sol = _solve_linear(A, rhs)
        if sol is None:
            return None
        idx = 0
        for rt, m in grouped:
            base = add(Var(v), Num(-rt))
            for k in range(1, m + 1):
                coef = sol[idx]
                idx += 1
                if coef == 0:
                    continue
                if k == 1:
                    pieces.append(mul(Num(coef), func("ln", abs_(base))))
                else:
                    pieces.append(
                        mul(Num(coef / Fraction(1 - k)), pw(base, Num(1 - k)))
                    )
        for qd in quads:
            B = sol[idx]
            C = sol[idx + 1]
            idx += 2
            if B == 0 and C == 0:
                continue
            p1 = qd[1]
            q0 = qd[0]
            disc = 4 * q0 - p1 * p1
            if disc <= 0:
                return None
            sq = pw(Num(disc), Num(Fraction(1, 2)))
            quad_expr = _poly_to_expr(qd, v)
            if B != 0:
                pieces.append(mul(Num(B / 2), func("ln", quad_expr)))
            # atan((2v+p)/√(4q-p²))
            inner = mul(pw(Num(disc), Num(Fraction(-1, 2))),
                        add(mul(Num(2), Var(v)), Num(p1)))
            const = C - B * p1 / 2
            coef2 = mul(Num(const * 2), pw(sq, NEG_ONE))
            pieces.append(mul(coef2, func("atan", inner)))
    if not pieces:
        return ZERO, method
    return add(*pieces), method


# ===========================================================================
# 求导
# ===========================================================================


def _diff(e, v):
    if isinstance(e, (Num, Const)):
        return ZERO
    if isinstance(e, Var):
        return ONE if e.name == v else ZERO
    if isinstance(e, Add):
        return add(*[_diff(t, v) for t in e.terms])
    if isinstance(e, Mul):
        terms = []
        facs = list(e.factors)
        for i, f in enumerate(facs):
            df = _diff(f, v)
            if is_zero(df):
                continue
            others = [g for j, g in enumerate(facs) if j != i]
            terms.append(mul(df, *others))
        return add(*terms)
    if isinstance(e, Pow):
        b, ex = e.base, e.exp
        db = _diff(b, v)
        de = _diff(ex, v)
        if is_zero(de):
            if is_zero(db):
                return ZERO
            return mul(ex, pw(b, add(ex, NEG_ONE)), db)
        return mul(e, add(mul(de, func("ln", b)), mul(ex, db, pw(b, NEG_ONE))))
    if isinstance(e, Func):
        return _diff_func(e, v)
    if isinstance(e, AbsE):
        u = e.arg
        return mul(_diff(u, v), u, pw(abs_(u), NEG_ONE))
    return ZERO


def _diff_func(e, v):
    name, u = e.name, e.arg
    du = _diff(u, v)
    if is_zero(du):
        return ZERO
    table = {
        "sin": func("cos", u),
        "cos": mul(NEG_ONE, func("sin", u)),
        "tan": pw(func("sec", u), Num(2)),
        "sec": mul(func("sec", u), func("tan", u)),
        "csc": mul(NEG_ONE, func("csc", u), func("cot", u)),
        "cot": mul(NEG_ONE, pw(func("csc", u), Num(2))),
        "asin": pw(add(ONE, mul(NEG_ONE, pw(u, Num(2)))), Num(Fraction(-1, 2))),
        "acos": mul(NEG_ONE, pw(add(ONE, mul(NEG_ONE, pw(u, Num(2)))), Num(Fraction(-1, 2)))),
        "atan": pw(add(ONE, pw(u, Num(2))), NEG_ONE),
        "sinh": func("cosh", u),
        "cosh": func("sinh", u),
        "tanh": pw(func("cosh", u), Num(-2)),
        "sech": mul(NEG_ONE, func("sech", u), func("tanh", u)),
        "csch": mul(NEG_ONE, func("csch", u), func("coth", u)),
        "ln": pw(u, NEG_ONE),
        "log": pw(mul(u, func("ln", Num(10))), NEG_ONE),
        "sign": ZERO,
    }
    outer = table.get(name)
    if outer is None:
        raise CalcError("暂不支持对 " + name + " 求导")
    return mul(outer, du)


def derivative(e: Expr, var: str = "x", order: int = 1) -> Expr:
    if not isinstance(order, int) or order < 0:
        raise CalcError("求导阶数必须是非负整数")
    d = e
    for _ in range(order):
        d = _diff(d, var)
    return d


# ===========================================================================
# 积分
# ===========================================================================


class _NoIntegral(Exception):
    def __init__(self, note):
        self.note = note
        super().__init__(note)


def _linear_decompose(e, v):
    """若 e 关于 v 是一次式 a·v+b，返回 (a,b)，否则 None。"""
    if not _contains_var(e, v):
        return None
    b = subst_var(e, v, ZERO)
    at1 = subst_var(e, v, ONE)
    a = add(at1, mul(NEG_ONE, b))
    if _contains_var(a, v) or _contains_var(b, v):
        return None
    if is_zero(a):
        return None
    at2 = subst_var(e, v, Num(2))
    if not (at2 == add(mul(a, Num(2)), b)):
        return None
    return a, b


def _log_of(base):
    if isinstance(base, Const) and base.name == "e":
        return ONE
    if isinstance(base, Num) and base.val > 0 and base.val != 1:
        return func("ln", base)
    return None


def _int_poly_times_exp(poly, cbase, u, a, v):
    terms = []
    cur = poly
    k = 0
    while not (len(cur) == 1 and cur[0] == 0):
        pe = _poly_to_expr(cur, v)
        factor = pw(pw(a, Num(k + 1)), NEG_ONE)
        terms.append(mul(Num(Fraction((-1) ** k)), pe, factor))
        cur = _poly_deriv(cur)
        k += 1
        if k > 40:
            break
    return mul(pw(cbase, u), add(*terms))


def _scale(factor, expr):
    if isinstance(expr, Add):
        return add(*[mul(factor, t) for t in expr.terms])
    return mul(factor, expr)


def _int_poly_trig(poly, kind, u, a, v):
    if len(poly) == 1 and poly[0] == 0:
        return ZERO
    pe = _poly_to_expr(poly, v)
    inv_a = pw(a, NEG_ONE)
    dpoly = _poly_deriv(poly)
    if kind == "sin":
        head = mul(NEG_ONE, pe, func("cos", u), inv_a)
        rest = _int_poly_trig(dpoly, "cos", u, a, v)
        return add(head, _scale(inv_a, rest))
    head = mul(pe, func("sin", u), inv_a)
    rest = _int_poly_trig(dpoly, "sin", u, a, v)
    return add(head, _scale(mul(NEG_ONE, inv_a), rest))


def _parts_kernel(f, v):
    if isinstance(f, Func) and f.name in ("sin", "cos"):
        lin = _linear_decompose(f.arg, v)
        if lin is not None:
            return (f.name, f.arg, lin[0], f)
    if isinstance(f, Pow) and not _contains_var(f.base, v):
        if _log_of(f.base) is not None:
            lin = _linear_decompose(f.exp, v)
            if lin is not None:
                return ("exp", f.exp, lin[0], f)
    if isinstance(f, Func) and f.name == "ln":
        return ("ln", f.arg, None, f)
    return None


def _try_parts(e, v, depth):
    if depth > 8 or not isinstance(e, Mul):
        return None
    facs = list(e.factors)
    candidates = []
    for i, f in enumerate(facs):
        k = _parts_kernel(f, v)
        if k is not None:
            candidates.append((i, k))
    if not candidates:
        return None
    for idx, kern in candidates:
        kind, u, a, f = kern
        rest = [g for j, g in enumerate(facs) if j != idx]
        try:
            if kind in ("exp", "sin", "cos"):
                p = mul(*rest) if rest else ONE
                poly = _poly_from_expr(p, v)
                if poly is None or _poly_deg(poly) == 0:
                    continue
                if kind == "exp":
                    res = _int_poly_times_exp(poly, f.base, u, a, v)
                else:
                    res = _int_poly_trig(poly, kind, u, a, v)
                return res, "分部积分"
            if kind == "ln":
                inner = u
                p = mul(*rest) if rest else ONE
                P, _m = _integrate(p, v, depth + 1)
                dln = mul(_diff(inner, v), pw(inner, NEG_ONE))
                rem = mul(P, dln)
                R, _m2 = _integrate(rem, v, depth + 1)
                return add(mul(func("ln", inner), P), mul(NEG_ONE, R)), "分部积分"
        except _NoIntegral:
            continue
    return None


def _sub_candidates(e, v):
    out = []

    def walk(n):
        if isinstance(n, (Num, Var, Const)):
            return
        if isinstance(n, Add):
            for t in n.terms:
                walk(t)
            return
        if isinstance(n, Mul):
            for f in n.factors:
                walk(f)
            return
        if isinstance(n, (Pow, Func, AbsE)):
            if _contains_var(n, v) and not isinstance(n, Var) and n != e:
                out.append(n)
            if isinstance(n, Pow):
                walk(n.base)
                walk(n.exp)
            elif isinstance(n, Func):
                walk(n.arg)
            else:
                walk(n.arg)

    walk(e)
    seen = []
    for g in out:
        if g not in seen:
            seen.append(g)
    seen.sort(key=_node_count, reverse=True)
    return seen[:10]


def _try_substitution(e, v, depth):
    if depth > 8:
        return None
    fresh = Var("__u")
    for g in _sub_candidates(e, v):
        try:
            gd = _diff(g, v)
        except Exception:
            continue
        if is_zero(gd):
            continue
        q = mul(e, pw(gd, NEG_ONE))
        qt = _subst_expr(q, g, fresh)
        if _contains_var(qt, v):
            continue
        try:
            F, _m = _integrate(qt, "__u", depth + 1)
        except _NoIntegral:
            continue
        return _subst_expr(F, fresh, g), "换元 u = " + latex(g)
    return None


def _quadratic_coeff(term, v):
    """识别 a*v^2 形式的项，返回 a（不含 v），否则 None。"""
    if term == pw(Var(v), Num(2)):
        return ONE
    if isinstance(term, Pow) and term.base == Var(v) and term.exp == Num(2):
        return ONE
    if isinstance(term, Mul):
        coef = ONE
        found = False
        for f in term.factors:
            if f == pw(Var(v), Num(2)) or (isinstance(f, Pow) and f.base == Var(v) and f.exp == Num(2)):
                found = True
            elif not _contains_var(f, v):
                coef = mul(coef, f)
            else:
                return None
        return coef if found else None
    return None


def _int_inverse_quad(e, v):
    """∫ dx / (a v^2 + c) = 1/√(ac) · atan(v√(a/c))。"""
    if not (isinstance(e, Pow) and isinstance(e.exp, Num) and e.exp.val == -1):
        return None
    base = e.base
    if not isinstance(base, Add) or len(base.terms) != 2:
        return None
    a = None
    c = None
    for t in base.terms:
        qa = _quadratic_coeff(t, v)
        if qa is not None:
            if a is not None:
                return None
            a = qa
        elif not _contains_var(t, v):
            if c is not None:
                return None
            c = t
        else:
            return None
    if a is None or c is None or is_zero(c):
        return None
    if isinstance(c, Num) and c.val < 0:
        return None
    if isinstance(a, Num) and a.val < 0:
        return None
    ac = mul(a, c)
    ac_sqrt = pw(ac, Num(Fraction(1, 2)))
    a_over_c = pw(mul(a, pw(c, NEG_ONE)), Num(Fraction(1, 2)))
    inner = mul(Var(v), a_over_c)
    return mul(pw(ac_sqrt, NEG_ONE), func("atan", inner)), "反三角积分公式"


def _quad_term(t, v):
    """识别 coef·u^2（u 是 v 的一次式），返回 (coef, u)。"""
    if isinstance(t, Pow) and t.exp == Num(2):
        if _linear_decompose(t.base, v) is not None:
            return ONE, t.base
        return None
    if isinstance(t, Mul):
        u = None
        coef = ONE
        for f in t.factors:
            if isinstance(f, Pow) and f.exp == Num(2) and _linear_decompose(f.base, v) is not None:
                if u is not None:
                    return None
                u = f.base
            elif not _contains_var(f, v):
                coef = mul(coef, f)
            else:
                return None
        if u is None:
            return None
        return coef, u
    return None


def _int_inv_sqrt_quad(e, v):
    """∫ dx/√(c - a·u²) = (1/α)·asin(u·√(a/c))，u = αx+β。"""
    if not (isinstance(e, Pow) and isinstance(e.exp, Num)
            and e.exp.val == Fraction(-1, 2)):
        return None
    base = e.base
    if not isinstance(base, Add) or len(base.terms) != 2:
        return None
    coef = None
    const = None
    u = None
    for t in base.terms:
        q = _quad_term(t, v)
        if q is not None:
            if u is not None:
                return None
            coef, u = q
        elif not _contains_var(t, v):
            if const is not None:
                return None
            const = t
        else:
            return None
    if u is None or const is None or coef is None:
        return None
    if not (isinstance(coef, Num) and isinstance(const, Num)):
        return None
    if not (coef.val < 0 and const.val > 0):
        return None
    lin = _linear_decompose(u, v)
    if lin is None:
        return None
    alpha, _ = lin
    inner = mul(u, pw(Num(-coef.val / const.val), Num(Fraction(1, 2))))
    scale = mul(pw(alpha, NEG_ONE), pw(Num(-coef.val), Num(Fraction(-1, 2))))
    return mul(scale, func("asin", inner)), "反三角积分公式"


def _integrate_pow(e, v, depth):
    b, ex = e.base, e.exp
    inv_quad = _int_inverse_quad(e, v)
    if inv_quad is not None:
        return inv_quad
    inv_sqrt = _int_inv_sqrt_quad(e, v)
    if inv_sqrt is not None:
        return inv_sqrt
    if not _contains_var(ex, v):
        lin = _linear_decompose(b, v)
        if lin is not None:
            a, _c = lin
            if isinstance(ex, Num):
                n = ex.val
                if n == -1:
                    return mul(pw(a, NEG_ONE), func("ln", abs_(b))), "对数公式"
                return (
                    mul(Num(Fraction(1) / (n + 1)), pw(a, NEG_ONE), pw(b, Num(n + 1))),
                    "幂函数公式",
                )
            return (
                mul(pw(b, add(ex, ONE)), pw(mul(a, add(ex, ONE)), NEG_ONE)),
                "幂函数公式",
            )
    if not _contains_var(b, v):
        lin = _linear_decompose(ex, v)
        if lin is not None:
            a, _c = lin
            lg = _log_of(b)
            if lg is not None:
                return mul(pw(b, ex), pw(mul(a, lg), NEG_ONE)), "指数函数公式"
    if isinstance(ex, Num) and ex.val == 2 and isinstance(b, Func):
        lin = _linear_decompose(b.arg, v)
        if lin is not None:
            a, _c = lin
            if b.name == "sec":
                return mul(pw(a, NEG_ONE), func("tan", b.arg)), "三角积分公式"
            if b.name == "csc":
                return mul(mul(NEG_ONE, pw(a, NEG_ONE)), func("cot", b.arg)), "三角积分公式"
    if isinstance(ex, Num) and ex.val == 2 and b == Func("tan", Var(v)):
        return add(func("tan", Var(v)), mul(NEG_ONE, Var(v))), "三角积分公式"
    return None


def _integrate_func(e, v, depth):
    name, u = e.name, e.arg
    lin = _linear_decompose(u, v)
    if lin is None:
        return None
    a, _c = lin
    inv_a = pw(a, NEG_ONE)
    if name == "sin":
        return mul(mul(NEG_ONE, inv_a), func("cos", u)), "三角积分公式"
    if name == "cos":
        return mul(inv_a, func("sin", u)), "三角积分公式"
    if name == "tan":
        return mul(mul(NEG_ONE, inv_a), func("ln", abs_(func("cos", u)))), "三角积分公式"
    if name == "sec":
        return mul(inv_a, func("ln", abs_(add(func("sec", u), func("tan", u))))), "三角积分公式"
    if name == "csc":
        return mul(inv_a, func("ln", abs_(add(func("csc", u), mul(NEG_ONE, func("cot", u)))))), "三角积分公式"
    if name == "cot":
        return mul(inv_a, func("ln", abs_(func("sin", u)))), "三角积分公式"
    if name == "sinh":
        return mul(inv_a, func("cosh", u)), "双曲积分公式"
    if name == "cosh":
        return mul(inv_a, func("sinh", u)), "双曲积分公式"
    if name == "tanh":
        return mul(inv_a, func("ln", func("cosh", u))), "双曲积分公式"
    if name == "ln":
        return mul(inv_a, add(mul(u, func("ln", u)), mul(NEG_ONE, u))), "对数函数积分"
    if name == "log":
        inner = add(mul(u, func("ln", u)), mul(NEG_ONE, u))
        return mul(inner, pw(mul(a, func("ln", Num(10))), NEG_ONE)), "对数函数积分"
    return None


def _is_nonelementary_shape(e, v):
    inner = None
    if isinstance(e, Pow) and isinstance(e.base, Const) and e.base.name == "e":
        inner = e.exp
    elif isinstance(e, Func) and e.name in ("sin", "cos", "exp"):
        inner = e.arg
    if inner is None:
        return False
    p = _poly_from_expr(inner, v)
    return p is not None and _poly_deg(p) >= 2


def _integrate(e, v, depth=0):
    if depth > 10:
        raise _NoIntegral("积分过程过于复杂，未能求出初等原函数。")
    if is_zero(e):
        return ZERO, "零函数"
    if not _contains_var(e, v):
        return mul(e, Var(v)), "常数函数"
    if isinstance(e, Add):
        parts = []
        methods = set()
        for t in e.terms:
            F, m = _integrate(t, v, depth + 1)
            parts.append(F)
            methods.add(m)
        meth = methods.pop() if len(methods) == 1 else "逐项积分（和差法则）"
        return add(*parts), meth
    r = _try_rational(e, v)
    if r is not None:
        return r
    if isinstance(e, Mul):
        facs = list(e.factors)
        consts = [f for f in facs if not _contains_var(f, v)]
        if consts:
            rest = [f for f in facs if _contains_var(f, v)]
            if rest:
                F, m = _integrate(mul(*rest), v, depth + 1)
                return mul(*consts, F), m
        sub = _try_substitution(e, v, depth)
        if sub is not None:
            return sub
        bp = _try_parts(e, v, depth)
        if bp is not None:
            return bp
        if _is_nonelementary_shape(e, v):
            raise _NoIntegral("没有初等原函数：该积分不能用初等函数表示。")
        raise _NoIntegral("未能求出初等原函数（可能不存在初等原函数，或超出本内核能力）。")
    if isinstance(e, Pow):
        r = _integrate_pow(e, v, depth)
        if r is not None:
            return r
        sub = _try_substitution(e, v, depth)
        if sub is not None:
            return sub
        if _is_nonelementary_shape(e, v):
            raise _NoIntegral("没有初等原函数：该积分不能用初等函数表示。")
        raise _NoIntegral("未能求出初等原函数（可能不存在初等原函数，或超出本内核能力）。")
    if isinstance(e, Func):
        r = _integrate_func(e, v, depth)
        if r is not None:
            return r
        sub = _try_substitution(e, v, depth)
        if sub is not None:
            return sub
        if _is_nonelementary_shape(e, v):
            raise _NoIntegral("没有初等原函数：该积分不能用初等函数表示。")
        raise _NoIntegral("未能求出初等原函数（可能不存在初等原函数，或超出本内核能力）。")
    if isinstance(e, AbsE):
        raise _NoIntegral("绝对值函数的积分需要分段讨论，本内核暂不支持。")
    raise _NoIntegral("未能求出初等原函数（可能不存在初等原函数，或超出本内核能力）。")


def _try_rational(e, v):
    r = _to_ratio(e, v)
    if r is None:
        return None
    n, d = r
    if len(n) > 40 or len(d) > 40:
        return None
    try:
        res = _integrate_rational_full(n, d, v)
    except (ZeroDivisionError, ValueError):
        return None
    return res


def _verify_antiderivative(F, f, v):
    names = _var_names(f)
    if any(n != v for n in names):
        return True  # 含符号参数，跳过数值校验
    pts = [0.37, 0.63, 0.91, 1.27, 1.73, -0.61, 0.11, 0.23, 0.47, -0.13, -0.29]
    checked = 0
    for x in pts:
        h = 1e-6
        try:
            y1 = _ev(F, {v: x + h})
            y0 = _ev(F, {v: x - h})
            num = (y1 - y0) / (2 * h)
            fv = _ev(f, {v: x})
        except Exception:
            continue
        if not (math.isfinite(num) and math.isfinite(fv)):
            continue
        scale = max(1.0, abs(fv), abs(num))
        if abs(num - fv) > 2e-3 * scale:
            return False
        checked += 1
    return checked >= 2


def integrate(e: Expr, var: str = "x") -> dict:
    e = simplify(e)
    try:
        F, method = _integrate(e, var, 0)
    except _NoIntegral as ex:
        return {"ok": False, "result": None, "method": "", "note": ex.note}
    except CalcError as ex:
        return {"ok": False, "result": None, "method": "", "note": str(ex)}
    except Exception:
        return {
            "ok": False,
            "result": None,
            "method": "",
            "note": "积分计算过程中出现未能处理的结构，已放弃返回。",
        }
    if not _verify_antiderivative(F, e, var):
        return {
            "ok": False,
            "result": None,
            "method": "",
            "note": "内部校验未通过：求出的原函数求导后与被积函数不一致，已放弃返回。",
        }
    return {"ok": True, "result": F, "method": method, "note": ""}


# ===========================================================================
# 数值积分
# ===========================================================================


def _make_scalar_patched(e, v, patches):
    base = _make_scalar(e, v)
    if not patches:
        return base

    def f(x):
        y = base(x)
        if y is not None:
            return y
        for px, pv in patches:
            if abs(x - px) <= 1e-9 * max(1.0, abs(px), abs(x)):
                return pv
        return None

    return f


def _make_scalar(e, v):
    def f(x):
        try:
            y = _ev(e, {v: x})
        except Exception:
            return None
        if y is None or math.isnan(y) or math.isinf(y):
            return None
        return y

    return f


def _adaptive_simpson(f, a, b, tol=1e-12, maxdepth=50):
    fa = f(a)
    fb = f(b)
    if fa is None or fb is None:
        return None
    m = (a + b) / 2
    fm = f(m)
    if fm is None:
        return None
    whole = (b - a) / 6.0 * (fa + 4 * fm + fb)

    def rec(a, b, fa, fm, fb, S, depth):
        m = (a + b) / 2
        lm = (a + m) / 2
        rm = (m + b) / 2
        flm = f(lm)
        frm = f(rm)
        if flm is None or frm is None:
            return None
        left = (m - a) / 6.0 * (fa + 4 * flm + fm)
        right = (b - m) / 6.0 * (fm + 4 * frm + fb)
        delta = left + right - S
        if depth <= 0 or abs(delta) <= 15 * tol:
            return left + right + delta / 15.0
        L = rec(a, m, fa, flm, fm, left, depth - 1)
        if L is None:
            return None
        R = rec(m, b, fm, frm, fb, right, depth - 1)
        if R is None:
            return None
        return L + R

    val = rec(a, b, fa, fm, fb, whole, maxdepth)
    if val is None or not math.isfinite(val):
        return None
    return val


def _adaptive_simpson_open(f):
    eps = 1e-9

    def g(t):
        if t >= 1.0:
            return None
        return f(t)

    return _adaptive_simpson(g, 0.0, 1.0 - eps, tol=1e-10)


def _numeric_definite(e, v, a, b, patches=None):
    f = _make_scalar_patched(e, v, patches)
    if a is not None and b is not None:
        fa = _try_float(a)
        fb = _try_float(b)
        if fa is None or fb is None:
            return None
        if fa == fb:
            return 0.0
        if fa < fb:
            return _adaptive_simpson(f, fa, fb)
        val = _adaptive_simpson(f, fb, fa)
        return -val if val is not None else None
    if a is None and b is not None:
        bb = _try_float(b)
        if bb is None:
            return None

        def g(t):
            u = 1.0 - t
            return f(bb - t / (u ** 3)) * (1.0 + 2.0 * t) / (u ** 4)

        return _adaptive_simpson_open(g)
    if a is not None and b is None:
        aa = _try_float(a)
        if aa is None:
            return None

        def g(t):
            u = 1.0 - t
            return f(aa + t / (u ** 3)) * (1.0 + 2.0 * t) / (u ** 4)

        return _adaptive_simpson_open(g)

    def gpos(t):
        u = 1.0 - t
        return f(t / (u ** 3)) * (1.0 + 2.0 * t) / (u ** 4)

    def gneg(t):
        u = 1.0 - t
        return f(-t / (u ** 3)) * (1.0 + 2.0 * t) / (u ** 4)

    v1 = _adaptive_simpson_open(gpos)
    v2 = _adaptive_simpson_open(gneg)
    if v1 is None or v2 is None:
        return None
    return v1 + v2


# ===========================================================================
# 定积分
# ===========================================================================


def _parse_bound(text, var):
    if not isinstance(text, str):
        raise CalcError("积分上下限必须是文本")
    t = text.strip()
    low = t.replace("\\", "").replace(" ", "").replace("{", "").replace("}", "")
    if low in ("infty", "inf", "infinity", "+infty", "+inf", "+infinity"):
        return None, 1
    if low in ("-infty", "-inf", "-infinity"):
        return None, -1
    return parse(t, var), 0


def _fmt_float(x: float) -> str:
    if math.isinf(x):
        return "-∞" if x < 0 else "+∞"
    return f"{x:.10g}"



def _fail_definite(note: str) -> dict:
    return {
        "ok": False,
        "exact": None,
        "numeric": None,
        "value_text": "",
        "method": "",
        "note": note,
    }


def _walk_nodes(e):
    yield e
    if isinstance(e, Add):
        for t in e.terms:
            yield from _walk_nodes(t)
    elif isinstance(e, Mul):
        for f in e.factors:
            yield from _walk_nodes(f)
    elif isinstance(e, Pow):
        yield from _walk_nodes(e.base)
        yield from _walk_nodes(e.exp)
    elif isinstance(e, Func):
        yield from _walk_nodes(e.arg)
    elif isinstance(e, AbsE):
        yield from _walk_nodes(e.arg)


def _roots_between(expr, v, lo, hi):
    """求 expr 在 [lo, hi] 内的实根（用于找奇点）。"""
    try:
        rs = roots_numeric(expr, lo, hi, v)
    except Exception:
        return []
    tol = 1e-9 * max(1.0, abs(lo), abs(hi))
    out = []
    for r in rs:
        if r is not None and math.isfinite(r) and lo - tol <= r <= hi + tol:
            out.append(r)
    return out


def _scan_singular_points(e, v, lo, hi):
    """找出积分区间内所有可能的奇点：分母零点、ln 零点、tan/sec/cot/csc 极点。"""
    pts = []
    for node in _walk_nodes(e):
        if isinstance(node, Pow) and isinstance(node.exp, Num) and node.exp.val < 0:
            pts.extend(_roots_between(node.base, v, lo, hi))
        elif isinstance(node, Func):
            if node.name in ("ln", "log"):
                pts.extend(_roots_between(node.arg, v, lo, hi))
            elif node.name in ("tan", "sec"):
                pts.extend(_roots_between(func("cos", node.arg), v, lo, hi))
            elif node.name in ("cot", "csc"):
                pts.extend(_roots_between(func("sin", node.arg), v, lo, hi))
    uniq = []
    for p in pts:
        if not any(abs(p - q) <= 1e-7 * max(1.0, abs(p), abs(q)) for q in uniq):
            uniq.append(p)
    return uniq


def _magnitudes(f, s, side, scale):
    mags = []
    for d in (1e-4, 1e-6, 1e-8):
        y = f(s + side * d * scale)
        if y is None:
            return None
        mags.append(abs(y))
    return mags


def _blowup_power(mags):
    # 在 d=1e-6 与 1e-8 处取 |f|，f ~ d^(-p)，故 p = log(|f3|/|f2|)/log(100)
    m2, m3 = mags[1], mags[2]
    if m2 <= 0 or m3 <= 0:
        return 0.0
    return math.log(m3 / m2) / math.log(100.0)


def _classify_singular(e, v, s, lo, hi):
    """判断奇点处函数是否有界，以及瑕积分是否收敛。
    返回 (类别, 幂次 p)：类别 ∈ interior/left/right 发散、收敛、可去、不确定。"""
    scale = max(1.0, abs(s), hi - lo)
    f = _make_scalar(e, v)
    if s <= lo + 1e-9 * scale:
        pos = "left"
        mags = _magnitudes(f, s, 1.0, scale)
    elif s >= hi - 1e-9 * scale:
        pos = "right"
        mags = _magnitudes(f, s, -1.0, scale)
    else:
        pos = "interior"
        left = _magnitudes(f, s, -1.0, scale)
        right = _magnitudes(f, s, 1.0, scale)
        if left is None and right is None:
            return ("unknown", None)
        if left is not None and right is not None:
            pl = _blowup_power(left)
            pr = _blowup_power(right)
            mags = left if pl >= pr else right
        else:
            mags = left if left is not None else right
    if mags is None:
        return ("unknown", None)
    p = _blowup_power(mags)
    if p <= 0.05 or (pos == "interior" and mags[2] < 1e2):
        # 幅值一直有界（如 sin(1/x) 的振荡）或增长极慢，视为可去点
        return ("removable", p)
    if pos == "interior":
        return ("interior", p)
    if p >= 1.0 - 1e-6:
        return ("diverge", p)
    if p <= 0.98:
        return ("converge", p)
    return ("unsure", p)


def _removable_value(f, s, scale):
    for h in (1e-4, 1e-6):
        y1 = f(s - h * scale)
        y2 = f(s + h * scale)
        if y1 is None or y2 is None:
            continue
        if abs(y1 - y2) <= 1e-3 * max(1.0, abs(y1), abs(y2)):
            return 0.5 * (y1 + y2)
    return None


def _fmt_singular(x):
    for den in (1, 2, 3, 4, 6):
        for num in range(-6, 7):
            if num == 0:
                continue
            if abs(x - num * math.pi / den) <= 1e-9 * max(1.0, abs(x)):
                return pretty(mul(Num(Fraction(num, den)), PI))
    r = _recognize_number(x)
    return pretty(r) if r is not None else _fmt_float(x)


def _has_domain_restriction(e):
    """是否含有可能限制定义域的结构（对数、偶次根号、反三角）。"""
    for node in _walk_nodes(e):
        if isinstance(node, Func) and node.name in ("ln", "log", "sqrt", "asin", "acos"):
            return True
        if isinstance(node, Pow) and isinstance(node.exp, Num) and node.exp.val.denominator % 2 == 0:
            return True
    return False


def _scan_domain_problem(e, v, lo, hi, singulars):
    """采样检查区间内是否有函数没有定义的点（负数开平方、对数非正等）。"""
    f = _make_scalar(e, v)
    n = 200
    tol = 1e-6 * max(1.0, abs(lo), abs(hi))
    for i in range(1, n):
        x = lo + (hi - lo) * i / n
        if any(abs(x - s) <= tol for s in singulars):
            continue
        if f(x) is None:
            return x
    return None


def _check_definite_singulars(e, v, lo, hi, lo_txt, hi_txt):
    """定积分前的奇点检查。返回 (失败 dict 或 None, 收敛端点瑕点列表, 可去奇点修补表, 内部收敛瑕点列表)。"""
    singulars = _scan_singular_points(e, v, lo, hi)
    span_txt = "[" + lo_txt + ", " + hi_txt + "]"
    if _has_domain_restriction(e):
        bad = _scan_domain_problem(e, v, lo, hi, singulars)
        if bad is not None:
            return (_fail_definite(
                "积分区间 " + span_txt + " 内 x = " + _fmt_singular(bad)
                + " 处函数没有定义（例如负数开平方或对非正数取对数），无法计算定积分。"
            ), [], [], [])
    converge = []
    patches = []
    splits = []
    if singulars:
        f = _make_scalar(e, v)
        scale = max(1.0, abs(lo), abs(hi), hi - lo)
        for s in singulars:
            kind, p = _classify_singular(e, v, s, lo, hi)
            pt = _fmt_singular(s)
            if kind == "interior":
                if p is not None and p < 1.0 - 1e-6:
                    splits.append((s, p))
                    continue
                return (_fail_definite(
                    "积分区间 " + span_txt + " 内有奇点 x = " + pt
                    + "（函数在该点无界），这个积分发散，不能用定积分公式直接代上下限。"
                ), [], [], [])
            if kind == "diverge":
                return (_fail_definite(
                    "积分区间 " + span_txt + " 的端点 x = " + pt
                    + " 处函数无界（瑕点），且该瑕积分发散，不能用定积分公式直接代上下限。"
                ), [], [], [])
            if kind == "unsure":
                return (_fail_definite(
                    "积分区间 " + span_txt + " 的端点 x = " + pt
                    + " 处函数无界（瑕点），无法可靠判断该瑕积分是否收敛，因此不给出结果。"
                ), [], [], [])
            if kind == "unknown":
                return (_fail_definite(
                    "在 x = " + pt + " 附近函数无定义或数值无法判断，无法计算定积分。"
                ), [], [], [])
            if kind == "converge":
                converge.append(s)
            if kind == "removable":
                val = _removable_value(f, s, scale)
                if val is not None:
                    patches.append((s, val))
    return (None, converge, patches, splits)


def _oscillatory_tail(e, v, start, direction):
    """尾部频繁变号时，可能是条件收敛的振荡积分，不能仅凭幂次判为发散。"""
    f = _make_scalar(e, v)
    scale = max(1.0, abs(start))
    vals = []
    n = 32
    for i in range(n):
        t = scale * (10.0 ** (1.5 + 3.0 * i / (n - 1)))
        x = t if direction > 0 else -t
        y = f(x)
        if y is None or not math.isfinite(y):
            return False
        vals.append(y)
    signs = [1 if y > 0 else (-1 if y < 0 else 0) for y in vals]
    changes = sum(
        1 for i in range(1, len(signs))
        if signs[i] and signs[i - 1] and signs[i] != signs[i - 1]
    )
    return changes >= 4


def _tail_status(e, v, start, direction):
    """判断无穷端（+∞ 或 −∞）的尾部积分是否收敛。
    direction > 0 表示 [start, +∞)，direction < 0 表示 (−∞, start]。
    返回 ("converge" / "diverge" / "unsure" / "unknown", 幂次 p)。"""
    f = _make_scalar(e, v)
    base = max(1.0, abs(start))
    xs = [base * 1e3, base * 1e5, base * 1e7]
    if direction < 0:
        xs = [-x for x in xs]
    ms = []
    for x in xs:
        y = f(x)
        if y is None or math.isnan(y):
            return ("unknown", None)
        if math.isinf(y):
            return ("diverge", None)
        ms.append(abs(y))
    if ms[2] <= 1e-300:
        return ("converge", 0.0)
    if ms[0] <= 0.0 or ms[1] <= 0.0:
        return ("unsure", None)
    q1 = math.log(ms[0] / ms[1]) / math.log(100.0)
    q2 = math.log(ms[1] / ms[2]) / math.log(100.0)
    p1 = 2.0 - q1
    p2 = 2.0 - q2
    drift = p2 - p1
    if p2 >= 1.0 - 1e-9:
        if _oscillatory_tail(e, v, start, direction):
            return ("unsure", p2)
        return ("diverge", p2)
    # 幂次明显小于 1（衰减快于 1/x）才判收敛；接近 1 的对数型或慢收敛一律存疑
    if p2 <= 0.85 and abs(drift) <= 0.05:
        return ("converge", p2)
    # 介于两者之间（幂次接近 1，或被积函数含对数因子）时不做可靠判断
    return ("unsure", p2)



def _symbolic_inf_probe(e, var, a, a_inf, b, b_inf):
    """尾部幂次估计给不出结论时，用原函数在 ∞ 处的极限再判一次。
    只在能明确判出发散时返回失败 dict，否则返回 None。"""
    ig = integrate(e, var)
    if not ig["ok"] or ig["result"] is None:
        return None
    F = ig["result"]
    for sign, flag in ((1, b_inf), (-1, a_inf)):
        if flag == 0:
            continue
        try:
            r = limit(F, "inf" if sign > 0 else "-inf", "both", var)
        except Exception:
            return None
        if not r.get("ok"):
            return None
        num = r.get("numeric")
        if num is not None and math.isinf(num):
            end = "+∞" if sign > 0 else "−∞"
            return _fail_definite(
                "把原函数代入 " + end + " 后趋于无穷，这个无穷积分发散。")
    return None


def _check_infinite_limits(e, v, a, a_inf, b, b_inf, patches=None):
    """无穷限积分的收敛性检查，返回失败 dict 或 None；可去奇点会追加到 patches。"""
    checks = []
    if b_inf != 0:
        start = _try_float(a) if a_inf == 0 else 0.0
        if start is not None and math.isfinite(start):
            checks.append((1, start))
    if a_inf != 0:
        start = _try_float(b) if b_inf == 0 else 0.0
        if start is not None and math.isfinite(start):
            checks.append((-1, start))
    for direction, start in checks:
        status, _p = _tail_status(e, v, start, direction)
        if status == "diverge":
            if direction > 0:
                return _fail_definite(
                    "积分上限为 +∞ 时，被积函数衰减得不够快，这个无穷积分发散。")
            return _fail_definite(
                "积分下限为 −∞ 时，被积函数（或其绝对值）无限增长，这个无穷积分发散。")
        if status in ("unsure", "unknown"):
            sign = "+∞" if direction > 0 else "−∞"
            return _fail_definite(
                "在 " + sign + " 方向上，无法可靠判断这个无穷积分是否收敛，因此不给出结果。")
    # 有限端点上的瑕点
    for bound, inf_flag, inward in ((a, a_inf, 1.0), (b, b_inf, -1.0)):
        if inf_flag != 0:
            continue
        s = _try_float(bound)
        if s is None or not math.isfinite(s):
            continue
        span = max(1.0, abs(s))
        if inward > 0:
            lo, hi = s, s + span
        else:
            lo, hi = s - span, s
        kind, _p = _classify_singular(e, v, s, lo, hi)
        pt = _fmt_singular(s)
        if kind == "diverge":
            return _fail_definite(
                "积分区间端点 x = " + pt
                + " 处函数无界（瑕点），且该瑕积分发散，不能用定积分公式直接代上下限。")
        if kind == "unsure":
            return _fail_definite(
                "积分区间端点 x = " + pt
                + " 处函数无界（瑕点），无法可靠判断该瑕积分是否收敛，因此不给出结果。")
        if kind == "unknown":
            return _fail_definite(
                "在 x = " + pt + " 附近函数无定义或数值无法判断，无法计算定积分。")
    # 无穷区间内部也可能藏着瑕点（如 ∫_1^{−∞} 1/x² 跨过 x = 0）
    f = _make_scalar(e, v)
    for bound, inf_flag, inward in ((a, a_inf, 1.0), (b, b_inf, -1.0)):
        if inf_flag != 0:
            continue
        s = _try_float(bound)
        if s is None or not math.isfinite(s):
            continue
        span = max(1.0, abs(s))
        if inward > 0:
            wlo, whi = s, s + span * 1000.0
        else:
            wlo, whi = s - span * 1000.0, s
        for c in _scan_singular_points(e, v, wlo, whi):
            if abs(c - s) <= 1e-7 * max(1.0, abs(s)):
                continue
            R = max(1.0, abs(c)) * 10.0
            kind, p = _classify_singular(e, v, c, c - R, c + R)
            pt = _fmt_singular(c)
            if kind == "removable":
                val = _removable_value(f, c, R)
                if val is not None:
                    if patches is not None:
                        patches.append((c, val))
                    continue
                return _fail_definite(
                    "积分区间内 x = " + pt + " 附近函数无定义或数值无法判断，无法计算定积分。")
            if kind == "unknown":
                return _fail_definite(
                    "积分区间内 x = " + pt + " 附近函数无定义或数值无法判断，无法计算定积分。")
            if kind == "interior" and p is not None and p < 1.0 - 1e-6:
                return _fail_definite(
                    "积分区间内 x = " + pt
                    + " 处有瑕点；这个广义积分虽然收敛，但本内核暂时不算含无穷限且内部有瑕点的情形。")
            return _fail_definite(
                "积分区间内 x = " + pt
                + " 处函数无界，这个积分发散，不能用定积分公式直接代上下限。")
    # 有限端点附近是否有函数无定义的地方（如 sqrt(x-1) 在 [0, +∞) 上）
    if _has_domain_restriction(e):
        f = _make_scalar(e, v)
        for bound, inf_flag, inward in ((a, a_inf, 1.0), (b, b_inf, -1.0)):
            if inf_flag != 0:
                continue
            s = _try_float(bound)
            if s is None or not math.isfinite(s):
                continue
            span = max(1.0, abs(s))
            for frac in (0.5, 1.5, 3.0, 7.0):
                x = s + inward * frac * span
                if f(x) is None:
                    return _fail_definite(
                        "积分区间内 x = " + _fmt_singular(x)
                        + " 附近函数没有定义（例如负数开平方或对非正数取对数），无法计算定积分。")
    return None


def _numeric_split_defect(e, v, lo, hi, c, p, patches=None):
    """内部瑕点两侧都收敛时，用 x = c ± s·t^k 换元消去奇性后数值积分。"""
    f = _make_scalar_patched(e, v, patches)
    if p is None:
        p = 0.5
    p = min(max(p, 0.0), 0.999)
    k = max(2, int(math.ceil(1.0 / (1.0 - p))))
    if k > 80:
        k = 80
    expo = k * (1.0 - p) - 1.0
    # 估计 f(c±d)·d^p 的常数，用于在浮点恰好落在瑕点上时给出解析极限值
    c_est = None
    scale0 = max(1.0, abs(c), hi - lo)
    samples = []
    for d in (1e-5, 1e-7):
        for side in (-1.0, 1.0):
            y = f(c + side * d * scale0)
            if y is not None and math.isfinite(y):
                samples.append(abs(y) * (d * scale0) ** p)
    if samples:
        c_est = sum(samples) / len(samples)
    total = 0.0
    for a0, b0, right in ((lo, c, False), (c, hi, True)):
        s = b0 - a0
        if s <= 0.0:
            continue

        def raw(t, s=s, right=right):
            x = c + s * (t ** k) if right else c - s * (t ** k)
            y = f(x)
            if y is None:
                if c_est is None:
                    return None
                return c_est * (s ** (1.0 - p)) * k * (t ** expo)
            return y * s * k * (t ** (k - 1))

        g0 = 0.0
        if expo <= 0.3:
            y0 = raw(1e-8)
            if y0 is None:
                return None
            g0 = y0

        def g(t, raw=raw, g0=g0):
            if t <= 0.0:
                return g0
            return raw(t)

        val = _adaptive_simpson(g, 0.0, 1.0, tol=1e-11)
        if val is None or not math.isfinite(val):
            return None
        total += val
    return total


def _antiderivative_limit(F, var, sign):
    """求原函数在 ±∞ 处的极限；只有拿到精确值时返回表达式，否则 None。"""
    try:
        r = limit(F, "inf" if sign > 0 else "-inf", "both", var)
    except Exception:
        return None
    if not r.get("ok"):
        return None
    if r.get("exact") is None:
        # 极限只有数值时，尝试识别成 π 的有理倍数或简单有理数
        num = r.get("numeric")
        rec = _recognize_number(num) if num is not None else None
        if rec is None:
            return None
        val = _try_float(rec)
        if val is None or not math.isfinite(val):
            return None
        return rec
    val = _try_float(r["exact"])
    if val is None or not math.isfinite(val):
        return None
    return r["exact"]


def definite(e: Expr, a_text: str, b_text: str, var: str = "x") -> dict:
    a, a_inf = _parse_bound(a_text, var)
    b, b_inf = _parse_bound(b_text, var)
    # 无穷限写反了（如 ∫_∞^1）时翻转积分方向，改用标准方向计算再取负
    flip = 1.0
    if a_inf == 1:
        if b_inf == 1:
            return _fail_definite("积分上下限都是 +∞，无法确定积分区间。")
        flip = -1.0
        if b_inf == -1:
            a, a_inf, b, b_inf = None, -1, None, 1
        else:
            a, a_inf, b, b_inf = b, 0, None, 1
    elif b_inf == -1:
        if a_inf == -1:
            return _fail_definite("积分上下限都是 −∞，无法确定积分区间。")
        flip = -1.0
        a, a_inf, b, b_inf = None, -1, a, 0
    converge_endpoints = []
    patches = []
    splits = []
    lo = hi = None
    if a_inf == 0 and b_inf == 0:
        fa = _try_float(a)
        fb = _try_float(b)
        if fa is not None and fb is not None and math.isfinite(fa) and math.isfinite(fb):
            if fa <= fb:
                lo, hi = fa, fb
                lo_e, hi_e = a, b
            else:
                lo, hi = fb, fa
                lo_e, hi_e = b, a
            fail, converge_endpoints, patches, splits = _check_definite_singulars(
                e, var, lo, hi, pretty(lo_e), pretty(hi_e))
            if fail is not None:
                return fail
    else:
        fail = _check_infinite_limits(e, var, a, a_inf, b, b_inf, patches)
        if fail is not None:
            if "无法可靠判断" in (fail.get("note") or ""):
                probe = _symbolic_inf_probe(e, var, a, a_inf, b, b_inf)
                if probe is not None:
                    return probe
            return fail
    ig = integrate(e, var)
    exact = None
    numeric = None
    method = ""
    note = ""
    value_text = ""
    if ig["ok"] and not splits:
        F = ig["result"]
        try:
            ok_bounds = True
            if a_inf != 0:
                Fa = _antiderivative_limit(F, var, a_inf)
                if Fa is None:
                    ok_bounds = False
            else:
                Fa = subst_var(F, var, a)
            if b_inf != 0:
                Fb = _antiderivative_limit(F, var, b_inf)
                if Fb is None:
                    ok_bounds = False
            else:
                Fb = subst_var(F, var, b)
            if ok_bounds:
                diff = add(Fb, mul(NEG_ONE, Fa))
                num = _try_float(diff)
                if num is not None and math.isfinite(num):
                    numeric = num
                    exact = diff
                    method = "牛顿-莱布尼茨公式（原函数代入上下限）"
                    if isinstance(diff, Num):
                        value_text = pretty(diff)
                    else:
                        value_text = pretty(diff) + " ≈ " + _fmt_float(num)
                    if (a_inf != 0 or b_inf != 0) and not note:
                        note = "含无穷限的积分，已用原函数在无穷远处的极限求得精确值。"
        except Exception:
            numeric = None
    if numeric is None:
        num = None
        split_note = ""
        if splits and lo is not None and hi is not None:
            if len(splits) == 1:
                c0, p0 = splits[0]
                num = _numeric_split_defect(e, var, lo, hi, c0, p0, patches)
                if num is not None and math.isfinite(num):
                    split_note = (
                        "区间内部 x = " + _fmt_singular(c0)
                        + " 处有瑕点，两侧广义积分都收敛，已按瑕点拆分做数值计算。")
            else:
                num = None
        if num is None:
            num = _numeric_definite(e, var, a, b, patches)
        if num is not None and math.isfinite(num):
            numeric = num
            method = "自适应 Simpson 数值积分"
            value_text = "≈ " + _fmt_float(num)
            if split_note:
                method = "瑕积分拆分 + 自适应 Simpson 数值积分"
                note = split_note
            elif a_inf != 0 or b_inf != 0:
                note = "含无穷限的积分，仅给出数值结果。"
            elif not ig["ok"]:
                reason = ig["note"] or "无法求出初等原函数"
                note = reason.rstrip("。") + "，已改用数值积分。"
            else:
                note = "原函数代入失败，已改用数值积分。"
        else:
            if splits:
                pts = "、".join("x = " + _fmt_singular(c0) for c0, _p0 in splits)
                return _fail_definite(
                    "积分区间内部 " + pts
                    + " 处有瑕点；这个广义积分其实收敛，但本内核暂时算不出可靠的数值结果。")
            if converge_endpoints:
                pts = "、".join("x = " + _fmt_singular(s0) for s0 in converge_endpoints)
                return _fail_definite(
                    "积分区间端点 " + pts
                    + " 处函数无界（瑕点）；该瑕积分收敛，但本内核没有求出可用的原函数或可靠的数值结果。"
                )
            return _fail_definite("函数在积分区间内无定义或数值不稳定，无法给出可靠结果。")
    if flip < 0.0 and numeric is not None:
        numeric = -numeric
        if exact is not None:
            exact = mul(NEG_ONE, exact)
        if isinstance(exact, Num):
            value_text = pretty(exact)
        elif exact is not None:
            value_text = pretty(exact) + " ≈ " + _fmt_float(numeric)
        else:
            value_text = "≈ " + _fmt_float(numeric)
    if converge_endpoints and not note:
        pts = "、".join("x = " + _fmt_singular(s0) for s0 in converge_endpoints)
        note = "区间端点 " + pts + " 处有瑕点（广义积分收敛），已按广义积分计算。"
    return {
        "ok": True,
        "exact": exact,
        "numeric": numeric,
        "value_text": value_text,
        "method": method,
        "note": note,
    }


# ===========================================================================
# 极限
# ===========================================================================


def _parse_point(text):
    if not isinstance(text, str):
        raise CalcError("极限点必须是文本")
    t = text.strip()
    low = t.replace("\\", "").replace(" ", "").replace("{", "").replace("}", "")
    if low in ("infty", "inf", "infinity", "+infty", "+inf"):
        return None, 1
    if low in ("-infty", "-inf", "-infinity"):
        return None, -1
    return parse(t), 0


def _recognize_number(x):
    if x is None or not math.isfinite(x):
        return None
    if abs(x - round(x)) < 1e-9 and abs(x) < 1e15:
        return Num(Fraction(int(round(x))))
    if abs(x - math.e) < 1e-9:
        return E
    if abs(x - math.pi) < 1e-9:
        return PI
    # 识别 π 的简单有理倍数（如 π/2、3π/4），便于把极限/定积分显示成精确值
    for den in (1, 2, 3, 4, 6):
        for num in range(-6 * den, 6 * den + 1):
            v = num * math.pi / den
            if abs(x - v) <= 1e-9 * max(1.0, abs(v)):
                if num == 0:
                    return ZERO
                return mul(Num(Fraction(num, den)), PI)
    fr = Fraction(x).limit_denominator(1000)
    if abs(float(fr) - x) < 1e-9 * max(1.0, abs(x)):
        return Num(fr)
    return None


def _format_limit_value(exact, numeric):
    if exact is not None:
        if isinstance(exact, Num):
            return pretty(exact)
        if isinstance(exact, Const) and exact.name == "e":
            if numeric is not None:
                return "e ≈ " + f"{numeric:.10f}"
            return "e"
        if numeric is not None:
            return pretty(exact) + " ≈ " + _fmt_float(numeric)
        return pretty(exact)
    if numeric is not None:
        if math.isinf(numeric):
            return "-∞" if numeric < 0 else "+∞"
        return "≈ " + _fmt_float(numeric)
    return ""


def _mk_limit(exact, numeric, method, note):
    return {
        "ok": True,
        "exact": exact,
        "numeric": numeric,
        "value_text": _format_limit_value(exact, numeric),
        "method": method,
        "note": note,
    }


def _fail_limit(note):
    return {
        "ok": False,
        "exact": None,
        "numeric": None,
        "value_text": "",
        "method": "",
        "note": note,
    }


def _num_den(e):
    if isinstance(e, Mul):
        num = []
        den = []
        for f in e.factors:
            if isinstance(f, Pow) and isinstance(f.exp, Num) and f.exp.val < 0:
                den.append(pw(f.base, Num(-f.exp.val)))
            else:
                num.append(f)
        return (mul(*num) if num else ONE), (mul(*den) if den else ONE)
    if isinstance(e, Pow) and isinstance(e.exp, Num) and e.exp.val < 0:
        return ONE, pw(e.base, Num(-e.exp.val))
    return e, ONE


def _cancel_ratio(e, v):
    try:
        r = _to_ratio(e, v)
    except Exception:
        return None
    if r is None:
        return None
    n, d = r
    if len(n) > 30 or len(d) > 30 or _poly_deg(d) < 1:
        return None
    try:
        g = _poly_gcd(n, d)
    except Exception:
        return None
    if _poly_deg(g) < 1:
        return None
    n2 = _poly_divmod(n, g)[0]
    d2 = _poly_divmod(d, g)[0]
    if _poly_deg(d2) == 0:
        lead = d2[0]
        if lead == 0:
            return None
        return _poly_to_expr([c / lead for c in n2], v)
    return mul(_poly_to_expr(n2, v), pw(_poly_to_expr(d2, v), NEG_ONE))


def _probe(e, v, x0, sign):
    vals = []
    for i in range(11):
        h = 10.0 ** (-2 - i)
        x = x0 + sign * h
        try:
            y = _ev(e, {v: x})
        except Exception:
            y = None
        if y is not None and math.isfinite(y):
            vals.append(y)
    return vals


def _converged(vals):
    if len(vals) < 3:
        return None
    a, b, c = vals[-3], vals[-2], vals[-1]
    scale = max(1.0, abs(c))
    if abs(c - b) <= 1e-7 * scale and abs(b - a) <= 1e-6 * max(1.0, abs(b)):
        return c
    return None


def _diverged(vals):
    if len(vals) < 4:
        return None
    mags = [abs(x) for x in vals]
    if mags[-1] > 1e8 and mags[-2] > 1e7 and mags[-3] > 1e6:
        if all(mags[i] <= mags[i + 1] for i in range(len(mags) - 4, len(mags) - 1)):
            return math.inf if vals[-1] > 0 else -math.inf
    return None


def _limit_numeric(e, v, pt, direction):
    x0 = _try_float(pt)
    if x0 is None:
        return None
    sides = []
    if direction in ("both", "left"):
        sides.append(("left", _probe(e, v, x0, -1)))
    if direction in ("both", "right"):
        sides.append(("right", _probe(e, v, x0, 1)))
    results = []
    for name, vals in sides:
        if not vals:
            return None
        cv = _converged(vals)
        if cv is not None:
            results.append(("value", cv))
            continue
        dv = _diverged(vals)
        if dv is not None:
            results.append(("inf", dv))
            continue
        results.append(("none", None))
    if any(r[0] == "none" for r in results):
        return None
    if len(results) == 1:
        kind, val = results[0]
        if kind == "inf":
            return _mk_limit(None, val, "数值逼近（单侧）", "极限为无穷大。")
        ex = _recognize_number(val)
        note = "结果为数值近似。"
        if ex is not None and not isinstance(ex, Num):
            note = "结果为数值近似（识别为 " + pretty(ex) + "）。"
        return _mk_limit(ex, val, "数值逼近（单侧）", note)
    (k1, v1), (k2, v2) = results
    if k1 == "inf" and k2 == "inf" and v1 == v2:
        return _mk_limit(None, v1, "数值逼近", "极限为无穷大。")
    if k1 != "value" or k2 != "value":
        return None
    if abs(v1 - v2) > 1e-4 * max(1.0, abs(v1), abs(v2)):
        return None
    val = (v1 + v2) / 2
    ex = _recognize_number(val)
    note = "结果为数值近似。"
    return _mk_limit(ex, val, "数值逼近（左右取平均）", note)


def _looks_unbounded(e, v, pt):
    x0 = _try_float(pt)
    if x0 is None:
        return False
    for sgn in (-1, 1):
        if _diverged(_probe(e, v, x0, sgn)) is not None:
            return True
    return False


def _unwrap_for_limit(e):
    """把 ln / log / abs 一层层剥开，返回 (最内层表达式, 外层包装名字列表)。"""
    wraps = []
    cur = e
    while True:
        if isinstance(cur, AbsE):
            wraps.append("abs")
            cur = cur.arg
        elif isinstance(cur, Func) and cur.name in ("ln", "log"):
            wraps.append(cur.name)
            cur = cur.arg
        elif isinstance(cur, Func) and cur.name == "abs":
            wraps.append("abs")
            cur = cur.arg
        else:
            break
    if not wraps:
        return None, []
    return cur, wraps


def _apply_wraps(val, wraps):
    """已知内层极限数值，按包装顺序算外层；不可判时返回 None。"""
    cur = val
    for name in reversed(wraps):
        if name == "abs":
            cur = abs(cur)
        elif name in ("ln", "log"):
            if cur is None or math.isnan(cur):
                return None
            if math.isinf(cur):
                return math.inf if cur > 0 else None
            if cur == 0:
                return -math.inf
            if cur < 0:
                return None
            cur = math.log(cur) if name == "ln" else math.log10(cur)
    return cur


def _limit_finite(e, pt, direction, v):
    try:
        inner, wraps = _unwrap_for_limit(e)
        if inner is not None:
            sub = _limit_finite(inner, pt, direction, v)
            if sub["ok"] and sub["numeric"] is not None:
                val = _apply_wraps(sub["numeric"], wraps)
                if val is not None:
                    if math.isinf(val):
                        note = "内层极限为 " + ("+∞" if val > 0 else "0⁺") + "，复合后趋于 " + (
                            "+∞" if val > 0 else "−∞") + "。"
                        return _mk_limit(None, val, "先求内层极限，再按 " + "、".join(
                            reversed(wraps)) + " 的单调性判断", note)
                    num = val
                    return _mk_limit(_recognize_number(num), num,
                                     "先求内层极限，再代入 " + "、".join(reversed(wraps)), sub["note"])
        if isinstance(e, Pow):
            bv = _eval_allow_inf(e.base, v, pt)
            ev = _eval_allow_inf(e.exp, v, pt)
            if ev is None:
                sub = _limit_finite(e.exp, pt, direction, v)
                if sub["ok"] and sub["numeric"] is not None:
                    ev = sub["numeric"]
            if bv is None:
                sub = _limit_finite(e.base, pt, direction, v)
                if sub["ok"] and sub["numeric"] is not None:
                    bv = sub["numeric"]
            if ev is None and bv is not None and abs(bv - 1.0) < 1e-9 and _looks_unbounded(e.exp, v, pt):
                ev = math.inf
            if bv is not None and ev is not None and abs(bv - 1.0) < 1e-9 and math.isinf(ev):
                log_expr = mul(e.exp, func("ln", e.base))
                L = _limit_finite(log_expr, pt, direction, v)
                if L["ok"]:
                    if L["exact"] is not None:
                        res = pw(E, L["exact"])
                        num = _try_float(res)
                        if num is None and L["numeric"] is not None:
                            num = math.exp(L["numeric"])
                        return _mk_limit(
                            res, num, "对数变换（1^∞ 型）+ " + L["method"], L["note"]
                        )
                    if L["numeric"] is not None:
                        num = math.exp(L["numeric"])
                        return _mk_limit(
                            _recognize_number(num), num,
                            "对数变换（1^∞ 型）+ " + L["method"], "结果为数值近似。",
                        )
        y = _eval_point(e, v, pt)
        if y is not None:
            sub = subst_var(e, v, pt)
            exact = sub if not _contains_var(sub, v) else None
            return _mk_limit(exact, y, "直接代入", "")
        cancelled = _cancel_ratio(e, v)
        if cancelled is not None and cancelled != e:
            y = _eval_point(cancelled, v, pt)
            if y is not None:
                sub = subst_var(cancelled, v, pt)
                exact = sub if not _contains_var(sub, v) else None
                return _mk_limit(exact, y, "约去公因式后代入", "")
        cur = e
        used = False
        for _ in range(6):
            n, d = _num_den(cur)
            nv = _eval_allow_inf(n, v, pt)
            dv = _eval_allow_inf(d, v, pt)
            if nv is None or dv is None:
                break
            indet = False
            if abs(dv) < 1e-12 and abs(nv) < 1e-8:
                indet = True
            elif math.isinf(nv) and math.isinf(dv):
                indet = True
            elif abs(nv) > 1e6 and abs(dv) > 1e6:
                indet = True
            if not indet:
                break
            n2 = _diff(n, v)
            d2 = _diff(d, v)
            if is_zero(d2):
                break
            cur = mul(n2, pw(d2, NEG_ONE))
            used = True
        y = _eval_point(cur, v, pt)
        if y is not None:
            sub = subst_var(cur, v, pt)
            exact = sub if not _contains_var(sub, v) else None
            return _mk_limit(exact, y, "洛必达法则" if used else "化简后代入", "")
        res = _limit_numeric(e, v, pt, direction)
        if res is not None:
            return res
        if direction == "both":
            left = _limit_numeric(e, v, pt, "left")
            right = _limit_numeric(e, v, pt, "right")
            if left is not None and right is not None:
                lt = left.get("value_text") or "无法确定"
                rt = right.get("value_text") or "无法确定"
                return _fail_limit(
                    "左极限为 " + lt + "，右极限为 " + rt
                    + "，两者不相等，所以双侧极限不存在。"
                )
        return _fail_limit("无法确定该点的极限（可能不存在，或振荡）。")
    except (ZeroDivisionError, ValueError, OverflowError):
        return _fail_limit("计算该点极限时出现定义域问题。")
    except _NoIntegral:
        return _fail_limit("计算该点极限时积分子过程失败。")


def _limit_inf(e, sign, direction, v):
    tname = "__t"
    tv = Var(tname)
    try:
        e2 = subst_var(e, v, pw(tv, NEG_ONE))
    except Exception:
        return _fail_limit("无穷远极限的变量替换失败。")
    d2 = "right" if sign > 0 else "left"
    res = _limit_finite(e2, ZERO, d2, tname)
    if not res["ok"]:
        return res
    method = "令 t = 1/x 化为 t→0，再" + (res["method"] or "求解")
    res["method"] = method
    return res


_DIR_ALIASES = {
    "both": "both", "two-sided": "both", "twosided": "both", "": "both",
    None: "both", "center": "both",
    "right": "right", "+": "right", "+1": "right", "r": "right",
    "left": "left", "-": "left", "-1": "left", "l": "left",
}


def limit(e: Expr, point_text: str, direction: str = "both", var: str = "x") -> dict:
    key = direction.strip().lower() if isinstance(direction, str) else direction
    norm = _DIR_ALIASES.get(key)
    if norm is None:
        raise CalcError("方向只能是 both、left 或 right（也接受 +/- 等别名）")
    direction = norm
    pt, inf_sign = _parse_point(point_text)
    if inf_sign != 0:
        return _limit_inf(e, inf_sign, direction, var)
    return _limit_finite(e, pt, direction, var)


# ===========================================================================
# 泰勒展开
# ===========================================================================


def _as_fraction_if_num(ex):
    if isinstance(ex, Num):
        return ex.val
    return None


def taylor(e: Expr, point_text: str, order: int, var: str = "x") -> dict:
    """在给定点展开。系数尽量保留精确表达式（能化成有理数就给分数，含 π、e、√ 也照原样留着）。"""
    if not isinstance(order, int) or order < 0:
        raise CalcError("泰勒展开阶数必须是非负整数")
    pt, inf_sign = _parse_point(point_text)
    if inf_sign != 0 or pt is None:
        return {
            "ok": False,
            "result": None,
            "text": "",
            "note": "泰勒展开点必须是有限数。",
        }

    shift = Var(var) if is_zero(pt) else add(Var(var), mul(NEG_ONE, pt))
    coeffs = []
    cur = e
    approx = False
    for k in range(order + 1):
        val = subst_var(cur, var, pt)
        c = _as_fraction_if_num(val)
        if c is not None:
            coeffs.append(Num(c / Fraction(math.factorial(k))))
        else:
            ce = simplify(val)
            if _node_count(ce) > 400:
                return {
                    "ok": False,
                    "result": None,
                    "text": "",
                    "note": "第 " + str(k) + " 阶导数值展开后太复杂，放弃了（可以降阶或换个展开点试试）。",
                }
            approx = True
            coeffs.append(simplify(mul(ce, Num(Fraction(1, math.factorial(k))))))
        if k < order:
            cur = _diff(cur, var)

    terms = []
    texts = []
    for k, c in enumerate(coeffs):
        if is_zero(c):
            continue
        term = mul(c, pw(shift, Num(k)))
        terms.append(term)
        texts.append(pretty(term))
    result = add(*terms) if terms else ZERO
    text = ""
    for i, t in enumerate(texts):
        neg = t.startswith("−") or t.startswith("-")
        body = t[1:].lstrip() if neg else t
        if i == 0:
            text = ("−" if neg else "") + body
        else:
            text += (" − " if neg else " + ") + body
    if text:
        text += " + …"
    note = "在 " + var + " = " + pretty(pt) + " 处展开到 " + str(order) + " 阶（省略余项）。"
    if approx:
        note = note + " 系数里有 π、e、根式这类无法化成有理数的值，所以按原样保留，没有换成小数。"
    return {
        "ok": True,
        "result": result,
        "text": text,
        "note": note,
    }


# ===========================================================================
# 采样与数值求根
# ===========================================================================


def sample(e: Expr, xmin: float, xmax: float, n: int = 480, var: str = "x") -> list:
    if n < 2:
        n = 2
    if xmax < xmin:
        xmin, xmax = xmax, xmin
    out = []
    for i in range(n):
        x = xmin + (xmax - xmin) * i / (n - 1)
        try:
            y = _ev(e, {var: x})
        except Exception:
            y = None
        if y is not None and (math.isnan(y) or math.isinf(y)):
            y = None
        out.append((x, y))
    return out


def roots_numeric(e: Expr, xmin: float, xmax: float, var: str = "x") -> list:
    if xmax <= xmin:
        return []
    N = 1600
    pts = []
    for i in range(N + 1):
        x = xmin + (xmax - xmin) * i / N
        try:
            y = _ev(e, {var: x})
        except Exception:
            y = None
        if y is not None and (math.isnan(y) or math.isinf(y)):
            y = None
        pts.append((x, y))
    roots = []

    def bisect(a, b, fa, fb):
        for _ in range(100):
            m = (a + b) / 2
            try:
                fm = _ev(e, {var: m})
            except Exception:
                return None
            if fm is None or math.isnan(fm) or math.isinf(fm):
                return None
            if fm == 0:
                return m
            if (fa < 0) != (fm < 0):
                b, fb = m, fm
            else:
                a, fa = m, fm
        return (a + b) / 2

    for i in range(N):
        x0, y0 = pts[i]
        x1, y1 = pts[i + 1]
        if y0 is None or y1 is None:
            continue
        if y0 == 0:
            roots.append(x0)
            continue
        if y1 == 0:
            roots.append(x1)
            continue
        if (y0 < 0) != (y1 < 0):
            r = bisect(x0, x1, y0, y1)
            if r is not None:
                roots.append(r)
    # 偶重根探测：局部极小且贴近 0
    for i in range(1, N):
        y0 = pts[i - 1][1]
        y1 = pts[i][1]
        y2 = pts[i + 1][1]
        if y0 is None or y1 is None or y2 is None:
            continue
        if y1 == 0:
            continue
        if abs(y1) < 1e-4 and abs(y1) <= abs(y0) and abs(y1) <= abs(y2):
            a = pts[i - 1][0]
            b = pts[i + 1][0]
            best = pts[i][0]
            lo, hi = a, b
            for _ in range(200):
                m1 = lo + (hi - lo) / 3
                m2 = hi - (hi - lo) / 3
                try:
                    f1 = _ev(e, {var: m1})
                    f2 = _ev(e, {var: m2})
                except Exception:
                    break
                if f1 is None or f2 is None:
                    break
                if abs(f1) < abs(f2):
                    hi = m2
                    best = m1
                else:
                    lo = m1
                    best = m2
            try:
                fb = _ev(e, {var: best})
            except Exception:
                fb = None
            if fb is not None and abs(fb) < 1e-9:
                roots.append(best)
    roots.sort()
    span = abs(xmax - xmin)
    tol = max(1e-6, span * 1e-9)
    out = []
    for r in roots:
        if not out or abs(r - out[-1]) > tol:
            out.append(r)
    return out


# ===========================================================================
# 因式分解（有理式，做不出来原样返回）
# ===========================================================================


def _factor_poly_expr(p, v):
    """把有理系数多项式分解为一次/二次因式之积；做不出来返回 None。"""
    p = _poly_trim(p)
    if _poly_deg(p) < 1:
        return None
    lead = p[-1]
    monic = [c / lead for c in p]
    roots = []
    rem = monic
    guard = 0
    while _poly_deg(rem) >= 1:
        guard += 1
        if guard > 24:
            return None
        rt = _find_rational_root(rem)
        if rt is None:
            break
        q, _ = _poly_divmod(rem, [-rt, Fraction(1)])
        roots.append(rt)
        rem = _poly_trim(q)
    groups = []
    for rt in roots:
        for i, it in enumerate(groups):
            if it[0] == rt:
                groups[i] = (rt, it[1] + 1)
                break
        else:
            groups.append((rt, 1))
    facs = []
    for rt, m in groups:
        base = add(Var(v), Num(-rt))
        facs.append(base if m == 1 else pw(base, Num(m)))
    if _poly_deg(rem) == 1:
        rt = Fraction(-rem[0], rem[1])
        facs.append(add(Var(v), Num(-rt)))
    elif _poly_deg(rem) == 2:
        disc = rem[1] * rem[1] - 4 * rem[2] * rem[0]
        if disc >= 0:
            sq = _sqrt_fraction(disc)
            if sq is not None:
                r1 = (-rem[1] + sq) / 2
                r2 = (-rem[1] - sq) / 2
                facs.append(add(Var(v), Num(-r1)))
                facs.append(add(Var(v), Num(-r2)))
            else:
                facs.append(_poly_to_expr(rem, v))
        else:
            facs.append(_poly_to_expr(rem, v))
    elif _poly_deg(rem) > 2:
        facs.append(_poly_to_expr(rem, v))
    if not facs:
        return None
    if lead != 1:
        facs.insert(0, Num(lead))
    return mul(*facs)


def factor(e: Expr) -> Expr:
    names = _var_names(e)
    if len(names) != 1:
        return e
    v = next(iter(names))
    try:
        r = _to_ratio(e, v)
    except Exception:
        return e
    if r is None:
        return e
    n, d = r
    if len(n) > 12 or len(d) > 12:
        return e
    if len(n) == 1 and n[0] == 0:
        return ZERO
    fn = _factor_poly_expr(n, v)
    fd = _factor_poly_expr(d, v) if _poly_deg(d) >= 1 else None
    if fn is None and fd is None:
        return e
    num = fn if fn is not None else _poly_to_expr(n, v)
    if fd is None and _poly_deg(d) == 0:
        return num
    den = fd if fd is not None else _poly_to_expr(d, v)
    if _poly_deg(d) == 0 and d[0] == 1:
        return num
    return mul(num, pw(den, NEG_ONE))


# ===========================================================================
# 显示：pretty / latex
# ===========================================================================


def _pretty_num(n: Num) -> str:
    v = n.val
    if v.denominator == 1:
        s = str(abs(v.numerator))
        return ("−" + s) if v < 0 else s
    s = str(abs(v.numerator)) + "/" + str(v.denominator)
    return ("−" + s) if v < 0 else s


def _sup_text(s: str):
    out = []
    for ch in s:
        if ch in _SUP_CHARS:
            out.append(_SUP_CHARS[ch])
        else:
            return None
    return "".join(out)


def _wrap_pretty(b, prec=3):
    if isinstance(b, (Add, Mul)) or (isinstance(b, Num) and b.val < 0):
        return "(" + _pretty(b, 0) + ")"
    return _pretty(b, prec)


def _pretty_pow_abs(b, n) -> str:
    """b 的正数次幂，n 可以是 Fraction。"""
    base_s = _wrap_pretty(b, 4)
    if isinstance(n, Fraction):
        if n.denominator == 1:
            n = n.numerator
        elif n == Fraction(1, 2):
            return "√" + base_s
        elif n == Fraction(1, 3):
            return "∛" + base_s
        elif n == Fraction(1, 4):
            return "∜" + base_s
        else:
            return base_s + "^(" + _pretty_num(Num(n)) + ")"
    if n == 1:
        return base_s
    sup = _sup_text(str(n))
    if sup is None:
        return base_s + "^(" + str(n) + ")"
    return base_s + sup


def _pretty_pow(e) -> str:
    b = e.base
    ex = e.exp
    if isinstance(ex, Num):
        v = ex.val
        if v == 1:
            return _pretty(b, 3)
        if v.denominator == 1:
            n = int(v)
            if n < 0:
                return "1/" + _pretty_pow_abs(b, Fraction(-n))
            return _pretty_pow_abs(b, Fraction(n))
        if v == Fraction(1, 2):
            return "√" + _wrap_pretty(b, 4)
        return _pretty_pow_abs(b, v)
    ex_s = _pretty(ex, 0)
    sup = _sup_text(ex_s)
    if sup is not None:
        return _wrap_pretty(b, 4) + sup
    return _wrap_pretty(b, 4) + "^(" + ex_s + ")"


def _split_mul(e):
    coef = Fraction(1)
    num = []
    den = []
    for f in e.factors:
        if isinstance(f, Num):
            coef *= f.val
            continue
        if isinstance(f, Pow):
            b, ex = f.base, f.exp
        else:
            b, ex = f, ONE
        if isinstance(ex, Num) and ex.val < 0:
            den.append((b, Num(-ex.val)))
        else:
            num.append((b, ex))
    return coef, num, den


def _join_num(strs):
    if not strs:
        return "1"
    out = strs[0]
    for s in strs[1:]:
        prev = out[-1] if out else ""
        nxt = s[0] if s else ""
        if (prev.isdigit() or prev in "π" or prev in _SUP_CHARS.values()) and (
            nxt.isalpha() or nxt in "π√("
        ):
            out += s
        else:
            out += "·" + s
    return out


def _pretty_mul(e) -> str:
    coef, num, den = _split_mul(e)
    sign = coef < 0
    coef = abs(coef)
    num_strs = [_pretty(pw(b, ex), 2) for b, ex in num]
    den_strs = []
    if coef.denominator != 1:
        den_strs.append(str(coef.denominator))
    elif coef != 1:
        num_strs.insert(0, str(coef.numerator))
    for b, ex in den:
        den_strs.append(_pretty(pw(b, ex), 2))
    num_s = _join_num(num_strs)
    s = num_s
    if den_strs:
        s = num_s + "/" + _join_num(den_strs)
    return ("−" + s) if sign else s


def _split_sign(t):
    if isinstance(t, Num):
        if t.val < 0:
            return True, Num(-t.val)
        return False, t
    if isinstance(t, Mul) and t.factors and isinstance(t.factors[0], Num) and t.factors[0].val < 0:
        c = t.factors[0].val
        rest = t.factors[1:]
        mag = mul(Num(-c), *rest) if rest else Num(-c)
        return True, mag
    return False, t


def _pretty_add(e) -> str:
    parts = []
    for i, t in enumerate(e.terms):
        neg, mag = _split_sign(t)
        s = _pretty(mag, 1)
        if i == 0:
            parts.append(("−" if neg else "") + s)
        else:
            parts.append((" − " if neg else " + ") + s)
    return "".join(parts)


def _pretty(e, prec=0) -> str:
    if isinstance(e, Num):
        s = _pretty_num(e)
        p = 4
    elif isinstance(e, Var):
        s = e.name
        p = 4
    elif isinstance(e, Const):
        s = {"pi": "π", "e": "e", "inf": "∞"}.get(e.name, e.name)
        p = 4
    elif isinstance(e, Add):
        s = _pretty_add(e)
        p = 1
    elif isinstance(e, Mul):
        s = _pretty_mul(e)
        p = 2
    elif isinstance(e, Pow):
        s = _pretty_pow(e)
        p = 3
    elif isinstance(e, Func):
        if e.name == "ln" and isinstance(e.arg, AbsE):
            s = "ln" + _pretty(e.arg, 4)
        else:
            s = e.name + "(" + _pretty(e.arg, 0) + ")"
        p = 4
    elif isinstance(e, AbsE):
        s = "|" + _pretty(e.arg, 0) + "|"
        p = 4
    else:
        s = "?"
        p = 4
    if p < prec:
        return "(" + s + ")"
    return s


def pretty(e: Expr) -> str:
    return _pretty(e, 0)


def _latex_num(v: Fraction) -> str:
    if v.denominator == 1:
        return str(v.numerator)
    sign = "-" if v < 0 else ""
    a = abs(v)
    return sign + "\\frac{" + str(a.numerator) + "}{" + str(a.denominator) + "}"


def _latex_base(b) -> str:
    if isinstance(b, (Add, Mul)) or (isinstance(b, Num) and b.val < 0) or isinstance(b, Pow):
        return "\\left(" + _latex(b, 0) + "\\right)"
    return _latex(b, 0)


def _latex_pow_abs(b, n: Fraction) -> str:
    base_s = _latex_base(b)
    if n.denominator == 1:
        nn = int(n)
        if nn == 1:
            return base_s
        return base_s + "^{" + str(nn) + "}"
    if n == Fraction(1, 2):
        return "\\sqrt{" + _latex(b, 0) + "}"
    if n.numerator == 1:
        return "\\sqrt[" + str(n.denominator) + "]{" + _latex(b, 0) + "}"
    return base_s + "^{" + _latex_num(n) + "}"


def _latex_pow(e) -> str:
    b = e.base
    ex = e.exp
    if isinstance(ex, Num):
        v = ex.val
        if v == 1:
            return _latex(b, 3)
        if v.denominator == 1:
            n = int(v)
            if n < 0:
                return "\\frac{1}{" + _latex_pow_abs(b, Fraction(-n)) + "}"
            return _latex_pow_abs(b, Fraction(n))
        return _latex_pow_abs(b, v)
    return _latex_base(b) + "^{" + _latex(ex, 0) + "}"


def _latex_join(strs):
    if not strs:
        return "1"
    out = strs[0]
    for s in strs[1:]:
        prev = out[-1] if out else ""
        nxt = s[0] if s else ""
        out += " " + s
    return out


def _latex_mul(e) -> str:
    coef, num, den = _split_mul(e)
    sign = coef < 0
    coef = abs(coef)
    num_strs = [_latex(pw(b, ex), 2) for b, ex in num]
    den_strs = []
    if coef.denominator != 1:
        den_strs.append(str(coef.denominator))
    elif coef != 1:
        num_strs.insert(0, str(coef.numerator))
    for b, ex in den:
        den_strs.append(_latex(pw(b, ex), 2))
    num_s = _latex_join(num_strs)
    if den_strs:
        body = "\\frac{" + num_s + "}{" + _latex_join(den_strs) + "}"
    else:
        body = num_s
    return ("-" + body) if sign else body


def _latex_add(e) -> str:
    parts = []
    for i, t in enumerate(e.terms):
        neg, mag = _split_sign(t)
        s = _latex(mag, 1)
        if i == 0:
            parts.append(("-" if neg else "") + s)
        else:
            parts.append((" - " if neg else " + ") + s)
    return "".join(parts)


def _latex(e, prec=0) -> str:
    if isinstance(e, Num):
        s = _latex_num(e.val)
        p = 4
    elif isinstance(e, Var):
        s = e.name
        p = 4
    elif isinstance(e, Const):
        s = {"pi": "\\pi", "e": "e", "inf": "\\infty"}.get(e.name, e.name)
        p = 4
    elif isinstance(e, Add):
        s = _latex_add(e)
        p = 1
    elif isinstance(e, Mul):
        s = _latex_mul(e)
        p = 2
    elif isinstance(e, Pow):
        s = _latex_pow(e)
        p = 3
    elif isinstance(e, Func):
        if e.name == "ln" and isinstance(e.arg, AbsE):
            s = "\\ln" + _latex(e.arg, 4)
        else:
            s = "\\" + e.name + "\\left(" + _latex(e.arg, 0) + "\\right)"
        p = 4
    elif isinstance(e, AbsE):
        s = "\\left|" + _latex(e.arg, 0) + "\\right|"
        p = 4
    else:
        s = "?"
        p = 4
    if p < prec:
        return "\\left(" + s + "\\right)"
    return s


def latex(e: Expr) -> str:
    return _latex(e, 0)


def latex_of_value(text: str) -> str:
    if not isinstance(text, str):
        raise CalcError("上下限文本必须是字符串")
    try:
        e = parse(text)
    except CalcError:
        return text
    return latex(e)


# ---------------------------------------------------------------------------
# 模块初始化
# ---------------------------------------------------------------------------

_init_trig_table()
