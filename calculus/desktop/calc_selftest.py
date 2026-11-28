# -*- coding: utf-8 -*-
"""calc_core.py 的自测脚本。

运行：python calc_selftest.py
全部通过时打印 ALL PASS；任何一项失败都会打印输入、期望、实际。
"""

import math
import sys
import os

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import calc_core as C  # noqa: E402


PASSED = 0
FAILED = 0
FAILS = []


def ok(name, cond, detail=""):
    global PASSED, FAILED
    if cond:
        PASSED += 1
    else:
        FAILED += 1
        FAILS.append((name, detail))
        print("[FAIL] " + name)
        if detail:
            print("       " + detail.replace("\n", "\n       "))


def eq_expr(name, actual, expected):
    ok(name, actual == expected, "期望: " + C.pretty(expected) + "  实际: " + C.pretty(actual))


def eq_text(name, actual, expected):
    ok(name, actual == expected, "期望: " + repr(expected) + "  实际: " + repr(actual))


def num_eq(name, e1, e2, pts=None, tol=1e-8):
    """在若干点上数值比较两个表达式。"""
    if pts is None:
        pts = [0.37, 0.83, 1.29, 2.11, -0.73, 3.07]
    bad = []
    checked = 0
    for x in pts:
        try:
            y1 = C.evaluate(e1, {"x": x})
            y2 = C.evaluate(e2, {"x": x})
        except Exception:
            continue
        if not (math.isfinite(y1) and math.isfinite(y2)):
            continue
        checked += 1
        scale = max(1.0, abs(y1), abs(y2))
        if abs(y1 - y2) > tol * scale:
            bad.append((x, y1, y2))
    ok(name, checked >= 2 and not bad,
       "比较点不足或数值不符: checked=%d bad=%s" % (checked, bad[:3]))


def raises_calc_error(name, text, needle=""):
    try:
        C.parse(text)
    except C.CalcError as ex:
        ok(name, needle in str(ex), "错误信息为: " + str(ex))
        return
    except Exception as ex:  # noqa: BLE001
        ok(name, False, "抛出了非 CalcError 异常: " + repr(ex))
        return
    ok(name, False, "没有抛出异常: " + repr(text))


print("=" * 70)
print("第 1 组：解析")
print("=" * 70)

e = C.parse("\\frac{1}{2}x")
ok("1.1  \\frac{1}{2}x 解析为 x/2", C.pretty(e) == "x/2", "实际: " + C.pretty(e))
ok("1.2  x^{2} 显示为 x²", C.pretty(C.parse("x^{2}")) == "x²")
ok("1.3  \\sqrt[3]{x} 在 8 处等于 2",
   abs(C.evaluate(C.parse("\\sqrt[3]{x}"), {"x": 8.0}) - 2.0) < 1e-12)
ok("1.4  \\sin^2 x 在 π/2 处等于 1",
   abs(C.evaluate(C.parse("\\sin^2 x"), {"x": math.pi / 2}) - 1.0) < 1e-12)
ok("1.5  2\\pi x 在 x=1 处等于 2π",
   abs(C.evaluate(C.parse("2\\pi x"), {"x": 1.0}) - 2 * math.pi) < 1e-12)
ok("1.6  |x| 在 -3 处等于 3",
   abs(C.evaluate(C.parse("|x|"), {"x": -3.0}) - 3.0) < 1e-12)
num_eq("1.7  \\sin x 与 sin(x)", C.parse("\\sin x"), C.parse("sin(x)"))
num_eq("1.8  3 sin x 的隐式乘法", C.parse("3 sin x"), C.parse("3*sin(x)"))
raises_calc_error("1.9  没有写完的括号报中文错", "(x+1", "括号")
raises_calc_error("1.10 表达式不完整报中文错", "1+", "不完整")
raises_calc_error("1.11 不认识的函数报中文错", "\\foo x", "不认识")
raises_calc_error("1.12 空表达式报错", "   ", "空")

print("=" * 70)
print("第 2 组：求导")
print("=" * 70)

eq_expr("2.1  (x^3)' = 3x^2", C.derivative(C.parse("x^3")), C.parse("3x^2"))
eq_expr("2.2  (sin(x^2))' = 2x cos(x^2)",
        C.derivative(C.parse("\\sin(x^2)")), C.parse("2x\\cos(x^2)"))
