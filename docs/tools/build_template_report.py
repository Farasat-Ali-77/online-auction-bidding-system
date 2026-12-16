"""
Builds docs/Project_Report_Online_Auction_System.docx on the university report
template (docs/template/Project_Report_Template.docx).

The template's cover page is kept exactly as it is; its instruction pages are
removed and the report follows the headings the template asks for.  Format:
Times New Roman 12 pt, 1.5 line spacing, sub-headings 13 pt, main headings
14 pt, every page numbered, the template's page border on every page.

Code excerpts are read from the real project files, so the report always
matches the code.  Run docs/tools/finalize_report.ps1 afterwards (Word updates
the table of contents and exports the PDF).

    python docs/tools/build_template_report.py
"""
import csv
import glob
import html
import io
import os
import re

from docx import Document
from docx.enum.section import WD_ORIENT, WD_SECTION
from docx.enum.style import WD_STYLE_TYPE
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_COLOR_INDEX
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Inches, Pt, RGBColor
from PIL import Image

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
SHOTS = os.path.join(ROOT, "docs", "screenshots")
DESIGN = os.path.join(SHOTS, "design")
TEMPLATE = os.path.join(ROOT, "docs", "template", "Project_Report_Template.docx")
OUT = os.path.join(ROOT, "docs", "Project_Report_Online_Auction_System.docx")

# Section 14: put the repository link here (e.g. "https://github.com/user/online-auction-system") and rebuild.
# While it is empty, the report shows a yellow placeholder instead.
GITHUB_URL = ""

FONT, MONO = "Times New Roman", "Consolas"
TEXT_W = 6.5                     # US Letter, 1" margins
WEB_W = 5.4                      # website screenshots: two per page (full resolution kept for zooming)
MAX_H = 8.3                      # figure height that still leaves room for its caption
LAND_W, LAND_H = 9.0, 5.9        # landscape pages
CONSOLE_IN_PER_PX = 0.0072       # same text size in every console screenshot (2x renders)
GREY = RGBColor(0x40, 0x40, 0x40)
COVER_PARAGRAPHS = 17            # paragraphs 0..16 of the template are the cover page

doc = Document(TEMPLATE)
fig_no, tab_no, lst_no = [0], [0], [0]


# ======================================================================
# template preparation
# ======================================================================
def strip_theme(el):
    for a in list(el.attrib):
        if "theme" in a.lower():
            del el.attrib[a]


def style_font(style, size, bold=None, italic=None, name=FONT, color=None):
    rpr = style.element.get_or_add_rPr()
    rf = rpr.find(qn("w:rFonts"))
    if rf is None:
        rf = OxmlElement("w:rFonts")
        rpr.insert(0, rf)
    strip_theme(rf)
    for a in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
        rf.set(qn(a), name)
    style.font.size = Pt(size)
    if bold is not None:
        style.font.bold = bold
    if italic is not None:
        style.font.italic = italic
    if color is not None:
        style.font.color.rgb = color
        strip_theme(rpr.find(qn("w:color")))


def prepare_template():
    body = doc.element.body
    blocks = [el for el in body.iterchildren() if el.tag != qn("w:sectPr")]
    for el in blocks[COVER_PARAGRAPHS:]:          # the template's instruction pages
        body.remove(el)
    # pin the cover's spacing so the new Normal style (1.5 lines) does not move it
    for p in doc.paragraphs[:COVER_PARAGRAPHS]:
        sp = p._p.get_or_add_pPr().get_or_add_spacing()
        if sp.get(qn("w:after")) is None:
            sp.set(qn("w:after"), "200")
        if sp.get(qn("w:line")) is None:
            sp.set(qn("w:line"), "276")
            sp.set(qn("w:lineRule"), "auto")
        if not p.text.strip() and not p._p.xpath(".//w:drawing"):
            rpr = p._p.pPr.find(qn("w:rPr"))
            if rpr is None:
                rpr = OxmlElement("w:rPr")
                p._p.pPr.append(rpr)
            if rpr.find(qn("w:sz")) is None:
                sz = OxmlElement("w:sz")
                sz.set(qn("w:val"), "22")
                rpr.append(sz)

    st = doc.styles
    normal = st["Normal"]
    style_font(normal, 12)
    normal.paragraph_format.line_spacing = 1.5
    normal.paragraph_format.space_after = Pt(6)
    normal.paragraph_format.space_before = Pt(0)
    for lvl, size, before, after in ((1, 14, 12, 8), (2, 13, 10, 4)):
        h = st[f"Heading {lvl}"]
        style_font(h, size, bold=True, italic=False, color=RGBColor(0, 0, 0))
        pf = h.paragraph_format
        pf.space_before, pf.space_after = Pt(before), Pt(after)
        pf.line_spacing = 1.15
        pf.keep_with_next = True
        pf.alignment = WD_ALIGN_PARAGRAPH.LEFT
    cap = st.add_style("Caption", WD_STYLE_TYPE.PARAGRAPH)
    cap.base_style = normal
    style_font(cap, 10, italic=True, color=GREY)
    cap.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
    cap.paragraph_format.line_spacing = 1.0
    cap.paragraph_format.space_after = Pt(10)

    # page numbers: none on the cover, "Page n" on every other page
    sec = doc.sections[0]
    sec.different_first_page_header_footer = True
    sec.first_page_footer.is_linked_to_previous = False
    sec.footer.is_linked_to_previous = False
    p = sec.footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.line_spacing = 1.0
    r = p.add_run("Page ")
    r.font.size = Pt(11)
    field(p, "PAGE", "2", size=11)


# bullet / numbered lists (the template has no list styles, so the numbering is defined here)
def _numbering_setup():
    numbering = doc.part.numbering_part.element
    ids = [int(x) for x in numbering.xpath("./w:abstractNum/@w:abstractNumId")] or [0]
    first_num = numbering.find(qn("w:num"))

    def abstract(aid, fmt, text):
        el = parse_xml(
            f'<w:abstractNum {nsdecls("w")} w:abstractNumId="{aid}"><w:multiLevelType w:val="singleLevel"/>'
            f'<w:lvl w:ilvl="0"><w:start w:val="1"/><w:numFmt w:val="{fmt}"/><w:lvlText w:val="{text}"/>'
            '<w:lvlJc w:val="left"/><w:pPr><w:ind w:left="720" w:hanging="360"/></w:pPr>'
            f'<w:rPr><w:rFonts w:ascii="{FONT}" w:hAnsi="{FONT}" w:cs="{FONT}" w:hint="default"/></w:rPr>'
            '</w:lvl></w:abstractNum>')
        if first_num is not None:
            first_num.addprevious(el)
        else:
            numbering.append(el)

    bullet_aid, decimal_aid = max(ids) + 1, max(ids) + 2
    abstract(bullet_aid, "bullet", "•")
    abstract(decimal_aid, "decimal", "%1.")
    return numbering, bullet_aid, decimal_aid


NUMBERING, BULLET_AID, DECIMAL_AID = None, None, None


def new_num(aid, restart=False):
    nums = [int(x) for x in NUMBERING.xpath("./w:num/@w:numId")] or [0]
    nid = max(nums) + 1
    over = ('<w:lvlOverride w:ilvl="0"><w:startOverride w:val="1"/></w:lvlOverride>' if restart else "")
    NUMBERING.append(parse_xml(f'<w:num {nsdecls("w")} w:numId="{nid}"><w:abstractNumId w:val="{aid}"/>{over}</w:num>'))
    return nid


# ======================================================================
# writing helpers
# ======================================================================
def field(paragraph, code, placeholder, size=None):
    r = paragraph.add_run()
    b = OxmlElement("w:fldChar"); b.set(qn("w:fldCharType"), "begin")
    t = OxmlElement("w:instrText"); t.set(qn("xml:space"), "preserve"); t.text = code
    s = OxmlElement("w:fldChar"); s.set(qn("w:fldCharType"), "separate")
    r._r.append(b); r._r.append(t); r._r.append(s)
    r2 = paragraph.add_run(placeholder)
    r3 = paragraph.add_run()
    e = OxmlElement("w:fldChar"); e.set(qn("w:fldCharType"), "end")
    r3._r.append(e)
    if size:
        for x in (r, r2, r3):
            x.font.size = Pt(size)


def hyperlink(p, url, text):
    """Clickable external link (blue, underlined)."""
    rid = p.part.relate_to(url, "http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink",
                           is_external=True)
    link = parse_xml(f'<w:hyperlink {nsdecls("w", "r")} r:id="{rid}" w:history="1">'
                     f'<w:r><w:rPr><w:color w:val="0563C1"/><w:u w:val="single"/></w:rPr>'
                     f'<w:t xml:space="preserve">{html.escape(text)}</w:t></w:r></w:hyperlink>')
    p._p.append(link)
    return link


def runs(p, text, size=None, italic=False, bold=False):
    """Add text with **bold** and `code` markup."""
    for part in re.split(r"(\*\*.+?\*\*|`[^`]+`)", text):
        if not part:
            continue
        if part.startswith("**"):
            r = p.add_run(part[2:-2]); r.bold = True
        elif part.startswith("`"):
            r = p.add_run(part[1:-1]); r.font.name = MONO
            r._element.rPr.rFonts.set(qn("w:hAnsi"), MONO)
            r.font.size = Pt((size or 12) - 1.5)
            r.font.color.rgb = RGBColor(0x8B, 0x1A, 0x1A)
        else:
            r = p.add_run(part)
            if size:
                r.font.size = Pt(size)
        if italic:
            r.italic = True
        if bold:
            r.bold = True
    return p


def P(text="", bold_lead=None, italic=False, size=None, align=WD_ALIGN_PARAGRAPH.JUSTIFY, space_after=None,
      keep_next=False):
    p = doc.add_paragraph()
    if bold_lead:
        r = p.add_run(bold_lead); r.bold = True
    runs(p, text, size=size, italic=italic)
    p.alignment = align
    if space_after is not None:
        p.paragraph_format.space_after = Pt(space_after)
    if keep_next:
        p.paragraph_format.keep_with_next = True
    return p


def H(text, lvl=1, new_page=False):
    h = doc.add_heading(text, level=lvl)
    if new_page:
        h.paragraph_format.page_break_before = True
    return h


def bullets(items, numbered=False):
    nid = new_num(DECIMAL_AID, restart=True) if numbered else BULLET_NUM
    for it in items:
        p = P(it) if isinstance(it, str) else P(it[1], bold_lead=it[0])
        numPr = p._p.get_or_add_pPr().get_or_add_numPr()
        numPr.get_or_add_ilvl().val = 0
        numPr.get_or_add_numId().val = nid
        p.paragraph_format.space_after = Pt(3)
        p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    doc.paragraphs[-1].paragraph_format.space_after = Pt(8)


def shade(cell, fill):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear"); shd.set(qn("w:color"), "auto"); shd.set(qn("w:fill"), fill)
    tcPr.append(shd)


def tblpr_add(t, el):
    """Insert a tblPr child in schema order (before shd/tblLayout/tblCellMar/tblLook)."""
    tblPr = t._tbl.tblPr
    order = ["w:tblBorders", "w:shd", "w:tblLayout", "w:tblCellMar", "w:tblLook"]
    later = order[order.index(el.tag.replace("{%s}" % el.nsmap["w"], "w:")) + 1:] if el.tag else []
    for name in later:
        nxt = tblPr.find(qn(name))
        if nxt is not None:
            nxt.addprevious(el)
            return
    tblPr.append(el)


def borders(t, color="7F7F7F", sz=4):
    b = OxmlElement("w:tblBorders")
    for e in ("top", "left", "bottom", "right", "insideH", "insideV"):
        x = OxmlElement(f"w:{e}")
        x.set(qn("w:val"), "single"); x.set(qn("w:sz"), str(sz)); x.set(qn("w:space"), "0"); x.set(qn("w:color"), color)
        b.append(x)
    tblpr_add(t, b)


