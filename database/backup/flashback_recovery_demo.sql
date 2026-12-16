-- =====================================================================
-- flashback_recovery_demo.sql      Run as: AUCTION
-- RECOVERY from user errors without restoring a backup:
--   A. Flashback QUERY   - read data as it was before an accidental change
--   B. Flashback TABLE   - rewind a table to a past timestamp
--   C. Recycle bin       - FLASHBACK TABLE ... TO BEFORE DROP
-- Uses undo data (UNDO_RETENTION) and the recycle bin; works in XE.
-- =====================================================================
SET DEFINE OFF
SET LINESIZE 160
SET PAGESIZE 100
SET SERVEROUTPUT ON
COLUMN comments FORMAT A50
COLUMN original_name FORMAT A20
COLUMN object_name FORMAT A32

-- audit trail attributes the demo's changes to this name (see AUDIT_PKG.CURRENT_APP_USER)
EXEC DBMS_SESSION.SET_IDENTIFIER('dba:flashback_demo')
VARIABLE t_before VARCHAR2(30)
EXEC :t_before := TO_CHAR(SYSTIMESTAMP, 'YYYY-MM-DD HH24:MI:SS.FF')
EXEC DBMS_SESSION.SLEEP(2)

PROMPT ====================================================================
PROMPT  A + B.  Accidental DELETE of all reviews, then recovery
PROMPT ====================================================================
SELECT COUNT(*) AS reviews_before FROM reviews;

DELETE FROM reviews;
COMMIT;
PROMPT !!! All reviews deleted and COMMITTED
SELECT COUNT(*) AS reviews_now FROM reviews;

PROMPT
PROMPT A. Flashback QUERY - the rows are still visible "AS OF" the earlier time:
SELECT COUNT(*) AS reviews_as_of_before
  FROM reviews AS OF TIMESTAMP TO_TIMESTAMP(:t_before, 'YYYY-MM-DD HH24:MI:SS.FF');
SELECT review_id, rating, comments
  FROM reviews AS OF TIMESTAMP TO_TIMESTAMP(:t_before, 'YYYY-MM-DD HH24:MI:SS.FF')
 WHERE ROWNUM <= 5;

PROMPT
PROMPT B. Flashback TABLE - rewind REVIEWS (needs ROW MOVEMENT, enabled in 01_schema.sql):
BEGIN
  EXECUTE IMMEDIATE 'FLASHBACK TABLE reviews TO TIMESTAMP TO_TIMESTAMP(''' || :t_before ||
                    ''', ''YYYY-MM-DD HH24:MI:SS.FF'')';
END;
/
SELECT COUNT(*) AS reviews_after_flashback FROM reviews;

PROMPT
PROMPT ====================================================================
PROMPT  C.  Accidental DROP TABLE, then FLASHBACK ... TO BEFORE DROP
PROMPT ====================================================================
BEGIN EXECUTE IMMEDIATE 'DROP TABLE categories_backup PURGE'; EXCEPTION WHEN OTHERS THEN NULL; END;
/
CREATE TABLE categories_backup AS SELECT * FROM categories;
SELECT COUNT(*) AS rows_in_copy FROM categories_backup;

DROP TABLE categories_backup;
PROMPT !!! Table dropped. It is now in the recycle bin:
SELECT object_name, original_name, operation, droptime FROM user_recyclebin
 WHERE original_name = 'CATEGORIES_BACKUP';

FLASHBACK TABLE categories_backup TO BEFORE DROP;
SELECT COUNT(*) AS rows_after_undrop FROM categories_backup;

DROP TABLE categories_backup PURGE;
