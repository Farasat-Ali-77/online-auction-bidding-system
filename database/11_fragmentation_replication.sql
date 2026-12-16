-- =====================================================================
-- 11_fragmentation_replication.sql
-- Run as: AUCTION  (the script CONNECTs to the site schemas itself)
--
-- Distributed database simulation inside one Oracle instance:
--   site_khi  = Karachi site     site_lhr = Lahore site     site_isb = Islamabad site
-- Each site talks to the central AUCTION database over a DATABASE LINK
-- (exactly as it would if it were on another server).
--
-- FRAGMENTATION
--   * USERS_<site>    : primary HORIZONTAL fragment  (WHERE city = site)
--                       + VERTICAL fragment (password hash column NOT copied)
--   * AUCTIONS_<site> : DERIVED HORIZONTAL fragment  (auctions whose SELLER
--                       belongs to that city: semi-join with USERS)
-- ALLOCATION
--   * every fragment is stored at the site where it is used most
-- REPLICATION
--   * CATEGORIES (stable reference data) is fully replicated to every site
--     as a FAST-refreshable materialized view (uses the MV log on CATEGORIES)
-- RECONSTRUCTION / CORRECTNESS
--   * V_AUCTIONS_GLOBAL rebuilds AUCTIONS with UNION ALL over the 3 sites;
--     completeness, disjointness and reconstruction are verified at the end.
-- =====================================================================
SET DEFINE OFF
SET ECHO ON
SET LINESIZE 200
SET PAGESIZE 100

-- ---------------------------------------------------------------------
-- Re-run support: remove objects from a previous run (errors ignored)
-- ---------------------------------------------------------------------
WHENEVER SQLERROR CONTINUE
SET ECHO OFF
SET TERMOUT OFF
DROP VIEW v_auctions_global;
DROP VIEW v_users_global;
DROP DATABASE LINK site_khi_link;
DROP DATABASE LINK site_lhr_link;
DROP DATABASE LINK site_isb_link;
CONNECT site_khi/site123@//localhost:1521/XEPDB1
DROP MATERIALIZED VIEW categories_rep;
DROP TABLE auctions_khi PURGE;
DROP TABLE users_khi PURGE;
DROP DATABASE LINK master_db;
CONNECT site_lhr/site123@//localhost:1521/XEPDB1
DROP MATERIALIZED VIEW categories_rep;
DROP TABLE auctions_lhr PURGE;
DROP TABLE users_lhr PURGE;
DROP DATABASE LINK master_db;
CONNECT site_isb/site123@//localhost:1521/XEPDB1
DROP MATERIALIZED VIEW categories_rep;
DROP TABLE auctions_isb PURGE;
DROP TABLE users_isb PURGE;
DROP DATABASE LINK master_db;
SET TERMOUT ON
SET ECHO ON
WHENEVER SQLERROR EXIT FAILURE

-- ---------------------------------------------------------------------
-- SITE 1 : KARACHI
-- ---------------------------------------------------------------------
CONNECT site_khi/site123@//localhost:1521/XEPDB1
CREATE DATABASE LINK master_db CONNECT TO auction IDENTIFIED BY auction123 USING '//localhost:1521/XEPDB1';

CREATE TABLE users_khi AS
  SELECT user_id, full_name, email, role, phone, city, status, created_at
    FROM users@master_db
   WHERE city = 'KARACHI';
ALTER TABLE users_khi ADD CONSTRAINT pk_users_khi PRIMARY KEY (user_id);

CREATE TABLE auctions_khi AS
  SELECT a.*
    FROM auctions@master_db a
   WHERE a.product_id IN (SELECT p.product_id
                            FROM products@master_db p JOIN users@master_db u ON u.user_id = p.seller_id
                           WHERE u.city = 'KARACHI');
ALTER TABLE auctions_khi ADD CONSTRAINT pk_auctions_khi PRIMARY KEY (auction_id);

CREATE MATERIALIZED VIEW categories_rep
  REFRESH FAST ON DEMAND
  AS SELECT * FROM categories@master_db;

-- ---------------------------------------------------------------------
-- SITE 2 : LAHORE
-- ---------------------------------------------------------------------
CONNECT site_lhr/site123@//localhost:1521/XEPDB1
CREATE DATABASE LINK master_db CONNECT TO auction IDENTIFIED BY auction123 USING '//localhost:1521/XEPDB1';

CREATE TABLE users_lhr AS
  SELECT user_id, full_name, email, role, phone, city, status, created_at
    FROM users@master_db
   WHERE city = 'LAHORE';
ALTER TABLE users_lhr ADD CONSTRAINT pk_users_lhr PRIMARY KEY (user_id);

CREATE TABLE auctions_lhr AS
  SELECT a.*
    FROM auctions@master_db a
   WHERE a.product_id IN (SELECT p.product_id
                            FROM products@master_db p JOIN users@master_db u ON u.user_id = p.seller_id
                           WHERE u.city = 'LAHORE');
