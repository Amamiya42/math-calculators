# -*- coding: utf-8 -*-
"""桌面版公式显示：把数学文本渲染成 PNG 图片。

用 matplotlib 的 mathtext 引擎（纯 Python、不需外部 LaTeX 进程），
渲染失败时返回 None，调用方回退到纯文本显示。
"""
import io
import threading

_lock = threading.Lock()
_cache = {}
_mpl_state = None

# Unicode 上标 -> 普通字符
_SUP = {
    "⁰": "0", "¹": "1", "²": "2", "³": "3", "⁴": "4", "⁵": "5",
    "⁶": "6", "⁷": "7", "⁸": "8", "⁹": "9", "⁺": "+", "⁻": "-",
    "ⁿ": "n", "ⁱ": "i", "ᵃ": "a", "ᵇ": "b", "ᵏ": "k", "ᵐ": "m",
}

# Unicode 下标 -> 普通字符
_SUB = {
    "₀": "0", "₁": "1", "₂": "2", "₃": "3", "₄": "4", "₅": "5",
    "₆": "6", "₇": "7", "₈": "8", "₉": "9", "₊": "+", "₋": "-",
    "ₙ": "n", "ₓ": "x", "ₖ": "k", "ₘ": "m", "ₐ": "a", "ᵢ": "i",
}

# Unicode 数学符号 -> LaTeX 命令
_SYMBOLS = {
    "∫": r"\int", "∬": r"\iint", "∭": r"\iiint", "∑": r"\sum", "∏": r"\prod",
    "√": r"\sqrt", "π": r"\pi", "∞": r"\infty", "→": r"\to", "←": r"\leftarrow",
    "≤": r"\le", "≥": r"\ge", "≠": r"\ne", "≈": r"\approx", "×": r"\times",
    "·": r"\cdot", "−": "-", "±": r"\pm", "∓": r"\mp", "∈": r"\in", "∉": r"\notin",
    "⊂": r"\subset", "⊆": r"\subseteq", "∪": r"\cup", "∩": r"\cap", "∀": r"\forall",
    "∃": r"\exists", "∇": r"\nabla", "∂": r"\partial", "λ": r"\lambda",
    "α": r"\alpha", "β": r"\beta", "γ": r"\gamma", "δ": r"\delta", "ε": r"\epsilon",
    "ζ": r"\zeta", "η": r"\eta", "θ": r"\theta", "κ": r"\kappa", "μ": r"\mu",
    "ν": r"\nu", "ξ": r"\xi", "ρ": r"\rho", "σ": r"\sigma", "τ": r"\tau",
    "φ": r"\phi", "χ": r"\chi", "ψ": r"\psi", "ω": r"\omega", "Γ": r"\Gamma",
    "Δ": r"\Delta", "Θ": r"\Theta", "Λ": r"\Lambda", "Ξ": r"\Xi", "Π": r"\Pi",
    "Σ": r"\Sigma", "Φ": r"\Phi", "Ψ": r"\Psi", "Ω": r"\Omega", "…": r"\ldots",
    "⋯": r"\cdots", "∅": r"\emptyset", "∠": r"\angle", "⊥": r"\perp", "∥": r"\parallel",
}

# 函数名 -> 正体命令（避免被排成斜体连写）
_FUNCS = {
    "sin": r"\sin", "cos": r"\cos", "tan": r"\tan", "cot": r"\cot", "sec": r"\sec",
    "csc": r"\csc", "arcsin": r"\arcsin", "arccos": r"\arccos", "arctan": r"\arctan",
    "sinh": r"\sinh", "cosh": r"\cosh", "tanh": r"\tanh", "ln": r"\ln",
    "log": r"\log", "lg": r"\lg", "exp": r"\exp", "lim": r"\lim", "max": r"\max",
    "min": r"\min", "sup": r"\sup", "inf": r"\inf", "det": r"\det", "tr": r"\operatorname{tr}",
    "rank": r"\operatorname{rank}", "dim": r"\dim", "ker": r"\ker", "deg": r"\deg",
    "gcd": r"\gcd", "lcm": r"\operatorname{lcm}",
}

