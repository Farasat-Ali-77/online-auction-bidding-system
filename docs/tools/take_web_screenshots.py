"""
Drives the running web app (http://127.0.0.1:5000) with Microsoft Edge via
Playwright and saves screenshots of every main workflow to docs/screenshots/web.

    python app/app.py                        (in another terminal)
    python docs/tools/take_web_screenshots.py
"""
import os
from datetime import datetime, timedelta

import oracledb
from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:5000"
OUT = os.path.join(os.path.dirname(__file__), "..", "screenshots", "web")
os.makedirs(OUT, exist_ok=True)

conn = oracledb.connect(user="auction", password="auction123", dsn="localhost:1521/XEPDB1")
cur = conn.cursor()


def one(sql, **p):
    cur.execute(sql, p)
    return cur.fetchone()


# pick good demo targets from the data
busy_auction = one("""SELECT auction_id FROM auctions WHERE status = 'ACTIVE' AND end_time > SYSDATE + 1/24
                      ORDER BY bid_count DESC FETCH FIRST 1 ROW ONLY""")[0]
reserve_auction = one("""SELECT auction_id FROM auctions WHERE status = 'ACTIVE' AND auction_type = 'RESERVE'
                         AND end_time > SYSDATE + 1/24 ORDER BY bid_count DESC FETCH FIRST 1 ROW ONLY""")
pending = one("""SELECT p.payment_id, u.email FROM payments p JOIN users u ON u.user_id = p.buyer_id
                 WHERE p.status = 'PENDING' ORDER BY p.payment_id FETCH FIRST 1 ROW ONLY""")
top_seller = one("SELECT seller_id FROM v_seller_activity ORDER BY review_count DESC FETCH FIRST 1 ROW ONLY")[0]
closed_sold = one("SELECT auction_id FROM auctions WHERE result = 'SOLD' ORDER BY bid_count DESC FETCH FIRST 1 ROW ONLY")[0]
closed_reserve = one("SELECT auction_id FROM auctions WHERE result = 'RESERVE_NOT_MET' ORDER BY bid_count DESC FETCH FIRST 1 ROW ONLY")[0]
blocked = one("SELECT email FROM users WHERE status = 'BLOCKED' FETCH FIRST 1 ROW ONLY")[0]
buyer_email = "ahmed.hassan@example.com"
seller_email = "ali.raza@example.com"
shots = []


def settle_images(page):
    """Product photos load lazily from the internet: load them all before taking the picture."""
    page.evaluate("() => document.querySelectorAll('img[loading=lazy]').forEach(i => i.loading = 'eager')")
    try:
        page.wait_for_function("() => Array.from(document.images).every(i => i.complete)", timeout=20000)
    except Exception:                       # noqa: BLE001  (offline: the emoji fallback is shown instead)
        pass


def shot(page, name, full=False):
    path = os.path.join(OUT, f"{len(shots) + 1:02d}_{name}.png")
    settle_images(page)
    page.screenshot(path=path, full_page=full)
    shots.append(path)
    print("saved", os.path.basename(path))


def login(page, email, pw="pass123"):
    page.goto(f"{BASE}/logout")
    page.goto(f"{BASE}/login")
    page.fill("#email", email)
    page.fill("#password", pw)
    page.click("main form button[type=submit]")
    page.wait_for_load_state("networkidle")


