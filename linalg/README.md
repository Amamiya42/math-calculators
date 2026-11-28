# 线代计算器

一个离线、免费、不弹广告的线性代数计算器，覆盖课程作业里真正会遇到的那些题：矩阵运算、行列式、逆、秩、行最简形、方程组、特征值、分解，以及**带参数**（`a`、`λ`、`α`…）的各类问法。

同一个内核做了三种前端：Windows 桌面版、Android 版、网页单文件版。三者的计算逻辑完全一致——网页版和 Android 版共用一份 JavaScript 内核，桌面版是同一套算法用 Python 重写，两边都有随机对拍测试。

<p align="center">
  <img src="../docs/linalg-pc.png" width="49%" alt="桌面版（浅色）">
  <img src="../docs/linalg-dark.png" width="49%" alt="桌面版（深色）">
</p>

<p align="center">
  <img src="../docs/linalg-android.png" width="320" alt="Android 版">
</p>

## 三个版本，按需取用

| 版本 | 适用 | 获取方式 |
| --- | --- | --- |
| **网页版（最通用）** | 任意系统、任意浏览器，Windows / macOS / Linux / 手机都能开 | [`../../linalg/web/线代计算器.html`](../../linalg/web/线代计算器.html)，双击即用，无需安装、无需联网 |
| **Windows 桌面版** | Windows 10/11，免安装 | Releases 里的 `线代计算器-windows-x64.exe` |
| **Android 版** | Android 7.0（API 24）及以上 | Releases 里的 `线代计算器-android.apk` |

没有 Python、没有 Node、没有网络也能跑。网页版是单个 HTML，拷到 U 盘里同样能用。

## 支持的功能

**矩阵与数值**

- 加、减、乘、转置、数乘、幂
- 行列式 `|A|`、逆矩阵 `A⁻¹`、秩 `rank(A)`、迹 `tr(A)`
- 行最简形，附每一步行变换
- 解 `Ax = b`：自动判定唯一解 / 无穷多解 / 无解
- 解 `Ax = 0`（零空间）：给出基础解系、零空间维数、通解
- 增广矩阵 `[A|b]` 的行最简形，结果里带竖线分栏
- 特征值 / 特征向量、LU、QR、SVD

**带参数（一次一个符号）**

- 含参数的行列式、逆、秩、迹、行最简形
- 解含参数的 `Ax = b`：先给一般取值下的解，再逐个讨论使 `|A| = 0` 的特殊取值
- 令 `|A| = 0` 求参数：给出因式分解与具体根，例如 `a³ − 3a + 2 = (a − 1)²(a + 2)`，根为 `a = 1、−2`
- 含参数的行最简形会给一张**保留参数的阶梯形**（只做交换、乘非零常数、加倍数，不除以含参数的主元），再按参数取值给出最简形

**输入方式**

- 格子逐格输入，回车 / Tab 跳下一格，空格按 0 处理
- MATLAB 式一行写完：`[1 2 3; 4 5 6]`、`A = [1 2 3; 4 5 6]`、逗号分隔也行
- 整段矩阵直接粘进任意格子
- 增广矩阵：`[1 2 3 | 4; 5 6 7 | 8]`，一次填好 A 和 b
- LaTeX：`\alpha`、`\lambda`、`\frac{1}{2}`、`x^{2}`，整张矩阵也可以写 `\begin{bmatrix} 1 & 2 \\ 3 & 4 \end{bmatrix}`

**结果呈现**

- 默认精确分数（`3/4`、`−1/2`），可一键切换成小数
- 矩阵按小数点对齐
- 一键复制结果
- 每一步行变换都能展开看

## 快速开始

### 网页版

双击 `../../linalg/web/线代计算器.html` 就能用。想要在线版可以把它丢到任意静态托管（GitHub Pages / Gitee Pages 都行）。

### Windows

下载 `线代计算器-windows-x64.exe`，双击运行。首次启动约 2 秒（单文件解包）。不需要安装 Python。

从源码运行：

```bat
pip install -r desktop\requirements.txt
cd desktop
python main.py
```

### Android

下载 `线代计算器-android.apk`，允许「安装未知来源应用」后安装。APK 使用调试签名，仅供个人安装使用。

## 从源码构建

### Windows 桌面版

```bat
pip install -r desktop\requirements.txt pyinstaller
cd desktop
pyinstaller --noconfirm --clean --onefile --windowed ^
  --name "线代计算器" --icon assets\icon.ico ^
  --add-data "assets;assets" main.py
```

产物在 `dist\线代计算器.exe`。

### Android

需要 JDK 17 + Android SDK（build-tools 里有 `aapt2`、`d8`、`zipalign`、`apksigner`）。项目不依赖 Gradle：

```bash
cd android
bash build.sh          # 产出 dist/线代计算器-android.apk
```

脚本会先把工程复制到临时目录再打包（`aapt2` 不认中文路径），签名用的是 `%LOCALAPPDATA%\linalg_android\debug.keystore`，首次运行自动生成。

### 网页单文件版

把 `android/www/` 里的 `style.css`、`lin.js`、`app.js` 内联进 `index.html` 即可，见 `tools/build_web.py`。

## 测试

```bash
# JavaScript 内核（Android / 网页共用）
node android/www/lin.test.js
```

覆盖：行列式/逆/秩与数值实现对照、`PA = LU`、`A = QR` 且 Q 正交、SVD 重构、特征值（含复数）、含参数的行列式与因式分解、参数方程组的分类、阶梯形的 `pending` 主元、LaTeX 归一化、50 轮随机矩阵对拍。

Python 桌面版内核与 JS 版逐项对照过（`desktop/linalg_core.py`、`desktop/symbolic.py`）。

## 目录结构

```
desktop/            Windows 桌面版（PyQt6）
  main.py           界面
  linalg_core.py    精确分数数值内核
  symbolic.py       多变量多项式 / 有理函数符号内核
android/            Android 版（WebView + 纯 JS）
  www/              前端与 JS 内核（lin.js）
  android/          Manifest、资源、MainActivity
  build.sh          手工打包脚本
web/                单文件网页版
docs/               截图
```

## 已知限制

- 矩阵最大 6×6
- 一次只处理一个符号参数；`ab − 1` 这种两个参数的表达式会提示先代数字
- 特征值、LU、QR、SVD 需要具体数字（含参数时会明确提示）
- 字符型参数用有理根定理求根：三次以内给精确解，四次及以上给数值近似
- LaTeX 只支持常用子集（希腊字母、`\frac`、上标、`\cdot`、`\times`），`\sqrt` 会提示改用 0.5 次方

## 自行发布到 GitHub

仓库已经在本地提交好（`main` 分支）。发布脚本会推送代码、建 `v1.5` Release 并上传三个安装包。

PowerShell：

```powershell
cd C:\Users\Amamiya42\Desktop\linalg-calculator
$env:GH_TOKEN = "ghp_你的token"      # 需要 repo 权限（classic PAT）
$env:GH_REPO = "你的用户名/linalg-calculator"
python tools\publish_github.py
```

使用前先在网页上建一个空仓库 `linalg-calculator`（不要勾选初始化 README）。

脚本做了两件值得知道的事：

- 本机全局 git 配了 `ghfast.top` 镜像改写，直接 push github.com 会被改道；脚本临时卸掉这条配置，push 完再原样恢复。
- token 只放在进程环境变量里，不写进 `.git/config`，也不进仓库。

## 许可

MIT，见 [LICENSE](LICENSE)。