eq_expr("2.3  (ln x)' = 1/x", C.derivative(C.parse("\\ln x")), C.parse("1/x"))
eq_expr("2.4  (x/(x+1))' = 1/(x+1)^2",
        C.derivative(C.parse("x/(x+1)")), C.parse("1/(x+1)^2"))
eq_expr("2.5  (sin x)'' = -sin x",
        C.derivative(C.parse("\\sin x"), order=2), C.parse("-\\sin x"))
eq_expr("2.6  (e^(2x))' = 2e^(2x)",
        C.derivative(C.parse("e^(2x)")), C.mul(C.num(2), C.parse("e^(2x)")))
eq_expr("2.7  (tan x)' = sec^2 x",
        C.derivative(C.parse("\\tan x")), C.parse("\\sec^2 x"))
eq_expr("2.8  (x ln x)' = ln x + 1",
        C.derivative(C.parse("x\\ln x")), C.parse("\\ln x + 1"))
# 三参位置调用（PC 端约定）
eq_expr("2.9  derivative(e, var, n) 位置传参",
        C.derivative(C.parse("x^4"), "x", 2), C.parse("12x^2"))

print("=" * 70)
print("第 3 组：不定积分")
print("=" * 70)


def integral_ok(name, text, expected=None, method_needle=""):
    r = C.integrate(C.parse(text))
    if not r["ok"]:
        ok(name, False, "积分失败: " + r["note"])
        return None
    if method_needle and method_needle not in r["method"]:
        ok(name + "（method）", False,
           "method=" + r["method"] + " 应包含 " + method_needle)
    else:
        ok(name, True)
    if expected is not None:
        num_eq(name + "（结果校验）", r["result"], C.parse(expected))
    # 求导回到被积函数
    d = C.derivative(r["result"])
    num_eq(name + "（求导还原）", d, C.parse(text), tol=1e-6)
    return r


r1 = C.integrate(C.parse("3x^2"))
eq_expr("3.1  ∫3x² dx = x³", r1["result"], C.parse("x^3"))
ok("3.1b ∫3x² 的 method 为中文", bool(r1["method"]) and "幂" in r1["method"], r1["method"])

r2 = C.integrate(C.parse("e^(2x)"))
eq_expr("3.2  ∫e^(2x) dx = e^(2x)/2", r2["result"], C.parse("e^(2x)/2"))

r3 = C.integrate(C.parse("1/x"))
eq_expr("3.3  ∫1/x dx = ln|x|", r3["result"], C.parse("\\ln|x|"))

r4 = C.integrate(C.parse("x e^x"))
eq_expr("3.4  ∫x e^x dx = (x-1)e^x", r4["result"], C.parse("(x-1)e^x"))

r5 = C.integrate(C.parse("1/(x^2-1)"))
ok("3.5  ∫1/(x²-1) dx 成功", r5["ok"], r5["note"])
if r5["ok"]:
    ok("3.5b 使用部分分式", "部分分式" in r5["method"], r5["method"])
    num_eq("3.5c 部分分式结果求导还原", C.derivative(r5["result"]),
           C.parse("1/(x^2-1)"), pts=[0.0, 0.4, 1.7, 2.3])

r6 = C.integrate(C.parse("e^(-x^2)"))
ok("3.6  ∫e^(-x²) dx 返回 ok=False", r6["ok"] is False)
ok("3.6b note 提到「没有初等原函数」", "没有初等原函数" in r6["note"], r6["note"])
ok("3.6c result 为 None", r6["result"] is None)
ok("3.6d 结果字典键齐全",
   all(k in r6 for k in ("ok", "result", "method", "note")))

integral_ok("3.7  ∫sin(2x) dx", "\\sin(2x)", "-\\cos(2x)/2")
integral_ok("3.8  ∫sec²x dx", "\\sec^2 x", "\\tan x")
r9 = C.integrate(C.parse("\\sqrt(2x+1)"))
ok("3.9  ∫√(2x+1) dx 成功", r9["ok"], r9["note"])
if r9["ok"]:
    num_eq("3.9b ∫√(2x+1) 求导还原", C.derivative(r9["result"]),
           C.parse("\\sqrt(2x+1)"), pts=[0.0, 1.0, 2.5])
