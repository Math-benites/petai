@echo off
rem Opens PETAI without installing (if it is already running, it just brings the window back).
setlocal
cd /d "%~dp0"
where pythonw >nul 2>nul && (start "" pythonw "%~dp0claudepet.pyw" & exit /b 0)
for /d %%D in ("%LOCALAPPDATA%\Programs\Python\Python3*") do if exist "%%D\pythonw.exe" (start "" "%%D\pythonw.exe" "%~dp0claudepet.pyw" & exit /b 0)
echo Python 3 not found. Run Instalar.cmd first.
pause
