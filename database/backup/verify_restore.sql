-- Compares row counts of the live schema and the restored copy
SET LINESIZE 120
-- recompile objects whose dependencies were imported after them
EXEC DBMS_UTILITY.COMPILE_SCHEMA('AUCTION_RESTORE', FALSE)
SET PAGESIZE 50
COLUMN table_name FORMAT A14
PROMPT
PROMPT === Row counts: AUCTION (live) vs AUCTION_RESTORE (restored from dump) ===
SELECT 'USERS'      AS table_name, (SELECT COUNT(*) FROM auction.users)      AS live_rows, (SELECT COUNT(*) FROM auction_restore.users)      AS restored_rows FROM dual UNION ALL
SELECT 'PRODUCTS',   (SELECT COUNT(*) FROM auction.products),   (SELECT COUNT(*) FROM auction_restore.products)   FROM dual UNION ALL
SELECT 'AUCTIONS',   (SELECT COUNT(*) FROM auction.auctions),   (SELECT COUNT(*) FROM auction_restore.auctions)   FROM dual UNION ALL
SELECT 'BIDS',       (SELECT COUNT(*) FROM auction.bids),       (SELECT COUNT(*) FROM auction_restore.bids)       FROM dual UNION ALL
SELECT 'PAYMENTS',   (SELECT COUNT(*) FROM auction.payments),   (SELECT COUNT(*) FROM auction_restore.payments)   FROM dual UNION ALL
SELECT 'DELIVERIES', (SELECT COUNT(*) FROM auction.deliveries), (SELECT COUNT(*) FROM auction_restore.deliveries) FROM dual UNION ALL
SELECT 'REVIEWS',    (SELECT COUNT(*) FROM auction.reviews),    (SELECT COUNT(*) FROM auction_restore.reviews)    FROM dual;

PROMPT === Restored objects by type ===
SELECT object_type, COUNT(*) AS objects, SUM(CASE WHEN status = 'VALID' THEN 1 ELSE 0 END) AS valid
  FROM dba_objects WHERE owner = 'AUCTION_RESTORE' GROUP BY object_type ORDER BY 1;
EXIT