_CJK = None


def _has_cjk(s):
    for ch in s:
        if "\u4e00" <= ch <= "\u9fff" or "\u3000" <= ch <= "\u303f":
            return True
    return False


def unicode_to_latex(text):
    """把程序里拼出来的 Unicode 数学串转成 mathtext 能认的 LaTeX；不行返回 None。"""
    if text is None:
        return None
    s = str(text).strip()
    if not s:
        return None
    if _has_cjk(s):
        return None
    # 上标字符 -> ^{...}
    def _sup(m):
        out = ""
        for ch in m.group(0):
            out += _SUP.get(ch, ch)
        return "^{" + out + "}"
    import re
    s = re.sub(r"[%s]+" % "".join(_SUP.keys()), _sup, s)
    # 下标字符 -> _{...}
    def _sub(m):
        out = ""
        for ch in m.group(0):
            out += _SUB.get(ch, ch)
        return "_{" + out + "}"
    s = re.sub(r"[%s]+" % "".join(_SUB.keys()), _sub, s)
    # 符号
    for k, v in _SYMBOLS.items():
        s = s.replace(k, v)
    # 函数名（前后不是字母，避免误伤）
    for k, v in sorted(_FUNCS.items(), key=lambda kv: -len(kv[0])):
        s = re.sub(r"(?<![A-Za-z\\])%s(?![A-Za-z])" % re.escape(k),
                   lambda m, _v=v: _v, s)
    # 纯数字分式 a/b（只处理数字，避免动 d/dx 这类）
    s = re.sub(r"(?<![\d.])(-?\d+(?:\.\d+)?)/(\d+(?:\.\d+)?)(?![\d.])",
               lambda m: r"\frac{%s}{%s}" % (m.group(1), m.group(2)), s)
    # 括号包的数字分式 (a/b)
    s = re.sub(r"\((-?\d+(?:\.\d+)?)/(\d+(?:\.\d+)?)\)",
               lambda m: r"\frac{%s}{%s}" % (m.group(1), m.group(2)), s)
    # 字母幂次分式 x^{3}/3、x^3/3 -> \frac{x^{3}}{3}
    s = re.sub(r"([A-Za-z](?:\^\{[^}]*\}|\^\d)?)\s*/\s*(\d+(?:\.\d+)?)",
               lambda m: r"\frac{%s}{%s}" % (m.group(1), m.group(2)), s)
    return s


def _mathtext():
    global _mpl_state
    if _mpl_state is None:
        try:
            import matplotlib
            matplotlib.use("Agg")
            matplotlib.rcParams["savefig.facecolor"] = "none"
            matplotlib.rcParams["savefig.edgecolor"] = "none"
            matplotlib.rcParams["savefig.transparent"] = True
            from matplotlib import mathtext  # noqa: F401
            _mpl_state = True
        except Exception:
            _mpl_state = False
    return _mpl_state


def png_for(latex, fontsize=19.0, dpi=200, color="#1E1C18"):
    """渲染 LaTeX 数学式（不含 $ 定界符）为 PNG bytes；失败返回 None。"""
    if not latex:
        return None
    key = (latex, round(float(fontsize), 2), int(dpi), color)
    with _lock:
        if key in _cache:
            return _cache[key]
    data = None
    if _mathtext():
        try:
            from matplotlib import mathtext
            from matplotlib.font_manager import FontProperties
            buf = io.BytesIO()
            prop = FontProperties(size=float(fontsize))
            mathtext.math_to_image("$%s$" % latex, buf, prop=prop, dpi=int(dpi),
                                   format="png", color=color)
            data = buf.getvalue()
        except Exception:
            data = None
    with _lock:
        _cache[key] = data
    return data
