-- =====================================================================
-- 02_audit_triggers.sql      Run as: AUCTION
-- Application auditing.
--  * AUDIT_PKG.LOG_EVENT is an AUTONOMOUS TRANSACTION: the audit row is
--    committed even if the caller rolls back (used for rejected bids,
--    failed logins, admin actions).
--  * Row-level triggers write normal DML changes into AUDIT_LOG inside the
--    same transaction (if the change is rolled back, so is its audit row).
--  * The web application sets CLIENT_IDENTIFIER = '<user_id>:<email>' on
--    every connection, so the log shows the real application user and not
--    only the shared database account.
-- =====================================================================
SET DEFINE OFF
SET ECHO ON
WHENEVER SQLERROR EXIT FAILURE

CREATE OR REPLACE PACKAGE audit_pkg AS
  FUNCTION  current_app_user RETURN VARCHAR2;
  PROCEDURE log_event(p_table     IN VARCHAR2,
                      p_operation IN VARCHAR2,
                      p_record_id IN NUMBER,
                      p_details   IN VARCHAR2);
  -- same as log_event but in the caller's transaction (used by triggers)
  PROCEDURE log_dml (p_table     IN VARCHAR2,
                      p_operation IN VARCHAR2,
                      p_record_id IN NUMBER,
                      p_details   IN VARCHAR2);
END audit_pkg;
/

CREATE OR REPLACE PACKAGE BODY audit_pkg AS

  FUNCTION current_app_user RETURN VARCHAR2 IS
  BEGIN
    RETURN NVL(SYS_CONTEXT('USERENV', 'CLIENT_IDENTIFIER'),
               SYS_CONTEXT('USERENV', 'OS_USER') || '@' || SYS_CONTEXT('USERENV', 'MODULE'));
  END current_app_user;

  PROCEDURE log_event(p_table IN VARCHAR2, p_operation IN VARCHAR2,
                      p_record_id IN NUMBER, p_details IN VARCHAR2) IS
    PRAGMA AUTONOMOUS_TRANSACTION;
  BEGIN
    INSERT INTO audit_log (table_name, operation, record_id, app_user, details)
    VALUES (p_table, p_operation, p_record_id, current_app_user, SUBSTR(p_details, 1, 4000));
    COMMIT;   -- commits only this autonomous transaction
  END log_event;

  PROCEDURE log_dml(p_table IN VARCHAR2, p_operation IN VARCHAR2,
                    p_record_id IN NUMBER, p_details IN VARCHAR2) IS
  BEGIN
    INSERT INTO audit_log (table_name, operation, record_id, app_user, details)
    VALUES (p_table, p_operation, p_record_id, current_app_user, SUBSTR(p_details, 1, 4000));
  END log_dml;

END audit_pkg;
/

-- ---------------------------------------------------------------------
-- Data-cleaning trigger on USERS (runs BEFORE the CHECK constraints)
-- ---------------------------------------------------------------------
CREATE OR REPLACE TRIGGER trg_users_normalize
BEFORE INSERT OR UPDATE OF email, role, city ON users
FOR EACH ROW
BEGIN
  :NEW.email := LOWER(TRIM(:NEW.email));
  :NEW.role  := UPPER(TRIM(:NEW.role));
  :NEW.city  := UPPER(TRIM(:NEW.city));
END;
/

-- ---------------------------------------------------------------------
-- Audit triggers
-- ---------------------------------------------------------------------
CREATE OR REPLACE TRIGGER trg_audit_users
AFTER INSERT OR UPDATE OR DELETE ON users
FOR EACH ROW
DECLARE
  v_op VARCHAR2(10);
BEGIN
  v_op := CASE WHEN INSERTING THEN 'INSERT' WHEN UPDATING THEN 'UPDATE' ELSE 'DELETE' END;
  IF INSERTING THEN
    audit_pkg.log_dml('USERS', v_op, :NEW.user_id,
      'New ' || :NEW.role || ' account ' || :NEW.email || ' (' || :NEW.city || ')');
  ELSIF UPDATING THEN
    -- password hash is deliberately never written to the log
    audit_pkg.log_dml('USERS', v_op, :NEW.user_id,
      'status ' || :OLD.status || '->' || :NEW.status ||
      CASE WHEN :OLD.full_name <> :NEW.full_name THEN ', name changed' END ||
      CASE WHEN :OLD.password_hash <> :NEW.password_hash THEN ', password changed' END);
  ELSE
    audit_pkg.log_dml('USERS', v_op, :OLD.user_id, 'Deleted account ' || :OLD.email);
  END IF;
END;
/

CREATE OR REPLACE TRIGGER trg_audit_products
AFTER INSERT OR UPDATE OR DELETE ON products
FOR EACH ROW
BEGIN
  IF INSERTING THEN
    audit_pkg.log_dml('PRODUCTS', 'INSERT', :NEW.product_id,
      'Seller ' || :NEW.seller_id || ' listed "' || :NEW.name || '"');
  ELSIF UPDATING THEN
    audit_pkg.log_dml('PRODUCTS', 'UPDATE', :NEW.product_id,
      'Product "' || :NEW.name || '" updated, status ' || :OLD.status || '->' || :NEW.status);
  ELSE
    audit_pkg.log_dml('PRODUCTS', 'DELETE', :OLD.product_id, 'Deleted "' || :OLD.name || '"');
  END IF;
