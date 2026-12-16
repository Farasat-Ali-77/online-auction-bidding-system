"""Render the sample-data product photos as two gallery images for the report.

Reads database/data/product_images.csv (product name, Wikipedia article, image
URL), loads every image from Wikimedia in Microsoft Edge and saves
docs/screenshots/design/product_images_1.png and _2.png (35 products each).

    python docs/tools/make_product_gallery.py
"""
import csv
import html
import os
from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CSV = os.path.join(ROOT, "database", "data", "product_images.csv")
OUT = os.path.join(ROOT, "docs", "screenshots", "design")
PER_PAGE, COLS = 35, 5

PAGE = """<!DOCTYPE html><html><head><meta charset="utf-8"><style>
body{margin:0;background:#fff;font-family:"Segoe UI",Arial,sans-serif}
#g{display:grid;grid-template-columns:repeat(%d,186px);gap:10px;padding:12px;width:max-content}
.c{border:1px solid #d0d5dd;border-radius:8px;overflow:hidden;background:#fff}
.c .im{height:122px;display:flex;align-items:center;justify-content:center;background:#fff;border-bottom:1px solid #eaecf0}
.c img{max-width:100%%;max-height:122px;object-fit:contain}
.c .t{padding:5px 7px 6px;font-size:13px;line-height:1.25;color:#1b2330;height:34px;overflow:hidden}
.c .t b{color:#1f3a5f}
</style></head><body><div id="g">%s</div></body></html>"""


def main():
    with open(CSV, encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge")
        page = browser.new_page(viewport={"width": 1100, "height": 900}, device_scale_factor=2,
                                extra_http_headers={"User-Agent": "OABS-student-project/1.0 (educational sample data)"})
        for n in range(0, len(rows), PER_PAGE):
            cells = "".join(
                f'<div class="c"><div class="im"><img src="{html.escape(r["image_url"])}" '
                f'referrerpolicy="no-referrer"></div><div class="t"><b>{i + 1}.</b> '
                f'{html.escape(r["product_name"])}</div></div>'
                for i, r in enumerate(rows[n:n + PER_PAGE], start=n))
            page.set_content(PAGE % (COLS, cells), wait_until="networkidle", timeout=120000)
            page.wait_for_function("[...document.images].every(i => i.complete)", timeout=120000)
            broken = page.evaluate("[...document.images].filter(i => !i.naturalWidth).length")
            name = f"product_images_{n // PER_PAGE + 1}.png"
            page.locator("#g").screenshot(path=os.path.join(OUT, name))
            print("saved", name, "broken images:", broken)
        browser.close()


if __name__ == "__main__":
    main()
