@echo off
chcp 65001 >nul
cd /d "%~dp0"
if exist "微积分计算器.exe" (
    start "" "微积分计算器.exe"
    exit /b 0
)
where pythonw >nul 2>nul
if %errorlevel%==0 (
    start "" pythonw main.py
    exit /b 0
)
where python >nul 2>nul
if %errorlevel%==0 (
    python main.py
    exit /b 0
)
echo.
echo 没有找到 Python，也没有找到打包好的 微积分计算器.exe。
echo 请把 微积分计算器.exe 放到这个文件夹里，或者先装一个 Python 3.10 以上版本。
echo.
pause