def fixed_widths(t, widths):
    """Fixed layout so Word keeps the column widths (long URLs would otherwise stretch a column)."""
    lay = OxmlElement("w:tblLayout")
    lay.set(qn("w:type"), "fixed")
    tblpr_add(t, lay)
    tblW = t._tbl.tblPr.find(qn("w:tblW"))
    if tblW is not None:
        tblW.set(qn("w:type"), "dxa")
        tblW.set(qn("w:w"), str(int(sum(widths) * 1440)))
    for gc, w in zip(t._tbl.tblGrid.findall(qn("w:gridCol")), widths):
        gc.set(qn("w:w"), str(int(w * 1440)))


def cell_margins(t, top=50, bottom=50, left=100, right=100):
    mar = OxmlElement("w:tblCellMar")
    for k, v in (("top", top), ("left", left), ("bottom", bottom), ("right", right)):
        el = OxmlElement(f"w:{k}"); el.set(qn("w:w"), str(v)); el.set(qn("w:type"), "dxa"); mar.append(el)
    tblpr_add(t, mar)


def row_props(row, header=False):
    trPr = row._tr.get_or_add_trPr()
    el = OxmlElement("w:cantSplit"); el.set(qn("w:val"), "true"); trPr.append(el)
    if header:
        el = OxmlElement("w:tblHeader"); el.set(qn("w:val"), "true"); trPr.append(el)


def cell_para(cell, text, size, bold=False, color=None, align=WD_ALIGN_PARAGRAPH.LEFT):
    p = cell.paragraphs[0]
    p.paragraph_format.space_after = Pt(0)
    p.paragraph_format.line_spacing = 1.0
    p.alignment = align
    runs(p, str(text), size=size, bold=bold)
    if color is not None:
        for r in p.runs:
            r.font.color.rgb = color
    return p


def table(headers, rows, widths, caption, font=10.5):
    tab_no[0] += 1
    c = doc.add_paragraph(style="Caption")
    c.paragraph_format.keep_with_next = True
    c.paragraph_format.space_after = Pt(4)
    r = c.add_run(f"Table {tab_no[0]}: "); r.bold = True
    c.add_run(caption)
    t = doc.add_table(rows=1, cols=len(headers))
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    borders(t)
    fixed_widths(t, widths)
    cell_margins(t, 40, 40, 90, 90)
    for i, h in enumerate(headers):
        cell = t.rows[0].cells[i]
        cell.width = Inches(widths[i])
        shade(cell, "D9E2F3")
        cell_para(cell, h, font, bold=True)
    row_props(t.rows[0], header=True)
    for ri, row in enumerate(rows):
        r_ = t.add_row()
        row_props(r_)
        for i, val in enumerate(row):
            cell = r_.cells[i]
            cell.width = Inches(widths[i])
            if ri % 2:
                shade(cell, "F5F7FA")
            cell_para(cell, val, font)
    if len(rows) <= 18:                       # keep short tables on one page with their caption
        for r_ in t.rows[:-1]:
            for cell in r_.cells:
                for p_ in cell.paragraphs:
                    p_.paragraph_format.keep_with_next = True
    gap = doc.add_paragraph()
    gap.paragraph_format.space_after = Pt(4)
    gap.paragraph_format.line_spacing = 1.0
    return t


def code(text, size=8.5, caption=None):
    if doc.paragraphs:
        doc.paragraphs[-1].paragraph_format.keep_with_next = True
    t = doc.add_table(rows=1, cols=1)
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    borders(t, color="C9CED6")
    fixed_widths(t, [TEXT_W])
    cell_margins(t, 80, 80, 140, 140)
    long_block = text.count("\n") > 50
    if not long_block:
        row_props(t.rows[0])
    cell = t.rows[0].cells[0]
    cell.width = Inches(TEXT_W)
    shade(cell, "F4F6F9")
    p = cell.paragraphs[0]
    p.paragraph_format.space_after = Pt(0)
    p.paragraph_format.line_spacing = 1.0
    p.paragraph_format.keep_together = not long_block
    lines = text.rstrip("\n").split("\n")
    for i, line in enumerate(lines):
        r = p.add_run(line.replace("\t", "    "))
        r.font.name = MONO
        r.font.size = Pt(size)
        rf = r._element.rPr.rFonts
        for a in ("w:hAnsi", "w:cs", "w:eastAsia"):
            rf.set(qn(a), MONO)
        if i < len(lines) - 1:
            r.add_break()
    if caption:
        lst_no[0] += 1
        c = doc.add_paragraph(style="Caption")
        c.paragraph_format.space_before = Pt(3)
        r = c.add_run(f"Listing {lst_no[0]}: "); r.bold = True
        runs(c, caption, size=10, italic=True)
    else:
        gap = doc.add_paragraph()
        gap.paragraph_format.space_after = Pt(2)
        gap.paragraph_format.line_spacing = 1.0


def compressed(path):
    """Screenshots go in as 256-colour PNGs (about 60% smaller, visually the same); diagrams unchanged."""
    if path.startswith(DESIGN):
        return path
    buf = io.BytesIO()
    Image.open(path).convert("RGB").quantize(256, method=Image.Quantize.MEDIANCUT,
                                             dither=Image.Dither.NONE).save(buf, "PNG", optimize=True)
    buf.seek(0)
    return buf


def figure(path, caption, width=TEXT_W, max_w=TEXT_W, max_h=MAX_H):
    w, h = Image.open(path).size
    if os.sep + "sql" + os.sep in path or os.sep + "tests" + os.sep in path:
        width = min(width, w / 2 * CONSOLE_IN_PER_PX)
    width = min(width, max_w)
    if h / w * width > max_h:
        width = max_h * w / h
    fig_no[0] += 1
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.keep_with_next = True
    p.paragraph_format.space_after = Pt(2)
    p.paragraph_format.line_spacing = 1.0
    p.add_run().add_picture(compressed(path), width=Inches(width))
    c = doc.add_paragraph(style="Caption")
    r = c.add_run(f"Figure {fig_no[0]}: "); r.bold = True
    runs(c, caption, size=10, italic=True)
    return fig_no[0]


def shot(folder, key):
    hits = sorted(glob.glob(os.path.join(SHOTS, folder, f"*{key}.png"))) or \
        sorted(glob.glob(os.path.join(SHOTS, folder, f"*{key}_01.png")))
    if not hits:
        raise FileNotFoundError(f"{folder}/{key}")
    return hits[0]


def web(key, caption, detail=None, width=WEB_W):
    if detail:
        P(detail, keep_next=True)
    return figure(shot("web", key), caption, width)


def sql(key, caption):
    return figure(shot("sql", key), caption)


def design(name):
    return os.path.join(DESIGN, name)


def new_section(landscape):
    doc.add_section(WD_SECTION.NEW_PAGE)
    brk = doc.paragraphs[-1]                       # the paragraph that now ends the previous section
    brk.paragraph_format.space_before = Pt(0)
    brk.paragraph_format.space_after = Pt(0)
    brk.paragraph_format.line_spacing = Pt(1)
    sec = doc.sections[-1]
    sec.orientation = WD_ORIENT.LANDSCAPE if landscape else WD_ORIENT.PORTRAIT
    w, h = Inches(8.5), Inches(11)
    sec.page_width, sec.page_height = (h, w) if landscape else (w, h)
    for side in ("left_margin", "right_margin", "top_margin", "bottom_margin"):
        setattr(sec, side, Inches(1))
    sec.different_first_page_header_footer = False
    pg = sec._sectPr.find(qn("w:pgNumType"))
    if pg is not None and pg.get(qn("w:start")) is not None:
        del pg.attrib[qn("w:start")]                # keep counting pages across sections


def landscape(content):
    new_section(True)
    content()
    new_section(False)


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


def between(text, start, end, include_end=True):
    i = text.index(start)
    j = text.index(end, i)
    return text[i:j + (len(end) if include_end else 0)]


# ----------------------------------------------------------------------
# IEEE references: numbered in order of first citation
# ----------------------------------------------------------------------
ACC = "Accessed: Dec. 17, 2026."
ODOC = "https://docs.oracle.com/en/database/oracle/oracle-database/21"
REFS = {
    "ebay": f'eBay Inc., "eBay." [Online]. Available: https://www.ebay.com/. {ACC}',
    "olx": f'OLX Pakistan, "OLX Pakistan: free classifieds." [Online]. Available: https://www.olx.com.pk/. {ACC}',
    "daraz": f'Daraz, "Daraz Pakistan online shopping." [Online]. Available: https://www.daraz.pk/. {ACC}',
    "catawiki": f'Catawiki B.V., "Catawiki: weekly auctions." [Online]. Available: https://www.catawiki.com/. {ACC}',
    "copart": f'Copart Inc., "Copart online auto auctions." [Online]. Available: https://www.copart.com/. {ACC}',
    "elmasri": "R. Elmasri and S. B. Navathe, Fundamentals of Database Systems, 7th ed. Hoboken, NJ, USA: Pearson, 2016.",
    "uml": "Object Management Group, \"OMG Unified Modeling Language (OMG UML), Version 2.5.1,\" OMG Document "
           f"formal/17-12-05, Dec. 2017. [Online]. Available: https://www.omg.org/spec/UML/2.5.1/. {ACC}",
    "xe": f'Oracle Corporation, "Oracle Database Express Edition." [Online]. Available: '
          f'https://www.oracle.com/database/technologies/appdev/xe.html. {ACC}',
    "flask": f'Pallets Projects, "Flask documentation." [Online]. Available: https://flask.palletsprojects.com/. {ACC}',
    "oracledb": f'Oracle Corporation, "python-oracledb documentation." [Online]. Available: '
                f'https://python-oracledb.readthedocs.io/. {ACC}',
    "playwright": f'Microsoft, "Playwright for Python." [Online]. Available: https://playwright.dev/python/. {ACC}',
    "mermaid": f'Mermaid, "Mermaid: diagramming and charting tool." [Online]. Available: https://mermaid.js.org/. {ACC}',
    "commons": f'Wikimedia Foundation, "Wikimedia Commons." [Online]. Available: https://commons.wikimedia.org/. {ACC}',
    "sqlref": f"Oracle Corporation, Oracle Database SQL Language Reference, 21c. [Online]. Available: {ODOC}/sqlrf/. {ACC}",
    "ozsu": "M. T. Özsu and P. Valduriez, Principles of Distributed Database Systems, 4th ed. Cham, Switzerland: "
            "Springer, 2020.",
    "admin": f"Oracle Corporation, Oracle Database Administrator's Guide, 21c. [Online]. Available: {ODOC}/admin/. {ACC}",
    "utilities": f"Oracle Corporation, Oracle Database Utilities, 21c. [Online]. Available: {ODOC}/sutil/. {ACC}",
    "dwh": f"Oracle Corporation, Oracle Database Data Warehousing Guide, 21c. [Online]. Available: {ODOC}/dwhsg/. {ACC}",
    "backup": f"Oracle Corporation, Oracle Database Backup and Recovery User's Guide, 21c. [Online]. Available: "
              f"{ODOC}/bradv/. {ACC}",
    "vldb": f"Oracle Corporation, Oracle Database VLDB and Partitioning Guide, 21c. [Online]. Available: {ODOC}/vldbg/. {ACC}",
    "plsql": f"Oracle Corporation, Oracle Database PL/SQL Language Reference, 21c. [Online]. Available: {ODOC}/lnpls/. {ACC}",
    "objrel": f"Oracle Corporation, Oracle Database Object-Relational Developer's Guide, 21c. [Online]. Available: "
              f"{ODOC}/adobj/. {ACC}",
    "concepts": f"Oracle Corporation, Oracle Database Concepts, 21c. [Online]. Available: {ODOC}/cncpt/. {ACC}",
    "security": f"Oracle Corporation, Oracle Database Security Guide, 21c. [Online]. Available: {ODOC}/dbseg/. {ACC}",
}
cited = []


