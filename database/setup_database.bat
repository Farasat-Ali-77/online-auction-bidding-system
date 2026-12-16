@echo off
REM ====================================================================
REM  ONLINE AUCTION AND BIDDING SYSTEM - full database setup
REM  Builds everything from scratch in XEPDB1 (safe to re-run).
REM  Usage:  setup_database.bat            (uses SYSTEM password 123)
REM          setup_database.bat mypassword
REM ====================================================================
setlocal
cd /d "%~dp0"
set SYSPWD=%1
if "%SYSPWD%"=="" set SYSPWD=123
set DB=//localhost:1521/XEPDB1
set APP=auction/auction123@%DB%
if not exist logs mkdir logs
if not exist backup\dumps mkdir backup\dumps
if not exist exports mkdir exports

echo [1/6] Creating users (SYSTEM)...
sqlplus -s system/%SYSPWD%@%DB% @00_create_users.sql > logs\00_create_users.log || goto :fail

echo [2/6] Creating schema, packages, object types, views...
for %%F in (01_schema 02_audit_triggers 03_object_types 04_auction_pkg 05_app_pkg 06_views_mview_jobs 07_load_prepare) do (
  echo        %%F
  echo EXIT | sqlplus -s %APP% @%%F.sql > logs\%%F.log || goto :fail
)

echo [3/6] Generating sample CSV data...
python data\generate_sample_data.py || goto :fail

echo [4/6] Loading CSV files with SQL*Loader...
for %%T in (users products auctions bids) do (
  echo        %%T
  sqlldr %APP% control=loader\%%T.ctl data=data\%%T.csv log=logs\load_%%T.log bad=logs\load_%%T.bad silent=header,feedback || goto :fail
)

echo [5/6] Closing past auctions, simulating activity, statistics, jobs...
sqlplus -s %APP% @08_post_load.sql > logs\08_post_load.log || goto :fail

echo [6/6] Fragmentation, replication and unified auditing...
sqlplus -s %APP% @11_fragmentation_replication.sql > logs\11_fragmentation_replication.log || goto :fail
sqlplus -s system/%SYSPWD%@%DB% @13_unified_audit_system.sql > logs\13_unified_audit_system.log || goto :fail
sqlplus -s %APP% @99_final_check.sql > logs\99_final_check.log || goto :fail
type logs\99_final_check.log

echo.
echo  Database ready.  Logs are in database\logs
type logs\08_post_load.log | findstr /R "USERS PRODUCTS AUCTIONS BIDS PAYMENTS REVIEWS"
exit /b 0

:fail
echo.
echo  *** Setup FAILED - check the newest file in database\logs ***
exit /b 1
