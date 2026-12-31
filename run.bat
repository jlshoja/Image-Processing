@echo off
setlocal EnableDelayedExpansion
cd /d "%~dp0"

rem Image Processing launcher.
rem Main menu: 1 = convert (profile does not apply), 2 = process
rem (profile menu next), 3 = exit. Extra arguments given to run.bat
rem (for example: run.bat --reprocess) are forwarded to the Python
rem command; do not pass --profile here, choose it in the menu instead.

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
echo   2. Process AI-edited photos  (choose profile next)
echo      ai-edited -^> site-ready
echo   3. Exit
echo ===================================================================
choice /c 123 /n /m "Choose option: "

if errorlevel 3 goto end
if errorlevel 2 goto profile_menu
if errorlevel 1 goto convert
goto menu

:convert
python -m image_processor convert %*
echo.
pause
goto menu

:profile_menu
cls
echo ===================================================================
echo   Choose profile for process
echo ===================================================================
echo   1. Default / legacy Luxbaz
echo      (no --profile flag; CLI default is luxbaz_handbag)
echo   2. luxbaz_handbag
echo   3. example_shoes
echo   4. example_accessories
echo   5. Custom profile name  (profiles\^<name^>.json must exist)
echo   6. Back to main menu
echo ===================================================================
choice /c 123456 /n /m "Choose profile: "

if errorlevel 6 goto menu
if errorlevel 5 goto custom_profile
if errorlevel 4 goto profile_accessories
if errorlevel 3 goto profile_shoes
if errorlevel 2 goto profile_handbag
if errorlevel 1 goto profile_default
goto profile_menu

:profile_default
set "PROFILE="
set "PROFILE_LABEL=default / legacy Luxbaz (no --profile flag; CLI default luxbaz_handbag)"
set "PROFILE_ARG="
goto confirm_process

:profile_handbag
set "PROFILE=luxbaz_handbag"
set "PROFILE_LABEL=luxbaz_handbag"
set "PROFILE_ARG=--profile luxbaz_handbag"
goto confirm_process

:profile_shoes
set "PROFILE=example_shoes"
set "PROFILE_LABEL=example_shoes"
set "PROFILE_ARG=--profile example_shoes"
goto confirm_process

:profile_accessories
set "PROFILE=example_accessories"
set "PROFILE_LABEL=example_accessories"
set "PROFILE_ARG=--profile example_accessories"
goto confirm_process

:custom_profile
echo.
set "PROFILE="
set /p "PROFILE=Enter custom profile name [A-Za-z0-9_-]: "
if "!PROFILE!"=="" goto custom_invalid
echo(!PROFILE!| findstr /r /x "[A-Za-z0-9_-]*" >nul
if errorlevel 1 goto custom_invalid
if not exist "profiles\!PROFILE!.json" goto custom_missing
set "PROFILE_LABEL=!PROFILE! (custom)"
set "PROFILE_ARG=--profile !PROFILE!"
goto confirm_process

:custom_invalid
echo Invalid profile name. Use only letters, digits, underscore and hyphen.
echo Nothing was processed.
pause
goto profile_menu

:custom_missing
echo Profile file not found: profiles\!PROFILE!.json
echo Nothing was processed. Add the profile file first, or choose another profile.
pause
goto profile_menu

:confirm_process
echo.
echo Selected profile: !PROFILE_LABEL!
echo Command: python -m image_processor process !PROFILE_ARG!
if not "%~1"=="" echo Extra arguments from the command line will also be forwarded.
echo This writes files under data\output\site-ready and data\reports.
choice /c YN /n /m "Run this command? [Y/N] "
if errorlevel 2 goto profile_menu
python -m image_processor process !PROFILE_ARG! %*
echo.
pause
goto menu

:end
endlocal
