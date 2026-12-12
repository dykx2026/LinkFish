@echo off
chcp 65001 >nul
cd /d "%~dp0"
rem 无控制台窗口启动（pythonw）
start "" pythonw "%~dp0LinkFish.py"
exit /b 0
