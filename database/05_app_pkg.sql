-- =====================================================================
-- 05_app_pkg.sql      Run as: AUCTION
-- APP_PKG : supporting operations used by the web application.
--   register_user, add_product, update_product, remove_product,
--   toggle_watchlist, make_payment (mock), update_delivery,
--   add_review, set_user_status, log_login
-- =====================================================================
SET DEFINE OFF
SET ECHO ON
WHENEVER SQLERROR EXIT FAILURE

CREATE OR REPLACE PACKAGE app_pkg AS

  PROCEDURE register_user(p_full_name IN VARCHAR2, p_email IN VARCHAR2, p_password_hash IN VARCHAR2,
                          p_role IN VARCHAR2, p_phone IN VARCHAR2, p_city IN VARCHAR2,
                          p_user_id OUT NUMBER);

  PROCEDURE add_product(p_seller_id IN NUMBER, p_category_id IN NUMBER, p_name IN VARCHAR2,
                        p_description IN VARCHAR2, p_condition IN VARCHAR2, p_image_url IN VARCHAR2,
                        p_product_id OUT NUMBER);

  PROCEDURE update_product(p_product_id IN NUMBER, p_seller_id IN NUMBER, p_category_id IN NUMBER,
                           p_name IN VARCHAR2, p_description IN VARCHAR2, p_condition IN VARCHAR2,
                           p_image_url IN VARCHAR2);

  PROCEDURE remove_product(p_product_id IN NUMBER, p_seller_id IN NUMBER);

  PROCEDURE toggle_watchlist(p_user_id IN NUMBER, p_auction_id IN NUMBER, p_state OUT VARCHAR2);

  PROCEDURE make_payment(p_payment_id IN NUMBER, p_buyer_id IN NUMBER, p_method IN VARCHAR2,
                         p_address IN VARCHAR2);

  PROCEDURE update_delivery(p_delivery_id IN NUMBER, p_seller_id IN NUMBER, p_status IN VARCHAR2,
                            p_note IN VARCHAR2);

  PROCEDURE add_review(p_auction_id IN NUMBER, p_reviewer_id IN NUMBER, p_rating IN NUMBER,
                       p_comments IN VARCHAR2);

  PROCEDURE set_user_status(p_admin_id IN NUMBER, p_user_id IN NUMBER, p_status IN VARCHAR2);

  PROCEDURE log_login(p_email IN VARCHAR2, p_success IN VARCHAR2);

  FUNCTION seller_rating(p_seller_id IN NUMBER) RETURN NUMBER;

END app_pkg;
/

