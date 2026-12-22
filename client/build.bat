@echo off
python -m pip install -r requirements.txt
python -m PyInstaller --onefile --noconsole Vrode-V2.py
pause
