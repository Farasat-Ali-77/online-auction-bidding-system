-- =====================================================================
-- 09_reports_queries.sql      Run as: AUCTION
-- Course concepts:
--   (1) SET OPERATORS  : UNION, UNION ALL, INTERSECT, MINUS
--   (1) SUBQUERIES     : nested (single-row, multi-row, IN, ANY/ALL),
--                        correlated (EXISTS / NOT EXISTS, per-row comparison)
--   (5) SQL FOR SUMMARIZED DATA : GROUP BY, HAVING, ROLLUP, CUBE,
--                        GROUPING SETS, GROUPING(), analytic functions
-- =====================================================================
SET DEFINE OFF
SET LINESIZE 220
SET PAGESIZE 200
SET FEEDBACK ON
COLUMN full_name     FORMAT A22
COLUMN product_name  FORMAT A36
COLUMN category_name FORMAT A22
COLUMN seller_name   FORMAT A18
COLUMN bidder_name   FORMAT A18
COLUMN city          FORMAT A10
COLUMN source        FORMAT A16

PROMPT ====================================================================
PROMPT  1. SET OPERATORS
PROMPT ====================================================================

PROMPT
PROMPT 1a. UNION - every buyer who has shown interest (bid OR watchlisted)
SELECT u.user_id, u.full_name, 'BIDDER' AS source FROM users u
 WHERE u.user_id IN (SELECT bidder_id FROM bids)
UNION
SELECT u.user_id, u.full_name, 'WATCHER' AS source FROM users u
 WHERE u.user_id IN (SELECT user_id FROM watchlist)
ORDER BY 1, 3;

PROMPT
PROMPT 1b. INTERSECT - buyers who BOTH placed bids AND use the watchlist
SELECT bidder_id AS user_id FROM bids
INTERSECT
SELECT user_id FROM watchlist
ORDER BY 1;

PROMPT
PROMPT 1c. MINUS - registered buyers who have NEVER placed a bid
SELECT user_id, full_name FROM users WHERE role = 'BUYER'
MINUS
SELECT u.user_id, u.full_name FROM users u JOIN bids b ON b.bidder_id = u.user_id;

PROMPT
PROMPT 1d. MINUS - products that were never put up for auction
SELECT product_id, name AS product_name FROM products
MINUS
SELECT p.product_id, p.name FROM products p JOIN auctions a ON a.product_id = p.product_id
ORDER BY 1;

PROMPT
PROMPT 1e. UNION ALL - one activity timeline (bids + payments) for buyer 12
SELECT 'BID' AS activity, auction_id, bid_amount AS amount, bid_time AS activity_time
  FROM bids WHERE bidder_id = 12
UNION ALL
SELECT 'PAYMENT ' || status, auction_id, amount, NVL(paid_at, created_at)
  FROM payments WHERE buyer_id = 12
ORDER BY activity_time;

PROMPT ====================================================================
PROMPT  2. NESTED SUBQUERIES
PROMPT ====================================================================

PROMPT
PROMPT 2a. Single-row subquery - auctions sold above the average sale price
SELECT a.auction_id, p.name AS product_name, a.current_price AS sale_price
  FROM auctions a JOIN products p ON p.product_id = a.product_id
 WHERE a.result = 'SOLD'
   AND a.current_price > (SELECT AVG(current_price) FROM auctions WHERE result = 'SOLD')
 ORDER BY a.current_price DESC;

PROMPT
PROMPT 2b. Multi-row subquery (IN) - sellers who have at least one SOLD item
SELECT user_id, full_name, city FROM users
 WHERE user_id IN (SELECT p.seller_id
                     FROM products p JOIN auctions a ON a.product_id = p.product_id
                    WHERE a.result = 'SOLD')
 ORDER BY user_id;

PROMPT
PROMPT 2c. ALL - the single highest bid ever placed (greater than or equal to ALL bids)
SELECT b.bid_id, b.auction_id, u.full_name AS bidder_name, b.bid_amount
  FROM bids b JOIN users u ON u.user_id = b.bidder_id
 WHERE b.bid_amount >= ALL (SELECT bid_amount FROM bids);

PROMPT
PROMPT 2d. Subquery in FROM (inline view) - top 5 categories by number of bids
SELECT * FROM (
  SELECT c.name AS category_name, SUM(a.bid_count) AS total_bids
    FROM categories c JOIN products p ON p.category_id = c.category_id
                      JOIN auctions a ON a.product_id = p.product_id
   GROUP BY c.name
   ORDER BY total_bids DESC)
 WHERE ROWNUM <= 5;

PROMPT ====================================================================
PROMPT  3. CORRELATED SUBQUERIES
PROMPT ====================================================================

PROMPT
PROMPT 3a. Each bidder's highest bid in every auction they joined (correlated MAX)
SELECT b.auction_id, u.full_name AS bidder_name, b.bid_amount
  FROM bids b JOIN users u ON u.user_id = b.bidder_id
 WHERE b.bid_amount = (SELECT MAX(b2.bid_amount) FROM bids b2
                        WHERE b2.auction_id = b.auction_id
                          AND b2.bidder_id  = b.bidder_id)
   AND b.auction_id <= 5
 ORDER BY b.auction_id, b.bid_amount DESC;

