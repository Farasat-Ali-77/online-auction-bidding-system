"""
Database access layer for the Flask app (python-oracledb, thin mode).

* One connection POOL for the whole app.
* Every request borrows a connection and sets CLIENT_IDENTIFIER to
  "<user_id>:<email>", so triggers / AUDIT_PKG record the real web user.
* All business rules (bid validation, locking, winner selection, payments)
  run inside Oracle packages; Python only calls them and shows the result.
"""
import os
import re

import oracledb
from flask import g, session

DB_USER = os.environ.get("AUCTION_DB_USER", "auction")
DB_PASSWORD = os.environ.get("AUCTION_DB_PASSWORD", "auction123")
DB_DSN = os.environ.get("AUCTION_DB_DSN", "localhost:1521/XEPDB1")

_pool = None


def init_pool():
    global _pool
    if _pool is None:
        _pool = oracledb.create_pool(user=DB_USER, password=DB_PASSWORD, dsn=DB_DSN,
                                     min=2, max=10, increment=1)
    return _pool


def get_conn():
    """Connection for the current request (borrowed from the pool once)."""
    if "db" not in g:
        conn = init_pool().acquire()
        user = session.get("user")
        conn.client_identifier = f"{user['id']}:{user['email']}" if user else "anonymous:web"
        conn.module = "auction-web"
        g.db = conn
    return g.db


def close_conn(_exc=None):
    conn = g.pop("db", None)
    if conn is not None:
        try:
            conn.rollback()          # never leave an open transaction in the pool
        finally:
            init_pool().release(conn)


def _rows_to_dicts(cursor):
    cols = [d[0].lower() for d in cursor.description]
    return [dict(zip(cols, row)) for row in cursor.fetchall()]


def query(sql, params=None):
    with get_conn().cursor() as cur:
        cur.execute(sql, params or {})
        return _rows_to_dicts(cur)


def query_one(sql, params=None):
    rows = query(sql, params)
    return rows[0] if rows else None


def scalar(sql, params=None):
    with get_conn().cursor() as cur:
        cur.execute(sql, params or {})
        row = cur.fetchone()
        return row[0] if row else None


def execute(sql, params=None, commit=True):
    conn = get_conn()
    with conn.cursor() as cur:
        cur.execute(sql, params or {})
        n = cur.rowcount
    if commit:
        conn.commit()
    return n


def call_proc(name, args, out_types=()):
    """
    Call a stored procedure. `args` are the IN parameters; `out_types` lists the
    Python types of trailing OUT parameters. Returns the OUT values as a list.
    (The packages COMMIT themselves.)
    """
    with get_conn().cursor() as cur:
        outs = [cur.var(t) for t in out_types]
        cur.callproc(name, list(args) + outs)
        return [o.getvalue() for o in outs]


def call_func(name, return_type, args):
    with get_conn().cursor() as cur:
        return cur.callfunc(name, return_type, list(args))


_ORA_APP_ERR = re.compile(r"ORA-20\d{3}: (.*?)(?:\nORA-|$)", re.S)


def friendly_error(exc):
    """Turn ORA-20xxx errors raised by RAISE_APPLICATION_ERROR into plain text."""
    text = str(exc)
    m = _ORA_APP_ERR.search(text)
    if m:
        return m.group(1).strip()
    if "ORA-00001" in text:
        return "This record already exists."
    if "ORA-02290" in text:
        return "Some values are not allowed (check constraint failed)."
    if "ORA-02291" in text:
        return "A related record does not exist."
    return "Database error: " + text.splitlines()[0]
