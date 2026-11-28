@echo off
cd /d "%~dp0"

if exist "%~dp0线代计算器.exe" (
    start "" "%~dp0线代计算器.exe"
    exit /b
)

where pythonw >nul 2>nul
if errorlevel 1 (
    echo 没找到 pythonw.exe，请先安装 Python 3，或者直接运行已打包的 线代计算器.exe
    pause
    exit /b 1
)

start "" pythonw "%~dp0main.py"
