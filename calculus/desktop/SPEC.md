# 内核契约（calc_core.py）

桌面版微积分计算器。UI 只通过本文件的公共函数与内核交互，不直接改表达式树。

## 文件

- `calc_core.py` —— 全部数学逻辑，零第三方依赖（只用标准库：fractions、math、re、decimal）。
- `calc_selftest.py` —— 自测脚本，`python calc_selftest.py` 打印 `ALL PASS` 或失败项。

## 异常

```python
class CalcError(Exception):
    """消息必须是中文、面向用户，例如「没有写完的括号」「不认识的函数 \foo」。"""
```

## 表达式对象

`Expr` 视为不可变值对象，外部只要求能比较、能交给下面的函数；内部结构自定。
矩阵/复数不需要支持。变量默认 `x`，参数（`a`、`b`、`n` 等）可作符号常量参与运算。

## 公共 API

```python
parse(text: str, var: str = "x") -> Expr
    # 接受 LaTeX 与普通写法混排：
    #   \frac{1}{x}、\dfrac{x+1}{2}、\sqrt{x}、\sqrt[3]{x}、x^{2}、\sin x、\sin(x)、
    #   \ln x、\log x、\exp x、e^x、\pi、\cdot、\times、\div、\left( \right)、
    #   \lim? 不需要（极限走 limit() 的 point 参数）、
    #   普通写法：x^2、sin(x)、e^(-x)、2x、3 sin x（隐式乘）、|x|（绝对值）
    # 支持隐式乘法：2x、3(x+1)、x\sin x、2\pi x
    # 报错用 CalcError，消息中文。

latex(e: Expr) -> str          # 可复制进 LaTeX 文档的源码
pretty(e: Expr) -> str         # 单行 Unicode 漂亮写法，给结果区大字用
    # 例：x^2 → x²，\frac{a}{b} → a/b（必要时加括号），π → π，√(x) → √x，
    #     e^x → eˣ（常见指数用上标字符），乘法用 ·（数字与字母之间可省），
    #     负号用 −(U+2212)

simplify(e: Expr) -> Expr
expand(e: Expr) -> Expr        # 展开括号、合并同类项
factor(e: Expr) -> Expr        # 有理式因式分解（做不出来就原样返回，不报错）

derivative(e: Expr, var: str = "x", order: int = 1) -> Expr
integrate(e: Expr, var: str = "x") -> dict
    # {"ok": bool, "result": Expr|None, "method": str, "note": str}
    # method 用中文短语，例如 "幂函数公式"、"换元 u = 2x + 1"、"分部积分"、"部分分式"
    # 求不出初等原函数时 ok=False，note 说明原因（不要编造）

definite(e: Expr, a_text: str, b_text: str, var: str = "x") -> dict
    # {"ok": bool, "exact": Expr|None, "numeric": float|None,
    #  "value_text": str, "method": str, "note": str}
    # 上下限可以是 "0"、"\\pi/2"、"e"、"\\infty"/"inf"（用到 ±∞ 时只给数值）

limit(e: Expr, point_text: str, direction: str = "both", var: str = "x") -> dict
    # {"ok": bool, "exact": Expr|None, "numeric": float|None,
    #  "value_text": str, "method": str, "note": str}
    # point_text 支持 "0"、"1"、"\\infty"、"-\infty"、"-1"
    # 策略：先直接代入；0/0、∞/∞ 用化简与洛必达（最多 6 轮）；
    # 仍不行时给数值逼近并标明是近似

taylor(e: Expr, point_text: str, order: int, var: str = "x") -> dict
    # {"ok": bool, "result": Expr, "text": str, "note": str}
    # text 例如 "1 + x + x²/2 + x³/6 + …"

evaluate(e: Expr, values: dict) -> float
    # values 例如 {"x": 0.5, "a": 2}

sample(e: Expr, xmin: float, xmax: float, n: int = 480, var: str = "x") -> list
    # [(x, y|None), ...]，None 表示该点无定义（除零、log 负数等），供作图断线

roots_numeric(e: Expr, xmin: float, xmax: float, var: str = "x") -> list[float]
    # 区间内实根，去重、升序；找不到返回 []

latex_of_value(text: str) -> str
    # 把 "3/4"、"-1.5"、"\\pi/2" 这类上下限文本规范成 LaTeX 片段，给结果区用
```

## 正确性要求

- 求导必须支持：和差、乘积、商、幂、链式、三角/反三角/双曲、指数对数、绝对值（分段处可给 note）。
- 积分至少覆盖：多项式、`1/x`、`e^{ax+b}`、`\sin(ax+b)`、`\cos(ax+b)`、`\sec^2 x`、`\sqrt{ax+b}`、`\ln x`、`x^n\ln x`、`x^n e^{ax}`、`x^n\sin(ax)`（分部积分）、简单有理式（分母可分解为一次因式）。
- 极限至少覆盖：多项式代入、`\frac{x^2-1}{x-1}` 在 1、`\frac{\sin x}{x}` 在 0、`(1+1/x)^x` 在 ∞、`\frac{3x^2+2}{x^2-1}` 在 ∞。
- 泰勒至少覆盖：`e^x`、`\sin x`、`\cos x`、`\ln(1+x)`、`1/(1-x)` 在 0 点。
- 数值积分用自适应 Simpson，`\int_0^1 e^{-x^2} dx` 误差 < 1e-9。

## 自测（calc_selftest.py 必须覆盖）

1. 解析：`\frac{1}{2}x`、`x^{2}`、`\sqrt[3]{x}`、`\sin^2 x`、`2\pi x`、`|x|`、错误输入给中文报错。
2. 求导：`x^3`→`3x^2`；`\sin(x^2)`→`2x\cos(x^2)`；`\ln x`→`1/x`；`x/(x+1)`→`1/(x+1)^2`；二阶 `\sin x`→`-\sin x`。
3. 积分：`3x^2`→`x^3`；`e^{2x}`→`e^{2x}/2`；`\frac{1}{x}`→`\ln|x|`；`x e^x`→`(x-1)e^x`；`\frac{1}{x^2-1}` 给部分分式结果；`e^{-x^2}` 返回 ok=False 且 note 提到「没有初等原函数」。
4. 定积分：`\int_0^1 x^2 dx = 1/3`；`\int_0^{\pi} \sin x dx = 2`；`\int_0^1 e^{-x^2} dx ≈ 0.7468241328`。
5. 极限：上面四个例子给出 `2`、`1`、`e`、`3`（`e` 可给 2.718281828… 并注明）。
6. 泰勒：`e^x` 在 0 点 4 阶 → `1 + x + x^2/2 + x^3/6 + x^4/24`。
7. 求值：`\sin(\pi/6)`→0.5；`sample` 对 `1/x` 在 x=0 处返回 None。
8. `pretty`/`latex` 各跑一遍不抛异常，且 `latex` 能被 `parse` 再解析回来（回环测试，允许 1e-9 误差）。
