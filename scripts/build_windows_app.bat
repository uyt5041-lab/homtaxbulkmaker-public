@echo off
setlocal

set ROOT_DIR=%~dp0..
cd /d "%ROOT_DIR%"

powershell -ExecutionPolicy Bypass -File "scripts\build_windows_app.ps1" %*
if errorlevel 1 (
  echo Build failed.
  exit /b 1
)

echo Build finished.
echo Output:
echo  - dist\HometaxBulkMaker\HometaxBulkMaker.exe
echo  - dist\HometaxBulkMaker\
echo.
echo IMPORTANT:
echo  - Run dist\HometaxBulkMaker\HometaxBulkMaker.exe
echo  - Do not run a copied standalone exe without the _internal folder
exit /b 0
