@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo 페이지를 만드는 중입니다...
python build.py
if errorlevel 1 (
  echo.
  echo 페이지를 만들지 못했습니다. 위 오류 문구를 Claude에게 보내주세요.
  pause
  exit /b
)
echo.
echo 브라우저에서 http://localhost:8000 을 엽니다.
echo 다 보고 나면 이 창을 닫으세요.
start "" /b cmd /c "timeout /t 2 >nul & start http://localhost:8000"
python -m http.server 8000 --directory site
