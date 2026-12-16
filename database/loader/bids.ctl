-- SQL*Loader control file: historical bids
-- Rows go automatically into the monthly INTERVAL partitions of BIDS.
OPTIONS (SKIP=1, ERRORS=10)
LOAD DATA
CHARACTERSET UTF8
APPEND INTO TABLE bids
FIELDS TERMINATED BY ',' OPTIONALLY ENCLOSED BY '"'
TRAILING NULLCOLS
( bid_id,
  auction_id,
  bidder_id,
  bid_amount,
  bid_time        DATE "YYYY-MM-DD HH24:MI:SS"
)
