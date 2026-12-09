# -*- coding: utf-8 -*-
"""线代计算器 · 桌面版界面（PyQt6）

设计目标：一眼看懂、三步上手。
① 左边输入矩阵 → ② 中间点运算 → ③ 右边看结果。
"""

import os
import sys
import math
import re
from fractions import Fraction

from PyQt6.QtCore import Qt, QSettings, QSize, QTimer, pyqtSignal, QPoint, QPointF
from PyQt6.QtGui import (
    QColor,
    QFont,
    QFontDatabase,
    QFontMetricsF,
    QIcon,
    QKeySequence,
    QPainter,
    QPalette,
    QPen,
    QPixmap,
    QAction,
)
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QDialog,
    QFrame,
    QGraphicsDropShadowEffect,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QStackedWidget,
    QTabBar,
    QTextBrowser,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import linalg_core as la
import symbolic as sy  # noqa: E402


# --------------------------------------------------------------------------
# 视觉常量
# --------------------------------------------------------------------------

# 两套配色：浅色沿用原来的纸白观感，深色是新增的。
THEME = {
    "light": {
        "ink": "#211F1B",
        "ink_soft": "#4F4A41",
        "muted": "#8C8577",
        "line": "#E7E1D6",
        "paper": "#F3F1EB",
        "card": "#FFFFFF",
        "card_soft": "#FBFAF7",
        "accent": "#1F6F5C",
        "accent_dark": "#175545",
        "accent_soft": "#E7F0EC",
        "warn": "#A24632",
        "warn_soft": "#FBF0EC",
    },
    "dark": {
        "ink": "#EDEAE3",
        "ink_soft": "#C7C2B6",
        "muted": "#8E8878",
        "line": "#2F343B",
        "paper": "#131519",
        "card": "#1E2126",
        "card_soft": "#191C21",
        "accent": "#4FB39A",
        "accent_dark": "#3E9C86",
        "accent_soft": "#1E2A26",
        "warn": "#E2765E",
        "warn_soft": "#2A1D1A",
    },
}

# 浅色 QSS 里的十六进制色 → 深色对应色。深色主题靠这张表整体替换。
DARK_MAP = {
    "#F3F1EB": "#131519",
    "#FFFFFF": "#1E2126",
    "#FBFAF7": "#191C21",
    "#FAF8F3": "#22262C",
    "#F7F5F0": "#23272D",
    "#F5F8F6": "#1B2421",
    "#FBF0EC": "#2A1D1A",
    "#F1F6F3": "#1C2622",
    "#EAF2EE": "#23302B",
    "#E6EFEA": "#22302B",
    "#E7F0EC": "#1E2A26",
    "#E7E1D6": "#2F343B",
    "#E2DBCF": "#363B43",
    "#E4DED3": "#363B43",
    "#E4DED2": "#363B43",
    "#E3DDD1": "#363B43",
    "#DDD6C9": "#363B43",
    "#D9D3C7": "#3E444C",
    "#CEC7B9": "#454B54",
    "#C4BDAF": "#525A63",
    "#D8D1C3": "#3A4048",
    "#B9B2A4": "#565E67",
    "#A39B8C": "#6A7078",
    "#A7C6BA": "#3E6B5C",
    "#A6C8BB": "#3E6B5C",
    "#9CC4B5": "#3E6B5C",
    "#D9A08E": "#7A4438",
    "#BFDED3": "#2F4A42",
    "#1F6F5C": "#4FB39A",
    "#175545": "#3E9C86",
    "#1E1C18": "#EDEAE3",
    "#2B2924": "#EDEAE3",
    "#3E3A32": "#D8D3C7",
    "#4E483E": "#C7C2B6",
    "#3B372F": "#C9C4B8",
    "#5D574C": "#BDB8AC",
    "#454039": "#D8D3C7",
    "#4C5B54": "#A8BBB2",
    "#8C4634": "#E0A08E",
    "#A24632": "#E2765E",
    "#6B6559": "#A9A395",
    "#7C7567": "#A9A395",
    "#857E6F": "#8E8878",
    "#8C8577": "#8E8878",
    "#918A7B": "#8E8878",
    "#968F80": "#8E8878",
    "#9A9384": "#8E8878",
}

THEME_MODE = "auto"  # auto / light / dark

INK = THEME["light"]["ink"]
INK_SOFT = THEME["light"]["ink_soft"]
MUTED = THEME["light"]["muted"]
LINE = THEME["light"]["line"]
PAPER = THEME["light"]["paper"]
CARD = THEME["light"]["card"]
ACCENT = THEME["light"]["accent"]
ACCENT_DARK = THEME["light"]["accent_dark"]
ACCENT_SOFT = THEME["light"]["accent_soft"]
WARN = THEME["light"]["warn"]
WARN_SOFT = THEME["light"]["warn_soft"]


def set_color_tokens(name):
    """把模块级的颜色常量切到指定主题（绘制代码直接引用这些名字）。"""
    global INK, INK_SOFT, MUTED, LINE, PAPER, CARD, ACCENT, ACCENT_DARK, ACCENT_SOFT, WARN, WARN_SOFT
    t = THEME.get(name, THEME["light"])
    INK = t["ink"]
    INK_SOFT = t["ink_soft"]
    MUTED = t["muted"]
    LINE = t["line"]
    PAPER = t["paper"]
    CARD = t["card"]
    ACCENT = t["accent"]
    ACCENT_DARK = t["accent_dark"]
    ACCENT_SOFT = t["accent_soft"]
    WARN = t["warn"]
    WARN_SOFT = t["warn_soft"]


def _math_pixmap(text, size=21):
    """把数学文本渲染成 QPixmap（matplotlib mathtext）；失败返回 None。"""
    try:
        import mathrender as MR
    except Exception:
        return None
    latex = MR.unicode_to_latex(text)
    if not latex:
        return None
    data = MR.png_for(latex, fontsize=size, dpi=96, color=INK)
    if not data:
        return None
    pix = QPixmap()
    if not pix.loadFromData(data, "PNG"):
        return None
    return pix


def themed_html(html):
    """HTML 里的硬编码颜色也按当前主题换一遍。"""
    try:
        app = QApplication.instance()
        if app is not None and resolve_theme(app) == "dark":
            return dark_qss(html)
    except Exception:
        pass
    return html


def dark_qss(light_qss):
    """把浅色 QSS 里的颜色整体换成深色版本。"""
    out = light_qss
    for src, dst in sorted(DARK_MAP.items(), key=lambda kv: -len(kv[0])):
        out = out.replace(src, dst)
        out = out.replace(src.lower(), dst)
    return out

UI_FAMILY = ["Microsoft YaHei UI", "Microsoft YaHei", "Segoe UI", "Arial"]
SERIF_FAMILY = ["STZhongsong", "华文中宋", "SimSun", "宋体", "Georgia"]
MATH_FAMILY = ["Cambria Math", "Times New Roman", "Georgia", "SimSun"]
MONO_FAMILY = ["Cascadia Mono", "Consolas", "Courier New"]


def mkfont(families, pt, weight=QFont.Weight.Normal, italic=False):
    f = QFont()
    f.setFamilies(families)
    f.setPointSizeF(pt)
    f.setWeight(weight)
    f.setItalic(italic)
    return f


def add_shadow(widget, blur=28, dy=6, alpha=18):
    eff = QGraphicsDropShadowEffect(widget)
    eff.setBlurRadius(blur)
    eff.setOffset(0, dy)
    eff.setColor(QColor(72, 60, 42, alpha))
    widget.setGraphicsEffect(eff)


def step_badge(text):
    lab = QLabel(text)
    lab.setObjectName("stepBadge")
    lab.setFixedSize(22, 22)
    lab.setAlignment(Qt.AlignmentFlag.AlignCenter)
    lab.setFont(mkfont(UI_FAMILY, 9.5, QFont.Weight.DemiBold))
    return lab


SUBSCRIPT = str.maketrans("0123456789", "₀₁₂₃₄₅₆₇₈₉")


def sub(n):
    return str(n).translate(SUBSCRIPT)


def fmt_complex(z, nd=6):
    z = complex(z)
    re, im = z.real, z.imag
    if abs(im) < 1e-9:
        return la.fmt_float(re, nd)
    im_s = la.fmt_float(abs(im), nd)
    if abs(re) < 1e-9:
        return ("−" if im < 0 else "") + im_s + "i"
    return "{} {} {}i".format(la.fmt_float(re, nd), "−" if im < 0 else "+", im_s)


def pretty_num(s):
    """减号换成数学减号，排版好看点。"""
    return s.replace("-", "−")


def is_zero_val(v):
    """Rat 和 Fraction 都能问“是不是 0”。"""
    if isinstance(v, sy.Rat):
        return v.is_zero()
    return v == 0


def plain_number(text):
    """显示用：判断一个格子是不是纯数字（决定小数点对齐还是居中）。"""
    for ch in text:
        if ch.isalpha() or ch in "^()":
            return False
    return True


def same_matrix(m1, m2):
    if len(m1) != len(m2) or len(m1[0]) != len(m2[0]):
        return False
    return all(sy.fmt(a) == sy.fmt(b) for r1, r2 in zip(m1, m2) for a, b in zip(r1, r2))


def matrix_plain(m, fmt):
    rows = []
    for row in m:
        rows.append("  ".join(fmt(v) for v in row))
    return "\n".join(rows)


# --------------------------------------------------------------------------
# 样式表
# --------------------------------------------------------------------------

QSS = """
QWidget#root { background: #F3F1EB; }

QFrame#card {
    background: #FFFFFF;
    border: 1px solid #E7E1D6;
    border-radius: 18px;
}

QLabel#appTitle { color: #1E1C18; }
QLabel#appSub { color: #9A9384; }
QLabel#cardTitle { color: #1E1C18; font-size: 15px; font-weight: 600; }
QLabel#hint { color: #968F80; font-size: 11.5px; }
QLabel#groupTitle { color: #857E6F; font-size: 11px; font-weight: 600; }
QLabel#status { color: #918A7B; font-size: 11.5px; }
QLabel#resultTitle { color: #1E1C18; font-size: 19px; font-weight: 600; }
QLabel#resultSub { color: #9A9384; font-size: 11.5px; }
QLabel#blockLabel { color: #7C7567; font-size: 11.5px; }
QLabel#scalarValue { color: #1E1C18; }
QLabel#note {
    background: #F5F8F6;
    border-left: 3px solid #9CC4B5;
    border-radius: 8px;
    padding: 9px 12px;
    color: #4C5B54;
    font-size: 12px;
}
QLabel#noteWarn {
    background: #FBF0EC;
    border-left: 3px solid #D9A08E;
    border-radius: 8px;
    padding: 9px 12px;
    color: #8C4634;
    font-size: 12px;
}
QLabel#errTitle { color: #A24632; font-size: 17px; font-weight: 600; }

QLineEdit#cell {
    background: #FBFAF7;
    border: 1px solid #E2DBCF;
    border-radius: 9px;
    color: #1E1C18;
    selection-background-color: #BFDED3;
}
QLineEdit#cell:focus {
    border: 2px solid #1F6F5C;
    background: #FFFFFF;
}
QLineEdit#quick {
    background: #FBFAF7;
    border: 1px dashed #D8D1C3;
    border-radius: 8px;
    padding: 5px 9px;
    color: #1E1C18;
    font-size: 12px;
}
QLineEdit#quick:focus {
    border: 1px solid #1F6F5C;
    background: #FFFFFF;
}

QLineEdit#k {
    background: #FBFAF7;
    border: 1px solid #E2DBCF;
    border-radius: 8px;
    padding: 4px 8px;
    color: #1E1C18;
}

QPushButton[role="op"] {
    background: #FBFAF7;
    border: 1px solid #E4DED3;
    border-radius: 10px;
    padding: 7px 4px;
    color: #2B2924;
    font-size: 12.5px;
}
QPushButton[role="op"]:hover {
    background: #F1F6F3;
    border-color: #A6C8BB;
    color: #1F6F5C;
}
QPushButton[role="op"]:pressed { background: #E6EFEA; }

QPushButton[role="ghost"] {
    background: transparent;
    border: 1px solid #DDD6C9;
    border-radius: 10px;
    padding: 6px 15px;
    color: #4E483E;
    font-size: 12.5px;
}
QPushButton[role="ghost"]:hover { background: #FAF8F3; border-color: #B9B2A4; }

QPushButton[role="chip"] {
    background: #F7F5F0;
    border: 1px solid #E4DED2;
    border-radius: 14px;
    padding: 5px 13px;
    color: #3E3A32;
    font-size: 12px;
}
QPushButton[role="chip"]:hover { background: #EAF2EE; border-color: #A7C6BA; color: #1F6F5C; }

QTabBar#tabs::tab {
    background: transparent;
    color: #8C8577;
    padding: 7px 15px;
    margin-right: 2px;
    border: none;
    border-bottom: 2px solid transparent;
    font-size: 12.5px;
}
QTabBar#tabs::tab:selected { color: #1F6F5C; border-bottom: 2px solid #1F6F5C; }
QTabBar#tabs::tab:hover { color: #454039; }

QSpinBox {
    background: #FBFAF7;
    border: 1px solid #E2DBCF;
    border-radius: 8px;
    padding: 3px 4px;
    color: #2B2924;
    min-width: 34px;
}
QSpinBox::up-button, QSpinBox::down-button { width: 15px; background: transparent; border: none; }
QSpinBox::up-arrow { image: none; border-left: 3px solid transparent; border-right: 3px solid transparent; border-bottom: 4px solid #A39B8C; width: 0; height: 0; }
QSpinBox::down-arrow { image: none; border-left: 3px solid transparent; border-right: 3px solid transparent; border-top: 4px solid #A39B8C; width: 0; height: 0; }

QCheckBox { color: #6B6559; spacing: 6px; font-size: 11.5px; }
QCheckBox::indicator {
    width: 15px; height: 15px;
    border: 1px solid #CEC7B9;
    border-radius: 4px;
    background: #FBFAF7;
}
QCheckBox::indicator:checked { background: #1F6F5C; border-color: #1F6F5C; }

QToolButton#menuBtn {
    background: transparent;
    border: 1px solid #DDD6C9;
    border-radius: 10px;
    padding: 6px 14px;
    color: #4E483E;
    font-size: 12.5px;
}
QToolButton#menuBtn:hover { background: #FAF8F3; border-color: #B9B2A4; }
QToolButton#menuBtn::menu-indicator { image: none; width: 0; }

QToolButton#linkBtn {
    background: transparent;
    border: none;
    color: #1F6F5C;
    padding: 2px 0;
    font-size: 12px;
}
QToolButton#linkBtn:hover { color: #175545; text-decoration: underline; }

QScrollArea { background: transparent; border: none; }
QScrollBar:vertical { background: transparent; width: 10px; margin: 2px; }
QScrollBar::handle:vertical { background: #D9D3C7; border-radius: 4px; min-height: 32px; }
QScrollBar::handle:vertical:hover { background: #C4BDAF; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar:horizontal { background: transparent; height: 10px; margin: 2px; }
QScrollBar::handle:horizontal { background: #D9D3C7; border-radius: 4px; min-width: 32px; }
QScrollBar::handle:horizontal:hover { background: #C4BDAF; }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0; }

QMenu {
    background: #FFFFFF;
    border: 1px solid #E3DDD1;
    border-radius: 10px;
    padding: 6px;
}
QMenu::item {
    padding: 8px 22px 8px 16px;
    border-radius: 6px;
    color: #2B2924;
    font-size: 12.5px;
}
QMenu::item:selected { background: #EAF2EE; color: #1F6F5C; }

QDialog { background: #F7F5F0; }
QTextBrowser#helpBody { background: #FFFFFF; border: 1px solid #E7E1D6; border-radius: 12px; }
"""


