-- =====================================================================
-- 03_object_types.sql      Run as: AUCTION
-- Object-relational part of the project.
--
--   AUCTION_TYPE  (NOT INSTANTIABLE, NOT FINAL)   <- parent / "abstract class"
--      |-- NORMAL_AUCTION_TYPE   highest bid wins
--      |-- RESERVE_AUCTION_TYPE  highest bid wins ONLY if reserve price is met
--
-- Kinds of methods demonstrated:
--   MEMBER functions ...... get_highest_bid, is_auction_active, min_next_bid ...
--   NOT INSTANTIABLE ...... determine_winner (abstract in the parent)
--   OVERRIDING ............ determine_winner, describe in the subtypes
--   STATIC function ....... format_pkr (called on the type, not an instance)
--   MAP member ............ sort_key (lets SQL ORDER BY / compare objects)
--   CONSTRUCTOR ........... normal_auction_type(id) / reserve_auction_type(id)
--                           load themselves from the AUCTIONS table
-- =====================================================================
SET DEFINE OFF
SET ECHO ON
WHENEVER SQLERROR EXIT FAILURE

-- ---------------------------------------------------------------------
-- Parent type (specification)
-- ---------------------------------------------------------------------
CREATE OR REPLACE TYPE auction_type AS OBJECT (
  auction_id     NUMBER,
  product_name   VARCHAR2(150),
  seller_id      NUMBER,
  start_price    NUMBER(12,2),
  current_price  NUMBER(12,2),
  min_increment  NUMBER(10,2),
  bid_count      NUMBER,
  start_time     DATE,
  end_time       DATE,
  status         VARCHAR2(10),

  MEMBER FUNCTION get_highest_bid     RETURN NUMBER,
  MEMBER FUNCTION get_highest_bid_id  RETURN NUMBER,
  MEMBER FUNCTION get_highest_bidder  RETURN NUMBER,
  MEMBER FUNCTION is_auction_active   RETURN VARCHAR2,   -- 'Y' / 'N'
  MEMBER FUNCTION min_next_bid        RETURN NUMBER,
  MEMBER FUNCTION time_left_minutes   RETURN NUMBER,
  NOT INSTANTIABLE MEMBER FUNCTION determine_winner RETURN NUMBER,  -- winning BID_ID or NULL
  MEMBER FUNCTION describe            RETURN VARCHAR2,
  STATIC FUNCTION format_pkr(p_amount IN NUMBER) RETURN VARCHAR2,
  MAP MEMBER FUNCTION sort_key        RETURN NUMBER
) NOT INSTANTIABLE NOT FINAL;
/

-- ---------------------------------------------------------------------
-- Subtype specifications
-- ---------------------------------------------------------------------
CREATE OR REPLACE TYPE normal_auction_type UNDER auction_type (
  CONSTRUCTOR FUNCTION normal_auction_type(p_auction_id IN NUMBER) RETURN SELF AS RESULT,
  OVERRIDING MEMBER FUNCTION determine_winner RETURN NUMBER,
  OVERRIDING MEMBER FUNCTION describe         RETURN VARCHAR2
) FINAL;
/

CREATE OR REPLACE TYPE reserve_auction_type UNDER auction_type (
  reserve_price  NUMBER(12,2),
  CONSTRUCTOR FUNCTION reserve_auction_type(p_auction_id IN NUMBER) RETURN SELF AS RESULT,
  MEMBER FUNCTION is_reserve_met RETURN VARCHAR2,
  OVERRIDING MEMBER FUNCTION determine_winner RETURN NUMBER,
  OVERRIDING MEMBER FUNCTION describe         RETURN VARCHAR2
) FINAL;
/

