-- =====================================================================
-- 17_schema_overview.sql      Run as: AUCTION
-- Data-dictionary overview of everything the project created.
-- =====================================================================
SET DEFINE OFF
SET LINESIZE 200
SET PAGESIZE 200
COLUMN object_type     FORMAT A20
COLUMN table_name      FORMAT A16
COLUMN constraint_name FORMAT A26
COLUMN ctype           FORMAT A12
COLUMN search_condition_vc FORMAT A70
COLUMN object_name     FORMAT A26
COLUMN procedure_name  FORMAT A26
COLUMN index_name      FORMAT A24
COLUMN columns         FORMAT A34
COLUMN references_table FORMAT A16
COLUMN index_type      FORMAT A21
COLUMN trigger_name    FORMAT A22
COLUMN trigger_type    FORMAT A16
COLUMN triggering_event FORMAT A26
COLUMN status          FORMAT A8

PROMPT === Objects owned by AUCTION ===
SELECT object_type, COUNT(*) AS objects,
       SUM(CASE WHEN status = 'VALID' THEN 1 ELSE 0 END) AS valid
  FROM user_objects
 WHERE object_name NOT LIKE 'SYS_%' AND object_name NOT LIKE 'BIN$%'
 GROUP BY object_type ORDER BY object_type;

PROMPT === Tables and row counts ===
SELECT table_name, partitioned, num_rows, row_movement
  FROM user_tables WHERE table_name NOT LIKE 'MLOG$%' ORDER BY table_name;

PROMPT === Constraints per table (P=primary key, R=foreign key, U=unique, C=check/not null) ===
SELECT table_name,
       SUM(CASE WHEN constraint_type = 'P' THEN 1 ELSE 0 END) AS pk,
       SUM(CASE WHEN constraint_type = 'R' THEN 1 ELSE 0 END) AS fk,
       SUM(CASE WHEN constraint_type = 'U' THEN 1 ELSE 0 END) AS uq,
       SUM(CASE WHEN constraint_type = 'C' AND constraint_name NOT LIKE 'SYS_%' THEN 1 ELSE 0 END) AS named_checks
  FROM user_constraints
 WHERE table_name IN ('USERS','CATEGORIES','PRODUCTS','AUCTIONS','BIDS','WATCHLIST',
                      'PAYMENTS','DELIVERIES','REVIEWS','AUDIT_LOG')
 GROUP BY table_name ORDER BY table_name;

PROMPT === Business rules enforced by CHECK constraints ===
SELECT table_name, constraint_name, search_condition_vc
  FROM user_constraints
 WHERE constraint_type = 'C' AND constraint_name LIKE 'CK_%'
 ORDER BY table_name, constraint_name;

PROMPT === Foreign keys (relationships) ===
SELECT c.table_name, c.constraint_name, p.table_name AS references_table
  FROM user_constraints c JOIN user_constraints p ON p.constraint_name = c.r_constraint_name
 WHERE c.constraint_type = 'R' ORDER BY c.table_name;

PROMPT === Indexes ===
SELECT i.table_name, i.index_name, i.index_type, i.uniqueness,
       (SELECT LISTAGG(column_name, ', ') WITHIN GROUP (ORDER BY column_position)
          FROM user_ind_columns c WHERE c.index_name = i.index_name) AS columns,
       i.partitioned
  FROM user_indexes i
 WHERE i.table_name IN ('USERS','PRODUCTS','AUCTIONS','BIDS','WATCHLIST','PAYMENTS','REVIEWS','AUDIT_LOG')
   AND i.index_name NOT LIKE 'SYS_%'
 ORDER BY i.table_name, i.index_name;

PROMPT === PL/SQL package procedures and functions ===
SELECT object_name, procedure_name FROM user_procedures
 WHERE object_type = 'PACKAGE' AND procedure_name IS NOT NULL
 ORDER BY object_name, subprogram_id;

PROMPT === Triggers ===
SELECT trigger_name, table_name, trigger_type, triggering_event, status
  FROM user_triggers ORDER BY table_name, trigger_name;
