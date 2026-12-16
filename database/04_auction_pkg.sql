-- =====================================================================
-- 04_auction_pkg.sql      Run as: AUCTION
-- AUCTION_PKG : the core auction business logic lives in the database.
--
--   create_auction          validate and create an auction for a product
--   place_bid               lock auction (SELECT ... FOR UPDATE), validate, insert bid
--   close_auction           close one auction, declare the winner, create payment
--   close_expired_auctions  activate started auctions, close all ended ones (scheduler job)
--   cancel_auction          seller cancels an auction that has no bids
--   declare_winner          (private) uses the object types polymorphically
--   calculate_fee           platform fee (tiered percentage)
--   get_auction             factory: returns NORMAL_ or RESERVE_AUCTION_TYPE object
--
-- Error codes raised to the application (RAISE_APPLICATION_ERROR):
--   -20001 auction not found          -20002 not your auction / product
--   -20003 invalid auction values     -20004 product already has an auction
--   -20010 user not found             -20011 only buyers can bid
--   -20012 account blocked            -20013 seller cannot bid on own item
--   -20014 auction not open           -20015 bid too low
--   -20016 auction busy (lock timeout)-20020 cannot close/cancel
-- =====================================================================
SET DEFINE OFF
SET ECHO ON
WHENEVER SQLERROR EXIT FAILURE

CREATE OR REPLACE PACKAGE auction_pkg AS

  c_lock_wait_seconds CONSTANT PLS_INTEGER := 10;

  PROCEDURE create_auction(p_seller_id     IN  NUMBER,
                           p_product_id    IN  NUMBER,
                           p_auction_type  IN  VARCHAR2,
                           p_start_price   IN  NUMBER,
                           p_reserve_price IN  NUMBER,
                           p_min_increment IN  NUMBER,
                           p_start_time    IN  DATE,
                           p_end_time      IN  DATE,
                           p_auction_id    OUT NUMBER);

  PROCEDURE place_bid(p_auction_id IN  NUMBER,
                      p_bidder_id  IN  NUMBER,
                      p_amount     IN  NUMBER,
                      p_bid_id     OUT NUMBER);

  -- p_force = 'Y' lets an administrator close an auction before its end time
  PROCEDURE close_auction(p_auction_id IN NUMBER, p_force IN VARCHAR2 DEFAULT 'N');

  PROCEDURE close_expired_auctions(p_closed_count OUT NUMBER);

  PROCEDURE run_scheduled_close;     -- wrapper without OUT parameter for DBMS_SCHEDULER

  PROCEDURE cancel_auction(p_auction_id IN NUMBER, p_user_id IN NUMBER);

  FUNCTION calculate_fee(p_amount IN NUMBER) RETURN NUMBER;

  FUNCTION get_auction(p_auction_id IN NUMBER) RETURN auction_type;

  FUNCTION preview_winner(p_auction_id IN NUMBER) RETURN NUMBER;   -- bid_id that would win now

END auction_pkg;
/

