@echo off
cd /d "%~dp0"
start "" pythonw viewer.py || python viewer.py
