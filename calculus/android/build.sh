#!/usr/bin/env bash
# 打包 Android APK（不依赖 Gradle，直接用 SDK 的 aapt2 / d8 / apksigner）
# 注意：aapt2 不认中文路径，所以先复制到临时目录（纯 ASCII）里构建，最后把 APK 拷回来。
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
SDK="${LOCALAPPDATA:-$HOME/AppData/Local}/Android/Sdk"
BT="$SDK/build-tools/35.0.0"
PLATFORM="$SDK/platforms/android-36/android.jar"

if [ ! -f "$PLATFORM" ]; then
  echo "找不到 android.jar: $PLATFORM" >&2
  exit 1
fi

WORK="${TEMP:-/tmp}/calc_apk"
DIST="$ROOT/dist"
rm -rf "$WORK"
mkdir -p "$WORK"
cp -r "$ROOT/android" "$WORK/android"
mkdir -p "$WORK/www"
cp "$ROOT/www/index.html" "$WORK/www/index.html"
cp "$ROOT/www/app.js" "$WORK/www/app.js"
cp "$ROOT/www/calc.js" "$WORK/www/calc.js"
cp "$ROOT/www/style.css" "$WORK/www/style.css"

BUILD="$WORK/build"
mkdir -p "$BUILD/gen" "$BUILD/classes" "$BUILD/dex" "$DIST"

echo "==> 1/6 编译资源"
"$BT/aapt2.exe" compile --dir "$WORK/android/res" -o "$BUILD/res.zip"

echo "==> 2/6 链接资源 + 资产"
"$BT/aapt2.exe" link \
  -o "$BUILD/app-res.apk" \
  -I "$PLATFORM" \
  --manifest "$WORK/android/AndroidManifest.xml" \
  -R "$BUILD/res.zip" \
  --java "$BUILD/gen" \
  --min-sdk-version 24 \
  --target-sdk-version 34 \
  -A "$WORK/www" \
  --auto-add-overlay

echo "==> 3/6 编译 Java"
javac -encoding UTF-8 -source 8 -target 8 \
  -bootclasspath "$PLATFORM" \
  -d "$BUILD/classes" \
  $(find "$WORK/android/src" "$BUILD/gen" -name "*.java") || { echo "Java 编译失败，已中止"; exit 1; }

echo "==> 4/6 dex"
"$BT/d8.bat" --release --lib "$PLATFORM" --min-api 24 \
  --output "$BUILD/dex" \
  $(find "$BUILD/classes" -name "*.class")

echo "==> 5/6 合成 APK"
cp "$BUILD/app-res.apk" "$BUILD/app-unsigned.apk"
python - "$BUILD/app-unsigned.apk" "$BUILD/dex/classes.dex" <<'PY'
import sys, zipfile
apk, dex = sys.argv[1], sys.argv[2]
with zipfile.ZipFile(apk, "a", zipfile.ZIP_DEFLATED) as z:
    z.write(dex, "classes.dex")
print("  classes.dex 已加入")
PY

KS="${LOCALAPPDATA:-$HOME}/linalg_android/debug.keystore"
mkdir -p "$(dirname "$KS")"
if [ ! -f "$KS" ]; then
  keytool -genkeypair -keystore "$KS" -alias androiddebugkey \
    -storepass android -keypass android -keyalg RSA -keysize 2048 -validity 10000 \
    -dname "CN=Android Debug,O=Android,C=US" >/dev/null 2>&1
fi

"$BT/zipalign.exe" -f -p 4 "$BUILD/app-unsigned.apk" "$BUILD/app-aligned.apk"

"$BT/apksigner.bat" sign \
  --ks "$KS" --ks-key-alias androiddebugkey \
  --ks-pass pass:android --key-pass pass:android \
  --out "$BUILD/微积分计算器-android.apk" \
  "$BUILD/app-aligned.apk"

cp "$BUILD/微积分计算器-android.apk" "$DIST/微积分计算器-android.apk"
"$BT/apksigner.bat" verify --print-certs "$DIST/微积分计算器-android.apk" | head -3

echo "==> 6/6 完成"
ls -l "$DIST/微积分计算器-android.apk"
