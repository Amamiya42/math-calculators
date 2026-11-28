# 微积分计算器

离线的微积分计算器：求导、积分（含反常积分）、极限、泰勒展开、函数图像。桌面、Android、网页三端同一套功能，全部在本机计算，不联网、不上传任何内容。

<p align="center">
  <img src="../docs/calculus-pc.png" width="49%" alt="桌面版（浅色）">
  <img src="../docs/calculus-dark.png" width="49%" alt="桌面版（深色）">
</p>

<p align="center">
  <img src="../docs/calculus-android.png" width="30%" alt="Android 版（浅色）">
  <img src="../docs/calculus-android-dark.png" width="30%" alt="Android 版（深色）">
</p>

## 能算什么

| 功能 | 说明 |
| --- | --- |
| 求导 | 一 / 二 / 三阶，也可在指定点求导数值；结果是精确表达式 |
| 不定积分 | 多项式、有理式、根式、指数、对数、三角与常见换元/分部积分题型，结果省略 +C |
| 定积分 | 精确值优先，否则给数值并标注；图像上把积分区域涂色 |
| 反常积分 | 无穷限、端点瑕点、内部瑕点；判敛散用幂次检验 + 原函数极限兜底，发散会明说 |
| 极限 | 代入 → 化简 → 洛必达（≤6 轮）→ 数值逼近；左/右/双侧，`\infty` 也能填 |
| 泰勒展开 | 指定点、指定阶，给出截断多项式 |
| 化简 / 展开 / 因式分解 / 数值求根 | 整理表达式、找区间内的实根 |
| 函数图像 | 自动裁剪纵向范围、奇点断线、切线、定积分阴影 |

算不了的时候会明确说明原因，不会编造答案：非初等原函数（`e^{-x²}`、`sin(x²)`）不给符号积分；区间内部判不了收敛性的瑕点直接拒绝；复数解、多变量、隐函数不在范围内。

## 输入

LaTeX 与普通写法可以混着写：

```text
\frac{1}{2}       1/2
\sqrt{x}          \sqrt[3]{x}
x^{2}             x^2        e^{x}
\sin x            \cos(2x)   \tan x
\ln x             \log x     \pi        \alpha
```

隐式乘法也认：`2x`、`3\sin x`、`x(x+1)`。

## 三个版本

| 版本 | 文件 | 说明 |
| --- | --- | --- |
| Windows | `微积分计算器-windows-x64.exe` | 免安装单文件，双击即用 |
| Android | `微积分计算器-android.apk` | API 24+，91 KB |
| 网页 | `微积分计算器-web.html` | 单文件，任意浏览器离线打开 |

三端都支持深色模式，可选「自动 / 浅色 / 深色」；自动模式下跟随系统，Android 端状态栏与页面一起变色。

## 目录结构

```
desktop/     Python + PyQt6 桌面版（main.py、calc_core.py 符号内核、自测、使用说明）
android/     WebView 壳 + 纯 JS 内核（www/），build.sh 手工打包 APK
web/         单文件网页版
tools/       build_web.py（生成单文件网页）、publish.py（发布到 GitHub / Gitee）
docs/        截图
```

## 本地运行

桌面版：

```bash
pip install PyQt6
python desktop/main.py
```

打包 exe：

```bash
cd desktop && python -m PyInstaller --noconfirm --clean --onefile --windowed ^
  --name "微积分计算器" --icon assets/icon.ico --add-data "assets;assets" ^
  --hidden-import calc_core --manifest dpi.manifest main.py
```

网页版：

```bash
python tools/build_web.py     # 生成 web/微积分计算器.html
```

Android 版（需要 JDK 17 + Android SDK build-tools 35 / platform android-36）：

```bash
cd android && bash build.sh   # 产物在 android/dist/
```

## 自测

```bash
python desktop/calc_selftest.py      # 159 项断言
node android/www/calc.test.js        # 183 项断言
```

两个内核都不使用 `eval` / `exec`，纯标准库（JS 版自写 BigInt 分数）。

## 许可

MIT，见 [LICENSE](LICENSE)。
