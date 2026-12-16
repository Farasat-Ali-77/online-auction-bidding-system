"""
Runs the SQL demo scripts in SQL*Plus (with the SQL echoed), the backup
batch files and the Python tests, and saves their REAL console output as
terminal-style PNG images in docs/screenshots/sql and docs/screenshots/tests.
The raw text output is also kept (docs/screenshots/*/txt) for the report.

    python docs/tools/make_console_screenshots.py
"""
import glob
import html
import os
import re
import subprocess
import sys

from playwright.sync_api import sync_playwright

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DBDIR = os.path.join(ROOT, "database")
SHOTS = os.path.join(ROOT, "docs", "screenshots")
APP = "auction/auction123@//localhost:1521/XEPDB1"
SYS = "system/123@//localhost:1521/XEPDB1"
MAX_LINES = 62
WRAP = 118          # longer lines are wrapped so images stay readable when printed

SQL_JOBS = [  # (script, connect string, label)
    ("17_schema_overview.sql", APP, "auction@XEPDB1"),
    ("09_reports_queries.sql", APP, "auction@XEPDB1"),
    ("10_transactions_demo.sql", APP, "auction@XEPDB1"),
    ("11_fragmentation_replication.sql", APP, "auction@XEPDB1"),
    ("12_partitioning_mview_demo.sql", APP, "auction@XEPDB1"),
    ("14_object_types_demo.sql", APP, "auction@XEPDB1"),
    ("15_data_extraction.sql", APP, "auction@XEPDB1"),
    ("backup/flashback_recovery_demo.sql", APP, "auction@XEPDB1"),
    ("16_audit_demo.sql", SYS, "system@XEPDB1"),
]
CMD_JOBS = [  # (command, working dir, title, folder)
    (["cmd", "/c", os.path.join(DBDIR, "backup", "export_schema.bat")], os.path.join(DBDIR, "backup"), "backup\\export_schema.bat  (Data Pump EXPORT)", "sql"),
    (["cmd", "/c", os.path.join(DBDIR, "backup", "import_restore.bat")], os.path.join(DBDIR, "backup"), "backup\\import_restore.bat  (Data Pump IMPORT + verify)", "sql"),
    (["cmd", "/c", os.path.join(DBDIR, "backup", "export_closed_auctions.bat")], os.path.join(DBDIR, "backup"), "backup\\export_closed_auctions.bat  (filtered extraction)", "sql"),
    ([sys.executable, "-c", "import glob,os\nfor f in sorted(glob.glob('database/exports/*')):\n"
      "    print(f'=== {f}  ({os.path.getsize(f):,} bytes)')\n"
      "    print(''.join(open(f,encoding='utf-8').readlines()[:7])[:1400])"],
     ROOT, "Data extraction results: database\\exports (CSV + JSON written by 15_data_extraction.sql)", "sql"),
    ([sys.executable, "tests/smoke_test.py"], ROOT, "python tests\\smoke_test.py", "tests"),
    ([sys.executable, "tests/workflow_test.py"], ROOT, "python tests\\workflow_test.py", "tests"),
    ([sys.executable, "tests/concurrency_test.py"], ROOT, "python tests\\concurrency_test.py", "tests"),
]
SQLLDR_LOGS = ["load_users.log", "load_products.log", "load_auctions.log", "load_bids.log"]

NOISE = re.compile(r"^(PROMPT\b|SET |COLUMN |VARIABLE |SPOOL |HOST |EXIT\b|WHENEVER |@|-- |--$|--=|-- -)", re.I)

CSS = """
body{margin:0;background:#1e1e1e;font-family:Consolas,'Cascadia Mono','Courier New',monospace}
.win{margin:0;border:1px solid #3c3c3c;display:inline-block;min-width:740px}
.bar{background:#2d2d30;color:#ccc;font:13px 'Segoe UI',sans-serif;padding:7px 12px;display:flex;gap:8px;align-items:center}
.dot{width:11px;height:11px;border-radius:50%;display:inline-block}
pre{margin:0;padding:12px 14px;color:#d4d4d4;font-size:13px;line-height:1.38;white-space:pre}
.hd{color:#4fc1ff;font-weight:bold}.ok{color:#6a9955}.err{color:#f48771}.sql{color:#dcdcaa}.num{color:#b5cea8}
"""


