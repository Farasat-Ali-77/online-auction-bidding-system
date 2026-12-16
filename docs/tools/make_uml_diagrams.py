"""Render the UML diagrams used in the project report.

  uml_use_case.png            use case diagram (hand-built SVG)
  uml_activity_auction.png    activity diagram: life of one auction
  uml_sequence_place_bid.png  sequence diagram: placing a bid
  uml_state_auction.png       state machine of AUCTIONS.STATUS / RESULT
  uml_class_object_types.png  class diagram of the Oracle object types

The four Mermaid diagrams are drawn by mermaid.js (loaded from the jsDelivr
CDN) inside Microsoft Edge, driven by Playwright; the use case diagram is a
plain SVG produced below.  Output goes to docs/screenshots/design.

    python docs/tools/make_uml_diagrams.py
"""
import html
import math
import os
from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "docs", "screenshots", "design")
MERMAID = "https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.min.js"
NAVY = "#1f3a5f"

# ---------------------------------------------------------------- use case
def use_case_svg():
    W, H = 1500, 1075
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" '
           f'viewBox="0 0 {W} {H}" font-family="Segoe UI, Arial, sans-serif">',
           '<defs><marker id="open" markerWidth="12" markerHeight="12" refX="10" refY="5" orient="auto">'
           '<path d="M0,0 L10,5 L0,10" fill="none" stroke="#475467" stroke-width="1.4"/></marker>'
           '<marker id="tri" markerWidth="18" markerHeight="18" refX="15" refY="8" orient="auto">'
           '<path d="M1,1 L15,8 L1,15 Z" fill="#fff" stroke="#1b2330" stroke-width="1.4"/></marker></defs>',
           f'<rect width="{W}" height="{H}" fill="#fff"/>']
    # system boundary
    bx0, by0, bx1, by1 = 240, 40, 1225, 1040
    out.append(f'<rect x="{bx0}" y="{by0}" width="{bx1-bx0}" height="{by1-by0}" rx="6" '
               f'fill="#f8fafc" stroke="{NAVY}" stroke-width="2.5"/>')
    out.append(f'<text x="{(bx0+bx1)/2}" y="{by0+30}" text-anchor="middle" font-size="20" '
               f'font-weight="700" fill="{NAVY}">Online Auction and Bidding System</text>')

    uc = {}   # name -> (cx, cy, rx, ry)

    def usecase(key, cx, cy, text, rx=178, ry=33, fill="#ffffff", stroke=NAVY):
        uc[key] = (cx, cy, rx, ry)
        out.append(f'<ellipse cx="{cx}" cy="{cy}" rx="{rx}" ry="{ry}" fill="{fill}" '
                   f'stroke="{stroke}" stroke-width="1.8"/>')
        lines = text.split("\n")
        y0 = cy - (len(lines) - 1) * 9 + 5
        for i, ln in enumerate(lines):
            out.append(f'<text x="{cx}" y="{y0 + i*18}" text-anchor="middle" font-size="15" '
                       f'fill="#1b2330">{ln}</text>')

    def actor(x, y, label, sub=None):
        c = "#1b2330"
        out.append(f'<circle cx="{x}" cy="{y-48}" r="14" fill="#fff" stroke="{c}" stroke-width="2"/>')
        out.append(f'<line x1="{x}" y1="{y-34}" x2="{x}" y2="{y+8}" stroke="{c}" stroke-width="2"/>')
        out.append(f'<line x1="{x-24}" y1="{y-20}" x2="{x+24}" y2="{y-20}" stroke="{c}" stroke-width="2"/>')
        out.append(f'<line x1="{x}" y1="{y+8}" x2="{x-19}" y2="{y+40}" stroke="{c}" stroke-width="2"/>')
        out.append(f'<line x1="{x}" y1="{y+8}" x2="{x+19}" y2="{y+40}" stroke="{c}" stroke-width="2"/>')
        out.append(f'<text x="{x}" y="{y+64}" text-anchor="middle" font-size="16" font-weight="700" '
                   f'fill="{c}">{label}</text>')
        if sub:
            out.append(f'<text x="{x}" y="{y+83}" text-anchor="middle" font-size="12.5" '
                       f'fill="#667085">{sub}</text>')

    def edge_point(key, px, py):
        cx, cy, rx, ry = uc[key]
        dx, dy = px - cx, py - cy
        t = 1 / math.sqrt((dx / rx) ** 2 + (dy / ry) ** 2)
        return cx + t * dx, cy + t * dy

    def assoc(ax, ay, key):
        # attach to the ellipse's nearest side so lines never cut other use cases
        cx, cy, rx, ry = uc[key]
        ex, ey = (cx - rx, cy) if ax < cx else (cx + rx, cy)
        out.append(f'<line x1="{ax}" y1="{ay}" x2="{ex:.1f}" y2="{ey:.1f}" stroke="#475467" '
                   f'stroke-width="1.5"/>')

    def include(src, dst, label="«include»", side=1):
        sx, sy, _, sry = uc[src]
        dx_, dy_, _, dry = uc[dst]
        y1 = sy + (sry if dy_ > sy else -sry)
        y2 = dy_ - (dry if dy_ > sy else -dry)
        out.append(f'<line x1="{sx}" y1="{y1}" x2="{dx_}" y2="{y2}" stroke="#475467" '
                   f'stroke-width="1.5" stroke-dasharray="7 5" marker-end="url(#open)"/>')
        out.append(f'<text x="{sx + 10*side}" y="{(y1+y2)/2 + 5}" font-size="13" fill="#475467" '
                   f'text-anchor="{"start" if side > 0 else "end"}" font-style="italic">{label}</text>')

    L, R = 480, 1015
    usecase("browse", L, 135, "Browse and search\nlive auctions")
    usecase("detail", L, 245, "View auction details\nand bid history")
    usecase("register", L, 355, "Register / log in")
    usecase("bid", L, 485, "Place bid", fill="#fff8f2", stroke="#e8833a")
    usecase("watch", L, 595, "Manage watchlist")
    usecase("pay", L, 705, "Pay for won item\n(mock payment)")
    usecase("review", L, 815, "Rate and review seller")
    usecase("track", L, 925, "Track delivery")

    usecase("products", R, 120, "Add / edit / remove\nproducts")
    usecase("auction", R, 220, "Create / cancel auction")
    usecase("delivery", R, 320, "Update delivery status")
    usecase("users", R, 435, "Block / unblock users")
    usecase("reports", R, 535, "View reports, statistics\nand audit log")
    usecase("force", R, 635, "Force-close auction")
    usecase("winner", R, 750, "Declare winner and\ncreate payment", fill="#eef4ff")
    usecase("expire", R, 865, "Close expired auctions")
    usecase("stats", R, 960, "Refresh statistics (MV)", ry=30)

    include("force", "winner", side=1)
    include("expire", "winner", side=1)

    # actors
    actor(110, 230, "Visitor", "not logged in")
    actor(110, 690, "Buyer")
    actor(1390, 230, "Seller")
    actor(1390, 610, "Administrator")
    actor(1390, 900, "Scheduler", "DBMS_SCHEDULER job")

    # Buyer is a specialised Visitor (generalisation arrow points to the parent)
    out.append('<line x1="110" y1="628" x2="110" y2="326" stroke="#1b2330" stroke-width="1.6" '
               'marker-end="url(#tri)"/>')

    for k in ("browse", "detail", "register"):
        assoc(136, 210, k)
    for k in ("bid", "watch", "pay", "review", "track"):
        assoc(136, 670, k)
    for k in ("products", "auction", "delivery"):
        assoc(1364, 210, k)
    for k in ("users", "reports", "force", "expire", "stats"):
        assoc(1364, 590, k)
    for k in ("expire", "stats"):
        assoc(1364, 880, k)

    out.append(f'<text x="{bx1 - 10}" y="{by1 - 12}" text-anchor="end" font-size="12" fill="#667085">'
               'Seller and Administrator also use "Register / log in"; lines omitted for clarity.</text>')
    out.append('</svg>')
    return "\n".join(out)


