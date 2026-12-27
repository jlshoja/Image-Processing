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
echo     data\output\site-ready - final standardized WebP for the website
echo.
echo   1. Prepare photos for AI  (WebP under 100 KB)
echo      originals -^> ai-upload
echo   2. Process AI-edited photos  (Persian labels + color + final WebP)
echo      ai-edited -^> site-ready
echo   3. Exit
echo ===================================================================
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
