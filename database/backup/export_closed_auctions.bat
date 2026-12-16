@echo off
REM  DATA EXTRACTION - Data Pump export of closed auctions only (see .par file)
cd /d "%~dp0"
set SYSPWD=%1
if "%SYSPWD%"=="" set SYSPWD=123
expdp system/%SYSPWD%@//localhost:1521/XEPDB1 parfile=export_closed_auctions.par
