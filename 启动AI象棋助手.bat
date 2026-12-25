@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo 未找到项目虚拟环境，请先在项目目录安装依赖。
  pause
  exit /b 1
)
start "AI象棋对弈助手" ".venv\Scripts\python.exe" -m app.main
