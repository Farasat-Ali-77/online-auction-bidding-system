-- SQL*Loader control file: sample users (buyers, sellers, admin)
-- run from the database folder:  sqlldr auction/auction123@//localhost:1521/XEPDB1 control=loader\users.ctl data=data\users.csv
OPTIONS (SKIP=1, ERRORS=10)
LOAD DATA
CHARACTERSET UTF8
APPEND INTO TABLE users
FIELDS TERMINATED BY ',' OPTIONALLY ENCLOSED BY '"'
TRAILING NULLCOLS
( user_id,
  full_name,
  email,
  password_hash,
  role,
  phone,
  city,
  status,
  created_at  DATE "YYYY-MM-DD HH24:MI:SS"
)
