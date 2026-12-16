-- =====================================================================
-- 10_transactions_demo.sql      Run as: AUCTION
-- Course concept (12): TRANSACTION MANAGEMENT
--   COMMIT, ROLLBACK, SAVEPOINT / ROLLBACK TO SAVEPOINT, SELECT FOR UPDATE
--   and how AUCTION_PKG.PLACE_BID rejects invalid bids.
-- For the TWO-SESSION concurrency test run:  python tests\concurrency_test.py
-- =====================================================================
SET DEFINE OFF
SET SERVEROUTPUT ON
SET LINESIZE 200
SET PAGESIZE 100
COLUMN product_name FORMAT A34
COLUMN bidder_name  FORMAT A20
COLUMN description  FORMAT A60
COLUMN object_name  FORMAT A20
COLUMN mode_name    FORMAT A20

PROMPT
PROMPT === Pick an active auction and a buyer for the demo ===
VARIABLE v_auction NUMBER
VARIABLE v_buyer   NUMBER
BEGIN
  SELECT auction_id INTO :v_auction FROM (
    SELECT a.auction_id FROM auctions a
     WHERE a.status = 'ACTIVE' AND a.end_time > SYSDATE + 1/24
     ORDER BY a.end_time DESC) WHERE ROWNUM = 1;
  SELECT user_id INTO :v_buyer FROM (
    SELECT user_id FROM users WHERE role = 'BUYER' AND status = 'ACTIVE' ORDER BY user_id) WHERE ROWNUM = 1;
END;
/
PRINT v_auction
PRINT v_buyer
SELECT auction_id, product_name, current_price, bid_count, min_next_bid, end_time
  FROM v_auction_list WHERE auction_id = :v_auction;

PROMPT
PROMPT ====================================================================
PROMPT  A. SAVEPOINT and ROLLBACK TO SAVEPOINT
PROMPT ====================================================================
INSERT INTO watchlist (user_id, auction_id) SELECT 13, :v_auction FROM dual
 WHERE NOT EXISTS (SELECT 1 FROM watchlist WHERE user_id = 13 AND auction_id = :v_auction);
SAVEPOINT after_watch;

UPDATE products SET description = description || ' (TEMP EDIT)'
 WHERE product_id = (SELECT product_id FROM auctions WHERE auction_id = :v_auction);
SELECT description FROM products WHERE product_id = (SELECT product_id FROM auctions WHERE auction_id = :v_auction);

PROMPT -> ROLLBACK TO SAVEPOINT after_watch : undo only the product edit
ROLLBACK TO SAVEPOINT after_watch;
SELECT description FROM products WHERE product_id = (SELECT product_id FROM auctions WHERE auction_id = :v_auction);
SELECT COUNT(*) AS watch_row_still_there FROM watchlist WHERE user_id = 13 AND auction_id = :v_auction;

PROMPT -> ROLLBACK : undo the rest of the transaction (the watchlist insert)
ROLLBACK;

PROMPT
PROMPT ====================================================================
PROMPT  B. SELECT ... FOR UPDATE  (row lock held until COMMIT/ROLLBACK)
PROMPT ====================================================================
SELECT auction_id, current_price FROM auctions WHERE auction_id = :v_auction FOR UPDATE;
PROMPT Row is now locked by this session. Locks held:
SELECT o.object_name, l.locked_mode,
       DECODE(l.locked_mode, 3, 'ROW EXCLUSIVE (RX)', l.locked_mode) AS mode_name
  FROM v$locked_object l JOIN all_objects o ON o.object_id = l.object_id
 WHERE l.session_id = SYS_CONTEXT('USERENV', 'SID');
ROLLBACK;
PROMPT Lock released by ROLLBACK.

PROMPT
PROMPT ====================================================================
PROMPT  C. PLACE_BID - valid bid is COMMITTED, invalid bids are ROLLED BACK
PROMPT ====================================================================
DECLARE
  v_bid_id NUMBER;
  v_min    NUMBER;
  PROCEDURE try_bid(p_buyer NUMBER, p_amount NUMBER, p_label VARCHAR2) IS
  BEGIN
    auction_pkg.place_bid(:v_auction, p_buyer, p_amount, v_bid_id);
    DBMS_OUTPUT.PUT_LINE(RPAD(p_label, 34) || ' ACCEPTED  bid_id=' || v_bid_id);
  EXCEPTION
    WHEN OTHERS THEN
      DBMS_OUTPUT.PUT_LINE(RPAD(p_label, 34) || ' REJECTED  ' || SQLERRM);
  END;
BEGIN
  DBMS_SESSION.SET_IDENTIFIER('demo:10_transactions_demo');
  SELECT min_next_bid INTO v_min FROM v_auction_list WHERE auction_id = :v_auction;

  try_bid(:v_buyer, v_min,       '1) valid bid at minimum');
  try_bid(:v_buyer, v_min,       '2) same amount again (too low)');
  try_bid(:v_buyer, 1,           '3) amount 1 (too low)');
  try_bid(2,        v_min * 2,   '4) seller account bids');
  try_bid(35,       v_min * 2,   '5) blocked buyer bids');
  try_bid(:v_buyer, NULL,        '6) NULL amount');
END;
/

PROMPT Bid history (only the valid bid was stored):
SELECT bid_id, bidder_name, bid_amount, TO_CHAR(bid_time, 'YYYY-MM-DD HH24:MI:SS') AS bid_time
  FROM v_bid_history WHERE auction_id = :v_auction ORDER BY bid_id DESC FETCH FIRST 3 ROWS ONLY;

PROMPT Rejected attempts were still AUDITED (autonomous transaction survived the rollback):
COLUMN details FORMAT A80
COLUMN operation FORMAT A14
SELECT audit_id, operation, details FROM audit_log
 WHERE operation = 'REJECTED_BID' ORDER BY audit_id DESC FETCH FIRST 5 ROWS ONLY;

PROMPT
PROMPT ====================================================================
PROMPT  D. Bid history is append-only (trigger blocks UPDATE/DELETE)
PROMPT ====================================================================
BEGIN
  DELETE FROM bids WHERE auction_id = :v_auction;
EXCEPTION WHEN OTHERS THEN DBMS_OUTPUT.PUT_LINE('DELETE blocked: ' || SQLERRM);
END;
/
ROLLBACK;
