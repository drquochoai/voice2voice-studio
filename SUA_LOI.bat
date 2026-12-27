@echo off
title Voice2Voice Studio - Sua loi
chcp 65001 >nul
if not exist "%~dp0he_thong\cua_so\sua_loi.ps1" (
echo Ban chua giai nen. Hay bam chuot phai vao file zip, chon Extract All, chon o D.
pause
exit /b
)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0he_thong\cua_so\sua_loi.ps1"
pause