integral_ok("3.10 ∫ln x dx", "\\ln x", "x\\ln x - x")
integral_ok("3.11 ∫x³ln x dx", "x^3\\ln x")
integral_ok("3.12 ∫x²e^x dx", "x^2 e^x", "e^x(x^2-2x+2)")
integral_ok("3.13 ∫x²sin(3x) dx", "x^2\\sin(3x)")
integral_ok("3.14 ∫2x cos(x²) dx", "2x\\cos(x^2)", "\\sin(x^2)")

print("=" * 70)
print("第 4 组：定积分")
print("=" * 70)

d1 = C.definite(C.parse("x^2"), "0", "1")
ok("4.1  ∫₀¹x²dx 成功", d1["ok"])
ok("4.1b 精确值 1/3", d1["exact"] == C.num(C.Fraction(1, 3)) if hasattr(C, "Fraction") else str(d1["exact"]) == "1/3",
   "实际: " + repr(d1["exact"]))
ok("4.1c 数值 1/3", abs(d1["numeric"] - 1 / 3) < 1e-12, d1["numeric"])

d2 = C.definite(C.parse("\\sin x"), "0", "\\pi")
ok("4.2  ∫₀^π sin x dx = 2", d2["ok"] and abs(d2["numeric"] - 2.0) < 1e-12,
   "numeric=" + repr(d2["numeric"]))

d3 = C.definite(C.parse("e^(-x^2)"), "0", "1")
ok("4.3  ∫₀¹e^(-x²)dx 成功", d3["ok"])
ok("4.3b 数值误差 < 1e-9",
   d3["ok"] and abs(d3["numeric"] - 0.7468241328124271) < 1e-9,
   "numeric=" + repr(d3["numeric"]))
ok("4.3c 给出数值近似说明", "数值" in d3["note"] or "数值" in d3["method"],
   d3["note"] + " | " + d3["method"])

d4 = C.definite(C.parse("\\sin x"), "0", "\\pi/2")
ok("4.4  ∫₀^(π/2) sin x dx = 1", d4["ok"] and abs(d4["numeric"] - 1.0) < 1e-12)
ok("4.5  定积分结果键齐全",
   all(k in d1 for k in ("ok", "exact", "numeric", "value_text", "method", "note")))

print("=" * 70)
print("第 5 组：极限")
print("=" * 70)

l1 = C.limit(C.parse("(x^2-1)/(x-1)"), "1")
ok("5.1  lim (x²-1)/(x-1) = 2", l1["ok"] and abs(l1["numeric"] - 2.0) < 1e-12,
   l1["value_text"] + " | " + l1["note"])

l2 = C.limit(C.parse("\\sin x/x"), "0")
ok("5.2  lim sin x/x = 1", l2["ok"] and abs(l2["numeric"] - 1.0) < 1e-12)

l3 = C.limit(C.parse("(1+1/x)^x"), "\\infty")
ok("5.3  lim (1+1/x)^x = e",
   l3["ok"] and l3["numeric"] is not None and abs(l3["numeric"] - math.e) < 1e-6,
   l3["value_text"] + " | " + l3["note"])

l4 = C.limit(C.parse("(3x^2+2)/(x^2-1)"), "\\infty")
ok("5.4  lim (3x²+2)/(x²-1) = 3",
   l4["ok"] and abs(l4["numeric"] - 3.0) < 1e-9)

l5 = C.limit(C.parse("\\sin x/x"), "0", direction="right")
ok("5.5  方向别名 right", l5["ok"] and abs(l5["numeric"] - 1.0) < 1e-9)
l6 = C.limit(C.parse("\\sin x/x"), "0", direction="")
ok("5.6  方向别名 空字符串=双侧", l6["ok"] and abs(l6["numeric"] - 1.0) < 1e-9)
l7 = C.limit(C.parse("1/x"), "0", direction="+")
ok("5.7  方向别名 +=右极限且为 +∞",
   l7["ok"] and l7["numeric"] is not None and math.isinf(l7["numeric"]) and l7["numeric"] > 0,
   str(l7["numeric"]))
