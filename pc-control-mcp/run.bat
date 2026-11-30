@echo off
cd /d "%~dp0"
call .venv\Scripts\activate.bat
python mcp_pipe.py pc_control.py
pause
