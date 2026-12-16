"""
Finds a free photo for every sample product and writes product_images.csv
(product name -> image URL).  generate_sample_data.py reads that file, so the
sample data gets real pictures without typing any URLs by hand.

Each product has a ranked list of Wikipedia articles; the first article whose
main image is freely licensed (Wikimedia Commons) is used.  The image URL is a
500 px thumbnail on thumb.wikimedia.org.

    python database/data/find_product_images.py            # refresh the CSV
    python database/data/find_product_images.py --sheet    # also save a contact sheet to review
"""
import csv
import io
import json
import os
import sys
import time
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "product_images.csv")
UA = {"User-Agent": "OABS-student-project/1.0 (educational sample data)"}
API = "https://en.wikipedia.org/w/api.php"

# product name -> Wikipedia articles to try, best first
CANDIDATES = {
    'Samsung 55" 4K Smart LED TV': ["Smart TV", "LED-backlit LCD", "Television set"],
    "Sony WH-1000XM5 Headphones": ["Sony WH-1000XM5", "Sony WH-1000XM4", "Headphones"],
    "Canon EOS 250D DSLR Camera": ["Canon EOS 250D", "Canon EOS 200D", "Digital single-lens reflex camera"],
    "JBL Charge 5 Bluetooth Speaker": ["JBL Charge", "Wireless speaker", "Loudspeaker"],
    "PlayStation 5 Slim": ["PlayStation 5"],
    "Apple Watch Series 9": ["Apple Watch Series 9", "Apple Watch"],
    "DJI Mini 3 Drone": ["DJI Mini 3 Pro", "DJI Mavic", "Quadcopter"],
    "iPhone 14 Pro 256GB": ["iPhone 14 Pro"],
    "Samsung Galaxy S23 Ultra": ["Samsung Galaxy S23", "Samsung Galaxy S22"],
    "Google Pixel 7 Pro": ["Pixel 7", "Pixel 7 Pro", "Nexus 5X", "Pixel 4a"],
    "Xiaomi Redmi Note 13 Pro": ["Redmi Note 13", "Redmi Note 12", "Redmi"],
    "OnePlus 11 5G": ["OnePlus 11", "OnePlus 12", "OnePlus 10 Pro", "OnePlus 9", "OnePlus 7T"],
    "Infinix Zero 30": ["Infinix Zero 30", "Infinix Note 30", "Samsung Galaxy A54 5G"],
    "Vivo V29": ["Vivo V29", "Vivo X90", "Samsung Galaxy A34 5G", "Smartphone"],
    "Dell XPS 13 Laptop": ["Dell XPS", "Laptop"],
    "MacBook Air M2": ["MacBook Air (Apple silicon)", "MacBook Air"],
    "HP Pavilion Gaming Laptop": ["Laptop", "Omen (computer)"],
    "Lenovo ThinkPad T14": ["ThinkPad T series", "ThinkPad"],
    "Custom Gaming PC RTX 3060": ["Gaming computer", "GeForce 30 series", "Personal computer"],
    'ASUS 27" 165Hz Monitor': ["Computer monitor", "Liquid-crystal display"],
    "Logitech MX Master 3S": ["Logitech MX Master", "Computer mouse"],
    "Honda CD 70 2022": ["Honda CD70"],
    "Suzuki GS 150 2021": ["Suzuki GS150", "Suzuki GS series", "Suzuki GN125"],
    "Yamaha YBR 125G 2023": ["Yamaha YBR125"],
    "Toyota Corolla GLi 2015": ["Toyota Corolla (E170)", "Toyota Corolla (E160)", "Toyota Corolla"],
    "Suzuki Alto VXR 2022": ["Suzuki Alto"],
    "Honda Civic Oriel 2018": ["Honda Civic (tenth generation)", "Honda Civic"],
    "Electric Scooter Xiaomi 4 Pro": ["Electric kick scooter", "Motorized scooter", "Kick scooter"],
    "Rolex Datejust 36 (Pre-owned)": ["Rolex Datejust", "Rolex"],
    "Casio G-Shock GA-2100": ["G-Shock", "Casio F-91W", "Digital watch", "Casio"],
    "Seiko Presage Cocktail Time": ["Automatic watch", "Seiko 5"],
    "22K Gold Bangles Set": ["Bangle", "Gold jewellery"],
    "Tissot PRX Quartz": ["Watch", "Swiss watch", "Wristwatch", "Quartz clock"],
    "Pearl Necklace Set": ["Pearl necklace", "Pearl", "Necklace"],
    "Citizen Eco-Drive Chronograph": ["Eco-Drive", "Chronograph"],
    "Sheesham Wood Dining Table (6 Seater)": ["Dining room", "Table (furniture)"],
    "L-Shaped Sofa Set": ["Couch", "Sectional sofa"],
    "King Size Bed with Mattress": ["Bed", "Bed size"],
    "Dawlance Inverter AC 1.5 Ton": ["Air conditioning", "Split system"],
    "Haier Refrigerator 18 cu ft": ["Refrigerator"],
    "Persian Hand-Knotted Rug": ["Persian carpet", "Carpet"],
    "Office Chair Ergonomic": ["Office chair"],
    "Bridal Lehenga (Designer)": ["Zardozi", "Embroidery", "Lehenga"],
    "Men's Wool Sherwani": ["Sherwani", "Achkan"],
    "Leather Jacket (Genuine)": ["Flight jacket"],
    "Nike Air Jordan 1 Retro": ["Air Jordan", "Sneakers"],
    "Pashmina Shawl": ["Pashmina", "Shawl"],
    "Ray-Ban Aviator Sunglasses": ["Eyewear"],
    "Designer Handbag": ["Handbag", "Tote bag"],
    "Antique Mughal Brass Vase": ["Lota (vessel)", "Vase"],
    "Signed Cricket Bat (1992 Squad)": ["Cricket bat", "Cricket World Cup Trophy", "1992 Cricket World Cup", "Autograph"],
    "Oil Painting - Truck Art": ["Truck art in South Asia"],
    "Vintage Pakistani Stamp Collection": ["Postage stamps and postal history of Pakistan", "Stamp collecting"],
    "Calligraphy Artwork (Framed)": ["Islamic calligraphy", "Arabic calligraphy"],
    "Old Coins Collection": ["Coin collecting", "Numismatics"],
    "Handmade Sindhi Ajrak Wall Hanging": ["Ajrak"],
    "Treadmill Motorized 2HP": ["Treadmill"],
    "CA Cricket Bat Plus 15000": ["Cricket ball"],
    'Mountain Bicycle 27.5"': ["Mountain bike"],
    "Adjustable Dumbbells 24kg Pair": ["Dumbbell"],
    "Yonex Badminton Racket Astrox": ["Shuttlecock"],
    "Football Adidas Al Rihla (Pro)": ["Adidas Al Rihla", "Ball (association football)"],
    "Home Gym Multi-Station": ["Weight machine", "Weight training"],
    "Complete Harry Potter Box Set": ["Box set", "Hardcover", "Book"],
    "Diwan-e-Ghalib (Rare 1950 Print)": ["Diwan-e-Ghalib", "Ghalib"],
    "Engineering Textbooks Bundle": ["Textbook"],
    "Encyclopaedia Britannica Set": ["Encyclopaedia Britannica", "Encyclopedia", "Encyclopaedia Britannica Eleventh Edition"],
    "Signed First Edition Novel": ["Book collecting", "Autograph", "First edition", "Novel"],
    "Kindle Paperwhite (11th Gen)": ["E-reader", "Amazon Kindle", "Kindle Paperwhite"],
    "Quran (Hand-written Manuscript Replica)": ["Quranic manuscripts", "Quran", "Mushaf"],
}