ok("5.8  极限结果键齐全",
   all(k in l1 for k in ("ok", "exact", "numeric", "value_text", "method", "note")))
ok("5.9  数值字段是 float 或 None",
   (l1["numeric"] is None or isinstance(l1["numeric"], float))
   and (l3["exact"] is None or isinstance(l3["exact"], C.Expr)))

print("=" * 70)
print("第 6 组：泰勒展开")
print("=" * 70)

t1 = C.taylor(C.parse("e^x"), "0", 4)
ok("6.1  e^x 在 0 点 4 阶成功", t1["ok"])
num_eq("6.1b 展开式系数正确", t1["result"],
       C.parse("1 + x + x^2/2 + x^3/6 + x^4/24"))
ok("6.1c text 含 1 + x + x²/2 + x³/6 + x⁴/24",
   "1 + x + x²/2 + x³/6 + x⁴/24" in t1["text"], t1["text"])
ok("6.2  结果键齐全", all(k in t1 for k in ("ok", "result", "text", "note")))

t2 = C.taylor(C.parse("\\sin x"), "0", 5)
num_eq("6.3  sin x 5 阶", t2["result"], C.parse("x - x^3/6 + x^5/120"))

t3 = C.taylor(C.parse("\\cos x"), "0", 4)
num_eq("6.4  cos x 4 阶", t3["result"], C.parse("1 - x^2/2 + x^4/24"))

t4 = C.taylor(C.parse("\\ln(1+x)"), "0", 4)
num_eq("6.5  ln(1+x) 4 阶", t4["result"], C.parse("x - x^2/2 + x^3/3 - x^4/4"))

t5 = C.taylor(C.parse("1/(1-x)"), "0", 4)
num_eq("6.6  1/(1-x) 4 阶", t5["result"], C.parse("1 + x + x^2 + x^3 + x^4"))

t6 = C.taylor(C.parse("e^x"), "1", 3)
num_eq("6.7  e^x 在 1 点 3 阶", t6["result"],
       C.parse("e*(1 + (x-1) + (x-1)^2/2 + (x-1)^3/6)"), tol=1e-7)

print("=" * 70)
print("第 7 组：求值与采样")
print("=" * 70)

ok("7.1  sin(π/6) = 0.5",
   abs(C.evaluate(C.parse("\\sin(\\pi/6)"), {}) - 0.5) < 1e-12)
ok("7.2  evaluate 支持多变量",
   abs(C.evaluate(C.parse("a x^2"), {"a": 2.0, "x": 3.0}) - 18.0) < 1e-12)

pts = C.sample(C.parse("1/x"), -1, 1, 5)
ok("7.3  sample 返回 5 个点", len(pts) == 5, str(len(pts)))
mid = [p for p in pts if abs(p[0]) < 1e-12]
ok("7.4  1/x 在 x=0 处为 None", len(mid) == 1 and mid[0][1] is None, str(mid))
ok("7.5  sample 其它点有值",
   all(y is not None for x, y in pts if abs(x) > 1e-12))

roots = C.roots_numeric(C.parse("x^2-1"), -2, 2)
ok("7.6  x²-1 的根为 -1、1",
   len(roots) == 2 and abs(roots[0] + 1) < 1e-6 and abs(roots[1] - 1) < 1e-6,
   str(roots))
roots2 = C.roots_numeric(C.parse("\\sin x"), -4, 4)
ok("7.7  sin x 在 [-4,4] 的根含 -π、0、π",
   len(roots2) == 3 and abs(roots2[0] + math.pi) < 1e-6
   and abs(roots2[1]) < 1e-9 and abs(roots2[2] - math.pi) < 1e-6,
   str(roots2))

print("=" * 70)
print("第 8 组：pretty / latex")
print("=" * 70)

ok("8.1  pretty(x^2) = x²", C.pretty(C.parse("x^2")) == "x²")
ok("8.2  pretty(e^x) = eˣ", C.pretty(C.parse("e^x")) == "eˣ")
ok("8.3  pretty 用 π", C.pretty(C.parse("\\pi")) == "π")
ok("8.4  pretty 负号用 −",
   C.pretty(C.parse("-x")) == "−x", C.pretty(C.parse("-x")))
