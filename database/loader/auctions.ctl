-- SQL*Loader control file: auctions (historical + current)
OPTIONS (SKIP=1, ERRORS=10)
LOAD DATA
CHARACTERSET UTF8
APPEND INTO TABLE auctions
FIELDS TERMINATED BY ',' OPTIONALLY ENCLOSED BY '"'
TRAILING NULLCOLS
( auction_id,
  product_id,
  auction_type,
  start_price,
  reserve_price   NULLIF reserve_price = BLANKS,
  min_increment,
  current_price,
  bid_count,
  start_time      DATE "YYYY-MM-DD HH24:MI:SS",
  end_time        DATE "YYYY-MM-DD HH24:MI:SS",
  status,
  created_at      DATE "YYYY-MM-DD HH24:MI:SS"
)