# ---------------------------------------------------------------- state machine
def state_svg():
    W, H = 1470, 665
    ink, line = "#1b2330", "#475467"
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" '
         'font-family="Segoe UI, Arial, sans-serif">',
         '<defs><marker id="a" markerWidth="12" markerHeight="12" refX="10" refY="5" orient="auto">'
         f'<path d="M0,0 L10,5 L0,10" fill="none" stroke="{line}" stroke-width="1.6"/></marker></defs>',
         f'<rect width="{W}" height="{H}" fill="#fff"/>',
         f'<text x="24" y="36" font-size="20" font-weight="700" fill="{NAVY}">'
         'State machine diagram: AUCTIONS.STATUS and RESULT</text>']

    def state(cx, cy, w, label, h=48, fill="#eef4ff"):
        o.append(f'<rect x="{cx-w/2}" y="{cy-h/2}" width="{w}" height="{h}" rx="12" fill="{fill}" '
                 f'stroke="{NAVY}" stroke-width="1.8"/>')
        o.append(f'<text x="{cx}" y="{cy+6}" text-anchor="middle" font-size="16" font-weight="600" '
                 f'fill="{ink}">{label}</text>')

    def path(d):
        o.append(f'<path d="{d}" fill="none" stroke="{line}" stroke-width="1.6" marker-end="url(#a)"/>')

    def label(x, y, lines, anchor="middle", size=14, italic=False):
        for i, t in enumerate(lines if isinstance(lines, list) else [lines]):
            o.append(f'<text x="{x}" y="{y + i*18}" text-anchor="{anchor}" font-size="{size}" '
                     f'fill="{ink}"{" font-style=\"italic\"" if italic else ""}>{t}</text>')

    # composite state CLOSED
    o.append(f'<rect x="900" y="80" width="545" height="420" rx="14" fill="#f8fafc" stroke="{NAVY}" stroke-width="2"/>')
    o.append(f'<path d="M900,112 H1445" stroke="{NAVY}" stroke-width="1.4"/>')
    o.append(f'<text x="1172" y="102" text-anchor="middle" font-size="16" font-weight="700" fill="{ink}">CLOSED</text>')

    # pseudo states
    o.append(f'<circle cx="90" cy="300" r="11" fill="{ink}"/>')                 # initial
    o.append(f'<circle cx="940" cy="300" r="9" fill="{ink}"/>')                 # initial inside CLOSED
    o.append(f'<circle cx="1172" cy="600" r="14" fill="#fff" stroke="{ink}" stroke-width="2"/>'
             f'<circle cx="1172" cy="600" r="8" fill="{ink}"/>')                # final
    o.append(f'<polygon points="1090,282 1108,300 1090,318 1072,300" fill="#fff" stroke="{NAVY}" stroke-width="1.8"/>')

    state(330, 150, 200, "SCHEDULED")
    state(660, 300, 150, "ACTIVE")
    state(660, 600, 150, "CANCELLED", fill="#fef3f2")
    state(1335, 170, 190, "NO_BIDS", h=44, fill="#ffffff")
    state(1335, 300, 190, "RESERVE_NOT_MET", h=44, fill="#ffffff")
    state(1335, 430, 190, "SOLD", h=44, fill="#ecfdf3")

    # top level transitions
    path("M102,300 H583");                         label(225, 272, ["create_auction", "(start time now)"])
    path("M95,289 C 125,200 165,150 228,150");     label(118, 104, ["create_auction", "(start time in future)"])
    path("M430,165 C 530,165 610,200 632,273");    label(585, 228, "job: start time reached", anchor="end")
    path("M430,135 C 600,85 800,95 898,130");      label(665, 88, "job: end time passed before start")
    path("M705,276 C 705,222 790,228 737,290");    label(770, 228, "place_bid", anchor="start")
    path("M735,310 H898");                         label(818, 340, ["job: end time reached", "or admin force-close"])
    path("M660,324 V574");                         label(674, 440, ["cancel_auction", "(admin, or seller if no bids)"], anchor="start")
    path("M330,174 C 330,460 450,600 583,600");    label(318, 470, ["cancel_auction", "(seller or admin)"], anchor="end")
    path("M1172,500 V584")
    path("M735,600 H1156")

    # inside CLOSED: polymorphic determine_winner() picks the result
    path("M949,300 H1070");                        label(1008, 288, "determine_winner()", size=13)
    path("M1100,290 C 1150,200 1180,170 1238,170"); label(1150, 205, "no bids", anchor="end", size=13)
    path("M1108,300 H1238");                       label(1175, 270, ["highest bid", "below reserve"], size=13)
    path("M1100,310 C 1150,400 1180,430 1238,430"); label(1145, 405, ["winner found,", "payment created"], anchor="end", size=13)
    label(1172, 488, "RESERVE_NOT_MET is possible only for RESERVE auctions", size=12, italic=True)
    o.append("</svg>")
    return "\n".join(o)


