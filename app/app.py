"""
ONLINE AUCTION AND BIDDING SYSTEM - Flask web application
Run:   python app.py        then open  http://127.0.0.1:5000

Sample logins (password):
  admin@example.com (admin123)     ali.raza@example.com  seller (pass123)
  ahmed.hassan@example.com buyer (pass123)
"""
import functools
import os
from datetime import datetime, timedelta

import oracledb
from flask import (Flask, abort, flash, jsonify, redirect, render_template, request,
                   session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash

import db

app = Flask(__name__)
app.secret_key = os.environ.get("AUCTION_SECRET_KEY", "dev-secret-change-me-bahria-dbam-2026")
app.teardown_appcontext(db.close_conn)

CITIES = ["KARACHI", "LAHORE", "ISLAMABAD"]
CONDITIONS = ["NEW", "USED", "REFURBISHED"]
PAY_METHODS = ["CARD", "BANK_TRANSFER", "EASYPAISA", "JAZZCASH", "CASH_ON_DELIVERY"]
CATEGORY_ICONS = {1: "📺", 2: "📱", 3: "💻", 4: "🚗", 5: "⌚", 6: "🛋️", 7: "👗", 8: "🏺", 9: "🏏", 10: "📚"}


# ----------------------------------------------------------------------
# helpers
# ----------------------------------------------------------------------
def current_user():
    return session.get("user")


def login_required(role=None):
    def deco(view):
        @functools.wraps(view)
        def wrapper(*a, **kw):
            user = current_user()
            if not user:
                flash("Please log in first.", "warning")
                return redirect(url_for("login", next=request.path))
            if role and user["role"] != role:
                abort(403)
            return view(*a, **kw)
        return wrapper
    return deco


def categories():
    return db.query("SELECT category_id, name FROM categories ORDER BY name")


def parse_dt(value):
    return datetime.strptime(value, "%Y-%m-%dT%H:%M") if value else None


@app.context_processor
def inject_globals():
    return dict(me=current_user(), icons=CATEGORY_ICONS, now=datetime.now())


@app.template_filter("pkr")
def pkr(value):
    if value is None:
        return "-"
    return "Rs " + f"{float(value):,.0f}"


@app.template_filter("dt")
def fmt_dt(value, fmt="%d %b %Y, %I:%M %p"):
    return value.strftime(fmt) if value else "-"


@app.template_filter("timeleft")
def timeleft(end):
    if not end:
        return "-"
    secs = (end - datetime.now()).total_seconds()
    if secs <= 0:
        return "Ended"
    d, rem = divmod(int(secs), 86400)
    h, rem = divmod(rem, 3600)
    m = rem // 60
    return f"{d}d {h}h" if d else f"{h}h {m}m" if h else f"{m}m"


@app.errorhandler(403)
def forbidden(_e):
    return render_template("error.html", code=403, message="You do not have access to this page."), 403


@app.errorhandler(404)
def not_found(_e):
    return render_template("error.html", code=404, message="Page not found."), 404


# ----------------------------------------------------------------------
# public pages
# ----------------------------------------------------------------------
@app.route("/")
def index():
    q = request.args.get("q", "").strip()
    cat = request.args.get("category", type=int)
    sort = request.args.get("sort", "ending")
    order = {"ending": "end_time", "price_low": "current_price", "price_high": "current_price DESC",
             "bids": "bid_count DESC", "newest": "start_time DESC"}.get(sort, "end_time")

    sql = "SELECT * FROM v_active_auctions WHERE 1 = 1"
    params = {}
    if q:
        sql += " AND (UPPER(product_name) LIKE UPPER(:q) OR UPPER(category_name) LIKE UPPER(:q))"
        params["q"] = f"%{q}%"
    if cat:
        sql += " AND category_id = :cat"
        params["cat"] = cat
    auctions = db.query(sql + " ORDER BY " + order, params)

    upcoming = db.query("""SELECT * FROM v_auction_list
                            WHERE status = 'SCHEDULED' AND start_time > SYSDATE
                            ORDER BY start_time FETCH FIRST 6 ROWS ONLY""")
    recent = db.query("""SELECT * FROM v_auction_list WHERE result = 'SOLD'
                          ORDER BY end_time DESC FETCH FIRST 4 ROWS ONLY""")
    watched = set()
    if current_user():
        watched = {r["auction_id"] for r in db.query(
            "SELECT auction_id FROM watchlist WHERE user_id = :u", {"u": current_user()["id"]})}
    return render_template("index.html", auctions=auctions, upcoming=upcoming, recent=recent,
                           categories=categories(), q=q, cat=cat, sort=sort, watched=watched)


@app.route("/auction/<int:auction_id>")
def auction_detail(auction_id):
    a = db.query_one("SELECT * FROM v_auction_list WHERE auction_id = :id", {"id": auction_id})
    if not a:
        abort(404)
    bids = db.query("""SELECT * FROM v_bid_history WHERE auction_id = :id
                        ORDER BY bid_amount DESC, bid_time""", {"id": auction_id})
    watching = False
    my_top = None
    if current_user():
        uid = current_user()["id"]
        watching = bool(db.scalar("SELECT COUNT(*) FROM watchlist WHERE user_id = :u AND auction_id = :a",
                                  {"u": uid, "a": auction_id}))
        my_top = db.scalar("SELECT MAX(bid_amount) FROM bids WHERE bidder_id = :u AND auction_id = :a",
                           {"u": uid, "a": auction_id})
    watchers = db.scalar("SELECT COUNT(*) FROM watchlist WHERE auction_id = :a", {"a": auction_id})
    rating = db.call_func("app_pkg.seller_rating", oracledb.NUMBER, [a["seller_id"]])
    # object-type method, called from SQL: is the auction open right now?
    is_open = db.scalar("SELECT auction_pkg.get_auction(:a).is_auction_active() FROM dual",
                        {"a": auction_id}) == "Y"
    return render_template("auction.html", a=a, bids=bids, watching=watching, watchers=watchers,
                           my_top=my_top, rating=rating, is_open=is_open)


@app.route("/api/auction/<int:auction_id>")
def auction_api(auction_id):
    """Polled by the auction page every few seconds (no WebSockets - out of scope)."""
    a = db.query_one("""SELECT auction_id, status, result, current_price, bid_count, min_next_bid,
                               end_time, winner_name FROM v_auction_list WHERE auction_id = :id""",
                     {"id": auction_id})
    if not a:
        abort(404)
    bids = db.query("""SELECT bidder_name, bid_amount, bid_time FROM v_bid_history
                        WHERE auction_id = :id ORDER BY bid_amount DESC, bid_time
                        FETCH FIRST 10 ROWS ONLY""", {"id": auction_id})
    return jsonify(status=a["status"], result=a["result"], winner=a["winner_name"],
                   current_price=float(a["current_price"]), current_price_text=pkr(a["current_price"]),
                   bid_count=a["bid_count"], min_next_bid=float(a["min_next_bid"]),
                   min_next_bid_text=pkr(a["min_next_bid"]), end_time=a["end_time"].isoformat(),
                   bids=[dict(name=b["bidder_name"], amount=pkr(b["bid_amount"]),
                              time=fmt_dt(b["bid_time"], "%d %b, %I:%M:%S %p")) for b in bids])


@app.route("/auction/<int:auction_id>/bid", methods=["POST"])
@login_required("BUYER")
def place_bid(auction_id):
    try:
        amount = float(request.form.get("amount", "").replace(",", ""))
    except ValueError:
        flash("Please enter a valid amount.", "danger")
        return redirect(url_for("auction_detail", auction_id=auction_id))
    try:
        (bid_id,) = db.call_proc("auction_pkg.place_bid", [auction_id, current_user()["id"], amount], [int])
        flash(f"Your bid of {pkr(amount)} was accepted (bid #{bid_id}). You are the highest bidder!", "success")
    except oracledb.DatabaseError as e:
        flash(db.friendly_error(e), "danger")
    return redirect(url_for("auction_detail", auction_id=auction_id))


@app.route("/auction/<int:auction_id>/watch", methods=["POST"])
@login_required()
def toggle_watch(auction_id):
    try:
        (state,) = db.call_proc("app_pkg.toggle_watchlist", [current_user()["id"], auction_id], [str])
        flash("Added to your watchlist." if state == "ADDED" else "Removed from your watchlist.", "info")
    except oracledb.DatabaseError as e:
        flash(db.friendly_error(e), "danger")
    return redirect(request.referrer or url_for("auction_detail", auction_id=auction_id))


@app.route("/seller/<int:seller_id>")
def seller_profile(seller_id):
    s = db.query_one("SELECT * FROM v_seller_activity WHERE seller_id = :id", {"id": seller_id})
    if not s:
        abort(404)
    reviews = db.query("""SELECT r.rating, r.comments, r.created_at, u.full_name AS reviewer, p.name AS product_name
                            FROM reviews r JOIN users u ON u.user_id = r.reviewer_id
                            JOIN auctions a ON a.auction_id = r.auction_id
                            JOIN products p ON p.product_id = a.product_id
                           WHERE r.seller_id = :id ORDER BY r.created_at DESC""", {"id": seller_id})
    listings = db.query("""SELECT * FROM v_auction_list WHERE seller_id = :id
                            AND status IN ('ACTIVE','SCHEDULED') ORDER BY end_time""", {"id": seller_id})
    return render_template("seller_profile.html", s=s, reviews=reviews, listings=listings)


# ----------------------------------------------------------------------
# authentication
# ----------------------------------------------------------------------
@app.route("/register", methods=["GET", "POST"])
def register():
    form = request.form
    if request.method == "POST":
        if form.get("password", "") != form.get("confirm", ""):
            flash("Passwords do not match.", "danger")
        elif len(form.get("password", "")) < 6:
            flash("Password must be at least 6 characters.", "danger")
        else:
            try:
                (uid,) = db.call_proc("app_pkg.register_user",
                                      [form["full_name"], form["email"], generate_password_hash(form["password"]),
                                       form["role"], form.get("phone") or None, form["city"]], [int])
                flash("Account created. Please log in.", "success")
                return redirect(url_for("login", email=form["email"]))
            except oracledb.DatabaseError as e:
                flash(db.friendly_error(e), "danger")
    return render_template("register.html", form=form, cities=CITIES)


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        user = db.query_one("SELECT * FROM users WHERE email = :e", {"e": email})
        ok = user is not None and check_password_hash(user["password_hash"], request.form.get("password", ""))
        if ok and user["status"] == "BLOCKED":
            db.call_proc("app_pkg.log_login", [email, "N"])
            flash("Your account has been blocked by the administrator.", "danger")
        elif ok:
            session.clear()
            session["user"] = dict(id=user["user_id"], name=user["full_name"], email=user["email"],
                                   role=user["role"])
            db.get_conn().client_identifier = f"{user['user_id']}:{user['email']}"
            db.call_proc("app_pkg.log_login", [email, "Y"])
            flash(f"Welcome back, {user['full_name']}!", "success")
            nxt = request.args.get("next")
            if nxt and nxt.startswith("/"):
                return redirect(nxt)
            return redirect(url_for({"ADMIN": "admin_dashboard", "SELLER": "seller_dashboard"}
                                    .get(user["role"], "buyer_dashboard")))
        else:
            db.call_proc("app_pkg.log_login", [email, "N"])
            flash("Invalid email or password.", "danger")
    return render_template("login.html", email=request.args.get("email", ""))


@app.route("/logout")
def logout():
    session.clear()
    flash("You have been logged out.", "info")
    return redirect(url_for("index"))


# ----------------------------------------------------------------------
# buyer
# ----------------------------------------------------------------------
@app.route("/buyer")
@login_required("BUYER")
def buyer_dashboard():
    uid = current_user()["id"]
    my_bids = db.query("""
        SELECT v.auction_id, v.product_name, v.category_id, v.image_url, v.status, v.result, v.current_price,
               v.end_time, v.winner_id, mb.my_max, mb.my_bids,
               CASE WHEN v.current_price = mb.my_max THEN 'Y' ELSE 'N' END AS leading
          FROM v_auction_list v
          JOIN (SELECT auction_id, MAX(bid_amount) my_max, COUNT(*) my_bids
                  FROM bids WHERE bidder_id = :u GROUP BY auction_id) mb ON mb.auction_id = v.auction_id
         ORDER BY CASE WHEN v.status = 'ACTIVE' THEN 0 ELSE 1 END, v.end_time DESC""", {"u": uid})
    won = db.query("""
        SELECT v.auction_id, v.product_name, v.category_id, v.image_url, v.current_price, v.end_time, v.seller_name,
               v.seller_id, p.payment_id, p.status AS payment_status, p.payment_method, p.transaction_ref,
               d.status AS delivery_status, d.tracking_note,
               (SELECT COUNT(*) FROM reviews r WHERE r.auction_id = v.auction_id) AS reviewed
          FROM v_auction_list v
          JOIN payments p ON p.auction_id = v.auction_id
          LEFT JOIN deliveries d ON d.payment_id = p.payment_id
         WHERE v.winner_id = :u
         ORDER BY v.end_time DESC""", {"u": uid})
    watch = db.query("""SELECT v.* FROM v_auction_list v JOIN watchlist w ON w.auction_id = v.auction_id
                         WHERE w.user_id = :u ORDER BY v.end_time""", {"u": uid})
    stats = db.query_one("""SELECT COUNT(*) total_bids, COUNT(DISTINCT auction_id) auctions,
                                   NVL(MAX(bid_amount), 0) highest FROM bids WHERE bidder_id = :u""", {"u": uid})
    return render_template("buyer_dashboard.html", my_bids=my_bids, won=won, watch=watch, stats=stats)


@app.route("/buyer/pay/<int:payment_id>", methods=["GET", "POST"])
@login_required("BUYER")
def pay(payment_id):
    p = db.query_one("""SELECT p.*, v.product_name, v.seller_name, v.auction_id
                          FROM payments p JOIN v_auction_list v ON v.auction_id = p.auction_id
                         WHERE p.payment_id = :id AND p.buyer_id = :u""",
                     {"id": payment_id, "u": current_user()["id"]})
    if not p:
        abort(404)
    if request.method == "POST":
        try:
            db.call_proc("app_pkg.make_payment", [payment_id, current_user()["id"],
                                                  request.form["method"], request.form["address"]])
            flash("Payment recorded (mock - no real money was charged). The seller will ship your item.", "success")
            return redirect(url_for("buyer_dashboard"))
        except oracledb.DatabaseError as e:
            flash(db.friendly_error(e), "danger")
    return render_template("pay.html", p=p, methods=PAY_METHODS)


@app.route("/buyer/review/<int:auction_id>", methods=["POST"])
@login_required("BUYER")
def review(auction_id):
    try:
        db.call_proc("app_pkg.add_review", [auction_id, current_user()["id"],
                                            int(request.form["rating"]), request.form.get("comments")])
        flash("Thank you for reviewing the seller.", "success")
    except oracledb.DatabaseError as e:
        flash(db.friendly_error(e), "danger")
    return redirect(url_for("buyer_dashboard"))


# ----------------------------------------------------------------------
# seller
# ----------------------------------------------------------------------
@app.route("/seller")
@login_required("SELLER")
def seller_dashboard():
    uid = current_user()["id"]
    products = db.query("""
        SELECT p.product_id, p.name, p.item_condition, p.status, p.category_id, p.image_url, c.name AS category_name,
               a.auction_id, a.status AS auction_status, a.result, a.current_price, a.bid_count, a.end_time
          FROM products p JOIN categories c ON c.category_id = p.category_id
          LEFT JOIN auctions a ON a.product_id = p.product_id
         WHERE p.seller_id = :u AND p.status = 'ACTIVE'
         ORDER BY CASE WHEN a.auction_id IS NULL THEN 0 WHEN a.status IN ('ACTIVE','SCHEDULED') THEN 1 ELSE 2 END,
                  a.end_time DESC""", {"u": uid})
    sales = db.query("""
        SELECT p.payment_id, p.auction_id, v.product_name, v.winner_name, p.amount, p.platform_fee,
               p.seller_payout, p.status, p.payment_method, d.delivery_id, d.status AS delivery_status,
               d.shipping_address
          FROM payments p JOIN v_auction_list v ON v.auction_id = p.auction_id
          LEFT JOIN deliveries d ON d.payment_id = p.payment_id
         WHERE p.seller_id = :u ORDER BY p.created_at DESC, p.payment_id DESC""", {"u": uid})
    stats = db.query_one("SELECT * FROM v_seller_activity WHERE seller_id = :u", {"u": uid})
    return render_template("seller_dashboard.html", products=products, sales=sales, stats=stats)


@app.route("/seller/product/new", methods=["GET", "POST"])
@app.route("/seller/product/<int:product_id>/edit", methods=["GET", "POST"])
@login_required("SELLER")
def product_form(product_id=None):
    uid = current_user()["id"]
    product = None
    if product_id:
        product = db.query_one("SELECT * FROM products WHERE product_id = :p AND seller_id = :u",
                               {"p": product_id, "u": uid})
        if not product:
            abort(404)
    if request.method == "POST":
        f = request.form
        try:
            if product_id:
                db.call_proc("app_pkg.update_product", [product_id, uid, int(f["category_id"]), f["name"],
                                                        f.get("description"), f["item_condition"],
                                                        f.get("image_url") or None])
                flash("Product updated.", "success")
            else:
                (product_id,) = db.call_proc("app_pkg.add_product", [uid, int(f["category_id"]), f["name"],
                                                                     f.get("description"), f["item_condition"],
                                                                     f.get("image_url") or None], [int])
                flash("Product added. Now create an auction for it.", "success")
                return redirect(url_for("auction_form", product_id=product_id))
            return redirect(url_for("seller_dashboard"))
        except oracledb.DatabaseError as e:
            flash(db.friendly_error(e), "danger")
            product = dict(f)
    return render_template("product_form.html", product=product, editing=bool(product_id),
                           categories=categories(), conditions=CONDITIONS)


@app.route("/seller/product/<int:product_id>/remove", methods=["POST"])
@login_required("SELLER")
def remove_product(product_id):
    try:
        db.call_proc("app_pkg.remove_product", [product_id, current_user()["id"]])
        flash("Product removed.", "info")
    except oracledb.DatabaseError as e:
        flash(db.friendly_error(e), "danger")
    return redirect(url_for("seller_dashboard"))


@app.route("/seller/auction/new/<int:product_id>", methods=["GET", "POST"])
@login_required("SELLER")
def auction_form(product_id):
    uid = current_user()["id"]
    product = db.query_one("SELECT * FROM products WHERE product_id = :p AND seller_id = :u",
                           {"p": product_id, "u": uid})
    if not product:
        abort(404)
    f = request.form
    if request.method == "POST":
        try:
            start = parse_dt(f.get("start_time")) or datetime.now()
            end = parse_dt(f.get("end_time"))
            reserve = float(f["reserve_price"]) if f.get("auction_type") == "RESERVE" and f.get("reserve_price") else None
            (aid,) = db.call_proc("auction_pkg.create_auction",
                                  [uid, product_id, f["auction_type"], float(f["start_price"]), reserve,
                                   float(f.get("min_increment") or 100), start, end], [int])
            flash("Auction created.", "success")
            return redirect(url_for("auction_detail", auction_id=aid))
        except ValueError:
            flash("Please fill all prices and dates correctly.", "danger")
        except oracledb.DatabaseError as e:
            flash(db.friendly_error(e), "danger")
    defaults = dict(start_time=datetime.now().strftime("%Y-%m-%dT%H:%M"),
                    end_time=(datetime.now() + timedelta(days=3)).strftime("%Y-%m-%dT%H:%M"))
    return render_template("auction_form.html", product=product, form=f or defaults)


@app.route("/seller/auction/<int:auction_id>/cancel", methods=["POST"])
@login_required()
def cancel_auction(auction_id):
    try:
        db.call_proc("auction_pkg.cancel_auction", [auction_id, current_user()["id"]])
        flash("Auction cancelled.", "info")
    except oracledb.DatabaseError as e:
        flash(db.friendly_error(e), "danger")
    return redirect(request.referrer or url_for("index"))


@app.route("/seller/delivery/<int:delivery_id>", methods=["POST"])
@login_required("SELLER")
def update_delivery(delivery_id):
    try:
        db.call_proc("app_pkg.update_delivery", [delivery_id, current_user()["id"],
                                                 request.form["status"], request.form.get("note") or None])
        flash("Delivery status updated.", "success")
    except oracledb.DatabaseError as e:
        flash(db.friendly_error(e), "danger")
    return redirect(url_for("seller_dashboard"))


# ----------------------------------------------------------------------
# administrator
# ----------------------------------------------------------------------
@app.route("/admin")
@login_required("ADMIN")
def admin_dashboard():
    counts = db.query_one("""
        SELECT (SELECT COUNT(*) FROM users WHERE role = 'BUYER')  buyers,
               (SELECT COUNT(*) FROM users WHERE role = 'SELLER') sellers,
               (SELECT COUNT(*) FROM products)                    products,
               (SELECT COUNT(*) FROM auctions WHERE status = 'ACTIVE')    active,
               (SELECT COUNT(*) FROM auctions WHERE status = 'SCHEDULED') scheduled,
               (SELECT COUNT(*) FROM auctions WHERE status = 'CLOSED')    closed,
               (SELECT COUNT(*) FROM bids)                        bids,
               (SELECT NVL(SUM(amount), 0) FROM payments WHERE status = 'PAID') sales,
               (SELECT NVL(SUM(platform_fee), 0) FROM payments WHERE status = 'PAID') fees,
               (SELECT COUNT(*) FROM payments WHERE status = 'PENDING') pending_payments
          FROM dual""")
    ending = db.query("""SELECT * FROM v_active_auctions ORDER BY end_time FETCH FIRST 6 ROWS ONLY""")
    audit = db.query("SELECT * FROM audit_log ORDER BY audit_id DESC FETCH FIRST 8 ROWS ONLY")
    mv = db.query_one("SELECT last_refresh_date, staleness FROM user_mviews WHERE mview_name = 'MV_AUCTION_STATS'")
    jobs = db.query("""SELECT job_name, enabled, state, last_start_date, next_run_date
                         FROM user_scheduler_jobs ORDER BY job_name""")
    monthly = db.query("""SELECT TO_CHAR(TRUNC(bid_time, 'MM'), 'Mon YYYY') AS month, COUNT(*) AS bids
                            FROM bids GROUP BY TRUNC(bid_time, 'MM') ORDER BY TRUNC(bid_time, 'MM')""")
    return render_template("admin_dashboard.html", c=counts, ending=ending, audit=audit, mv=mv,
                           jobs=jobs, monthly=monthly)


@app.route("/admin/close-expired", methods=["POST"])
@login_required("ADMIN")
def admin_close_expired():
    (n,) = db.call_proc("auction_pkg.close_expired_auctions", [], [int])
    flash(f"Closing job finished: {n} auction(s) closed.", "success")
    return redirect(request.referrer or url_for("admin_dashboard"))


@app.route("/admin/refresh-stats", methods=["POST"])
@login_required("ADMIN")
def admin_refresh_stats():
    db.call_proc("dbms_mview.refresh", ["MV_AUCTION_STATS", "C"])
    flash("Materialized view MV_AUCTION_STATS refreshed.", "success")
    return redirect(request.referrer or url_for("admin_reports"))


@app.route("/admin/users")
@login_required("ADMIN")
def admin_users():
    role = request.args.get("role", "")
    sql = """SELECT u.*, (SELECT COUNT(*) FROM bids b WHERE b.bidder_id = u.user_id) AS bids,
                    (SELECT COUNT(*) FROM products p WHERE p.seller_id = u.user_id) AS products
               FROM users u"""
    params = {}
    if role:
        sql += " WHERE role = :r"
        params["r"] = role
    users = db.query(sql + " ORDER BY u.user_id", params)
    return render_template("admin_users.html", users=users, role=role)


@app.route("/admin/users/<int:user_id>/status", methods=["POST"])
@login_required("ADMIN")
def admin_user_status(user_id):
    try:
        db.call_proc("app_pkg.set_user_status", [current_user()["id"], user_id, request.form["status"]])
        flash("User status updated.", "success")
    except oracledb.DatabaseError as e:
        flash(db.friendly_error(e), "danger")
    return redirect(url_for("admin_users", role=request.args.get("role", "")))


@app.route("/admin/auctions")
@login_required("ADMIN")
def admin_auctions():
    status = request.args.get("status", "")
    sql = "SELECT * FROM v_auction_list"
    params = {}
    if status:
        sql += " WHERE status = :s"
        params["s"] = status
    auctions = db.query(sql + " ORDER BY auction_id DESC", params)
    return render_template("admin_auctions.html", auctions=auctions, status=status)


@app.route("/admin/auctions/<int:auction_id>/close", methods=["POST"])
@login_required("ADMIN")
def admin_force_close(auction_id):
    try:
        db.call_proc("auction_pkg.close_auction", [auction_id, "Y"])
        a = db.query_one("SELECT result, winner_name FROM v_auction_list WHERE auction_id = :a", {"a": auction_id})
        flash(f"Auction #{auction_id} closed: {a['result']}" +
              (f", winner {a['winner_name']}" if a["winner_name"] else ""), "success")
    except oracledb.DatabaseError as e:
        flash(db.friendly_error(e), "danger")
    return redirect(request.referrer or url_for("admin_auctions"))


REPORTS = {
    "bids_per_auction": ("Total bids per auction",
                         "SELECT * FROM v_bids_per_auction WHERE total_bids > 0 ORDER BY total_bids DESC"),
    "completed": ("Completed auctions",
                  """SELECT auction_id, product_name, category_name, seller_name, auction_type, result,
                            start_price, reserve_price, final_price, bid_count, winner_name, end_time,
                            payment_status, delivery_status
                       FROM v_completed_auctions ORDER BY end_time DESC"""),
    "sellers": ("Seller activity", "SELECT * FROM v_seller_activity ORDER BY gross_sales DESC"),
    "categories": ("Category statistics (live view)", "SELECT * FROM v_category_stats ORDER BY total_sales DESC"),
    "mv_stats": ("Category x month statistics (materialized view)",
                 """SELECT category_name, TO_CHAR(auction_month, 'YYYY-MM') AS month, total_auctions, sold,
                           reserve_not_met, no_bids, total_bids, total_sales, avg_sale_price, highest_sale
                      FROM mv_auction_stats ORDER BY auction_month DESC, total_sales DESC"""),
    "rollup": ("Sales by city and category (ROLLUP)",
               """SELECT DECODE(GROUPING(u.city), 1, 'ALL CITIES', u.city) AS city,
                         DECODE(GROUPING(c.name), 1, '-- subtotal --', c.name) AS category,
                         COUNT(*) AS items_sold, SUM(pay.amount) AS sales, SUM(pay.platform_fee) AS fees
                    FROM payments pay JOIN users u ON u.user_id = pay.seller_id
                    JOIN auctions a ON a.auction_id = pay.auction_id
                    JOIN products p ON p.product_id = a.product_id
                    JOIN categories c ON c.category_id = p.category_id
                   GROUP BY ROLLUP (u.city, c.name)
                   ORDER BY GROUPING(u.city), u.city, GROUPING(c.name), c.name"""),
    "never_bid": ("Buyers who never placed a bid (MINUS)",
                  """SELECT user_id, full_name, email, city FROM users WHERE role = 'BUYER'
                     MINUS
                     SELECT u.user_id, u.full_name, u.email, u.city FROM users u JOIN bids b ON b.bidder_id = u.user_id"""),
    "interested": ("Buyers who bid AND watch auctions (INTERSECT)",
                   """SELECT u.user_id, u.full_name, u.city FROM users u JOIN bids b ON b.bidder_id = u.user_id
                      INTERSECT
                      SELECT u.user_id, u.full_name, u.city FROM users u JOIN watchlist w ON w.user_id = u.user_id
                      ORDER BY 1"""),
    "engaged": ("All engaged users: bidders, watchers and reviewers (UNION)",
                """SELECT u.user_id, u.full_name, 'BIDDER' AS activity FROM users u
                    WHERE u.user_id IN (SELECT bidder_id FROM bids)
                   UNION
                   SELECT u.user_id, u.full_name, 'WATCHER' FROM users u
                    WHERE u.user_id IN (SELECT user_id FROM watchlist)
                   UNION
                   SELECT u.user_id, u.full_name, 'REVIEWER' FROM users u
                    WHERE u.user_id IN (SELECT reviewer_id FROM reviews)
                   ORDER BY 1, 3"""),
    "above_avg": ("Sales above the average sale price (nested subquery)",
                  """SELECT v.auction_id, v.product_name, v.category_name, v.current_price AS sale_price
                       FROM v_auction_list v
                      WHERE v.result = 'SOLD'
                        AND v.current_price > (SELECT AVG(current_price) FROM auctions WHERE result = 'SOLD')
                      ORDER BY v.current_price DESC"""),
    "outbid": ("Buyers outbid in auctions they did not win (correlated EXISTS)",
               """SELECT u.user_id, u.full_name, u.city,
                         (SELECT COUNT(DISTINCT b.auction_id) FROM bids b JOIN auctions a ON a.auction_id = b.auction_id
                           WHERE b.bidder_id = u.user_id AND a.status = 'CLOSED'
                             AND NVL(a.winner_id, -1) <> u.user_id) AS auctions_lost
                    FROM users u
                   WHERE u.role = 'BUYER'
                     AND EXISTS (SELECT 1 FROM bids b JOIN auctions a ON a.auction_id = b.auction_id
                                  WHERE b.bidder_id = u.user_id AND a.status = 'CLOSED'
                                    AND NVL(a.winner_id, -1) <> u.user_id)
                   ORDER BY auctions_lost DESC"""),
    "fragments": ("Distributed fragments: auctions per site (UNION ALL over DB links)",
                  "SELECT site, status, COUNT(*) AS auctions FROM v_auctions_global GROUP BY site, status ORDER BY site, status"),
}


@app.route("/admin/reports")
@app.route("/admin/reports/<name>")
@login_required("ADMIN")
def admin_reports(name="bids_per_auction"):
    if name not in REPORTS:
        abort(404)
    title, sql = REPORTS[name]
    error = None
    try:
        rows = db.query(sql)
    except oracledb.DatabaseError as e:
        rows, error = [], db.friendly_error(e)
    columns = list(rows[0].keys()) if rows else []
    return render_template("admin_reports.html", reports=REPORTS, name=name, title=title, sql=sql,
                           rows=rows, columns=columns, error=error)


@app.route("/admin/audit")
@login_required("ADMIN")
def admin_audit():
    table = request.args.get("table", "")
    op = request.args.get("op", "")
    sql = "SELECT * FROM audit_log WHERE 1 = 1"
    params = {}
    if table:
        sql += " AND table_name = :t"
        params["t"] = table
    if op:
        sql += " AND operation = :o"
        params["o"] = op
    logs = db.query(sql + " ORDER BY audit_id DESC FETCH FIRST 200 ROWS ONLY", params)
    tables = [r["table_name"] for r in db.query("SELECT DISTINCT table_name FROM audit_log ORDER BY 1")]
    ops = [r["operation"] for r in db.query("SELECT DISTINCT operation FROM audit_log ORDER BY 1")]
    summary = db.query("""SELECT operation, COUNT(*) AS n FROM audit_log GROUP BY operation ORDER BY n DESC""")
    return render_template("admin_audit.html", logs=logs, tables=tables, ops=ops, table=table, op=op,
                           summary=summary)


if __name__ == "__main__":
    db.init_pool()
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", 5000)), debug=False, threaded=True)