# --------------------------------------------------------------------------
# 矩阵输入
# --------------------------------------------------------------------------

def _strip_latex_env(raw):
    """把 \\begin{bmatrix} 1 & 2 \\\\ 3 & 4 \\end{bmatrix} 换成分号/空格写法。"""
    s = raw.strip()
    m0 = re.match(r"^[A-Za-z_][A-Za-z_0-9]*\s*=\s*(.+)$", s, re.S)
    if m0:
        s = m0.group(1).strip()
    if s.startswith("$") and s.endswith("$") and len(s) >= 2:
        s = s[1:-1].strip()
    m = re.match(r"^\\begin\{(b|p|v|B|V)?matrix\}(.*)\\end\{\1?matrix\}$", s, re.S)
    if m:
        s = m.group(2)
    if "\\begin{" in s or "\\end{" in s:
        raise la.LinalgError("LaTeX 矩阵只认 bmatrix / pmatrix / vmatrix 这三种环境。")
    s = s.replace("\\\\", ";")
    s = s.replace("&", " ")
    return s.strip()


def parse_matrix_text(text):
    """把 MATLAB 风格的文本解析成二维 token 列表。

    认这些写法：[1 2 3; 4 5 6]、1,2,3;4,5,6、[a 1; 1 a]、[1/2 3; -1 0]。
    分号或换行换行，逗号或空格分列；元素照常支持 a、a^2 这类式子。
    """
    raw = (text or "").strip()
    if not raw:
        raise la.LinalgError("还没写内容：像 [1 2 3; 4 5 6] 这样输入。")
    raw = _strip_latex_env(raw)
    assign = re.match(r"^[A-Za-z_][A-Za-z_0-9]*\s*=\s*(.+)$", raw, re.S)
    if assign:
        raw = assign.group(1).strip()
    if raw[0] in "[(":
        if raw[-1] not in "])":
            raise la.LinalgError("开头的括号没有配对，补一个右括号试试。")
        raw = raw[1:-1].strip()
    if not raw:
        raise la.LinalgError("括号里是空的：像 [1 2 3; 4 5 6] 这样输入。")

    raw_rows = [r for r in re.split(r"[;\n]", raw)]
    while raw_rows and not raw_rows[-1].strip():
        raw_rows.pop()
    rows = []
    for i, r in enumerate(raw_rows):
        r = r.strip()
        if not r:
            raise la.LinalgError("第 {} 行是空的，去掉多余的分号。".format(i + 1))
        if re.search(r"[,，]", r):
            parts = [x.strip() for x in re.split(r"[,，]", r)]
            parts = [x for x in parts if x]
        else:
            parts = r.split()
        if not parts:
            raise la.LinalgError("第 {} 行没有元素。".format(i + 1))
        rows.append(parts)

    if not rows:
        raise la.LinalgError("没解析到任何元素。")
    cols = len(rows[0])
    for i, r in enumerate(rows):
        if len(r) != cols:
            raise la.LinalgError(
                "第 {} 行有 {} 个元素，第 1 行有 {} 个；每行的列数要一样。".format(
                    i + 1, len(r), cols))
    for i, r in enumerate(rows):
        for j, tok in enumerate(r):
            try:
                sy.parse_cell(tok)
            except la.LinalgError:
                raise la.LinalgError(
                    "第 {} 行第 {} 个元素“{}”看不懂，检查一下写法。".format(i + 1, j + 1, tok))
    if len(rows) > 6 or cols > 6:
        raise la.LinalgError("最多 6 行 6 列，你现在给的是 {}×{}。".format(len(rows), cols))
    return rows


def split_augmented(text):
    """把 [1 2 3 | 4; 5 6 7 | 8] 拆成 (左边, 右边)。

    每行最多一条竖线；一行有竖线就要求每行都有。没有竖线返回 (text, None)。
    """
    raw = _strip_latex_env((text or "").strip())
    if raw.startswith("$") and raw.endswith("$"):
        raw = raw[1:-1]
    inner = raw
    if inner[:1] in "[(" and inner[-1:] in "])":
        inner = inner[1:-1]
    if "|" not in inner and "｜" not in inner:
        return text, None

    rows = [r for r in re.split(r"[;\n]", inner)]
    rows = [r for r in rows if r.strip()]
    lefts, rights = [], []
    for i, r in enumerate(rows):
        pipes = r.count("|") + r.count("｜")
        if pipes == 0:
            raise la.LinalgError(
                "第 {} 行没有竖线：增广矩阵要求每行都写成 [系数 | 常数]。".format(i + 1))
        if pipes > 1:
            raise la.LinalgError(
                "第 {} 行有 {} 条竖线：每行只能有一条。".format(i + 1, pipes))
        if "｜" in r:
            a, b = r.split("｜", 1)
        else:
            a, b = r.split("|", 1)
        a, b = a.strip(), b.strip()
        if not a or not b:
            raise la.LinalgError("第 {} 行竖线两边都要有内容。".format(i + 1))
        lefts.append(a)
        rights.append(b)
    return ";".join(lefts), ";".join(rights)


class _CellEdit(QLineEdit):
    """粘贴整段矩阵时，交给外层一次填满，不要塞进单个格子。"""

    matrixPasted = pyqtSignal(str)

    @staticmethod
    def _looks_like_matrix(text):
        t = (text or "").strip()
        if not t:
            return False
        return ";" in t or "\n" in t or (t.startswith("[") and "]" in t)

    def paste(self):
        text = QApplication.clipboard().text()
        if self._looks_like_matrix(text):
            self.matrixPasted.emit(text)
            return
        super().paste()

    def keyPressEvent(self, event):  # noqa: N802 (Qt 命名)
        is_paste = event.matches(QKeySequence.StandardKey.Paste) or (
            event.key() == Qt.Key.Key_V
            and event.modifiers() & Qt.KeyboardModifier.ControlModifier)
        if is_paste:
            self.paste()
            event.accept()
            return
        super().keyPressEvent(event)


class MatrixGrid(QWidget):
    """带方括号装饰的输入网格。"""

    changed = pyqtSignal()
    matrixPasted = pyqtSignal(str)

    def __init__(self, rows=3, cols=3, name="A", parent=None):
        super().__init__(parent)
        self.name = name
        self._grid = QGridLayout(self)
        self._grid.setContentsMargins(16, 6, 16, 6)
        self._grid.setHorizontalSpacing(7)
        self._grid.setVerticalSpacing(7)
        self._edits = []
        self._rows = 0
        self._cols = 0
        self.set_shape(rows, cols, keep=False)

    # -- 内容 -------------------------------------------------------------
    def set_shape(self, rows, cols, keep=True):
        old = self.texts() if keep and self._edits else None
        while self._grid.count():
            item = self._grid.takeAt(0)
            w = item.widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()
        self._rows, self._cols = rows, cols
        self._edits = []
        for i in range(rows):
            row = []
            for j in range(cols):
                e = _CellEdit()
                e.setObjectName("cell")
                e.matrixPasted.connect(self.matrixPasted)
                e.setAlignment(Qt.AlignmentFlag.AlignCenter)
                e.setMaxLength(16)
                e.setFixedSize(46, 36)
                e.setFont(mkfont(MATH_FAMILY, 12.5))
                e.textChanged.connect(self.changed)
                e.returnPressed.connect(lambda i=i, j=j: self._focus_next(i, j))
                self._grid.addWidget(e, i, j)
                row.append(e)
            self._edits.append(row)
        if old:
            for i in range(min(rows, len(old))):
                for j in range(min(cols, len(old[i]))):
                    self._edits[i][j].setText(old[i][j])
        self.changed.emit()

    def _focus_next(self, i, j):
        if j + 1 < self._cols:
            nxt = self._edits[i][j + 1]
        elif i + 1 < self._rows:
            nxt = self._edits[i + 1][0]
        else:
            nxt = None
        if nxt is not None:
            nxt.setFocus()
            nxt.selectAll()

    def texts(self):
        return [[e.text() for e in row] for row in self._edits]

    def set_texts(self, rows):
        for i in range(min(len(rows), self._rows)):
            for j in range(min(len(rows[i]), self._cols)):
                e = self._edits[i][j]
                e.setText(str(rows[i][j]))
                e.setCursorPosition(0)

    def clear_all(self):
        for row in self._edits:
            for e in row:
                e.setText("")
        if self._edits:
            self._edits[0][0].setFocus()

    def matrix(self):
        out = []
        for i, row in enumerate(self._edits):
            vals = []
            for j, e in enumerate(row):
                try:
                    vals.append(sy.parse_cell(e.text()))
                except la.LinalgError as exc:
                    raise la.LinalgError(
                        "{} 第 {} 行第 {} 列：{}".format(self.name, i + 1, j + 1, exc)
                    )
            out.append(vals)
        return out

    def shape(self):
        return self._rows, self._cols

    # -- 绘制方括号 -------------------------------------------------------
    def paintEvent(self, event):
        super().paintEvent(event)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        pen = QPen(QColor(INK))
        pen.setWidthF(1.5)
        p.setPen(pen)
        h = self.height()
        top, bot = 4, h - 4
        p.drawLine(5, top, 5, bot)
        p.drawLine(5, top, 14, top)
        p.drawLine(5, bot, 14, bot)
        w = self.width()
        p.drawLine(w - 5, top, w - 5, bot)
        p.drawLine(w - 14, top, w - 5, top)
        p.drawLine(w - 14, bot, w - 5, bot)


# --------------------------------------------------------------------------
# 左侧输入面板
# --------------------------------------------------------------------------

