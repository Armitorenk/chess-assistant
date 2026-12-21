@echo off
chcp 65001 >nul
cd /d "%~dp0analiz"
if not exist node_modules (
  echo Bagimliliklar kuruluyor...
  call npm install
)
echo Oyun Incelemesi aciliyor: http://localhost:5173
call npm run dev -- --open
