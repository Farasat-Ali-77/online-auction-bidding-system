-- =====================================================================
-- 12_partitioning_mview_demo.sql      Run as: AUCTION
-- Course concept (7): PARTITIONING and MATERIALIZED VIEWS
--   * BIDS is RANGE partitioned on BID_TIME with INTERVAL = 1 month.
--     Oracle creates a new partition automatically for every new month.
--   * Partition pruning: a query on one month reads only that partition.
--   * MV_AUCTION_STATS: pre-computed category/month statistics,
--     refreshed COMPLETE ON DEMAND (and by a scheduler job).
-- =====================================================================
SET DEFINE OFF
SET LINESIZE 200
SET PAGESIZE 200
COLUMN partition_name FORMAT A22
COLUMN high_value     FORMAT A31 TRUNCATED
COLUMN table_name     FORMAT A10
COLUMN interval       FORMAT A26
COLUMN mview_name     FORMAT A18
COLUMN staleness      FORMAT A10
COLUMN source         FORMAT A18
COLUMN reserve_not_met HEADING RES_NOT_MET
COLUMN job_name       FORMAT A27
COLUMN state          FORMAT A10
COLUMN repeat_interval FORMAT A30
COLUMN category_name  FORMAT A22
COLUMN plan_table_output FORMAT A110
COLUMN index_name FORMAT A24
COLUMN locality FORMAT A8

PROMPT ====================================================================
PROMPT  A. Partitions of BIDS (created automatically by INTERVAL partitioning)
PROMPT ====================================================================
SELECT table_name, partitioning_type, partition_count, interval
  FROM user_part_tables WHERE table_name = 'BIDS';

EXEC DBMS_STATS.GATHER_TABLE_STATS(USER, 'BIDS');

SELECT partition_position AS pos, partition_name, num_rows, high_value
  FROM user_tab_partitions
 WHERE table_name = 'BIDS'
 ORDER BY partition_position;

PROMPT
PROMPT Rows per partition counted directly (PARTITION FOR syntax):
SELECT TO_CHAR(TRUNC(bid_time, 'MM'), 'YYYY-MM') AS month, COUNT(*) AS bids
  FROM bids GROUP BY TRUNC(bid_time, 'MM') ORDER BY 1;

SELECT COUNT(*) AS bids_in_november_2026
  FROM bids PARTITION FOR (DATE '2026-11-15');

PROMPT
PROMPT ====================================================================
PROMPT  B. Partition PRUNING - only one partition is scanned
PROMPT ====================================================================
EXPLAIN PLAN FOR
  SELECT COUNT(*), MAX(bid_amount) FROM bids
   WHERE bid_time >= DATE '2026-11-01' AND bid_time < DATE '2026-12-01';
SELECT plan_table_output FROM TABLE(DBMS_XPLAN.DISPLAY(NULL, NULL, 'BASIC +PARTITION'));

PROMPT Without a date filter all partitions are scanned (PARTITION RANGE ALL):
EXPLAIN PLAN FOR SELECT COUNT(*) FROM bids WHERE bid_amount > 100000;
SELECT plan_table_output FROM TABLE(DBMS_XPLAN.DISPLAY(NULL, NULL, 'BASIC +PARTITION'));

PROMPT
PROMPT Local (partitioned) indexes on BIDS:
SELECT index_name, locality, partitioning_type FROM user_part_indexes WHERE table_name = 'BIDS';

PROMPT
PROMPT ====================================================================
PROMPT  C. A new month creates a new partition automatically
PROMPT ====================================================================
SELECT COUNT(*) AS partitions_before FROM user_tab_partitions WHERE table_name = 'BIDS';
PROMPT (inserting a test bid dated 3 months ahead, then rolling it back)
ALTER TABLE bids DISABLE ALL TRIGGERS;
INSERT INTO bids (auction_id, bidder_id, bid_amount, bid_time)
VALUES ((SELECT MIN(auction_id) FROM auctions), 12, 1, ADD_MONTHS(SYSDATE, 3));
SELECT COUNT(*) AS partitions_after_insert FROM user_tab_partitions WHERE table_name = 'BIDS';
ROLLBACK;
ALTER TABLE bids ENABLE ALL TRIGGERS;
PROMPT (the partition itself stays - partition creation is DDL and is not rolled back)
PROMPT Partition maintenance: drop the empty future partition again
BEGIN
  EXECUTE IMMEDIATE 'ALTER TABLE bids DROP PARTITION FOR (DATE ''' ||
                    TO_CHAR(ADD_MONTHS(SYSDATE, 3), 'YYYY-MM-DD') || ''') UPDATE GLOBAL INDEXES';
END;
/
SELECT COUNT(*) AS partitions_after_drop FROM user_tab_partitions WHERE table_name = 'BIDS';

PROMPT
PROMPT ====================================================================
PROMPT  D. MATERIALIZED VIEW  MV_AUCTION_STATS
PROMPT ====================================================================
SELECT mview_name, refresh_mode, refresh_method, build_mode, staleness,
       TO_CHAR(last_refresh_date, 'YYYY-MM-DD HH24:MI:SS') AS last_refresh
  FROM user_mviews;

SELECT category_name, TO_CHAR(auction_month, 'YYYY-MM') AS month, total_auctions, sold,
       reserve_not_met, no_bids, total_bids, total_sales, avg_sale_price
  FROM mv_auction_stats
 ORDER BY auction_month, category_name;

PROMPT
PROMPT Same totals: MV (pre-computed) vs. live aggregate query
SELECT 'MATERIALIZED VIEW' AS source, SUM(total_auctions) auctions, SUM(total_sales) sales FROM mv_auction_stats
UNION ALL
SELECT 'LIVE QUERY', COUNT(*), SUM(CASE WHEN result = 'SOLD' THEN current_price ELSE 0 END)
  FROM auctions WHERE status = 'CLOSED';

PROMPT
PROMPT Manual refresh and the scheduler job that refreshes it every 15 minutes:
EXEC DBMS_MVIEW.REFRESH('MV_AUCTION_STATS', 'C');
SELECT mview_name, staleness, TO_CHAR(last_refresh_date, 'YYYY-MM-DD HH24:MI:SS') AS last_refresh FROM user_mviews;
SELECT job_name, enabled, state, repeat_interval,
       TO_CHAR(last_start_date, 'YYYY-MM-DD HH24:MI') AS last_run
  FROM user_scheduler_jobs;
