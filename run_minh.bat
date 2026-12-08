@echo off
cd /d "%~dp0LAN_Chat_Project"
"%~dp0.venv\Scripts\python.exe" main.py --name Minh --port 5002 --broadcast 127.255.255.255
pause
