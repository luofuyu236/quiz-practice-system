@echo off
REM Build the standalone Windows exe (no Python required on the target machine).
REM
REM   build.cmd
REM
REM Output: dist\QuizPracticeSystem.exe  (single file, no console window)
REM Prereq: python -m pip install pyinstaller
REM         PyInstaller is a BUILD-TIME tool only; the program itself still
REM         imports nothing but the Python standard library.
REM
REM Why .cmd exists alongside build.ps1: on some Windows machines the PowerShell
REM execution policy refuses to run any local .ps1 file. A batch file is not
REM subject to that policy, so this is the path that always works.
REM
REM NOTE: ASCII-only on purpose -- cmd.exe codepage would mangle non-ASCII text.

setlocal
cd /d "%~dp0"
set NAME=QuizPracticeSystem

echo ==^> Clean old exe only (KEEP dist\wrong_book.json: it is real user practice data)
if exist build rmdir /s /q build
if exist "dist\%NAME%.exe" del /q "dist\%NAME%.exe"

echo.
echo ==^> Regression: unit tests
python -m unittest discover -s tests -v
if errorlevel 1 goto fail

echo.
echo ==^> Regression: selftest
python main.py --selftest
if errorlevel 1 goto fail

echo.
echo ==^> Building exe
python -m PyInstaller --noconfirm --clean --onefile --windowed --name %NAME% --distpath dist --workpath build --specpath . main.py
if errorlevel 1 goto fail

if not exist "dist\%NAME%.exe" goto fail

echo.
echo ==^> Build complete
for %%F in ("dist\%NAME%.exe") do echo     %%~fF  (%%~zF bytes)
echo     Distribute: copy this single exe to any Windows PC. No Python needed.
exit /b 0

:fail
echo.
echo ==^> BUILD FAILED
exit /b 1
