@echo off
rem Opens the PETAI (ClaudePet) setup wizard.
rem If Python 3 with tkinter is missing, offers to install it (winget, current user only, no administrator).
setlocal
set "PYW="
call :findpy
if defined PYW goto run

echo.
echo Python 3 was not found on this computer (PETAI needs it).
where winget >nul 2>nul
if errorlevel 1 goto manual
echo winget (the official Windows installer) can install Python 3.12 for your user only.
choice /c YN /m "Install Python 3.12 now"
if errorlevel 2 goto manual
winget install -e --id Python.Python.3.12 --scope user --silent --accept-package-agreements --accept-source-agreements
call :findpy
if defined PYW goto run
echo.
echo Could not find Python after installing. Close this window and run Instalar.cmd again.
pause
exit /b 1

:manual
echo.
echo Install Python 3 from https://www.python.org/downloads/windows/ and run Instalar.cmd again.
echo (In the installer, keep "tcl/tk and IDLE" checked.)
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