class InputPanel(QFrame):
    changed = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("card")
        self.setFixedWidth(404)
        add_shadow(self)

        self._resizing = False

        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 16, 20, 14)
        lay.setSpacing(10)

        head = QHBoxLayout()
        head.setSpacing(8)
        head.addWidget(step_badge("1"))
        title = QLabel("输入矩阵")
        title.setObjectName("cardTitle")
        head.addWidget(title)
        head.addStretch(1)
        self.clear_btn = QPushButton("清空")
        self.clear_btn.setProperty("role", "ghost")
        self.clear_btn.setFont(mkfont(UI_FAMILY, 9))
        self.clear_btn.setFixedHeight(26)
        self.clear_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clear_btn.setToolTip("清空当前标签页里的数字")
        self.clear_btn.clicked.connect(self._clear_current)
        head.addWidget(self.clear_btn)
        lay.addLayout(head)

        self.tabs = QTabBar()
        self.tabs.setObjectName("tabs")
        self.tabs.setDrawBase(False)
        self.tabs.setExpanding(False)
        self.tabs.addTab("矩阵 A")
        self.tabs.addTab("矩阵 B")
        self.tabs.addTab("向量 b")
        self.tabs.setToolTip("A：主矩阵；B：加减乘要用的第二个矩阵；b：方程组 Ax = b 的常数列")
        lay.addWidget(self.tabs)

        qrow = QHBoxLayout()
        qrow.setContentsMargins(16, 0, 16, 0)
        qrow.setSpacing(6)
        self.quick = QLineEdit()
        self.quick.setObjectName("quick")
        self.quick.setPlaceholderText("[1 2 3; 4 5 6]")
        self.quick.setFont(mkfont(MATH_FAMILY, 10.5))
        self.quick.setToolTip(
            "按 MATLAB 写法输入当前标签页的矩阵：分号换行，逗号或空格分列。\n"
            "也支持 a、a^2 这类式子；回车即可填入。")
        self.quick.returnPressed.connect(self._apply_quick)
        qrow.addWidget(self.quick, 1)
        self.quick_btn = QPushButton("填入")
        self.quick_btn.setProperty("role", "ghost")
        self.quick_btn.setFont(mkfont(UI_FAMILY, 9))
        self.quick_btn.setFixedHeight(28)
        self.quick_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.quick_btn.setToolTip("把上面的写法填进当前标签页的矩阵")
        self.quick_btn.clicked.connect(self._apply_quick)
        qrow.addWidget(self.quick_btn)
        lay.addLayout(qrow)

        self.msg = QLabel("也可以像 MATLAB 那样一行写完，或直接把整段矩阵粘到格子里。")
        self.msg.setObjectName("hint")
        self.msg.setWordWrap(True)
        lay.addWidget(self.msg)

        self.stack = QStackedWidget()
        self.tabs.currentChanged.connect(self.stack.setCurrentIndex)
        lay.addWidget(self.stack)

        # --- A 页 ---
        self.a_grid = MatrixGrid(3, 3, "A")
        self.a_rows, self.a_cols = self._size_row(3, 3, self.a_grid)
        self.stack.addWidget(self._page(self.a_grid, self.a_rows, self.a_cols))

        # --- B 页 ---
        self.b_grid = MatrixGrid(3, 3, "B")
        self.b_rows, self.b_cols = self._size_row(3, 3, self.b_grid)
        self.stack.addWidget(self._page(self.b_grid, self.b_rows, self.b_cols))

        # --- b 页 ---
        self.bvec = MatrixGrid(3, 1, "b")
        bpage = QWidget()
        bl = QVBoxLayout(bpage)
        bl.setContentsMargins(16, 4, 16, 0)
        bl.setSpacing(8)
        hint = QLabel("方程组 Ax = b 里等号右边的常数列，行数会自动跟随 A。")
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        bl.addWidget(hint)
        bl.addWidget(self.bvec, 0, Qt.AlignmentFlag.AlignLeft)
        bl.addStretch(1)
        self.stack.addWidget(bpage)
        self.bvec_hint = QLabel("")
        self.bvec_hint.setObjectName("hint")

        lay.addStretch(1)

        self.hint = QLabel("")
        self.hint.setObjectName("hint")
        self.hint.setWordWrap(True)
        lay.addWidget(self.hint)

        self.a_grid.matrixPasted.connect(lambda t: self._fill_text(t, "a"))
        self.b_grid.matrixPasted.connect(lambda t: self._fill_text(t, "b"))
        self.bvec.matrixPasted.connect(lambda t: self._fill_text(t, "bvec"))

        self.a_grid.changed.connect(self._on_a_changed)
        self.b_grid.changed.connect(self._emit)
        self.bvec.changed.connect(self._emit)
        self.a_rows.valueChanged.connect(self._on_a_shape)
        self.a_cols.valueChanged.connect(self._on_a_shape)
        self.b_rows.valueChanged.connect(self._on_b_shape)
        self.b_cols.valueChanged.connect(self._on_b_shape)

        self._sync()

    # -- 组装 -------------------------------------------------------------
    def _page(self, grid, rows_spin, cols_spin):
        page = QWidget()
        v = QVBoxLayout(page)
        v.setContentsMargins(0, 2, 0, 0)
        v.setSpacing(8)
        v.addLayout(self._spin_row(rows_spin, cols_spin))
        v.addWidget(grid, 0, Qt.AlignmentFlag.AlignLeft)
        v.addStretch(1)
        return page

    def _spin_row(self, rows_spin, cols_spin):
        row = QHBoxLayout()
        row.setContentsMargins(16, 0, 16, 0)
        row.setSpacing(6)
        lab1 = QLabel("行")
        lab1.setObjectName("hint")
        lab2 = QLabel("列")
        lab2.setObjectName("hint")
        row.addWidget(lab1)
        row.addWidget(rows_spin)
        row.addSpacing(8)
        row.addWidget(lab2)
        row.addWidget(cols_spin)
        row.addStretch(1)
        return row

    def _size_row(self, rows, cols, grid):
        r = QSpinBox()
        c = QSpinBox()
        for s in (r, c):
            s.setRange(1, 6)
            s.setFont(mkfont(UI_FAMILY, 9.5))
            s.setFixedHeight(28)
            s.setAlignment(Qt.AlignmentFlag.AlignCenter)
        r.setValue(rows)
        c.setValue(cols)
        r.setToolTip("矩阵的行数（1–6）")
        c.setToolTip("矩阵的列数（1–6）")
        return r, c

    # -- 清空 -------------------------------------------------------------
    def clear_all(self):
        for g in (self.a_grid, self.b_grid, self.bvec):
            for row in g._edits:
                for e in row:
                    e.blockSignals(True)
                    e.setText("")
                    e.blockSignals(False)
        self._sync()
        self._emit()

    # -- MATLAB 式输入 ------------------------------------------------------
    def _apply_quick(self):
        target = ("a", "b", "bvec")[self.tabs.currentIndex()]
        self._fill_text(self.quick.text(), target)

    def _flash(self, text, bad=False):
        self.msg.setText(text)
        self.msg.setStyleSheet("color: {};".format(WARN if bad else ACCENT))

    def _fill_text(self, text, target):
        left, right = split_augmented(text)
        if right is not None and target == "a":
            try:
                rows_a = parse_matrix_text(left)
                rows_b = parse_matrix_text(right)
                if any(len(row) != 1 for row in rows_b):
                    raise la.LinalgError("竖线右边要写成一列，比如 [1|2; 3|4]。")
                if len(rows_a) != len(rows_b):
                    raise la.LinalgError(
                        "增广矩阵竖线左右的行数要一样：A 有 {} 行，b 有 {} 行。".format(
                            len(rows_a), len(rows_b)))
                r, c = len(rows_a), len(rows_a[0])
                self.a_rows.setValue(r)
                self.a_cols.setValue(c)
                self.a_grid.set_shape(r, c, keep=True)
                self.a_grid.set_texts(rows_a)
                self.bvec.set_shape(r, 1, keep=True)
                self.bvec.set_texts(rows_b)
                self._flash("已填入增广矩阵：A {}×{}，b {}×1。".format(r, c, r))
            except la.LinalgError as exc:
                self._flash(str(exc), True)
                return False
            self.tabs.setCurrentIndex(0)
            self._sync()
            self._emit()
            return True
        try:
            rows = parse_matrix_text(text)
        except la.LinalgError as exc:
            self._flash(str(exc), True)
            return False
        try:
            if target == "bvec":
                if len(rows) == 1:
                    vals = rows[0]
                elif all(len(r) == 1 for r in rows):
                    vals = [r[0] for r in rows]
                else:
                    raise la.LinalgError("b 是一列数，写成 [1; 2; 3] 或 [1 2 3]。")
                self.a_rows.setValue(len(vals))
                self.bvec.set_shape(len(vals), 1, keep=True)
                self.bvec.set_texts([[v] for v in vals])
                self._flash("已填入 b：{} 个数；A 的行数也改成 {} 了。".format(
                    len(vals), len(vals)))
            else:
                r, c = len(rows), len(rows[0])
                if target == "a":
                    self.a_rows.setValue(r)
                    self.a_cols.setValue(c)
                    self.a_grid.set_shape(r, c, keep=True)
                    self.a_grid.set_texts(rows)
                    self._flash("已填入 A：{}×{}。".format(r, c))
                else:
                    self.b_rows.setValue(r)
                    self.b_cols.setValue(c)
                    self.b_grid.set_shape(r, c, keep=True)
                    self.b_grid.set_texts(rows)
                    self._flash("已填入 B：{}×{}。".format(r, c))
        except la.LinalgError as exc:
            self._flash(str(exc), True)
            return
        self.tabs.setCurrentIndex({"a": 0, "b": 1, "bvec": 2}[target])
        self._sync()
        self._emit()
        return True

    # -- 事件 -------------------------------------------------------------
    def _on_a_changed(self):
        self._emit()

    def _on_a_shape(self):
        if self._resizing:
            return
        self._resizing = True
        self.a_grid.set_shape(self.a_rows.value(), self.a_cols.value(), keep=True)
        self.bvec.set_shape(self.a_rows.value(), 1, keep=True)
        self._resizing = False
        self._sync()
        self._emit()

    def _on_b_shape(self):
        if self._resizing:
            return
        self._resizing = True
        self.b_grid.set_shape(self.b_rows.value(), self.b_cols.value(), keep=True)
        self._resizing = False
        self._sync()
        self._emit()

    def _sync(self):
        ra, ca = self.a_grid.shape()
        rb, cb = self.b_grid.shape()
        self.hint.setText(
            "A {}×{} · B {}×{} · b {}×1 ，空白格按 0 计算，可填 a、k 这类字母".format(ra, ca, rb, cb, ra)
        )
        self.bvec_hint.setText("b 现在是 {} 个数".format(ra))
        idx = self.tabs.currentIndex()
        tip = {
            0: "主矩阵 A：大多数运算都从这里取数据",
            1: "矩阵 B：做 A±B、A×B 时需要它与 A 匹配",
            2: "向量 b：解 Ax = b 时使用，行数跟随 A",
        }
        self.hint.setToolTip(tip.get(idx, ""))

    def _emit(self):
        self.changed.emit()

    def _clear_current(self):
        idx = self.tabs.currentIndex()
        if idx == 0:
            self.a_grid.clear_all()
        elif idx == 1:
            self.b_grid.clear_all()
        else:
            self.bvec.clear_all()
        self._emit()

    # -- 对外 -------------------------------------------------------------
    def matrix_a(self):
        return self.a_grid.matrix()

    def matrix_b(self):
        return self.b_grid.matrix()

    def vector_b(self):
        return [row[0] for row in self.bvec.matrix()]

    def load(self, a, b, bvec):
        self._resizing = True
        ra, ca = len(a), len(a[0])
        rb, cb = len(b), len(b[0])
        self.a_rows.setValue(ra)
        self.a_cols.setValue(ca)
        self.b_rows.setValue(rb)
        self.b_cols.setValue(cb)
        self.a_grid.set_shape(ra, ca, keep=False)
        self.b_grid.set_shape(rb, cb, keep=False)
        self.bvec.set_shape(ra, 1, keep=False)
        self._resizing = False
        self.a_grid.set_texts(a)
        self.b_grid.set_texts(b)
        self.bvec.set_texts([[v] for v in bvec])
        self.tabs.setCurrentIndex(0)
        self._sync()
        self._emit()
        self.a_grid._edits[0][0].setFocus()


# --------------------------------------------------------------------------
# 中间运算面板
# --------------------------------------------------------------------------

GROUPS = [
    (
        "常用运算",
        [
            ("A + B", "add", "矩阵加法：A、B 必须同型，对应位置相加。"),
            ("A − B", "sub", "矩阵减法：A、B 必须同型，对应位置相减。"),
            ("A × B", "mul", "矩阵乘法：A 的列数要等于 B 的行数。"),
            ("Aᵀ", "transpose", "转置：行变列、列变行。"),
            ("k · A", "scalar", "数乘：A 的每个元素都乘上标量 k。"),
            ("A²", "pow", "矩阵平方：A² = A·A，要求 A 是方阵。"),
        ],
    ),
    (
        "矩阵性质",
        [
            ("|A| 行列式", "det", "行列式 det(A)：只有方阵才有。"),
            ("A⁻¹ 逆矩阵", "inverse", "逆矩阵 A⁻¹：要求行列式不为 0。"),
            ("rank(A) 秩", "rank", "秩：矩阵中线性无关的行（列）的最大数量。"),
            ("tr(A) 迹", "trace", "迹：主对角线元素之和。"),
            ("行最简形", "rref", "把矩阵化简成行最简形，并列出每一步行变换。"),
        ],
    ),
    (
        "线性方程组",
        [
            ("解 Ax = b", "solve", "解线性方程组：b 在左栏“向量 b”标签页里输入。"),
            ("解 Ax = 0", "nullspace", "求零空间：把 A 化成行最简形，自由变量各取 1，得到基础解系。"),
            ("[A|b] 行最简形", "augrref", "把增广矩阵 [A|b] 化成行最简形，竖线右边是常数项；能直接看出有没有解。"),
        ],
    ),
    (
        "含参数",
        [
            ("|A| = 0 求参数", "param", "求使行列式为 0 的参数值：先在格子里填 a、k 这类字母。"),
        ],
    ),
    (
        "特征值",
        [
            ("特征值 / 特征向量", "eig", "求方阵的特征值与对应的特征向量（数值解）。"),
        ],
    ),
    (
        "矩阵分解",
        [
            ("LU 分解", "lu", "把 A 拆成下三角 L 与上三角 U（必要时带置换 P）。"),
            ("QR 分解", "qr", "把 A 拆成列正交矩阵 Q 与上三角矩阵 R。"),
            ("SVD 分解", "svd", "奇异值分解 A = U·Σ·Vᵀ。"),
        ],
    ),
]


