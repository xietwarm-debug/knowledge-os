@echo off
chcp 65001 >nul
cd /d "%~dp0"
where py >nul 2>nul
if %errorlevel%==0 (
    start "" pyw -3 "%~dp0打开知识工作台.pyw"
    exit /b 0
)
where pythonw >nul 2>nul
if %errorlevel%==0 (
    start "" pythonw "%~dp0打开知识工作台.pyw"
    exit /b 0
)
python "%~dp0打开知识工作台.pyw"
