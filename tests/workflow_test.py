"""
End-to-end workflow test through the web application (Flask test client):

 seller adds product -> creates RESERVE auction -> buyers bid (valid + invalid)
 -> admin closes auction (winner declared by the overridden object method)
 -> winner pays (mock) -> seller ships / delivers -> buyer reviews seller
 -> audit log contains the whole story.

    python tests/workflow_test.py
"""
import html
import os
import re
import sys
from datetime import datetime, timedelta

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
from app import app  # noqa: E402
import db  # noqa: E402

app.config["TESTING"] = True
steps = 0


def step(msg, cond):
    global steps
    steps += 1
    print(f"  [{'PASS' if cond else 'FAIL'}] {steps:2d}. {msg}")
    if not cond:
        sys.exit(1)


def flashes(resp):
    found = re.findall(r'class="flash flash-\w+">(.*?)</div>', resp.data.decode(), re.S)
    return " | ".join(html.unescape(f) for f in found if not f.startswith("Welcome back"))


def q(sql, **p):
    with app.test_request_context():
        try:
            return db.query_one(sql, p)
        finally:
            db.close_conn()


def client_for(email, pw):
    c = app.test_client()
    r = c.post("/login", data={"email": email, "password": pw})
    assert r.status_code == 302, email
    return c


print("Workflow test")
seller = client_for("sana.tariq@example.com", "pass123")
buyer1 = client_for("zara.malik@example.com", "pass123")
buyer2 = client_for("imran.shah@example.com", "pass123")
admin = client_for("admin@example.com", "admin123")
name = f"Sony PlayStation VR2 (workflow test {datetime.now():%H%M%S})"

# 1. seller adds a product
r = seller.post("/seller/product/new", data=dict(name=name, category_id=1, item_condition="NEW",
                                                 description="Headset with Sense controllers.", image_url=""))
prod = q("SELECT product_id FROM products WHERE name = :n", n=name)
step("seller adds a product (APP_PKG.ADD_PRODUCT)", prod is not None)
pid = prod["product_id"]

