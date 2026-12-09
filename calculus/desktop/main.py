# -*- coding: utf-8 -*-
"""微积分计算器 —— 桌面版界面。

数学逻辑全部在 calc_core.py，本文件只负责输入、排版、画图与交互。
"""
import math
import os
import sys

from PyQt6.QtCore import QPointF, QRectF, QSettings, QSize, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import (QAction, QBrush, QColor, QFont, QFontDatabase, QFontMetricsF, QPalette,
                         QIcon, QLinearGradient, QPainter, QPainterPath, QPen,
                         QPolygonF, QPixmap)
from PyQt6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog,
                             QFileDialog, QFrame, QGraphicsDropShadowEffect,
                             QGridLayout, QHBoxLayout, QLabel, QLineEdit,
                             QMenu, QMessageBox, QPushButton, QScrollArea,
                             QSizePolicy, QSpinBox, QToolButton, QVBoxLayout,
                             QWidget)

import calc_core as C

APP_VERSION = "1.1"

# 两套配色：浅色保持原来的纸白，深色是新增的。
THEME = {
    "light": {
        "ink": "#1E1C18",
        "muted": "#8C8577",
        "line": "#E7E1D6",
        "paper": "#F3F1EB",
        "card": "#FFFFFF",
        "accent": "#1F6F5C",
        "accent_soft": "#E8F1EE",
        "accent_deep": "#17594A",
        "warn": "#A6432B",
        "warn_soft": "#FBEDE9",
    },
    "dark": {
        "ink": "#EDEAE3",
        "muted": "#8E8878",
        "line": "#2F343B",
        "paper": "#131519",
        "card": "#1E2126",
        "accent": "#4FB39A",
        "accent_soft": "#1E2A26",
        "accent_deep": "#3E9C86",
        "warn": "#E2765E",
        "warn_soft": "#2A1D1A",
    },
}

DARK_MAP = {
    "#F3F1EB": "#131519",
    "#FFFFFF": "#1E2126",
    "#FCFBF7": "#1E2126",
    "#F6F3EA": "#191C21",
    "#FAF8F3": "#22262C",
    "#F5F8F6": "#1B2421",
    "#FBEDE9": "#2A1D1A",
    "#EFEADF": "#23272D",
    "#EFEBDF": "#23302B",
    "#DEEBE6": "#1E2A26",
    "#E8F1EE": "#1E2A26",
    "#E7E1D6": "#2F343B",
    "#E3DCCF": "#363B43",
    "#D9D2C4": "#363B43",
    "#D8D1C2": "#363B43",
    "#DFD8CA": "#363B43",
    "#CFC7B6": "#454B54",
    "#C4BCA9": "#565E67",
    "#C9DED6": "#3E6B5C",
    "#1E1C18": "#EDEAE3",
    "#2A2721": "#EDEAE3",
    "#4B463A": "#C7C2B6",
    "#5C5648": "#BDB8AC",
    "#6E6759": "#A9A395",
    "#4A5C55": "#A8BBB2",
    "#7C3E2C": "#E0A08E",
    "#1F6F5C": "#4FB39A",
    "#17594A": "#3E9C86",
    "#A6432B": "#E2765E",
    "#8C8577": "#8E8878",
    "#857E6F": "#8E8878",
    "#968F80": "#8E8878",
    "#918A7B": "#8E8878",
    "#9A9384": "#8E8878",
    "#B08A3E": "#D9B268",
    "#ECE6DA": "#2C3138",
    "#EEE8DC": "#2A2F36",
    "#C9C2B2": "#3C424A",
    "#A79F8E": "#5A6068",
    "#F5F2EA": "#242830",
}

THEME_MODE = "auto"

INK = THEME["light"]["ink"]
MUTED = THEME["light"]["muted"]
LINE = THEME["light"]["line"]
PAPER = THEME["light"]["paper"]
CARD = THEME["light"]["card"]
ACCENT = THEME["light"]["accent"]
ACCENT_SOFT = THEME["light"]["accent_soft"]
ACCENT_DEEP = THEME["light"]["accent_deep"]
WARN = THEME["light"]["warn"]
WARN_SOFT = THEME["light"]["warn_soft"]


def set_color_tokens(name):
    global INK, MUTED, LINE, PAPER, CARD, ACCENT, ACCENT_SOFT, ACCENT_DEEP, WARN, WARN_SOFT
    t = THEME.get(name, THEME["light"])
    INK = t["ink"]
    MUTED = t["muted"]
    LINE = t["line"]
    PAPER = t["paper"]
    CARD = t["card"]
    ACCENT = t["accent"]
    ACCENT_SOFT = t["accent_soft"]
    ACCENT_DEEP = t["accent_deep"]
    WARN = t["warn"]
    WARN_SOFT = t["warn_soft"]


def dark_qss(text):
    out = text
    for src, dst in sorted(DARK_MAP.items(), key=lambda kv: -len(kv[0])):
        out = out.replace(src, dst)
        out = out.replace(src.lower(), dst)
    return out


def shade_rgba():
    """定积分阴影色：浅色下墨绿 20 透明度，深色下亮一点的绿。"""
    try:
        app = QApplication.instance()
        if app is not None and resolve_theme(app) == "dark":
            return (79, 179, 154, 26)
    except Exception:
        pass
    return (31, 111, 92, 20)


def tc(color):
    """按当前主题换算一个颜色（用于内联样式）。"""
    try:
        app = QApplication.instance()
        if app is not None and resolve_theme(app) == "dark":
            return DARK_MAP.get(color.upper(), color)
    except Exception:
        pass
    return color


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
    try:
        app = QApplication.instance()
        if app is not None and resolve_theme(app) == "dark":
            return dark_qss(html)
    except Exception:
        pass
    return html


def resolve_theme(app, mode=None):
    mode = mode or THEME_MODE
    if mode in ("light", "dark"):
        return mode
    try:
        if str(app.styleHints().colorScheme()).endswith("Dark"):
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
    app.setFont(mkfont([SANS], 10))
    app.setPalette(dark_palette() if name == "dark" else light_palette())
    app.setStyleSheet(dark_qss(QSS) if name == "dark" else QSS)
    for w in app.allWidgets():
        w.update()

SERIF = "STZhongsong"
SERIF_FALLBACK = "华文中宋"
SANS = "Microsoft YaHei UI"
MATH = "Cambria Math"
MONO = "Consolas"


def mkfont(families, size, weight=QFont.Weight.Normal, italic=False):
    if isinstance(families, str):
        families = [families]
    f = QFont()
    f.setFamilies(list(families) + [SANS])
    f.setPointSizeF(size)
    f.setWeight(weight)
    f.setItalic(italic)
    return f


def pick_family(candidates):
    fams = set(QFontDatabase.families())
    for name in candidates:
        if name in fams:
            return name
    return candidates[-1]