CREATE OR REPLACE PACKAGE BODY app_pkg AS

  e_unique EXCEPTION;
  PRAGMA EXCEPTION_INIT(e_unique, -1);   -- ORA-00001 unique constraint violated

  -- helper: product may be edited only before any bid exists
  FUNCTION product_locked(p_product_id IN NUMBER) RETURN BOOLEAN IS
    v_n NUMBER;
  BEGIN
    SELECT COUNT(*) INTO v_n FROM auctions
     WHERE product_id = p_product_id AND (bid_count > 0 OR status = 'CLOSED');
    RETURN v_n > 0;
  END;

  PROCEDURE check_seller(p_seller_id IN NUMBER) IS
    v_role users.role%TYPE; v_status users.status%TYPE;
  BEGIN
    SELECT role, status INTO v_role, v_status FROM users WHERE user_id = p_seller_id;
    IF v_role <> 'SELLER' THEN
      RAISE_APPLICATION_ERROR(-20030, 'Only seller accounts can manage products.');
    ELSIF v_status = 'BLOCKED' THEN
      RAISE_APPLICATION_ERROR(-20012, 'Your account is blocked.');
    END IF;
  EXCEPTION
    WHEN NO_DATA_FOUND THEN RAISE_APPLICATION_ERROR(-20010, 'User does not exist.');
  END;

  -- -------------------------------------------------------------------
  PROCEDURE register_user(p_full_name IN VARCHAR2, p_email IN VARCHAR2, p_password_hash IN VARCHAR2,
                          p_role IN VARCHAR2, p_phone IN VARCHAR2, p_city IN VARCHAR2,
                          p_user_id OUT NUMBER) IS
    v_email VARCHAR2(120) := LOWER(TRIM(p_email));
  BEGIN
    IF TRIM(p_full_name) IS NULL OR LENGTH(TRIM(p_full_name)) < 3 THEN
      RAISE_APPLICATION_ERROR(-20031, 'Please enter your full name (at least 3 characters).');
    ELSIF NOT REGEXP_LIKE(v_email, '^[a-z0-9._%+-]+@[a-z0-9.-]+\.[a-z]{2,}$') THEN
      RAISE_APPLICATION_ERROR(-20031, 'Please enter a valid email address.');
    ELSIF UPPER(p_role) NOT IN ('BUYER', 'SELLER') THEN
      RAISE_APPLICATION_ERROR(-20031, 'You can register only as a buyer or a seller.');
    ELSIF p_phone IS NOT NULL AND NOT REGEXP_LIKE(p_phone, '^\+?[0-9 -]{7,20}$') THEN
      RAISE_APPLICATION_ERROR(-20031, 'Phone number may contain only digits, spaces and dashes.');
    END IF;

    INSERT INTO users (full_name, email, password_hash, role, phone, city)
    VALUES (TRIM(p_full_name), v_email, p_password_hash, UPPER(p_role), p_phone, UPPER(NVL(p_city, 'KARACHI')))
    RETURNING user_id INTO p_user_id;
    COMMIT;
  EXCEPTION
    WHEN e_unique THEN
      ROLLBACK;
      RAISE_APPLICATION_ERROR(-20032, 'An account with this email already exists.');
  END register_user;

  -- -------------------------------------------------------------------
  PROCEDURE add_product(p_seller_id IN NUMBER, p_category_id IN NUMBER, p_name IN VARCHAR2,
                        p_description IN VARCHAR2, p_condition IN VARCHAR2, p_image_url IN VARCHAR2,
                        p_product_id OUT NUMBER) IS
  BEGIN
    check_seller(p_seller_id);
    IF TRIM(p_name) IS NULL THEN
      RAISE_APPLICATION_ERROR(-20033, 'Product name is required.');
    END IF;
    INSERT INTO products (seller_id, category_id, name, description, item_condition, image_url)
    VALUES (p_seller_id, p_category_id, TRIM(p_name), p_description, UPPER(NVL(p_condition, 'NEW')), p_image_url)
    RETURNING product_id INTO p_product_id;
    COMMIT;
  END add_product;

  -- -------------------------------------------------------------------
  PROCEDURE update_product(p_product_id IN NUMBER, p_seller_id IN NUMBER, p_category_id IN NUMBER,
                           p_name IN VARCHAR2, p_description IN VARCHAR2, p_condition IN VARCHAR2,
                           p_image_url IN VARCHAR2) IS
    v_owner NUMBER;
  BEGIN
    check_seller(p_seller_id);
    SELECT seller_id INTO v_owner FROM products WHERE product_id = p_product_id FOR UPDATE;
    IF v_owner <> p_seller_id THEN
      ROLLBACK;
      RAISE_APPLICATION_ERROR(-20002, 'You can only edit your own products.');
    ELSIF product_locked(p_product_id) THEN
      ROLLBACK;
      RAISE_APPLICATION_ERROR(-20034, 'A product cannot be edited after bidding has started.');
    END IF;
    UPDATE products
       SET category_id = p_category_id, name = TRIM(p_name), description = p_description,
           item_condition = UPPER(p_condition), image_url = p_image_url
     WHERE product_id = p_product_id;
    COMMIT;
  EXCEPTION
    WHEN NO_DATA_FOUND THEN
      RAISE_APPLICATION_ERROR(-20002, 'Product does not exist.');
  END update_product;

  -- -------------------------------------------------------------------
  PROCEDURE remove_product(p_product_id IN NUMBER, p_seller_id IN NUMBER) IS
    v_owner NUMBER;
  BEGIN
    SELECT seller_id INTO v_owner FROM products WHERE product_id = p_product_id FOR UPDATE;
    IF v_owner <> p_seller_id THEN
      ROLLBACK;
      RAISE_APPLICATION_ERROR(-20002, 'You can only remove your own products.');
    ELSIF product_locked(p_product_id) THEN
      ROLLBACK;
      RAISE_APPLICATION_ERROR(-20034, 'A product cannot be removed after bidding has started.');
    END IF;
    UPDATE products SET status = 'REMOVED' WHERE product_id = p_product_id;
    -- an open auction without bids is cancelled together with the product
    UPDATE auctions SET status = 'CANCELLED', result = 'CANCELLED', closed_at = SYSDATE
     WHERE product_id = p_product_id AND status IN ('SCHEDULED', 'ACTIVE');
    COMMIT;
  EXCEPTION
    WHEN NO_DATA_FOUND THEN
      RAISE_APPLICATION_ERROR(-20002, 'Product does not exist.');
  END remove_product;

  -- -------------------------------------------------------------------
  PROCEDURE toggle_watchlist(p_user_id IN NUMBER, p_auction_id IN NUMBER, p_state OUT VARCHAR2) IS
  BEGIN
    DELETE FROM watchlist WHERE user_id = p_user_id AND auction_id = p_auction_id;
    IF SQL%ROWCOUNT > 0 THEN
      p_state := 'REMOVED';
    ELSE
      INSERT INTO watchlist (user_id, auction_id) VALUES (p_user_id, p_auction_id);
      p_state := 'ADDED';
    END IF;
    COMMIT;
  END toggle_watchlist;

  -- -------------------------------------------------------------------
  -- MAKE_PAYMENT : two changes (payment + delivery) succeed or fail together
  -- -------------------------------------------------------------------
  PROCEDURE make_payment(p_payment_id IN NUMBER, p_buyer_id IN NUMBER, p_method IN VARCHAR2,
                         p_address IN VARCHAR2) IS
    v_pay payments%ROWTYPE;
  BEGIN
    SAVEPOINT sp_before_payment;

    SELECT * INTO v_pay FROM payments WHERE payment_id = p_payment_id FOR UPDATE;
    IF v_pay.buyer_id <> p_buyer_id THEN
      RAISE_APPLICATION_ERROR(-20040, 'This payment does not belong to you.');
    ELSIF v_pay.status <> 'PENDING' THEN
      RAISE_APPLICATION_ERROR(-20041, 'This payment is already ' || LOWER(v_pay.status) || '.');
    ELSIF TRIM(p_address) IS NULL THEN
      RAISE_APPLICATION_ERROR(-20042, 'Shipping address is required.');
    END IF;

    UPDATE payments
       SET status = 'PAID', payment_method = UPPER(p_method), paid_at = SYSDATE,
           transaction_ref = 'TXN-' || TO_CHAR(SYSDATE, 'YYYYMMDD') || '-' || LPAD(p_payment_id, 6, '0')
     WHERE payment_id = p_payment_id;

    INSERT INTO deliveries (payment_id, shipping_address, status, tracking_note)
    VALUES (p_payment_id, TRIM(p_address), 'PENDING', 'Waiting for seller to ship');

    COMMIT;
  EXCEPTION
    WHEN NO_DATA_FOUND THEN
      ROLLBACK TO sp_before_payment;
      RAISE_APPLICATION_ERROR(-20040, 'Payment not found.');
    WHEN OTHERS THEN
      ROLLBACK TO sp_before_payment;
      RAISE;
  END make_payment;

  -- -------------------------------------------------------------------
  PROCEDURE update_delivery(p_delivery_id IN NUMBER, p_seller_id IN NUMBER, p_status IN VARCHAR2,
                            p_note IN VARCHAR2) IS
    v_seller NUMBER;
    v_old    deliveries.status%TYPE;
    v_new    VARCHAR2(10) := UPPER(p_status);
  BEGIN
    SELECT p.seller_id, d.status INTO v_seller, v_old
      FROM deliveries d JOIN payments p ON p.payment_id = d.payment_id
     WHERE d.delivery_id = p_delivery_id
       FOR UPDATE OF d.status;
    IF v_seller <> p_seller_id THEN
      ROLLBACK;
      RAISE_APPLICATION_ERROR(-20043, 'Only the seller can update this delivery.');
    ELSIF NOT ((v_old = 'PENDING' AND v_new = 'SHIPPED') OR (v_old = 'SHIPPED' AND v_new = 'DELIVERED')) THEN
      ROLLBACK;
      RAISE_APPLICATION_ERROR(-20044, 'Delivery can only move PENDING -> SHIPPED -> DELIVERED.');
    END IF;
    UPDATE deliveries SET status = v_new, tracking_note = NVL(p_note, tracking_note)
     WHERE delivery_id = p_delivery_id;
    COMMIT;
  EXCEPTION
    WHEN NO_DATA_FOUND THEN
      RAISE_APPLICATION_ERROR(-20043, 'Delivery not found.');
  END update_delivery;

  -- -------------------------------------------------------------------
  PROCEDURE add_review(p_auction_id IN NUMBER, p_reviewer_id IN NUMBER, p_rating IN NUMBER,
                       p_comments IN VARCHAR2) IS
    v_winner NUMBER; v_seller NUMBER; v_paid NUMBER;
  BEGIN
    SELECT a.winner_id, p.seller_id INTO v_winner, v_seller
      FROM auctions a JOIN products p ON p.product_id = a.product_id
     WHERE a.auction_id = p_auction_id;

    IF v_winner IS NULL OR v_winner <> p_reviewer_id THEN
      RAISE_APPLICATION_ERROR(-20050, 'Only the winning buyer can review this seller.');
    END IF;
    SELECT COUNT(*) INTO v_paid FROM payments WHERE auction_id = p_auction_id AND status = 'PAID';
    IF v_paid = 0 THEN
      RAISE_APPLICATION_ERROR(-20051, 'You can review the seller after completing the payment.');
    END IF;

    INSERT INTO reviews (auction_id, reviewer_id, seller_id, rating, comments)
    VALUES (p_auction_id, p_reviewer_id, v_seller, p_rating, p_comments);
    COMMIT;
  EXCEPTION
    WHEN e_unique THEN
      ROLLBACK;
      RAISE_APPLICATION_ERROR(-20052, 'You have already reviewed this transaction.');
    WHEN NO_DATA_FOUND THEN
      RAISE_APPLICATION_ERROR(-20001, 'Auction not found.');
  END add_review;

  -- -------------------------------------------------------------------
  PROCEDURE set_user_status(p_admin_id IN NUMBER, p_user_id IN NUMBER, p_status IN VARCHAR2) IS
    v_role users.role%TYPE;
  BEGIN
    SELECT role INTO v_role FROM users WHERE user_id = p_admin_id;
    IF v_role <> 'ADMIN' THEN
      RAISE_APPLICATION_ERROR(-20060, 'Administrator rights required.');
    ELSIF p_admin_id = p_user_id THEN
      RAISE_APPLICATION_ERROR(-20061, 'You cannot block your own account.');
    END IF;
    UPDATE users SET status = UPPER(p_status) WHERE user_id = p_user_id;
    audit_pkg.log_event('USERS', 'ADMIN_' || UPPER(p_status), p_user_id,
                        'Admin ' || p_admin_id || ' set status ' || UPPER(p_status));
    COMMIT;
  END set_user_status;

  -- -------------------------------------------------------------------
  PROCEDURE log_login(p_email IN VARCHAR2, p_success IN VARCHAR2) IS
    v_id NUMBER;
  BEGIN
    BEGIN
      SELECT user_id INTO v_id FROM users WHERE email = LOWER(TRIM(p_email));
    EXCEPTION WHEN NO_DATA_FOUND THEN v_id := NULL;
    END;
    audit_pkg.log_event('USERS', CASE WHEN p_success = 'Y' THEN 'LOGIN' ELSE 'LOGIN_FAILED' END,
                        v_id, 'Login attempt for ' || LOWER(TRIM(p_email)));
  END log_login;

  -- -------------------------------------------------------------------
  FUNCTION seller_rating(p_seller_id IN NUMBER) RETURN NUMBER IS
    v_avg NUMBER;
  BEGIN
    SELECT ROUND(AVG(rating), 1) INTO v_avg FROM reviews WHERE seller_id = p_seller_id;
    RETURN v_avg;
  END seller_rating;

END app_pkg;
/

SHOW ERRORS PACKAGE BODY app_pkg
PROMPT === APP_PKG created ===
