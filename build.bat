@echo off
setlocal

echo === Wife Assistant Build ===
echo.

set "ROOT_DIR=%~dp0"
cd /d "%ROOT_DIR%"

set "PYTHON_EXE=python"
if exist ".venv\Scripts\python.exe" set "PYTHON_EXE=.venv\Scripts\python.exe"

echo [1/4] Install Python dependencies...
"%PYTHON_EXE%" -m pip install -r requirements.txt
if errorlevel 1 goto :error

"%PYTHON_EXE%" -m pip install pyinstaller
if errorlevel 1 goto :error

echo [2/4] Check bundled 7-Zip files...
if not exist "tools\7zip" mkdir "tools\7zip"

if not exist "tools\7zip\7z.exe" (
    if exist "C:\Program Files\7-Zip\7z.exe" (
        copy /Y "C:\Program Files\7-Zip\7z.exe" "tools\7zip\7z.exe" >nul
        copy /Y "C:\Program Files\7-Zip\7z.dll" "tools\7zip\7z.dll" >nul
    ) else if exist "C:\Program Files (x86)\7-Zip\7z.exe" (
        copy /Y "C:\Program Files (x86)\7-Zip\7z.exe" "tools\7zip\7z.exe" >nul
        copy /Y "C:\Program Files (x86)\7-Zip\7z.dll" "tools\7zip\7z.dll" >nul
    )
)

if not exist "tools\7zip\7z.exe" (
    echo ERROR: 7z.exe not found in tools\7zip or local 7-Zip install.
    goto :error
)

if not exist "tools\7zip\7z.dll" (
    echo ERROR: 7z.dll not found in tools\7zip or local 7-Zip install.
    goto :error
)

echo [3/4] Build frontend...
call npm run build
if errorlevel 1 goto :error

echo [4/4] Package exe...
"%PYTHON_EXE%" -m PyInstaller ^
  --clean ^
  --noconfirm ^
  --onefile ^
  --windowed ^
  --name WifeAssistant ^
  --add-data "dist;dist" ^
  --add-binary "tools\7zip\7z.exe;tools\7zip" ^
  --add-binary "tools\7zip\7z.dll;tools\7zip" ^
  --hidden-import=pystray._win32 ^
  --hidden-import=PIL._tkinter_finder ^
  --hidden-import=win32api ^
  --hidden-import=win32con ^
  --hidden-import=win32clipboard ^
  app.py
if errorlevel 1 goto :error

echo.
echo Build complete: dist\WifeAssistant.exe
goto :end

:error
echo.
echo Build failed.
exit /b 1

:end
endlocal
