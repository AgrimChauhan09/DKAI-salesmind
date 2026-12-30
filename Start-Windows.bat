@echo off
cd /d "%~dp0"
if not exist .env (
 copy .env.example .env
 echo Enter your Perplexity API key after the equals sign. Save and close Notepad.
 start /wait notepad.exe .env
)
where py >nul 2>nul
if errorlevel 1 (
 python app.py
) else (
 py -3 app.py
)
pause
