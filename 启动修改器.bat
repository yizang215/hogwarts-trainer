@echo off
chcp 65001 >nul
cd /d "%~dp0"
if exist "dist\Hogwarts-Trainer-v1.0.0.exe" (
    start "" "dist\Hogwarts-Trainer-v1.0.0.exe"
) else (
    python main.py
)