# 2. invalid auction is rejected by the package
end = (datetime.now() + timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M")
r = seller.post(f"/seller/auction/new/{pid}", data=dict(auction_type="RESERVE", start_price=50000, reserve_price=40000,
                                                        min_increment=1000, start_time="", end_time=end),
                follow_redirects=True)
step("reserve below start price is rejected: " + flashes(r), "Reserve price must be at least" in flashes(r))

# 3. valid reserve auction
r = seller.post(f"/seller/auction/new/{pid}", data=dict(auction_type="RESERVE", start_price=50000, reserve_price=65000,
                                                        min_increment=1000, start_time="", end_time=end))
auc = q("SELECT auction_id, status FROM auctions WHERE product_id = :p", p=pid)
step("seller creates RESERVE auction (AUCTION_PKG.CREATE_AUCTION) -> " + auc["status"], auc["status"] == "ACTIVE")
aid = auc["auction_id"]

# 4. bids
r = buyer1.post(f"/auction/{aid}/bid", data={"amount": 45000}, follow_redirects=True)
step("bid below start price rejected: " + flashes(r), "Bid too low" in flashes(r))
r = buyer1.post(f"/auction/{aid}/bid", data={"amount": 50000}, follow_redirects=True)
step("first bid at start price accepted", "accepted" in flashes(r))
r = buyer2.post(f"/auction/{aid}/bid", data={"amount": 50500}, follow_redirects=True)
step("bid below current+increment rejected: " + flashes(r), "Bid too low" in flashes(r))
r = buyer2.post(f"/auction/{aid}/bid", data={"amount": 60000}, follow_redirects=True)
step("higher bid accepted", "accepted" in flashes(r))
r = seller.post(f"/auction/{aid}/bid", data={"amount": 90000})
step("seller account cannot bid (role check) -> HTTP 403", r.status_code == 403)
r = buyer1.post(f"/auction/{aid}/bid", data={"amount": 70000}, follow_redirects=True)
step("buyer1 outbids buyer2 above the reserve", "accepted" in flashes(r))
a = q("SELECT current_price, bid_count FROM auctions WHERE auction_id = :a", a=aid)
step(f"auction price/bid count updated: {a['current_price']} / {a['bid_count']}",
     a["current_price"] == 70000 and a["bid_count"] == 3)

# 5. product locked after bidding
r = seller.post(f"/seller/product/{pid}/edit", data=dict(name=name + " X", category_id=1, item_condition="NEW",
                                                         description="", image_url=""), follow_redirects=True)
step("product cannot be edited after bidding: " + flashes(r), "cannot be edited" in flashes(r))

# 6. admin closes -> reserve met -> SOLD
r = admin.post(f"/admin/auctions/{aid}/close", follow_redirects=True)
a = q("""SELECT a.status, a.result, u.email FROM auctions a JOIN users u ON u.user_id = a.winner_id
          WHERE a.auction_id = :a""", a=aid)
step("admin closes auction -> " + flashes(r), a and a["result"] == "SOLD" and a["email"] == "zara.malik@example.com")
pay = q("SELECT payment_id, amount, platform_fee, seller_payout, status FROM payments WHERE auction_id = :a", a=aid)
step(f"payment created: amount {pay['amount']}, fee {pay['platform_fee']}, payout {pay['seller_payout']}",
     pay["status"] == "PENDING" and pay["amount"] == 70000 and pay["platform_fee"] == 2900)

# 7. bidding after close rejected
r = buyer2.post(f"/auction/{aid}/bid", data={"amount": 99000}, follow_redirects=True)
step("bid on closed auction rejected: " + flashes(r), "closed" in flashes(r))

# 8. review before payment rejected, then payment
r = buyer1.post(f"/buyer/review/{aid}", data={"rating": 5, "comments": "x"}, follow_redirects=True)
step("review before payment rejected: " + flashes(r), "after completing the payment" in flashes(r))
r = buyer2.post(f"/buyer/pay/{pay['payment_id']}", data={"method": "CARD", "address": "x"})
step("another buyer cannot open this payment -> 404", r.status_code == 404)
r = buyer1.post(f"/buyer/pay/{pay['payment_id']}", data={"method": "EASYPAISA", "address": "House 12, Street 4, Lahore"},
                follow_redirects=True)
p2 = q("SELECT p.status, d.delivery_id, d.status AS dstatus FROM payments p JOIN deliveries d ON d.payment_id = p.payment_id WHERE p.payment_id = :p",
       p=pay["payment_id"])
step("winner pays (mock) -> payment PAID + delivery PENDING", p2["status"] == "PAID" and p2["dstatus"] == "PENDING")

# 9. delivery flow
r = seller.post(f"/seller/delivery/{p2['delivery_id']}", data={"status": "DELIVERED"}, follow_redirects=True)
step("cannot skip PENDING -> DELIVERED: " + flashes(r), "PENDING -> SHIPPED -> DELIVERED" in flashes(r))
seller.post(f"/seller/delivery/{p2['delivery_id']}", data={"status": "SHIPPED", "note": "TCS 123"})
seller.post(f"/seller/delivery/{p2['delivery_id']}", data={"status": "DELIVERED", "note": "Received"})
d = q("SELECT status FROM deliveries WHERE delivery_id = :d", d=p2["delivery_id"])
step("seller marks shipped then delivered", d["status"] == "DELIVERED")

# 10. review
r = buyer1.post(f"/buyer/review/{aid}", data={"rating": 5, "comments": "Great seller!"}, follow_redirects=True)
step("winner reviews seller", "Thank you" in flashes(r))
r = buyer1.post(f"/buyer/review/{aid}", data={"rating": 1, "comments": "again"}, follow_redirects=True)
step("second review rejected (unique constraint -> friendly message)", "already reviewed" in flashes(r))

# 11. audit trail
au = q("""SELECT COUNT(*) AS n, COUNT(DISTINCT operation) AS ops FROM audit_log
           WHERE (table_name = 'AUCTIONS' AND record_id = :a)
              OR (table_name = 'BIDS' AND (details LIKE '%auction ' || :a OR record_id = :a))
              OR (table_name = 'PAYMENTS' AND record_id = :p)""", a=aid, p=pay["payment_id"])
step(f"audit log recorded {au['n']} events ({au['ops']} kinds) for this auction", au["n"] >= 8)
who = q("""SELECT app_user FROM audit_log WHERE table_name = 'BIDS' AND operation = 'INSERT'
            AND details LIKE '%auction ' || :a ORDER BY audit_id DESC FETCH FIRST 1 ROW ONLY""", a=aid)
step("audit shows the WEB user (CLIENT_IDENTIFIER): " + who["app_user"], "zara.malik@example.com" in who["app_user"])

print(f"\nALL {steps} WORKFLOW STEPS PASSED  (auction #{aid})")