CREATE OR REPLACE PACKAGE BODY auction_pkg AS

  e_lock_timeout EXCEPTION;
  PRAGMA EXCEPTION_INIT(e_lock_timeout, -30006);   -- ORA-30006: resource busy; WAIT timeout expired

  -- -------------------------------------------------------------------
  FUNCTION calculate_fee(p_amount IN NUMBER) RETURN NUMBER IS
  BEGIN
    -- tiered platform commission charged to the seller
    RETURN ROUND(CASE
                   WHEN p_amount <= 10000  THEN p_amount * 0.05                       -- 5 %
                   WHEN p_amount <= 100000 THEN 500  + (p_amount - 10000)  * 0.04     -- 4 % above 10k
                   ELSE                         4100 + (p_amount - 100000) * 0.03     -- 3 % above 100k
                 END, 2);
  END calculate_fee;

  -- -------------------------------------------------------------------
  FUNCTION get_auction(p_auction_id IN NUMBER) RETURN auction_type IS
    v_type auctions.auction_type%TYPE;
  BEGIN
    SELECT auction_type INTO v_type FROM auctions WHERE auction_id = p_auction_id;
    -- substitutability: a variable of the parent type holds a subtype instance
    IF v_type = 'RESERVE' THEN
      RETURN reserve_auction_type(p_auction_id);
    ELSE
      RETURN normal_auction_type(p_auction_id);
    END IF;
  EXCEPTION
    WHEN NO_DATA_FOUND THEN
      RAISE_APPLICATION_ERROR(-20001, 'Auction ' || p_auction_id || ' does not exist.');
  END get_auction;

  -- -------------------------------------------------------------------
  FUNCTION preview_winner(p_auction_id IN NUMBER) RETURN NUMBER IS
  BEGIN
    RETURN get_auction(p_auction_id).determine_winner();   -- dynamic dispatch
  END preview_winner;

  -- -------------------------------------------------------------------
  PROCEDURE create_auction(p_seller_id IN NUMBER, p_product_id IN NUMBER, p_auction_type IN VARCHAR2,
                           p_start_price IN NUMBER, p_reserve_price IN NUMBER, p_min_increment IN NUMBER,
                           p_start_time IN DATE, p_end_time IN DATE, p_auction_id OUT NUMBER) IS
    v_owner   products.seller_id%TYPE;
    v_pstatus products.status%TYPE;
    v_count   NUMBER;
    v_type    VARCHAR2(10) := UPPER(NVL(p_auction_type, 'NORMAL'));
    v_start   DATE := NVL(p_start_time, SYSDATE);
  BEGIN
    BEGIN
      SELECT seller_id, status INTO v_owner, v_pstatus FROM products WHERE product_id = p_product_id;
    EXCEPTION
      WHEN NO_DATA_FOUND THEN RAISE_APPLICATION_ERROR(-20002, 'Product does not exist.');
    END;

    IF v_owner <> p_seller_id THEN
      RAISE_APPLICATION_ERROR(-20002, 'You can only auction your own products.');
    END IF;
    IF v_pstatus <> 'ACTIVE' THEN
      RAISE_APPLICATION_ERROR(-20003, 'This product has been removed.');
    END IF;

    SELECT COUNT(*) INTO v_count FROM auctions WHERE product_id = p_product_id;
    IF v_count > 0 THEN
      RAISE_APPLICATION_ERROR(-20004, 'This product already has an auction.');
    END IF;

    IF v_type NOT IN ('NORMAL', 'RESERVE') THEN
      RAISE_APPLICATION_ERROR(-20003, 'Auction type must be NORMAL or RESERVE.');
    ELSIF p_start_price IS NULL OR p_start_price <= 0 THEN
      RAISE_APPLICATION_ERROR(-20003, 'Starting price must be greater than zero.');
    ELSIF v_type = 'RESERVE' AND (p_reserve_price IS NULL OR p_reserve_price < p_start_price) THEN
      RAISE_APPLICATION_ERROR(-20003, 'Reserve price must be at least the starting price.');
    ELSIF p_end_time IS NULL OR p_end_time <= v_start THEN
      RAISE_APPLICATION_ERROR(-20003, 'End time must be after the start time.');
    ELSIF p_end_time <= SYSDATE THEN
      RAISE_APPLICATION_ERROR(-20003, 'End time must be in the future.');
    END IF;

    INSERT INTO auctions (product_id, auction_type, start_price, reserve_price, min_increment,
                          current_price, start_time, end_time, status)
    VALUES (p_product_id, v_type, p_start_price,
            CASE WHEN v_type = 'RESERVE' THEN p_reserve_price END,
            NVL(p_min_increment, 100), p_start_price, v_start, p_end_time,
            CASE WHEN v_start <= SYSDATE THEN 'ACTIVE' ELSE 'SCHEDULED' END)
    RETURNING auction_id INTO p_auction_id;

    COMMIT;
  END create_auction;

  -- -------------------------------------------------------------------
  -- PLACE_BID : the concurrency-critical procedure
  -- -------------------------------------------------------------------
  PROCEDURE place_bid(p_auction_id IN NUMBER, p_bidder_id IN NUMBER,
                      p_amount IN NUMBER, p_bid_id OUT NUMBER) IS
    v_auc     auctions%ROWTYPE;
    v_role    users.role%TYPE;
    v_ustatus users.status%TYPE;
    v_seller  products.seller_id%TYPE;
    v_min     NUMBER;
  BEGIN
    SAVEPOINT sp_before_bid;

    -- 1. validate the bidder
    BEGIN
      SELECT role, status INTO v_role, v_ustatus FROM users WHERE user_id = p_bidder_id;
    EXCEPTION
      WHEN NO_DATA_FOUND THEN RAISE_APPLICATION_ERROR(-20010, 'User does not exist.');
    END;
    IF v_role <> 'BUYER' THEN
      RAISE_APPLICATION_ERROR(-20011, 'Only buyer accounts can place bids.');
    ELSIF v_ustatus = 'BLOCKED' THEN
      RAISE_APPLICATION_ERROR(-20012, 'Your account is blocked.');
    END IF;

    -- 2. LOCK the auction row. A second session bidding on the same auction
    --    waits here until the first one commits, and then reads the NEW price,
    --    so two bids can never both be accepted against an outdated price.
    BEGIN
      SELECT * INTO v_auc FROM auctions
       WHERE auction_id = p_auction_id
       FOR UPDATE WAIT 10;
    EXCEPTION
      WHEN NO_DATA_FOUND THEN
        RAISE_APPLICATION_ERROR(-20001, 'Auction ' || p_auction_id || ' does not exist.');
    END;

    SELECT seller_id INTO v_seller FROM products WHERE product_id = v_auc.product_id;
    IF v_seller = p_bidder_id THEN
      RAISE_APPLICATION_ERROR(-20013, 'You cannot bid on your own auction.');
    END IF;

    -- 3. auction must be open right now
    IF v_auc.status IN ('CLOSED', 'CANCELLED') THEN
      RAISE_APPLICATION_ERROR(-20014, 'This auction is ' || LOWER(v_auc.status) || '.');
    ELSIF SYSDATE < v_auc.start_time THEN
      RAISE_APPLICATION_ERROR(-20014, 'This auction has not started yet.');
    ELSIF SYSDATE >= v_auc.end_time THEN
      RAISE_APPLICATION_ERROR(-20014, 'This auction has already ended.');
    END IF;

    -- 4. bid must beat the current price (first bid: at least the start price)
    v_min := CASE WHEN v_auc.bid_count = 0 THEN v_auc.start_price
                  ELSE v_auc.current_price + v_auc.min_increment END;
    IF p_amount IS NULL OR p_amount < v_min THEN
      RAISE_APPLICATION_ERROR(-20015, 'Bid too low. Minimum allowed bid is ' ||
                              auction_type.format_pkr(v_min) || '.');
    END IF;

    -- 5. record the bid and update the auction in ONE transaction
    INSERT INTO bids (auction_id, bidder_id, bid_amount, bid_time)
    VALUES (p_auction_id, p_bidder_id, p_amount, SYSDATE)
    RETURNING bid_id INTO p_bid_id;

    UPDATE auctions
       SET current_price = p_amount,
           bid_count     = bid_count + 1,
           status        = 'ACTIVE'
     WHERE auction_id = p_auction_id;

    COMMIT;                                  -- releases the row lock
  EXCEPTION
    WHEN e_lock_timeout THEN
      ROLLBACK TO sp_before_bid;
      audit_pkg.log_event('BIDS', 'REJECTED_BID', p_auction_id,
        'Bidder ' || p_bidder_id || ' amount ' || p_amount || ': auction busy (lock timeout)');
      RAISE_APPLICATION_ERROR(-20016, 'Auction is busy, please try again.');
    WHEN OTHERS THEN
      ROLLBACK TO sp_before_bid;             -- undo anything done by this call only
      -- autonomous audit entry survives the rollback
      audit_pkg.log_event('BIDS', 'REJECTED_BID', p_auction_id,
        'Bidder ' || p_bidder_id || ' amount ' || p_amount || ': ' || SQLERRM);
      RAISE;
  END place_bid;

  -- -------------------------------------------------------------------
  -- DECLARE_WINNER (private): polymorphic winner selection + payment
  -- -------------------------------------------------------------------
  PROCEDURE declare_winner(p_auc IN auctions%ROWTYPE) IS
    v_obj     auction_type;
    v_bid_id  NUMBER;
    v_bidder  NUMBER;
    v_amount  NUMBER;
    v_seller  NUMBER;
    v_result  auctions.result%TYPE;
  BEGIN
    v_obj    := get_auction(p_auc.auction_id);   -- NORMAL_ or RESERVE_AUCTION_TYPE
    v_bid_id := v_obj.determine_winner();        -- overridden method chosen at run time

    IF v_bid_id IS NULL THEN
      v_result := CASE WHEN p_auc.bid_count = 0 THEN 'NO_BIDS' ELSE 'RESERVE_NOT_MET' END;
      UPDATE auctions
         SET status = 'CLOSED', result = v_result, winner_id = NULL,
             winning_bid_id = NULL, closed_at = SYSDATE
       WHERE auction_id = p_auc.auction_id;
    ELSE
      SELECT bidder_id, bid_amount INTO v_bidder, v_amount FROM bids WHERE bid_id = v_bid_id;
      SELECT seller_id INTO v_seller FROM products WHERE product_id = p_auc.product_id;

      UPDATE auctions
         SET status = 'CLOSED', result = 'SOLD', winner_id = v_bidder,
             winning_bid_id = v_bid_id, current_price = v_amount, closed_at = SYSDATE
       WHERE auction_id = p_auc.auction_id;

      -- mock payment record for the winner
      INSERT INTO payments (auction_id, buyer_id, seller_id, amount, platform_fee, status)
      VALUES (p_auc.auction_id, v_bidder, v_seller, v_amount, calculate_fee(v_amount), 'PENDING');
    END IF;
  END declare_winner;

  -- -------------------------------------------------------------------
  PROCEDURE close_auction(p_auction_id IN NUMBER, p_force IN VARCHAR2 DEFAULT 'N') IS
    v_auc auctions%ROWTYPE;
  BEGIN
    SAVEPOINT sp_before_close;

    BEGIN
      -- lock: no bid can slip in while the winner is being decided
      SELECT * INTO v_auc FROM auctions WHERE auction_id = p_auction_id FOR UPDATE WAIT 10;
    EXCEPTION
      WHEN NO_DATA_FOUND THEN
        RAISE_APPLICATION_ERROR(-20001, 'Auction ' || p_auction_id || ' does not exist.');
    END;

    IF v_auc.status IN ('CLOSED', 'CANCELLED') THEN
      RAISE_APPLICATION_ERROR(-20020, 'Auction is already ' || LOWER(v_auc.status) || '.');
    END IF;
    IF SYSDATE < v_auc.end_time AND NVL(p_force, 'N') <> 'Y' THEN
      RAISE_APPLICATION_ERROR(-20020, 'Auction has not reached its end time yet.');
    END IF;

    declare_winner(v_auc);
    COMMIT;
  EXCEPTION
    WHEN OTHERS THEN
      ROLLBACK TO sp_before_close;
      RAISE;
  END close_auction;

  -- -------------------------------------------------------------------
  PROCEDURE close_expired_auctions(p_closed_count OUT NUMBER) IS
  BEGIN
    p_closed_count := 0;

    -- scheduled auctions whose start time has arrived become ACTIVE
    UPDATE auctions SET status = 'ACTIVE'
     WHERE status = 'SCHEDULED' AND start_time <= SYSDATE AND end_time > SYSDATE;
    COMMIT;

    -- close every auction whose end time has passed
    FOR r IN (SELECT auction_id FROM auctions
               WHERE status IN ('SCHEDULED', 'ACTIVE') AND end_time <= SYSDATE
               ORDER BY end_time) LOOP
      BEGIN
        close_auction(r.auction_id);
        p_closed_count := p_closed_count + 1;
      EXCEPTION
        WHEN OTHERS THEN   -- one bad auction must not stop the others
          audit_pkg.log_event('AUCTIONS', 'CLOSE_FAILED', r.auction_id, SQLERRM);
      END;
    END LOOP;
  END close_expired_auctions;

  -- -------------------------------------------------------------------
  PROCEDURE run_scheduled_close IS
    v_n NUMBER;
  BEGIN
    close_expired_auctions(v_n);
  END run_scheduled_close;

  -- -------------------------------------------------------------------
  PROCEDURE cancel_auction(p_auction_id IN NUMBER, p_user_id IN NUMBER) IS
    v_auc    auctions%ROWTYPE;
    v_seller NUMBER;
    v_role   users.role%TYPE;
  BEGIN
    BEGIN
      SELECT * INTO v_auc FROM auctions WHERE auction_id = p_auction_id FOR UPDATE WAIT 10;
    EXCEPTION
      WHEN NO_DATA_FOUND THEN
        RAISE_APPLICATION_ERROR(-20001, 'Auction ' || p_auction_id || ' does not exist.');
    END;
    SELECT seller_id INTO v_seller FROM products WHERE product_id = v_auc.product_id;
    SELECT role INTO v_role FROM users WHERE user_id = p_user_id;

    IF v_seller <> p_user_id AND v_role <> 'ADMIN' THEN
      ROLLBACK;
      RAISE_APPLICATION_ERROR(-20002, 'Only the seller or an administrator can cancel this auction.');
    ELSIF v_auc.status IN ('CLOSED', 'CANCELLED') THEN
      ROLLBACK;
      RAISE_APPLICATION_ERROR(-20020, 'Auction is already ' || LOWER(v_auc.status) || '.');
    ELSIF v_auc.bid_count > 0 AND v_role <> 'ADMIN' THEN
      ROLLBACK;
      RAISE_APPLICATION_ERROR(-20020, 'An auction that already has bids cannot be cancelled by the seller.');
    END IF;

    UPDATE auctions SET status = 'CANCELLED', result = 'CANCELLED', closed_at = SYSDATE
     WHERE auction_id = p_auction_id;
    COMMIT;
  END cancel_auction;

END auction_pkg;
/

SHOW ERRORS PACKAGE BODY auction_pkg
PROMPT === AUCTION_PKG created ===
