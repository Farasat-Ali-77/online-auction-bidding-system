"""
Generates the sample CSV files that SQL*Loader loads into the AUCTION schema.

    python generate_sample_data.py

Dates are generated relative to *now*, so after every fresh setup there are:
  * past auctions  (ended over the last ~6 months -> closed by AUCTION_PKG after loading)
  * active auctions (running now, ending within the next week)
  * scheduled auctions (starting in the next few days)
Bids are spread over several months, so the interval-partitioned BIDS table
gets one partition per month.

Sample logins:  admin@example.com / admin123      everyone else / pass123
"""
import csv
import os
import random
from datetime import datetime, timedelta

from werkzeug.security import generate_password_hash

random.seed(2026)
OUT = os.path.dirname(os.path.abspath(__file__))
NOW = datetime.now().replace(second=0, microsecond=0)
FMT = "%Y-%m-%d %H:%M:%S"

CITIES = ["KARACHI", "LAHORE", "ISLAMABAD"]

# ----------------------------------------------------------------------
# Users
# ----------------------------------------------------------------------
SELLERS = [
    ("Ali Raza", "KARACHI"), ("Sana Tariq", "LAHORE"), ("Usman Qureshi", "ISLAMABAD"),
    ("Hira Siddiqui", "KARACHI"), ("Bilal Ahmed", "LAHORE"), ("Ayesha Khan", "ISLAMABAD"),
    ("Hamza Sheikh", "KARACHI"), ("Fatima Noor", "LAHORE"), ("Zain Abbas", "ISLAMABAD"),
    ("Mariam Javed", "KARACHI"),
]
BUYERS = [
    ("Ahmed Hassan", "KARACHI"), ("Zara Malik", "LAHORE"), ("Imran Shah", "ISLAMABAD"),
    ("Nida Farooq", "KARACHI"), ("Saad Iqbal", "LAHORE"), ("Amna Rehman", "ISLAMABAD"),
    ("Faisal Mehmood", "KARACHI"), ("Rabia Aslam", "LAHORE"), ("Kashif Ali", "ISLAMABAD"),
    ("Sadia Butt", "KARACHI"), ("Omar Farid", "LAHORE"), ("Hina Yousaf", "ISLAMABAD"),
    ("Talha Anwar", "KARACHI"), ("Mehwish Akram", "LAHORE"), ("Junaid Khalid", "ISLAMABAD"),
    ("Sobia Nasir", "KARACHI"), ("Waqas Haider", "LAHORE"), ("Iqra Saleem", "ISLAMABAD"),
    ("Danish Riaz", "KARACHI"), ("Maham Zafar", "LAHORE"), ("Adnan Saeed", "ISLAMABAD"),
    ("Kiran Shahid", "KARACHI"), ("Fahad Mirza", "LAHORE"), ("Laiba Hussain", "ISLAMABAD"),
]


def email_of(name):
    return name.lower().replace(" ", ".") + "@example.com"


def phone():
    return "03" + str(random.randint(0, 4)) + str(random.randint(0, 9)) + "-" + str(random.randint(1000000, 9999999))


users = []           # dicts
uid = 1
pass_hash = None
users.append(dict(user_id=uid, full_name="System Administrator", email="admin@example.com",
                  password_hash=generate_password_hash("admin123"), role="ADMIN",
                  phone="021-111-222-333", city="KARACHI", status="ACTIVE",
                  created_at=(NOW - timedelta(days=240)).strftime(FMT)))
for name, city in SELLERS:
    uid += 1
    users.append(dict(user_id=uid, full_name=name, email=email_of(name),
                      password_hash=generate_password_hash("pass123"), role="SELLER",
                      phone=phone(), city=city, status="ACTIVE",
                      created_at=(NOW - timedelta(days=random.randint(200, 230))).strftime(FMT)))
for name, city in BUYERS:
    uid += 1
    users.append(dict(user_id=uid, full_name=name, email=email_of(name),
                      password_hash=generate_password_hash("pass123"), role="BUYER",
                      phone=phone(), city=city, status="ACTIVE",
                      created_at=(NOW - timedelta(days=random.randint(200, 230))).strftime(FMT)))