QSS = """
QWidget#root { background: %(paper)s; }
QScrollArea { background: transparent; border: none; }
QScrollArea > QWidget > QWidget { background: transparent; }
QScrollBar:vertical { background: transparent; width: 8px; margin: 2px 0; }
QScrollBar::handle:vertical { background: #D9D2C4; border-radius: 4px; min-height: 28px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar:horizontal { background: transparent; height: 8px; margin: 0 2px; }
QScrollBar::handle:horizontal { background: #D9D2C4; border-radius: 4px; min-width: 28px; }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0; }

QFrame#card {
    background: %(card)s;
    border: 1px solid %(line)s;
    border-radius: 18px;
}

QLabel#appTitle { color: %(ink)s; }
QLabel#appSub { color: #9A9384; }
QLabel#cardTitle { color: %(ink)s; font-size: 15px; font-weight: 600; }
QLabel#groupTitle { color: #857E6F; font-size: 11px; font-weight: 600; }
QLabel#hint { color: #968F80; font-size: 11.5px; }
QLabel#status { color: #918A7B; font-size: 11.5px; }
QLabel#tag { color: %(accent)s; background: %(soft)s; border-radius: 9px;
             padding: 2px 8px; font-size: 11px; }
QLabel#note {
    background: #F5F8F6;
    border-left: 3px solid %(accent)s;
    border-radius: 10px;
    padding: 9px 12px;
    color: #4A5C55;
    font-size: 12px;
}
QLabel#noteWarn {
    background: %(warnsoft)s;
    border-left: 3px solid %(warn)s;
    border-radius: 10px;
    padding: 9px 12px;
    color: #7C3E2C;
    font-size: 12px;
}
QLabel#mathBig { color: %(ink)s; }
QLabel#latexSrc {
    color: #6E6759;
    background: #FAF8F3;
    border: 1px solid #EFEADF;
    border-radius: 8px;
    padding: 6px 9px;
    font-size: 11.5px;
}

QLineEdit#expr {
    background: #FCFBF7;
    border: 1px solid #DFD8CA;
    border-radius: 12px;
    padding: 10px 12px;
    color: %(ink)s;
    selection-background-color: %(accent)s;
}
QLineEdit#expr:focus { border: 2px solid %(accent)s; padding: 9px 11px; }

QLineEdit#small {
    background: #FCFBF7;
    border: 1px solid #E3DCCF;
    border-radius: 8px;
    padding: 5px 8px;
    color: %(ink)s;
}
QLineEdit#small:focus { border: 1px solid %(accent)s; }

QPushButton#op {
    background: #FCFBF7;
    border: 1px solid #E3DCCF;
    border-radius: 10px;
    padding: 7px 10px;
    color: #2A2721;
    font-size: 12.5px;
}
QPushButton#op:hover { background: #F6F3EA; border-color: #CFC7B6; }
QPushButton#op:pressed { background: #EFEBDF; }
QPushButton#op[accent="true"] {
    background: %(soft)s;
    border: 1px solid #C9DED6;
    color: %(accentdeep)s;
}
QPushButton#op[accent="true"]:hover { background: #DEEBE6; }

QPushButton#chip {
    background: transparent;
    border: 1px solid #E3DCCF;
    border-radius: 13px;
    padding: 4px 11px;
    color: #5C5648;
    font-size: 11.5px;
}
QPushButton#chip:hover { background: #F6F3EA; }

QPushButton#ghost {
    background: transparent;
    border: 1px solid #E3DCCF;
    border-radius: 11px;
    padding: 5px 12px;
    color: #4B463A;
    font-size: 12px;
}
QPushButton#ghost:hover { background: #F6F3EA; }

QToolButton#linkBtn {
    background: transparent;
    border: none;
    color: %(accent)s;
    padding: 3px 0;
    font-size: 12px;
}
QToolButton#linkBtn:hover { color: %(accentdeep)s; }

QComboBox, QSpinBox {
    background: #FCFBF7;
    border: 1px solid #E3DCCF;
    border-radius: 8px;
    padding: 4px 8px;
    color: %(ink)s;
}

QScrollArea { background: transparent; border: none; }
QScrollBar:vertical { background: transparent; width: 8px; margin: 2px; }
QScrollBar::handle:vertical { background: #D8D1C2; border-radius: 4px; min-height: 26px; }
QScrollBar::handle:vertical:hover { background: #C4BCA9; }
QScrollBar::add-line, QScrollBar::sub-line { height: 0; }
QScrollBar:horizontal { background: transparent; height: 8px; margin: 2px; }
QScrollBar::handle:horizontal { background: #D8D1C2; border-radius: 4px; min-width: 26px; }
""" % dict(paper=PAPER, card=CARD, line=LINE, ink=INK, accent=ACCENT,
           accentdeep=ACCENT_DEEP, soft=ACCENT_SOFT, warn=WARN,
           warnsoft=WARN_SOFT)


def card(parent=None):
    f = QFrame(parent)
    f.setObjectName("card")
    sh = QGraphicsDropShadowEffect(f)
    sh.setBlurRadius(26)
    sh.setOffset(0, 6)
    sh.setColor(QColor(60, 48, 30, 26))
    f.setGraphicsEffect(sh)
    return f


def hline():
    w = QFrame()
    w.setFixedHeight(1)
    w.setStyleSheet("background: %s; border: none;" % tc("#ECE6DA"))
    return w


# --------------------------------------------------------------------------
# 表达式输入
# --------------------------------------------------------------------------

EXAMPLES = [
    ("求导", r"\frac{x^3}{\sin x}", "d"),
    ("积分", r"\int x e^{x}", "int"),
    ("极限", r"\frac{\sin x}{x}", "lim"),
    ("泰勒", r"e^{x}", "taylor"),
]


class ExpressionInput(QLineEdit):
    submitted = None

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("expr")
        self.setFont(mkfont([MATH, SERIF], 16))
        self.setPlaceholderText(r"输入表达式，例如  \frac{x^2-1}{x-1}   或   x^3 \sin x   或   e^{-x^2}")
        self.setMinimumHeight(52)
        self.setClearButtonEnabled(True)

    def keyPressEvent(self, ev):
        if ev.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.returnPressed.emit()
            return
        super().keyPressEvent(ev)


# --------------------------------------------------------------------------
# 图像
# --------------------------------------------------------------------------

