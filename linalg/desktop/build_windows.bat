@echo off
chcp 65001 >nul
cd /d "%~dp0"
python -m pip install -r requirements.txt
python -m pip install pyinstaller
python -m PyInstaller --noconfirm --clean --onefile --windowed ^
  --name "线代计算器" --icon assets\icon.ico ^
  --add-data "assets;assets" main.py
if errorlevel 1 (
  echo.
  echo 打包失败，看上面的报错。
  pause
  exit /b 1
)
echo.
echo 打包完成：dist\线代计算器.exe
pause