ALTER TABLE auctions_lhr ADD CONSTRAINT pk_auctions_lhr PRIMARY KEY (auction_id);

CREATE MATERIALIZED VIEW categories_rep
  REFRESH FAST ON DEMAND
  AS SELECT * FROM categories@master_db;

-- ---------------------------------------------------------------------
-- SITE 3 : ISLAMABAD
-- ---------------------------------------------------------------------
CONNECT site_isb/site123@//localhost:1521/XEPDB1
CREATE DATABASE LINK master_db CONNECT TO auction IDENTIFIED BY auction123 USING '//localhost:1521/XEPDB1';

CREATE TABLE users_isb AS
  SELECT user_id, full_name, email, role, phone, city, status, created_at
    FROM users@master_db
   WHERE city = 'ISLAMABAD';
ALTER TABLE users_isb ADD CONSTRAINT pk_users_isb PRIMARY KEY (user_id);

CREATE TABLE auctions_isb AS
  SELECT a.*
    FROM auctions@master_db a
   WHERE a.product_id IN (SELECT p.product_id
                            FROM products@master_db p JOIN users@master_db u ON u.user_id = p.seller_id
                           WHERE u.city = 'ISLAMABAD');
ALTER TABLE auctions_isb ADD CONSTRAINT pk_auctions_isb PRIMARY KEY (auction_id);

CREATE MATERIALIZED VIEW categories_rep
  REFRESH FAST ON DEMAND
  AS SELECT * FROM categories@master_db;

-- ---------------------------------------------------------------------
-- CENTRAL SITE : links to the three sites + global (reconstructed) views
-- ---------------------------------------------------------------------
CONNECT auction/auction123@//localhost:1521/XEPDB1
CREATE DATABASE LINK site_khi_link CONNECT TO site_khi IDENTIFIED BY site123 USING '//localhost:1521/XEPDB1';
CREATE DATABASE LINK site_lhr_link CONNECT TO site_lhr IDENTIFIED BY site123 USING '//localhost:1521/XEPDB1';
CREATE DATABASE LINK site_isb_link CONNECT TO site_isb IDENTIFIED BY site123 USING '//localhost:1521/XEPDB1';

CREATE OR REPLACE VIEW v_auctions_global AS
  SELECT 'KARACHI'   AS site, a.* FROM auctions_khi@site_khi_link a
  UNION ALL
  SELECT 'LAHORE'    AS site, a.* FROM auctions_lhr@site_lhr_link a
  UNION ALL
  SELECT 'ISLAMABAD' AS site, a.* FROM auctions_isb@site_isb_link a;

CREATE OR REPLACE VIEW v_users_global AS
  SELECT 'KARACHI'   AS site, u.* FROM users_khi@site_khi_link u
  UNION ALL
  SELECT 'LAHORE'    AS site, u.* FROM users_lhr@site_lhr_link u
  UNION ALL
  SELECT 'ISLAMABAD' AS site, u.* FROM users_isb@site_isb_link u;

-- ---------------------------------------------------------------------
-- CORRECTNESS CHECKS OF THE FRAGMENTATION
-- ---------------------------------------------------------------------
PROMPT
PROMPT --- Fragment sizes (allocation per site)
SELECT site, COUNT(*) AS auctions FROM v_auctions_global GROUP BY site ORDER BY site;

PROMPT --- Completeness: rows in AUCTIONS missing from every fragment (expect 0)
SELECT COUNT(*) AS missing_rows FROM (
  SELECT auction_id FROM auctions
  MINUS
  SELECT auction_id FROM v_auctions_global);

PROMPT --- Disjointness: rows stored in more than one fragment (expect 0)
-- (set operators have equal precedence in Oracle, so each INTERSECT is in brackets)
SELECT COUNT(*) AS overlapping_rows FROM (
  (SELECT auction_id FROM auctions_khi@site_khi_link
   INTERSECT
   SELECT auction_id FROM auctions_lhr@site_lhr_link)
  UNION ALL
  (SELECT auction_id FROM auctions_khi@site_khi_link
   INTERSECT
   SELECT auction_id FROM auctions_isb@site_isb_link)
  UNION ALL
  (SELECT auction_id FROM auctions_lhr@site_lhr_link
   INTERSECT
   SELECT auction_id FROM auctions_isb@site_isb_link));

PROMPT --- Reconstruction: original rows vs UNION ALL of fragments (expect equal)
SELECT (SELECT COUNT(*) FROM auctions) AS original_rows,
       (SELECT COUNT(*) FROM v_auctions_global) AS reconstructed_rows
  FROM dual;

PROMPT --- Replicated CATEGORIES at each site
SELECT 'KARACHI' site, COUNT(*) categories FROM categories_rep@site_khi_link UNION ALL
SELECT 'LAHORE',       COUNT(*)            FROM categories_rep@site_lhr_link UNION ALL
SELECT 'ISLAMABAD',    COUNT(*)            FROM categories_rep@site_isb_link;

EXIT