class OperationPanel(QFrame):
    opRequested = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("card")
        self.setFixedWidth(296)
        add_shadow(self)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 16, 18, 14)
        lay.setSpacing(10)

        head = QHBoxLayout()
        head.setSpacing(8)
        head.addWidget(step_badge("2"))
        title = QLabel("选择运算")
        title.setObjectName("cardTitle")
        head.addWidget(title)
        head.addStretch(1)
        lay.addLayout(head)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        body = QWidget()
        body.setStyleSheet("background: transparent;")
        bl = QVBoxLayout(body)
        bl.setContentsMargins(0, 2, 6, 2)
        bl.setSpacing(10)

        self._buttons = []
        for gname, items in GROUPS:
            gtitle = QLabel(gname)
            gtitle.setObjectName("groupTitle")
            bl.addWidget(gtitle)
            grid = QGridLayout()
            grid.setHorizontalSpacing(8)
            grid.setVerticalSpacing(8)
            for idx, (label, op, tip) in enumerate(items):
                btn = QPushButton(label)
                btn.setProperty("role", "op")
                btn.setCursor(Qt.CursorShape.PointingHandCursor)
                btn.setToolTip(tip)
                btn.setMinimumHeight(34)
                btn.clicked.connect(lambda _checked=False, o=op: self.opRequested.emit(o))
                if len(items) == 1:
                    grid.addWidget(btn, 0, 0, 1, 2)
                else:
                    grid.addWidget(btn, idx // 2, idx % 2)
                self._buttons.append(btn)
            bl.addLayout(grid)
            if gname == "常用运算":
                krow = QHBoxLayout()
                krow.setSpacing(6)
                klabel = QLabel("标量 k =")
                klabel.setObjectName("hint")
                self.k_edit = QLineEdit("2")
                self.k_edit.setObjectName("k")
                self.k_edit.setFixedWidth(58)
                self.k_edit.setFixedHeight(26)
                self.k_edit.setAlignment(Qt.AlignmentFlag.AlignCenter)
                self.k_edit.setFont(mkfont(MATH_FAMILY, 11))
                self.k_edit.setToolTip("k·A 里用到的标量，支持 2、1/2、-1.5 这样的写法")
                khint = QLabel("用于 k · A")
                khint.setObjectName("hint")
                krow.addWidget(klabel)
                krow.addWidget(self.k_edit)
                krow.addWidget(khint)
                krow.addStretch(1)
                bl.addLayout(krow)

        bl.addStretch(1)
        scroll.setWidget(body)
        lay.addWidget(scroll, 1)

        foot = QLabel("点任意按钮即可，不需要额外设置")
        foot.setObjectName("hint")
        foot.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(foot)

    # 修正上面 lambda 语法（写成方法，避免 py 解析问题）
    def _connect(self, btn, op):
        btn.clicked.connect(lambda _checked=False, o=op: self.opRequested.emit(o))


# --------------------------------------------------------------------------
# 右侧结果面板
# --------------------------------------------------------------------------

class ResultPanel(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("card")
        add_shadow(self)
        self.decimal = False
        self._plain = []

        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 16, 20, 16)
        lay.setSpacing(10)

        head = QHBoxLayout()
        head.setSpacing(8)
        head.addWidget(step_badge("3"))
        title = QLabel("结果")
        title.setObjectName("cardTitle")
        head.addWidget(title)
        head.addStretch(1)
        self.dec_chk = QCheckBox("小数")
        self.dec_chk.setToolTip("默认用分数精确显示，勾选后改用小数")
        head.addWidget(self.dec_chk)
        self.copy_btn = QPushButton("复制")
        self.copy_btn.setProperty("role", "ghost")
        self.copy_btn.setFont(mkfont(UI_FAMILY, 9))
        self.copy_btn.setFixedHeight(26)
        self.copy_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.copy_btn.setToolTip("把当前结果复制成纯文本")
        self.copy_btn.clicked.connect(self.copy_text)
        head.addWidget(self.copy_btn)
        lay.addLayout(head)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.content = QWidget()
        self.content.setStyleSheet("background: transparent;")
        self.cl = QVBoxLayout(self.content)
        self.cl.setContentsMargins(2, 4, 8, 4)
        self.cl.setSpacing(12)
        self.scroll.setWidget(self.content)
        lay.addWidget(self.scroll, 1)

        self.copy_btn.hide()

    # -- 基础 -------------------------------------------------------------
    def fmt_value(self, v):
        return pretty_num(self._fmt_raw(v))

    def _fmt_raw(self, v):
        if isinstance(v, sy.Rat):
            return sy.fmt(v)
        if isinstance(v, Fraction):
            return la.fmt_float(float(v), 6) if self.decimal else la.fmt_frac(v)
        if isinstance(v, complex):
            return fmt_complex(v)
        if isinstance(v, float):
            return la.fmt_float(v)
        return str(v)

    def _reset(self):
        while self.cl.count():
            item = self.cl.takeAt(0)
            w = item.widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()
        self._plain = []

    def copy_text(self):
        if not self._plain:
            return
        QApplication.clipboard().setText("\n".join(self._plain))
        self.copy_btn.setText("已复制")
        QTimer.singleShot(1400, lambda: self.copy_btn.setText("复制"))

    # -- 空状态 -----------------------------------------------------------
    def show_empty(self):
        self._reset()
        self.copy_btn.hide()

        wrap = QWidget()
        v = QVBoxLayout(wrap)
        v.setContentsMargins(8, 40, 8, 8)
        v.setSpacing(12)
        v.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignHCenter)

        orb = QLabel("λ")
        orb.setAlignment(Qt.AlignmentFlag.AlignCenter)
        orb.setFixedSize(72, 72)
        orb.setFont(mkfont(SERIF_FAMILY, 30, QFont.Weight.DemiBold))
        orb.setStyleSheet(
            "background:#EAF2EE;border-radius:36px;color:#1F6F5C;"
        )
        v.addWidget(orb, 0, Qt.AlignmentFlag.AlignHCenter)

        t = QLabel("结果会出现在这里")
        t.setFont(mkfont(UI_FAMILY, 15, QFont.Weight.DemiBold))
        t.setAlignment(Qt.AlignmentFlag.AlignCenter)
        t.setStyleSheet("color:{};".format(INK))
        v.addWidget(t, 0, Qt.AlignmentFlag.AlignHCenter)

        sub = QLabel(
            "左栏填上数字或字母，再点中间任意按钮。\n"
            "想先看例子的话，右上角「示例案例」里有现成的。"
        )
        sub.setFont(mkfont(UI_FAMILY, 10.5))
        sub.setStyleSheet("color:{};line-height:160%;".format(MUTED))
        sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
        v.addWidget(sub, 0, Qt.AlignmentFlag.AlignHCenter)

        chips = QHBoxLayout()
        chips.setSpacing(8)
        chips.addStretch(1)
        for label, op in [
            ("算 |A|", "det"),
            ("求逆", "inverse"),
            ("解 Ax=b", "solve"),
            ("看特征值", "eig"),
        ]:
            b = QPushButton(label)
            b.setProperty("role", "chip")
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _=False, o=op: self._chip_clicked(o))
            chips.addWidget(b)
        chips.addStretch(1)
        v.addSpacing(4)
        v.addLayout(chips)

        self.cl.addWidget(wrap)
        self.cl.addStretch(1)

    _chip_signal = pyqtSignal(str)

    def _chip_clicked(self, op):
        self._chip_signal.emit(op)

    # -- 结果块 -----------------------------------------------------------
    def begin(self, title, subtitle=""):
        self._reset()
        self._plain.append(title)
        lab = QLabel(title)
        lab.setObjectName("resultTitle")
        lab.setWordWrap(True)
        self.cl.addWidget(lab)
        if subtitle:
            sublab = QLabel(subtitle)
            sublab.setObjectName("resultSub")
            sublab.setWordWrap(True)
            self.cl.addWidget(sublab)
        self.copy_btn.show()

    def add_matrix(self, label, m, sep=None):
        wrap = QWidget()
        v = QVBoxLayout(wrap)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(3)
        if label:
            l = QLabel(label)
            l.setObjectName("blockLabel")
            l.setWordWrap(True)
            v.addWidget(l)
        mw = MatrixWidget(m, self.fmt_value, sep=sep)
        v.addWidget(mw)
        self.cl.addWidget(wrap)
        text = matrix_plain(m, self.fmt_value)
        self._plain.append((label + "\n" if label else "") + text)

    def add_scalar(self, label, value_text):
        row = QWidget()
        h = QHBoxLayout(row)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(12)
        if label:
            l = QLabel(label)
            l.setObjectName("blockLabel")
            h.addWidget(l, 0, Qt.AlignmentFlag.AlignBottom)
        pix = _math_pixmap(value_text, 26)
        if pix is not None:
            vl = QLabel()
            vl.setObjectName("scalarValue")
            vl.setPixmap(pix)
            vl.setToolTip(value_text)
            vl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            h.addWidget(vl, 0, Qt.AlignmentFlag.AlignBottom)
            h.addStretch(1)
            self.cl.addWidget(row)
            self._plain.append((label + " " if label else "") + value_text)
            return vl
        val = QLabel(value_text)
        val.setObjectName("scalarValue")
        val.setFont(mkfont(SERIF_FAMILY, 26, QFont.Weight.DemiBold))
        val.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        h.addWidget(val, 0, Qt.AlignmentFlag.AlignBottom)
        h.addStretch(1)
        self.cl.addWidget(row)
        self._plain.append((label + " " if label else "") + value_text)
        return val

    def add_note(self, text, warn=False):
        lab = QLabel(text)
        lab.setObjectName("noteWarn" if warn else "note")
        lab.setWordWrap(True)
        lab.setFont(mkfont(UI_FAMILY, 10))
        self.cl.addWidget(lab)
        self._plain.append(text)

    def add_kv(self, label, value_text):
        lab = QLabel("<span style='color:#8C8577'>{}</span> <span style='color:#211F1B'>{}</span>".format(label, value_text))
        lab.setFont(mkfont(UI_FAMILY, 11))
        lab.setTextFormat(Qt.TextFormat.RichText)
        self.cl.addWidget(lab)
        self._plain.append("{} {}".format(label, value_text))

    def add_steps(self, title, steps):
        if not steps:
            return
        toggle = QToolButton()
        toggle.setObjectName("linkBtn")
        toggle.setCursor(Qt.CursorShape.PointingHandCursor)
        toggle.setText("▸ {}（{} 步）".format(title, len(steps)))
        body = QLabel()
        body.setFont(mkfont(MONO_FAMILY, 9.5))
        body.setStyleSheet("color:{}; background:{}; border-radius:8px; padding:8px 10px;".format(INK_SOFT, THEME[resolve_theme(QApplication.instance())]["card_soft"]))
        shown = steps[:40]
        txt = "\n".join(pretty_num(s) for s in shown)
        if len(steps) > 40:
            txt += "\n…（只显示前 40 步，共 {} 步）".format(len(steps))
        body.setText(txt)
        body.setWordWrap(True)
        body.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        body.hide()

        def toggle_body():
            vis = not body.isVisible()
            body.setVisible(vis)
            toggle.setText(("▾ 收起 " if vis else "▸ ") + "{}（{} 步）".format(title, len(steps)))

        toggle.clicked.connect(toggle_body)
        self.cl.addWidget(toggle)
        self.cl.addWidget(body)
        self._plain.append(title + "：\n" + "\n".join(steps))

    def finish(self):
        """把多余的竖向空间留在底部，别把各块拉开。"""
        self.cl.addStretch(1)
        QTimer.singleShot(0, self._settle)

    def _settle(self):
        """换行标签的高度依赖当前宽度；渲染完再激活一次布局，避免文字被裁。"""
        lay = self.content.layout()
        if lay is not None:
            lay.invalidate()
            lay.activate()
            self.content.updateGeometry()

    def show_error(self, message):
        self._reset()
        self.copy_btn.hide()
        wrap = QWidget()
        v = QVBoxLayout(wrap)
        v.setContentsMargins(4, 24, 4, 4)
        v.setSpacing(10)
        t = QLabel("这个运算暂时算不了")
        t.setObjectName("errTitle")
        v.addWidget(t)
        box = QLabel(message)
        box.setObjectName("noteWarn")
        box.setWordWrap(True)
        box.setFont(mkfont(UI_FAMILY, 10.5))
        v.addWidget(box)
        hint = QLabel("检查一下矩阵大小和数字格式，改完再点一次按钮就好。")
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        v.addWidget(hint)
        v.addStretch(1)
        self.cl.addWidget(wrap)
        self.cl.addStretch(1)