# one blocked buyer to show the admin "block" feature and bid rejection
users[-1]["status"] = "BLOCKED"

seller_ids = [u["user_id"] for u in users if u["role"] == "SELLER"]
buyer_ids = [u["user_id"] for u in users if u["role"] == "BUYER" and u["status"] == "ACTIVE"]

# ----------------------------------------------------------------------
# Products  (category_id matches 07_load_prepare.sql)
# ----------------------------------------------------------------------
CATALOG = {
    1: [("Samsung 55\" 4K Smart LED TV", 95000, "Crystal UHD, HDR10+, built-in apps."),
        ("Sony WH-1000XM5 Headphones", 70000, "Noise cancelling wireless headphones."),
        ("Canon EOS 250D DSLR Camera", 140000, "24.1MP DSLR with 18-55mm kit lens."),
        ("JBL Charge 5 Bluetooth Speaker", 32000, "Waterproof portable speaker, 20h battery."),
        ("PlayStation 5 Slim", 150000, "Disc edition with one controller."),
        ("Apple Watch Series 9", 105000, "45mm GPS, midnight aluminium case."),
        ("DJI Mini 3 Drone", 160000, "Lightweight 4K camera drone with RC.")],
    2: [("iPhone 14 Pro 256GB", 260000, "Deep purple, battery health 91%, PTA approved."),
        ("Samsung Galaxy S23 Ultra", 240000, "12GB/256GB, phantom black, with box."),
        ("Google Pixel 7 Pro", 150000, "Hazel, non-PTA, excellent camera."),
        ("Xiaomi Redmi Note 13 Pro", 72000, "8GB/256GB, brand new sealed."),
        ("OnePlus 11 5G", 135000, "16GB/256GB titan black."),
        ("Infinix Zero 30", 58000, "Golden hour, 12GB RAM, 1 month used."),
        ("Vivo V29", 98000, "Magic maroon, complete box.")],
    3: [("Dell XPS 13 Laptop", 280000, "Core i7 13th gen, 16GB RAM, 512GB SSD."),
        ("MacBook Air M2", 300000, "8GB/256GB midnight, battery cycles 40."),
        ("HP Pavilion Gaming Laptop", 185000, "Ryzen 5, GTX 1650, 16GB RAM."),
        ("Lenovo ThinkPad T14", 160000, "Core i5, 16GB, business laptop."),
        ("Custom Gaming PC RTX 3060", 250000, "Ryzen 7 5700X, 32GB, 1TB NVMe."),
        ("ASUS 27\" 165Hz Monitor", 65000, "QHD IPS gaming monitor."),
        ("Logitech MX Master 3S", 22000, "Wireless productivity mouse.")],
    4: [("Honda CD 70 2022", 135000, "Karachi number, single owner."),
        ("Suzuki GS 150 2021", 260000, "Excellent condition, all documents."),
        ("Yamaha YBR 125G 2023", 430000, "Black, 8,000 km driven."),
        ("Toyota Corolla GLi 2015", 3100000, "Lahore registered, genuine paint."),
        ("Suzuki Alto VXR 2022", 2300000, "Islamabad number, 25,000 km."),
        ("Honda Civic Oriel 2018", 4800000, "Automatic, sunroof, first owner."),
        ("Electric Scooter Xiaomi 4 Pro", 120000, "Top speed 25 km/h, 55 km range.")],
    5: [("Rolex Datejust 36 (Pre-owned)", 2200000, "Steel and gold, papers included."),
        ("Casio G-Shock GA-2100", 28000, "Carbon core guard, black."),
        ("Seiko Presage Cocktail Time", 110000, "Automatic, blue dial."),
        ("22K Gold Bangles Set", 650000, "Two bangles, 3 tola total."),
        ("Tissot PRX Quartz", 125000, "40mm steel bracelet."),
        ("Pearl Necklace Set", 85000, "Freshwater pearls with earrings."),
        ("Citizen Eco-Drive Chronograph", 70000, "Solar powered, sapphire glass.")],
    6: [("Sheesham Wood Dining Table (6 Seater)", 180000, "Solid sheesham with 6 chairs."),
        ("L-Shaped Sofa Set", 150000, "Velvet fabric, grey, 7 seater."),
        ("King Size Bed with Mattress", 210000, "Wooden bed, orthopaedic mattress."),
        ("Dawlance Inverter AC 1.5 Ton", 145000, "2 seasons used, chill mode."),
        ("Haier Refrigerator 18 cu ft", 120000, "Inverter, silver, 1 year used."),
        ("Persian Hand-Knotted Rug", 260000, "8x10 ft, wool, vintage."),
        ("Office Chair Ergonomic", 35000, "Mesh back, adjustable armrests.")],
    7: [("Bridal Lehenga (Designer)", 350000, "Hand-embroidered, worn once."),
        ("Men's Wool Sherwani", 95000, "Off-white with matching khussa."),
        ("Leather Jacket (Genuine)", 30000, "Brown, size L."),
        ("Nike Air Jordan 1 Retro", 65000, "Size 43, original box."),
        ("Pashmina Shawl", 45000, "Hand-woven Kashmiri pashmina."),
        ("Ray-Ban Aviator Sunglasses", 32000, "Gold frame, green lens."),
        ("Designer Handbag", 75000, "Leather tote, dust bag included.")],
    8: [("Antique Mughal Brass Vase", 90000, "19th century, engraved."),
        ("Signed Cricket Bat (1992 Squad)", 500000, "Signed by the World Cup squad, with certificate."),
        ("Oil Painting - Truck Art", 60000, "Original canvas, 24x36 in."),
        ("Vintage Pakistani Stamp Collection", 75000, "1947-1980 mint stamps album."),
        ("Calligraphy Artwork (Framed)", 55000, "Hand-made Arabic calligraphy."),
        ("Old Coins Collection", 40000, "British India and early Pakistan coins."),
        ("Handmade Sindhi Ajrak Wall Hanging", 18000, "Block printed, large.")],
    9: [("Treadmill Motorized 2HP", 150000, "Foldable, 12 programs."),
        ("CA Cricket Bat Plus 15000", 38000, "English willow, grade 1."),
        ("Mountain Bicycle 27.5\"", 85000, "Aluminium frame, 21 gears."),
        ("Adjustable Dumbbells 24kg Pair", 55000, "Quick-select weights."),
        ("Yonex Badminton Racket Astrox", 30000, "Strung, with cover."),
        ("Football Adidas Al Rihla (Pro)", 22000, "Official match ball replica."),
        ("Home Gym Multi-Station", 210000, "Cable machine with bench.")],
    10: [("Complete Harry Potter Box Set", 22000, "Hardcover, 7 books."),
         ("Diwan-e-Ghalib (Rare 1950 Print)", 45000, "Collector's edition."),
         ("Engineering Textbooks Bundle", 15000, "12 books, Bahria syllabus."),
         ("Encyclopaedia Britannica Set", 60000, "32 volumes, 2010 edition."),
         ("Signed First Edition Novel", 35000, "Urdu fiction, author signed."),
         ("Kindle Paperwhite (11th Gen)", 38000, "16GB with leather cover."),
         ("Quran (Hand-written Manuscript Replica)", 80000, "Gold-leaf replica, boxed.")],
}

