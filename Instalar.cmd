@echo off
rem Abre o assistente de instalacao do ClaudePet (precisa de Python 3 com tkinter).
where pythonw >nul 2>nul
if errorlevel 1 (
  echo Python 3 nao encontrado. Instale em https://www.python.org/downloads/ e marque "Add python.exe to PATH".
  pause
  exit /b 1
)
start "" pythonw "%~dp0setup.pyw"
