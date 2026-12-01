@echo off
rem Abre o ClaudePet sem instalar (se ja estiver rodando, so traz a janela de volta).
setlocal
cd /d "%~dp0"
where pythonw >nul 2>nul && (start "" pythonw "%~dp0claudepet.pyw" & exit /b 0)
for /d %%D in ("%LOCALAPPDATA%\Programs\Python\Python3*") do if exist "%%D\pythonw.exe" (start "" "%%D\pythonw.exe" "%~dp0claudepet.pyw" & exit /b 0)
echo Python 3 nao encontrado. Rode o Instalar.cmd primeiro.
pause
