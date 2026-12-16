-- =====================================================================
-- 15_data_extraction.sql      Run as: AUCTION, from the "database" folder
--   sqlplus auction/auction123@//localhost:1521/XEPDB1 @15_data_extraction.sql
-- Course concept (3): DATA EXTRACTION
--   * SQL*Plus CSV markup + SPOOL -> CSV files in database\exports
--   * JSON extraction with SQL/JSON functions (for other applications)
--   * Data Pump extraction with a QUERY filter: backup\export_closed_auctions.bat
-- =====================================================================
SET DEFINE OFF
SET FEEDBACK OFF
SET TERMOUT OFF
SET PAGESIZE 0
SET LINESIZE 32767
SET TRIMSPOOL ON
SET MARKUP CSV ON DELIMITER , QUOTE ON

SET PAGESIZE 50000
SET HEADING ON

SPOOL exports\completed_auctions.csv
SELECT auction_id, product_name, category_name, seller_name, auction_type, result,
       start_price, reserve_price, final_price, bid_count, winner_name,
       TO_CHAR(end_time, 'YYYY-MM-DD HH24:MI') AS end_time, payment_status, delivery_status
  FROM v_completed_auctions ORDER BY auction_id;
SPOOL OFF

SPOOL exports\bid_history.csv
SELECT bid_id, auction_id, bidder_id, bidder_name, bid_amount,
       TO_CHAR(bid_time, 'YYYY-MM-DD HH24:MI:SS') AS bid_time, bid_rank
  FROM v_bid_history ORDER BY auction_id, bid_time;
SPOOL OFF

SPOOL exports\users.csv
-- password hashes are never extracted
SELECT user_id, full_name, email, role, phone, city, status,
       TO_CHAR(created_at, 'YYYY-MM-DD') AS created_at
  FROM users ORDER BY user_id;
SPOOL OFF

SPOOL exports\payments.csv
SELECT payment_id, auction_id, buyer_id, seller_id, amount, platform_fee, seller_payout,
       payment_method, status, transaction_ref,
       TO_CHAR(paid_at, 'YYYY-MM-DD HH24:MI') AS paid_at
  FROM payments ORDER BY payment_id;
SPOOL OFF

SPOOL exports\seller_activity.csv
SELECT * FROM v_seller_activity ORDER BY gross_sales DESC;
SPOOL OFF

SET MARKUP CSV OFF
SET HEADING OFF
SET LONG 100000
SET LONGCHUNKSIZE 100000

-- JSON document: every sold auction with its full bid history
SPOOL exports\sold_auctions.json
SELECT JSON_OBJECT(
         'exported_at' VALUE TO_CHAR(SYSDATE, 'YYYY-MM-DD"T"HH24:MI:SS'),
         'auctions' VALUE JSON_ARRAYAGG(
            JSON_OBJECT(
              'auction_id'  VALUE a.auction_id,
              'product'     VALUE a.product_name,
              'category'    VALUE a.category_name,
              'final_price' VALUE a.final_price,
              'winner'      VALUE a.winner_name,
              'bids'        VALUE (SELECT JSON_ARRAYAGG(
                                            JSON_OBJECT('bidder' VALUE h.bidder_name,
                                                        'amount' VALUE h.bid_amount,
                                                        'time'   VALUE TO_CHAR(h.bid_time, 'YYYY-MM-DD HH24:MI'))
                                            ORDER BY h.bid_time RETURNING CLOB)
                                     FROM v_bid_history h WHERE h.auction_id = a.auction_id)
              FORMAT JSON)
            ORDER BY a.auction_id RETURNING CLOB)
         RETURNING CLOB PRETTY)
  FROM v_completed_auctions a
 WHERE a.result = 'SOLD';
SPOOL OFF

SET TERMOUT ON
SET FEEDBACK ON
SET HEADING ON
SET PAGESIZE 100
PROMPT
PROMPT Extraction finished. Files written to database\exports :
HOST dir exports
