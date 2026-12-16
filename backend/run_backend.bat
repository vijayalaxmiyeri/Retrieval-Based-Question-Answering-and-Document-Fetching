@echo off
cd /d "%~dp0"
if not exist venv (
  echo Creating Python virtual environment...
  py -m venv venv 2>nul
  if errorlevel 1 python -m venv venv
)
call venv\Scripts\activate
if not exist .env copy .env.example .env
python -m pip install --upgrade pip
pip install -r requirements.txt
echo.
echo Starting DocuMind API at http://127.0.0.1:8000
echo API documentation: http://127.0.0.1:8000/docs
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
pause