def cite(*keys):
    out = []
    for k in keys:
        if k not in REFS:
            raise KeyError(k)
        if k not in cited:
            cited.append(k)
        out.append(cited.index(k) + 1)
    return "[" + "], [".join(str(n) for n in out) + "]"


# ----------------------------------------------------------------------
# source excerpts (taken from the real files)
# ----------------------------------------------------------------------
s01, s03, s04 = read("database/01_schema.sql"), read("database/03_object_types.sql"), read("database/04_auction_pkg.sql")
s02, s06, s09 = read("database/02_audit_triggers.sql"), read("database/06_views_mview_jobs.sql"), read("database/09_reports_queries.sql")
s11, s13 = read("database/11_fragmentation_replication.sql"), read("database/13_unified_audit_system.sql")
body04 = s04[s04.index("CREATE OR REPLACE PACKAGE BODY auction_pkg"):]

X_BIDS_DDL = between(s01, "CREATE TABLE bids (", "ENABLE ROW MOVEMENT;")
X_AUCTIONS_DDL = between(s01, "CREATE TABLE auctions (", ");\n", include_end=False) + ");"
X_PLACE_BID = between(body04, "  PROCEDURE place_bid(", "  END place_bid;")
X_DECLARE = between(body04, "  PROCEDURE declare_winner(", "  END declare_winner;")
X_PKG_SPEC = between(s04, "CREATE OR REPLACE PACKAGE auction_pkg AS", "END auction_pkg;")
X_TYPE_SPEC = between(s03, "CREATE OR REPLACE TYPE auction_type AS OBJECT (", ") NOT INSTANTIABLE NOT FINAL;")
X_SUBTYPES = between(s03, "CREATE OR REPLACE TYPE normal_auction_type UNDER auction_type (", "FINAL;") + "\n\n" + \
    between(s03, "CREATE OR REPLACE TYPE reserve_auction_type UNDER auction_type (", "FINAL;")
X_RESERVE_WIN = between(s03, "  -- Reserve auction: highest bid wins ONLY", "  END;\n", include_end=True)
X_MV = between(s06, "CREATE MATERIALIZED VIEW mv_auction_stats", "GROUP BY c.name, TRUNC(a.end_time, 'MM');")
X_LOGEVENT = between(s02, "  PROCEDURE log_event(", "  END log_event;")
X_IMMUTABLE = between(s02, "CREATE OR REPLACE TRIGGER trg_bids_immutable", "END;")
X_AUDIT_POL = between(s13, "CREATE AUDIT POLICY auction_sensitive_pol", "AUDIT POLICY auction_ddl_pol BY auction;")
X_FRAG = between(s11, "CONNECT site_khi/site123@//localhost:1521/XEPDB1\nCREATE DATABASE LINK", "AS SELECT * FROM categories@master_db;")
X_GLOBAL = between(s11, "CREATE OR REPLACE VIEW v_auctions_global AS", "FROM auctions_isb@site_isb_link a;")
X_SETOPS = between(s09, "SELECT bidder_id AS user_id FROM bids\nINTERSECT", "ORDER BY 1;") + "\n\n" + \
    between(s09, "SELECT user_id, full_name FROM users WHERE role = 'BUYER'\nMINUS", "JOIN bids b ON b.bidder_id = u.user_id;")
X_CORR = between(s09, "SELECT u.user_id, u.full_name AS seller_name FROM users u\n WHERE u.role = 'SELLER'", "AND a.result <> 'SOLD');")
X_ROLLUP = between(s09, "SELECT DECODE(GROUPING(u.city), 1, '** ALL CITIES', u.city) AS city,", "ORDER BY GROUPING(u.city), u.city, GROUPING(c.name), c.name;")
X_CTL = read("database/loader/bids.ctl")
X_PRODUCTS_CTL = read("database/loader/products.ctl")
X_PAR = read("database/backup/export_closed_auctions.par")
X_IMPPAR = read("database/backup/import_restore.par")
X_EXPBAT = between(read("database/backup/export_schema.bat"), "expdp system", "reuse_dumpfiles=YES")
X_FLASH = between(read("database/backup/flashback_recovery_demo.sql"), "DELETE FROM reviews;", "SELECT COUNT(*) AS reviews_after_flashback FROM reviews;")
X_RMAN = between(read("database/backup/rman_backup.rman"), "SHUTDOWN IMMEDIATE;", "RESTORE DATABASE VALIDATE;")
X_SPOOL = between(read("database/15_data_extraction.sql"), "SET MARKUP CSV ON", "SPOOL OFF")
X_PY_CALL = between(read("app/app.py"), '@app.route("/auction/<int:auction_id>/bid", methods=["POST"])', 'return redirect(url_for("auction_detail", auction_id=auction_id))')
X_PY_CLIENTID = between(read("app/db.py"), "def get_conn():", "return g.db")
X_THUMB = between(read("app/templates/_macros.html"), "{% macro thumb(", "{%- endmacro %}")
with open(os.path.join(ROOT, "database", "data", "product_images.csv"), encoding="utf-8", newline="") as f:
    IMAGE_ROWS = list(csv.DictReader(f))


# ######################################################################
# REPORT
# ######################################################################
prepare_template()
NUMBERING, BULLET_AID, DECIMAL_AID = _numbering_setup()
BULLET_NUM = new_num(BULLET_AID)

# ------------------------------------------------------------- front matter
H("Acknowledgement", 1, new_page=True)
P("First of all, we are thankful to Almighty Allah, who gave us the strength and patience to complete this project.")
P("We are sincerely grateful to our lab instructor, **Mr. M. Hanzala Shamsi**, for his guidance throughout the "
  "Database Administration & Management Lab. The lab sessions on PL/SQL, transactions, auditing, partitioning, "
  "backup and recovery, and distributed databases gave us the knowledge that this project is built on, and his "
  "feedback helped us turn a simple auction idea into a complete database application.")
P("We also thank the Department of Computer Science, Bahria University Karachi Campus, for providing the learning "
  "environment and resources, and our families and friends for their continuous support and encouragement.")

H("Abstract", 1, new_page=True)
P("Online auctions let many buyers compete for an item in real time, which makes them a demanding workload for a "
  "database: every bid must be checked against the current highest price, two buyers may bid on the same item at "
  "the same moment, the winner must be decided exactly when the auction ends, and every action must be traceable. "
  "This project, the **Online Auction and Bidding System**, is a web platform on which sellers list products and run "
  "timed auctions (normal auctions and auctions with a hidden reserve price) and buyers browse, watch and bid on them. "
  "When an auction ends, the database selects the winner, creates a mock payment and later records delivery and the "
  "buyer's review of the seller. An administrator manages users and auctions and reviews reports and the audit trail.")
P("The system is built on **Oracle Database 21c Express Edition**, with a thin **Python Flask** web interface. All "
  "business rules are enforced inside the database through constraints, PL/SQL packages, object types with "
  "inheritance and method overriding, triggers and scheduler jobs; concurrent bids are serialized with row-level "
  "locking. The project demonstrates every concept of the Database Administration & Management Lab: set operators and "
  "subqueries, fragmentation and replication over database links, data extraction and loading (SQL*Loader, Data Pump, "
  "CSV and JSON), summarized SQL (ROLLUP, CUBE, analytic functions), backup and recovery (Data Pump, Flashback, RMAN), "
  "interval partitioning and materialized views, transaction management, and database and application auditing. The "
  "sample data contains 35 users, 70 products with real product photographs, 62 auctions and 295 bids. Automated "
  "tests confirm the complete workflow, the rejection of invalid bids and the safe handling of concurrent bids.")
P("**Keywords:** online auction, Oracle Database, PL/SQL, transaction management, concurrency control, auditing, "
  "partitioning, distributed database, Flask.", align=WD_ALIGN_PARAGRAPH.LEFT)

toc_title = P("Table of Contents", align=WD_ALIGN_PARAGRAPH.LEFT)
toc_title.runs[0].bold = True
toc_title.runs[0].font.size = Pt(14)
toc_title.paragraph_format.page_break_before = True
toc = doc.add_paragraph()
field(toc, 'TOC \\o "1-2" \\h \\z \\u', "Right-click and choose Update Field to build the table of contents.")

# ------------------------------------------------------------- 1 introduction
H("1. Introduction", 1, new_page=True)
P("An auction sells an item to the buyer who offers the highest price before a deadline. Online auction platforms "
  f"such as eBay {cite('ebay')} brought this model to the web, where any number of buyers can compete for an item from "
  "anywhere. Behind the simple bidding page, such a platform has to solve classic database problems: keeping prices "
  "and bids consistent while many users bid at once, deciding the winner reliably when time runs out, and keeping a "
  f"trustworthy history of who did what {cite('elmasri')}.")
P("The **Online Auction and Bidding System** is our implementation of such a platform for the Database Administration "
  "& Management Lab (ITL 327). Users register as buyers or sellers. Sellers list products, each with a category, "
  "condition, description and photograph, and open a timed auction for each product. Buyers browse live auctions, "
  "search and filter them, keep a watchlist and place bids. When an auction ends, the system decides the winner, "
  "creates a payment record and follows the order through delivery to the buyer's review of the seller. An "
  "administrator manages users and auctions, refreshes statistics and reviews reports and the audit trail.")
H("1.1 Purpose of the Project", 2)
P("The purpose of the project is to provide a centralized auction platform that manages product listings, timed "
  "auctions, bids, winners and payment records reliably through an Oracle relational database, and to use that "
  "realistic workload to demonstrate the database administration and PL/SQL concepts of the course. The guiding design "
  "decision is that **all business rules live inside Oracle**: bid validation, row locking, winner selection, fee "
  "calculation, payments and auditing are implemented in PL/SQL packages, object types, triggers and constraints, and "
  "the Flask website is only a thin user interface that calls them.")
H("1.2 Users of the System", 2)
table(["User", "What the user can do"],
      [["Visitor", "Browse and search live auctions, open an auction to see its details, photo and bid history, view "
                   "seller profiles, register and log in."],
       ["Buyer", "Place bids, keep a watchlist, see bidding status (leading, outbid, won, lost), pay for won items "
                 "(mock payment), follow delivery and review the seller."],
       ["Seller", "Add, edit and remove products (with an image URL), create normal or reserve auctions, cancel an "
                  "auction that has no bids, see sales, fees and payouts, update delivery status."],
       ["Administrator", "Block and unblock users, close or cancel auctions, run the closing job, refresh the "
                         "statistics materialized view, open twelve database reports and the audit log."],
       ["Scheduler (system)", "Oracle DBMS_SCHEDULER jobs activate scheduled auctions, close expired ones every "
                              "minute and refresh statistics every 15 minutes."]],
      [1.4, 5.1], "Users of the system and their main tasks")
H("1.3 Organization of the Report", 2)
P("Sections 2 to 5 describe the problem, existing systems, objectives and scope. Section 6 presents the workflow in "
  "UML. Section 7 gives an overview of the architecture, database design and sample data, Section 8 lists the tools, "
  "and Section 9 the functional and non-functional requirements. Section 10 explains each course concept with code "
  "and its output, Section 11 shows the working website, and Sections 12 to 15 cover future work, the conclusion, the "
  "source code and the references.")

# ------------------------------------------------------------- 2 problem statement
H("2. Problem Statement", 1, new_page=True)
P("Many second-hand and collectible items in Pakistan are still sold through classified advertisements, social media "
  "posts or informal phone calls, where the price is fixed by the seller or negotiated privately. There is no fair, "
  "transparent way for several interested buyers to compete for the same item, and no record of who offered what.")
P("Building an online auction to solve this is not only a user-interface task. A naive implementation, in which the "
  "web application reads the current price, compares the new bid and writes it back, has serious data problems:")