# ---------------------------------------------------------------- activity (swimlanes)
def activity_svg():
    W, H = 980, 1240
    ink, line = "#1b2330", "#475467"
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" '
         'font-family="Segoe UI, Arial, sans-serif">',
         '<defs><marker id="b" markerUnits="userSpaceOnUse" markerWidth="11" markerHeight="11" refX="10" refY="5" orient="auto">'
         f'<path d="M0,0 L10,5 L0,10 Z" fill="{line}"/></marker></defs>',
         f'<rect width="{W}" height="{H}" fill="#fff"/>',
         f'<text x="20" y="30" font-size="19" font-weight="700" fill="{NAVY}">'
         'Activity diagram: life cycle of an auction (swimlanes)</text>']
    top, bot = 46, H - 12
    lanes = [(20, 265, "Seller"), (265, 520, "Buyer"), (520, 960, "System (Flask + Oracle database)")]
    for x0, x1, name in lanes:
        o.append(f'<rect x="{x0}" y="{top}" width="{x1-x0}" height="{bot-top}" fill="none" '
                 f'stroke="{NAVY}" stroke-width="1.6"/>')
        o.append(f'<rect x="{x0}" y="{top}" width="{x1-x0}" height="34" fill="#eef4ff" '
                 f'stroke="{NAVY}" stroke-width="1.6"/>')
        o.append(f'<text x="{(x0+x1)/2}" y="{top+23}" text-anchor="middle" font-size="16" '
                 f'font-weight="700" fill="{ink}">{name}</text>')

    fills = {"S": ("#eef4ff", NAVY), "B": ("#fff8f2", "#e8833a"),
             "D": ("#f2f4f7", "#475467"), "R": ("#ecfdf3", "#039855")}

    def text(x, y, lines, anchor="middle", size=14.5, italic=False, weight=None):
        lines = lines if isinstance(lines, list) else [lines]
        y0 = y - (len(lines) - 1) * 9 + 5
        for i, t in enumerate(lines):
            o.append(f'<text x="{x}" y="{y0 + i*18}" text-anchor="{anchor}" font-size="{size}" fill="{ink}"'
                     + (' font-style="italic"' if italic else "")
                     + (f' font-weight="{weight}"' if weight else "") + f'>{t}</text>')

    def act(cx, cy, w, lines, kind, h=50):
        f, st = fills[kind]
        o.append(f'<rect x="{cx-w/2}" y="{cy-h/2}" width="{w}" height="{h}" rx="16" fill="{f}" '
                 f'stroke="{st}" stroke-width="1.7"/>')
        text(cx, cy, lines)

    def dec(cx, cy, lines, hw=62, hh=36):
        o.append(f'<polygon points="{cx},{cy-hh} {cx+hw},{cy} {cx},{cy+hh} {cx-hw},{cy}" '
                 f'fill="#fff" stroke="{NAVY}" stroke-width="1.7"/>')
        text(cx, cy, lines, size=13.5)

    def arrow(*pts):
        d = " ".join(f"{x},{y}" for x, y in pts)
        o.append(f'<polyline points="{d}" fill="none" stroke="{line}" stroke-width="1.6" '
                 'marker-end="url(#b)"/>')

    def lab(x, y, t, anchor="start"):
        text(x, y, t, anchor=anchor, size=13, italic=True)

    def final(cx, cy):
        o.append(f'<circle cx="{cx}" cy="{cy}" r="13" fill="#fff" stroke="{ink}" stroke-width="2"/>'
                 f'<circle cx="{cx}" cy="{cy}" r="7.5" fill="{ink}"/>')

    S, B, D, SIDE = 142, 392, 690, 910
    # seller starts
    o.append(f'<circle cx="{S}" cy="100" r="11" fill="{ink}"/>')
    arrow((S, 111), (S, 128))
    act(S, 155, 215, ["Add a product", "APP_PKG.add_product"], "S")
    arrow((S, 180), (S, 203))
    act(S, 230, 215, ["Create an auction", "(NORMAL or RESERVE)"], "S")
    arrow((S + 108, 230), (D - 64, 230))
    dec(D, 230, ["start time", "in future?"])
    arrow((D, 266), (D, 283));                    lab(D + 13, 279, "[yes]")
    act(D, 310, 280, ["Status SCHEDULED; scheduler job", "activates it at the start time"], "D")
    arrow((D + 62, 230), (SIDE, 230), (SIDE, 380), (D + 142, 380));  lab(D + 72, 222, "[no]")
    arrow((D, 335), (D, 363))
    act(D, 390, 280, ["Status ACTIVE", "(listed on the home page)"], "D")
    arrow((D - 140, 390), (B + 107, 390))
    act(B, 390, 210, ["Place a bid", "POST /auction/{id}/bid"], "B")
    arrow((B, 415), (B, 470), (D - 142, 470))
    act(D, 470, 280, ["place_bid: SAVEPOINT, then", "SELECT ... FOR UPDATE WAIT 10"], "D")
    arrow((D, 495), (D, 517))
    dec(D, 555, ["valid", "bid?"], hw=52)
    arrow((D - 52, 555), (B + 107, 555));          text((D - 52 + B + 105) / 2, 543, "[no] rollback", size=13, italic=True)
    act(B, 555, 210, ["See the error message", "(rejected bid is logged)"], "B")
    arrow((B - 105, 555), (276, 555), (276, 400), (B - 107, 400));  lab(282, 478, "[retry]")
    arrow((D, 591), (D, 613));                     lab(D + 13, 607, "[yes]")
    act(D, 640, 280, ["INSERT bid, UPDATE price; triggers", "write AUDIT_LOG; COMMIT"], "D")
    arrow((D, 665), (D, 684))
    dec(D, 722, ["end time", "reached?"])
    arrow((D + 62, 722), (SIDE + 14, 722), (SIDE + 14, 400), (D + 142, 400));  lab(D + 72, 714, "[no] more bids")
    arrow((D, 758), (D, 778));                     lab(D + 13, 773, "[yes]")
    act(D, 805, 280, ["close_auction (job or admin):", "determine_winner()"], "D")
    arrow((D, 830), (D, 847))
    dec(D, 885, ["winner", "found?"])
    arrow((D + 62, 885), (SIDE, 885), (SIDE, 1000))
    text((D + 62 + SIDE) / 2 + 6, 858, ["[no] NO_BIDS /", "RESERVE_NOT_MET"], size=12.5, italic=True)
    final(SIDE, 1014)
    arrow((D, 921), (D, 938));                     lab(D + 13, 934, "[yes]")
    act(D, 965, 280, ["Result SOLD, winner set,", "PAYMENTS row = PENDING"], "R")
    arrow((D - 140, 965), (B + 107, 965))
    act(B, 965, 210, ["Pay for the won item", "APP_PKG.make_payment"], "B")
    arrow((B, 990), (B, 1045), (S + 109, 1045))
    act(S, 1045, 215, ["Ship it: delivery", "SHIPPED, DELIVERED"], "S")
    arrow((S, 1070), (S, 1125), (B - 107, 1125))
    act(B, 1125, 210, ["Rate and review", "the seller"], "B")
    arrow((B, 1150), (B, 1182))
    final(B, 1196)
    o.append("</svg>")
    return "\n".join(o)


