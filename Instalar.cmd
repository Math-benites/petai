@echo off
rem Abre o assistente de instalacao do ClaudePet.
rem Se nao houver Python 3 com tkinter, oferece instalar (winget, so para o seu usuario, sem administrador).
setlocal
set "PYW="
call :findpy
if defined PYW goto run

echo.
echo Python 3 nao foi encontrado neste computador (o ClaudePet precisa dele).
where winget >nul 2>nul
if errorlevel 1 goto manual
echo O winget (instalador oficial do Windows) pode instalar o Python 3.12 so para o seu usuario.
choice /c SN /m "Instalar o Python 3.12 agora"
if errorlevel 2 goto manual
winget install -e --id Python.Python.3.12 --scope user --silent --accept-package-agreements --accept-source-agreements
call :findpy
if defined PYW goto run
echo.
echo Nao consegui localizar o Python depois da instalacao. Feche esta janela e rode o Instalar.cmd de novo.
pause
exit /b 1

:manual
echo.
echo Instale o Python 3 em https://www.python.org/downloads/windows/ e rode o Instalar.cmd de novo.
echo (No instalador, deixe marcado "tcl/tk and IDLE".)
if not defined PET_NOBROWSER start "" "https://www.python.org/downloads/windows/"
pause
exit /b 1

:run
start "" "%PYW%" "%~dp0setup.pyw"
exit /b 0

:findpy
rem 1) pythonw no PATH (que realmente rode e tenha tkinter; ignora o atalho da Microsoft Store)
for /f "delims=" %%I in ('where pythonw 2^>nul') do (
  if not defined PYW (
    "%%~dpIpython.exe" -c "import tkinter" >nul 2>nul && set "PYW=%%I"
  )
)
if defined PYW exit /b 0
rem 2) pastas padrao do instalador por usuario (python.org / winget)
for /d %%D in ("%LOCALAPPDATA%\Programs\Python\Python3*") do (
  if not defined PYW if exist "%%D\pythonw.exe" (
    "%%D\python.exe" -c "import tkinter" >nul 2>nul && set "PYW=%%D\pythonw.exe"
  )
)
exit /b 0
