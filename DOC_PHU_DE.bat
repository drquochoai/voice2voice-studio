@echo off
rem Keo tha file phu de hoac thu muc len file nay, hoac goi bang lenh (go DOC_PHU_DE.bat de xem cach dung)
chcp 65001 >nul
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0he_thong\cua_so\doc_phu_de.ps1" %*
exit /b %errorlevel%
