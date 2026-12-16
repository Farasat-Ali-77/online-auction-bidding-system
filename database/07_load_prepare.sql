-- =====================================================================
-- 07_load_prepare.sql      Run as: AUCTION   (before SQL*Loader)
-- 1. Inserts the reference data (categories).
-- 2. Disables the row-level triggers for the bulk load, a normal DBA
--    practice: historical rows are loaded as they are and one summary
--    audit entry is written afterwards instead of hundreds of rows.
-- =====================================================================
SET DEFINE OFF
SET ECHO ON
WHENEVER SQLERROR EXIT FAILURE

INSERT INTO categories (category_id, name, description) VALUES (1,  'Electronics',            'TVs, audio, cameras, consoles and gadgets');
INSERT INTO categories (category_id, name, description) VALUES (2,  'Mobile Phones',          'Smartphones and accessories');
INSERT INTO categories (category_id, name, description) VALUES (3,  'Computers & Laptops',    'Laptops, desktops, monitors and peripherals');
INSERT INTO categories (category_id, name, description) VALUES (4,  'Vehicles',               'Cars, motorcycles and scooters');
INSERT INTO categories (category_id, name, description) VALUES (5,  'Watches & Jewellery',    'Watches, gold and fashion jewellery');
INSERT INTO categories (category_id, name, description) VALUES (6,  'Home & Furniture',       'Furniture, appliances and decor');
INSERT INTO categories (category_id, name, description) VALUES (7,  'Fashion',                'Clothing, shoes and accessories');
INSERT INTO categories (category_id, name, description) VALUES (8,  'Collectibles & Art',     'Antiques, art, memorabilia and coins');
INSERT INTO categories (category_id, name, description) VALUES (9,  'Sports & Fitness',       'Sports equipment and fitness machines');
INSERT INTO categories (category_id, name, description) VALUES (10, 'Books',                  'Books, rare prints and e-readers');
COMMIT;

ALTER TABLE users    DISABLE ALL TRIGGERS;
ALTER TABLE products DISABLE ALL TRIGGERS;
ALTER TABLE auctions DISABLE ALL TRIGGERS;
ALTER TABLE bids     DISABLE ALL TRIGGERS;

PROMPT === Categories inserted, triggers disabled for bulk load ===
EXIT