def colorize(line):
    e = html.escape(line)
    if re.match(r"^\s*(=+|-{3,}|\d+[a-z]?\.|[A-E]\.|===|TEST \d|\[(PASS|FAIL)\])", line) or line.isupper() and len(line) > 3 and "  " not in line:
        cls = "hd"
    elif re.search(r"PASS|ACCEPTED|successfully|completed|ALL .*(OK|PASSED)|\bOK\b", line):
        cls = "ok"
    elif re.search(r"ORA-|REJECTED|FAIL|ERROR|blocked|!!!", line):
        cls = "err"
    elif re.match(r"^\s*(SELECT|FROM|WHERE|AND|OR|GROUP|ORDER|HAVING|UNION|INTERSECT|MINUS|INSERT|UPDATE|DELETE|"
                  r"BEGIN|END;|DECLARE|EXPLAIN|ALTER|CREATE|DROP|FLASHBACK|EXEC|JOIN|LEFT|SUM|COUNT|WITH|"
                  r"ROLLBACK|COMMIT|SAVEPOINT|VALUES|CASE|  [a-z_]+\(|\s+[A-Za-z_]+ =>)", line, re.I):
        cls = "sql"
    else:
        return e
    return f'<span class="{cls}">{e}</span>'


def clean_sql_output(text):
    out, prev_blank = [], False
    for raw in text.replace("\r", "").split("\n"):
        line = raw.expandtabs(8).rstrip()
        if NOISE.match(line.strip()):
            continue
        blank = not line.strip()
        if blank and prev_blank:
            continue
        out.append(line)
        prev_blank = blank
    while out and not out[0].strip():
        out.pop(0)
    return out


def wrap(lines):
    out = []
    for l in lines:
        while len(l) > WRAP:
            out.append(l[:WRAP])
            l = "    " + l[WRAP:]
        out.append(l)
    return out


def clear_old(name, folder):
    for f in glob.glob(os.path.join(SHOTS, folder, f"{name}_[0-9][0-9].png")):
        os.remove(f)


def chunks(lines):
    """Split at section headers / sub-headings, then pack into images of <= MAX_LINES."""
    lines = wrap(lines)
    parts, cur = [], []
    for i, line in enumerate(lines):
        bar = lambda k: 0 <= k < len(lines) and re.match(r"^=+$", lines[k].strip()) is not None
        is_head = bar(i) and bar(i + 2)                 # opening line of a ==== / title / ==== banner
        is_sub = (re.match(r"^\s*(\d+[a-g]\.|[A-E]\.|[A-E] \+ [A-E]\.|--- [A-Za-z]|=== [A-Za-z]|TEST \d)", line)
                  and not bar(i - 1) and not bar(i))     # bars only start a banner (is_head)
        if (is_head or is_sub) and cur:
            parts.append(cur)
            cur = []
        cur.append(line)
    if cur:
        parts.append(cur)
    packed, cur = [], []
    for p in parts:
        while len(p) > MAX_LINES + 6:          # very long block: split at a blank line, keep short tails
            if cur:
                packed.append(cur)
                cur = []
            cut = max([k for k in range(40, MAX_LINES) if not p[k].strip()], default=MAX_LINES - 1) + 1
            packed.append(p[:cut])
            p = p[cut:]
        if cur and len(cur) + len(p) > MAX_LINES:
            packed.append(cur)
            cur = []
        cur += p
    if cur:
        packed.append(cur)
    return [c for c in packed if any(x.strip() for x in c)]


