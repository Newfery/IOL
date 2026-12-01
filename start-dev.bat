@echo off
setlocal

if /i "%~1"=="backend" goto run_backend
if /i "%~1"=="frontend" goto run_frontend

start "Invertix Backend" cmd /k ""%~f0" backend"
start "Invertix Frontend" cmd /k ""%~f0" frontend"
exit /b 0

:run_backend
cd /d "%~dp0backend"
set "PYTHON_CMD="
if exist "venv\Scripts\python.exe" (
  "venv\Scripts\python.exe" --version >nul 2>nul
  if not errorlevel 1 set "PYTHON_CMD=venv\Scripts\python.exe"
)
if not defined PYTHON_CMD (
  py -3.12 --version >nul 2>nul
  if not errorlevel 1 set "PYTHON_CMD=py -3.12"
)
if not defined PYTHON_CMD (
  py -3 --version >nul 2>nul
  if not errorlevel 1 set "PYTHON_CMD=py -3"
)
if not defined PYTHON_CMD (
  python --version >nul 2>nul
  if not errorlevel 1 set "PYTHON_CMD=python"
)
if not defined PYTHON_CMD (
  where winget >nul 2>nul
  if errorlevel 1 (
    echo No se encontro Python ni winget para instalarlo automaticamente.
    echo Instala Python 3.12 y vuelve a ejecutar este archivo.
    pause
    exit /b 1
  )
  echo No se encontro Python. Instalando Python 3.12...
  winget install --id Python.Python.3.12 --exact --scope user --silent --accept-package-agreements --accept-source-agreements
  if errorlevel 1 (
    echo No se pudo instalar Python 3.12. Revisa winget y vuelve a intentarlo.
    pause
    exit /b 1
  )
  py -3.12 --version >nul 2>nul
  if not errorlevel 1 set "PYTHON_CMD=py -3.12"
  if not defined PYTHON_CMD (
    echo Python se instalo, pero no se pudo localizar el ejecutable.
    pause
    exit /b 1
  )
)
if not exist "venv\Scripts\python.exe" (
  echo Preparando el entorno virtual del backend...
  call %PYTHON_CMD% -m venv venv
  if errorlevel 1 (
    echo No se pudo crear el entorno virtual del backend.
    pause
    exit /b 1
  )
)
echo Comprobando e instalando dependencias del backend...
"venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r requirements.txt
if errorlevel 1 (
  echo No se pudieron instalar las dependencias del backend.
  pause
  exit /b 1
)
call "venv\Scripts\python.exe" -m uvicorn src.app:app --reload --host 127.0.0.1 --port 8000
echo.
echo El backend se detuvo. Revisa los errores de esta ventana.
pause
exit /b

:run_frontend
cd /d "%~dp0frontend"
rem Use the frontend origin so other devices reach the API through Vite's proxy.
set "VITE_API_URL="
set "PORTABLE_NODE=%~dp0.local-node\node-v26.13.1-win-x64"
if not exist "%PORTABLE_NODE%\node.exe" (
  echo Descargando Node.js para el frontend...
  powershell -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference = 'Stop'; $archive = Join-Path $env:TEMP 'node-v26.13.1-win-x64.zip'; New-Item -ItemType Directory -Force -Path '%~dp0.local-node' | Out-Null; Invoke-WebRequest -Uri 'https://nodejs.org/dist/v26.13.1/node-v26.13.1-win-x64.zip' -OutFile $archive; Expand-Archive -LiteralPath $archive -DestinationPath '%~dp0.local-node' -Force; Remove-Item -LiteralPath $archive"
  if errorlevel 1 (
    echo No se pudo descargar Node.js. Revisa tu conexion e intenta de nuevo.
    pause
    exit /b 1
  )
)
if not exist "%PORTABLE_NODE%\npm.cmd" (
  echo No se encontro npm dentro de la instalacion de Node.js.
  pause
  exit /b 1
)
if exist "%PORTABLE_NODE%\node.exe" set "PATH=%PORTABLE_NODE%;%PATH%"
call npm ls --depth=0 >nul 2>nul
if errorlevel 1 (
  echo Instalando dependencias del frontend...
  call npm install
  if errorlevel 1 (
    echo No se pudieron instalar las dependencias del frontend.
    pause
    exit /b 1
  )
)
call npm run dev
if errorlevel 1 (
  echo El frontend se detuvo. Revisa los errores de esta ventana.
  pause
)
exit /b