bullets([("Lost updates and race conditions: ", "two buyers who bid at the same moment can both be accepted, or a "
          "lower bid can overwrite a higher one, if bids are not serialized."),
         ("Rules that can be bypassed: ", "if bid validation exists only in application code, any other client, script "
          "or administrator query can insert invalid data."),
         ("Unreliable closing: ", "auctions must be closed and the winner chosen on time even when nobody is using the "
          "website, and reserve prices must be respected."),
         ("No accountability: ", "without an audit trail it is impossible to prove who placed, changed or deleted "
          "data, which is essential for disputes and fraud detection."),
         ("Growing data and reporting needs: ", "bid history grows quickly; queries and management reports become slow "
          "without partitioning, indexing and pre-computed summaries."),
         ("Data loss: ", "accidental deletes or failures must be recoverable through proper backup and recovery.")])
P("**Problem statement:** design and implement an online auction system in which the database itself guarantees "
  "valid data, safe concurrent bidding, correct and timely winner selection, complete auditing and recoverability, "
  "while providing the reports and administration features needed to run the platform.")

# ------------------------------------------------------------- 3 existing systems
H("3. Existing Systems", 1, new_page=True)
P("Several platforms already sell goods online. They differ in whether they support competitive bidding at all, and "
  "none of them is designed to show how the database enforces the rules. The most relevant ones are:")
bullets([("eBay " + cite("ebay") + ": ", "the best-known online marketplace. It offers auction-style listings with "
          "automatic (proxy) bidding and optional reserve prices, as well as fixed-price listings, integrated payments "
          "and buyer/seller feedback. It is a large proprietary system; its internal design is not public."),
         ("OLX Pakistan " + cite("olx") + ": ", "a classifieds platform. Sellers post fixed-price advertisements and "
          "buyers contact them by chat or phone. There is no bidding, no automatic winner selection, and payment and "
          "delivery happen outside the platform."),
         ("Daraz " + cite("daraz") + ": ", "a fixed-price e-commerce marketplace with online payment and delivery, but "
          "no auctions; the price is set by the seller."),
         ("Catawiki " + cite("catawiki") + " and Copart " + cite("copart") + ": ", "specialized online auction sites "
          "(curated collectibles and vehicles respectively). They support timed online bidding but serve narrow "
          "markets and, like eBay, are closed commercial systems.")])
table(["Feature", "eBay", "OLX Pakistan", "Daraz", "Our system"],
      [["Time-bound competitive bidding", "Yes", "No", "No", "Yes"],
       ["Reserve price (hidden minimum)", "Yes", "No", "No", "Yes"],
       ["Automatic winner selection at end time", "Yes", "No", "No", "Yes (scheduler job, every minute)"],
       ["Proxy / automatic bidding", "Yes", "No", "No", "No (future work)"],
       ["Bid history visible to users", "Yes", "No", "No", "Yes"],
       ["Business rules enforced inside the database", "Not public", "Not public", "Not public",
        "Yes (constraints, PL/SQL, triggers)"],
       ["Concurrency control documented and tested", "Not public", "Not applicable", "Not public",
        "Yes (row locks, concurrency test)"],
       ["Audit trail viewable by the administrator", "Not public", "Not public", "Not public", "Yes (triggers + unified auditing)"],
       ["Distributed fragments per city", "Not public", "Not public", "Not public", "Yes (3 sites, database links)"],
       ["Real payment gateway", "Yes", "No", "Yes", "No (mock payment, by design)"],
       ["Local currency (PKR) and Pakistani cities", "Partly", "Yes", "Yes", "Yes"],
       ["Source code available for study", "No", "No", "No", "Yes (GitHub repository)"]],
      [2.2, 0.85, 1.0, 0.75, 1.7], "Comparison of the proposed system with existing systems", font=10)
H("3.1 How Our Project Is Different", 2)
bullets(["It combines the competitive bidding of auction sites with the local context of Pakistani marketplaces "
         "(PKR prices, sellers and buyers in Karachi, Lahore and Islamabad).",
         "Correctness is guaranteed by the database, not by the web page: bids are validated and serialized by "
         "`AUCTION_PKG.PLACE_BID`, so no client can insert an invalid or out-of-order bid.",
         "Winner selection is object-oriented: normal and reserve auctions are subtypes that override "
         "`DETERMINE_WINNER`, and Oracle chooses the correct rule at run time.",
         "Every change is audited at two levels (application triggers and Oracle Unified Auditing), and rejected bids "
         "are logged even though their transaction is rolled back.",
         "Its internal design is fully documented and reproducible: the whole database is rebuilt with one command "
         "and every feature is demonstrated by a script and a test."])

# ------------------------------------------------------------- 4 objectives
H("4. Objectives and Goals", 1, new_page=True)
H("4.1 Objectives", 2)
table(["#", "Objective", "How it is achieved"],
      [["1", "Store auction information accurately using relational tables and constraints",
        "10 normalized tables with 10 primary keys, 17 foreign keys, unique keys and 19 named CHECK constraints"],
       ["2", "Prevent invalid bids: each accepted bid must be higher than the current price by at least the minimum increment",
        "`AUCTION_PKG.PLACE_BID` validates role, status, time window and minimum bid under a `SELECT ... FOR UPDATE` lock"],
       ["3", "Select the winner automatically when an auction closes",
        "`CLOSE_AUCTION` and `CLOSE_EXPIRED_AUCTIONS` with the polymorphic `DETERMINE_WINNER`; a scheduler job runs every minute"],
       ["4", "Provide summaries: highest bids, completed auctions, seller activity",
        "Report views, ROLLUP/CUBE queries, a materialized view and the administrator's Reports page"],
       ["5", "Keep a complete, tamper-evident history of actions",
        "Audit triggers, autonomous audit procedure, append-only bid history, Oracle Unified Auditing"],
       ["6", "Demonstrate the DBA and PL/SQL concepts taught in the course",
        "All 13 course concepts are implemented and demonstrated with scripts and screenshots (Section 10)"]],
      [0.3, 2.7, 3.5], "Project objectives and how they are met")
H("4.2 Goals", 2)
bullets(["Deliver a working auction website that a buyer, a seller and an administrator can use end to end.",
         "Keep the application tier thin so that the same rules apply to every client of the database.",
         "Handle concurrent bids safely and prove it with an automated multi-session test.",
         "Make the database easy to rebuild, back up and restore.",
         "Use realistic sample data, including product photographs, so the system can be demonstrated convincingly.",
         "Document every concept with code, output and explanation for the viva."])

# ------------------------------------------------------------- 5 scope
H("5. Project Scope", 1, new_page=True)
H("5.1 In Scope", 2)
bullets(["User registration and login with three roles: buyer, seller and administrator.",
         "Product categories and product listings with condition, description and photograph (image URL).",
         "Normal auctions and reserve auctions with start time, end time, starting price and minimum increment.",
         "Browsing, searching, filtering and sorting live auctions; auction details with bid history.",
         "Bidding with server-side validation, watchlists and a buyer dashboard (leading, outbid, won, lost).",
         "Automatic activation and closing of auctions, winner selection and mock payment records.",
         "Mock payment, delivery status (pending, shipped, delivered) and seller reviews.",
         "Administrator functions: user blocking, auction closing and cancelling, reports, statistics and audit log.",
         "DBA features: partitioning, materialized views, scheduler jobs, auditing, distributed fragments, data "
         "loading and extraction, backup and recovery."])
H("5.2 Out of Scope", 2)
bullets(["Real payment gateways and real courier integration (payments and deliveries are simulated).",
         "Live chat between buyers and sellers, mobile applications and AI-based recommendations.",
         "WebSocket push updates (the auction page refreshes its price by polling every 5 seconds instead).",
         "Uploading image files: products refer to an image URL; the sample products use freely licensed photographs "
         f"hosted on Wikimedia Commons {cite('commons')}."])
H("5.3 Assumptions and Constraints", 2)
bullets(["Each product can be auctioned only once (one auction per product).",
         "Prices are in Pakistani Rupees; the platform fee is a percentage of the final price.",
         "The development database is Oracle Database 21c Express Edition in NOARCHIVELOG mode, so physical "
         "(RMAN) backups are taken with the database mounted.",
         "The three distributed sites are schemas in the same instance, connected by database links as if they "
         "were separate servers."])

# ------------------------------------------------------------- 6 workflow (UML)
H("6. Workflow (UML Representation)", 1, new_page=True)
P(f"The workflow of the system is described with five UML 2.5 diagrams {cite('uml')}: a use case diagram (who uses "
  "the system for what), an activity diagram (the life of one auction across the seller, the buyer and the system), "
  "a sequence diagram (what happens inside the application and the database when a bid is placed), a state machine "
  "diagram (the statuses an auction passes through) and a class diagram (the Oracle object types that decide the "
  "winner).")
H("6.1 Use Case Diagram", 2)
P(f"Figure {fig_no[0] + 1} shows the actors and use cases. A **Buyer** is a specialised **Visitor**: everything a visitor can do, a "
  "buyer can also do. The **Scheduler** is a system actor, the DBMS_SCHEDULER job that closes expired auctions and "
  "refreshes the statistics without any user action. Both closing use cases include \"Declare winner and create "
  "payment\", which is implemented once in `AUCTION_PKG.DECLARE_WINNER`.", keep_next=True)


def _usecase():
    figure(design("uml_use_case.png"), "Use case diagram of the Online Auction and Bidding System",
           max_w=LAND_W, max_h=LAND_H + 0.2)


landscape(_usecase)

H("6.2 Activity Diagram", 2)
P(f"The activity diagram (Figure {fig_no[0] + 1}) follows one auction from listing to review. The swimlanes show which actor performs "
  "each step. The two decision loops are the heart of the system: invalid bids are rolled back and the buyer may try "
  "again, and bidding continues until the end time; the scheduler then closes the auction and the polymorphic "
  "`determine_winner()` method decides between a sale and no winner (no bids, or reserve not met).", keep_next=True)
figure(design("uml_activity_auction.png"), "Activity diagram with swimlanes: life cycle of an auction", max_h=6.8)

H("6.3 Sequence Diagram: Placing a Bid", 2)
P(f"Figure {fig_no[0] + 1} shows the messages exchanged when a buyer places a bid. Flask only checks that the user is logged in as a "
  "buyer and calls `AUCTION_PKG.PLACE_BID`. The procedure sets a savepoint and locks the auction row with "
  "`SELECT ... FOR UPDATE WAIT 10`. If another bid holds the lock for more than ten seconds the bid is rejected as "
  "busy (ORA-20016). Otherwise the bid is validated: invalid bids are rolled back to the savepoint and still logged, "
  "because the logging procedure is an autonomous transaction. Valid bids are inserted, the price is updated, triggers "
  "write the audit rows, and COMMIT releases the lock. The browser then polls the price every five seconds.",
  keep_next=True)
SEQ_FIG = figure(design("uml_sequence_place_bid.png"), "Sequence diagram: placing a bid", max_h=7.2)

def _state():
    H("6.4 State Machine Diagram", 2)
    P(f"An auction is always in one of four statuses, enforced by a CHECK constraint on `AUCTIONS.STATUS` "
      f"(Figure {fig_no[0] + 1}). A closed auction also has a result, decided inside the CLOSED state by "
      "`determine_winner()`: SOLD, NO_BIDS or RESERVE_NOT_MET. A seller can cancel only an auction without bids; an "
      "administrator can cancel any open auction.", keep_next=True)
    figure(design("uml_state_auction.png"), "State machine diagram of AUCTIONS.STATUS and RESULT",
           max_w=LAND_W, max_h=4.6)


landscape(_state)

H("6.5 Class Diagram: Object Types", 2)
P(f"The winner-selection logic is modelled with Oracle object types (Figure {fig_no[0] + 1}). `AUCTION_TYPE` is abstract (NOT "
  "INSTANTIABLE) and declares `determine_winner()` without a body. `NORMAL_AUCTION_TYPE` and `RESERVE_AUCTION_TYPE` "
  "inherit from it and override `determine_winner()` and `describe()`. `AUCTION_PKG.GET_AUCTION` acts as a factory that "
  "returns the right subtype for an auction row, and the object table `AUCTION_SNAPSHOTS` can store objects of both "
  "subtypes.", keep_next=True)
