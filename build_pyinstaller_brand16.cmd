@echo off
setlocal
pyinstaller --noconfirm --clean ^
  --onefile --noconsole ^
  --name UserAltTabApp ^
  --icon wlo.ico ^
  --collect-all PyQt6 ^
  CustomAltTabPro_compact_v2_brand16.py
if %ERRORLEVEL% NEQ 0 (
  echo [오류] PyInstaller 빌드 실패
  exit /b 1
)
echo [완료] dist\UserAltTabApp.exe 생성됨
endlocal
