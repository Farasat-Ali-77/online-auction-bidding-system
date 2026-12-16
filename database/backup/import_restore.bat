@echo off
REM ====================================================================
REM  RECOVERY (logical) - Data Pump IMPORT of the schema backup into a
REM  NEW schema AUCTION_RESTORE, then compare row counts with the original.
REM  This proves the backup is usable without touching the live schema.
REM  To restore over the real schema instead use:
REM     impdp ... schemas=AUCTION table_exists_action=REPLACE
REM ====================================================================
cd /d "%~dp0"
set SYSPWD=%1
if "%SYSPWD%"=="" set SYSPWD=123
set DB=//localhost:1521/XEPDB1

echo Dropping old AUCTION_RESTORE (if any)...
sqlplus -s system/%SYSPWD%@%DB% @drop_restore_user.sql

impdp system/%SYSPWD%@%DB% parfile=import_restore.par

sqlplus -s system/%SYSPWD%@%DB% @verify_restore.sql