ok("8.5  latex(sin x) 含 \\sin\\left(x\\right)",
   "\\sin\\left(x\\right)" in C.latex(C.parse("\\sin x")),
   C.latex(C.parse("\\sin x")))
ok("8.6  latex(3/4) = \\frac{3}{4}",
   C.latex(C.num(C.Fraction(3, 4))) == "\\frac{3}{4}",
   C.latex(C.num(C.Fraction(3, 4))))

roundtrip_cases = [
    "\\frac{x^2+1}{2x-3}", "e^{-x^2}", "\\sqrt{x+1}", "|x-1|",
    "x^3\\ln x", "2\\pi x", "\\sin^2 x", "\\sqrt[3]{x}",
    "-x^2+3x-1", "1/(x+1)^2", "(x-1)e^x", "\\frac{e^{2x}}{2}",
    "\\tan x", "\\frac{\\pi}{2}",
]
for s in roundtrip_cases:
    e = C.parse(s)
    l = C.latex(e)
    try:
        e2 = C.parse(l)
    except Exception as ex:  # noqa: BLE001
        ok("8.7 LaTeX 回环 " + s, False, "重新解析失败: " + repr(ex) + " latex=" + l)
        continue
    num_eq("8.7 LaTeX 回环 " + s, e, e2, tol=1e-9)

ok("8.8  pretty 对函数不抛异常", bool(C.pretty(C.parse("\\sin(x)+\\cos(x)"))))
ok("8.9  latex 对函数不抛异常", bool(C.latex(C.parse("\\sqrt{x}+e^x"))))
ok("8.10 latex_of_value(3/4)", C.latex_of_value("3/4") == "\\frac{3}{4}")
ok("8.11 latex_of_value(-1.5)", C.latex_of_value("-1.5") == "-\\frac{3}{2}")
ok("8.12 latex_of_value(\\pi/2)", C.latex_of_value("\\pi/2") == "\\frac{\\pi}{2}")

print("=" * 70)
print("附加：积分结果求导还原（d/dx ∫f dx == f）")
print("=" * 70)

check_funcs = [
    "3x^2 - 2x + 5", "e^(3x+1)", "1/(2x+1)", "\\sin(3x)",
    "\\cos(2x)", "x^2 e^x", "x\\ln x", "1/(x^2+1)",
    "\\sqrt(x+2)", "\\sec^2(2x)", "(x^2+1)^2",
]
for f in check_funcs:
    r = C.integrate(C.parse(f))
    if not r["ok"]:
        ok("附加 ∫" + f, False, "积分失败: " + r["note"])
        continue
    d = C.derivative(r["result"])
    num_eq("附加 d/dx ∫(" + f + ")dx == " + f, d, C.parse(f), tol=1e-6)

# 数值积分精度
d = C.definite(C.parse("e^(-x^2)"), "0", "1")
ok("附加 ∫₀¹e^(-x²)dx 误差 < 1e-9",
   d["ok"] and abs(d["numeric"] - 0.7468241328124271) < 1e-9,
   repr(d["numeric"]))

# 反例：不可积时绝不能编造
for bad in ("e^(-x^2)", "\\sin(x^2)"):
    r = C.integrate(C.parse(bad))
    ok("附加 " + bad + " 不编造结果",
       r["ok"] is False and r["result"] is None and "初等原函数" in r["note"],
       str(r["note"]))

print("=" * 70)
print("第 9 组：回归（反三角积分 / 双侧极限提示 / 化简）")
print("=" * 70)

r = C.integrate(C.parse("1/(x^2+1)"))
ok("9.1  ∫1/(x²+1)dx = atan(x)", r["ok"] and C.pretty(r["result"]) == "atan(x)",
   r["note"] if not r["ok"] else C.pretty(r["result"]))
if r["ok"]:
    num_eq("9.1b atan 结果求导还原", C.derivative(r["result"]),
           C.parse("1/(x^2+1)"))
r = C.integrate(C.parse("1/(x^2+4)"))
ok("9.2  ∫1/(x²+4)dx = atan(x/2)/2",
   r["ok"] and C.pretty(r["result"]) == "atan(x/2)/2",
   r["note"] if not r["ok"] else C.pretty(r["result"]))

