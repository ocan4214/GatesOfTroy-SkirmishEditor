@echo off
cd /d "%~dp0"
echo Folder: %cd%
where python
python --version
python -c "import PIL, tkinter; print('Pillow', PIL.__version__, 'Tk', tkinter.TkVersion)"
echo Starting viewer...
python viewer.py
echo.
echo Viewer closed (exit code %errorlevel%).
pause
