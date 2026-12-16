-- =====================================================================
-- 06_views_mview_jobs.sql      Run as: AUCTION
-- Views used by the web pages and reports, the materialized view for
-- auction statistics, and DBMS_SCHEDULER jobs.
-- =====================================================================
SET DEFINE OFF
SET ECHO ON
WHENEVER SQLERROR EXIT FAILURE

-- ---------------------------------------------------------------------
-- Auction listing (one row per auction with product, category, seller)
-- ---------------------------------------------------------------------
CREATE OR REPLACE VIEW v_auction_list AS
SELECT a.auction_id, a.auction_type, a.status, a.result,
       a.start_price, a.reserve_price, a.min_increment, a.current_price, a.bid_count,
       CASE WHEN a.bid_count = 0 THEN a.start_price ELSE a.current_price + a.min_increment END AS min_next_bid,
       a.start_time, a.end_time, a.closed_at,
       ROUND((a.end_time - SYSDATE) * 24 * 60) AS minutes_left,
       p.product_id, p.name AS product_name, p.description, p.item_condition, p.image_url,
       c.category_id, c.name AS category_name,
       s.user_id AS seller_id, s.full_name AS seller_name, s.city AS seller_city,
       a.winner_id, w.full_name AS winner_name
  FROM auctions a
  JOIN products   p ON p.product_id  = a.product_id
  JOIN categories c ON c.category_id = p.category_id
  JOIN users      s ON s.user_id     = p.seller_id
  LEFT JOIN users w ON w.user_id     = a.winner_id;

-- Only auctions that can be bid on right now
CREATE OR REPLACE VIEW v_active_auctions AS
SELECT * FROM v_auction_list
 WHERE status IN ('SCHEDULED', 'ACTIVE')
   AND start_time <= SYSDATE
   AND end_time   >  SYSDATE;

-- Bid history with bidder names
CREATE OR REPLACE VIEW v_bid_history AS
SELECT b.bid_id, b.auction_id, b.bidder_id, u.full_name AS bidder_name,
       b.bid_amount, b.bid_time,
       RANK() OVER (PARTITION BY b.auction_id ORDER BY b.bid_amount DESC, b.bid_time) AS bid_rank
  FROM bids b JOIN users u ON u.user_id = b.bidder_id;

-- Completed auctions report
CREATE OR REPLACE VIEW v_completed_auctions AS
SELECT a.auction_id, p.name AS product_name, c.name AS category_name,
       s.full_name AS seller_name, a.auction_type, a.result,
       a.start_price, a.reserve_price, a.current_price AS final_price, a.bid_count,
       w.full_name AS winner_name, a.end_time, a.closed_at,
       pay.status AS payment_status, d.status AS delivery_status
  FROM auctions a
  JOIN products   p ON p.product_id  = a.product_id
  JOIN categories c ON c.category_id = p.category_id
  JOIN users      s ON s.user_id     = p.seller_id
  LEFT JOIN users      w   ON w.user_id     = a.winner_id
  LEFT JOIN payments   pay ON pay.auction_id = a.auction_id
  LEFT JOIN deliveries d   ON d.payment_id  = pay.payment_id
 WHERE a.status = 'CLOSED';

-- Total bids per auction
CREATE OR REPLACE VIEW v_bids_per_auction AS
SELECT a.auction_id, p.name AS product_name, a.status,
       COUNT(b.bid_id)               AS total_bids,
       COUNT(DISTINCT b.bidder_id)   AS distinct_bidders,
       a.start_price,
       MAX(b.bid_amount)             AS highest_bid,
       ROUND(AVG(b.bid_amount), 2)   AS average_bid
  FROM auctions a
  JOIN products p ON p.product_id = a.product_id
  LEFT JOIN bids b ON b.auction_id = a.auction_id
 GROUP BY a.auction_id, p.name, a.status, a.start_price;

-- Seller activity summary
CREATE OR REPLACE VIEW v_seller_activity AS
SELECT u.user_id AS seller_id, u.full_name AS seller_name, u.city,
       (SELECT COUNT(*) FROM products p WHERE p.seller_id = u.user_id)                        AS products_listed,
       (SELECT COUNT(*) FROM auctions a JOIN products p ON p.product_id = a.product_id
         WHERE p.seller_id = u.user_id)                                                       AS auctions_created,
       (SELECT COUNT(*) FROM auctions a JOIN products p ON p.product_id = a.product_id
         WHERE p.seller_id = u.user_id AND a.result = 'SOLD')                                 AS items_sold,
       (SELECT NVL(SUM(pay.amount), 0) FROM payments pay WHERE pay.seller_id = u.user_id)     AS gross_sales,
       (SELECT NVL(SUM(pay.seller_payout), 0) FROM payments pay
         WHERE pay.seller_id = u.user_id AND pay.status = 'PAID')                             AS payout_received,
       (SELECT ROUND(AVG(r.rating), 1) FROM reviews r WHERE r.seller_id = u.user_id)          AS avg_rating,
       (SELECT COUNT(*) FROM reviews r WHERE r.seller_id = u.user_id)                         AS review_count
  FROM users u
 WHERE u.role = 'SELLER';

