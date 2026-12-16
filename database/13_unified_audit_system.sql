-- =====================================================================
-- 13_unified_audit_system.sql      Run as: SYSTEM @ XEPDB1
-- DATABASE auditing with Oracle Unified Auditing (in addition to the
-- application audit trail in AUCTION.AUDIT_LOG).
--
--   AUCTION_SENSITIVE_POL : records every DELETE / UPDATE on sensitive
--                           tables, whoever runs it (even a DBA in SQL Developer)
--   AUCTION_DDL_POL       : records structural changes made by AUCTION
-- Results are read from UNIFIED_AUDIT_TRAIL (see 16_audit_demo.sql).
-- =====================================================================
SET DEFINE OFF
SET ECHO ON
SET LINESIZE 200
WHENEVER SQLERROR CONTINUE

-- re-run support
NOAUDIT POLICY auction_sensitive_pol;
NOAUDIT POLICY auction_ddl_pol;
DROP AUDIT POLICY auction_sensitive_pol;
DROP AUDIT POLICY auction_ddl_pol;

WHENEVER SQLERROR EXIT FAILURE

CREATE AUDIT POLICY auction_sensitive_pol
  ACTIONS DELETE ON auction.users,
          UPDATE ON auction.users,
          DELETE ON auction.bids,
          UPDATE ON auction.bids,
          DELETE ON auction.payments,
          UPDATE ON auction.payments,
          DELETE ON auction.audit_log,
          UPDATE ON auction.audit_log;

CREATE AUDIT POLICY auction_ddl_pol
  ACTIONS CREATE TABLE, ALTER TABLE, DROP TABLE, TRUNCATE TABLE,
          CREATE PROCEDURE, DROP PROCEDURE, CREATE TRIGGER, DROP TRIGGER;

AUDIT POLICY auction_sensitive_pol;
AUDIT POLICY auction_ddl_pol BY auction;

PROMPT === Enabled unified audit policies ===
COLUMN policy_name FORMAT A28
COLUMN entity_name FORMAT A15
SELECT policy_name, enabled_option, entity_name, success, failure
  FROM audit_unified_enabled_policies
 WHERE policy_name LIKE 'AUCTION%';

EXIT
