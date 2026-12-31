@echo off
cd /d "%~dp0"
if not exist .env (
 copy .env.example .env
 echo Enter your Perplexity and OpenAI API keys after the equals signs. Save and close Notepad.
 start /wait notepad.exe .env
)
where py >nul 2>nul
if errorlevel 1 (
 python -c "import openpyxl, phonenumbers, pptx, fpdf, pypdfium2" >nul 2>nul || python -m pip install -r requirements.txt
 python app.py
) else (
 py -3 -c "import openpyxl, phonenumbers, pptx, fpdf, pypdfium2" >nul 2>nul || py -3 -m pip install -r requirements.txt
 py -3 app.py
)
pause