figure(design("uml_class_object_types.png"), "Class diagram of the auction object types", max_h=6.0)

# ------------------------------------------------------------- 7 overview
H("7. Overview of the Project", 1, new_page=True)
H("7.1 System Architecture", 2)
P(f"The system follows a three-tier architecture (Figure {fig_no[0] + 1}). The browser talks to Flask over HTTP; Flask talks to "
  f"Oracle through a python-oracledb connection pool {cite('oracledb')}. Flask contains no business rules: it calls "
  "stored procedures and shows the `ORA-20xxx` messages they raise. On every request the connection's "
  "`CLIENT_IDENTIFIER` is set to the logged-in user, so the database audit trail records the real web user even though "
  f"the application uses a single database account (Listing {lst_no[0] + 1}).")
code(X_PY_CLIENTID, 8.5, "`app/db.py`: each request's connection is tagged with the web user for auditing.")


def _architecture():
    figure(design("architecture.png"), "Three-tier architecture of the system", max_w=LAND_W, max_h=LAND_H)


landscape(_architecture)

H("7.2 Modules", 2)
table(["Module", "Responsibility", "Main objects"],
      [["Public site", "Live auctions, category filter, sorting, search, auction details and bid history, seller profiles",
        "Views, function-based index on UPPER(name), `/api/auction/<id>` polling"],
       ["Accounts", "Registration, login, logout, blocked accounts, password hashing", "`APP_PKG.REGISTER_USER`, `LOG_LOGIN`"],
       ["Buyer", "Bidding, watchlist, dashboard, mock payment, review", "`AUCTION_PKG.PLACE_BID`, `APP_PKG.MAKE_PAYMENT`, `ADD_REVIEW`"],
       ["Seller", "Products with photos, auctions, sales, deliveries", "`APP_PKG.ADD_PRODUCT`, `AUCTION_PKG.CREATE_AUCTION`, `UPDATE_DELIVERY`"],
       ["Administrator", "Users, auctions, reports, statistics, audit log", "`SET_USER_STATUS`, `CLOSE_AUCTION`, report views, MV refresh"],
       ["Auction engine", "Validation, locking, closing, winner selection, fees", "AUCTION_PKG, AUCTION_TYPE hierarchy, scheduler jobs"],
       ["Auditing", "Application audit trail and database audit", "AUDIT_PKG, 11 triggers, unified audit policies"],
       ["Distributed sites", "Karachi, Lahore, Islamabad fragments and replicas", "SITE_KHI / SITE_LHR / SITE_ISB, database links, MV replicas"],
       ["Operations", "Loading, extraction, backup and recovery", "SQL*Loader, Data Pump, Flashback, RMAN scripts"]],
      [1.25, 2.85, 2.4], "Modules of the system", font=10)

H("7.3 Database Design", 2)
P(f"The schema AUCTION has ten tables (Figure {fig_no[0] + 1}). USERS holds all three roles. Each PRODUCT belongs to a seller and a "
  "category and has at most one AUCTION. BIDS stores the complete, append-only bidding history. Closing an auction "
  "writes the winner and winning bid back to AUCTIONS and creates a PAYMENT; a paid order gets a DELIVERY record, and "
  "the winner may then REVIEW the seller. WATCHLIST resolves the many-to-many relationship between buyers and auctions. "
  "AUDIT_LOG is filled by triggers and the audit package.")


def _er():
    figure(design("er_diagram.png"), "Entity-relationship diagram of schema AUCTION", max_w=LAND_W, max_h=LAND_H + 0.2)


landscape(_er)
table(["Table", "Purpose", "Key constraints"],
      [["USERS", "Buyers, sellers and administrators", "PK user_id; UNIQUE email; CHECK role, status, city, email format"],
       ["CATEGORIES", "Product categories (reference data)", "PK; UNIQUE name; replicated to every site"],
       ["PRODUCTS", "Items listed by sellers, with an image URL", "FK seller_id, category_id; CHECK condition, status"],
       ["AUCTIONS", "One timed auction per product", "UNIQUE product_id; CHECK type, status, result, prices, end > start, reserve rule"],
       ["BIDS", "Complete bid history", "FK auction, bidder; CHECK amount > 0; interval partitioned by month; trigger blocks UPDATE/DELETE"],
       ["WATCHLIST", "Auctions a buyer follows", "Composite PK (user_id, auction_id)"],
       ["PAYMENTS", "Mock payment of the winner", "UNIQUE auction_id; virtual column seller_payout; CHECK paid => method + date"],
       ["DELIVERIES", "Delivery status of a paid order", "UNIQUE payment_id; CHECK PENDING / SHIPPED / DELIVERED"],
       ["REVIEWS", "Buyer rates the seller", "UNIQUE auction_id; CHECK rating 1 to 5"],
       ["AUDIT_LOG", "Application audit trail", "Identity PK; filled by triggers and AUDIT_PKG"]],
      [1.2, 2.0, 3.3], "Tables of schema AUCTION", font=10)
P("Business rules are enforced declaratively wherever possible. For example, a NORMAL auction may not have a reserve "
  f"price, and a RESERVE auction's reserve must be at least the starting price (Listing {lst_no[0] + 1}).")
code(X_AUCTIONS_DDL, 7.8, "`database/01_schema.sql`: the AUCTIONS table and its constraints.")
P(f"The data dictionary confirms the design: all objects are valid and every rule is a named constraint "
  f"(Figures {fig_no[0] + 1} to {fig_no[0] + 6}).")
sql("17_schema_overview_01", "Data dictionary: objects owned by AUCTION (all VALID) and tables with row counts")
sql("17_schema_overview_02", "Primary-key, foreign-key, unique and named CHECK constraints per table")
sql("17_schema_overview_03", "Named CHECK constraints that enforce the business rules")
sql("17_schema_overview_04", "Foreign-key relationships between the tables")
sql("17_schema_overview_05", "Indexes: function-based index for case-insensitive search and LOCAL indexes on BIDS")
sql("17_schema_overview_06", "Package procedures and functions, and triggers in the schema")

H("7.4 Sample Data and Product Photographs", 2)
P("Entering realistic data by hand would take days, so the sample data is generated by "
  "`database/data/generate_sample_data.py`: 35 users in Karachi, Lahore and Islamabad, 70 products in 10 categories, "
  "62 auctions and 295 historical bids spread over seven months. The data is loaded with SQL*Loader (Section 10.4).")
P("Every product has a photograph. `database/data/find_product_images.py` looks up a matching Wikipedia article for "
  f"each product and takes the article's lead image from Wikimedia Commons {cite('commons')}, where photographs are "
  "published under free licences (Creative Commons or public domain). The result is saved in "
  f"`database/data/product_images.csv` (Table {tab_no[0] + 1}), merged into the products CSV and loaded into `PRODUCTS.IMAGE_URL`, so "
  "nothing has to be typed manually. The photographs are representative pictures of each kind of product and not "
  "always the exact model. If a picture cannot be loaded, for example without an internet connection, the website "
  f"shows the category icon instead (Listing {lst_no[0] + 1}).")
table(["#", "Product", "Wikipedia article", "Image URL stored in PRODUCTS.IMAGE_URL"],
      [[str(i + 1), r["product_name"], r["article"], "`" + r["image_url"].replace("https://", "") + "`"]
       for i, r in enumerate(IMAGE_ROWS[:6])],
      [0.3, 1.55, 1.15, 3.5], "First rows of database/data/product_images.csv (70 rows in total)", font=9.5)
code(X_THUMB, 8, "`app/templates/_macros.html`: product photo with a fallback to the category icon.")
P(f"Figures {fig_no[0] + 1} and {fig_no[0] + 2} show the photographs of all 70 sample products as they are loaded by the website.", keep_next=True)
figure(design("product_images_1.png"), "Photographs of sample products 1 to 35 (Wikimedia Commons)", max_h=7.7)
figure(design("product_images_2.png"), "Photographs of sample products 36 to 70 (Wikimedia Commons)", max_h=8.2)

H("7.5 Project Structure", 2)
table(["Folder / file", "Contents"],
      [["`database/00_create_users.sql`", "Creates schema AUCTION, site schemas SITE_KHI/LHR/ISB, Data Pump directory"],
       ["`database/01_schema.sql`", "Tables, constraints, indexes, partitioned BIDS"],
       ["`database/02_audit_triggers.sql`", "AUDIT_PKG and 11 triggers"],
       ["`database/03_object_types.sql`", "AUCTION_TYPE hierarchy with member, static, map and constructor methods"],
       ["`database/04_auction_pkg.sql`", "AUCTION_PKG: create, bid, close, winner, fee"],
       ["`database/05_app_pkg.sql`", "APP_PKG: registration, products, watchlist, payment, delivery, reviews, admin"],
       ["`database/06_views_mview_jobs.sql`", "Report views, MV_AUCTION_STATS, MV log, scheduler jobs"],
       ["`database/07`, `08`, `loader/`, `data/`", "Reference data, SQL*Loader control files, data and image generators, post-load processing"],
       ["`database/09` to `17`", "Demonstration scripts for every course concept"],
       ["`database/backup/`", "Data Pump export and import, Flashback demo, RMAN script"],
       ["`database/setup_database.bat`", "One-click build of the whole database from scratch"],
       ["`app/`", "Flask application (app.py, db.py, templates, static files)"],
       ["`tests/`", "smoke_test.py, workflow_test.py, concurrency_test.py"],
       ["`docs/`", "This report, viva notes, screenshots, UML diagrams and the tools that produced them"]],
      [2.4, 4.1], "Folders and main files of the project", font=10)
STRUCT_TAB = tab_no[0]

# ------------------------------------------------------------- 8 tools
H("8. Tools and Technologies", 1, new_page=True)
table(["Area", "Tool / technology", "Use in the project"],
      [["Database", f"Oracle Database 21c Express Edition {cite('xe')}",
        "Pluggable database XEPDB1; all data, rules, jobs and auditing. The proposal named 19c; 21c XE is installed "
        "on the development machine and supports every feature used."],
       ["Database languages", f"SQL, PL/SQL {cite('sqlref', 'plsql')}", "Schema, constraints, packages, object types, triggers, reports"],
       ["Database tools", "SQL*Plus, SQL Developer", "Running scripts and demonstrations"],
       ["Loading / extraction", f"SQL*Loader, Data Pump (expdp / impdp) {cite('utilities')}", "Bulk load of CSV files; logical backup and data extraction"],
       ["Backup and recovery", f"RMAN, Flashback {cite('backup')}", "Physical backup, recovery from user errors"],
       ["Scheduling", f"DBMS_SCHEDULER {cite('admin')}", "Closing expired auctions every minute; refreshing statistics every 15 minutes"],
       ["Application", f"Python 3.13, Flask 3 {cite('flask')}, python-oracledb", "Web application (routes, templates, sessions)"],
       ["Front end", "HTML5, Jinja2, CSS, JavaScript", "Pages, countdown timers, live price polling"],
       ["Security", "Werkzeug password hashing, role checks", "Salted password hashes, role-based access to pages"],
       ["Testing", f"Python test scripts, Playwright + Microsoft Edge {cite('playwright')}", "Page, workflow and concurrency tests; screenshots"],
       ["Diagrams", f"SVG, Mermaid {cite('mermaid')}, HTML", "UML, ER and architecture diagrams"],
       ["Sample photos", "Wikipedia API, Wikimedia Commons", "Image URLs for all 70 sample products"],
       ["Development support", "AI assistant (Claude)", "Code generation and documentation support, as permitted by the course "
                                                       "policy. All code was run and verified on our machine."]],
      [1.3, 2.1, 3.1], "Tools and technologies used", font=10)

