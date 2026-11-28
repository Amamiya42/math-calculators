# 数学计算器（线代 + 微积分）

两个离线、免费、无广告的数学计算器，各自支持 Windows 桌面 / Android / 网页单文件三种版本。所有计算都在本机完成，不联网、不上传任何内容，也不依赖第三方数学库。

<table>
<tr>
<td width="50%"><b>线代计算器</b><br><img src="docs/linalg-pc.png" alt="线代计算器"></td>
<td width="50%"><b>微积分计算器</b><br><img src="docs/calculus-pc.png" alt="微积分计算器"></td>
</tr>
</table>

## 两个项目

| 项目 | 能算什么 | 文档 | 版本 |
| --- | --- | --- | --- |
| [线代计算器](linalg/) | 矩阵加减乘、转置、数乘、幂；行列式、逆、秩、迹、行最简形；解 Ax=b（唯一 / 无穷多 / 无解）、**零空间**；增广矩阵；**含参数矩阵**（`a`、`λ`、`α`，能给带参数的阶梯形并按参数取值分情况）；特征值、LU / QR / SVD | [linalg/README.md](linalg/README.md) | v1.6 |
| [微积分计算器](calculus/) | 求导（一/二/三阶、某点）、不定积分、定积分、**反常积分**（含敛散性判定）、极限（左/右/双侧、洛必达）、泰勒展开、化简 / 展开 / 因式分解 / 数值求根、函数图像 | [calculus/README.md](calculus/README.md) | v1.0 |

两者的共同点：

- **LaTeX 输入**：`\frac{1}{2}`、`\sqrt[3]{x}`、`x^{2}`、`\sin x`、`\pi`、`\alpha` 都能直接写，也认普通写法，可以混排。
- **精确优先**：线代用分数精确运算；微积分能给出精确表达式就给精确值，否则给数值并标注。
- **不编答案**：算不了的时候明确说明原因（非初等原函数、判不了收敛性的瑕点、超出范围的题型），不会硬凑一个数。
- **深色模式**：自动跟随系统 / 手动浅色 / 手动深色三态，桌面端记在系统设置里，网页与 Android 记在本地存储。

## 下载

在 [Releases](../../releases) 里按版本取：

| 平台 | 线代计算器 | 微积分计算器 |
| --- | --- | --- |
| Windows 10/11（免安装） | `线代计算器-windows-x64.exe` | `微积分计算器-windows-x64.exe` |
| Android 7.0+ | `线代计算器-android.apk` | `微积分计算器-android.apk` |
| 任意系统（单文件网页） | `线代计算器-web.html` | `微积分计算器-web.html` |

Release 里的文件名在两个平台略有差别：Gitee 保留中文名，GitHub 会把非 ASCII 字符抹掉，所以 GitHub 上是
`linalg-*` 与 `calculus-*`（例如 `linalg-android.apk`、`calculus-windows-x64.exe`），内容完全一样。

网页版双击就能打开，不需要安装、不需要联网，手机浏览器也能用——给 macOS / Linux / 其他平台的替代方案就是它。

## 目录结构

```
linalg/                线代计算器
  desktop/             Python + PyQt6 桌面版（main.py、linalg_core.py、symbolic.py、自测）
  android/             WebView 壳 + 纯 JS 内核（www/lin.js），build.sh 手工打包 APK
  web/                 单文件网页版
calculus/              微积分计算器
  desktop/             Python + PyQt6 桌面版（main.py、calc_core.py、自测）
  android/             WebView 壳 + 纯 JS 内核（www/calc.js），build.sh 手工打包 APK
  web/                 单文件网页版
docs/                  截图
tools/                 发布脚本、网页打包脚本
```

## 从源码构建

桌面版（Windows）：

```powershell
pip install PyQt6
cd linalg\desktop
python main.py
```

打包 exe 的完整命令见各自的 README（都带 DPI manifest，高分屏不模糊）。

网页版：

```powershell
python tools\build_web.py linalg      # 生成 linalg/web/线代计算器.html
python tools\build_web.py calculus    # 生成 calculus/web/微积分计算器.html
```

Android 版（需要 JDK 17 + Android SDK build-tools 35 / platform android-36）：

```bash
cd linalg/android && bash build.sh
```

## 自测

```powershell
python calculus\desktop\calc_selftest.py # 微积分 Python 内核：159 项断言
node linalg\android\www\lin.test.js      # 线代 JS 内核：107 项
node calculus\android\www\calc.test.js   # 微积分 JS 内核：183 项
```

线代 Python 内核的验证是开发期用 numpy 做的随机对拍（det / rank / 逆 / PA=LU / QR / SVD 重构），仓库里没有单独的测试脚本。

两套内核都不使用 `eval` / `exec`；Python 版纯标准库，JS 版自写 BigInt 分数，同一道题在两端对拍过（微积分 66 项数值差 ≤1e-9）。

## 许可

MIT，见 [LICENSE](LICENSE)。