l = C.limit(C.parse("1/x"), "0", "both")
ok("9.3  双侧极限失败的 note 非空且说明左右极限",
   l["ok"] is False and "左极限" in l["note"] and "不存在" in l["note"],
   repr(l["note"]))

d = C.definite(C.parse("1/x"), "1", "e")
ok("9.4  ∫₁^e dx/x 的 value_text 化简为 1",
   d["ok"] and d["value_text"] == "1", repr(d["value_text"]))

ok("9.5  simplify 约去公因式 (x²−1)/(x−1) = x+1",
   C.pretty(C.simplify(C.parse("(x^2-1)/(x-1)"))) == "x + 1",
   C.pretty(C.simplify(C.parse("(x^2-1)/(x-1)"))))
ok("9.6  simplify 通分 1/x+1/(x+1)",
   C.pretty(C.simplify(C.parse("1/x + 1/(x+1)"))) == "(2x + 1)/(x² + x)",
   C.pretty(C.simplify(C.parse("1/x + 1/(x+1)"))))
ok("9.7  \abs{x-2} 可解析且 latex 回环",
   C.pretty(C.parse(C.latex(C.parse("\\abs{x-2}")))) == "|x − 2|",
   C.latex(C.parse("\\abs{x-2}")))

print("=" * 70)
print("第 10 组：定积分奇点检测（发散 / 瑕点收敛 / 定义域）")
print("=" * 70)

diverge_cases = [
    ("10.1  1/x² 在 [-1,1] 判发散", "1/x^2", "-1", "1", "x = 0"),
    ("10.2  1/x 在 [-1,1] 判发散", "1/x", "-1", "1", "x = 0"),
    ("10.3  1/(x²−1) 在 [0,2] 判发散", "1/(x^2-1)", "0", "2", "x = 1"),
    ("10.4  1/x 在 [0,1] 端点发散", "1/x", "0", "1", "x = 0"),
    ("10.5  1/(x−1) 在 [1,2] 端点发散", "1/(x-1)", "1", "2", "x = 1"),
]
for name, expr, a, b, where in diverge_cases:
    d = C.definite(C.parse(expr), a, b)
    ok(name, d["ok"] is False and d["numeric"] is None
       and where in d["note"] and "发散" in d["note"],
       "实际: " + repr(d["note"]))

d = C.definite(C.parse("1/x"), "1", "-1")
ok("10.6  反向上下限也能识别内部奇点",
   d["ok"] is False and "发散" in d["note"], repr(d["note"]))

d = C.definite(C.parse("ln(x)"), "0", "1")
ok("10.7  ln x 在 [0,1] 端点瑕点收敛，结果 -1",
   d["ok"] and d["numeric"] is not None and abs(d["numeric"] + 1.0) < 1e-9
   and "瑕点" in d["note"], repr(d))

d = C.definite(C.parse("1/sqrt(x)"), "0", "1")
ok("10.8  1/√x 在 [0,1] 端点瑕点收敛，结果 2",
   d["ok"] and d["numeric"] is not None and abs(d["numeric"] - 2.0) < 1e-9
   and "瑕点" in d["note"], repr(d))

d = C.definite(C.parse("1/sqrt(1-x^2)"), "-1", "1")
ok("10.9  1/√(1−x²) 在 [-1,1] 收敛，结果 π",
   d["ok"] and d["numeric"] is not None and abs(d["numeric"] - math.pi) < 1e-9
   and "瑕点" in d["note"], repr(d))

d = C.definite(C.parse("tan(x)"), "0", "2")
ok("10.10 tan x 在 [0,2] 识别 x=π/2 奇点并判发散",
   d["ok"] is False and "π/2" in d["note"] and "发散" in d["note"],
   repr(d["note"]))

d = C.definite(C.parse("sqrt(x)"), "-1", "1")
ok("10.11 sqrt(x) 在 [-1,1] 判定义域问题",
   d["ok"] is False and "没有定义" in d["note"], repr(d["note"]))

d = C.definite(C.parse("sin(x)/x"), "-1", "1")
ok("10.12 sin(x)/x 的可去奇点 x=0 被修补，数值 ≈ 1.892166",
   d["ok"] and d["numeric"] is not None
   and abs(d["numeric"] - 1.892166140734366) < 1e-6, repr(d))