# ------------------------------------------------------------- 9 features
H("9. Project Features", 1, new_page=True)
H("9.1 Functional Requirements", 2)
table(["ID", "Requirement", "Implemented by"],
      [["FR-01", "Users can register as buyer or seller, log in and log out; duplicate e-mails are rejected", "`APP_PKG.REGISTER_USER`, Flask session"],
       ["FR-02", "Pages are available according to role (visitor, buyer, seller, administrator)", "`role_required` decorator in app.py"],
       ["FR-03", "Sellers add, edit and remove products with category, condition, description and image URL", "`APP_PKG.ADD_PRODUCT`, `UPDATE_PRODUCT`, `REMOVE_PRODUCT`"],
       ["FR-04", "Sellers create NORMAL or RESERVE auctions with start and end time, starting price and increment", "`AUCTION_PKG.CREATE_AUCTION`"],
       ["FR-05", "Sellers can cancel an auction only while it has no bids; administrators can cancel any open auction", "`AUCTION_PKG.CANCEL_AUCTION`"],
       ["FR-06", "Anyone can browse live auctions, filter by category, sort and search by name", "Views, function-based index"],
       ["FR-07", "The auction page shows details, photo, bid history and a live price and countdown", "`/auction/<id>`, `/api/auction/<id>`"],
       ["FR-08", "Buyers place bids; a bid must be at least the current price plus the minimum increment", "`AUCTION_PKG.PLACE_BID`"],
       ["FR-09", "Buyers cannot bid on their own auctions, on inactive auctions or when blocked", "`AUCTION_PKG.PLACE_BID`"],
       ["FR-10", "Buyers add auctions to and remove them from a watchlist", "`APP_PKG.TOGGLE_WATCHLIST`"],
       ["FR-11", "Auctions start and close automatically; the winner is selected and a payment record created", "Scheduler job, `CLOSE_EXPIRED_AUCTIONS`, `DECLARE_WINNER`"],
       ["FR-12", "The winner pays (mock payment), which creates a delivery record", "`APP_PKG.MAKE_PAYMENT`"],
       ["FR-13", "Sellers update delivery status: pending, shipped, delivered", "`APP_PKG.UPDATE_DELIVERY`"],
       ["FR-14", "The winning buyer can review the seller once, after payment", "`APP_PKG.ADD_REVIEW`"],
       ["FR-15", "Administrators block and unblock users", "`APP_PKG.SET_USER_STATUS`"],
       ["FR-16", "Administrators close auctions, run the closing job and refresh statistics", "`CLOSE_AUCTION`, `DBMS_MVIEW.REFRESH`"],
       ["FR-17", "Administrators view twelve reports and the audit log with filters", "Report views and queries, AUDIT_LOG"],
       ["FR-18", "All changes, logins and rejected bids are recorded in the audit trail", "Triggers, `AUDIT_PKG.LOG_EVENT`"]],
      [0.6, 3.6, 2.3], "Functional requirements", font=10)
H("9.2 Non-Functional Requirements", 2)
table(["ID", "Quality", "How it is met"],
      [["NFR-01", "Data integrity", "Primary, foreign, unique and CHECK constraints; all writes through PL/SQL packages"],
       ["NFR-02", "Concurrency", "Row-level locking with `SELECT ... FOR UPDATE WAIT 10`; savepoints; no lost updates under 12 parallel bidders"],
       ["NFR-03", "Security", "Salted password hashes; role checks on every page; bind variables only (no SQL injection); password hashes "
                              "never leave the central database (fragments and exports exclude them); blocked accounts"],
       ["NFR-04", "Auditability", "Audit triggers, autonomous audit procedure, append-only bids, Oracle Unified Auditing of DBA actions"],
       ["NFR-05", "Performance", "Indexes including a function-based index, interval partitioning with partition pruning, materialized "
                                 "view for statistics, connection pool"],
       ["NFR-06", "Reliability and recoverability", "Data Pump export/import, Flashback Query and Table, RMAN backup, one-command rebuild"],
       ["NFR-07", "Usability", "Clear messages for every rejected action, countdown timers, product photos with icon fallback, "
                               "responsive layout"],
       ["NFR-08", "Maintainability", "Rules in packages, numbered scripts, thin web tier, automated tests"],
       ["NFR-09", "Scalability", "Monthly bid partitions; city fragments at separate sites reached through database links"],
       ["NFR-10", "Availability of closing", "Auctions are closed by the database scheduler even when no user is online"]],
      [0.7, 1.6, 4.2], "Non-functional requirements", font=10)
H("9.3 Testing and Acceptance", 2)
P("The proposal defines success as: users can complete the main auction workflow, invalid bids are rejected, "
  "concurrent bid attempts are handled safely, and the required reports and audit records can be demonstrated. Each "
  f"criterion was tested (Table {tab_no[0] + 1}, Figures {fig_no[0] + 1} and {fig_no[0] + 2}; the concurrency test is "
  "shown in Section 10.12).")
table(["Acceptance criterion", "Test", "Result"],
      [["Main auction workflow can be completed", "`tests/workflow_test.py`: 23 steps from listing a product to reviewing the seller", "**23 / 23 passed**"],
       ["Invalid bids are rejected", "Workflow test steps 4, 6, 8 and 14; `10_transactions_demo.sql` (5 invalid bids)", "**All rejected with clear messages**"],
       ["Concurrent bids are handled safely", "`tests/concurrency_test.py`: same-price race, lock wait, 12 parallel bidders", "**All checks passed, no lost update**"],
       ["Reports and audit records are available", "`tests/smoke_test.py` opens all 37 pages, including 12 reports, for 4 roles", "**37 / 37 pages OK**"],
       ["Database can be rebuilt and restored", "`setup_database.bat` from scratch; `import_restore.bat` row-count comparison", "**All objects VALID, counts equal**"]],
      [1.9, 3.2, 1.4], "Acceptance criteria and test results", font=10)
figure(shot("tests", "workflow_test_01"), "End-to-end workflow test: all 23 steps passed")
figure(shot("tests", "smoke_test_01"), "Smoke test: every page for every role returns HTTP 200 (or 403/302 where access is denied)", width=4.4)

# ------------------------------------------------------------- 10 course concepts
H("10. Database Administration & Management (ITL 327) Implemented Concepts", 1, new_page=True)
P("This section follows the list of course concepts in the project proposal, in the same order. Each concept is "
  "explained, shown with the code that implements it and with the output of running it. Every console screenshot "
  "was produced by running the named script from the `database` folder against the project database; the scripts can "
  "be re-run during the demonstration.")

H("10.1 Set Operators and Subqueries", 2)
P(f"Script `09_reports_queries.sql` contains UNION, UNION ALL, INTERSECT and MINUS reports {cite('sqlref')}, "
  "single-row, multi-row (IN / ALL) and inline-view subqueries, and correlated subqueries with EXISTS and NOT EXISTS. "
  "The same queries power the administrator's Reports page.")
code(X_SETOPS, 8.5, "INTERSECT (buyers who bid and also watch) and MINUS (buyers who never bid).")
code(X_CORR, 8.5, "Correlated NOT EXISTS: sellers whose every closed auction was sold.")
sql("09_reports_queries_01", "UNION: every buyer who either placed a bid or uses the watchlist")
sql("09_reports_queries_02", "INTERSECT (bid AND watch) and MINUS (buyers who never bid, products never auctioned)")
sql("09_reports_queries_03", "UNION ALL activity timeline and a single-row subquery (sales above average)")
sql("09_reports_queries_04", "Multi-row subqueries (IN, ALL) and a subquery in FROM (inline view)")
sql("09_reports_queries_05", "Correlated subquery: each bidder's highest bid in every auction")
sql("09_reports_queries_06", "EXISTS (buyers outbid in an auction they did not win) and NOT EXISTS (sellers whose every closed auction sold)")
web("report_never_bid", "Website Reports page: MINUS report with its SQL")
web("report_interested", "Website Reports page: INTERSECT report")

H("10.2 Fragmentation, Allocation and Replication", 2)
P("A distributed database is simulated inside the XE instance with three site schemas (Karachi, Lahore and "
  "Islamabad). Each site reaches the central database through a **database link**, exactly as a remote server would "
  f"{cite('ozsu', 'admin')}.")
bullets([("Primary horizontal and vertical fragmentation: ", "USERS_<site> holds the users of one city, without the "
          "password_hash column."),
         ("Derived horizontal fragmentation: ", "AUCTIONS_<site> holds the auctions whose seller belongs to that city "
          "(semi-join with USERS)."),
         ("Allocation: ", "each fragment is stored at the site that uses it."),
         ("Replication: ", "the stable CATEGORIES table is fully replicated to every site as a FAST-refreshable "
          "materialized view, using a materialized view log on the master table."),
         ("Correctness: ", "completeness (MINUS returns 0 rows), disjointness (INTERSECT returns 0 rows) and "
          "reconstruction (UNION ALL row count equals the original) are verified by the script.")])
code(X_FRAG, 7.8, "`11_fragmentation_replication.sql`: Karachi site with database link, fragments and replica.")
code(X_GLOBAL, 8, "Global view that reconstructs AUCTIONS from the three sites over database links.")
sql("11_fragmentation_replication_03", "Global views over the database links, fragment sizes per site, completeness and disjointness checks")
sql("11_fragmentation_replication_04", "Reconstruction check (UNION ALL of fragments equals the original) and CATEGORIES replicated at all three sites")
web("report_fragments", "Website Reports page: auctions per site read through the database links")

H("10.3 Data Extraction", 2)
P("Data is extracted in three ways: (1) SQL*Plus `SET MARKUP CSV` with SPOOL writes CSV files of completed auctions, "
  "bid history, users (never the password hashes), payments and seller activity; (2) SQL/JSON functions "
  "(`JSON_OBJECT`, `JSON_ARRAYAGG`) produce a JSON document of sold auctions with nested bids for other applications; "
  f"(3) Data Pump exports only closed auctions and their bids using a QUERY filter {cite('utilities')}.")
code(X_SPOOL, 8.5, "`15_data_extraction.sql`: CSV extraction with SPOOL.")
code(X_PAR, 8.5, "`backup/export_closed_auctions.par`: Data Pump extraction with a QUERY filter.")
sql("extraction_results", "Extracted files in database\\exports: CSV and nested JSON")
sql("export_closed_auctions", "Data Pump extraction of closed auctions only (QUERY filter), one dump per partition")

H("10.4 Data Loading", 2)
P("The generated CSV files are loaded with **SQL*Loader** control files (`database/loader/*.ctl`). Dates are parsed "
  "with explicit masks, empty reserve prices and image URLs become NULL (`NULLIF ... = BLANKS`), long URLs are allowed "
  "with `CHAR(400)`, and bid rows are routed automatically into the interval partitions of BIDS. Before the bulk load "
  "the row triggers are disabled and one summary audit entry is written afterwards, a common DBA practice. After "
  "loading, `08_post_load.sql` moves the identity columns past the loaded keys, closes all historical auctions through "
  "AUCTION_PKG (so winners and payments are produced by the real business logic), simulates payments, deliveries and "
  "reviews through APP_PKG, gathers optimizer statistics and enables the scheduler jobs.")
code(X_PRODUCTS_CTL, 8.5, "`database/loader/products.ctl`: products with their image URLs.")
code(X_CTL, 8.5, "`database/loader/bids.ctl`: the historical bids.")
sql("sqlldr_load_logs_01", "SQL*Loader logs: USERS and PRODUCTS loaded with zero rejected rows")
sql("sqlldr_load_logs_02", "SQL*Loader logs: AUCTIONS and BIDS loaded (bids go into monthly partitions automatically)")
P("The whole database, including users, schema, data, fragments and audit policies, is rebuilt with one command: "
  "`database\\setup_database.bat` (about three minutes).")

H("10.5 SQL for Summarized Data", 2)
P("GROUP BY and HAVING, ROLLUP (subtotals and a grand total), CUBE (all combinations), GROUPING SETS, the GROUPING() "
  f"function and analytic functions (RANK, RATIO_TO_REPORT, running totals) {cite('dwh')} are used for auction and "
  "seller statistics. Summary views (`V_SELLER_ACTIVITY`, `V_CATEGORY_STATS`, `V_BIDS_PER_AUCTION`, "
  "`V_COMPLETED_AUCTIONS`) feed the reports.")
