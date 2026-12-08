@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul
set "PYTHONUTF8=1"
echo Recuperador W6-1500 - v1.3.0 - Edicao para distribuicao
echo Para diagnosticar ou recuperar, execute este arquivo como administrador.
py -3 -c "import sys; sys.exit(0 if sys.version_info >= (3,12) else 1)" >nul 2>&1
if errorlevel 1 goto try_python
py -3 menu.py
goto end
:try_python
python -c "import sys; sys.exit(0 if sys.version_info >= (3,12) else 1)" >nul 2>&1
if errorlevel 1 goto missing
python menu.py
goto end
:missing
echo.
echo Python 3.12 ou superior nao localizado.
echo Baixe o Python em https://www.python.org/downloads/windows/
:end
echo.
pause
endlocal