r = C.integrate(C.parse("1/sqrt(1-4x^2)"))
ok("10.13  ∫1/√(1−4x²)dx = asin(2x)/2",
   r["ok"] and C.pretty(r["result"]) == "asin(2x)/2",
   r["note"] if not r["ok"] else C.pretty(r["result"]))
if r["ok"]:
    num_eq("10.13b asin(2x)/2 求导还原", C.derivative(r["result"]),
           C.parse("1/sqrt(1-4x^2)"),
           pts=[0.11, 0.23, 0.37, -0.13, -0.29], tol=1e-6)

d = C.definite(C.parse("1/sqrt(1-4x^2)"), "-0.5", "0.5")
ok("10.14  ∫_{-1/2}^{1/2} 1/√(1−4x²)dx = π/2",
   d["ok"] and d["numeric"] is not None and abs(d["numeric"] - math.pi / 2) < 1e-9
   and "瑕点" in d["note"], repr(d))

print("=" * 70)
print("第 11 组：无穷限积分收敛性 / 内部瑕点拆分")
print("=" * 70)

d = C.definite(C.parse("1/x"), "1", "inf")
ok("11.1  ∫_1^∞ 1/x dx 判发散",
   d["ok"] is False and d["numeric"] is None
   and "发散" in d["note"] and "+∞" in d["note"], repr(d["note"]))

d = C.definite(C.parse("1/x^2"), "1", "inf")
ok("11.2  ∫_1^∞ 1/x² dx 收敛，= 1",
   d["ok"] and d["numeric"] is not None and abs(d["numeric"] - 1.0) < 1e-8
   and d["value_text"] == "1", repr(d))

d = C.definite(C.parse("1/sqrt{x}"), "0", "inf")
ok("11.3  ∫_0^∞ 1/√x dx 判发散",
   d["ok"] is False and "发散" in d["note"], repr(d["note"]))

d = C.definite(C.parse("x"), "-inf", "inf")
ok("11.4  ∫_{-∞}^{∞} x dx 判发散",
   d["ok"] is False and d["numeric"] is None and "发散" in d["note"],
   repr(d["note"]))

d = C.definite(C.parse("1/(1+x^2)"), "-inf", "inf")
ok("11.5  ∫_{-∞}^{∞} 1/(1+x²) dx 收敛，= π",
   d["ok"] and d["exact"] is not None and d["numeric"] is not None
   and abs(d["numeric"] - math.pi) < 1e-12 and d["value_text"].startswith("π"),
   repr(d))

d = C.definite(C.parse("e^(-x)"), "0", "inf")
ok("11.6  ∫_0^∞ e^{−x} dx 收敛，= 1",
   d["ok"] and d["numeric"] is not None and abs(d["numeric"] - 1.0) < 1e-9
   and d["value_text"] == "1", repr(d))

d = C.definite(C.parse("1/sqrt{abs(x)}"), "-1", "1")
ok("11.7  ∫_{-1}^1 1/√|x| dx 内部瑕点收敛，= 4",
   d["ok"] and d["numeric"] is not None and abs(d["numeric"] - 4.0) < 1e-6
   and "瑕点" in d["note"] and "收敛" in d["note"], repr(d))

d = C.definite(C.parse("1/x^2"), "0", "inf")
ok("11.8  ∫_0^∞ 1/x² dx 因 x=0 端点发散而失败",
   d["ok"] is False and "x = 0" in d["note"] and "发散" in d["note"],
   repr(d["note"]))

d = C.definite(C.parse("1/sqrt{abs(x-1)}"), "0", "2")
ok("11.9  ∫_0^2 1/√|x−1| dx 内部瑕点拆分，≈ 4",
   d["ok"] and d["numeric"] is not None and abs(d["numeric"] - 4.0) < 1e-7
   and "瑕点" in d["note"] and "收敛" in d["note"], repr(d))

print()
print("=" * 70)
if FAILED == 0:
    print("ALL PASS  （共 %d 项断言全部通过）" % PASSED)
else:
    print("FAILED %d / %d 项，通过 %d 项" % (FAILED, FAILED + PASSED, PASSED))
    for name, detail in FAILS:
        print("  - " + name)
        if detail:
            print("    " + detail.replace("\n", "\n    "))
    sys.exit(1)
