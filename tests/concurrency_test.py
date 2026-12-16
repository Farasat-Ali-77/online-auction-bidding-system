"""
CONCURRENCY TEST for AUCTION_PKG.PLACE_BID  (SELECT ... FOR UPDATE)

Test 1 - "same price race": two buyers in two separate database sessions
         submit the SAME bid at the SAME moment. Exactly one must be accepted;
         the other must be rejected because the price it saw is outdated.
Test 2 - "lock wait": session A locks the auction row; session B's bid
         waits until A finishes, then is validated against the NEW price.
Test 3 - "stress": 12 buyers bid simultaneously with different amounts.
         Afterwards AUCTIONS.CURRENT_PRICE / BID_COUNT must exactly match the
         BIDS table (no lost update) and every accepted bid must be higher
         than the bid accepted before it.

    python tests/concurrency_test.py
"""
import threading
import time

import oracledb

DSN = "localhost:1521/XEPDB1"
USER, PWD = "auction", "auction123"
failures = 0


def connect(tag):
    c = oracledb.connect(user=USER, password=PWD, dsn=DSN)
    c.client_identifier = f"concurrency-test:{tag}"
    return c


def check(msg, cond):
    global failures
    failures += 0 if cond else 1
    print(f"  [{'PASS' if cond else 'FAIL'}] {msg}")


def state(cur, aid):
    cur.execute("SELECT current_price, bid_count, min_increment FROM auctions WHERE auction_id = :a", a=aid)
    return cur.fetchone()


def place_bid(conn, aid, buyer, amount, results, label, barrier=None):
    cur = conn.cursor()
    out = cur.var(int)
    if barrier:
        barrier.wait()
    t0 = time.perf_counter()
    try:
        cur.callproc("auction_pkg.place_bid", [aid, buyer, amount, out])
        results.append((label, buyer, amount, "ACCEPTED", out.getvalue(), time.perf_counter() - t0))
    except oracledb.DatabaseError as e:
        msg = str(e).splitlines()[0]
        results.append((label, buyer, amount, "REJECTED", msg, time.perf_counter() - t0))


main = connect("main")
cur = main.cursor()
cur.execute("""SELECT auction_id FROM auctions WHERE status = 'ACTIVE' AND end_time > SYSDATE + 1/24
               ORDER BY end_time DESC FETCH FIRST 1 ROW ONLY""")
aid = cur.fetchone()[0]
cur.execute("SELECT user_id FROM users WHERE role = 'BUYER' AND status = 'ACTIVE' ORDER BY user_id")
buyers = [r[0] for r in cur.fetchall()]
price, count, inc = state(cur, aid)
print(f"Auction #{aid}: current price {price}, {count} bids, increment {inc}\n")

# ---------------------------------------------------------------- test 1
print("TEST 1 - two sessions submit the SAME amount at the SAME moment")
amount = price + inc if count else price
s1, s2 = connect("A"), connect("B")
barrier = threading.Barrier(2)
res = []
th = [threading.Thread(target=place_bid, args=(s1, aid, buyers[0], amount, res, "session A", barrier)),
      threading.Thread(target=place_bid, args=(s2, aid, buyers[1], amount, res, "session B", barrier))]
[t.start() for t in th]
[t.join() for t in th]
for label, b, amt, status, info, secs in sorted(res):
    print(f"     {label}: buyer {b} bids {amt:,.0f} -> {status} {info if status == 'REJECTED' else 'bid_id=' + str(info)}")
accepted = [r for r in res if r[3] == "ACCEPTED"]
check("exactly ONE of the two identical bids was accepted", len(accepted) == 1)
check("the other was rejected as too low (it saw the new price after the lock)",
      any("ORA-20015" in str(r[4]) for r in res if r[3] == "REJECTED"))

# ---------------------------------------------------------------- test 2
print("\nTEST 2 - session A holds the lock (SELECT ... FOR UPDATE) for 3 seconds")
price, count, inc = state(cur, aid)
lock_conn = connect("locker")
lcur = lock_conn.cursor()
lcur.execute("SELECT current_price FROM auctions WHERE auction_id = :a FOR UPDATE", a=aid)
print(f"     session A locked auction #{aid}")
res = []
t = threading.Thread(target=place_bid, args=(connect("waiter"), aid, buyers[2], price + inc, res, "session B"))
t.start()
time.sleep(0.5)
# while B is waiting, show it in V$SESSION as blocked by A
cur.execute("""SELECT s.sid, s.event, s.blocking_session, s.seconds_in_wait
                 FROM v$session s WHERE s.client_identifier = 'concurrency-test:waiter'""")
w = cur.fetchone()
if w:
    print(f"     V$SESSION: sid {w[0]} waiting on '{w[1]}', blocked by session {w[2]}")
check("session B is BLOCKED while A holds the row lock", w is not None and w[2] is not None)
time.sleep(2.5)
lock_conn.rollback()
print("     session A ROLLBACK -> lock released")
t.join()
label, b, amt, status, info, secs = res[0]
print(f"     session B: {status} after waiting {secs:.1f} s")
check("session B waited for the lock (> 2.5 s) and then its bid was accepted", status == "ACCEPTED" and secs > 2.5)

# ---------------------------------------------------------------- test 3
print("\nTEST 3 - 12 buyers bid at the same moment with different amounts")
price, count_before, inc = state(cur, aid)
n = min(12, len(buyers))
barrier = threading.Barrier(n)
res = []
conns = [connect(f"stress{i}") for i in range(n)]
th = [threading.Thread(target=place_bid,
                       args=(conns[i], aid, buyers[i], price + inc * (1 + (i * 7) % n), res, f"buyer{i:02d}", barrier))
      for i in range(n)]
t0 = time.perf_counter()
[t.start() for t in th]
[t.join() for t in th]
acc = [r for r in res if r[3] == "ACCEPTED"]
rej = [r for r in res if r[3] == "REJECTED"]
print(f"     {len(acc)} accepted, {len(rej)} rejected in {time.perf_counter() - t0:.2f} s")

price_after, count_after, _ = state(cur, aid)
cur.execute("SELECT COUNT(*), MAX(bid_amount) FROM bids WHERE auction_id = :a", a=aid)
bids_in_table, max_bid = cur.fetchone()
cur.execute("""SELECT bid_amount FROM bids WHERE auction_id = :a AND bid_id IN (%s) ORDER BY bid_id""" %
            ",".join(str(r[4]) for r in acc) if acc else "SELECT 1 FROM dual WHERE 1=0", a=aid) if acc else None
seq = [r[0] for r in cur.fetchall()] if acc else []
check(f"BID_COUNT in AUCTIONS ({count_after}) = rows in BIDS ({bids_in_table})  -> no lost update",
      count_after == bids_in_table)
check(f"CURRENT_PRICE ({price_after:,.0f}) = highest bid in BIDS ({max_bid:,.0f})", price_after == max_bid)
check("accepted bids are strictly increasing in commit order",
      all(b > a for a, b in zip(seq, seq[1:])))
check("every rejection was a validation error (bid too low), none crashed",
      all("ORA-20015" in str(r[4]) for r in rej))

for c in [main, s1, s2, lock_conn] + conns:
    try:
        c.close()
    except Exception:
        pass
print(f"\n{'ALL CONCURRENCY CHECKS PASSED' if not failures else str(failures) + ' CHECK(S) FAILED'}")
