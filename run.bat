@echo off
cd /d "%~dp0"

:menu
cls
echo ===================================================================
echo   Image Processing Workflow
echo ===================================================================
echo   Folders:
echo     data\input\originals   - original product photos
echo     data\input\ai-edited   - AI-edited photos by product code
echo     data\output\ai-upload  - WebP under 100 KB to upload to AI
echo     data\output\processed  - renamed + color-matched photos
echo     data\output\site-ready - WebP under 100 KB for the website
echo.
echo   1. Prepare photos for AI  (WebP under 100 KB)
echo      originals -^> ai-upload
echo   2. Process AI-edited photos  (rename + product color)
echo      ai-edited -^> processed
echo   3. Prepare final website photos  (WebP under 100 KB)
echo      processed -^> site-ready
echo   4. Exit
echo ===================================================================
choice /c 1234 /n /m "Choose option: "

if errorlevel 4 goto end
if errorlevel 3 goto finalize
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

:finalize
python -m image_processor finalize
echo.
pause
goto menu

:end
