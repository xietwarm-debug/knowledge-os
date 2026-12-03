@echo off
chcp 65001 >nul
cd /d "%~dp0"
where py >nul 2>nul
if %errorlevel%==0 (
    start "" pyw -3 "%~dp0初始化个人知识库.pyw"
    exit /b 0
)
where pythonw >nul 2>nul
if %errorlevel%==0 (
    start "" pythonw "%~dp0初始化个人知识库.pyw"
    exit /b 0
)
python "%~dp0初始化个人知识库.pyw"
