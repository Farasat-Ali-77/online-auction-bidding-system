# Viva Preparation Notes: Online Auction and Bidding System

DBAM Lab · Fall 2026 · Kanwer Farasat Ali · M. Owais Khan Mughul · M. Saim

Read the whole file once, then study your own part closely. Every answer below matches the actual code, so you can
open the named file and point to the line if the examiner asks.

---

## 1. Before the viva (checklist)

1. Start Oracle (service `OracleServiceXE` and the listener should be running).
2. Optional but recommended: rebuild clean data with `database\setup_database.bat` (about 3 minutes).
   Auction end times are relative to the moment of setup, so a fresh setup gives live auctions with time left.
3. Start the website: `app\run_app.bat`, open http://127.0.0.1:5000.
4. Open SQL Developer with two connections: `auction/auction123` and `system/123`, service name `XEPDB1`.
5. Keep `docs\Project_Report_Online_Auction_System.pdf` open for the diagrams.

| Account | Email | Password |
|--------------------|------------------------------|----------|
| Admin | admin@example.com | admin123 |
| Seller | ali.raza@example.com | pass123 |
| Buyer | ahmed.hassan@example.com | pass123 |
| Blocked buyer (to show refusal) | laiba.hussain@example.com | pass123 |

---

## 2. Suggested 12-minute demo (who does what)