# ---------------------------------------------------------------- sequence (place a bid)
def sequence_svg():
    W, H = 1075, 1010
    ink, line, orange = "#1b2330", "#475467", "#e8833a"
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" '
         'font-family="Segoe UI, Arial, sans-serif">',
         '<defs><marker id="s" markerUnits="userSpaceOnUse" markerWidth="11" markerHeight="11" refX="10" refY="5" orient="auto">'
         f'<path d="M0,0 L10,5 L0,10 Z" fill="{ink}"/></marker>'
         '<marker id="r" markerUnits="userSpaceOnUse" markerWidth="11" markerHeight="11" refX="10" refY="5" orient="auto">'
         f'<path d="M0,0 L10,5 L0,10" fill="none" stroke="{ink}" stroke-width="1.4"/></marker></defs>',
         f'<rect width="{W}" height="{H}" fill="#fff"/>',
         f'<text x="18" y="28" font-size="19" font-weight="700" fill="{NAVY}">Sequence diagram: placing a bid</text>']
    X = {"buyer": 62, "web": 185, "flask": 345, "pkg": 590, "auc": 790, "bids": 895, "log": 1005}
    names = {"web": "Browser", "flask": "Flask app", "pkg": "AUCTION_PKG", "auc": "AUCTIONS",
             "bids": "BIDS", "log": "AUDIT_LOG"}
    top, bottom = 62, H - 18
    for k, x in X.items():
        o.append(f'<line x1="{x}" y1="{top + 40}" x2="{x}" y2="{bottom}" stroke="#98a2b3" '
                 'stroke-width="1.3" stroke-dasharray="6 4"/>')
        if k == "buyer":
            o.append(f'<circle cx="{x}" cy="{top + 6}" r="8" fill="#fff" stroke="{ink}" stroke-width="1.6"/>'
                     f'<path d="M{x},{top+14} V{top+28} M{x-11},{top+19} H{x+11} M{x},{top+28} L{x-9},{top+38} '
                     f'M{x},{top+28} L{x+9},{top+38}" stroke="{ink}" stroke-width="1.6" fill="none"/>'
                     f'<text x="{x}" y="{top + 56}" text-anchor="middle" font-size="14" font-weight="700" '
                     f'fill="{ink}">Buyer</text>')
        else:
            w = {"pkg": 118, "log": 104, "bids": 76, "auc": 100}.get(k, 104)
            o.append(f'<rect x="{x - w/2}" y="{top}" width="{w}" height="38" rx="4" fill="#eef4ff" '
                     f'stroke="{NAVY}" stroke-width="1.5"/><text x="{x}" y="{top + 24}" text-anchor="middle" '
                     f'font-size="14" font-weight="600" fill="{ink}">{names[k]}</text>')
    n = [0]

    def num(x, y):
        n[0] += 1
        o.append(f'<circle cx="{x}" cy="{y}" r="8.5" fill="{ink}"/><text x="{x}" y="{y + 3.8}" '
                 f'text-anchor="middle" font-size="10.5" font-weight="700" fill="#fff">{n[0]}</text>')

    def msg(a, b, y, text, reply=False):
        x1, x2 = X[a], X[b]
        d = 1 if x2 > x1 else -1
        o.append(f'<line x1="{x1 + 9*d}" y1="{y}" x2="{x2 - 2*d}" y2="{y}" stroke="{ink}" stroke-width="1.4"'
                 + (' stroke-dasharray="5 4" marker-end="url(#r)"' if reply else ' marker-end="url(#s)"') + "/>")
        o.append(f'<text x="{(x1 + x2) / 2}" y="{y - 6}" text-anchor="middle" font-size="13.5" fill="{ink}">{text}</text>')
        num(x1, y)

    def self_msg(a, y, text):
        x = X[a]
        o.append(f'<path d="M{x + 9},{y} H{x + 34} V{y + 14} H{x + 4}" fill="none" stroke="{ink}" '
                 'stroke-width="1.4" marker-end="url(#s)"/>')
        o.append(f'<text x="{x + 42}" y="{y + 11}" font-size="13.5" fill="{ink}">{text}</text>')
        num(x, y)

    def frame(x0, x1, y0, y1, kind, guard):
        o.append(f'<rect x="{x0}" y="{y0}" width="{x1 - x0}" height="{y1 - y0}" fill="none" stroke="{orange}" '
                 'stroke-width="1.4"/>')
        o.append(f'<path d="M{x0},{y0} H{x0 + 44} V{y0 + 12} L{x0 + 37},{y0 + 19} H{x0} Z" fill="#fff8f2" '
                 f'stroke="{orange}" stroke-width="1.2"/><text x="{x0 + 6}" y="{y0 + 14}" font-size="12.5" '
                 f'font-weight="700" fill="{ink}">{kind}</text>')
        o.append(f'<text x="{x0 + 52}" y="{y0 + 14}" font-size="12.5" font-style="italic" fill="{ink}">{guard}</text>')

    def else_line(x0, x1, y, guard):
        o.append(f'<line x1="{x0}" y1="{y}" x2="{x1}" y2="{y}" stroke="{orange}" stroke-width="1.2" stroke-dasharray="6 4"/>')
        o.append(f'<text x="{x0 + 8}" y="{y + 14}" font-size="12.5" font-style="italic" fill="{ink}">{guard}</text>')

    msg("buyer", "web", 140, "enter bid amount")
    msg("web", "flask", 173, "POST /auction/{id}/bid")
    self_msg("flask", 200, "role = BUYER?")
    msg("flask", "pkg", 250, "callproc place_bid(id, user, amount)")
    self_msg("pkg", 277, "SAVEPOINT sp_before_bid, check bidder")
    msg("pkg", "auc", 328, "SELECT ... FOR UPDATE WAIT 10")
    frame(318, 1058, 344, 836, "alt", "[row still locked by another bid after 10 s]")
    msg("auc", "pkg", 384, "ORA-30006 wait timeout", reply=True)
    msg("pkg", "log", 416, "log REJECTED_BID (autonomous transaction)")
    msg("pkg", "flask", 448, "ORA-20016 auction busy", reply=True)
    else_line(318, 1058, 464, "[lock acquired]")
    msg("auc", "pkg", 502, "auction row (locked)", reply=True)
    frame(328, 1048, 518, 826, "alt", "[own auction, auction not active, or amount below minimum next bid]")
    self_msg("pkg", 550, "ROLLBACK TO SAVEPOINT sp_before_bid")
    msg("pkg", "log", 598, "log REJECTED_BID (autonomous transaction)")
    msg("pkg", "flask", 630, "ORA-20013 / -20014 / -20015", reply=True)
    else_line(328, 1048, 646, "[valid bid]")
    msg("pkg", "bids", 684, "INSERT INTO bids")
    msg("bids", "log", 716, "trg_audit_bids")
    msg("pkg", "auc", 748, "UPDATE current_price, bid_count")
    msg("auc", "log", 780, "trg_audit_auctions")
    self_msg("pkg", 788, "COMMIT (row lock released)")
    msg("pkg", "flask", 820, "OUT p_bid_id", reply=True)
    msg("flask", "web", 874, "redirect with message", reply=True)
    frame(120, 410, 890, 976, "loop", "[every 5 s]")
    msg("web", "flask", 932, "GET /api/auction/{id}")
    msg("flask", "web", 964, "JSON: price, time left", reply=True)
    o.append("</svg>")
    return "\n".join(o)


