@echo off
title Voice2Voice Studio
chcp 65001 >nul
if not exist "%~dp0he_thong\chinh.ps1" (
echo Ban chua giai nen. Hay bam chuot phai vao file zip, chon Extract All, chon o D.
pause
exit /b
)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0he_thong\chinh.ps1" -Viec tat_ca
if errorlevel 1 pause