| # | Presenter | What to show | Where |
|----|------------|------------------------------------|--------------------|
| 1 | Saim | Project idea, ER diagram, how the data was generated and loaded | Report fig. 2, `database\data\`, `database\loader\` |
| 2 | Owais | Home page, search, auction page with live countdown | Website |
| 3 | Owais | Buyer logs in, bids too low (rejected), valid bid (accepted) | Website |
| 4 | Owais | Seller adds product and creates a RESERVE auction | Website |
| 5 | Farasat | `AUCTION_PKG.PLACE_BID`: locking, savepoint, validation | `04_auction_pkg.sql` |
| 6 | Farasat | Run `10_transactions_demo.sql` (SAVEPOINT, FOR UPDATE, rejected bids audited) | SQL Developer |
| 7 | Farasat | Run `python tests\concurrency_test.py` (lock wait, no lost update) | Terminal |
| 8 | Owais | Admin closes an auction, winner declared, buyer pays, seller ships, buyer reviews | Website |
| 9 | Farasat | Object types: overriding `DETERMINE_WINNER`, run `14_object_types_demo.sql` | SQL Developer |
| 10 | Saim | Reports: set operators/ROLLUP (`09`), partition pruning + MV (`12`) | SQL Developer / Admin → Reports |
| 11 | Saim | Fragmentation (`11`), Flashback (`backup\flashback_recovery_demo.sql`), Data Pump | SQL Developer / Terminal |
| 12 | Saim | Auditing: Admin → Audit log, then `16_audit_demo.sql` as SYSTEM | Website / SQL Developer |

---

## 3. Kanwer Farasat Ali: database design, PL/SQL, transactions

**Your files:** `01_schema.sql`, `02_audit_triggers.sql`, `03_object_types.sql`, `04_auction_pkg.sql`,
`05_app_pkg.sql`, `10_transactions_demo.sql`, `14_object_types_demo.sql`, `tests\concurrency_test.py`, `app\db.py`.

### Know by heart
- 10 tables: USERS, CATEGORIES, PRODUCTS, AUCTIONS, BIDS, WATCHLIST, PAYMENTS, DELIVERIES, REVIEWS, AUDIT_LOG.
- One product has at most one auction (`UNIQUE product_id` in AUCTIONS).
- `PLACE_BID` steps:
  1. Validate the bidder: exists, is a BUYER, is not BLOCKED.
  2. `SELECT … FOR UPDATE WAIT 10` on the auction row.
  3. Check the bidder is not the seller.
  4. Check the status and time window.
  5. Check the minimum bid.
  6. INSERT the bid, UPDATE the price and count, then COMMIT.
  7. On an error: `ROLLBACK TO sp_before_bid`, audit the attempt, raise.
- The minimum bid is the start price for the first bid. After that it is current price + `min_increment`.
- Fee (`CALCULATE_FEE`):
  - 5% up to Rs 10,000.
  - Rs 500 + 4% of the part above 10,000.
  - Rs 4,100 + 3% of the part above 100,000.
- Seller payout is a VIRTUAL column: `amount - platform_fee`.

### Likely questions
- **Why SELECT … FOR UPDATE?** Two buyers can read the same current price at the same moment and both insert a
  bid ("lost update"). The row lock makes the second session wait until the first commits. It then re-reads the
  new price and is validated against it. The concurrency test proves this: 12 parallel bidders, and BIDS always
  matches `bid_count` and `current_price`.
- **What does WAIT 10 do?** It waits up to 10 seconds for the lock. If the lock is still held, Oracle raises
  ORA-30006, and we turn it into ORA-20016 "Auction is busy, please try again".
- **Why a SAVEPOINT inside place_bid?** If anything fails after the bid insert, `ROLLBACK TO sp_before_bid` undoes
  only the bid's work, not the caller's earlier work. Then the error is raised.
- **Why is AUDIT_PKG.LOG_EVENT an autonomous transaction?** A rejected bid is rolled back, but the attempt must
  still be recorded. `PRAGMA AUTONOMOUS_TRANSACTION` commits the audit row independently. Triggers use `LOG_DML`
  instead, which stays in the same transaction, so an undone change leaves no fake audit row.
- **COMMIT vs ROLLBACK vs SAVEPOINT?** COMMIT makes changes permanent and releases locks. ROLLBACK undoes the whole
  transaction. ROLLBACK TO SAVEPOINT undoes only the work after the savepoint and keeps the transaction open.
- **Isolation level?** Oracle's default READ COMMITTED. Readers never block writers; only the row lock serializes bids.
- **Deadlock possible?** No. A bid locks a single auction row, so there is no lock-ordering cycle.
- **Why store current_price and bid_count (denormalized)?** Listing pages would otherwise aggregate BIDS on every
  request. They are changed only inside PLACE_BID, in the same transaction as the bid insert, so they stay consistent.
- **Normalization?** The schema is in 3NF. The only derived data are those two columns and the virtual
  `seller_payout`.
- **Object type questions:**
  - `AUCTION_TYPE` is NOT INSTANTIABLE NOT FINAL, which means abstract and inheritable.
  - `NORMAL_AUCTION_TYPE` and `RESERVE_AUCTION_TYPE` are subtypes (UNDER).
  - Both **override** `DETERMINE_WINNER`. In a normal auction the highest bid wins; in a reserve auction it wins
    only if it is at least the reserve price.
  - `DECLARE_WINNER` calls `v_obj.determine_winner()` on a parent-type variable. Oracle picks the subtype's method
    at run time: dynamic dispatch, i.e. polymorphism.
- **Method types?**
  - MEMBER (uses SELF): `get_highest_bid`, `is_auction_active`.
  - STATIC (called on the type): `auction_type.format_pkr`.
  - MAP (scalar used for ORDER BY and comparisons): `sort_key`.
  - User-defined CONSTRUCTOR: loads itself from AUCTIONS by id.
  - OVERRIDING: `determine_winner`, `describe`.
  - Generalized invocation `(SELF AS auction_type).describe()` calls the parent's version.
- **MAP vs ORDER method?** A MAP method returns one scalar per object, and Oracle compares those values. An ORDER
  method compares two objects directly. A type may have only one of them.
- **Why GENERATED BY DEFAULT ON NULL identity columns?** SQL*Loader can load explicit ids. After loading, identities
  are moved past the loaded keys with `START WITH LIMIT VALUE`.
- **Why can't bids be updated or deleted?** `TRG_BIDS_IMMUTABLE` raises ORA-20090. The bid history is evidence,
  so it is append-only.

---

## 4. M. Owais Khan Mughul: Flask front end, workflows, integration tests

**Your files:** `app\app.py`, `app\templates\*`, `app\static\style.css`, `app\static\app.js`,
`tests\smoke_test.py`, `tests\workflow_test.py`.

### Know by heart
- **Flow:** browser → Flask route → `db.call_proc("auction_pkg.place_bid", …)` → Oracle.
  Flask holds **no** business rules.
- **Connection pool:** created once with python-oracledb (thin mode, no Oracle client needed). Each request borrows
  a connection (`get_conn`) and returns it at the end (`close_conn` rolls back anything uncommitted).
- **Audit identity:** `get_conn` sets `conn.client_identifier = "<user_id>:<email>"`. The audit triggers read it,
  so AUDIT_LOG shows the web user, not just the database account AUCTION.
- **Errors:** packages raise `ORA-20xxx: message`, and `friendly_error()` extracts the message for the flash box.
- **Roles:** `@login_required(role="BUYER")` and similar return HTTP 403 for a wrong role and redirect to login if
  the user is not logged in.
- **Live price:** `app.js` polls `/api/auction/<id>` every 5 seconds (JSON) and updates the price and bid list. The
  countdown is computed in the browser from the `data-end` attribute.
- **Pages by role:**
  - Public: home/search, auction, seller profile, register, login.
  - Buyer: bid, watchlist, dashboard, pay, review.
  - Seller: products, create auction, cancel, deliveries.
  - Admin: dashboard, users, auctions, 12 reports, audit log.

### Likely questions
- **How do you prevent SQL injection?** Every query uses bind variables (`:id`, `:q`); no SQL is built from user
  text. The admin reports are fixed SQL strings in the `REPORTS` dictionary.
- **How are passwords stored?** Werkzeug `generate_password_hash` gives a salted, iterated hash, checked with
  `check_password_hash`. The plain password is never stored or logged, and the audit trigger never logs the hash.
- **What if JavaScript is disabled or the user edits the minimum in the browser?** Nothing breaks. The browser's
  `min` attribute is only convenience. PLACE_BID re-validates in the database (screenshot 12 shows the
  server rejecting a low bid).
- **Why not WebSockets?** They were out of scope in the proposal. Polling every 5 s is simple and enough for a demo.
- **What happens on a double click on "Place bid"?** The second request is validated against the new price and
  rejected (same amount = too low). The concurrency test proves only one is accepted.
- **Where do the product photos come from?** `PRODUCTS.IMAGE_URL` holds a link to a Wikimedia Commons image.
  The `thumb()` macro in `_macros.html` shows it with `loading="lazy"`; if the image cannot load (no internet),
  `onerror` swaps it for the category icon, so the page never shows a broken image.
- **Session security?** Flask signs the session cookie with `secret_key` (set `AUCTION_SECRET_KEY` in production).
  Honest limitation: there are no CSRF tokens. In production we would add Flask-WTF CSRF protection.
- **What do the tests do?**
  - `smoke_test.py` opens all 37 pages as anonymous, buyer, seller and admin, and expects 200/302/403.
  - `workflow_test.py` runs 23 steps through the Flask test client: create product → reserve rules → bids →
    close → pay → ship → deliver → review, with every negative case.

---

## 5. M. Saim: reports, sample data, DBA concept demos, backup

**Your files:** `data\generate_sample_data.py`, `loader\*.ctl`, `06_views_mview_jobs.sql`, `08_post_load.sql`,
`09_reports_queries.sql`, `11_fragmentation_replication.sql`, `12_partitioning_mview_demo.sql`,
`13_unified_audit_system.sql`, `15_data_extraction.sql`, `16_audit_demo.sql`, `17_schema_overview.sql`, `backup\*`.

### Know by heart
- **Sample data** (fixed random seed, so it is repeatable):
  - 35 users: 1 admin, 10 sellers, 24 buyers, one of them blocked.
  - 70 products, 62 auctions, 295 historical bids over June–December 2026.
  - Every product has a photo URL: `data\find_product_images.py` looked up a Wikipedia article for each product
    and saved its Wikimedia Commons image in `data\product_images.csv`; the generator merges it into
    `products.csv`, and `products.ctl` loads it (`image_url CHAR(400) NULLIF image_url = BLANKS`).
- **Loading:** `sqlldr` with control files (`SKIP=1` header, date masks, `NULLIF … = BLANKS` for empty reserve
  prices). Triggers are disabled during the bulk load, and one BULK_LOAD audit row is written afterwards.
- **After loading** (`08_post_load.sql`): historical auctions are closed **through AUCTION_PKG**, so winners and
  payments come from the real logic. Payments, deliveries and reviews are then simulated through APP_PKG.

### Likely questions
- **UNION vs UNION ALL?** UNION removes duplicates (sort/hash); UNION ALL keeps every row and is faster.
- **INTERSECT, MINUS?** INTERSECT returns rows in both results. MINUS returns rows in the first but not the
  second (for example, buyers who never bid).
- **Rules for set operators:**
  - Same number of columns and compatible types.
  - Column names come from the first query.
  - ORDER BY only at the end.
  - All four have equal precedence and run left to right, so we use parentheses.
- **Correlated subquery?** The inner query refers to the outer row and runs once per outer row (EXISTS / NOT EXISTS
  in 3b/3c).
- **ROLLUP vs CUBE vs GROUPING SETS?**
  - ROLLUP(a,b) gives (a,b), (a) and the grand total: hierarchical subtotals.
  - CUBE gives every combination.
  - GROUPING SETS lists exactly the groupings you want.
  - `GROUPING(col)` = 1 marks a subtotal row.
- **Partitioning:**
  - BIDS is RANGE partitioned on `bid_time` with `INTERVAL (NUMTOYMINTERVAL(1,'MONTH'))`, so Oracle creates a new
    monthly partition automatically.
  - **Pruning:** a query for one month reads one partition (`PARTITION RANGE SINGLE` in the plan).
  - **Local indexes** are partitioned like the table, so dropping an old month does not invalidate them.
- **Materialized view:** `MV_AUCTION_STATS` stores pre-computed statistics per category and month. It is
  `REFRESH COMPLETE ON DEMAND`, refreshed by a DBMS_SCHEDULER job every 15 minutes and by the admin button.
  - Why not FAST refresh? The query has joins, CASE expressions and AVG, which is not fast-refreshable; and the
    data is small.
  - The MV log is on CATEGORIES because the site replicas of CATEGORIES *are* fast-refreshed.
- **Fragmentation:**
  - Primary horizontal: USERS by city.
  - Derived horizontal: AUCTIONS by the seller's city (a semi-join with USERS).
  - Vertical: the site copy of USERS has no `password_hash`, and the key is kept so the table can be rebuilt.
  - Allocation: each fragment lives at the site that uses it.
  - Replication: CATEGORIES (read-mostly) is copied to every site.
  - Correctness, all proven by the script:
    - Completeness: MINUS returns 0 rows.
    - Disjointness: INTERSECT returns 0 rows.
    - Reconstruction: the UNION ALL count equals the original.
  - Sites are schemas in the same XE database, linked by **database links**, exactly as separate servers would be.
- **Backup and recovery:**
  - *Logical* backup = Data Pump (`expdp`/`impdp`): objects plus data, portable. We restore into a different
    schema (`remap_schema`) and compare row counts.
  - *Physical* backup = RMAN (data files). Our XE runs in NOARCHIVELOG mode, so only a consistent (cold) backup is
    possible: shut down, mount, back up. Hot backups need ARCHIVELOG mode.
  - *Flashback* uses UNDO data (undo_retention = 900 s). Flashback Query reads old data; FLASHBACK TABLE … TO
    TIMESTAMP needs ROW MOVEMENT; FLASHBACK TABLE … TO BEFORE DROP restores from the recycle bin.
- **Auditing:**
  - Application level: triggers plus AUDIT_PKG write AUDIT_LOG (who, what, when, details).
  - Database level: Unified Auditing policies:
    - `AUCTION_SENSITIVE_POL` records UPDATE/DELETE on sensitive tables by anyone, even a DBA, even if rolled back.
    - `AUCTION_DDL_POL` records DDL done by AUCTION.
  - Query `UNIFIED_AUDIT_TRAIL` as SYSTEM.
- **Data extraction:**
  - SQL*Plus `SET MARKUP CSV ON` with SPOOL writes CSV files (password hashes are never exported).
  - `JSON_OBJECT`/`JSON_ARRAYAGG` build nested JSON.
  - Data Pump with a `QUERY` filter exports only closed auctions.

---

## 6. Questions anyone may get

- **Why Oracle 21c XE and not 19c?** It is the installed version. Every feature used exists in 19c too, and the
  scripts run unchanged.
- **Where is the business logic?** In the database (packages, types, triggers, constraints). It works the same from
  the website, SQL Developer or any other client.
- **How is the winner chosen?**
  1. The scheduler job runs `AUCTION_PKG.RUN_SCHEDULED_CLOSE` every minute.
  2. For each ended auction it builds the right object (normal or reserve) and calls `determine_winner()`.
  3. It records SOLD, RESERVE_NOT_MET or NO_BIDS.
  4. For a sale, it inserts a PENDING payment with the fee.
- **How do you rebuild everything?** Run `database\setup_database.bat`. It creates users, schema, packages and
  data, loads data, builds fragments and enables auditing, then checks that no object is invalid.
- **AI use?** Allowed by the course policy and acknowledged in the report. Be ready to explain any file you present.

## 7. Error codes (from the packages)

| Code | Meaning |
|------------|--------------------------------------------------------|
| -20001 | Auction not found |
| -20002 | Not your product / auction |
| -20003 | Invalid auction data (prices, times, reserve < start, type) |
| -20004 | Product already has an auction |
| -20010 | User does not exist |
| -20011 | Only buyers can bid |
| -20012 | Account is blocked |
| -20013 | Cannot bid on your own auction |
| -20014 | Auction not active (not started / ended / closed) |
| -20015 | Bid too low (message shows the minimum) |
| -20016 | Auction busy (lock wait timed out) |
| -20020 | Close/cancel not allowed (already closed, has bids, not ended) |
| -20030 … -20034 | Registration and product rules (seller only, valid email, duplicate email, product locked after bids) |
| -20040 … -20044 | Payment and delivery rules (owner only, already paid, address required, PENDING → SHIPPED → DELIVERED) |
| -20050 … -20052 | Review rules (winner only, after payment, once) |
| -20060, -20061 | Admin rights required; admin cannot block themself |
| -20090 | Bid history is read-only (trigger) |

## 8. If something goes wrong during the demo

- **Website error "ORA-12541 / cannot connect":** Oracle or the listener is not running. Start
  `OracleServiceXE` and `OracleOraDB21Home1TNSListener` in Services.
- **No active auctions left:** run `database\setup_database.bat` again (end times are relative to setup time).
- **An auction does not close:** the scheduler job runs every minute. Admin dashboard → "Run closing job now" forces it.
- **A demo script stops with an error:** every script can be re-run; they clean up after themselves.
