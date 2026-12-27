@echo off
title Voice2Voice Studio - Dang len GitHub
chcp 65001 >nul
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0he_thong\cua_so\dang_github.ps1" %*
set MA=%errorlevel%
pause
exit /b %MA%
