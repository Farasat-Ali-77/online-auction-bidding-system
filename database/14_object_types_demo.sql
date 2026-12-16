-- =====================================================================
-- 14_object_types_demo.sql      Run as: AUCTION
-- Course concepts (9) object types & member methods, (10) inheritance &
-- overriding, (11) types of methods, (8) PL/SQL package functions.
-- =====================================================================
SET DEFINE OFF
SET SERVEROUTPUT ON
SET LINESIZE 200
SET PAGESIZE 100
COLUMN type_name      FORMAT A22
COLUMN supertype_name FORMAT A14
COLUMN method_name    FORMAT A20
COLUMN method_type    FORMAT A8
COLUMN overriding     FORMAT A10
COLUMN instantiable   FORMAT A12
COLUMN final          FORMAT A6
COLUMN obj_kind       FORMAT A22
COLUMN description    FORMAT A100
COLUMN current_price  FORMAT A16
COLUMN min_next_bid   FORMAT 999,999,999
COLUMN fee_if_sold    FORMAT 999,999,999

PROMPT ====================================================================
PROMPT  A. Type hierarchy (data dictionary)
PROMPT ====================================================================
SELECT type_name, supertype_name, attributes, methods, instantiable, final
  FROM user_types ORDER BY NVL(supertype_name, ' '), type_name;

SELECT type_name, method_name, method_type, overriding, instantiable
  FROM user_type_methods
 ORDER BY type_name, method_no;

PROMPT
PROMPT ====================================================================
PROMPT  B. Member methods called from PL/SQL (polymorphism / dynamic dispatch)
PROMPT ====================================================================
DECLARE
  v_obj auction_type;      -- parent-type variable holds a NORMAL or RESERVE object
BEGIN
  FOR r IN (SELECT auction_id FROM (
              SELECT auction_id, auction_type,
                     ROW_NUMBER() OVER (PARTITION BY auction_type, result ORDER BY auction_id) rn
                FROM auctions WHERE status = 'CLOSED')
             WHERE rn = 1 ORDER BY auction_id) LOOP
    v_obj := auction_pkg.get_auction(r.auction_id);
    DBMS_OUTPUT.PUT_LINE(v_obj.describe());
    DBMS_OUTPUT.PUT_LINE('   highest bid   : ' || auction_type.format_pkr(v_obj.get_highest_bid()));
    DBMS_OUTPUT.PUT_LINE('   is active     : ' || v_obj.is_auction_active());
    DBMS_OUTPUT.PUT_LINE('   winning bid id: ' || NVL(TO_CHAR(v_obj.determine_winner()), 'NONE (no winner)'));
    IF v_obj IS OF (reserve_auction_type) THEN
      DBMS_OUTPUT.PUT_LINE('   reserve met   : ' || TREAT(v_obj AS reserve_auction_type).is_reserve_met());
    END IF;
    DBMS_OUTPUT.PUT_LINE('');
  END LOOP;
END;
/

PROMPT
PROMPT ====================================================================
PROMPT  C. Overriding in action: SAME bids, DIFFERENT winner rule
PROMPT ====================================================================
DECLARE
  v_id      NUMBER;
  v_normal  normal_auction_type;
  v_reserve reserve_auction_type;
BEGIN
  -- a reserve auction whose reserve price was NOT met
  SELECT MIN(auction_id) INTO v_id FROM auctions WHERE result = 'RESERVE_NOT_MET';
  v_reserve := reserve_auction_type(v_id);   -- user-defined CONSTRUCTOR
  v_normal  := normal_auction_type(v_id);    -- same row viewed as a NORMAL auction
  DBMS_OUTPUT.PUT_LINE('Auction ' || v_id || ', highest bid ' ||
                       auction_type.format_pkr(v_reserve.get_highest_bid()) ||
                       ', reserve ' || auction_type.format_pkr(v_reserve.reserve_price));
  DBMS_OUTPUT.PUT_LINE('  NORMAL_AUCTION_TYPE.determine_winner  -> bid ' ||
                       NVL(TO_CHAR(v_normal.determine_winner()), 'NULL'));
  DBMS_OUTPUT.PUT_LINE('  RESERVE_AUCTION_TYPE.determine_winner -> bid ' ||
                       NVL(TO_CHAR(v_reserve.determine_winner()), 'NULL (reserve not met)'));
END;
/

PROMPT
PROMPT ====================================================================
PROMPT  D. Methods used inside SQL (STATIC, MEMBER, MAP ordering)
PROMPT ====================================================================
SELECT auction_id,
       auction_pkg.get_auction(auction_id).describe()          AS description
  FROM auctions WHERE status = 'ACTIVE' AND ROWNUM <= 6;

SELECT a.auction_id,
       auction_type.format_pkr(a.current_price)                   AS current_price,
       auction_pkg.get_auction(a.auction_id).min_next_bid()       AS min_next_bid,
       auction_pkg.get_auction(a.auction_id).time_left_minutes()  AS minutes_left,
       auction_pkg.calculate_fee(a.current_price)                 AS fee_if_sold
  FROM auctions a WHERE a.status = 'ACTIVE' AND ROWNUM <= 6;

PROMPT
PROMPT ====================================================================
PROMPT  E. Substitutable OBJECT TABLE holding both subtypes
PROMPT ====================================================================
BEGIN EXECUTE IMMEDIATE 'DROP TABLE auction_snapshots PURGE'; EXCEPTION WHEN OTHERS THEN NULL; END;
/
CREATE TABLE auction_snapshots OF auction_type;

-- one snapshot per closed auction; each row stores the real subtype
BEGIN
  FOR r IN (SELECT auction_id FROM auctions WHERE status = 'CLOSED' AND ROWNUM <= 8) LOOP
    INSERT INTO auction_snapshots VALUES (auction_pkg.get_auction(r.auction_id));
  END LOOP;
  COMMIT;
END;
/

PROMPT Rows by actual subtype (IS OF / SYS_TYPEID), ordered with the MAP method:
SELECT s.auction_id,
       CASE WHEN VALUE(s) IS OF (ONLY reserve_auction_type) THEN 'RESERVE_AUCTION_TYPE'
            ELSE 'NORMAL_AUCTION_TYPE' END                  AS obj_kind,
       s.current_price,
       TREAT(VALUE(s) AS reserve_auction_type).reserve_price AS reserve_price
  FROM auction_snapshots s
 ORDER BY VALUE(s);
