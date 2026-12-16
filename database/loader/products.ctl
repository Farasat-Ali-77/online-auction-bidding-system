-- SQL*Loader control file: product listings
OPTIONS (SKIP=1, ERRORS=10)
LOAD DATA
CHARACTERSET UTF8
APPEND INTO TABLE products
FIELDS TERMINATED BY ',' OPTIONALLY ENCLOSED BY '"'
TRAILING NULLCOLS
( product_id,
  seller_id,
  category_id,
  name,
  description     CHAR(2000),
  item_condition,
  image_url       CHAR(400) NULLIF image_url = BLANKS,
  status,
  created_at      DATE "YYYY-MM-DD HH24:MI:SS"
)
