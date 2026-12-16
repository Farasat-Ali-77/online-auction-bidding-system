@echo off
REM ====================================================================
REM  BACKUP (logical) - Data Pump EXPORT of the whole AUCTION schema
REM  Output: database\backup\dumps\auction_schema.dmp  (+ .log)
REM  Directory object AUCTION_DP_DIR is created in 00_create_users.sql
REM ====================================================================
set SYSPWD=%1
if "%SYSPWD%"=="" set SYSPWD=123
expdp system/%SYSPWD%@//localhost:1521/XEPDB1 ^
  schemas=AUCTION ^
  directory=AUCTION_DP_DIR ^
  dumpfile=auction_schema.dmp ^
  logfile=auction_schema_export.log ^
  reuse_dumpfiles=YES