END;
/

CREATE OR REPLACE TRIGGER trg_audit_auctions
AFTER INSERT OR UPDATE OF status, current_price, winner_id OR DELETE ON auctions
FOR EACH ROW
BEGIN
  IF INSERTING THEN
    audit_pkg.log_dml('AUCTIONS', 'INSERT', :NEW.auction_id,
      :NEW.auction_type || ' auction for product ' || :NEW.product_id ||
      ', start ' || :NEW.start_price || ', ends ' || TO_CHAR(:NEW.end_time, 'YYYY-MM-DD HH24:MI'));
  ELSIF UPDATING THEN
    IF :OLD.status <> :NEW.status THEN
      audit_pkg.log_dml('AUCTIONS', 'STATUS_CHANGE', :NEW.auction_id,
        :OLD.status || '->' || :NEW.status ||
        CASE WHEN :NEW.result IS NOT NULL THEN ' result=' || :NEW.result END ||
        CASE WHEN :NEW.winner_id IS NOT NULL THEN ' winner=' || :NEW.winner_id END);
    ELSIF :OLD.current_price <> :NEW.current_price THEN
      audit_pkg.log_dml('AUCTIONS', 'PRICE_CHANGE', :NEW.auction_id,
        'current price ' || :OLD.current_price || '->' || :NEW.current_price);
    END IF;
  ELSE
    audit_pkg.log_dml('AUCTIONS', 'DELETE', :OLD.auction_id, 'Auction deleted');
  END IF;
END;
/

CREATE OR REPLACE TRIGGER trg_audit_bids
AFTER INSERT ON bids
FOR EACH ROW
BEGIN
  audit_pkg.log_dml('BIDS', 'INSERT', :NEW.bid_id,
    'Bidder ' || :NEW.bidder_id || ' bid ' || :NEW.bid_amount || ' on auction ' || :NEW.auction_id);
END;
/

-- Bid history is append-only: accepted bids can never be changed or removed
CREATE OR REPLACE TRIGGER trg_bids_immutable
BEFORE UPDATE OR DELETE ON bids
FOR EACH ROW
BEGIN
  audit_pkg.log_event('BIDS', 'BLOCKED_CHANGE', :OLD.bid_id,
    'Attempt to ' || CASE WHEN UPDATING THEN 'update' ELSE 'delete' END || ' bid ' || :OLD.bid_id);
  RAISE_APPLICATION_ERROR(-20090, 'Bid history is read-only: bids cannot be updated or deleted.');
END;
/

CREATE OR REPLACE TRIGGER trg_audit_payments
AFTER INSERT OR UPDATE ON payments
FOR EACH ROW
BEGIN
  IF INSERTING THEN
    audit_pkg.log_dml('PAYMENTS', 'INSERT', :NEW.payment_id,
      'Payment due from buyer ' || :NEW.buyer_id || ' amount ' || :NEW.amount || ' fee ' || :NEW.platform_fee);
  ELSE
    audit_pkg.log_dml('PAYMENTS', 'UPDATE', :NEW.payment_id,
      'status ' || :OLD.status || '->' || :NEW.status || ' method ' || :NEW.payment_method);
  END IF;
END;
/

CREATE OR REPLACE TRIGGER trg_deliveries_touch
BEFORE UPDATE ON deliveries
FOR EACH ROW
BEGIN
  :NEW.updated_at := SYSDATE;
END;
/

CREATE OR REPLACE TRIGGER trg_audit_deliveries
AFTER INSERT OR UPDATE ON deliveries
FOR EACH ROW
BEGIN
  audit_pkg.log_dml('DELIVERIES', CASE WHEN INSERTING THEN 'INSERT' ELSE 'UPDATE' END, :NEW.delivery_id,
    'Delivery for payment ' || :NEW.payment_id || ' status ' ||
    CASE WHEN UPDATING THEN :OLD.status || '->' END || :NEW.status);
END;
/

CREATE OR REPLACE TRIGGER trg_products_touch
BEFORE UPDATE ON products
FOR EACH ROW
BEGIN
  :NEW.updated_at := SYSDATE;
END;
/

CREATE OR REPLACE TRIGGER trg_audit_reviews
AFTER INSERT OR DELETE ON reviews
FOR EACH ROW
BEGIN
  IF INSERTING THEN
    audit_pkg.log_dml('REVIEWS', 'INSERT', :NEW.review_id,
      'Buyer ' || :NEW.reviewer_id || ' rated seller ' || :NEW.seller_id || ' ' || :NEW.rating || '/5');
  ELSE
    audit_pkg.log_dml('REVIEWS', 'DELETE', :OLD.review_id, 'Review removed');
  END IF;
END;
/

PROMPT === Audit package and triggers created ===
SELECT trigger_name, table_name, triggering_event, status FROM user_triggers ORDER BY table_name, trigger_name;