class MatrixWidget(QWidget):
    """只读矩阵显示：数字按小数点对齐，外面手绘方括号。"""

    PAD_X = 16
    PAD_Y = 7
    GAP = 20
    BRACKET = 10

    def __init__(self, matrix, fmt, sep=None):
        super().__init__()
        self._sep = sep
        self._base_font = mkfont(MATH_FAMILY, 15)
        self.setFont(self._base_font)
        self._texts = [[fmt(v) for v in row] for row in matrix]
        self._nrows = len(self._texts)
        self._ncols = max((len(r) for r in self._texts), default=0)
        self._center = any(not plain_number(t) for row in self._texts for t in row)
        self._measure(self._base_font)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def _measure(self, font):
        """按给定字号量一遍：每列小数点左右的宽度、列宽、整体尺寸。"""
        fm = QFontMetricsF(font)
        self._fm = fm
        self._left = []
        self._right = []
        for j in range(self._ncols):
            lw, rw = 0.0, 0.0
            for row in self._texts:
                if j >= len(row):
                    continue
                head, dot, tail = row[j].partition(".")
                lw = max(lw, fm.horizontalAdvance(head))
                if dot:
                    rw = max(rw, fm.horizontalAdvance("." + tail))
            self._left.append(lw)
            self._right.append(rw)

        self._colw = [self._left[j] + self._right[j] + 12 for j in range(self._ncols)]
        if self._center:
            for j in range(self._ncols):
                widest = max((fm.horizontalAdvance(row[j]) for row in self._texts if j < len(row)), default=0.0)
                self._colw[j] = widest + 14
        self._rowh = fm.height() + 6
        self._shrunk = font.pointSizeF() < self._base_font.pointSizeF() - 0.01
        self._div = 14 if (self._sep and 0 < self._sep < self._ncols) else 0
        self._w = int(self.PAD_X * 2 + sum(self._colw) + self.GAP * max(0, self._ncols - 1) + self._div)
        self._h = int(self.PAD_Y * 2 + self._rowh * max(1, self._nrows))
        self.updateGeometry()

    def sizeHint(self):
        return QSize(10, self._h)

    def minimumSizeHint(self):
        return QSize(10, self._h)

    def _fit_font(self):
        """按当前宽度选一个能放下的字号：先按基准字号量，太宽就一档档缩，最小 8pt。"""
        avail = max(80, self.width() - 4)
        self._measure(self._base_font)
        if self._w <= avail:
            self.setFont(self._base_font)
            return
        size = self._base_font.pointSizeF()
        while size > 8.0:
            size = max(8.0, size - 0.5)
            font = mkfont(MATH_FAMILY, size)
            self._measure(font)
            if self._w <= avail:
                self.setFont(font)
                return
        self.setFont(mkfont(MATH_FAMILY, 8.0))

    def resizeEvent(self, event):
        self._fit_font()
        super().resizeEvent(event)

    def paintEvent(self, event):
        self._fit_font()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setFont(self.font())
        fm = self._fm

        # 方括号
        pen = QPen(QColor(INK))
        pen.setWidthF(1.5)
        p.setPen(pen)
        w, h = self.width(), self.height()
        cw = self._w
        x0 = max(0.0, (w - cw) / 2.0) if self._shrunk else 0.0
        lx = x0 + 5
        rx = min(w - 5, x0 + cw - 5)
        top, bot = 4, h - 4
        p.drawLine(QPointF(lx, top), QPointF(lx, bot))
        p.drawLine(QPointF(lx, top), QPointF(lx + self.BRACKET, top))
        p.drawLine(QPointF(lx, bot), QPointF(lx + self.BRACKET, bot))
        p.drawLine(QPointF(rx, top), QPointF(rx, bot))
        p.drawLine(QPointF(rx - self.BRACKET, top), QPointF(rx, top))
        p.drawLine(QPointF(rx - self.BRACKET, bot), QPointF(rx, bot))

        # 增广矩阵的分隔虚线
        if self._div:
            dv = QPen(QColor(150, 143, 128))
            dv.setWidthF(1.0)
            dv.setStyle(Qt.PenStyle.DashLine)
            p.setPen(dv)
            xd = x0 + self.PAD_X + sum(self._colw[:self._sep]) + self.GAP * self._sep + self._div / 2.0
            p.drawLine(QPointF(xd, top + 6), QPointF(xd, bot - 6))
            p.setPen(QPen(QColor(INK)))

        # 数字：小数点对齐（纯数字）或居中（含字母）
        p.setPen(QPen(QColor(INK)))
        for i, row in enumerate(self._texts):
            base = self.PAD_Y + i * self._rowh + (self._rowh + fm.ascent() - fm.descent()) / 2.0
            x = x0 + self.PAD_X
            for j in range(self._ncols):
                if j < len(row):
                    text = row[j]
                    if self._center:
                        pad = (self._colw[j] - fm.horizontalAdvance(text)) / 2.0
                        p.drawText(QPointF(x + pad, base), text)
                    else:
                        head, dot, tail = text.partition(".")
                        neck = x + self._left[j]
                        p.drawText(QPointF(neck - fm.horizontalAdvance(head), base), head)
                        if dot:
                            p.drawText(QPointF(neck, base), "." + tail)
                x += self._colw[j] + self.GAP
                if self._div and (j + 1) == self._sep:
                    x += self._div


# --------------------------------------------------------------------------
# 帮助对话框
# --------------------------------------------------------------------------

HELP_HTML = """
<div style="font-family:'Microsoft YaHei UI'; font-size:13px; color:#3B372F; line-height:170%;">
<h2 style="color:#1F6F5C; font-size:18px; margin:6px 0 2px 0;">三步上手</h2>
<p><b>① 输入</b>：在左栏填矩阵。打开时格子是空的，填数字或字母都行。<br>
<b>② 运算</b>：在中间点一个按钮。<br>
<b>③ 结果</b>：右边立刻显示答案，还有一句通俗解释。</p>

<h2 style="color:#1F6F5C; font-size:18px; margin:18px 0 2px 0;">输入小技巧</h2>
<ul>
<li>支持整数、小数、分数：<b>3</b>、<b>-2.5</b>、<b>1/2</b>、<b>-3/4</b>。</li>
<li>空白格按 <b>0</b> 计算；在格子里按 <b>回车 / Tab</b> 会跳到下一格。</li>
<li>用“行 / 列”两个小框调矩阵大小，已经输入的数字会保留。</li>
<li>向量 b 的行数自动跟随 A；它单独放在“向量 b”标签页。</li>
<li>矩阵最多 6×6，足够应付课程作业。</li>
<li>格子里可以填字母参数：<b>a</b>、<b>k</b>、<b>λ</b>，也能写 <b>a^2 - 3a + 2</b> 这样的式子，一条式子里的乘方用 <b>^</b>。</li>
<li><b>像 MATLAB 那样一行写完</b>：在输入框里写 <b>[1 2 3; 4 5 6]</b>（分号换行，逗号或空格分列），回车或点“填入”；也可以直接把这种文本粘贴到任意格子，整张矩阵会一次填好。前面带 <b>A =</b> 也认。</li>
<li><b>增广矩阵</b>：写成 <b>[1 2 3 | 4; 5 6 7 | 8]</b>，竖线右边就是常数项。填入后 A 和“向量 b”会同时填好，点“<b>[A|b] 行最简形</b>”就能化成带竖线的最简形。</li>
<li><b>能写 LaTeX</b>：希腊字母写 <b>\\alpha</b>、<b>\\lambda</b>、<b>\\beta</b>、<b>\\pi</b> 等；<b>\\frac{1}{2}</b> 就是二分之一，<b>x^{2}</b> 就是 x 的平方。整张矩阵也可以直接写 <b>\\begin{bmatrix} 1 &amp; 2 \\\\ 3 &amp; 4 \\end{bmatrix}</b>。单元格里的写法会原样保留，计算时按 LaTeX 解释。</li>
</ul>

<h2 style="color:#1F6F5C; font-size:18px; margin:18px 0 2px 0;">带未知数（参数）怎么算</h2>
<p>格子里填字母，就是含参数的矩阵。这类题目一般是三种问法：</p>
<ul>
<li><b>把式子算出来</b>：加减、乘、转置、数乘、平方、行列式、逆矩阵、秩、迹、行最简形、解 Ax = b，结果会保留参数，写成 2(a + 2)(a − 1)² 这种样子。</li>
<li><b>问参数取什么值时矩阵不可逆</b>：点“<b>|A| = 0 求参数</b>”，会给出因式分解和具体的根，例如 a = −2、a = 1。</li>
<li><b>问参数取什么值时方程组有唯一解 / 无穷多解 / 无解</b>：点“解 Ax = b”。一般取值下先给唯一解（分式形式），再单独列出让 |A| = 0 的那几个取值，逐个说明此时是无解还是无穷多解。</li>
</ul>
<p><b>零空间</b>：点“解 Ax = 0”。先给 rank 和解空间维数，再逐个列出基向量 ξ₁、ξ₂…，最后给通解 x = t₁ξ₁ + t₂ξ₂ + …。含参数时按一般取值算，并提示参数取特殊值会改变维数。</p>
<p style="color:#8C8577;">限制：一次只处理一个字母参数；特征值、LU、QR、SVD 需要具体数字，含参数时会给出提示；五次以上的方程只能用近似值；除过含两个参数的式子（如 ab − 1）时无法自动列举，会让你代数字再看。</p><p style="color:#8C8577;">“行最简形”先给一张<span style="color:#1F6F5C;">保留参数</span>的阶梯形——它只用交换、乘非零常数、加倍数，对任何参数取值都成立，参数原样留在矩阵里（比如末尾一行写 0 0 a − 6）。你要的“带未知数的结果矩阵”就是这张。再往下才分情况：a − 6 ≠ 0 时能继续化成最简形，a = 6 时那一步不成立，另给最简形和秩。</p>

<h2 style="color:#1F6F5C; font-size:18px; margin:18px 0 2px 0;">每个按钮做什么</h2>
<table cellpadding="6" cellspacing="0" style="font-size:12.5px;">
<tr><td style="color:#1F6F5C; width:120px;"><b>A + B / A − B</b></td><td>同型矩阵对应位置相加减</td></tr>
<tr><td style="color:#1F6F5C;"><b>A × B</b></td><td>矩阵乘法，要求 A 的列数 = B 的行数</td></tr>
<tr><td style="color:#1F6F5C;"><b>Aᵀ / k·A / A²</b></td><td>转置、数乘、矩阵平方</td></tr>
<tr><td style="color:#1F6F5C;"><b>|A| 行列式</b></td><td>方阵的行列式，精确分数结果</td></tr>
<tr><td style="color:#1F6F5C;"><b>A⁻¹ 逆矩阵</b></td><td>行列式不为 0 时才有逆矩阵</td></tr>
<tr><td style="color:#1F6F5C;"><b>rank(A) 秩</b></td><td>线性无关的行（列）的最大数量</td></tr>
<tr><td style="color:#1F6F5C;"><b>tr(A) 迹</b></td><td>主对角线元素之和</td></tr>
<tr><td style="color:#1F6F5C;"><b>行最简形</b></td><td>先给保留参数的阶梯形，再按参数取值给出最简形，附每一步行变换</td></tr>
<tr><td style="color:#1F6F5C;"><b>解 Ax = b</b></td><td>自动判断唯一解 / 无穷多解 / 无解</td></tr>
<tr><td style="color:#1F6F5C;"><b>解 Ax = 0</b></td><td>零空间：给 Ax = 0 的基础解系和通解</td></tr>
<tr><td style="color:#1F6F5C;"><b>[A|b] 行最简形</b></td><td>把增广矩阵化成最简形，竖线右边是常数项，顺带告诉你有解 / 无解 / 无穷多解</td></tr>
<tr><td style="color:#1F6F5C;"><b>特征值 / 特征向量</b></td><td>数值求解，按实部从大到小排列</td></tr>
<tr><td style="color:#1F6F5C;"><b>LU / QR / SVD</b></td><td>三种常见矩阵分解，结果都带说明</td></tr>
<tr><td style="color:#1F6F5C;"><b>|A| = 0 求参数</b></td><td>含字母参数时，解出使矩阵不可逆的参数值</td></tr>
</table>

<h2 style="color:#1F6F5C; font-size:18px; margin:18px 0 2px 0;">结果里的分数和小数</h2>
<p>结果默认用分数精确显示（例如 1/3，而不是 0.333333）。点结果区右上角的“小数”可以切换成小数；再取消勾选就回到分数。</p>

<h2 style="color:#1F6F5C; font-size:18px; margin:18px 0 2px 0;">常见问题</h2>
<p><b>提示“尺寸不同”？</b> 加减法要求 A、B 同行同列；乘法要求 A 的列数等于 B 的行数。<br>
<b>提示“不可逆”？</b> 说明行列式为 0，这个矩阵没有逆矩阵。<br>
<b>红字报错？</b> 多半是某个格子里的内容不是数字，按提示的行列位置改掉即可。<br>
<b>参数写不进去？</b> 字母用小写（a–z）或希腊字母（λ、α、β、π 等，可以直接写 Unicode，也可以写 \\alpha 这种 LaTeX）；乘方用 <b>^</b>，例如 <b>a^2</b> 或 <b>a^{2}</b>。<br>
<b>想算特征值但矩阵里有参数？</b> 先点“|A| = 0 求参数”把参数求出来，代回去再算特征值。</p>

<p style="margin-top:18px; padding-top:10px; border-top:1px solid #E7E1D6; color:#8C8577; font-size:12px;">
本软件完全免费、离线运行：不联网、无广告、不需要注册账号，计算结果只留在你的电脑上。<br>
线代计算器 v1.5 · 用 PyQt6 构建
</p>
</div>
"""


class HelpDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("使用帮助 · 线代计算器")
        self.resize(680, 620)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 16, 16, 14)
        lay.setSpacing(10)
        browser = QTextBrowser()
        browser.setObjectName("helpBody")
        browser.setOpenExternalLinks(False)
        browser.setHtml(themed_html(HELP_HTML))
        lay.addWidget(browser, 1)
        btn = QPushButton("知道了")
        btn.setProperty("role", "ghost")
        btn.setFixedHeight(34)
        btn.clicked.connect(self.accept)
        lay.addWidget(btn, 0, Qt.AlignmentFlag.AlignRight)