# product photos: product name -> image URL, found by find_product_images.py (free Wikimedia Commons images)
IMAGES = {}
_img_csv = os.path.join(os.path.dirname(os.path.abspath(__file__)), "product_images.csv")
if os.path.exists(_img_csv):
    with open(_img_csv, encoding="utf-8", newline="") as f:
        IMAGES = {r["product_name"]: r["image_url"] for r in csv.DictReader(f)}

products = []
pid = 0
for cat_id, items in CATALOG.items():
    for name, base, desc in items:
        pid += 1
        seller = random.choice(seller_ids)
        cond = random.choice(["NEW", "USED", "USED", "REFURBISHED"]) if cat_id != 10 else random.choice(["NEW", "USED"])
        products.append(dict(product_id=pid, seller_id=seller, category_id=cat_id, name=name,
                             description=desc, item_condition=cond, image_url=IMAGES.get(name, ""), status="ACTIVE",
                             created_at=(NOW - timedelta(days=random.randint(190, 199))).strftime(FMT),
                             base=base))

# ----------------------------------------------------------------------
# Auctions and bids
# ----------------------------------------------------------------------
def nice(x):
    """round a price to something a human would type"""
    step = 100 if x < 20000 else 500 if x < 200000 else 5000 if x < 2000000 else 25000
    return max(step, int(round(x / step) * step))