with sync_playwright() as p:
    browser = p.chromium.launch(channel="msedge", headless=True)
    page = browser.new_page(viewport={"width": 1366, "height": 860}, device_scale_factor=1)

    # ---------------- anonymous visitor
    page.goto(BASE)
    shot(page, "home_live_auctions")
    shot(page, "home_full_page", full=True)
    page.goto(f"{BASE}/?category=4&sort=price_high")
    shot(page, "browse_category_filter")
    page.goto(f"{BASE}/?q=samsung")
    shot(page, "search_results")
    page.goto(f"{BASE}/auction/{busy_auction}")
    shot(page, "auction_detail_bid_history", full=True)
    page.goto(f"{BASE}/register")
    shot(page, "register_page")

    # registration validation (duplicate email -> rejected by APP_PKG)
    page.check("input[value=BUYER]")
    page.fill("#full_name", "Test Duplicate")
    page.fill("#email", buyer_email)
    page.fill("#password", "secret1")
    page.fill("#confirm", "secret1")
    page.click("main form button[type=submit]")
    shot(page, "register_duplicate_email_rejected")

    page.goto(f"{BASE}/login")
    shot(page, "login_page")

    # ---------------- blocked user
    page.fill("#email", blocked)
    page.fill("#password", "pass123")
    page.click("main form button[type=submit]")
    shot(page, "blocked_user_login_refused")

    # ---------------- buyer
    login(page, buyer_email)
    shot(page, "buyer_logged_in_home")
    page.goto(f"{BASE}/auction/{busy_auction}")
    shot(page, "buyer_auction_page_bid_form")
    # remove the browser's own min-check so the request reaches Oracle: shows SERVER-side validation
    page.evaluate("document.getElementById('bid-amount').removeAttribute('min')")
    page.fill("#bid-amount", "1")
    page.click("main form[action$='/bid'] button[type=submit]")
    shot(page, "bid_rejected_too_low")
    minimum = page.get_attribute("#bid-amount", "min")
    page.fill("#bid-amount", str(int(float(minimum))))
    page.click("main form[action$='/bid'] button[type=submit]")
    shot(page, "bid_accepted", full=True)
    page.click("text=Add to watchlist")
    if reserve_auction:
        page.goto(f"{BASE}/auction/{reserve_auction[0]}")
        shot(page, "reserve_auction_page")
    page.goto(f"{BASE}/buyer")
    shot(page, "buyer_dashboard", full=True)

    # ---------------- winner pays (mock payment)
    if pending:
        login(page, pending[1])
        page.goto(f"{BASE}/buyer/pay/{pending[0]}")
        page.select_option("#method", "EASYPAISA")
        page.fill("#address", "House 21, Street 7, Gulshan-e-Iqbal, Karachi")
        shot(page, "mock_payment_form")
        page.click("main form button[type=submit]")
        shot(page, "payment_done_buyer_dashboard", full=True)

    page.goto(f"{BASE}/auction/{closed_sold}")
    shot(page, "closed_auction_winner")
    page.goto(f"{BASE}/auction/{closed_reserve}")
    shot(page, "closed_reserve_not_met")

    # ---------------- seller
    login(page, seller_email)
    shot(page, "seller_dashboard", full=True)
    page.goto(f"{BASE}/seller/product/new")
    page.fill("#name", "Apple iPad Air M2 (128GB)")
    page.select_option("#category_id", "1")
    page.select_option("#item_condition", "USED")
    page.fill("#description", "11-inch, space grey, with Apple Pencil Pro. Battery health 96%.")
    page.fill("#image_url", "https://thumb.wikimedia.org/wikipedia/commons/thumb/e/e4/"
                            "About_iPad_Air_13-inch_%28M2%29.jpg/500px-About_iPad_Air_13-inch_%28M2%29.jpg")
    shot(page, "seller_add_product")
    page.click("main form button[type=submit]")
    page.select_option("#auction_type", "RESERVE")
    page.fill("#start_price", "120000")
    page.fill("#min_increment", "2000")
    page.fill("#reserve_price", "150000")
    page.fill("#end_time", (datetime.now() + timedelta(days=2)).strftime("%Y-%m-%dT%H:%M"))
    shot(page, "seller_create_auction")
    page.click("main form button[type=submit]")
    shot(page, "seller_new_auction_live")

    ship = one("""SELECT u.email FROM deliveries d JOIN payments p ON p.payment_id = d.payment_id
                  JOIN users u ON u.user_id = p.seller_id WHERE d.status = 'PENDING' FETCH FIRST 1 ROW ONLY""")
    if ship:
        login(page, ship[0])
        page.goto(f"{BASE}/seller")
        btn = page.locator("text=Mark shipped").first
        if btn.count():
            btn.click()
            shot(page, "seller_marks_delivery_shipped", full=True)

    page.goto(f"{BASE}/seller/{top_seller}")
    shot(page, "seller_public_profile_reviews", full=True)

    # ---------------- admin
    login(page, "admin@example.com", "admin123")
    shot(page, "admin_dashboard", full=True)
    page.goto(f"{BASE}/admin/users")
    shot(page, "admin_users", full=True)
    page.goto(f"{BASE}/admin/auctions?status=ACTIVE")
    shot(page, "admin_auctions_active")
    for key in ["bids_per_auction", "completed", "sellers", "categories", "mv_stats", "rollup",
                "never_bid", "interested", "engaged", "above_avg", "outbid", "fragments"]:
        page.goto(f"{BASE}/admin/reports/{key}")
        if key in ("rollup", "never_bid", "interested", "fragments", "mv_stats"):
            page.click("summary")          # show the SQL behind the report
        shot(page, f"report_{key}", full=key in ("rollup", "fragments", "never_bid"))
    page.goto(f"{BASE}/admin/audit")
    shot(page, "admin_audit_log")
    page.goto(f"{BASE}/admin/audit?op=REJECTED_BID")
    shot(page, "admin_audit_rejected_bids")

    # admin closes the auction the buyer just bid on -> winner declared
    page.goto(f"{BASE}/auction/{busy_auction}")
    page.once("dialog", lambda d: d.accept())
    page.click("text=Close now & declare winner")
    page.wait_for_load_state("networkidle")
    shot(page, "admin_force_close_winner_declared", full=True)

    browser.close()

print(f"\n{len(shots)} screenshots saved to {os.path.abspath(OUT)}")