# --------------------------------------------------------------------------
# 主窗口
# --------------------------------------------------------------------------

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("线代计算器")
        screen = QApplication.primaryScreen()
        if screen is not None:
            avail = screen.availableGeometry()
            w = min(1280, int(avail.width() * 0.84))
            h = min(860, int(avail.height() * 0.84))
            self.resize(w, h)
            self.move(avail.x() + (avail.width() - w) // 2,
                      avail.y() + (avail.height() - h) // 2)
        else:
            self.resize(1240, 800)
        self.setMinimumSize(1000, 640)
        icon_path = os.path.join(HERE, "assets", "icon.png")
        if os.path.exists(icon_path):
            self.setWindowIcon(QIcon(icon_path))

        self._last_op = None
        self._examples = self._example_data()

        central = QWidget()
        central.setObjectName("root")
        root = QVBoxLayout(central)
        root.setContentsMargins(24, 16, 24, 8)
        root.setSpacing(12)

        root.addWidget(self._build_header())

        body = QHBoxLayout()
        body.setSpacing(16)
        self.inputs = InputPanel()
        self.ops = OperationPanel()
        self.result = ResultPanel()
        body.addWidget(self.inputs)
        body.addWidget(self.ops)
        body.addWidget(self.result, 1)
        root.addLayout(body, 1)

        root.addWidget(self._build_status())
        self.setCentralWidget(central)

        self.ops.opRequested.connect(self.run_op)
        self.result._chip_signal.connect(self.run_op)
        self.inputs.changed.connect(self._on_input_changed)
        self.result.dec_chk.toggled.connect(self._on_decimal_toggled)

        self._start_blank()

    def _start_blank(self):
        self.inputs.clear_all()
        self.result.show_empty()
        self.status.setText("就绪 · 在左边填数字，或从右上角「示例案例」挑一个")

    # -- 顶部 -------------------------------------------------------------
    def _build_header(self):
        w = QWidget()
        h = QHBoxLayout(w)
        h.setContentsMargins(2, 0, 2, 0)
        h.setSpacing(10)

        titles = QVBoxLayout()
        titles.setSpacing(0)
        title = QLabel("线代计算器")
        title.setObjectName("appTitle")
        title.setFont(mkfont(SERIF_FAMILY, 23, QFont.Weight.Bold))
        titles.addWidget(title)
        sub = QLabel("LINEAR ALGEBRA  ·  矩阵 · 行列式 · 方程组 · 特征值")
        sub.setObjectName("appSub")
        f = mkfont(UI_FAMILY, 7.6)
        f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1.4)
        sub.setFont(f)
        titles.addWidget(sub)
        h.addLayout(titles)
        h.addStretch(1)

        self.ex_btn = QToolButton()
        self.ex_btn.setObjectName("menuBtn")
        self.ex_btn.setText("示例案例  ▾")
        self.ex_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.ex_btn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QMenu(self.ex_btn)
        for i, ex in enumerate(self._examples):
            act = QAction(ex["name"], menu)
            act.triggered.connect(lambda _=False, idx=i: self.load_example(idx))
            menu.addAction(act)
        self.ex_btn.setMenu(menu)
        h.addWidget(self.ex_btn)

        self.theme_btn = QToolButton()
        self.theme_btn.setObjectName("menuBtn")
        self.theme_btn.setText("外观  ▾")
        self.theme_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.theme_btn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        theme_menu = QMenu(self.theme_btn)
        self._theme_actions = {}
        for key, label in (("auto", "跟随系统"), ("light", "浅色"), ("dark", "深色")):
            act = QAction(label, theme_menu)
            act.setCheckable(True)
            act.triggered.connect(lambda _=False, m=key: self.set_theme_mode(m))
            theme_menu.addAction(act)
            self._theme_actions[key] = act
        self.theme_btn.setMenu(theme_menu)
        self._sync_theme_actions()
        h.addWidget(self.theme_btn)

        help_btn = QPushButton("使用帮助")
        help_btn.setProperty("role", "ghost")
        help_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        help_btn.setFixedHeight(34)
        help_btn.clicked.connect(self.show_help)
        h.addWidget(help_btn)
        return w

    def set_theme_mode(self, mode):
        global THEME_MODE
        THEME_MODE = mode
        QSettings("linalg", "calculator").setValue("theme", mode)
        apply_theme(QApplication.instance(), mode)
        self._sync_theme_actions()
        self._studio_repaint()

    def _sync_theme_actions(self):
        if not getattr(self, "_theme_actions", None):
            return
        for key, act in self._theme_actions.items():
            act.setChecked(key == THEME_MODE)

    def _studio_repaint(self):
        for w in (self.inputs, self.ops, self.result):
            w.style().unpolish(w)
            w.style().polish(w)
            w.update()

    def _build_status(self):
        w = QWidget()
        h = QHBoxLayout(w)
        h.setContentsMargins(4, 0, 4, 0)
        self.status = QLabel("全部计算都在本机完成 · 不上传任何数据")
        self.status.setObjectName("status")
        h.addWidget(self.status)
        h.addStretch(1)
        ver = QLabel("v1.5 · 免费")
        ver.setObjectName("status")
        h.addWidget(ver)
        return w

    def _on_input_changed(self):
        ra, ca = self.inputs.a_grid.shape()
        rb, cb = self.inputs.b_grid.shape()
        if not self.status.text().startswith(("已计算", "计算失败", "已载入")):
            self.status.setText(
                "就绪 · A {}×{} · B {}×{} · b {}×1 · 全部计算在本机完成".format(ra, ca, rb, cb, ra)
            )
        self.status.setStyleSheet("color:{};".format(MUTED))

    def _on_decimal_toggled(self, checked):
        self.result.decimal = checked
        if self._last_op:
            self.run_op(self._last_op)

    # -- 示例 -------------------------------------------------------------
    @staticmethod
    def _example_data():
        return [
            {
                "name": "3×3 可逆矩阵（经典练习）",
                "a": [["2", "1", "0"], ["1", "2", "1"], ["0", "1", "2"]],
                "b": [["1", "0", "0"], ["0", "1", "0"], ["0", "0", "1"]],
                "bvec": ["1", "0", "1"],
            },
            {
                "name": "奇异矩阵（行列式为 0）",
                "a": [["1", "2", "3"], ["2", "4", "6"], ["1", "1", "1"]],
                "b": [["1", "0", "0"], ["0", "1", "0"], ["0", "0", "1"]],
                "bvec": ["1", "2", "3"],
            },
            {
                "name": "对称矩阵（特征值全是整数）",
                "a": [["2", "1", "1"], ["1", "2", "1"], ["1", "1", "2"]],
                "b": [["0", "1", "0"], ["1", "0", "1"], ["0", "1", "0"]],
                "bvec": ["3", "3", "3"],
            },
            {
                "name": "含参数矩阵 |A| = 0 求 a",
                "a": [["a", "1", "1"], ["1", "a", "1"], ["1", "1", "a"]],
                "b": [["1", "0", "0"], ["0", "1", "0"], ["0", "0", "1"]],
                "bvec": ["1", "1", "1"],
            },
            {
                "name": "2×2 快速试手",
                "a": [["1", "2"], ["3", "4"]],
                "b": [["2", "0"], ["1", "2"]],
                "bvec": ["5", "6"],
            },
        ]

    def load_example(self, idx):
        ex = self._examples[idx]
        self.inputs.load(ex["a"], ex["b"], ex["bvec"])
        self.result.show_empty()
        self.status.setText("已载入示例：" + ex["name"])
        self.status.setStyleSheet("color:{};".format(ACCENT))

    def show_help(self):
        dlg = HelpDialog(self)
        dlg.exec()

    # -- 运算入口 ---------------------------------------------------------
    def _status_ok(self, text):
        self.status.setText(text)
        self.status.setStyleSheet("color:{};".format(ACCENT))

    def _status_err(self, text):
        self.status.setText(text)
        self.status.setStyleSheet("color:{};".format(WARN))

    def run_op(self, op):
        if not op:
            return
        self._last_op = op
        self.result.decimal = self.result.dec_chk.isChecked()
        try:
            A = self.inputs.matrix_a()
            B = self.inputs.matrix_b()
            b = self.inputs.vector_b()
            k = sy.parse_cell(self.ops.k_edit.text())
            self._dispatch(op, A, B, b, k)
            self.result.finish()
        except la.LinalgError as exc:
            self.result.show_error(str(exc))
            self._status_err("计算失败：" + str(exc))
        except Exception as exc:  # 兜底，别让界面崩掉
            self.result.show_error("程序遇到一个意外问题：{}".format(exc))
            self._status_err("计算失败：{}".format(exc))

    def _shape_of(self, m):
        return "{}×{}".format(len(m), len(m[0]))

    @staticmethod
    def _is_symbolic(A, B, b, k):
        for M in (A, B, [[k]]):
            for row in M:
                for v in row:
                    if isinstance(v, sy.Rat) and not v.is_const():
                        return True
        for v in b:
            if isinstance(v, sy.Rat) and not v.is_const():
                return True
        return False

    def _dispatch(self, op, A, B, b, k):
        r = self.result
        if self._is_symbolic(A, B, b, k):
            return self._dispatch_sym(op, A, B, b, k)
        if op == "param":
            raise la.LinalgError("“求参数”需要 A 里含字母参数，比如把某个格子填成 a。")
        if op == "add":
            res = la.add(A, B)
            r.begin("A + B", "矩阵加法 · {} + {}".format(self._shape_of(A), self._shape_of(B)))
            r.add_matrix("", res)
            r.add_note("对应位置相加。矩阵加法满足交换律：A + B = B + A。")
            self._status_ok("已计算：A + B")
        elif op == "sub":
            res = la.sub(A, B)
            r.begin("A − B", "矩阵减法 · {} − {}".format(self._shape_of(A), self._shape_of(B)))
            r.add_matrix("", res)
            r.add_note("对应位置相减。注意 A − B 和 B − A 一般不一样。")
            self._status_ok("已计算：A − B")
        elif op == "mul":
            res = la.matmul(A, B)
            r.begin("A × B", "矩阵乘法 · {} × {}".format(self._shape_of(A), self._shape_of(B)))
            r.add_matrix("", res)
            r.add_note("左边矩阵的每一行，点乘右边矩阵的每一列。矩阵乘法不满足交换律，A×B 与 B×A 通常不相等。")
            self._status_ok("已计算：A × B")
        elif op == "transpose":
            res = la.transpose(A)
            r.begin("Aᵀ", "转置 · {} → {}".format(self._shape_of(A), self._shape_of(res)))
            r.add_matrix("", res)
            r.add_note("行变列、列变行。再转置一次就回到原来的 A。")
            self._status_ok("已计算：Aᵀ")
        elif op == "scalar":
            res = la.scalar_mul(A, k)
            r.begin("{} · A".format(self.result.fmt_value(k)), "数乘 · k = {}".format(self.result.fmt_value(k)))
            r.add_matrix("", res)
            r.add_note("矩阵的每个元素都乘 k。k 可以在中间“标量 k”框里改。")
            self._status_ok("已计算：k · A")
        elif op == "pow":
            res = la.matpow(A, 2)
            r.begin("A²", "矩阵平方 · {} × {}".format(self._shape_of(A), self._shape_of(A)))
            r.add_matrix("", res)
            r.add_note("先检查 A 是方阵，再计算 A·A。")
            self._status_ok("已计算：A²")
        elif op == "det":
            val = la.det(A)
            r.begin("det(A)", "行列式 · {}".format(self._shape_of(A)))
            r.add_scalar("|A| =", r.fmt_value(val))
            if val == 0:
                r.add_note("行列式为 0，说明 A 是奇异矩阵：它不可逆，Ax = 0 有非零解。")
            else:
                r.add_note("行列式不为 0，说明 A 可逆，而且它的行列式等于全部特征值之积。")
            self._status_ok("已计算：|A| = {}".format(r.fmt_value(val)))
        elif op == "inverse":
            res = la.inverse(A)
            r.begin("A⁻¹", "逆矩阵 · {}".format(self._shape_of(A)))
            r.add_matrix("", res)
            r.add_note("验算方法：把 A 和这个结果相乘，应该得到单位矩阵 I。")
            self._status_ok("已计算：A⁻¹")
        elif op == "rank":
            val = la.rank(A)
            r.begin("rank(A)", "秩 · {}".format(self._shape_of(A)))
            r.add_scalar("rank(A) =", str(val))
            full = min(len(A), len(A[0]))
            if val == full:
                r.add_note("秩等于 min(行数, 列数) = {}，是满秩矩阵，行（列）向量线性无关。".format(full))
            else:
                r.add_note("秩为 {}，比 min(行数, 列数) = {} 小，所以行（列）向量线性相关。".format(val, full))
            self._status_ok("已计算：rank(A) = {}".format(val))
        elif op == "trace":
            val = la.trace(A)
            r.begin("tr(A)", "迹 · {}".format(self._shape_of(A)))
            r.add_scalar("tr(A) =", r.fmt_value(val))
            r.add_note("主对角线元素之和。迹还等于全部特征值之和。")
            self._status_ok("已计算：tr(A) = {}".format(r.fmt_value(val)))
        elif op == "rref":
            res, steps = la.rref(A)
            r.begin("A 的行最简形", "行变换 · {}".format(self._shape_of(A)))
            r.add_matrix("", res)
            r.add_note("行最简形：每个主元都是 1，且主元所在列的其他元素都是 0。它是解方程组和求秩的基础。")
            r.add_steps("行变换过程", steps)
            self._status_ok("已计算：行最简形")

        elif op == "augrref":
            self._render_augrref(A, b)
        elif op == "nullspace":
            self._render_nullspace(la.nullspace(A), A)
        elif op == "solve":
            res = la.solve(A, b)
            self._render_solve(res, A, b)
        elif op == "eig":
            res = la.eigen(A)
            self._render_eig(res, A)
        elif op == "lu":
            res = la.lu(A)
            r.begin("LU 分解", "PA = LU · {}".format(self._shape_of(A)))
            r.add_matrix("P（置换矩阵）", res["P"])
            r.add_matrix("L（单位下三角）", res["L"])
            r.add_matrix("U（上三角）", res["U"])
            note = "满足 P·A = L·U。"
            if res["swaps"]:
                note += "这次消元交换了 {} 次行，所以 P 不是单位矩阵。".format(res["swaps"])
            else:
                note += "这次消元不需要交换行，P 正好是单位矩阵。"
            if res["singular"]:
                note += " U 的对角线上有 0，说明 A 是奇异矩阵。"
            r.add_note(note)
            self._status_ok("已计算：LU 分解")
        elif op == "qr":
            Q, R = la.qr(A)
            r.begin("QR 分解", "A = Q·R · {}".format(self._shape_of(A)))
            r.add_matrix("Q（列正交，长度为 1）", Q)
            r.add_matrix("R（上三角）", R)
            r.add_note("Q 的每一列都是单位向量且两两正交，R 是上三角矩阵。结果保留 6 位小数。")
            self._status_ok("已计算：QR 分解")
        elif op == "svd":
            res = la.svd(A)
            r.begin("SVD 分解", "A = U·Σ·Vᵀ · {}".format(self._shape_of(A)))
            r.add_kv("奇异值：", "、".join(la.fmt_float(x) for x in res["singular_values"]))
            r.add_matrix("U", res["U"])
            r.add_matrix("Σ（奇异值矩阵）", res["S"])
            r.add_matrix("Vᵀ", res["Vt"])
            r.add_note("任意矩阵都能做奇异值分解，奇异值都是非负数。结果保留 6 位小数。")
            self._status_ok("已计算：SVD 分解")
        else:
            raise la.LinalgError("未知运算。")

    # -- 含参数（符号）运算 ----------------------------------------------
    def _dispatch_sym(self, op, A, B, b, k):
        r = self.result
        if op in ("eig", "lu", "qr", "svd"):
            raise la.LinalgError(
                "特征值、LU、QR、SVD 需要对具体数字计算。含参数时先把参数代成数字，"
                "或者先用“|A| = 0 求参数”把参数求出来。"
            )
        if op == "add":
            res = sy.add(A, B)
            r.begin("A + B", "矩阵加法 · {} + {}（含参数）".format(self._shape_of(A), self._shape_of(B)))
            r.add_matrix("", res)
            r.add_note("对应位置相加，参数原样保留。结果是一个恒等式，参数取任何值都成立。")
            self._status_ok("已计算：A + B")
        elif op == "sub":
            res = sy.sub(A, B)
            r.begin("A − B", "矩阵减法 · {} − {}（含参数）".format(self._shape_of(A), self._shape_of(B)))
            r.add_matrix("", res)
            r.add_note("对应位置相减，参数原样保留。")
            self._status_ok("已计算：A − B")
        elif op == "mul":
            res = sy.mul(A, B)
            r.begin("A × B", "矩阵乘法 · {} × {}（含参数）".format(self._shape_of(A), self._shape_of(B)))
            r.add_matrix("", res)
            r.add_note("按矩阵乘法逐行点乘列，参数在展开时会自然合并。")
            self._status_ok("已计算：A × B")
        elif op == "transpose":
            res = sy.transpose(A)
            r.begin("Aᵀ", "转置 · {} → {}（含参数）".format(self._shape_of(A), self._shape_of(res)))
            r.add_matrix("", res)
            r.add_note("行变列、列变行。")
            self._status_ok("已计算：Aᵀ")
        elif op == "scalar":
            res = sy.scalar_mul(A, k)
            r.begin("{} · A".format(r.fmt_value(k)), "数乘 · 矩阵每个元素都乘 {}".format(r.fmt_value(k)))
            r.add_matrix("", res)
            r.add_note("矩阵的每个元素都乘 k。k 也可以在“标量 k”框里写成 a 这样的参数。")
            self._status_ok("已计算：k · A")
        elif op == "pow":
            res = sy.matpow(A, 2)
            r.begin("A²", "矩阵平方 · {} × {}".format(self._shape_of(A), self._shape_of(A)))
            r.add_matrix("", res)
            r.add_note("先检查 A 是方阵，再计算 A·A。")
            self._status_ok("已计算：A²")
        elif op == "det":
            val = sy.det(A)
            r.begin("det(A)", "行列式 · {}（含参数）".format(self._shape_of(A)))
            r.add_scalar("|A| =", r.fmt_value(val))
            self._sym_det_notes(val)
            self._status_ok("已计算：|A| = {}".format(r.fmt_value(val)))
        elif op == "inverse":
            res = sy.inverse(A)
            r.begin("A⁻¹", "逆矩阵 · {}（含参数）".format(self._shape_of(A)))
            r.add_matrix("", res)
            r.add_note("把 A 和这个结果相乘，等于单位矩阵 I。这是恒等式，参数只要不使 |A| = 0 就成立。")
            self._status_ok("已计算：A⁻¹")
        elif op == "rank":
            val, cases, approx, skipped = sy.rank_cases(A)
            r.begin("rank(A)", "秩 · {}（含参数）".format(self._shape_of(A)))
            r.add_scalar("rank(A) =", str(val))
            lower = [c for c in cases if c["rank"] < val]
            if lower:
                for c in lower:
                    r.add_note(
                        "一般取值下 rank(A) = {}。但当 {} = {} 时，秩只有 {}："
                        "那个取值让某一步的主元变成 0，消元要比原来少一列。".format(
                            val, c["param"], sy.fmt(c["value"]), c["rank"]))
            else:
                r.add_note("这是参数一般取值下的秩，没有特殊取值能让它变小。")
            if approx:
                r.add_note("另外还有一组非有理的参数取值可能让秩变化，这里只给近似值，没有展开。")
            if skipped:
                r.add_note(
                    "消元时还除过 {}，这里面含不止一个参数。它等于 0 时（例如两个参数相等）"
                    "结果会变，这种情况需要把参数代成具体数字再算。".format("、".join(skipped)))
            self._status_ok("已计算：rank(A) = {}".format(val))
        elif op == "trace":
            val = sy.trace(A)
            r.begin("tr(A)", "迹 · {}（含参数）".format(self._shape_of(A)))
            r.add_scalar("tr(A) =", r.fmt_value(val))
            r.add_note("主对角线元素之和，参数原样保留。")
            self._status_ok("已计算：tr(A) = {}".format(r.fmt_value(val)))
        elif op == "rref":
            res, steps, pending = sy.echelon(A)
            has_param = sy.matrix_has_param(A)
            r.begin("A 的行阶梯形" if pending else "A 的行最简形",
                    "行变换 · {}（{}）".format(
                        self._shape_of(A), "保留参数" if pending else "含参数"))
            r.add_matrix("", res)
            if not has_param:
                r.add_note("每一步主元都是具体数字，这就是行最简形。")
                r.add_steps("行变换过程", steps)
                self._status_ok("已计算：行最简形")
            else:
                r.add_note(
                    "这张矩阵对任何参数取值都成立：全程只用“交换、乘非零常数、加倍数”，"
                    "没有除以带参数的主元，所以不必先假设它不为 0。")
                generic, _gsteps, cases, approx, skipped = sy.rref_cases(A)
                generic_rank = sy.rank(A)
                exprs = "、".join(sy.fmt(pv) for _row, _col, pv in pending) if pending else ""
                if pending:
                    r.add_note(
                        "矩阵里保留着 {} 这样的主元表达式。它等于 0 时没法再拿它往下除，"
                        "所以再往下的“最简形”要分情况写：".format(exprs))
                    if not same_matrix(generic, res):
                        r.add_matrix("{} ≠ 0 时，继续化成最简形".format(exprs), generic)
                else:
                    r.add_note("参数落在自由列里，已经是最简形，不用再化简。")
                cases = [c for c in cases if c["rank"] < generic_rank]
                for c in cases:
                    r.add_matrix(
                        "当 {} = {} 时（此时 rank = {}，最简形是）".format(
                            c["param"], sy.fmt(c["value"]), c["rank"]),
                        c["rref"])
                if cases:
                    r.add_note("参数取到这些值时秩会掉，最简形和上面不一样，两种情况都要写。")
                if approx:
                    r.add_note("另外还有非有理的参数取值会让主元为 0，这里只给近似解，没有展开。")
                if skipped:
                    r.add_note(
                        "消元时还除过 {}，这些式子里含不止一个参数。它们等于 0 时"
                        "结果会变，需要把参数代成具体数字再算。".format("、".join(skipped)))
                r.add_steps("行变换过程", steps)
                self._status_ok("已计算：行阶梯形" if pending else "已计算：行最简形")
        elif op == "augrref":
            self._render_sym_augrref(A, b)
        elif op == "nullspace":
            self._render_sym_nullspace(A)
        elif op == "solve":
            self._render_sym_solve(sy.solve(A, b), A, b)
        elif op == "param":
            self._render_param(A)
        else:
            raise la.LinalgError("未知运算。")

    def _sym_det_notes(self, D):
        r = self.result
        if not isinstance(D, sy.Rat):
            return
        if not D.d.is_const():
            r.add_note("结果是个分式，分子分母都带参数。")
            return
        params = sorted(D.symbols())
        if not params:
            r.add_note("行列式算出来是一个固定的数：{}。".format(r.fmt_value(D)))
            return
        if len(params) > 1:
            r.add_note("结果里有多个参数：{}。想让行列式为 0，可以分别讨论其中一个参数。".format("、".join(params)))
            return
        name = params[0]
        factored = sy.factor_univariate(D, name)
        if factored:
            text = sy.factored_text({"factored": factored, "params": [name]})
            r.add_kv("因式分解：", text)
        info = sy.roots_of(D, name)
        values = info["values"]
        if values:
            r.add_note(
                "让 |A| = 0 的参数取值：{}\n在这些取值下 A 不可逆，取别的值时 A 都可逆。".format(
                    "、".join("{} = {}".format(name, sy.fmt(v)) for v in values)
                )
            )
        elif info["approx"]:
            r.add_note("实数范围内 |A| = 0 的解只能用近似值表示。")
        else:
            r.add_note("实数范围内 |A| 没有零点：不管 {} 取什么，A 都可逆。".format(name))

    def _render_param(self, A):
        r = self.result
        info = sy.singular_info(A)
        r.begin("解 |A| = 0", "求使 A 奇异的参数 · {}".format(self._shape_of(A)))
        D = info["det"]
        r.add_scalar("|A| =", r.fmt_value(D))
        if "numeric" in info:
            r.add_note("A 里没有字母参数，|A| 就是 {}，谈不上求参数。".format(r.fmt_value(D)))
            self._status_ok("已计算：|A|")
            return
        params = info["params"]
        if len(params) > 1:
            r.add_note("检测到多个参数：{}。现在一次只支持一个参数，请先把其他参数代成数字。".format("、".join(params)))
            self._status_ok("已计算：|A|")
            return
        name = params[0]
        text = sy.factored_text(info)
        if text:
            r.add_kv("因式分解：", text)
        roots = info["roots"]
        values = roots["values"]
        if values:
            r.add_note("令 |A| = 0，解得：\n" + "\n".join("{} = {}".format(name, sy.fmt(v)) for v in values))
            r.add_note("在这些取值下 A 不可逆（奇异矩阵）；取其他值时 A 可逆，方程组有唯一解。")
            self._status_ok("已计算：{} = {}".format(name, "、".join(sy.fmt(v) for v in values)))
        elif roots["approx"]:
            lines = ["{} ≈ {}".format(name, r.fmt_value(v)) for v in roots["approx"]]
            r.add_note("实数解只能给近似值：\n" + "\n".join(lines))
            self._status_ok("已计算：|A| = 0 的近似参数")
        else:
            r.add_note("实数范围内没有让 |A| = 0 的 {}：A 恒可逆。".format(name))
            self._status_ok("已计算：无解")

    def _render_sym_solve(self, info, A, b):
        r = self.result
        n = len(A[0])
        r.begin("解 Ax = b", "线性方程组 · {} 个未知数（含参数）".format(n))
        name = info.get("param")
        D = info.get("det_expr")
        status = info.get("status")
        if status == "unique":
            if name and D is not None:
                r.add_note(
                    "|A| = {} 不恒为 0。只要 {} 不取使 |A| = 0 的值，方程组就有唯一解：".format(
                        r.fmt_value(D), name
                    )
                )
            else:
                r.add_note("方程组有唯一解：")
            r.add_matrix("x =", [[v] for v in info["solution"]])
            self._status_ok("已计算：方程组有唯一解")
        elif status == "infinite":
            r.add_note("参数一般取值下有无穷多解，自由变量 {} 个。".format(len(info["basis"])))
            r.add_note("通解写成：\n" + "\n".join(self._sym_general_lines(info, n)))
            self._status_ok("已计算：方程组有无穷多解")
        else:
            if name and D is not None and D.is_zero():
                r.add_note("|A| 恒等于 0：不管 {} 取什么值，A 都不可逆，方程组没有唯一解。".format(name))
            r.add_note("消元后出现了 0 = 非零 的矛盾行，方程组无解。")
            self._status_ok("已计算：方程组无解")
        if name and info.get("cases"):
            values = (info.get("det_roots") or {}).get("values") or []
            if values:
                r.add_note("再单独看让 |A| = 0 的那几个取值：")
                for case in info["cases"]:
                    r.add_note(self._sym_case_text(name, case))

    def _sym_general_lines(self, info, n):
        part = info["particular"]
        basis = info["basis"]
        lines = []
        for i in range(n):
            expr = ""
            const = part[i]
            if not is_zero_val(const):
                expr = self.result.fmt_value(const)
            for t, vec in enumerate(basis):
                c = vec[i]
                if is_zero_val(c):
                    continue
                var = "t" + sub(t + 1)
                neg = False
                if isinstance(c, Fraction):
                    neg = c < 0
                    mag = -c if neg else c
                    body = var if mag == 1 else "{}{}".format(la.fmt_frac(mag).replace("-", "−"), "·" + var)
                else:
                    body = "({})·{}".format(self.result.fmt_value(c), var)
                if not expr:
                    expr = ("−" if neg else "") + body
                else:
                    expr += " {} {}".format("−" if neg else "+", body)
            lines.append("x{} = {}".format(sub(i + 1), expr or "0"))
        return lines

    def _sym_case_text(self, name, case):
        val = case["value"]
        res = case["result"]
        head = "当 {} = {} 时，".format(
            name, (la.fmt_frac(val) if isinstance(val, Fraction) else sy.fmt(val)).replace("-", "−")
        )
        if res["status"] == "none":
            return head + "方程组无解。"
        if res["status"] == "unique":
            xs = "、".join("x{} = {}".format(sub(i + 1), la.fmt_frac(v).replace("-", "−"))
                           for i, v in enumerate(res["solution"]))
            return head + "只剩唯一解：" + xs + "。"
        n = len(res["particular"])
        lines = []
        for i in range(n):
            expr = ""
            const = res["particular"][i]
            if const != 0:
                expr = la.fmt_frac(const).replace("-", "−")
            for t, vec in enumerate(res["basis"]):
                c = vec[i]
                if c == 0:
                    continue
                var = "t" + sub(t + 1)
                neg = c < 0
                mag = -c if neg else c
                body = var if mag == 1 else "{}{}".format(la.fmt_frac(mag).replace("-", "−"), "·" + var)
                if not expr:
                    expr = ("−" if neg else "") + body
                else:
                    expr += " {} {}".format("−" if neg else "+", body)
            lines.append("x{} = {}".format(sub(i + 1), expr or "0"))
        return head + "有无穷多解：\n" + "\n".join(lines)

    # -- 增广矩阵渲染 -----------------------------------------------------
    def _aug_of(self, A, b):
        rows, cols = la.dims(A)
        b = list(b)
        if len(b) != rows:
            raise la.LinalgError("向量 b 要有 {} 个数（A 的行数），现在有 {} 个。".format(rows, len(b)))
        return [list(A[i]) + [b[i]] for i in range(rows)]

    def _render_augrref(self, A, b):
        aug = self._aug_of(A, b)
        n = len(A[0])
        res, steps = la.rref(aug)
        r = self.result
        r.begin("[A|b] 的行最简形", "增广矩阵 · {}×{}".format(len(aug), n + 1))
        r.add_matrix("", res, sep=n)
        # 判断解
        conflict = any(all(row[j] == 0 for j in range(n)) and row[n] != 0 for row in res)
        zero_rows = sum(1 for row in res if all(v == 0 for v in row))
        rank_a = la.rank(A)
        non_zero_aug = len(aug) - zero_rows
        if conflict:
            r.add_note("出现 0 = 非零数 的行，方程组无解。", warn=True)
            self._status_ok("已计算：[A|b] 行最简形（无解）")
        elif rank_a == n:
            r.add_note("秩 = 未知数个数 = {}，方程组有唯一解（最简形右列就是解）。".format(n))
            self._status_ok("已计算：[A|b] 行最简形（唯一解）")
        elif non_zero_aug == rank_a:
            r.add_note(
                "秩 = {} < 未知数个数 {}，方程组有无穷多解，有 {} 个自由变量。".format(
                    rank_a, n, n - rank_a))
            self._status_ok("已计算：[A|b] 行最简形（无穷多解）")
        else:
            r.add_note("系数矩阵的秩小于增广矩阵的秩，方程组无解。", warn=True)
            self._status_ok("已计算：[A|b] 行最简形（无解）")
        r.add_note("竖线左边是系数，右边是常数项；竖线位置对应原来的未知数个数。")
        r.add_steps("[A|b] 的行变换", steps)

    def _render_sym_augrref(self, A, b):
        aug = self._aug_of(A, b)
        n = len(A[0])
        res, steps = sy.rref(aug)
        r = self.result
        r.begin("[A|b] 的行最简形", "增广矩阵 · {}×{}（含参数）".format(len(aug), n + 1))
        r.add_matrix("", res, sep=n)
        r.add_note("按参数的一般取值消元：全程可能除过含参数的主元，参数取特殊值时结果会变。")
        if sy.matrix_has_param(res):
            r.add_note("右边一列还带参数，说明解本身与参数有关；要讨论具体取值时，把参数代成数字再看。")
        r.add_steps("[A|b] 的行变换", steps)
        self._status_ok("已计算：[A|b] 行最简形")

    # -- 零空间渲染 -------------------------------------------------------
    def _render_nullspace(self, res, A):
        r = self.result
        n = len(A[0])
        rank = res["rank"]
        nullity = res["nullity"]
        r.begin("Ax = 0 的解空间", "零空间 · {} 个未知数".format(n))
        r.add_note(
            "rank(A) = {}，未知数 {} 个，所以解空间的维数 = {} − {} = {}。".format(
                rank, n, n, rank, nullity))
        if not res["basis"]:
            r.add_note("只有零解：x = 0 是唯一解，A 的 {} 个列向量线性无关。".format(n))
            r.add_matrix("x =", [[Fraction(0)] for _ in range(n)])
            self._status_ok("已计算：零空间只有零解")
        else:
            if nullity == 1:
                r.add_note("基础解系（1 个向量，所有解都是它的倍数）：")
            else:
                r.add_note("基础解系（{} 个向量，两两线性无关）：".format(nullity))
            for i, vec in enumerate(res["basis"]):
                r.add_matrix("ξ{} =".format(sub(i + 1)), [[v] for v in vec])
            expr = " + ".join("t{}{}".format(sub(i + 1), "ξ{}".format(sub(i + 1)))
                              for i in range(nullity))
            r.add_note("通解：x = {}，其中 t₁、t₂… 是任意实数。".format(expr))
            free = "、".join("第 {} 列".format(j + 1) for j in res["free_cols"])
            r.add_note("自由变量在{}：把它们依次取 1、其余取 0，解出来就是上面的向量。".format(free))
            self._status_ok("已计算：零空间维数 {}".format(nullity))
        r.add_steps("A 的行变换", res.get("steps", []))

    def _render_sym_nullspace(self, A):
        r = self.result
        rows, cols = la.dims(A)
        R, steps = sy.rref(A)
        pivots = []
        for i in range(rows):
            for j in range(cols):
                if not is_zero_val(R[i][j]):
                    pivots.append((i, j))
                    break
        pivot_cols = [j for _, j in pivots]
        free_cols = [j for j in range(cols) if j not in pivot_cols]
        basis = []
        for f in free_cols:
            v = [sy.parse_cell("0") for _ in range(cols)]
            v[f] = sy.parse_cell("1")
            for i, j in pivots:
                v[j] = -R[i][f]
            basis.append(v)
        rank = len(pivots)
        r.begin("Ax = 0 的解空间", "零空间 · {} 个未知数（含参数）".format(cols))
        r.add_note(
            "按参数的一般取值计算：rank(A) = {}，解空间维数 = {} − {} = {}。".format(
                rank, cols, rank, cols - rank))
        if not basis:
            r.add_note("只有零解：x = 0 是唯一解，A 的列向量线性无关。")
            r.add_matrix("x =", [[sy.parse_cell("0")] for _ in range(cols)])
        else:
            for i, vec in enumerate(basis):
                r.add_matrix("ξ{} =".format(sub(i + 1)), [[v] for v in vec])
            r.add_note("通解是把这些向量各乘任意常数再相加。")
            r.add_note(
                "注意：上面假设了消元时除过的含参数主元都不为 0。参数取某些值时秩会掉，"
                "基础解系会变多，需要把参数代成具体数字再看。")
        r.add_steps("A 的行变换", steps)
        self._status_ok("已计算：零空间维数 {}".format(len(basis)))

    # -- 方程组渲染 -------------------------------------------------------
    def _render_solve(self, res, A, b):
        r = self.result
        n = len(A[0])
        r.begin("解 Ax = b", "线性方程组 · {} 个未知数".format(n))
        status = res["status"]
        if status == "unique":
            r.add_note("唯一解：秩 = 未知数个数 = {}，方程组有且只有一个解。".format(n))
            r.add_matrix("x =", [[v] for v in res["solution"]])
            self._status_ok("已计算：方程组有唯一解")
        elif status == "infinite":
            r.add_note(
                "有无穷多解：秩 = {}，小于未知数个数 {}，所以有 {} 个自由变量。".format(
                    res["rank"], n, len(res["basis"])
                )
            )
            lines = []
            for i in range(n):
                terms = []
                for t, vec in enumerate(res["basis"]):
                    coef = vec[i]
                    if coef == 0:
                        continue
                    name = "t" + sub(t + 1)
                    mag = abs(coef)
                    body = name if mag == 1 else "{}·{}".format(la.fmt_frac(mag), name)
                    terms.append((coef < 0, body))
                const = res["particular"][i]
                expr = ""
                if const != 0:
                    expr = la.fmt_frac(const)
                for neg, body in terms:
                    if not expr:
                        expr = ("−" if neg else "") + body
                    else:
                        expr += " {} {}".format("−" if neg else "+", body)
                if not expr:
                    expr = "0"
                lines.append("x{} = {}".format(sub(i + 1), expr))
            r.add_note("通解写成：\n" + "\n".join(lines))
            if len(res["basis"]):
                r.add_note("其中 t₁、t₂… 可以取任意实数。特解取自由变量全为 0。")
            self._status_ok("已计算：方程组有无穷多解")
        else:
            r.add_note("无解：方程组之间互相矛盾（消元后出现 0 = 非零数），不存在同时满足所有方程的 x。", warn=True)
            self._status_ok("已计算：方程组无解")
        r.add_steps("[A|b] 的行变换", res.get("steps", []))

    # -- 特征值渲染 -------------------------------------------------------
    def _render_eig(self, res, A):
        r = self.result
        n = len(A)
        r.begin("特征值", "特征值 / 特征向量 · {}".format(self._shape_of(A)))
        for i, val in enumerate(res["values"]):
            r.add_scalar("λ{} =".format(sub(i + 1)), r.fmt_value(val))
        r.add_matrix("特征向量（第 i 列对应 λᵢ）", res["vectors"])
        if res["symmetric"]:
            r.add_note(
                "A 是对称矩阵，特征值全是实数，特征向量两两正交。特征向量已归一化为单位长度。"
            )
        else:
            r.add_note(
                "非对称矩阵的特征值可能是复数，复数会成对出现。结果为数值解，保留 6 位小数。"
            )
        self._status_ok("已计算：特征值")


