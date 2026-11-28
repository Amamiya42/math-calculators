@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo 正在打包 Windows 单文件版（第一次会慢一点，大概 1 分钟）...
python -m PyInstaller --noconfirm --clean --onefile --windowed ^
  --name "微积分计算器" ^
  --icon "assets\icon.ico" ^
  --add-data "assets;assets" ^
  --hidden-import calc_core ^
  main.py
if errorlevel 1 (
    echo.
    echo 打包失败。先确认装了 PyInstaller：python -m pip install pyinstaller
    pause
    exit /b 1
)
if exist "dist\微积分计算器.exe" (
    move /y "dist\微积分计算器.exe" "微积分计算器.exe" >nul
)
rmdir /s /q build 2>nul
rmdir /s /q dist 2>nul
del /q "微积分计算器.spec" 2>nul
echo.
echo 打包好了：微积分计算器.exe
pause