code(X_ROLLUP, 8.5, "ROLLUP report: sales per city and category with subtotals and a grand total.")
sql("09_reports_queries_07", "Correlated comparison and GROUP BY + HAVING (categories with more than 20 bids)")
sql("09_reports_queries_08", "ROLLUP: sales per city and category with subtotals and a grand total")
sql("09_reports_queries_09", "CUBE (all combinations) and GROUPING SETS")
sql("09_reports_queries_10", "Analytic functions: rank of sellers per city, running total of monthly bids")
sql("09_reports_queries_11", "Summary views used by the reports")
web("report_rollup", "Website Reports page: ROLLUP sales report")
web("report_sellers", "Website Reports page: seller activity summary view")

H("10.6 Backup and Recovery", 2)
P(f"Three levels of protection are implemented {cite('backup')}:")
bullets([("Logical backup (Data Pump): ", "`export_schema.bat` exports the whole AUCTION schema; `import_restore.bat` "
          "restores it into a new schema AUCTION_RESTORE and compares row counts table by table, proving the backup is "
          "usable without touching the live data."),
         ("Recovery from user errors (Flashback): ", "an accidental `DELETE` of all reviews is undone with Flashback "
          "Query and FLASHBACK TABLE, and a dropped table is restored from the recycle bin."),
         ("Physical backup (RMAN): ", "`rman_backup.rman` takes a compressed consistent backup and validates it. Because "
          "XE runs in NOARCHIVELOG mode the database must be shut down and mounted for it, so this script is run only "
          "during the demonstration; the restore procedure and the steps to enable ARCHIVELOG mode are documented in "
          "`rman_restore_notes.txt`.")])
code(X_EXPBAT, 8.5, "`backup/export_schema.bat`: Data Pump schema export.")
code(X_IMPPAR, 8.5, "`backup/import_restore.par`: import into a separate schema for verification.")
sql("export_schema", "Data Pump schema export (logical backup)")
sql("import_restore", "Data Pump import into AUCTION_RESTORE and verification: all row counts match, all objects VALID")
code(X_FLASH, 8.5, "`backup/flashback_recovery_demo.sql`: recovering from an accidental DELETE.")
sql("flashback_recovery_demo_01", "Accidental DELETE of all reviews, and Flashback Query still sees the rows")
sql("flashback_recovery_demo_02", "FLASHBACK TABLE restores the rows; a dropped table is restored from the recycle bin")
code(X_RMAN, 8.5, "RMAN consistent backup (`database/backup/rman_backup.rman`), run with `rman target /` as SYSDBA.")

H("10.7 Partitioning and Materialized Views", 2)
P("BIDS is RANGE partitioned on `bid_time` with **INTERVAL** partitioning: Oracle creates one partition per month "
  f"automatically {cite('vldb')}. Both indexes on BIDS are LOCAL. A query restricted to one month is pruned to a "
  "single partition (`PARTITION RANGE SINGLE`), while a query without a date filter scans all partitions.")
code(X_BIDS_DDL, 8.5, "`01_schema.sql`: interval-partitioned BIDS table.")
sql("12_partitioning_mview_demo_01", "Interval partitions of BIDS created automatically, with rows per partition")
sql("12_partitioning_mview_demo_02", "Partition pruning: one partition (SINGLE) versus all partitions (ALL); LOCAL indexes")
P("`MV_AUCTION_STATS` pre-computes auction statistics per category and month. It is refreshed completely on demand, "
  "from the administrator dashboard, and every 15 minutes by a DBMS_SCHEDULER job.")
code(X_MV, 8.5, "`06_views_mview_jobs.sql`: the statistics materialized view.")
sql("12_partitioning_mview_demo_03", "A new partition is created for a new month, then dropped (partition maintenance)")
sql("12_partitioning_mview_demo_04", "Materialized view metadata, contents and comparison with the live aggregate query")
sql("12_partitioning_mview_demo_05", "Manual complete refresh and the DBMS_SCHEDULER jobs")
web("report_mv_stats", "Website Reports page: statistics read from the materialized view")

H("10.8 PL/SQL Packages", 2)
P(f"Three packages hold the business logic {cite('plsql')}: **AUCTION_PKG** (auction creation, bid placement, "
  "auction closing, winner declaration and fee calculation), **APP_PKG** (registration, products, watchlist, mock "
  "payment, delivery, reviews, user administration) and **AUDIT_PKG** (audit logging). Errors are raised with "
  "`RAISE_APPLICATION_ERROR(-20xxx, message)` and shown on the website.")
code(X_PKG_SPEC, 7.8, "`04_auction_pkg.sql`: specification of AUCTION_PKG.")
P(f"The heart of the system is `PLACE_BID` (Listing {lst_no[0] + 1}, and the sequence diagram in Figure {SEQ_FIG}). The "
  "auction row is "
  "locked with `SELECT ... FOR UPDATE WAIT 10`, so a second session bidding on the same auction waits and then reads the "
  "new price; the bid insert and the price update are committed together, and any failure rolls back to the savepoint "
  "and is audited.")
code(X_PLACE_BID, 7.4, "`AUCTION_PKG.PLACE_BID`: validation, row locking, savepoint and audit of rejected bids.")
P("The Flask route for bidding only calls this procedure; every rule is enforced by the database:")
code(X_PY_CALL, 8.5, "`app/app.py`: the bid route calls `AUCTION_PKG.PLACE_BID` and shows its message.")

H("10.9 Object Types and Member Methods", 2)
P(f"`AUCTION_TYPE` is an object type {cite('objrel')} with attributes copied from an auction row and member methods "
  "such as `GET_HIGHEST_BID`, `IS_AUCTION_ACTIVE`, `MIN_NEXT_BID` and `TIME_LEFT_MINUTES`. The methods are used both in "
  "PL/SQL and directly in SQL (the website calls `auction_pkg.get_auction(:id).is_auction_active()`).")
code(X_TYPE_SPEC, 8, "`03_object_types.sql`: the abstract AUCTION_TYPE.")
sql("14_object_types_demo_01", "Type hierarchy and methods in the data dictionary")
sql("14_object_types_demo_02", "Member methods called through a parent-type variable (dynamic dispatch)")

H("10.10 Inheritance and Overriding", 2)
P("`AUCTION_TYPE` is NOT INSTANTIABLE and NOT FINAL, like an abstract class. `NORMAL_AUCTION_TYPE` and "
  "`RESERVE_AUCTION_TYPE` inherit from it and **override** `DETERMINE_WINNER`: in a normal auction the highest bid "
  "wins; in a reserve auction it wins only if it reaches the reserve price. `DESCRIBE` is also overridden and calls the "
  "parent's version with generalized invocation `(SELF AS auction_type).describe`. `AUCTION_PKG.DECLARE_WINNER` calls "
  "`v_obj.determine_winner()` on a parent-type variable, and Oracle chooses the subtype's method at run time (dynamic "
  "dispatch).")
code(X_SUBTYPES, 8, "The two subtypes and their overriding methods.")
code(X_RESERVE_WIN, 8.5, "Overridden `DETERMINE_WINNER` of the reserve auction.")
code(X_DECLARE, 7.8, "`AUCTION_PKG.DECLARE_WINNER`: polymorphic call and payment creation.")
sql("14_object_types_demo_03", "Overriding in action: the same bids give a winner under the NORMAL rule and no winner under the RESERVE rule")
web("closed_reserve_not_met", "Website: reserve auction closed with result RESERVE NOT MET")

H("10.11 Types of Methods", 2)
table(["Method type", "Where it is used"],
      [["MEMBER function", "`get_highest_bid`, `get_highest_bid_id`, `is_auction_active`, `min_next_bid`, `time_left_minutes`, `is_reserve_met`"],
       ["NOT INSTANTIABLE (abstract) member", "`determine_winner` declared in AUCTION_TYPE, implemented by each subtype"],
       ["OVERRIDING member", "`determine_winner` and `describe` in both subtypes"],
       ["STATIC function", "`auction_type.format_pkr(amount)`, called on the type, not on an object"],
       ["MAP member function", "`sort_key`: lets SQL compare and ORDER BY objects (by current price)"],
       ["User-defined CONSTRUCTOR", "`normal_auction_type(id)` and `reserve_auction_type(id)` load themselves from AUCTIONS"],
       ["Stored procedures and functions", "AUCTION_PKG, APP_PKG and AUDIT_PKG procedures; `calculate_fee`, `seller_rating` functions"]],
      [2.2, 4.3], "Types of methods used in the project")
sql("14_object_types_demo_04", "STATIC, MEMBER and package functions called inside SQL")
sql("14_object_types_demo_05", "Substitutable object table holding both subtypes, ordered with the MAP method")

H("10.12 Transaction Management", 2)
P("`10_transactions_demo.sql` demonstrates SAVEPOINT, ROLLBACK TO SAVEPOINT and ROLLBACK, a row lock taken with "
  "SELECT ... FOR UPDATE, and PLACE_BID accepting one valid bid while rejecting five invalid ones "
  f"{cite('concepts')}. The rejected attempts are rolled back but still appear in the audit log, because "
  "`AUDIT_PKG.LOG_EVENT` is an **autonomous transaction**.")
sql("10_transactions_demo_02", "SAVEPOINT and ROLLBACK TO SAVEPOINT undo only part of a transaction")
sql("10_transactions_demo_03", "SELECT ... FOR UPDATE holds a row lock until ROLLBACK")
sql("10_transactions_demo_04", "PLACE_BID: valid bid committed, invalid bids rejected and still audited")
P("The proposal's acceptance criterion \"concurrent bid attempts are handled safely\" is proven by "
  "`tests/concurrency_test.py`, which opens several real database sessions at the same time:", keep_next=True)
figure(shot("tests", "concurrency_test_01"), "Concurrency test: identical simultaneous bids, a blocked session waiting on the row lock, and 12 parallel bidders with no lost update")

H("10.13 Database and Application Auditing", 2)
P("**Application auditing:** triggers on USERS, PRODUCTS, AUCTIONS, BIDS, PAYMENTS, DELIVERIES and REVIEWS write to "
  "AUDIT_LOG in the same transaction. AUDIT_PKG.LOG_EVENT (autonomous) records rejected bids, logins, failed logins and "
  "administrator actions. The `app_user` column comes from the session's CLIENT_IDENTIFIER, which is set by the web "
  "application. A trigger makes the bid history append-only.")
P(f"**Database auditing:** Oracle Unified Auditing policies {cite('security')} record every UPDATE and DELETE on "
  "sensitive tables, by any user including a DBA, and DDL executed by the AUCTION schema.")
code(X_LOGEVENT, 8.5, "`AUDIT_PKG.LOG_EVENT`: autonomous transaction, so the audit row survives a rollback.")
code(X_IMMUTABLE, 8.5, "Trigger that makes the bid history append-only.")
code(X_AUDIT_POL, 8.5, "`13_unified_audit_system.sql`: unified audit policies.")
sql("16_audit_demo_01", "Application audit trail: events per table and operation, and latest events with the web user")
sql("16_audit_demo_02", "Security view of the audit log: rejected bids, failed logins and blocked changes")
sql("10_transactions_demo_05", "The bid history is append-only: UPDATE and DELETE on BIDS are blocked by a trigger and audited")
sql("16_audit_demo_03", "Unified auditing: a DBA's change is recorded even after ROLLBACK; DML from SQL*Plus and the web application, DDL by AUCTION")
web("admin_audit_log", "Website: administrator's audit log page")

