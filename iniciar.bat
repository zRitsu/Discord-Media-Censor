@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"

set "VENV_DIR=.venv"
set "VENV_PY=%VENV_DIR%\Scripts\python.exe"
set "VENV_PYW=%VENV_DIR%\Scripts\pythonw.exe"
set "STAMP=%VENV_DIR%\.requirements.stamp"

if not exist "%VENV_PY%" goto :create_venv
goto :check_deps

:create_venv
echo [Setup] Ambiente virtual nao encontrado. Criando "%VENV_DIR%"...
set "BOOT_PY="

py -3 -c "import sys" >nul 2>&1
if not errorlevel 1 (
    set "BOOT_PY=py -3"
    goto :run_venv_create
)

python -c "import sys" >nul 2>&1
if not errorlevel 1 (
    set "BOOT_PY=python"
    goto :run_venv_create
)

echo.
echo [Erro] Python 3 nao foi encontrado neste computador.
echo Instale o Python 3 em https://www.python.org/downloads/ e tente novamente.
echo.
pause
exit /b 1

:run_venv_create
%BOOT_PY% -m venv "%VENV_DIR%"
if errorlevel 1 (
    echo.
    echo [Erro] Falha ao criar o ambiente virtual "%VENV_DIR%".
    echo.
    pause
    exit /b 1
)

:check_deps
set "NEED_INSTALL=0"
if not exist "%STAMP%" set "NEED_INSTALL=1"
if "%NEED_INSTALL%"=="0" (
    fc /b "requirements.txt" "%STAMP%" >nul 2>&1
    if errorlevel 1 set "NEED_INSTALL=1"
)
if "%NEED_INSTALL%"=="0" (
    "%VENV_PY%" -c "import PIL, imageio_ffmpeg" >nul 2>&1
    if errorlevel 1 set "NEED_INSTALL=1"
)

if "%NEED_INSTALL%"=="1" goto :install_deps
goto :launch

:install_deps
echo [Setup] Instalando/atualizando dependencias na .venv ^(Pillow + FFmpeg^)...
"%VENV_PY%" -m pip install -r "requirements.txt"
if errorlevel 1 (
    echo.
    echo [Erro] Falha ao instalar as dependencias de requirements.txt.
    echo Verifique sua conexao com a internet e tente novamente.
    echo.
    pause
    exit /b 1
)
copy /y "requirements.txt" "%STAMP%" >nul

:launch
if exist "%VENV_PYW%" (
    start "" "%VENV_PYW%" "main.py" %*
) else (
    "%VENV_PY%" "main.py" %*
)
exit /b 0
