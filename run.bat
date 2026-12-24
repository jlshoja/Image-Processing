@echo off
cd /d "%~dp0"

:menu
cls
echo ===============================================================
echo   Image Processing
echo ===============================================================
echo   Input folders:
echo     data\input\originals   - original photos (for option 1)
echo     data\input\photoroom   - Photoroom photos by product code (for option 2)
echo.
echo   1. Convert original photos to WebP under 100 KB
echo      -^> data\output\converted  (keeps names and folders)
echo   2. Name Photoroom photos by product color
echo      -^> data\output\processed  (by product code)
echo   3. Exit
echo ===============================================================
choice /c 123 /n /m "Choose option: "

if errorlevel 3 goto end
if errorlevel 2 goto process
if errorlevel 1 goto convert

:convert
python -m image_processor convert
echo.
pause
goto menu

:process
python -m image_processor process
echo.
pause
goto menu

:end