# ------------------------------------------------------------- 11 output
H("11. Output", 1, new_page=True)
P("This section shows the working website with the sample data and product photographs. Sample accounts: "
  "administrator `admin@example.com / admin123`, seller `ali.raza@example.com / pass123`, buyer "
  "`ahmed.hassan@example.com / pass123`. The website is started with `app\\run_app.bat` and opened at "
  "http://127.0.0.1:5000. Report pages that belong to a course concept are shown in Section 10.")
H("11.1 Public Pages", 2)
web("home_live_auctions", "Home page: live auctions with photos, category filters, sorting and countdown timers",
    "The home page lists all live auctions as cards with the product photo, auction type (NORMAL or RESERVE), "
    "category, condition and city, current price, number of bids and a live countdown. The header shows totals read "
    "from the database.")
web("home_full_page", "Complete home page: every live auction card with its product photograph",
    "The full page shows every live auction with its photograph, loaded from the image URLs in the sample data.")
web("browse_category_filter", "Category filter (Vehicles) with sorting by price",
    "Choosing a category filters the auctions, and the sort menu orders them, here vehicles from the highest price.")
web("search_results", "Search for \"samsung\" with no live match, handled with a friendly message",
    "The search box looks up product names case-insensitively through the function-based index on UPPER(name).")
web("auction_detail_bid_history", "Auction page: photo, product details, current price, time left and bid history",
    "The auction page shows the photograph, seller, category, prices, reserve status and the complete bid history. "
    "The price and countdown refresh every five seconds.")
web("register_page", "Registration form for a buyer or seller account",
    "A new user chooses to buy or sell and enters name, e-mail, phone, city and password.")
web("register_duplicate_email_rejected", "Registration rejected: the e-mail address is already registered",
    "The duplicate e-mail is detected by APP_PKG.REGISTER_USER and the unique constraint, and the message is shown "
    "on the form.")
web("login_page", "Login page with the sample accounts",
    "The login page lists the demo accounts used in this report.")
web("blocked_user_login_refused", "Login refused for a user blocked by the administrator (also audited)",
    "A blocked user cannot log in; the failed attempt is written to the audit log.")
H("11.2 Buyer", 2)
web("buyer_logged_in_home", "Buyer's \"My bids\" page after login",
    "After logging in, the buyer sees a summary of bids, auctions joined, items won and the watchlist, with photos.")
web("buyer_auction_page_bid_form", "Bid form showing the minimum allowed bid",
    "On an active auction the buyer sees the minimum next bid (current price plus the minimum increment) and can "
    "add the auction to the watchlist.")
web("bid_rejected_too_low", "A bid below the minimum is rejected by the database (server-side validation)",
    "A bid that is too low is rejected by AUCTION_PKG.PLACE_BID with ORA-20015; the message appears at the top.")
web("bid_accepted", "A valid bid is accepted; the buyer becomes the highest bidder",
    "A valid bid is committed, the current price and bid count change, and the bid appears in the history.")
web("reserve_auction_page", "Reserve auction: the reserve price is hidden but its status is shown",
    "For a RESERVE auction the buyer sees whether the reserve has been met, but not the reserve amount.")
web("buyer_dashboard", "Buyer dashboard: won auctions, payments, bidding activity and watchlist",
    "The dashboard shows each auction the buyer joined with a status of leading, outbid, won, lost or reserve not "
    "met, using the product photos as thumbnails.")
web("mock_payment_form", "Mock payment form: no gateway; payment and delivery are created in one transaction",
    "The winner chooses a payment method and shipping address. No money is charged; APP_PKG.MAKE_PAYMENT marks the "
    "payment PAID and creates the delivery.")
web("payment_done_buyer_dashboard", "After payment: status PAID with a transaction reference; delivery PENDING",
    "After paying, the payment shows as PAID with a transaction reference and the delivery as pending.")
web("closed_auction_winner", "Closed auction with its winner and final price",
    "When an auction closes, its page shows the final price and the winning buyer.")
H("11.3 Seller", 2)
web("seller_dashboard", "Seller panel: products, auctions, sales, fees, payouts and deliveries",
    "The seller panel lists products with photos and their auctions, sales with the platform fee and payout, and "
    "the delivery status of each sale.")
web("seller_add_product", "Adding a product with an image URL",
    "A seller adds a product with category, condition, description and an optional image URL; the product photo is "
    "shown everywhere the product appears.")
web("seller_create_auction", "Creating a RESERVE auction (validated by AUCTION_PKG.CREATE_AUCTION)",
    "The seller chooses the auction type, prices, increment, reserve and times. The database validates every value.")
web("seller_new_auction_live", "The new auction is live immediately, with its photo",
    "The new auction appears at once; the seller sees that they cannot bid on their own item.")
web("seller_marks_delivery_shipped", "Seller updates delivery status from PENDING to SHIPPED to DELIVERED",
    "The seller moves each paid order through the delivery statuses; every change is audited.")
web("seller_public_profile_reviews", "Public seller profile with rating, live listings and reviews",
    "Buyers can see a seller's rating, statistics, live listings and the reviews left by previous winners.")
H("11.4 Administrator", 2)
web("admin_dashboard", "Administrator dashboard: statistics, bids per monthly partition, scheduler jobs, MV status, auctions ending soon and latest audit events",
    "The dashboard summarises the whole system, including the bids per monthly partition of BIDS, the state of the "
    "scheduler jobs and of the statistics materialized view.")
web("admin_users", "User management: block and unblock accounts",
    "The administrator sees all users with their role, city and activity and can block or unblock them.")
web("admin_auctions_active", "Auction management: close now or cancel",
    "Auctions can be filtered by status and closed or cancelled by the administrator.")
web("report_bids_per_auction", "Report: total bids per auction",
    "Twelve reports are available on the Reports page; each one can show its SQL.")
web("report_completed", "Report: completed auctions with payment and delivery status")
web("report_categories", "Report: category statistics (live view)")
web("report_engaged", "Report: all engaged users, bidders, watchers and reviewers (UNION)")
web("report_above_avg", "Report: sales above the average sale price (nested subquery)")
web("report_outbid", "Report: buyers outbid in auctions they did not win (correlated EXISTS)")
web("admin_audit_rejected_bids", "Audit log filtered to rejected bids, with the reason from the database",
    "The audit log can be filtered by table and operation; here only rejected bids are shown with the reason.")
web("admin_force_close_winner_declared", "Administrator force-closes a reserve auction; the highest bid is below the reserve, so the result is RESERVE NOT MET",
    "The administrator can close an auction before its end time. The overridden DETERMINE_WINNER method of the "
    "reserve auction decides the result.")

# ------------------------------------------------------------- 12 future work
H("12. Future Work", 1, new_page=True)
bullets([("Proxy (automatic) bidding: ", "buyers enter a maximum amount and the system bids for them in minimum steps."),
         ("Anti-sniping: ", "extend the end time automatically when a bid arrives in the last minutes."),
         ("Real payments and couriers: ", "integrate a payment gateway and courier tracking instead of mock records."),
         ("Push updates: ", "replace 5-second polling with WebSockets or server-sent events."),
         ("Image uploads: ", "store uploaded product photos (for example as BLOBs or in object storage) instead of URLs."),
         ("Real distributed deployment: ", "place the Karachi, Lahore and Islamabad sites on separate servers, and use "
          "Oracle Data Guard or GoldenGate for high availability."),
         ("Online backups: ", "run the database in ARCHIVELOG mode so RMAN can take hot backups and recover to a point "
          "in time."),
         ("Mobile application and notifications: ", "e-mail or SMS alerts when a buyer is outbid or wins."),
         ("Analytics: ", "fraud detection on bidding patterns and recommendations based on watchlists and bids.")])

# ------------------------------------------------------------- 13 conclusion
H("13. Conclusion", 1)
P("The project delivers a working online auction system whose correctness is guaranteed by the database itself: "
  "constraints keep the data valid, PL/SQL packages enforce the auction rules, row locking makes concurrent bidding "
  "safe, object types with overriding choose the winner, and triggers and unified auditing record every important "
  "action. The Flask website stays thin, and realistic sample data with product photographs makes the system easy to "
  "demonstrate.")
P("All thirteen course concepts listed in the proposal were implemented, demonstrated with reproducible scripts and "
  "tested: set operators and subqueries, fragmentation and replication, data extraction and loading, summarized SQL, "
  "backup and recovery, partitioning and materialized views, PL/SQL packages, object types, inheritance and method "
  "types, transaction management, and auditing. The complete database can be rebuilt with a single command, which "
  "made the project a practical exercise in database administration as well as development.")

# ------------------------------------------------------------- 14 source code
H("14. Source Code", 1, new_page=True)
P("The complete source code of the project (database scripts, web application, tests, diagrams and this report's "
  "tools) is available in the following GitHub repository:", keep_next=True)
box = doc.add_table(rows=1, cols=1)
box.alignment = WD_TABLE_ALIGNMENT.CENTER
borders(box, color="1F3A5F", sz=12)
fixed_widths(box, [TEXT_W])
cell_margins(box, 120, 120, 160, 160)
cell = box.rows[0].cells[0]
cell.width = Inches(TEXT_W)
shade(cell, "EEF2F8")
bp = cell.paragraphs[0]
bp.paragraph_format.line_spacing = 1.15
bp.paragraph_format.space_after = Pt(0)
r = bp.add_run("GitHub repository: "); r.bold = True
if GITHUB_URL:
    hyperlink(bp, GITHUB_URL, GITHUB_URL)
else:
    r = bp.add_run("[paste the GitHub repository link here]")
    r.highlight_color = WD_COLOR_INDEX.YELLOW
gap = doc.add_paragraph(); gap.paragraph_format.line_spacing = 1.0
P(f"The repository has the folder structure shown in Table {STRUCT_TAB} (Section 7.5). To run the project:", keep_next=True)
bullets(["Install Oracle Database 21c XE (or 19c) with the pluggable database XEPDB1, and Python 3.10 or later with "
         "`pip install flask oracledb`.",
         "Build the database: run `database\\setup_database.bat` (optional argument: the SYSTEM password). It creates the "
         "users, schema, packages, sample data with product images, fragments, jobs and audit policies.",
         "Start the website: run `app\\run_app.bat`, then open http://127.0.0.1:5000 and log in with a sample account.",
         "Run the tests: `python tests\\smoke_test.py`, `python tests\\workflow_test.py` and `python tests\\concurrency_test.py`.",
         "Run the concept demonstrations: open any `database\\09` to `17` script in SQL Developer as AUCTION and run it as "
         "a script (F5). `13_unified_audit_system.sql` and `16_audit_demo.sql` run as SYSTEM.",
         "Backup and recovery: `database\\backup\\export_schema.bat`, `import_restore.bat` and "
         "`flashback_recovery_demo.sql`; RMAN: `rman target / cmdfile=database\\backup\\rman_backup.rman` from an "
         "administrator prompt (this shuts the database down)."], numbered=True)

# ------------------------------------------------------------- references
H("References", 1, new_page=True)
for i, key in enumerate(cited):
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.left_indent = Inches(0.45)
    pf.first_line_indent = Inches(-0.45)
    pf.tab_stops.add_tab_stop(Inches(0.45))
    pf.space_after = Pt(4)
    pf.line_spacing = 1.15
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p.add_run(f"[{i + 1}]\t")
    text = REFS[key]
    # italicise the title of books and manuals (IEEE style)
    m = re.match(r"^(.*?, )((?:Oracle Database|Fundamentals|Principles)[^.]*?)(, \d|\. \[Online\]| \d|\.)", text)
    if m and not text.startswith(m.group(1) + '"'):
        p.add_run(m.group(1))
        r = p.add_run(m.group(2)); r.italic = True
        p.add_run(text[len(m.group(1)) + len(m.group(2)):])
    else:
        p.add_run(text)

unused = [k for k in REFS if k not in cited]
if unused:
    raise SystemExit(f"references never cited: {unused}")

doc.save(OUT)
print("saved", OUT, f"({fig_no[0]} figures, {tab_no[0]} tables, {lst_no[0]} listings, {len(cited)} references)")