-- ---------------------------------------------------------------------
-- Parent type body
-- ---------------------------------------------------------------------
CREATE OR REPLACE TYPE BODY auction_type AS

  MEMBER FUNCTION get_highest_bid RETURN NUMBER IS
    v_max NUMBER;
  BEGIN
    SELECT MAX(bid_amount) INTO v_max FROM bids WHERE auction_id = SELF.auction_id;
    RETURN v_max;                        -- NULL when there are no bids
  END;

  MEMBER FUNCTION get_highest_bid_id RETURN NUMBER IS
    v_bid_id NUMBER;
  BEGIN
    -- highest amount wins; on an equal amount the earlier bid wins
    SELECT bid_id INTO v_bid_id
      FROM (SELECT bid_id FROM bids
             WHERE auction_id = SELF.auction_id
             ORDER BY bid_amount DESC, bid_time, bid_id)
     WHERE ROWNUM = 1;
    RETURN v_bid_id;
  EXCEPTION
    WHEN NO_DATA_FOUND THEN RETURN NULL;
  END;

  MEMBER FUNCTION get_highest_bidder RETURN NUMBER IS
    v_bidder NUMBER;
    v_bid_id NUMBER := SELF.get_highest_bid_id;
  BEGIN
    IF v_bid_id IS NULL THEN RETURN NULL; END IF;
    SELECT bidder_id INTO v_bidder FROM bids WHERE bid_id = v_bid_id;
    RETURN v_bidder;
  END;

  MEMBER FUNCTION is_auction_active RETURN VARCHAR2 IS
  BEGIN
    IF SELF.status IN ('SCHEDULED', 'ACTIVE')
       AND SYSDATE >= SELF.start_time
       AND SYSDATE <  SELF.end_time THEN
      RETURN 'Y';
    END IF;
    RETURN 'N';
  END;

  MEMBER FUNCTION min_next_bid RETURN NUMBER IS
  BEGIN
    IF NVL(SELF.bid_count, 0) = 0 THEN
      RETURN SELF.start_price;                         -- first bid: at least start price
    END IF;
    RETURN SELF.current_price + SELF.min_increment;    -- later bids: beat current price
  END;

  MEMBER FUNCTION time_left_minutes RETURN NUMBER IS
  BEGIN
    RETURN GREATEST(0, ROUND((SELF.end_time - SYSDATE) * 24 * 60));
  END;

  MEMBER FUNCTION describe RETURN VARCHAR2 IS
  BEGIN
    RETURN 'Auction #' || SELF.auction_id || ' "' || SELF.product_name || '" ' ||
           SELF.status || ', current ' || auction_type.format_pkr(SELF.current_price) ||
           ', ' || SELF.bid_count || ' bid(s)';
  END;

  STATIC FUNCTION format_pkr(p_amount IN NUMBER) RETURN VARCHAR2 IS
  BEGIN
    IF p_amount IS NULL THEN RETURN '-'; END IF;
    RETURN 'Rs ' || TRIM(TO_CHAR(p_amount, '999,999,999,990'));
  END;

  MAP MEMBER FUNCTION sort_key RETURN NUMBER IS
  BEGIN
    RETURN SELF.current_price;      -- objects compare / sort by current price
  END;

END;
/

-- ---------------------------------------------------------------------
-- NORMAL auction body
-- ---------------------------------------------------------------------
CREATE OR REPLACE TYPE BODY normal_auction_type AS

  CONSTRUCTOR FUNCTION normal_auction_type(p_auction_id IN NUMBER) RETURN SELF AS RESULT IS
  BEGIN
    SELECT a.auction_id, p.name, p.seller_id, a.start_price, a.current_price,
           a.min_increment, a.bid_count, a.start_time, a.end_time, a.status
      INTO SELF.auction_id, SELF.product_name, SELF.seller_id, SELF.start_price, SELF.current_price,
           SELF.min_increment, SELF.bid_count, SELF.start_time, SELF.end_time, SELF.status
      FROM auctions a JOIN products p ON p.product_id = a.product_id
     WHERE a.auction_id = p_auction_id;
    RETURN;
  END;

  -- Normal auction: the highest bid always wins
  OVERRIDING MEMBER FUNCTION determine_winner RETURN NUMBER IS
  BEGIN
    RETURN SELF.get_highest_bid_id;
  END;

  OVERRIDING MEMBER FUNCTION describe RETURN VARCHAR2 IS
  BEGIN
    -- generalized invocation: call the parent's version, then extend it
    RETURN '[NORMAL] ' || (SELF AS auction_type).describe;
  END;

END;
/

-- ---------------------------------------------------------------------
-- RESERVE auction body
-- ---------------------------------------------------------------------
CREATE OR REPLACE TYPE BODY reserve_auction_type AS

  CONSTRUCTOR FUNCTION reserve_auction_type(p_auction_id IN NUMBER) RETURN SELF AS RESULT IS
  BEGIN
    SELECT a.auction_id, p.name, p.seller_id, a.start_price, a.current_price,
           a.min_increment, a.bid_count, a.start_time, a.end_time, a.status, a.reserve_price
      INTO SELF.auction_id, SELF.product_name, SELF.seller_id, SELF.start_price, SELF.current_price,
           SELF.min_increment, SELF.bid_count, SELF.start_time, SELF.end_time, SELF.status,
           SELF.reserve_price
      FROM auctions a JOIN products p ON p.product_id = a.product_id
     WHERE a.auction_id = p_auction_id;
    RETURN;
  END;

  MEMBER FUNCTION is_reserve_met RETURN VARCHAR2 IS
  BEGIN
    RETURN CASE WHEN NVL(SELF.get_highest_bid, 0) >= SELF.reserve_price THEN 'Y' ELSE 'N' END;
  END;

  -- Reserve auction: highest bid wins ONLY if it reaches the reserve price
  OVERRIDING MEMBER FUNCTION determine_winner RETURN NUMBER IS
  BEGIN
    IF SELF.is_reserve_met = 'Y' THEN
      RETURN SELF.get_highest_bid_id;
    END IF;
    RETURN NULL;
  END;

  OVERRIDING MEMBER FUNCTION describe RETURN VARCHAR2 IS
  BEGIN
    RETURN '[RESERVE ' || auction_type.format_pkr(SELF.reserve_price) ||
           ', met=' || SELF.is_reserve_met || '] ' || (SELF AS auction_type).describe;
  END;

END;
/

PROMPT === Object types created ===
SELECT type_name, typecode, attributes, methods, instantiable, final, supertype_name
  FROM user_types ORDER BY type_name;
