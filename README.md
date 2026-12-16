# Online Auction and Bidding System

DBAM Lab project, Bahria University, Fall 2026 (BS IT, 7th semester).
Team: Kanwer Farasat Ali, M. Owais Khan Mughul, M. Saim.

An auction website on Oracle Database. Sellers list products and run timed auctions (normal or with a reserve
price), and buyers bid. The database validates every bid under a row lock, picks the winner when the auction ends,
and records payment, delivery, reviews and a full audit trail. All business rules live in PL/SQL packages, object
types, triggers and constraints. The Flask website only calls them.

## Requirements

- Oracle Database 21c XE (19c also works) with the pluggable database `XEPDB1`, SYSTEM password known
- Python 3.10 or newer (Flask and python-oracledb are installed by `run_app.bat`)
- `sqlplus` and `sqlldr` on the PATH (they come with Oracle)

## Quick start

```bat
database\setup_database.bat 123      REM 123 = SYSTEM password; builds everything in about 3 minutes
app\run_app.bat                      REM then open http://127.0.0.1:5000
```

`setup_database.bat` can be re-run at any time. Each run:
- Drops and recreates the schemas.
- Generates and loads fresh sample data (auction times are relative to now). Every product gets a
  photograph URL from `database/data/product_images.csv` (Wikimedia Commons images, found with
  `database/data/find_product_images.py`). The photos need an internet connection; without one the site
  shows the category icon instead.
- Builds the distributed sites and enables auditing.
- Recompiles the schema and lists any invalid objects at the end (normally "no rows selected").

| Role | Email | Password |
|---|---|---|
| Administrator | admin@example.com | admin123 |
| Seller | ali.raza@example.com | pass123 |
| Buyer | ahmed.hassan@example.com | pass123 |

Database accounts:
- `auction/auction123`: application schema.
- `site_khi`, `site_lhr`, `site_isb` with password `site123`: simulated distributed sites.

## Tests

```bat
python tests\smoke_test.py         REM every page for every role
python tests\workflow_test.py      REM 23-step end-to-end auction workflow
python tests\concurrency_test.py   REM simultaneous bids, lock waits, 12 parallel bidders
```

## Course concepts and where they are

| Concept (from the proposal) | Files |
|---|---|
| Set operators and subqueries | `database/09_reports_queries.sql` (sections 1-3), Admin → Reports |
| Fragmentation, allocation, replication | `database/11_fragmentation_replication.sql` |
| Data extraction | `database/15_data_extraction.sql`, `database/backup/export_closed_auctions.*` |
| Data loading | `database/data/generate_sample_data.py`, `database/loader/*.ctl` |
| Summarized SQL | `database/09_reports_queries.sql` (section 4), `database/06_views_mview_jobs.sql` |
| Backup and recovery | `database/backup/` (Data Pump export/import, Flashback, RMAN script) |
| Partitioning and materialized view | `database/01_schema.sql` (BIDS), `database/12_partitioning_mview_demo.sql` |
| PL/SQL packages | `database/04_auction_pkg.sql`, `database/05_app_pkg.sql`, `database/02_audit_triggers.sql` |
| Object type with member methods | `database/03_object_types.sql`, `database/14_object_types_demo.sql` |
| Inheritance and overriding | same files: `NORMAL_AUCTION_TYPE` / `RESERVE_AUCTION_TYPE` override `DETERMINE_WINNER` |
| Types of methods | member, static, map, constructor, overriding: `database/03_object_types.sql` |
| Transactions (COMMIT, ROLLBACK, SAVEPOINT, FOR UPDATE) | `AUCTION_PKG.PLACE_BID`, `database/10_transactions_demo.sql`, `tests/concurrency_test.py` |
| Auditing | `database/02_audit_triggers.sql`, `database/13_unified_audit_system.sql`, `database/16_audit_demo.sql` |

Run the demonstration scripts in SQL Developer (F5, Run Script) or SQL*Plus:
- Connect as `auction/auction123@//localhost:1521/XEPDB1` for most scripts.
- Connect as SYSTEM for `13_unified_audit_system.sql` and `16_audit_demo.sql`.

The RMAN script (`database/backup/rman_backup.rman`) shuts the database down for a consistent backup, because XE
runs in NOARCHIVELOG mode. Run it only when that is acceptable; see `database/backup/rman_restore_notes.txt`.

## Folders

```
app/        Flask application (app.py, db.py, templates, static)
database/   SQL scripts 00-17 and 99, setup_database.bat, data generator, SQL*Loader files, backup scripts
tests/      smoke, workflow and concurrency tests
docs/       project report (.docx and .pdf), viva notes, screenshots, and the tools that produced them
```

## Documentation

- `docs/Project_Report_Online_Auction_System.docx` (and `.pdf`): the project report, built on the
  department template (`docs/template/Project_Report_Template.docx`). Rebuild it with
  `python docs/tools/build_template_report.py`, then run
  `powershell -ExecutionPolicy Bypass -File docs\tools\finalize_report.ps1`
  (Word fills in the table of contents and exports the PDF). The GitHub link in section 14 is set by
  `GITHUB_URL` near the top of `build_template_report.py`.
- Diagrams: `python docs/tools/make_uml_diagrams.py` (use case, activity, sequence, state, class) and
  `python docs/tools/make_product_gallery.py` (photo galleries), saved in `docs/screenshots/design/`.
- `docs/VIVA_NOTES.md` (and `Viva_Notes.docx`): demo plan and likely questions for each member.
- Screenshots: `python docs/tools/take_web_screenshots.py` (website running) and
  `python docs/tools/make_console_screenshots.py` (database scripts and tests).