def render(page, lines, title, path):
    body = "\n".join(colorize(l) for l in lines)
    page.set_content(f"""<html><head><style>{CSS}</style></head><body><div class="win">
      <div class="bar"><span class="dot" style="background:#ff5f56"></span><span class="dot" style="background:#ffbd2e"></span>
      <span class="dot" style="background:#27c93f"></span>&nbsp;{html.escape(title)}</div><pre>{body}</pre></div></body></html>""")
    page.set_viewport_size({"width": 1800, "height": 200})
    page.locator(".win").screenshot(path=path)


def run_sql(script, conn):
    # not "-s": silent mode suppresses ECHO. Script is fed on stdin so its SQL is echoed.
    feed = f'SET ECHO ON\nSET SQLPROMPT ""\nSET SQLNUMBER OFF\n@"{os.path.join(DBDIR, script)}"\nEXIT\n'
    r = subprocess.run(["sqlplus", "-L", conn], input=feed, cwd=DBDIR, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    out = r.stdout
    if "SQL>" in out:                        # drop the login banner
        out = out[out.index("SQL>"):]
    out = re.sub(r"(SQL> ?)+", "", out)
    out = out.split("Disconnected from Oracle")[0]
    return out


def main():
    for d in ("sql", "tests", "txt"):
        os.makedirs(os.path.join(SHOTS, d), exist_ok=True)
    only = sys.argv[1:]
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge", headless=True)
        page = browser.new_page(viewport={"width": 1200, "height": 400}, device_scale_factor=2)

        # SQL*Loader logs (from the last setup run)
        if not only or "sqlldr" in only:
            text = []
            for log in SQLLDR_LOGS:
                with open(os.path.join(DBDIR, "logs", log), encoding="utf-8", errors="replace") as f:
                    lines = f.read().splitlines()
                keep = [l for l in lines if re.search(r"Control File|Data File|Table |Rows successfully|not loaded|"
                                                      r"Elapsed|Total logical|Column Name|^[A-Z_]+ +(FIRST|NEXT)", l)]
                text += [f"--- {log} ---"] + keep + [""]
            clear_old("sqlldr_load_logs", "sql")
            for i, c in enumerate(chunks([l.expandtabs(8) for l in text]), 1):
                render(page, c, "SQL*Loader - sample data loading (database\\logs\\load_*.log)",
                       os.path.join(SHOTS, "sql", f"sqlldr_load_logs_{i:02d}.png"))
                print(f"saved sqlldr_load_logs_{i:02d}.png")

        for script, conn, label in SQL_JOBS:
            name = os.path.splitext(os.path.basename(script))[0]
            if only and name not in only:
                continue
            out = run_sql(script, conn)
            with open(os.path.join(SHOTS, "txt", name + ".txt"), "w", encoding="utf-8") as f:
                f.write(out)
            clear_old(name, "sql")
            for i, c in enumerate(chunks(clean_sql_output(out)), 1):
                fn = f"{name}_{i:02d}.png"
                render(page, c, f"SQL*Plus  {label}  -  {script}", os.path.join(SHOTS, "sql", fn))
                print("saved", fn)

        for cmd, cwd, title, folder in CMD_JOBS:
            name = ("extraction_results" if cmd[1] == "-c" else
                    re.sub(r"\W+", "_", os.path.basename(cmd[-1]).replace(".py", "").replace(".bat", "")))
            if only and name not in only:
                continue
            r = subprocess.run(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                               encoding="utf-8", errors="replace")
            out = r.stdout.replace("\r", "")
            lines = [l.expandtabs(8).rstrip() for l in out.split("\n")]
            lines = [l for l in lines if l.strip() and not l.startswith("Processing object type")]
            with open(os.path.join(SHOTS, "txt", name + ".txt"), "w", encoding="utf-8") as f:
                f.write(out)
            clear_old(name, folder)
            for i, c in enumerate(chunks(lines), 1):
                fn = f"{name}_{i:02d}.png"
                render(page, c, title, os.path.join(SHOTS, folder, fn))
                print("saved", fn)
        browser.close()


if __name__ == "__main__":
    main()