# ---------------------------------------------------------------- mermaid
CLASS = r"""
classDiagram
  direction TB
  class AUCTION_TYPE {
    <<abstract>>
    +NUMBER auction_id
    +VARCHAR2 product_name
    +NUMBER seller_id
    +NUMBER start_price
    +NUMBER current_price
    +NUMBER min_increment
    +NUMBER bid_count
    +DATE start_time
    +DATE end_time
    +VARCHAR2 status
    +get_highest_bid() NUMBER
    +get_highest_bid_id() NUMBER
    +get_highest_bidder() NUMBER
    +is_auction_active() VARCHAR2
    +min_next_bid() NUMBER
    +time_left_minutes() NUMBER
    +determine_winner()* NUMBER
    +describe() VARCHAR2
    +format_pkr(p_amount)$ VARCHAR2
    +sort_key() NUMBER  [MAP]
  }
  class NORMAL_AUCTION_TYPE {
    <<final>>
    +normal_auction_type(p_auction_id) constructor
    +determine_winner() NUMBER  [overriding]
    +describe() VARCHAR2  [overriding]
  }
  class RESERVE_AUCTION_TYPE {
    <<final>>
    +NUMBER reserve_price
    +reserve_auction_type(p_auction_id) constructor
    +is_reserve_met() VARCHAR2
    +determine_winner() NUMBER  [overriding]
    +describe() VARCHAR2  [overriding]
  }
  class AUCTION_PKG {
    <<PL/SQL package>>
    +get_auction(p_auction_id) AUCTION_TYPE
    +place_bid(p_auction_id, p_bidder_id, p_amount, p_bid_id)
    +close_auction(p_auction_id, p_force)
    +close_expired_auctions(p_closed)
    -declare_winner(p_auc)
  }
  class AUCTION_SNAPSHOTS {
    <<object table>>
    rows OF AUCTION_TYPE
  }
  AUCTION_TYPE <|-- NORMAL_AUCTION_TYPE
  AUCTION_TYPE <|-- RESERVE_AUCTION_TYPE
  AUCTION_PKG ..> AUCTION_TYPE : factory returns subtype
  AUCTION_SNAPSHOTS ..> AUCTION_TYPE : stores
"""

