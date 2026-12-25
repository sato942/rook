@echo off
rem SPDX-License-Identifier: AGPL-3.0-only
title Rook
if not exist "%~dp0.venv\Scripts\python.exe" (
    echo Rook needs a one-time setup. Follow the Windows steps in README.md.
    pause
    exit /b 1
)
"%~dp0.venv\Scripts\python.exe" "%~dp0app.py" --open
if errorlevel 1 pause