-- Category statistics (live; the MV below is the pre-computed version)
CREATE OR REPLACE VIEW v_category_stats AS
SELECT c.category_id, c.name AS category_name,
       COUNT(a.auction_id)                                          AS total_auctions,
       SUM(CASE WHEN a.status = 'ACTIVE'  THEN 1 ELSE 0 END)        AS active_auctions,
       SUM(CASE WHEN a.result = 'SOLD'    THEN 1 ELSE 0 END)        AS sold_auctions,
       NVL(SUM(a.bid_count), 0)                                     AS total_bids,
       NVL(SUM(CASE WHEN a.result = 'SOLD' THEN a.current_price END), 0) AS total_sales,
       ROUND(AVG(CASE WHEN a.result = 'SOLD' THEN a.current_price END), 2) AS avg_sale_price
  FROM categories c
  LEFT JOIN products p ON p.category_id = c.category_id
  LEFT JOIN auctions a ON a.product_id  = p.product_id
 GROUP BY c.category_id, c.name;

-- ---------------------------------------------------------------------
-- MATERIALIZED VIEW: auction statistics per category and month.
-- Stored result of an expensive aggregate query; refreshed on demand
-- (and by a scheduler job every 15 minutes).
-- ---------------------------------------------------------------------
CREATE MATERIALIZED VIEW mv_auction_stats
  BUILD IMMEDIATE
  REFRESH COMPLETE ON DEMAND
AS
SELECT c.name                                   AS category_name,
       TRUNC(a.end_time, 'MM')                  AS auction_month,
       COUNT(*)                                 AS total_auctions,
       SUM(CASE WHEN a.result = 'SOLD' THEN 1 ELSE 0 END)            AS sold,
       SUM(CASE WHEN a.result = 'RESERVE_NOT_MET' THEN 1 ELSE 0 END) AS reserve_not_met,
       SUM(CASE WHEN a.result = 'NO_BIDS' THEN 1 ELSE 0 END)         AS no_bids,
       SUM(a.bid_count)                         AS total_bids,
       SUM(CASE WHEN a.result = 'SOLD' THEN a.current_price ELSE 0 END) AS total_sales,
       ROUND(AVG(CASE WHEN a.result = 'SOLD' THEN a.current_price END), 2) AS avg_sale_price,
       MAX(CASE WHEN a.result = 'SOLD' THEN a.current_price END)     AS highest_sale
  FROM auctions a
  JOIN products   p ON p.product_id  = a.product_id
  JOIN categories c ON c.category_id = p.category_id
 WHERE a.status = 'CLOSED'
 GROUP BY c.name, TRUNC(a.end_time, 'MM');

-- Materialized view log on CATEGORIES: needed for FAST refresh of the
-- replicated copies at the remote sites (07_fragmentation_replication.sql)
CREATE MATERIALIZED VIEW LOG ON categories WITH PRIMARY KEY;

-- ---------------------------------------------------------------------
-- Scheduler jobs
-- ---------------------------------------------------------------------
BEGIN
  DBMS_SCHEDULER.CREATE_JOB(
    job_name        => 'JOB_CLOSE_EXPIRED_AUCTIONS',
    job_type        => 'STORED_PROCEDURE',
    job_action      => 'AUCTION_PKG.RUN_SCHEDULED_CLOSE',
    start_date      => SYSTIMESTAMP,
    repeat_interval => 'FREQ=MINUTELY;INTERVAL=1',
    enabled         => FALSE,   -- enabled by 08_post_load.sql after data loading
    comments        => 'Activates started auctions and closes ended ones (winner + payment)');

  DBMS_SCHEDULER.CREATE_JOB(
    job_name        => 'JOB_REFRESH_AUCTION_STATS',
    job_type        => 'PLSQL_BLOCK',
    job_action      => 'BEGIN DBMS_MVIEW.REFRESH(''MV_AUCTION_STATS'', ''C''); END;',
    start_date      => SYSTIMESTAMP,
    repeat_interval => 'FREQ=MINUTELY;INTERVAL=15',
    enabled         => FALSE,   -- enabled by 08_post_load.sql after data loading
    comments        => 'Complete refresh of the auction statistics materialized view');
END;
/

PROMPT === Views, materialized view and jobs created ===
SELECT view_name FROM user_views ORDER BY view_name;
SELECT mview_name, refresh_method, refresh_mode, last_refresh_date FROM user_mviews;
SELECT job_name, enabled, repeat_interval FROM user_scheduler_jobs;
