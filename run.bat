@echo off
title Telegram Cleaner Pro
echo ===================================================
echo     Memulai Telegram Cleaner Pro (Ultimate)
echo ===================================================
echo Memeriksa dependensi...
py -3.14 -m pip install -r requirements.txt
cls
echo Menjalankan aplikasi...
py -3.14 gui.py
pause