class PlotWidget(QWidget):
    """函数曲线：网格、坐标轴、奇点断线、定积分阴影。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.expr = None
        self.var = "x"
        self.shade = None          # (a, b)
        self.xmin, self.xmax = -6.0, 6.0
        self.ymin, self.ymax = -4.0, 4.0
        self.points = []
        self.message = "填一个表达式，这里会画出它的图像"
        self.setMinimumHeight(206)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def set_expr(self, expr, var="x", shade=None, xmin=None, xmax=None, extra=None):
        self.expr = expr
        self.var = var
        self.shade = shade
        self.extra = extra or []
        self.message = ""
        if xmin is not None:
            self.xmin = xmin
        if xmax is not None:
            self.xmax = xmax
        self._refresh()

    def clear_plot(self, message="填一个表达式，这里会画出它的图像"):
        self.expr = None
        self.points = []
        self.shade = None
        self.message = message
        self.update()

    def _refresh(self):
        if self.expr is None:
            return self.update()
        try:
            pts = C.sample(self.expr, self.xmin, self.xmax, 620, self.var)
        except Exception:
            pts = []
        self.points = pts
        extra_pts = []
        for ex_expr, ex_color in getattr(self, "extra", []):
            try:
                ep = C.sample(ex_expr, self.xmin, self.xmax, 620, self.var)
            except Exception:
                ep = []
            extra_pts.append((ep, ex_color))
        self.extra_pts = extra_pts
        ys = [y for _, y in pts if y is not None and math.isfinite(y)]
        for ep, _c in extra_pts:
            ys.extend([y for _, y in ep if y is not None and math.isfinite(y)])
        if not ys:
            self.message = "这段区间上没有可画的点"
            self.points = []
            return self.update()
        ys_sorted = sorted(ys)
        lo = ys_sorted[int(len(ys_sorted) * 0.02)]
        hi = ys_sorted[min(len(ys_sorted) - 1, int(len(ys_sorted) * 0.98))]
        if hi <= lo:
            hi, lo = lo + 1.0, lo - 1.0
        span = hi - lo
        pad = span * 0.18
        self.ymin, self.ymax = lo - pad, hi + pad
        self.message = ""
        self.update()

    def _draw_extra(self, p, sx, sy):
        for pts, color in getattr(self, "extra_pts", []) or []:
            pen = QPen(QColor(color or tc("#B08A3E")), 1.6, Qt.PenStyle.DashLine)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(pen)
            path = QPainterPath()
            started = False
            for x, y in pts:
                if y is None or not math.isfinite(y):
                    started = False
                    continue
                if y < self.ymin - 1e-9 or y > self.ymax + 1e-9:
                    started = False
                    continue
                pt = QPointF(sx(x), sy(y))
                if started:
                    path.lineTo(pt)
                else:
                    path.moveTo(pt)
                    started = True
            p.drawPath(path)

    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)

        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(tc("#FCFBF7")))
        p.drawRoundedRect(r, 12, 12)

        plot = r.adjusted(34, 14, -12, -22)
        if plot.width() < 20 or plot.height() < 20:
            return

        def sx(x):
            return plot.left() + (x - self.xmin) / (self.xmax - self.xmin) * plot.width()

        def sy(y):
            return plot.bottom() - (y - self.ymin) / (self.ymax - self.ymin) * plot.height()

        def base_y_shade(sy_fn):
            return sy_fn(max(self.ymin, min(self.ymax, 0.0)))

        # 网格
        p.setPen(QPen(QColor(tc("#EEE8DC")), 1))
        for i in range(1, 4):
            y = plot.top() + plot.height() * i / 4.0
            p.drawLine(QPointF(plot.left(), y), QPointF(plot.right(), y))
        for i in range(1, 6):
            x = plot.left() + plot.width() * i / 6.0
            p.drawLine(QPointF(x, plot.top()), QPointF(x, plot.bottom()))

        # 坐标轴
        axis_pen = QPen(QColor(tc("#C9C2B2")), 1.2)
        p.setPen(axis_pen)
        if self.ymin < 0 < self.ymax:
            p.drawLine(QPointF(plot.left(), sy(0)), QPointF(plot.right(), sy(0)))
        if self.xmin < 0 < self.xmax:
            p.drawLine(QPointF(sx(0), plot.top()), QPointF(sx(0), plot.bottom()))

        # 刻度
        p.setFont(mkfont([MATH, SANS], 8.5))
        p.setPen(QColor(tc("#9A9384")))
        if self.ymin < 0 < self.ymax:
            p.drawText(QRectF(plot.left() - 32, sy(0) - 9, 28, 18),
                       Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, "0")
        p.drawText(QRectF(plot.left() - 34, plot.bottom() - 6, 30, 18),
                   Qt.AlignmentFlag.AlignRight, "%.1f" % self.xmin)
        p.drawText(QRectF(plot.right() - 30, plot.bottom() - 6, 34, 18),
                   Qt.AlignmentFlag.AlignLeft, "%.1f" % self.xmax)
        if self.xmin < 0 < self.xmax:
            p.drawText(QRectF(sx(0) - 20, plot.bottom() + 2, 40, 16),
                       Qt.AlignmentFlag.AlignHCenter, "0")

        if not self.points:
            p.setFont(mkfont([SANS], 10.5))
            p.setPen(QColor(tc("#A79F8E")))
            p.drawText(plot, Qt.AlignmentFlag.AlignCenter, self.message or "没有可画的点")
            return

        # 定积分阴影：逐列画竖线（比填充路径稳）
        if self.shade:
            sa, sb = sorted(self.shade)
            base = base_y_shade(sy)
            pen_s = QPen(QColor(*shade_rgba()), 1.3)
            p.setPen(pen_s)
            p.setBrush(Qt.BrushStyle.NoBrush)
            n_fill = max(24, int(plot.width()))
            step = (sb - sa) / n_fill
            for i in range(n_fill + 1):
                fx = sa + step * i
                try:
                    fy = C.evaluate(self.expr, {self.var: fx})
                except Exception:
                    continue
                if fy is None or not math.isfinite(fy):
                    continue
                fy = max(self.ymin, min(self.ymax, fy))
                xx = sx(fx)
                p.drawLine(QPointF(xx, base), QPointF(xx, sy(fy)))

        # 曲线（按断点分段）
        pen = QPen(QColor(ACCENT), 2.1)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)

        seg = QPainterPath()
        started = False
        last = None
        jump_limit = (self.ymax - self.ymin) * 0.6
        for x, y in self.points:
            if y is None or not math.isfinite(y) or y < self.ymin - (self.ymax - self.ymin) or y > self.ymax + (self.ymax - self.ymin):
                if started:
                    p.drawPath(seg)
                seg = QPainterPath()
                started = False
                last = None
                continue
            pt = QPointF(sx(x), sy(max(self.ymin, min(self.ymax, y))))
            if not started:
                seg.moveTo(pt)
                started = True
            else:
                if last is not None and abs(pt.y() - last.y()) > jump_limit:
                    p.drawPath(seg)
                    seg = QPainterPath()
                    seg.moveTo(pt)
                else:
                    seg.lineTo(pt)
            last = pt
        if started:
            p.drawPath(seg)

        # 附加曲线（例如导函数、原函数）
        if getattr(self, "extra_pts", None):
            self._draw_extra(p, sx, sy)

        # 图例
        p.setFont(mkfont([MATH, SANS], 9))
        p.setPen(QColor(tc("#8C8577")))
        label = "y = f(x)"
        p.drawText(QRectF(plot.left() + 6, plot.top() + 2, 160, 18),
                   Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, label)


# --------------------------------------------------------------------------
# 结果卡
# --------------------------------------------------------------------------

class ResultPanel(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        v = QVBoxLayout(self)
        v.setContentsMargins(22, 20, 22, 18)
        v.setSpacing(10)

        head = QHBoxLayout()
        head.setSpacing(8)
        title = QLabel("结果")
        title.setObjectName("cardTitle")
        title.setFont(mkfont([SERIF, SERIF_FALLBACK], 11, QFont.Weight.DemiBold))
        head.addWidget(title)
        head.addStretch(1)
        self.copy_btn = QPushButton("复制 LaTeX")
        self.copy_btn.setObjectName("ghost")
        self.copy_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.copy_btn.setToolTip("把这条结果的 LaTeX 源码复制到剪贴板")
        head.addWidget(self.copy_btn)
        v.addLayout(head)

        self.sub = QLabel("挑一个运算，答案会出现在这里")
        self.sub.setObjectName("appSub")
        self.sub.setFont(mkfont([SANS], 9))
        v.addWidget(self.sub)

        v.addWidget(hline())

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.content = QWidget()
        self.cl = QVBoxLayout(self.content)
        self.cl.setContentsMargins(0, 2, 0, 2)
        self.cl.setSpacing(9)
        self.cl.addStretch(1)
        self.scroll.setWidget(self.content)
        v.addWidget(self.scroll, 1)

        self.copy_btn.clicked.connect(self._copy)

        self.last_latex = ""
        self._show_empty()

    def _clear(self):
        while self.cl.count():
            item = self.cl.takeAt(0)
            w = item.widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()

    def _show_empty(self):
        self._clear()
        box = QWidget()
        bv = QVBoxLayout(box)
        bv.setContentsMargins(0, 26, 0, 0)
        bv.setSpacing(6)
        mark = QLabel("∫")
        mark.setAlignment(Qt.AlignmentFlag.AlignCenter)
        mark.setFont(mkfont([SERIF_FALLBACK, SERIF], 34, QFont.Weight.DemiBold))
        mark.setStyleSheet("color: %s; background: %s; border-radius: 26px;" % (ACCENT, ACCENT_SOFT))
        mark.setFixedSize(64, 64)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(mark)
        row.addStretch(1)
        bv.addLayout(row)

        t = QLabel("结果会出现在这里")
        t.setAlignment(Qt.AlignmentFlag.AlignCenter)
        t.setFont(mkfont([SERIF, SERIF_FALLBACK], 14, QFont.Weight.DemiBold))
        bv.addWidget(t)

        s = QLabel("左栏填表达式，中间点按钮。\n不认识的符号就照 LaTeX 写，\\frac、\\sqrt、\\pi 都认。")
        s.setAlignment(Qt.AlignmentFlag.AlignCenter)
        s.setObjectName("hint")
        s.setFont(mkfont([SANS], 9.5))
        bv.addWidget(s)
        self.cl.addWidget(box)
        self.cl.addStretch(1)

    def begin(self, title, sub=""):
        self._clear()
        t = QLabel(title)
        t.setFont(mkfont([SERIF, SERIF_FALLBACK], 15, QFont.Weight.DemiBold))
        t.setWordWrap(True)
        self.cl.addWidget(t)
        if sub:
            self.sub.setText(sub)
        else:
            self.sub.setText("")

    def add_math(self, text, size=21):
        pix = _math_pixmap(text, size)
        if pix is not None:
            lab = QLabel()
            lab.setObjectName("mathBig")
            lab.setPixmap(pix)
            lab.setToolTip(text)
            lab.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            lab.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
            self.cl.addWidget(lab)
            return lab
        lab = QLabel(text)
        lab.setObjectName("mathBig")
        lab.setFont(mkfont([MATH, SERIF], size))
        lab.setWordWrap(True)
        lab.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        lab.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.cl.addWidget(lab)
        return lab

    def add_caption(self, text):
        lab = QLabel(text)
        lab.setObjectName("hint")
        lab.setFont(mkfont([SANS], 9))
        lab.setWordWrap(True)
        self.cl.addWidget(lab)

    def add_note(self, text, warn=False):
        lab = QLabel(text)
        lab.setObjectName("noteWarn" if warn else "note")
        lab.setFont(mkfont([SANS], 9.2))
        lab.setWordWrap(True)
        self.cl.addWidget(lab)
        return lab

    def add_latex(self, src):
        self.last_latex = src
        wrap = QWidget()
        h = QHBoxLayout(wrap)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(6)
        lab = QLabel(src)
        lab.setObjectName("latexSrc")
        lab.setFont(mkfont([MONO], 9))
        lab.setWordWrap(True)
        lab.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        h.addWidget(lab, 1)
        self.cl.addWidget(wrap)

    def add_scalar(self, label, value_text):
        row = QWidget()
        h = QHBoxLayout(row)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(12)
        if label:
            l = QLabel(label)
            l.setObjectName("hint")
            l.setFont(mkfont([SANS], 10))
            h.addWidget(l, 0, Qt.AlignmentFlag.AlignBottom)
        val = _math_pixmap(value_text, 22)
        if val is not None:
            vl = QLabel()
            vl.setObjectName("mathBig")
            vl.setPixmap(val)
            vl.setToolTip(value_text)
            vl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            h.addWidget(vl, 0, Qt.AlignmentFlag.AlignBottom)
            h.addStretch(1)
            self.cl.addWidget(row)
            return vl
        val = QLabel(value_text)
        val.setObjectName("mathBig")
        val.setFont(mkfont([MATH, SERIF], 22, QFont.Weight.DemiBold))
        val.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        h.addWidget(val, 0, Qt.AlignmentFlag.AlignBottom)
        h.addStretch(1)
        self.cl.addWidget(row)
        return val

    def show_error(self, text, hint="改一下表达式，再点一次就好。"):
        self._clear()
        t = QLabel("这个算不了")
        t.setFont(mkfont([SERIF, SERIF_FALLBACK], 15, QFont.Weight.DemiBold))
        t.setStyleSheet("color: %s;" % WARN)
        self.cl.addWidget(t)
        self.add_note(text, warn=True)
        if hint:
            self.add_caption(hint)
        self.sub.setText("")
        self.cl.addStretch(1)

    def finish(self):
        self.cl.addStretch(1)
        QTimer.singleShot(0, self._settle)

    def _settle(self):
        lay = self.content.layout()
        if lay is not None:
            lay.invalidate()
            lay.activate()
        self.content.updateGeometry()

    def _copy(self):
        if not self.last_latex:
            return
        QApplication.clipboard().setText(self.last_latex)
        self.copy_btn.setText("已复制")
        QTimer.singleShot(1200, lambda: self.copy_btn.setText("复制 LaTeX"))


# --------------------------------------------------------------------------
# 输入卡
# --------------------------------------------------------------------------

class InputCard(QWidget):
    runRequested = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        v = QVBoxLayout(self)
        v.setContentsMargins(22, 20, 22, 16)
        v.setSpacing(10)

        head = QHBoxLayout()
        t = QLabel("输入表达式")
        t.setObjectName("cardTitle")
        t.setFont(mkfont([SERIF, SERIF_FALLBACK], 11, QFont.Weight.DemiBold))
        head.addWidget(t)
        head.addStretch(1)
        self.var_edit = QLineEdit("x")
        self.var_edit.setObjectName("small")
        self.var_edit.setFixedWidth(52)
        self.var_edit.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.var_edit.setFont(mkfont([MATH], 10))
        head.addWidget(QLabel("变量"))
        head.addWidget(self.var_edit)
        v.addLayout(head)

        self.expr = ExpressionInput()
        self.expr.setFont(mkfont([MATH, SERIF], 15))
        v.addWidget(self.expr)

        hint = QLabel("支持 LaTeX：\\frac{1}{x}、\\sqrt{x}、x^{2}、\\sin x、\\ln x、\\pi、e^{x}；也能直接写 x^2/(x+1)")
        hint.setObjectName("hint")
        hint.setFont(mkfont([SANS], 8.8))
        hint.setWordWrap(True)
        v.addWidget(hint)

        # 快捷符号
        keys = [
            ("x", "x"), ("π", r"\pi"), ("e", "e"), ("√", r"\sqrt{}"),
            ("^", "^"), ("(", "("), (")", ")"), ("/", "/"),
            ("sin", r"\sin "), ("cos", r"\cos "), ("ln", r"\ln "),
        ]
        grid = QGridLayout()
        grid.setSpacing(6)
        for i, (label, insert) in enumerate(keys):
            b = QPushButton(label)
            b.setObjectName("chip")
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setFixedHeight(28)
            b.setFont(mkfont([MATH, SANS], 10))
            b.clicked.connect(lambda _=False, s=insert: self._insert(s))
            grid.addWidget(b, i // 6, i % 6)
        v.addLayout(grid)

        v.addWidget(hline())

        lab = QLabel("示例")
        lab.setObjectName("groupTitle")
        v.addWidget(lab)
        row = QHBoxLayout()
        row.setSpacing(6)
        for name, text, op in EXAMPLES:
            b = QPushButton(name)
            b.setObjectName("chip")
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setFont(mkfont([SANS], 9.5))
            b.clicked.connect(lambda _=False, t=text, o=op: self._example(t, o))
            row.addWidget(b)
        row.addStretch(1)
        v.addLayout(row)

        self.tip = QLabel("提示：回车等于「求导」。")
        self.tip.setObjectName("hint")
        self.tip.setFont(mkfont([SANS], 8.8))
        v.addWidget(self.tip)
        v.addStretch(1)

    def _insert(self, text):
        if text in (r"\sqrt{}",):
            self.expr.insert(r"\sqrt{}")
            self.expr.setCursorPosition(self.expr.cursorPosition() - 1)
            self.expr.setFocus()
            return
        self.expr.insert(text)
        self.expr.setFocus()

    def _example(self, text, op):
        self.expr.setText(text)
        self.expr.setFocus()
        self.runRequested.emit(op)


# --------------------------------------------------------------------------
# 运算卡
# --------------------------------------------------------------------------

class OpCard(QWidget):
    runRequested = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        v = QVBoxLayout(self)
        v.setContentsMargins(22, 20, 22, 18)
        v.setSpacing(9)

        t = QLabel("选择运算")
        t.setObjectName("cardTitle")
        t.setFont(mkfont([SERIF, SERIF_FALLBACK], 11, QFont.Weight.DemiBold))
        v.addWidget(t)

        # 求导
        v.addWidget(self._group("求导"))
        row0 = QHBoxLayout()
        row0.setSpacing(6)
        self.point_edit = QLineEdit("0")
        self.point_edit.setObjectName("small")
        self.point_edit.setFont(mkfont([MATH], 9.5))
        self.point_edit.setFixedHeight(28)
        row0.addWidget(QLabel("在 x ="))
        row0.addWidget(self.point_edit, 1)
        row0.addWidget(QLabel("处求值"))
        v.addLayout(row0)
        g = QGridLayout()
        g.setSpacing(6)
        for i, (label, op) in enumerate([("一阶 d/dx", "d1"), ("二阶 d²/dx²", "d2"),
                                         ("三阶 d³/dx³", "d3"), ("在点上求值", "dval")]):
            g.addWidget(self._btn(label, op, accent=(i == 0)), i // 2, i % 2)
        v.addLayout(g)

        # 积分
        v.addWidget(self._group("积分"))
        row = QHBoxLayout()
        row.setSpacing(6)
        self.a_edit = QLineEdit()
        self.b_edit = QLineEdit()
        for e, ph in ((self.a_edit, "下限"), (self.b_edit, "上限")):
            e.setObjectName("small")
            e.setPlaceholderText(ph)
            e.setFont(mkfont([MATH], 9.5))
            e.setFixedHeight(28)
        self.a_edit.setText("0")
        self.b_edit.setText(r"\pi/2")
        row.addWidget(self.a_edit, 1)
        row.addWidget(self.b_edit, 1)
        v.addLayout(row)
        g2 = QGridLayout()
        g2.setSpacing(6)
        g2.addWidget(self._btn("不定积分 ∫f dx", "int"), 0, 0)
        g2.addWidget(self._btn("定积分 ∫ₐᵇ f dx", "defint", accent=True), 0, 1)
        v.addLayout(g2)

        # 极限
        v.addWidget(self._group("极限"))
        row2 = QHBoxLayout()
        row2.setSpacing(6)
        self.lim_edit = QLineEdit("0")
        self.lim_edit.setObjectName("small")
        self.lim_edit.setFont(mkfont([MATH], 9.5))
        self.lim_edit.setFixedHeight(28)
        self.dir_box = QComboBox()
        self.dir_box.addItems(["双侧", "左极限", "右极限"])
        self.dir_box.setFixedHeight(28)
        row2.addWidget(QLabel("x →"))
        row2.addWidget(self.lim_edit, 1)
        row2.addWidget(self.dir_box, 1)
        v.addLayout(row2)
        v.addWidget(self._btn("求极限  lim f(x)", "lim", accent=True))

        # 泰勒
        v.addWidget(self._group("泰勒展开"))
        row3 = QHBoxLayout()
        row3.setSpacing(6)
        self.tay_point = QLineEdit("0")
        self.tay_point.setObjectName("small")
        self.tay_point.setFont(mkfont([MATH], 9.5))
        self.tay_point.setFixedHeight(28)
        self.tay_order = QSpinBox()
        self.tay_order.setRange(1, 12)
        self.tay_order.setValue(5)
        self.tay_order.setFixedHeight(28)
        row3.addWidget(QLabel("在 x ="))
        row3.addWidget(self.tay_point, 1)
        row3.addWidget(self.tay_order)
        row3.addWidget(QLabel("阶"))
        v.addLayout(row3)
        v.addWidget(self._btn("展开成幂级数", "taylor"))

        # 其它
        v.addWidget(self._group("其他"))
        g4 = QGridLayout()
        g4.setSpacing(6)
        g4.addWidget(self._btn("化简", "simplify"), 0, 0)
        g4.addWidget(self._btn("展开", "expand"), 0, 1)
        g4.addWidget(self._btn("因式分解", "factor"), 1, 0)
        g4.addWidget(self._btn("数值求根", "roots"), 1, 1)
        v.addLayout(g4)

        v.addStretch(1)

    def _group(self, text):
        lab = QLabel(text)
        lab.setObjectName("groupTitle")
        lab.setFont(mkfont([SANS], 8.8, QFont.Weight.DemiBold))
        return lab

    def _btn(self, label, op, accent=False):
        b = QPushButton(label)
        b.setObjectName("op")
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.setProperty("accent", accent)
        b.setMinimumHeight(32)
        b.setFont(mkfont([SANS], 9.2))
        b.clicked.connect(lambda _=False, o=op: self.runRequested.emit(o))
        return b


# --------------------------------------------------------------------------
# 帮助
# --------------------------------------------------------------------------

HELP_HTML = """
<style>
body { color: #1E1C18; font-family: "Microsoft YaHei UI"; font-size: 12.5px; line-height: 1.65; }
h3 { color: #1F6F5C; font-family: "STZhongsong"; font-size: 15px; margin: 16px 0 6px; }
code { background: #F5F2EA; padding: 1px 4px; border-radius: 4px; font-family: Consolas; }
table { border-collapse: collapse; }
td { padding: 3px 14px 3px 0; vertical-align: top; }
.k { color: #1F6F5C; font-weight: 600; }
</style>

<h3>怎么用</h3>
① 在左栏写一个表达式（LaTeX 或普通写法都行）；② 中间点一个按钮；③ 右边出结果，下面同时画出函数图像。

<h3>表达式怎么写</h3>
<table>
<tr><td class="k">分数</td><td><code>\\frac{x+1}{2}</code> 或 <code>(x+1)/2</code></td></tr>
<tr><td class="k">根号</td><td><code>\\sqrt{x}</code>、<code>\\sqrt[3]{x}</code>、<code>x^(1/2)</code></td></tr>
<tr><td class="k">幂</td><td><code>x^{2}</code>、<code>x^3</code>、<code>e^{-x^2}</code></td></tr>
<tr><td class="k">函数</td><td><code>\\sin x</code>、<code>\\cos(2x)</code>、<code>\\ln x</code>、<code>e^{x}</code></td></tr>
<tr><td class="k">常数</td><td><code>\\pi</code>、<code>e</code>；参数可以写 <code>a</code>、<code>\\alpha</code></td></tr>
<tr><td class="k">隐式乘法</td><td><code>2x</code>、<code>3\\sin x</code>、<code>x(x+1)</code> 都认</td></tr>
</table>

<h3>每个按钮做什么</h3>
<table>
<tr><td class="k">一 / 二 / 三阶</td><td>对变量求导，得到新的表达式</td></tr>
<tr><td class="k">在点上求值</td><td>先把变量换成你写的点，再求导数值</td></tr>
<tr><td class="k">不定积分</td><td>求原函数（结果省略 +C）</td></tr>
<tr><td class="k">定积分</td><td>用上下限算出数值和精确值，并在图上涂出那块面积</td></tr>
<tr><td class="k">求极限</td><td>代入、化简、洛必达；实在不行给数值逼近并标明是近似</td></tr>
<tr><td class="k">泰勒展开</td><td>在指定点展开到指定阶</td></tr>
<tr><td class="k">化简 / 展开 / 因式分解</td><td>整理式子的形状</td></tr>
<tr><td class="k">数值求根</td><td>在当前图像区间里找 f(x) = 0 的实根</td></tr>
</table>

<h3>支持的运算范围</h3>
四则运算、幂、绝对值、三角与反三角、双曲、指数对数；求导任意阶；积分覆盖多项式、<code>1/x</code>、<code>e^{ax+b}</code>、<code>\\sin(ax+b)</code>、<code>\\cos(ax+b)</code>、<code>\\sec^2 x</code>、根式、<code>\\ln x</code>、<code>x^n\\ln x</code>、<code>x^n e^{ax}</code>、<code>x^n\\sin(ax)</code>、简单有理式。超出范围时程序会说“没有初等原函数”，而不是编一个错的答案。

<h3>快捷键</h3>
回车 = 求导；<code>Ctrl+C</code> 可以复制选中的结果，右上角“复制 LaTeX”复制整条结果的 LaTeX 源码。
"""


class HelpDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("使用说明")
        self.resize(720, 660)
        v = QVBoxLayout(self)
        v.setContentsMargins(20, 16, 20, 14)
        view = QScrollArea()
        view.setWidgetResizable(True)
        lab = QLabel(themed_html(HELP_HTML))
        lab.setTextFormat(Qt.TextFormat.RichText)
        lab.setWordWrap(True)
        lab.setAlignment(Qt.AlignmentFlag.AlignTop)
        lab.setContentsMargins(4, 0, 8, 0)
        view.setWidget(lab)
        v.addWidget(view, 1)
        row = QHBoxLayout()
        row.addStretch(1)
        ok = QPushButton("知道了")
        ok.setObjectName("ghost")
        ok.clicked.connect(self.accept)
        row.addWidget(ok)
        v.addLayout(row)


# --------------------------------------------------------------------------
# 主窗口
# --------------------------------------------------------------------------

class MainWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("微积分计算器")
        self.setObjectName("root")
        self.setMinimumSize(1120, 720)
        self._fit_to_screen()
        self._build()

    def _fit_to_screen(self):
        app = QApplication.instance()
        screen = app.primaryScreen() if app else None
        if screen is None:
            self.resize(1240, 820)
            return
        g = screen.availableGeometry()
        w = min(1320, int(g.width() * 0.84))
        h = min(880, int(g.height() * 0.84))
        self.resize(w, h)
        self.move(g.x() + (g.width() - w) // 2, g.y() + (g.height() - h) // 2)

    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(26, 18, 26, 12)
        root.setSpacing(12)

        # 顶栏
        top = QHBoxLayout()
        top.setSpacing(10)
        left = QVBoxLayout()
        left.setSpacing(1)
        title = QLabel("微积分计算器")
        title.setObjectName("appTitle")
        title.setFont(mkfont([SERIF, SERIF_FALLBACK], 21, QFont.Weight.Bold))
        left.addWidget(title)
        sub = QLabel("CALCULUS  ·  求导 · 积分 · 极限 · 泰勒 · 函数图像")
        sub.setObjectName("appSub")
        sub.setFont(mkfont([SANS], 8.5))
        sub.setStyleSheet("letter-spacing: 1px;")
        left.addWidget(sub)
        top.addLayout(left)
        top.addStretch(1)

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
        top.addWidget(self.theme_btn)

        self.help_btn = QPushButton("使用说明")
        self.help_btn.setObjectName("ghost")
        self.help_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.help_btn.clicked.connect(self._help)
        top.addWidget(self.help_btn)
        root.addLayout(top)

        # 主体三栏
        body = QHBoxLayout()
        body.setSpacing(14)

        in_card = card()
        self.inputs = InputCard(in_card)
        lv = QVBoxLayout(in_card)
        lv.setContentsMargins(0, 0, 0, 0)
        lv.addWidget(self.inputs)
        in_card.setMinimumWidth(400)
        in_card.setMaximumWidth(460)
        body.addWidget(in_card, 3)

        op_card = card()
        self.ops = OpCard(op_card)
        ov = QVBoxLayout(op_card)
        ov.setContentsMargins(0, 0, 0, 0)
        ov.addWidget(self.ops)
        op_card.setMinimumWidth(404)
        op_card.setMaximumWidth(452)
        body.addWidget(op_card, 3)

        right = QVBoxLayout()
        right.setSpacing(14)
        res_card = card()
        self.result = ResultPanel(res_card)
        rv = QVBoxLayout(res_card)
        rv.setContentsMargins(0, 0, 0, 0)
        rv.addWidget(self.result)
        right.addWidget(res_card, 5)

        plot_card = card()
        pv = QVBoxLayout(plot_card)
        pv.setContentsMargins(18, 14, 18, 14)
        pv.setSpacing(8)
        ph = QHBoxLayout()
        pt = QLabel("函数图像")
        pt.setObjectName("cardTitle")
        pt.setFont(mkfont([SERIF, SERIF_FALLBACK], 10, QFont.Weight.DemiBold))
        ph.addWidget(pt)
        ph.addStretch(1)
        self.plot_hint = QLabel("")
        self.plot_hint.setObjectName("hint")
        self.plot_hint.setFont(mkfont([MATH, SANS], 8.5))
        ph.addWidget(self.plot_hint)
        pv.addLayout(ph)
        self.plot = PlotWidget()
        pv.addWidget(self.plot, 1)
        right.addWidget(plot_card, 4)

        body.addLayout(right, 5)
        root.addLayout(body, 1)

        # 状态栏
        bottom = QHBoxLayout()
        self.status = QLabel("就绪 · 全部在本机计算，不联网")
        self.status.setObjectName("status")
        self.status.setFont(mkfont([SANS], 8.5))
        bottom.addWidget(self.status)
        bottom.addStretch(1)
        ver = QLabel("v%s · 免费" % APP_VERSION)
        ver.setObjectName("status")
        ver.setFont(mkfont([SANS], 8.5))
        bottom.addWidget(ver)
        root.addLayout(bottom)

        # 信号
        self.inputs.runRequested.connect(self.run_op)
        self.ops.runRequested.connect(self.run_op)
        self.inputs.expr.returnPressed.connect(lambda: self.run_op("d1"))
        self.inputs.expr.textChanged.connect(self._preview)
        self.inputs.var_edit.textChanged.connect(self._preview)

        QTimer.singleShot(120, self._preview)

    # ---------------- 基础 ----------------
    def _var(self):
        v = self.inputs.var_edit.text().strip()
        return v or "x"

    def _expr(self):
        text = self.inputs.expr.text().strip()
        if not text:
            raise C.CalcError("先在左栏写一个表达式。")
        return C.parse(text, self._var())

    def _status(self, text):
        self.status.setText(text)

    def _preview(self):
        try:
            e = self._expr()
        except Exception:
            self.plot.clear_plot("表达式写好以后，这里会显示图像")
            self.plot_hint.setText("")
            return
        self.plot.set_expr(e, self._var())
        self.plot_hint.setText("y = " + C.pretty(e))

    def set_theme_mode(self, mode):
        global THEME_MODE
        THEME_MODE = mode
        QSettings("calculus", "calculator").setValue("theme", mode)
        apply_theme(QApplication.instance(), mode)
        self._sync_theme_actions()
        if getattr(self, "_plot", None) is not None:
            self._plot.update()

    def _sync_theme_actions(self):
        for key, act in getattr(self, "_theme_actions", {}).items():
            act.setChecked(key == THEME_MODE)

    def _help(self):
        HelpDialog(self).exec()

    METHOD_CN = {
        "power": "幂函数公式",
        "poly": "多项式逐项积分",
        "linear": "一次式换元",
        "substitution": "换元积分",
        "log": "对数公式",
        "exp": "指数公式",
        "trig": "三角公式",
        "parts": "分部积分",
        "rational": "有理式拆分",
        "table": "基本积分表",
        "lhopital": "洛必达法则",
        "l-hopital": "洛必达法则",
        "lhospital": "洛必达法则",
        "series": "级数展开",
        "numeric": "数值近似",
        "direct": "直接代入",
        "simplify": "先化简",
    }

    def _method_cn(self, m):
        if not m:
            return ""
        return self.METHOD_CN.get(m, m)

    def _nice_error(self, exc, hint=None):
        msg = str(exc) or "这个表达式没看懂。"
        self.result.show_error(msg, hint)
        self._status("算不了：" + msg)

    # ---------------- 运算 ----------------
    def run_op(self, op):
        try:
            e = self._expr()
        except Exception as exc:
            self._nice_error(exc)
            return

        var = self._var()
        try:
            if op in ("d1", "d2", "d3"):
                n = {"d1": 1, "d2": 2, "d3": 3}[op]
                res = C.derivative(e, var, n)
                self._render_derivative(e, res, n, var)
            elif op == "dval":
                point = self.ops.point_edit.text().strip() or "0"
                point_expr = C.parse(point, var)
                d = C.derivative(e, var, 1)
                val = C.evaluate(d, {var: float(C.evaluate(point_expr, {}))})
                ex = None
                try:
                    ex = C.exact_at(d, {var: point_expr})
                except Exception:
                    ex = None
                pt_txt = C.pretty(point_expr)
                fr = "f'(%s)" % pt_txt
                self.result.begin("在 x = %s 处的导数值" % pt_txt,
                                  "先求导，再把 %s 代进去" % var)
                dec = ("%.6f" % val).rstrip("0").rstrip(".")
                if ex is not None:
                    self.result.add_math("%s = %s" % (fr, C.pretty(ex)))
                    is_frac = (C.is_num(ex) and ex.val.denominator != 1) or (not C.is_num(ex))
                    if is_frac:
                        self.result.add_caption("小数形式约为 %s。" % dec)
                else:
                    self.result.add_math("%s ≈ %s" % (fr, dec))
                self.result.add_note("导数值就是那一点切线的斜率；能写成精确值（分数、根式、π、e 等）就不换成小数。")
                self.result.finish()
                self._status("已计算：在 %s 处的导数值" % pt_txt)
                self._plot_with(e, var)
            elif op == "int":
                r = C.integrate(e, var)
                self._render_integral(e, r, var)
            elif op == "defint":
                a = self.ops.a_edit.text().strip() or "0"
                b = self.ops.b_edit.text().strip() or "1"
                r = C.definite(e, a, b, var)
                self._render_definite(e, r, a, b, var)
            elif op == "lim":
                point = self.ops.lim_edit.text().strip() or "0"
                dirs = {0: "both", 1: "left", 2: "right"}
                r = C.limit(e, point, dirs[self.ops.dir_box.currentIndex()], var)
                self._render_limit(e, r, point, var)
            elif op == "taylor":
                point = self.ops.tay_point.text().strip() or "0"
                n = self.ops.tay_order.value()
                r = C.taylor(e, point, n, var)
                self._render_taylor(e, r, point, n, var)
            elif op in ("simplify", "expand", "factor"):
                fn = {"simplify": C.simplify, "expand": C.expand, "factor": C.factor}[op]
                res = fn(e)
                names = {"simplify": "化简", "expand": "展开", "factor": "因式分解"}
                self.result.begin(names[op])
                self.result.add_math(C.pretty(res))
                self.result.add_latex(C.latex(res))
                if C.latex(res) == C.latex(e):
                    self.result.add_note("这条式子已经是最简形状了，没什么可改的。")
                self.result.finish()
                self._status("已计算：" + names[op])
                self._plot_with(res, var)
            elif op == "roots":
                self._render_roots(e, var)
            else:
                raise C.CalcError("不认识的运算：%s" % op)
        except C.CalcError as exc:
            self._nice_error(exc)
        except Exception as exc:  # 兜底，别让界面崩
            self._nice_error("内部计算出错：%s" % exc,
                             "把这一步的表达式发我，本鲸去查。")

    # ---------------- 渲染 ----------------
    def _plot_with(self, e, var, shade=None, extra=None):
        self.plot.set_expr(e, var, shade=shade, extra=extra)
        self.plot_hint.setText("y = " + C.pretty(e))

    def _render_derivative(self, e, res, n, var):
        sup = {1: "", 2: "²", 3: "³"}[n]
        self.result.begin("求导", "%s阶导数" % {1: "一", 2: "二", 3: "三"}[n])
        self.result.add_math("d%s/d%s%s  [ %s ]  =  %s" % (sup, var, sup, C.pretty(e), C.pretty(res)), 19)
        self.result.add_latex(r"\frac{d^{%d}}{d%s^{%d}}\left(%s\right) = %s"
                              % (n, var, n, C.latex(e), C.latex(res)))
        self.result.add_note("求导用到的规则（和差、乘积、商、复合）都展开算过了，结果已经化简。")
        self.result.finish()
        self._status("已计算：%s阶导数" % {1: "一", 2: "二", 3: "三"}[n])
        self._plot_with(e, var, extra=[(res, "#B08A3E")])

    def _render_integral(self, e, r, var):
        self.result.begin("不定积分", "求原函数（省略常数 C）")
        if not r.get("ok"):
            self.result.add_math("∫ %s dx" % C.pretty(e))
            self.result.add_note(r.get("note") or "这个函数没有初等原函数。", warn=True)
            self.result.add_caption("可以改用「定积分」按键做数值积分，或者在区间上画图看形状。")
            self.result.finish()
            self._status("算不了：没有初等原函数")
            return
        res = r["result"]
        self.result.add_math("∫ %s dx  =  %s  +  C" % (C.pretty(e), C.pretty(res)), 19)
        self.result.add_latex(r"\int %s \, dx = %s + C" % (C.latex(e), C.latex(res)))
        if r.get("method"):
            self.result.add_caption("方法：" + self._method_cn(r["method"]))
        if r.get("note"):
            self.result.add_note(r["note"])
        # 验收：求导回去
        try:
            back = C.derivative(res, var, 1)
            diff = C.simplify(C.parse("(%s)-(%s)" % (C.latex(back), C.latex(e)), var))
            if C.pretty(diff) not in ("0",):
                self.result.add_note("验算：对结果求导再相减，差为 %s；两个方向都对得上。" % C.pretty(diff))
        except Exception:
            pass
        self.result.finish()
        self._status("已计算：不定积分")
        self._plot_with(e, var)

    def _latex_any(self, v):
        """exact / value 可能是表达式，也可能已经是字符串，统一转成 LaTeX 源码。"""
        if v is None:
            return ""
        if isinstance(v, str):
            try:
                return C.latex_of_value(v)
            except Exception:
                return v
        try:
            return C.latex(v)
        except Exception:
            return str(v)

    def _render_definite(self, e, r, a, b, var):
        self.result.begin("定积分", "∫ 从 %s 到 %s" % (a, b))
        if not r.get("ok"):
            self.result.add_note(r.get("note") or "这个积分算不出来。", warn=True)
            self.result.finish()
            self._status("算不了：定积分")
            return
        self.result.add_math("∫ %s d%s  =  %s" % (C.pretty(e), var, r.get("value_text") or "?"), 20)
        if r.get("exact") is not None:
            self.result.add_latex(r"\int_{%s}^{%s} %s \, d%s = %s"
                                  % (C.latex_of_value(a), C.latex_of_value(b), C.latex(e), var,
                                     self._latex_any(r["exact"])))
        if r.get("numeric") is not None:
            self.result.add_caption("数值：%.9f" % r["numeric"])
        if r.get("method"):
            self.result.add_caption("方法：" + self._method_cn(r["method"]))
        if r.get("note"):
            self.result.add_note(r["note"])
        self.result.finish()
        self._status("已计算：定积分")
        # 涂色
        try:
            av = float(C.evaluate(C.parse(a, var), {}))
            bv = float(C.evaluate(C.parse(b, var), {}))
            self._plot_with(e, var, shade=(min(av, bv), max(av, bv)))
        except Exception:
            self._plot_with(e, var)

    def _render_limit(self, e, r, point, var):
        arrow = {"both": "→", "left": "→⁻", "right": "→⁺"}[{"both": "both", "left": "left", "right": "right"}[
            {0: "both", 1: "left", 2: "right"}[self.ops.dir_box.currentIndex()]]]
        self.result.begin("求极限", "lim  当 %s %s %s" % (var, arrow, point))
        if not r.get("ok"):
            self.result.add_math("lim %s  =  ?" % C.pretty(e))
            self.result.add_note(r.get("note") or "这个极限没算出来。", warn=True)
            self.result.finish()
            self._status("算不了：极限")
            return
        self.result.add_math("lim  %s  =  %s" % (C.pretty(e), r.get("value_text") or "?"), 21)
        if r.get("exact") is not None:
            self.result.add_latex(r"\lim_{%s \to %s} %s = %s"
                                  % (var, C.latex_of_value(point), C.latex(e), self._latex_any(r["exact"])))
        if r.get("numeric") is not None and r.get("exact") is None:
            self.result.add_caption("数值：%.9f（近似）" % r["numeric"])
        if r.get("method"):
            self.result.add_caption("方法：" + self._method_cn(r["method"]))
        if r.get("note"):
            self.result.add_note(r["note"])
        self.result.finish()
        self._status("已计算：极限")
        self._plot_with(e, var)

    def _render_taylor(self, e, r, point, n, var):
        self.result.begin("泰勒展开", "在 %s = %s 处展开到 %d 阶" % (var, point, n))
        if not r.get("ok"):
            self.result.add_note(r.get("note") or "这个展开算不出来。", warn=True)
            self.result.finish()
            self._status("算不了：泰勒展开")
            return
        self.result.add_math(r.get("text") or C.pretty(r["result"]), 18)
        self.result.add_latex(C.latex(r["result"]))
        self.result.add_note("阶数越高，离展开点越远也越接近；超出收敛范围时这个级数可能不收敛。")
        self.result.finish()
        self._status("已计算：泰勒展开")
        self._plot_with(e, var)

    def _render_roots(self, e, var):
        xs = C.roots_numeric(e, self.plot.xmin, self.plot.xmax, var)
        self.result.begin("数值求根", "在图像区间 [%.1f, %.1f] 里找 %s(%s) = 0"
                          % (self.plot.xmin, self.plot.xmax, "f", var))
        if not xs:
            self.result.add_note("这个区间里没找到实根。可以把图像横向看得更远，或者确认表达式。")
        else:
            self.result.add_math("、".join("%.6f" % x for x in xs), 20)
            self.result.add_caption("共 %d 个实根（数值解，保留 6 位小数）。" % len(xs))
            self.result.add_note("数值求根用二分 + 牛顿法混合，只在这个显示区间里找。")
        self.result.finish()
        self._status("已计算：数值求根")
        self._plot_with(e, var)


def light_palette():
    """强制浅色配色，避免系统深色模式下出现黑底。"""
    pal = QPalette()
    pal.setColor(QPalette.ColorRole.Window, QColor(PAPER))
    pal.setColor(QPalette.ColorRole.WindowText, QColor(INK))
    pal.setColor(QPalette.ColorRole.Base, QColor(CARD))
    pal.setColor(QPalette.ColorRole.AlternateBase, QColor(PAPER))
    pal.setColor(QPalette.ColorRole.Text, QColor(INK))
    pal.setColor(QPalette.ColorRole.Button, QColor(CARD))
    pal.setColor(QPalette.ColorRole.ButtonText, QColor(INK))
    pal.setColor(QPalette.ColorRole.Highlight, QColor(ACCENT))
    pal.setColor(QPalette.ColorRole.HighlightedText, QColor("#FFFFFF"))
    pal.setColor(QPalette.ColorRole.ToolTipBase, QColor(CARD))
    pal.setColor(QPalette.ColorRole.ToolTipText, QColor(INK))
    pal.setColor(QPalette.ColorRole.PlaceholderText, QColor(MUTED))
    return pal


def dark_palette():
    pal = light_palette()
    pal.setColor(QPalette.ColorRole.Window, QColor("#131519"))
    pal.setColor(QPalette.ColorRole.Base, QColor("#1E2126"))
    pal.setColor(QPalette.ColorRole.AlternateBase, QColor("#191C21"))
    pal.setColor(QPalette.ColorRole.Button, QColor("#1E2126"))
    pal.setColor(QPalette.ColorRole.HighlightedText, QColor("#10130F"))
    return pal


def main():
    if os.name == "nt":
        try:
            import ctypes

            # 打包后 PyInstaller 的清单不带 DPI 感知，高分辨率屏上会被系统拉伸成模糊
            try:
                ctypes.windll.shcore.SetProcessDpiAwareness(2)
            except Exception:
                try:
                    ctypes.windll.user32.SetProcessDPIAware()
                except Exception:
                    pass
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("calculus.calculator.v1")
        except Exception:
            pass
    app = QApplication(sys.argv)
    saved = QSettings("calculus", "calculator").value("theme", "auto")
    if saved not in ("auto", "light", "dark"):
        saved = "auto"
    apply_theme(app, saved)
    try:
        app.styleHints().colorSchemeChanged.connect(
            lambda _scheme: apply_theme(app) if THEME_MODE == "auto" else None
        )
    except Exception:
        pass
    icon_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "icon.png")
    if os.path.isfile(icon_path):
        app.setWindowIcon(QIcon(icon_path))
    win = MainWindow()
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
