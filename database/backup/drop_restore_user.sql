-- removes the AUCTION_RESTORE copy from a previous restore test (if it exists)
SET FEEDBACK OFF
BEGIN
  EXECUTE IMMEDIATE 'DROP USER auction_restore CASCADE';
EXCEPTION
  WHEN OTHERS THEN
    IF SQLCODE != -1918 THEN RAISE; END IF;   -- ORA-01918: user does not exist
END;
/
EXIT