PROMPT
PROMPT 3b. EXISTS - buyers who were outbid in an auction they did not win
SELECT u.user_id, u.full_name FROM users u
 WHERE u.role = 'BUYER'
   AND EXISTS (SELECT 1 FROM bids b JOIN auctions a ON a.auction_id = b.auction_id
                WHERE b.bidder_id = u.user_id
                  AND a.status = 'CLOSED'
                  AND NVL(a.winner_id, -1) <> u.user_id)
 ORDER BY u.user_id;

PROMPT
PROMPT 3c. NOT EXISTS - sellers whose EVERY closed auction ended in a sale
SELECT u.user_id, u.full_name AS seller_name FROM users u
 WHERE u.role = 'SELLER'
   AND EXISTS (SELECT 1 FROM products p JOIN auctions a ON a.product_id = p.product_id
                WHERE p.seller_id = u.user_id AND a.status = 'CLOSED')
   AND NOT EXISTS (SELECT 1 FROM products p JOIN auctions a ON a.product_id = p.product_id
                    WHERE p.seller_id = u.user_id AND a.status = 'CLOSED'
                      AND a.result <> 'SOLD');

PROMPT
PROMPT 3d. Correlated comparison - buyers whose winning price was above their own average bid
SELECT u.full_name, a.auction_id, a.current_price AS won_at
  FROM auctions a JOIN users u ON u.user_id = a.winner_id
 WHERE a.current_price > (SELECT AVG(b.bid_amount) FROM bids b WHERE b.bidder_id = a.winner_id)
 ORDER BY u.full_name;

PROMPT ====================================================================
PROMPT  4. SQL FOR SUMMARIZED DATA
PROMPT ====================================================================

PROMPT
PROMPT 4a. GROUP BY + HAVING - categories with more than 20 bids
SELECT c.name AS category_name, COUNT(DISTINCT a.auction_id) AS auctions,
       SUM(a.bid_count) AS bids, MAX(a.current_price) AS max_price
  FROM categories c JOIN products p ON p.category_id = c.category_id
                    JOIN auctions a ON a.product_id = p.product_id
 GROUP BY c.name
HAVING SUM(a.bid_count) > 20
 ORDER BY bids DESC;

PROMPT
PROMPT 4b. ROLLUP - sales by seller city and category with sub-totals and grand total
SELECT DECODE(GROUPING(u.city), 1, '** ALL CITIES', u.city) AS city,
       DECODE(GROUPING(c.name), 1, '** subtotal', c.name)   AS category_name,
       COUNT(*) AS items_sold, SUM(pay.amount) AS sales
  FROM payments pay
  JOIN users u      ON u.user_id      = pay.seller_id
  JOIN auctions a   ON a.auction_id   = pay.auction_id
  JOIN products p   ON p.product_id   = a.product_id
  JOIN categories c ON c.category_id  = p.category_id
 GROUP BY ROLLUP (u.city, c.name)
 ORDER BY GROUPING(u.city), u.city, GROUPING(c.name), c.name;

PROMPT
PROMPT 4c. CUBE - auction results by type x result (all combinations)
SELECT NVL(auction_type, '(all types)') AS auction_type,
       NVL(result, '(all results)')     AS result,
       COUNT(*) AS auctions
  FROM auctions WHERE status = 'CLOSED'
 GROUP BY CUBE (auction_type, result)
 ORDER BY 1, 2;

PROMPT
PROMPT 4d. GROUPING SETS - revenue by payment method and by month separately
SELECT payment_method, TO_CHAR(TRUNC(paid_at, 'MM'), 'YYYY-MM') AS month,
       COUNT(*) AS payments, SUM(amount) AS amount, SUM(platform_fee) AS fees
  FROM payments WHERE status = 'PAID'
 GROUP BY GROUPING SETS ((payment_method), (TRUNC(paid_at, 'MM')), ())
 ORDER BY 1, 2;

PROMPT
PROMPT 4e. Analytic functions - rank sellers by gross sales in each city
SELECT city, seller_name, items_sold, gross_sales,
       RANK() OVER (PARTITION BY city ORDER BY gross_sales DESC) AS rank_in_city,
       ROUND(100 * RATIO_TO_REPORT(gross_sales) OVER (), 1)       AS pct_of_total
  FROM v_seller_activity
 ORDER BY city, rank_in_city;

PROMPT
PROMPT 4f. Monthly bid volume (from the partitioned BIDS table)
SELECT TO_CHAR(TRUNC(bid_time, 'MM'), 'YYYY-MM') AS month,
       COUNT(*) AS bids, COUNT(DISTINCT bidder_id) AS bidders,
       SUM(COUNT(*)) OVER (ORDER BY TRUNC(bid_time, 'MM')) AS running_total
  FROM bids
 GROUP BY TRUNC(bid_time, 'MM')
 ORDER BY 1;

PROMPT
PROMPT 4g. Report views
SELECT * FROM v_category_stats ORDER BY total_sales DESC;
SELECT auction_id, product_name, total_bids, distinct_bidders, highest_bid
  FROM v_bids_per_auction WHERE total_bids > 0 AND ROWNUM <= 10 ORDER BY total_bids DESC;
