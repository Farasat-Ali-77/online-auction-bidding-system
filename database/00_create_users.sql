-- =====================================================================
-- 00_create_users.sql
-- Run as: SYSTEM @ XEPDB1   (sqlplus system/123@//localhost:1521/XEPDB1)
-- Purpose: create the project schema (AUCTION), three "site" schemas used
--          to demonstrate distributed fragmentation/allocation/replication,
--          and the Data Pump directory object used for backup/export.
-- Safe to re-run: existing project users are dropped first.
-- =====================================================================
SET DEFINE OFF
SET SERVEROUTPUT ON
WHENEVER SQLERROR CONTINUE

-- Remove unified audit policies that reference the old AUCTION objects
NOAUDIT POLICY auction_sensitive_pol;
NOAUDIT POLICY auction_ddl_pol BY auction;
DROP AUDIT POLICY auction_sensitive_pol;
DROP AUDIT POLICY auction_ddl_pol;

-- Stop scheduler jobs owned by AUCTION so the user can be dropped
BEGIN
  FOR j IN (SELECT owner, job_name FROM dba_scheduler_jobs WHERE owner = 'AUCTION') LOOP
    DBMS_SCHEDULER.DROP_JOB(j.owner || '.' || j.job_name, force => TRUE);
  END LOOP;
END;
/

-- Drop old copies of the project users (re-run support).
-- Open sessions (web app, SQL Developer, database-link sessions) are killed;
-- killing is asynchronous, so the DROP is retried for up to 60 seconds.
DECLARE
  e_connected EXCEPTION;
  PRAGMA EXCEPTION_INIT(e_connected, -1940);
BEGIN
  FOR u IN (SELECT username FROM dba_users
             WHERE username IN ('AUCTION','SITE_KHI','SITE_LHR','SITE_ISB','AUCTION_RESTORE')
             ORDER BY CASE username WHEN 'AUCTION' THEN 2 ELSE 1 END) LOOP
    FOR attempt IN 1 .. 30 LOOP
      FOR s IN (SELECT sid, serial# FROM v$session WHERE username = u.username) LOOP
        BEGIN
          EXECUTE IMMEDIATE 'ALTER SYSTEM KILL SESSION ''' || s.sid || ',' || s.serial# || ''' IMMEDIATE';
        EXCEPTION WHEN OTHERS THEN NULL;   -- session may already be gone
        END;
      END LOOP;
      BEGIN
        EXECUTE IMMEDIATE 'DROP USER ' || u.username || ' CASCADE';
        DBMS_OUTPUT.PUT_LINE('Dropped user ' || u.username);
        EXIT;
      EXCEPTION
        WHEN e_connected THEN
          IF attempt = 30 THEN RAISE; END IF;
          DBMS_SESSION.SLEEP(2);
      END;
    END LOOP;
  END LOOP;
END;
/

WHENEVER SQLERROR EXIT FAILURE

-- ---------------------------------------------------------------------
-- 1. Main application schema
-- ---------------------------------------------------------------------
CREATE USER auction IDENTIFIED BY auction123
  DEFAULT TABLESPACE users
  TEMPORARY TABLESPACE temp
  QUOTA UNLIMITED ON users;

GRANT CREATE SESSION, CREATE TABLE, CREATE VIEW, CREATE SEQUENCE,
      CREATE PROCEDURE, CREATE TRIGGER, CREATE TYPE, CREATE SYNONYM,
      CREATE MATERIALIZED VIEW, CREATE DATABASE LINK, CREATE JOB
  TO auction;

-- needed to show execution plans / partition pruning in demo scripts
GRANT SELECT_CATALOG_ROLE TO auction;

-- ---------------------------------------------------------------------
-- 2. Site schemas (simulated distributed sites: Karachi, Lahore, Islamabad)
-- ---------------------------------------------------------------------
CREATE USER site_khi IDENTIFIED BY site123 DEFAULT TABLESPACE users QUOTA UNLIMITED ON users;
CREATE USER site_lhr IDENTIFIED BY site123 DEFAULT TABLESPACE users QUOTA UNLIMITED ON users;
CREATE USER site_isb IDENTIFIED BY site123 DEFAULT TABLESPACE users QUOTA UNLIMITED ON users;

GRANT CREATE SESSION, CREATE TABLE, CREATE VIEW, CREATE MATERIALIZED VIEW,
      CREATE DATABASE LINK
  TO site_khi, site_lhr, site_isb;

-- ---------------------------------------------------------------------
-- 3. Data Pump directory (backup / export / import)
-- ---------------------------------------------------------------------
CREATE OR REPLACE DIRECTORY auction_dp_dir AS 'D:\DBA LAB PROJECT\database\backup\dumps';
GRANT READ, WRITE ON DIRECTORY auction_dp_dir TO auction;

PROMPT
PROMPT === Users AUCTION, SITE_KHI, SITE_LHR, SITE_ISB created ===
SELECT username, account_status, default_tablespace, created
  FROM dba_users
 WHERE username IN ('AUCTION','SITE_KHI','SITE_LHR','SITE_ISB')
 ORDER BY username;

EXIT
