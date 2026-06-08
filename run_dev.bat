@echo off
REM Delete Python __pycache__ and run Flask app (Windows)
if exist __pycache__ (
  rmdir /s /q __pycache__
)
python "%~dp0app.py"
