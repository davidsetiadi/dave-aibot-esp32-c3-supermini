@echo off
cd /d "%~dp0"
echo Membuat virtual environment...
python -m venv .venv
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r requirements.txt
echo.
echo Instalasi selesai. Jalankan run.bat
pause
