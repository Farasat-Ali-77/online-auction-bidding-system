-- =====================================================================
-- 99_final_check.sql      Run as: AUCTION   (last step of setup)
-- Recompiles anything invalidated by DDL during setup, refreshes the
-- materialized view and lists any object that is still not VALID.
-- =====================================================================
SET DEFINE OFF
EXEC DBMS_UTILITY.COMPILE_SCHEMA(schema => USER, compile_all => FALSE)
EXEC DBMS_MVIEW.REFRESH('MV_AUCTION_STATS', 'C')
PROMPT Objects that are not VALID (expect: no rows selected):
SELECT object_name, object_type, status FROM user_objects WHERE status <> 'VALID';
EXIT