# --------------------------------------------------------------------------
# 启动
# --------------------------------------------------------------------------

def light_palette():
    p = QPalette()
    p.setColor(QPalette.ColorRole.Window, QColor(PAPER))
    p.setColor(QPalette.ColorRole.WindowText, QColor(INK))
    p.setColor(QPalette.ColorRole.Base, QColor(CARD))
    p.setColor(QPalette.ColorRole.AlternateBase, QColor(PAPER))
    p.setColor(QPalette.ColorRole.Text, QColor(INK))
    p.setColor(QPalette.ColorRole.Button, QColor(CARD))
    p.setColor(QPalette.ColorRole.ButtonText, QColor(INK))
    p.setColor(QPalette.ColorRole.ToolTipBase, QColor(CARD))
    p.setColor(QPalette.ColorRole.ToolTipText, QColor(INK))
    p.setColor(QPalette.ColorRole.Highlight, QColor(ACCENT))
    p.setColor(QPalette.ColorRole.HighlightedText, QColor("#FFFFFF"))
    return p


def dark_palette():
    p = light_palette()
    p.setColor(QPalette.ColorRole.Window, QColor("#131519"))
    p.setColor(QPalette.ColorRole.Base, QColor("#1E2126"))
    p.setColor(QPalette.ColorRole.AlternateBase, QColor("#191C21"))
    p.setColor(QPalette.ColorRole.HighlightedText, QColor("#10130F"))
    return p


