"""
Smoke test: logs in as each role and requests every page through Flask's
test client. Any page that does not return HTTP 200 is reported.
    python tests/smoke_test.py
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
from app import app, REPORTS  # noqa: E402
import db  # noqa: E402

app.config["TESTING"] = True
failures = 0


def check(client, url, expect=200):
    global failures
    r = client.get(url)
    ok = r.status_code == expect
    failures += 0 if ok else 1
    print(f"  {'OK ' if ok else 'ERR'} {r.status_code} {url}")
    if not ok:
        print(r.data.decode()[:3000])
    return r


def login(client, email, pw):
    r = client.post("/login", data={"email": email, "password": pw})
    assert r.status_code == 302, f"login failed for {email}"


with app.test_request_context():
    a_active = db.scalar("SELECT MIN(auction_id) FROM auctions WHERE status='ACTIVE'")
    a_closed = db.scalar("SELECT MIN(auction_id) FROM auctions WHERE result='SOLD'")
    seller = db.scalar("SELECT MIN(user_id) FROM users WHERE role='SELLER'")
    product_no_auction = db.scalar("""SELECT MIN(p.product_id) FROM products p WHERE p.seller_id = 2
                                       AND NOT EXISTS (SELECT 1 FROM auctions a WHERE a.product_id = p.product_id)""")
    pending = db.scalar("SELECT MIN(payment_id) FROM payments WHERE status='PENDING' AND buyer_id=12")
    db.close_conn()

print("Anonymous")
with app.test_client() as c:
    for u in ["/", "/?q=phone", "/?category=4&sort=price_high", f"/auction/{a_active}", f"/auction/{a_closed}",
              f"/api/auction/{a_active}", f"/seller/{seller}", "/login", "/register"]:
        check(c, u)
    check(c, "/buyer", 302)

print("Buyer")
with app.test_client() as c:
    login(c, "ahmed.hassan@example.com", "pass123")
    for u in ["/", "/buyer", f"/auction/{a_active}"] + ([f"/buyer/pay/{pending}"] if pending else []):
        check(c, u)
    check(c, "/admin", 403)

print("Seller")
with app.test_client() as c:
    login(c, "ali.raza@example.com", "pass123")
    for u in ["/seller", "/seller/product/new"] + ([f"/seller/auction/new/{product_no_auction}"] if product_no_auction else []):
        check(c, u)

print("Admin")
with app.test_client() as c:
    login(c, "admin@example.com", "admin123")
    for u in ["/admin", "/admin/users", "/admin/users?role=BUYER", "/admin/auctions", "/admin/auctions?status=CLOSED",
              "/admin/audit", "/admin/audit?op=LOGIN"] + [f"/admin/reports/{k}" for k in REPORTS]:
        check(c, u)

print(f"\n{'ALL PAGES OK' if not failures else str(failures) + ' FAILURE(S)'}")
sys.exit(1 if failures else 0)
