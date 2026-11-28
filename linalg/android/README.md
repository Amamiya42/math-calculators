# Android 版

WebView 外壳 + 纯 JavaScript 内核，不依赖 Gradle，也不需要任何第三方运行时。

## 目录

- `www/` — 前端页面、样式、JS 内核（`lin.js`）与内核测试（`lin.test.js`）
- `android/` — `AndroidManifest.xml`、资源、`MainActivity.java`
- `build.sh` — 手工打包脚本（aapt2 → javac → d8 → zipalign → apksigner）

## 构建

需要 JDK 17 与 Android SDK（platforms 里至少有 `android-36`，build-tools 里有 `aapt2`、`d8`、`zipalign`、`apksigner`）。

```bash
bash build.sh
```

产物：`dist/线代计算器-android.apk`。

要点：

- `aapt2` 不认中文路径，脚本会先把工程复制到临时目录再打包。
- 签名密钥放在 `%LOCALAPPDATA%\linalg_android\debug.keystore`，首次运行自动生成；**删除它会导致已安装的旧版本无法覆盖升级**。
- `javac` 用 `-source 8 -target 8`，因此 Java 代码里不能用 lambda。

## 内核测试

```bash
node www/lin.test.js
```