def resolve_theme(app, mode=None):
    """把 auto 解析成实际主题名。"""
    mode = mode or THEME_MODE
    if mode in ("light", "dark"):
        return mode
    try:
        hints = app.styleHints()
        scheme = hints.colorScheme()
        if str(scheme).endswith("Dark"):
            return "dark"
    except Exception:
        pass
    return "light"


def apply_theme(app, mode=None):
    global THEME_MODE
    if mode:
        THEME_MODE = mode
    name = resolve_theme(app, mode)
    set_color_tokens(name)
    app.setStyle("Fusion")
    app.setFont(mkfont(UI_FAMILY, 10))
    app.setPalette(dark_palette() if name == "dark" else light_palette())
    app.setStyleSheet(dark_qss(QSS) if name == "dark" else QSS)
    for w in app.allWidgets():
        w.update()


def main():
    if os.name == "nt":
        try:
            import ctypes

            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
                "linalg.calculator.v1"
            )
        except Exception:
            pass
    app = QApplication(sys.argv)
    saved = QSettings("linalg", "calculator").value("theme", "auto")
    if saved not in ("auto", "light", "dark"):
        saved = "auto"
    apply_theme(app, saved)
    try:
        app.styleHints().colorSchemeChanged.connect(
            lambda _scheme: apply_theme(app) if THEME_MODE == "auto" else None
        )
    except Exception:
        pass
    win = MainWindow()
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