random.shuffle(products)
auction_products = products[:62]            # 8 products are left without auction (seller can create one)
auctions, bids = [], []
aid, bid_id = 0, 0

plan = (["PAST"] * 40) + (["ACTIVE"] * 16) + (["SCHEDULED"] * 6)
for prod, kind in zip(auction_products, plan):
    aid += 1
    base = prod["base"]
    start_price = nice(base * random.uniform(0.45, 0.7))
    increment = nice(start_price * 0.02)
    atype = "RESERVE" if random.random() < 0.3 else "NORMAL"
    reserve = nice(base * random.uniform(0.85, 1.05)) if atype == "RESERVE" else None

    if kind == "PAST":
        end = NOW - timedelta(days=random.randint(1, 175), hours=random.randint(0, 23))
        start = end - timedelta(days=random.randint(3, 10))
        n_bids = random.choice([0, 1, 3, 4, 5, 6, 7, 8, 9, 10, 12])
        bid_until = end
    elif kind == "ACTIVE":
        start = NOW - timedelta(days=random.randint(1, 5), hours=random.randint(0, 20))
        end = NOW + timedelta(hours=random.randint(2, 24 * 7))
        n_bids = random.choice([0, 1, 2, 3, 4, 5, 6, 8])
        bid_until = NOW - timedelta(minutes=5)
    else:
        start = NOW + timedelta(days=random.randint(1, 3), hours=random.randint(0, 12))
        end = start + timedelta(days=random.randint(3, 7))
        n_bids = 0
        bid_until = None

    # build an increasing bid sequence
    price, count, last_bidder = start_price, 0, None
    times = []
    if n_bids:
        span = (bid_until - start).total_seconds()
        times = sorted(start + timedelta(seconds=random.uniform(0.02, 0.98) * span) for _ in range(n_bids))
    for t in times:
        bidder = random.choice([b for b in buyer_ids if b != last_bidder])
        amount = start_price if count == 0 else nice(price + increment * random.choice([1, 1, 2, 3, 5]))
        if count > 0 and amount < price + increment:
            amount = price + increment
        bid_id += 1
        bids.append(dict(bid_id=bid_id, auction_id=aid, bidder_id=bidder, bid_amount=amount,
                         bid_time=t.strftime(FMT)))
        price, count, last_bidder = amount, count + 1, bidder

    status = "SCHEDULED" if kind == "SCHEDULED" else "ACTIVE"   # PAST ones are closed after loading
    auctions.append(dict(auction_id=aid, product_id=prod["product_id"], auction_type=atype,
                         start_price=start_price, reserve_price=reserve if reserve else "",
                         min_increment=increment, current_price=price, bid_count=count,
                         start_time=start.strftime(FMT), end_time=end.strftime(FMT), status=status,
                         created_at=(start - timedelta(hours=random.randint(1, 48))).strftime(FMT)))

products.sort(key=lambda p: p["product_id"])


def write(name, rows, cols):
    with open(os.path.join(OUT, name), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, quoting=csv.QUOTE_MINIMAL)
        w.writerow(cols)
        for r in rows:
            w.writerow([r[c] for c in cols])
    print(f"{name:15s} {len(rows):5d} rows")


write("users.csv", users, ["user_id", "full_name", "email", "password_hash", "role", "phone", "city", "status", "created_at"])
write("products.csv", products, ["product_id", "seller_id", "category_id", "name", "description", "item_condition", "image_url", "status", "created_at"])
write("auctions.csv", auctions, ["auction_id", "product_id", "auction_type", "start_price", "reserve_price", "min_increment", "current_price", "bid_count", "start_time", "end_time", "status", "created_at"])
write("bids.csv", bids, ["bid_id", "auction_id", "bidder_id", "bid_amount", "bid_time"])
