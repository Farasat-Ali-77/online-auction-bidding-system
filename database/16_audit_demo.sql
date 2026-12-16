-- =====================================================================
-- 16_audit_demo.sql      Run as: SYSTEM @ XEPDB1
-- Course concept (13): DATABASE and APPLICATION AUDITING
--   * Application audit trail  : AUCTION.AUDIT_LOG (triggers + AUDIT_PKG)
--   * Database audit trail     : UNIFIED_AUDIT_TRAIL (policies from script 13)
-- =====================================================================
SET DEFINE OFF
SET LINESIZE 220
SET PAGESIZE 200
COLUMN table_name     FORMAT A11
COLUMN operation      FORMAT A14
COLUMN app_user       FORMAT A27
COLUMN audit_id       FORMAT 99999 HEADING ID
COLUMN at_time        FORMAT A14
COLUMN db_user        FORMAT A10
COLUMN details        FORMAT A41
COLUMN entity_name    FORMAT A12
COLUMN dbusername     FORMAT A8
COLUMN action_name    FORMAT A12
COLUMN object_schema  FORMAT A8
COLUMN object_name    FORMAT A17
COLUMN policy         FORMAT A21
COLUMN client_program FORMAT A12 TRUNCATED
COLUMN sql_text       FORMAT A24
COLUMN event_time     FORMAT A19

PROMPT ====================================================================
PROMPT  A. APPLICATION AUDIT (AUCTION.AUDIT_LOG)
PROMPT ====================================================================
PROMPT Events by table and operation:
SELECT table_name, operation, COUNT(*) AS events
  FROM auction.audit_log
 GROUP BY table_name, operation
 ORDER BY table_name, operation;

PROMPT
PROMPT Latest 20 events (app_user = user logged in on the WEBSITE):
SELECT audit_id, TO_CHAR(action_time, 'MM-DD HH24:MI:SS') AS at_time,
       table_name, operation, app_user, details
  FROM auction.audit_log
 ORDER BY audit_id DESC
 FETCH FIRST 20 ROWS ONLY;

PROMPT
PROMPT Security view - rejected bids, failed logins and blocked changes:
SELECT TO_CHAR(action_time, 'YYYY-MM-DD HH24:MI:SS') AS event_time, operation, app_user, details
  FROM auction.audit_log
 WHERE operation IN ('REJECTED_BID', 'LOGIN_FAILED', 'BLOCKED_CHANGE', 'ADMIN_BLOCKED', 'CLOSE_FAILED')
 ORDER BY audit_id DESC
 FETCH FIRST 15 ROWS ONLY;

PROMPT
PROMPT ====================================================================
PROMPT  B. DATABASE AUDIT (Oracle Unified Auditing)
PROMPT ====================================================================
PROMPT Generating audited actions as a DBA: change a payment then roll back.
PROMPT (Unified auditing records the attempt even though the change is undone.)
UPDATE auction.payments SET platform_fee = platform_fee WHERE ROWNUM = 1;
ROLLBACK;

SELECT policy_name AS policy, enabled_option, entity_name
  FROM audit_unified_enabled_policies WHERE policy_name LIKE 'AUCTION%';

PROMPT
PROMPT Audit records for AUCTION objects:
SELECT TO_CHAR(event_timestamp, 'MM-DD HH24:MI:SS') AS at_time,
       dbusername, action_name, object_name,
       unified_audit_policies AS policy,
       SUBSTR(client_program_name, INSTR(client_program_name, '\', -1) + 1) AS client_program,
       SUBSTR(sql_text, 1, 24) AS sql_text
  FROM unified_audit_trail
 WHERE unified_audit_policies LIKE '%AUCTION%'
 ORDER BY event_timestamp DESC
 FETCH FIRST 20 ROWS ONLY;

PROMPT
PROMPT Failed logons recorded by the built-in ORA_LOGON_FAILURES policy:
SELECT TO_CHAR(event_timestamp, 'YYYY-MM-DD HH24:MI:SS') AS event_time, dbusername,
       action_name, return_code
  FROM unified_audit_trail
 WHERE action_name = 'LOGON' AND return_code <> 0
 ORDER BY event_timestamp DESC
 FETCH FIRST 5 ROWS ONLY;