PAGE = """<!DOCTYPE html><html><head><meta charset="utf-8"><style>
body{margin:0;background:#fff;font-family:"Segoe UI",Arial,sans-serif}
#wrap{display:inline-block;padding:22px 26px}
h1{margin:0 0 10px;font-size:20px;color:#1f3a5f}
.legend{margin-top:10px;font-size:14px;color:#344054}
.legend .k{display:inline-block;width:16px;height:12px;border:1.5px solid;margin:0 6px 0 18px;vertical-align:-1px;border-radius:3px}
.legend .k:first-child{margin-left:0}
.k.seller{background:#eef4ff;border-color:#1f3a5f}.k.buyer{background:#fff8f2;border-color:#e8833a}
.k.db{background:#f2f4f7;border-color:#475467}.k.res{background:#ecfdf3;border-color:#039855}
</style><script src="%s"></script></head><body><div id="wrap">
<h1>%s</h1><pre class="mermaid">%s</pre>%s</div>
<script>
mermaid.initialize({startOnLoad:false, theme:"base", securityLevel:"loose",
  themeVariables:{fontFamily:'"Segoe UI", Arial, sans-serif', fontSize:"15px",
    primaryColor:"#eef4ff", primaryBorderColor:"#1f3a5f", primaryTextColor:"#1b2330",
    lineColor:"#475467", secondaryColor:"#f8fafc", tertiaryColor:"#ffffff",
    actorBkg:"#eef4ff", actorBorder:"#1f3a5f", noteBkgColor:"#fff8f2", noteBorderColor:"#e8833a",
    labelBoxBkgColor:"#fff8f2", labelBoxBorderColor:"#e8833a"},
  flowchart:{curve:"basis", nodeSpacing:40, rankSpacing:42, htmlLabels:true, useMaxWidth:false},
  sequence:{useMaxWidth:false, mirrorActors:false, width:128, height:46, actorMargin:22, messageMargin:16, boxMargin:6, boxTextMargin:4, noteMargin:6, wrap:false, messageFontSize:16, actorFontSize:16},
  state:{nodeSpacing:50, rankSpacing:60, useMaxWidth:false}, class:{useMaxWidth:false}});
mermaid.run({querySelector:".mermaid"}).then(()=>{document.body.dataset.done="1"})
  .catch(e=>{document.body.dataset.done="err:"+(e.message||e.str||JSON.stringify(e))});
</script></body></html>"""