def lead_images(titles):
    """Free lead image (500 px thumbnail) for each Wikipedia article title."""
    q = urllib.parse.urlencode({"action": "query", "prop": "pageimages", "piprop": "thumbnail",
                                "pithumbsize": 500, "redirects": 1, "format": "json",
                                "titles": "|".join(titles)})
    with urllib.request.urlopen(urllib.request.Request(f"{API}?{q}", headers=UA), timeout=30) as r:
        data = json.load(r)["query"]
    alias = {}
    for k in ("normalized", "redirects"):
        for m in data.get(k, []):
            alias[m["from"]] = m["to"]
    found = {p["title"]: p["thumbnail"]["source"].split("?")[0]
             for p in data.get("pages", {}).values() if "thumbnail" in p}
    out = {}
    for t in titles:
        t2 = t
        while t2 in alias:
            t2 = alias[t2]
        if t2 in found:
            out[t] = found[t2]
    return out


def main():
    titles = sorted({t for ts in CANDIDATES.values() for t in ts})
    images = {}
    for i in range(0, len(titles), 40):                 # API limit: 50 titles per request
        images.update(lead_images(titles[i:i + 40]))
        time.sleep(1)
    rows, used = [], set()
    for product, tries in CANDIDATES.items():
        pick = next(((t, images[t]) for t in tries if t in images and images[t] not in used), None)
        if pick is None:
            print("NO IMAGE:", product, tries)
            continue
        used.add(pick[1])
        rows.append({"product_name": product, "article": pick[0], "image_url": pick[1]})
    with open(OUT, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["product_name", "article", "image_url"])
        w.writeheader()
        w.writerows(rows)
    print(f"{len(rows)} of {len(CANDIDATES)} products have an image -> {OUT}")
    if "--sheet" in sys.argv:
        contact_sheet(rows, sys.argv[sys.argv.index("--sheet") + 1] if len(sys.argv) > sys.argv.index("--sheet") + 1 else "sheet.jpg")


def contact_sheet(rows, path):
    from PIL import Image, ImageDraw
    cell, cols = 200, 10
    sheet = Image.new("RGB", (cols * cell, ((len(rows) + cols - 1) // cols) * (cell + 28)), "white")
    d = ImageDraw.Draw(sheet)
    for i, r in enumerate(rows):
        x, y = (i % cols) * cell, (i // cols) * (cell + 28)
        try:
            with urllib.request.urlopen(urllib.request.Request(r["image_url"], headers=UA), timeout=30) as resp:
                im = Image.open(io.BytesIO(resp.read())).convert("RGB")
            im.thumbnail((cell - 6, cell - 6))
            sheet.paste(im, (x + 3, y + 3))
        except Exception as e:                           # noqa: BLE001  (show the failure on the sheet)
            d.text((x + 5, y + 80), f"FAILED {e}"[:30], fill="red")
        d.text((x + 3, y + cell + 2), f"{i + 1}. {r['product_name'][:30]}", fill="black")
        d.text((x + 3, y + cell + 14), f"   [{r['article'][:28]}]", fill="gray")
    sheet.save(path, quality=85)
    print("contact sheet:", path)


if __name__ == "__main__":
    main()
