@echo off
cd /d "%~dp0review"
if not exist node_modules (
  echo Installing dependencies...
  call npm install
)
echo Opening Game Review: http://localhost:5173
call npm run dev -- --open