DIAGRAMS = [
    ("uml_class_object_types", "Class diagram: Oracle object types for auctions", CLASS, ""),
]


def main():
    os.makedirs(OUT, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge")
        page = browser.new_page(viewport={"width": 1600, "height": 1000}, device_scale_factor=2)

        page.set_content('<html><body style="margin:0">' + use_case_svg() + "</body></html>")
        page.locator("svg").screenshot(path=os.path.join(OUT, "uml_use_case.png"))
        print("saved uml_use_case.png")

        page.set_content('<html><body style="margin:0">' + state_svg() + "</body></html>")
        page.locator("svg").screenshot(path=os.path.join(OUT, "uml_state_auction.png"))
        print("saved uml_state_auction.png")

        page.set_content('<html><body style="margin:0">' + activity_svg() + "</body></html>")
        page.locator("svg").screenshot(path=os.path.join(OUT, "uml_activity_auction.png"))
        print("saved uml_activity_auction.png")

        page.set_content('<html><body style="margin:0">' + sequence_svg() + "</body></html>")
        page.locator("svg").screenshot(path=os.path.join(OUT, "uml_sequence_place_bid.png"))
        print("saved uml_sequence_place_bid.png")

        for name, title, src, extra in DIAGRAMS:
            page.set_content(PAGE % (MERMAID, title, html.escape(src, quote=False), extra), wait_until="networkidle")
            page.wait_for_function("document.body.dataset.done", timeout=30000)
            state = page.evaluate("document.body.dataset.done")
            if state != "1":
                raise SystemExit(f"{name}: mermaid failed: {state}")
            page.locator("#wrap").screenshot(path=os.path.join(OUT, name + ".png"))
            print("saved", name + ".png")
        browser.close()


if __name__ == "__main__":
    main()
