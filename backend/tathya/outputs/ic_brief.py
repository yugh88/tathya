# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""The IC note as a 5-page decision brief for a treasury reader (Word; the PDF is LibreOffice's rendering of it).

  1 Decision snapshot   2 Company and offerings   3 Financials and valuation   4 Risks and strategy
  5 Issue structure, anchors and compliance

The ten sections the brief requires (executive summary ... recommendation fields) all appear: see SECTION_MAP.
Rules: every figure carries its source as a small grey tag ("p. 94" = that RHP page, "calc" = computed by the
calculation engine from cited figures; the formula is in the IPO Working). Nothing here computes a number: values
are facts, engine metrics or the analysis modules' results, only formatted. Summary lines are templates over those
values and never add a number. The decision box is left for a person. `check_words` fails the build when an
engineering word reaches the note; `ic_brief_pages` fails it when the PDF runs past the page budget or a page title
lands on the wrong page.
"""
from __future__ import annotations

import collections
import io
import pathlib
import re
from decimal import Decimal
from typing import Any

from tathya.analysis.anchors import anchor_quality
from tathya.analysis.valuation import valuation_indicator
from tathya.calc.engine import display
from tathya.numbers import fmt_indian

ROOT = pathlib.Path(__file__).resolve().parents[3]
FONT_DIR = ROOT / "templates" / "fonts"
FONT = "Plus Jakarta Sans"

# Frosted Ledger: cream page, indigo accents; status colours are the app's (frontend/app/tokens.css)
CREAM, CARD, INK, INK2, MUTED, TAG, LINE = "FAF7F0", "FFFFFF", "1A1C20", "3E4249", "5F636C", "8A8D94", "E3E1DA"
INDIGO, INDIGO_2, INDIGO_W, INDIGO_L = "312E81", "4F46E5", "EEEDFB", "C7C4F0"
PILL = {"pass": ("2C6E49", "E7F1EA", "Pass"), "fail": ("A8352C", "F7E6E3", "Fail"),
        "cond": ("7E5209", "F8EDD6", "Conditional"), "review": ("7E5209", "F8EDD6", "Needs your review"),
        "high": ("A8352C", "F7E6E3", "High"), "medium": ("7E5209", "F8EDD6", "Medium"), "low": ("2C6E49", "E7F1EA", "Low"),
        "rate": ("5F636C", "EFEEEA", "To rate")}
STATUS = {"PASS": "pass", "FAIL": "fail", "CONDITIONAL": "cond", "MANUAL_REVIEW": "review"}
LIGHT = {"pass": "3E8E5E", "cond": "D49A2A", "review": "D49A2A", "fail": "C2362B"}
NOT_FOUND = "Not found in the RHP"

PAGE_TITLES = ["Decision snapshot", "Company and offerings", "Financials and valuation", "Risks and strategy",
               "Issue structure, anchors and compliance"]
SECTION_MAP = {  # the brief's required IC-note contents -> where they are in this layout
    "Executive summary": 1, "Recommendation fields (human only)": 1, "Company and industry profile": 2,
    "Financial analysis": 3, "Valuation": 3, "Strengths": "1, 2", "Risks": "1, 4", "Issue details": 5,
    "Anchor assessment": "1, 5", "Compliance status": "1, 5"}

# Words a finance reader should never meet in the note (the build fails on any). RHP quotations are exempt.
BANNED = [r"\bextraction\b", r"NOT[ _]FOUND", r"\bhash(es|ed)?\b", r"\bstale\b", r"\bgateway\b", r"\bdecimal\b",
          r"\bexception id\b", r"\bEXC-\d", r"\bblocked\b", r"\bverified\b", r"MANUAL_REVIEW", r"\bCONDITIONAL\b",
          r"\bLLM\b", r"\bAPI\b", r"\bjson\b", r"\bn/m\b", r"\bnull\b", r"\bNone\b", r"\bfact_id\b", r"_pct\b", r"@FY"]

CASE_EXACT = {r"NOT[ _]FOUND", r"MANUAL_REVIEW", r"\bCONDITIONAL\b", r"\bLLM\b", r"\bAPI\b", r"\bNone\b", r"\bEXC-\d", r"@FY"}

POLICY_LABEL = {  # plain names for the checks; unknown rules fall back to the rule text
    "R1_RATING": "Credit rating BBB− or better", "R2_MCAP": "Market cap at least ₹2,000 cr",
    "R3_PROFIT_3Y": "Profit in each of the last 3 years", "R4_FREE_FLOAT": "Public float at least 10%",
    "R5_BANK_HOLDING": "Bank's stake below 1%", "R6_GROUP_CONC": "Industry allotment within ₹50 cr",
    "R7_STOP_LOSS": "5% stop-loss can be set", "L1_ISSUER_LIMIT": "Single-company limit",
    "L2_ANNUAL_IPO_LIMIT": "Annual IPO limit", "L3_CME_LIMIT": "Capital-market exposure limit",
    "RBI_SFB_CME_AGG": "RBI: market exposure within 40% of Tier 1", "RBI_SFB_CME_DIRECT": "RBI: direct equity within 20%",
    "RBI_SFB_INTERNAL_CEILING": "RBI: board ceiling within 40%", "RBI_BR_19_2": "RBI: stake within 30% of company capital"}
EXC_PLAIN = {"stale_market_data": "only shown in a document dated after the decision date",
             "missing_field": "not found in the RHP", "conflict": "sources disagree", "conflicting_values": "sources disagree",
             "security": "file held back for a safety check", "citation_rejected": "the quoted line was not on the cited page",
             "extraction_error": "could not be read from the document",
             "unsupported_calculation": "not calculated because the periods differ",
             "low_confidence": "read with low confidence", "policy_uncertain": "the bank's policy file is a placeholder",
             "policy_breach": "breaks a policy limit"}


class WordsError(RuntimeError):
    pass


class PageBudgetError(RuntimeError):
    pass


def _dec(v: Any) -> Decimal | None:
    try:
        return None if v is None or v == "" else Decimal(str(v))
    except ArithmeticError:
        return None


def _sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[a-z0-9\)”\"])\.\s+(?=[A-Z])", str(text or "").replace("\n", " "))
    return [p.strip().rstrip(".") + "." for p in parts if len(p.strip()) > 20]


def _clip_words(text: str, n: int) -> str:
    w = str(text).split()
    return " ".join(w[:n]) + ("…" if len(w) > n else "")


def _name_case(s: str) -> str:
    """'CECILIA D'SOUZA' -> 'Cecilia D'Souza' (display only)."""
    def one(w: str) -> str:
        if w.lower() in ("and", "of", "the", "&"):
            return w.lower()
        return "'".join(x[:1].upper() + x[1:].lower() for x in w.split("'"))
    return " ".join(one(w) for w in str(s).split())


def _short_company(n: str) -> str:
    return re.sub(r"\s*(\(India\))?\s*(Private\s+)?Limited$", "", n.strip(), flags=re.I)


# ===================================================================== RHP headings (strengths, strategies)
def rhp_headings(run: dict, var: pathlib.Path, start: str, stop: str, limit: int = 6) -> list[dict]:
    """Bold sub-headings of an RHP 'Our Business' part, read from the PDF itself: verbatim text and page.
    start/stop: the part's heading and the next one (e.g. 'OUR STRENGTHS', 'OUR STRATEGIES')."""
    try:
        import pymupdf
    except ImportError:
        return []
    f = run["facts"].get("business_summary") or {}
    src = f.get("source") or {}
    doc = next((d for d in run["documents"] if d["filename"] == src.get("file")), None)
    if not doc:
        return []
    cands = [var / "store" / "originals" / f"{doc['sha256']}.pdf", ROOT / "var" / "store" / "originals" / f"{doc['sha256']}.pdf"]
    cands += [p for p in (ROOT / "inputs").rglob(doc["filename"])] if (ROOT / "inputs").exists() else []
    path = next((p for p in cands if p.exists()), None)
    if not path:
        return []
    span = ((run.get("sections") or {}).get(doc.get("doc_id")) or {}).get("business") or [src.get("page", 1), src.get("page", 1) + 40]
    out, on = [], False
    with pymupdf.open(str(path)) as pdf:
        for pno in range(max(1, span[0]), min(len(pdf), span[1]) + 1):
            for b in pdf[pno - 1].get_text("dict")["blocks"]:
                for ln in b.get("lines", []):
                    text = "".join(s["text"] for s in ln["spans"]).strip()
                    bold = all(("Bold" in s["font"] or s["flags"] & 16) for s in ln["spans"] if s["text"].strip())
                    if not text:
                        continue
                    if text.upper().startswith(start):
                        on = True
                        continue
                    if on and (text.upper().startswith(stop) or (bold and text.isupper() and len(text.split()) >= 2)):
                        return out[:limit]
                    if not (on and bold) or text.isupper():
                        continue
                    if (re.match(r"(?i)(as of|for the|months|particulars|note|\*|\(|source)", text) or text.endswith((":", ","))
                            or re.search(r"(?i)\bended\b", text)):
                        continue
                    if out and out[-1]["page"] == pno and text[:1].islower():
                        out[-1]["text"] = out[-1]["text"] + " " + text  # a heading wrapped onto a second line
                    elif 4 <= len(text.split()) <= 22:
                        out.append({"text": text, "page": pno})
                        if len(out) > limit:
                            return out[:limit]
    return out[:limit]


# ===================================================================== charts (Pillow, drawn from formatted values)
def _font(size: int, weight: str = "Regular"):
    from PIL import ImageFont
    p = FONT_DIR / f"PlusJakartaSans-{weight}.ttf"
    return ImageFont.truetype(str(p), size) if p.exists() else ImageFont.load_default()


def chart_fin(years: list[str], rev: list[Decimal | None], pat: list[Decimal | None], rev_lbl: list[str], pat_lbl: list[str]) -> io.BytesIO:
    """Grouped bars: revenue and PAT per year (₹ cr labels as formatted by the engine)."""
    from PIL import Image, ImageDraw
    W, H, top, base = 1200, 560, 70, 470
    im = Image.new("RGB", (W, H), "#FFFFFF")
    d = ImageDraw.Draw(im)
    d.text((24, 14), "Revenue and profit (PAT), ₹ crore", font=_font(30, "SemiBold"), fill="#" + INK)
    vals = [abs(v) for v in rev + pat if v is not None]
    mx = max(vals) if vals else Decimal(1)
    zero = base
    gw = (W - 80) / max(1, len(years))
    for i, y in enumerate(years):
        x0 = 60 + i * gw
        for j, (v, lbl, col) in enumerate(((rev[i], rev_lbl[i], "#" + INDIGO_2), (pat[i], pat_lbl[i], "#" + INDIGO_L))):
            if v is None:
                continue
            h = float(abs(v) / mx) * (base - top - 40)
            bx = x0 + 40 + j * 150
            y0, y1 = (zero - h, zero) if v >= 0 else (zero, zero + min(h, H - zero - 70))
            d.rounded_rectangle([bx, y0, bx + 130, y1], radius=8, fill=col)
            d.text((bx + 65, y0 - 10 if v >= 0 else y1 + 26), lbl, font=_font(24, "SemiBold"), fill="#" + INK, anchor="ms")
        d.text((x0 + 180, base + 46), y, font=_font(26, "Medium"), fill="#" + MUTED, anchor="ms")
    d.line([40, zero, W - 20, zero], fill="#" + LINE, width=3)
    for k, (lab, col) in enumerate((("Revenue", INDIGO_2), ("PAT", INDIGO_L))):
        d.rounded_rectangle([W - 330 + k * 160, 22, W - 306 + k * 160, 46], radius=5, fill="#" + col)
        d.text((W - 296 + k * 160, 20), lab, font=_font(24), fill="#" + INK2)
    out = io.BytesIO()
    im.save(out, "PNG", dpi=(300, 300))
    out.seek(0)
    return out


def chart_peers(rows: list[tuple[str, Decimal, str, bool]], median: Decimal | None) -> io.BytesIO:
    """Horizontal P/E bars: (name, P/E, label, is_issuer); dashed line at the peer median."""
    from PIL import Image, ImageDraw
    W, rh, top = 1200, 66, 80
    H = top + rh * len(rows) + 40
    im = Image.new("RGB", (W, H), "#FFFFFF")
    d = ImageDraw.Draw(im)
    d.text((24, 16), "P/E (price to earnings), times", font=_font(30, "SemiBold"), fill="#" + INK)
    mx = max([r[1] for r in rows] + ([median] if median else [])) or Decimal(1)
    x0, span = 380, W - 380 - 150
    for i, (name, v, lbl, me) in enumerate(rows):
        y = top + i * rh
        d.text((x0 - 18, y + 28), _clip_words(name, 3), font=_font(25, "SemiBold" if me else "Regular"),
               fill="#" + (INDIGO if me else INK2), anchor="rm")
        w = float(v / mx) * span
        d.rounded_rectangle([x0, y + 8, x0 + w, y + 48], radius=8, fill="#" + (INDIGO_2 if me else "C9CBD6"))
        d.text((x0 + w + 14, y + 28), lbl, font=_font(25, "SemiBold"), fill="#" + INK, anchor="lm")
    if median:
        mxp = x0 + float(median / mx) * span
        for yy in range(top, top + rh * len(rows), 18):
            d.line([mxp, yy, mxp, yy + 9], fill="#" + MUTED, width=3)
        d.text((mxp, top - 8), "peer median", font=_font(22), fill="#" + MUTED, anchor="ms")
    out = io.BytesIO()
    im.save(out, "PNG", dpi=(300, 300))
    out.seek(0)
    return out


# ===================================================================== Word building blocks
class Doc:
    def __init__(self, template: pathlib.Path | None):
        from docx import Document
        from docx.shared import Cm, Pt
        self.d = Document(str(template)) if template and template.exists() else Document()
        body = self.d.element.body
        for el in list(body):
            if not el.tag.endswith("}sectPr"):
                body.remove(el)
        s = self.d.sections[0]
        s.page_width, s.page_height = Cm(21.0), Cm(29.7)
        s.left_margin = s.right_margin = Cm(1.5)
        s.top_margin, s.bottom_margin = Cm(1.2), Cm(1.3)
        s.header_distance, s.footer_distance = Cm(0.5), Cm(0.6)
        st = self.d.styles["Normal"]
        st.font.name, st.font.size = FONT, Pt(8.5)
        self._rfonts(st.element.get_or_add_rPr())
        st.paragraph_format.space_after = Pt(0)
        st.paragraph_format.space_before = Pt(0)
        st.paragraph_format.line_spacing = 1.08
        self._background()
        self.quotes: list[str] = []
        self.width = Cm(18.0)

    # -- xml helpers
    @staticmethod
    def _el(tag: str, **attrs):
        from docx.oxml import OxmlElement
        from docx.oxml.ns import qn
        e = OxmlElement(tag)
        for k, v in attrs.items():
            e.set(qn(f"w:{k}"), str(v))
        return e

    def _rfonts(self, rpr) -> None:
        from docx.oxml.ns import qn
        rf = rpr.find(qn("w:rFonts"))
        if rf is None:
            rf = self._el("w:rFonts")
            rpr.insert(0, rf)
        for k in ("ascii", "hAnsi", "cs", "eastAsia"):
            rf.set(qn(f"w:{k}"), FONT)

    def _background(self) -> None:
        from docx.oxml.ns import qn
        root = self.d.element
        if root.find(qn("w:background")) is None:
            root.insert(0, self._el("w:background", color=CREAM))
        st = self.d.settings.element
        if st.find(qn("w:displayBackgroundShape")) is None:
            st.insert(0, self._el("w:displayBackgroundShape"))

    def shade(self, cell, fill: str) -> None:
        tcPr = cell._tc.get_or_add_tcPr()
        tcPr.append(self._el("w:shd", val="clear", color="auto", fill=fill))

    def cell_borders(self, cell, color: str = LINE, sides: str = "top left bottom right", sz: int = 4) -> None:
        tcPr = cell._tc.get_or_add_tcPr()
        b = self._el("w:tcBorders")
        for s in ("top", "left", "bottom", "right"):
            b.append(self._el(f"w:{s}", val="single" if s in sides else "nil", sz=sz, color=color, space=0))
        tcPr.append(b)

    def valign(self, cell, v: str = "center") -> None:
        cell._tc.get_or_add_tcPr().append(self._el("w:vAlign", val=v))

    # -- text
    def run(self, p, text: str, size: float = 8.5, bold: bool = False, color: str = INK, italic: bool = False,
            fill: str | None = None, quote: bool = False):
        from docx.shared import Pt, RGBColor
        r = p.add_run(text)
        r.font.size, r.font.bold, r.font.italic = Pt(size), bold, italic
        r.font.color.rgb = RGBColor.from_string(color)
        r.font.name = FONT
        self._rfonts(r._r.get_or_add_rPr())
        if fill:
            r._r.get_or_add_rPr().append(self._el("w:shd", val="clear", color="auto", fill=fill))
        if quote:
            self.quotes.append(text)
        return r

    def para(self, where=None, after: float = 2, before: float = 0, align: str | None = None, indent: float = 0):
        from docx.enum.text import WD_ALIGN_PARAGRAPH
        from docx.shared import Cm, Pt
        if where is None:
            p = self.d.add_paragraph()
        else:  # a table cell: reuse its first, empty paragraph
            p = where.paragraphs[0] if (len(where.paragraphs) == 1 and not where.paragraphs[0].text
                                        and not where.paragraphs[0].runs) else where.add_paragraph()
        pf = p.paragraph_format
        pf.space_after, pf.space_before = Pt(after), Pt(before)
        if indent:
            pf.left_indent, pf.first_line_indent = Cm(indent), Cm(-indent)
        if align:
            p.alignment = {"center": WD_ALIGN_PARAGRAPH.CENTER, "right": WD_ALIGN_PARAGRAPH.RIGHT}[align]
        return p

    def tag(self, p, text: str | None) -> None:
        if text:
            self.run(p, f"  {text}", size=6.5, color=TAG)

    def pill(self, p, kind: str, size: float = 7, label: str | None = None) -> None:
        fg, bg, lab = PILL[kind]
        self.run(p, f" {label or lab} ", size=size, bold=True, color=fg, fill=bg)

    def line(self, where, parts: list, size: float = 8.5, after: float = 2, bullet: bool = False, color: str = INK):
        """parts: text | (value, tag) | ('quote', text, tag)."""
        p = self.para(where, after=after, indent=0.32 if bullet else 0)
        if bullet:
            self.run(p, "•\t", size=size, color=INDIGO_2, bold=True)
            from docx.shared import Cm
            p.paragraph_format.tab_stops.add_tab_stop(Cm(0.32))
        for x in parts:
            if isinstance(x, str):
                self.run(p, x, size=size, color=color)
            elif len(x) == 3 and x[0] == "quote":
                self.run(p, x[1], size=size, color=INK2, quote=True)
                self.tag(p, x[2])
            else:
                self.run(p, str(x[0]), size=size, bold=True, color=color)
                self.tag(p, x[1])
        return p

    def h1(self, title: str, sub: str = "") -> None:
        p = self.para(after=1)
        self.run(p, title, size=15, bold=True, color=INDIGO)
        if sub:
            self.run(self.para(after=6), sub, size=8, color=MUTED)

    def h2(self, where, title: str, before: float = 5) -> None:
        p = self.para(where, after=2.5, before=before)
        self.run(p, title.upper(), size=7.5, bold=True, color=INDIGO)
        pPr = p._p.get_or_add_pPr()
        b = self._el("w:pBdr")
        b.append(self._el("w:bottom", val="single", sz=4, color=INDIGO_L, space=1))
        pPr.append(b)

    def means(self, where, text: str, after: float = 3) -> None:
        p = self.para(where, after=after, before=2)
        self.run(p, "What this means  ", size=7.5, bold=True, color=INDIGO)
        self.run(p, text, size=8, italic=True, color=INK2)
        self.tag(p, "summary")

    def table(self, cols: list[float], rows: int = 1, where=None, borders: bool = False):
        from docx.enum.table import WD_TABLE_ALIGNMENT
        from docx.shared import Cm
        t = (where.add_table(rows=rows, cols=len(cols)) if where is not None else self.d.add_table(rows=rows, cols=len(cols)))
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        t.autofit = False
        tblPr = t._tbl.tblPr
        tblPr.append(self._el("w:tblLayout", type="fixed"))
        mar = self._el("w:tblCellMar")
        for s, v in (("top", 30), ("left", 70), ("bottom", 30), ("right", 70)):
            mar.append(self._el(f"w:{s}", w=v, type="dxa"))
        tblPr.append(mar)
        if not borders:
            tb = self._el("w:tblBorders")
            for s in ("top", "left", "bottom", "right", "insideH", "insideV"):
                tb.append(self._el(f"w:{s}", val="nil"))
            tblPr.append(tb)
        for i, w in enumerate(cols):
            t.columns[i].width = Cm(w)
            for c in t.columns[i].cells:
                c.width = Cm(w)
        return t

    def grid(self, headers: list[str], rows: list[list], cols: list[float], size: float = 7.5, zebra: bool = True,
             where=None):
        """A data table: header row in indigo-weak, thin row rules. Cells: text | (value, tag) | ('pill', kind[, label])."""
        from docx.shared import Cm
        t = self.table(cols, rows=1 + len(rows), where=where)
        for i, h in enumerate(headers):
            c = t.rows[0].cells[i]
            self.shade(c, INDIGO_W)
            self.run(self.para(c, after=0), h.strip(), size=size - 0.5, bold=True, color=INDIGO)
        for r, row in enumerate(rows, 1):
            for i, v in enumerate(row):
                c = t.rows[r].cells[i]
                c.width = Cm(cols[i])
                self.cell_borders(c, LINE, "bottom")
                if zebra and r % 2 == 0:
                    self.shade(c, "FCFBF8")
                else:
                    self.shade(c, CARD)
                p = self.para(c, after=0)
                if isinstance(v, tuple) and v and v[0] == "pill":
                    self.pill(p, v[1], size=size - 1, label=v[2] if len(v) > 2 else None)
                elif isinstance(v, tuple):
                    self.run(p, str(v[0]), size=size, bold=i > 0, color=INK if v[0] != NOT_FOUND else MUTED)
                    self.tag(p, v[1])
                elif isinstance(v, list):  # rich parts
                    for x in v:
                        if isinstance(x, tuple) and x[0] == "quote":
                            self.run(p, x[1], size=size, color=INK2, quote=True)
                            self.tag(p, x[2])
                        elif isinstance(x, tuple):
                            self.run(p, str(x[0]), size=size, bold=True)
                            self.tag(p, x[1])
                        else:
                            self.run(p, x, size=size)
                else:
                    self.run(p, "" if v is None else str(v), size=size, color=INK if i else INK2)
        return t

    def embed_fonts(self) -> None:
        """Embed Plus Jakarta Sans (SIL OFL 1.1, templates/fonts/OFL.txt) so Word and LibreOffice render the note in it
        on any machine. ECMA-376 obfuscated fonts: the first 32 bytes XOR the reversed GUID key."""
        import uuid

        from docx.opc.constants import RELATIONSHIP_TYPE as RT
        from docx.opc.packuri import PackURI
        from docx.opc.part import Part
        from docx.oxml.ns import qn
        files = {"Regular": "embedRegular", "Bold": "embedBold"}
        if not all((FONT_DIR / f"PlusJakartaSans-{w}.ttf").exists() for w in files):
            return
        doc_part = self.d.part
        ft_part = next((r.target_part for r in doc_part.rels.values() if r.reltype == RT.FONT_TABLE), None)
        if ft_part is None:
            return
        from docx.oxml import parse_xml
        root = parse_xml(ft_part.blob)
        font = next((f for f in root.findall(qn("w:font")) if f.get(qn("w:name")) == FONT), None)
        if font is None:
            font = self._el("w:font", name=FONT)
            root.append(font)
        for i, (w, tag) in enumerate(files.items(), 1):
            g = uuid.uuid4()
            key = bytes.fromhex(g.hex)[::-1]
            data = bytearray((FONT_DIR / f"PlusJakartaSans-{w}.ttf").read_bytes())
            for j in range(32):
                data[j] ^= key[j % 16]
            part = Part(PackURI(f"/word/fonts/font{i}.odttf"), "application/vnd.openxmlformats-officedocument.obfuscatedFont",
                        bytes(data), doc_part.package)
            rid = ft_part.relate_to(part, RT.FONT)
            e = self._el(f"w:{tag}", fontKey="{" + str(g).upper() + "}")
            e.set(qn("r:id"), rid)
            font.append(e)
        from lxml import etree
        ft_part._blob = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)
        st = self.d.settings.element
        if st.find(qn("w:embedTrueTypeFonts")) is None:
            st.insert(0, self._el("w:embedTrueTypeFonts"))

    def page_break(self) -> None:
        from docx.enum.text import WD_BREAK
        self.para(after=0).add_run().add_break(WD_BREAK.PAGE)

    def footer(self, text: str) -> None:
        sec = self.d.sections[0]
        fp = sec.footer.paragraphs[0] if sec.footer.paragraphs else sec.footer.add_paragraph()
        fp.text = ""
        self.run(fp, text + " · page ", size=6.5, color=TAG)
        for code in ("PAGE",):
            r = self.run(fp, "", size=6.5, color=TAG)
            r._r.append(self._el("w:fldChar", fldCharType="begin"))
            it = self._el("w:instrText")
            it.text = code
            it.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
            r._r.append(it)
            r._r.append(self._el("w:fldChar", fldCharType="end"))
        self.run(fp, f" of {len(PAGE_TITLES)}", size=6.5, color=TAG)


# ===================================================================== the brief
class Brief:
    def __init__(self, ctx, rules: dict, var: pathlib.Path):
        self.c, self.run, self.rules, self.var = ctx, ctx.run, rules, var
        f = self.run["facts"]
        self.fys = sorted({k.split("@")[1] for k in f if k.startswith("revenue_ops@FY")})[-3:]
        self.fy = self.fys[-1] if self.fys else ""
        self.stub = next(iter(sorted({k.split("@")[1] for k in f if k.startswith("pat@") and "M-" in k})), None)
        self.pol = self.run["policy"]
        self.vi = valuation_indicator(self.run) or {}
        self.aq = anchor_quality(self.run) or {}
        self.deal = self.run["config"].get("deal") or {}
        self.sme = self.deal.get("board") == "sme"

    # -- values with their source tag
    def src(self, fid: str) -> str | None:
        f = self.run["facts"].get(fid)
        if not f or not f.get("source") or f.get("value") is None:
            return None
        s = f["source"]
        d = self.c.docs.get(s["file"], {})
        lab = {"rhp": "", "anchor_filing": "Anchor letter ", "prospectus": "Prospectus ", "exchange_notice": "BSE notice "}.get(
            d.get("doc_type", ""), "")
        return f"{lab}p. {s['page']}" + (" · corrected" if fid in self.c.overrides else "")

    def fv(self, fid: str, unit: str | None = None) -> tuple[str, str | None]:
        v = self.c.val(fid)
        if v is None:
            return NOT_FOUND, None
        f = self.run["facts"].get(fid) or {}
        u = unit or f.get("unit") or ""
        n = _dec(v)
        if n is None:  # text; a printed date loses its weekday ("Wednesday, October 14, 2026" -> "October 14, 2026")
            return re.sub(r"^(Mon|Tues|Wednes|Thurs|Fri|Satur|Sun)day,\s*", "", str(v)), self.src(fid)
        if u == "INR":
            s = display(n, "INR")
        elif u == "%":
            s = f"{fmt_indian(n, 2).rstrip('0').rstrip('.')}%"
        elif u == "shares":
            s = fmt_indian(n, 0)
        elif u == "INR/share":
            s = f"₹{fmt_indian(n, 2).removesuffix('.00')}"
        elif u == "x":
            s = f"{n}x"
        else:
            s = f"{fmt_indian(n, 0) if n == n.to_integral() else n}{(' ' + u) if u and u not in ('count',) else ''}"
        return s, self.src(fid)

    def mv(self, mid: str) -> tuple[str, str | None]:
        x = self.c.m(mid)
        if not x or x.get("result") is None:
            return "Not calculable", None
        return x["display"].replace("−", "−"), "calc"

    def mnum(self, mid: str) -> Decimal | None:
        x = self.c.m(mid)
        return _dec(x.get("result")) if x else None

    @staticmethod
    def date(iso: str | None) -> str:
        import datetime as dt
        try:
            return dt.date.fromisoformat(str(iso)[:10]).strftime("%-d %b %Y")
        except ValueError:
            return str(iso or "")

    def per(self, p: str | None) -> str:
        if p and "M-" in p:
            months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
            n, d = p.split("M-", 1)
            return f"{n} months to {months[int(d[5:7]) - 1]} {d[:4]}"
        return p or ""

    # -- judgements by stated rule (config outputs.ic_note.rules); never a recommendation
    def risks(self) -> list[dict]:
        R, out = self.rules, []
        g = self.mnum(f"revenue_ops_growth@{self.fy}")
        stub_pat = _dec(self.c.val(f"pat@{self.stub}")) if self.stub else None
        if g is not None and g < 0:
            lvl = "high" if g <= Decimal(str(R.get("revenue_fall_high_pct", -10))) else "medium"
            parts = ["Revenue fell ", self.mv(f"revenue_ops_growth@{self.fy}"), f" in {self.fy}"]
            if stub_pat is not None and stub_pat < 0:
                parts += [f"; the {self.per(self.stub)} made a loss of ", self.fv(f"pat@{self.stub}")]
            out.append({"level": lvl, "parts": parts + ["."], "key": "cyclical"})
        cfo = _dec(self.c.val(f"cfo@{self.fy}"))
        rd = self.mnum(f"receivable_days@{self.fy}")
        if cfo is not None and cfo < 0:
            parts = [f"Operating cash flow was negative in {self.fy}: ", self.fv(f"cfo@{self.fy}")]
            if rd is not None:
                parts += ["; customers take ", self.mv(f"receivable_days@{self.fy}"), " to pay"]
            out.append({"level": "high", "parts": parts + ["."], "key": "cash"})
        elif rd is not None and rd > Decimal(str(R.get("receivable_days_high", 180))):
            out.append({"level": "medium", "parts": ["Customers take ", self.mv(f"receivable_days@{self.fy}"), " to pay."], "key": "cash"})
        t10 = _dec(self.c.val(f"cust_top10_pct@{self.fy}"))
        if t10 is not None:
            lvl = ("high" if t10 >= Decimal(str(R.get("top10_customers_high_pct", 75)))
                   else "medium" if t10 >= Decimal(str(R.get("top10_customers_medium_pct", 50))) else "low")
            if lvl != "low":
                out.append({"level": lvl, "parts": ["Top 10 customers give ", self.fv(f"cust_top10_pct@{self.fy}"),
                                                    f" of {self.fy} revenue."], "key": "customers"})
        pp = self.mnum("promoter_post_pct")
        if pp is not None and pp < Decimal(str(R.get("promoter_post_low_pct", 26))):
            out.append({"level": "medium", "parts": ["Promoters will own only ", self.mv("promoter_post_pct"),
                                                     " after the IPO."], "key": "promoters"})
        if str(self.c.val("company_receives_proceeds") or "").lower().startswith("no"):
            out.append({"level": "medium", "parts": ["The company raises no money: the IPO is an offer for sale only",
                                                     ("", self.src("company_receives_proceeds")), "."], "key": "ofs"})
        pe = self.mnum("pe_high")
        if pe is not None and pe > Decimal(str(R.get("pe_rich_x", 50))):
            out.append({"level": "medium", "parts": ["Priced at ", self.mv("pe_high"), " earnings at the upper band."], "key": "valuation"})
        if self.c.val("issuer_rating") is None:
            out.append({"level": "low", "parts": ["No credit rating found in the offer documents."], "key": "rating"})
        order = {"high": 0, "medium": 1, "low": 2}
        return sorted(out, key=lambda r: order[r["level"]])

    def strengths(self) -> list[list]:
        R, out = self.rules, []
        pats = [_dec(self.c.val(f"pat@{p}")) for p in self.fys]
        if self.fys and all(x is not None and x > 0 for x in pats):
            out.append([f"Profitable in each of the last {len(self.fys)} years: PAT ", self.fv(f"pat@{self.fy}"), f" in {self.fy}."])
        de = self.mnum(f"de_ratio@{self.fy}")
        if de is not None and de < Decimal(str(R.get("de_low_x", 0.5))):
            out.append(["Debt is low: debt to equity ", self.mv(f"de_ratio@{self.fy}"), "."])
        em = self.mnum(f"ebitda_margin@{self.fy}")
        if em is not None and em >= Decimal(str(R.get("ebitda_margin_high_pct", 20))):
            out.append(["High operating margin: EBITDA margin ", self.mv(f"ebitda_margin@{self.fy}"), f" in {self.fy}."])
        mf = self.mnum("anchor_mutual_fund_pct")
        if mf is not None and mf >= Decimal(str(R.get("anchor_mf_strong_pct", 40))):
            out.append(["Strong mutual-fund demand: ", self.mv("anchor_mutual_fund_pct"), " of the anchor book."])
        ob = self.mnum("order_book_cover")
        if ob is not None and ob >= Decimal(str(R.get("order_book_cover_x", 0.75))):
            out.append(["Order book covers ", self.mv("order_book_cover"), f" of {self.fy} revenue."])
        if (self.vi.get("indicator") or "").startswith(("In line", "Discount")):
            out.append(["Priced ", "in line with" if self.vi["indicator"].startswith("In line") else "below",
                        " listed peers: P/E ", self.mv("pe_high"), " vs median ", (f"{self.vi['peer_median']}x", "calc"), "."])
        return out

    def headline(self, risks: list[dict]) -> str:
        bits = []
        g = self.mnum(f"revenue_ops_growth@{self.fy}")
        if g is not None:
            gs = self.mv(f"revenue_ops_growth@{self.fy}")[0].lstrip("−-+")
            bits.append(f"Strong revenue growth (+{gs})" if g >= 15 else f"Revenue up {gs}" if g >= 0 else f"Revenue fell {gs} in {self.fy}")
        ind = (self.vi.get("indicator") or "").lower()
        if ind:
            bits.append({"in line with peers": "priced in line with peers", "premium to peers": "priced above peers",
                         "discount to peers": "priced below peers"}.get(ind, ind))
        hi = sum(r["level"] == "high" for r in risks)
        bits.append(f"{hi} risk{'s' if hi != 1 else ''} need{'s' if hi == 1 else ''} attention" if hi else "no high risks flagged")
        s = ", ".join(bits)
        return s[:1].upper() + s[1:] + "."

    # -- policy in plain words
    def policy_rows(self) -> list[dict]:
        return [{"label": POLICY_LABEL.get(t["rule_id"], _clip_words(t["rule"], 7)), "kind": STATUS.get(t["status"], "review"),
                 "t": t} for t in self.pol["tests"]]

    def block_lines(self) -> list[str]:
        out = []
        for r in self.pol.get("block_reasons") or []:
            m = re.search(r"(R\d_[A-Z_0-9]+|L\d_[A-Z_]+|RBI_[A-Z_0-9]+)", r)
            lab = POLICY_LABEL.get(m.group(1), m.group(1)) if m else ""
            if "placeholder" in r.lower():
                out.append("The bank's policy file is a placeholder until AU's extract arrives.")
            elif "uncertain" in r.lower() and lab:
                out.append(f"An input to '{lab}' needs confirming.")
            elif "DISCREPANCY" in r and lab:
                out.append(f"'{lab}': two RBI texts give different limits; compliance to confirm.")
            elif lab:
                out.append(f"'{lab}' needs a person's decision.")
        return list(dict.fromkeys(out))

    # =================================================================== pages
    def build(self, D: Doc) -> None:
        risks = self.risks()
        self.page1(D, risks)
        D.page_break()
        self.page2(D)
        D.page_break()
        self.page3(D)
        D.page_break()
        self.page4(D, risks)
        D.page_break()
        self.page5(D)

    def page1(self, D: Doc, risks: list[dict]) -> None:
        name = _name_case(self.c.val("company_name") or self.deal.get("issuer") or "The issuer")
        board = "SME IPO" if self.sme else "Mainboard IPO"
        p = D.para(after=0)
        D.run(p, "INVESTMENT COMMITTEE NOTE  ·  DECISION SNAPSHOT", size=7, bold=True, color=INDIGO_2)
        D.run(p, "   DRAFT for review", size=7, bold=True, color="A8352C")
        p = D.para(after=1)
        D.run(p, name, size=18, bold=True, color=INDIGO)
        sub = [f"Sector: {self.deal.get('industry_group') or 'not set'}", board]
        if str(self.c.val("company_receives_proceeds") or "").lower().startswith("no"):
            sub.append("Offer for sale only")
        bo, bc = (self.fv("bid_open_date")[0], self.fv("bid_close_date")[0]) if self.c.val("bid_open_date") else (None, None)
        p = D.para(after=4)
        D.run(p, "  ·  ".join(sub) + ("  ·  Bids " if bo else ""), size=8, color=MUTED)
        if bo:
            D.run(p, f"{bo} to {bc}", size=8, color=MUTED)
            D.tag(p, self.src("bid_open_date"))
        # headline
        t = D.table([18.0])
        c = t.rows[0].cells[0]
        D.shade(c, INDIGO_W)
        D.cell_borders(c, INDIGO_2, "left", sz=24)
        p = D.para(c, after=0)
        D.run(p, self.headline(risks), size=11.5, bold=True, color=INDIGO)
        p = D.para(c, after=0)
        D.run(p, "Built only from the calculated figures and the policy result below. It is not a recommendation.", size=6.5, color=MUTED)
        D.para(after=3)
        # number cards
        hi, lo = self.fv("price_band_high"), self.fv("price_band_low")
        cards = [("Issue size", self.mv("issue_size_high"), "at the upper band"),
                 ("Price band", (f"{lo[0]}–{hi[0].lstrip('₹')}" if hi[1] else NOT_FOUND, hi[1]), "per share"),
                 ("P/E (price to earnings)", self.mv("pe_high"),
                  f"peer median {self.vi['peer_median']}x" if self.vi.get("peer_median") else "at the upper band"),
                 (f"Revenue growth {self.fy}", self.mv(f"revenue_ops_growth@{self.fy}"), "year on year"),
                 (f"Profit margin {self.fy}", self.mv(f"pat_margin@{self.fy}"), "PAT (profit after tax) / revenue")]
        t = D.table([3.6] * 5)
        for i, (lab, (v, tg), sub_) in enumerate(cards):
            c = t.rows[0].cells[i]
            D.shade(c, CARD)
            D.cell_borders(c, LINE)
            D.run(D.para(c, after=0), lab.upper(), size=6, bold=True, color=MUTED)
            p = D.para(c, after=0)
            D.run(p, v, size=14 if len(v) < 12 else 12, bold=True, color=INDIGO)
            D.tag(p, tg)
            D.run(D.para(c, after=0), sub_, size=6.5, color=MUTED)
        D.para(after=2)
        # about / offer | key numbers
        t = D.table([10.6, 7.4])
        L, Rc = t.rows[0].cells
        bs = _sentences(self.c.val("business_summary") or "")
        bsrc = self.src("business_summary")
        D.h2(L, "About the company", before=2)
        about = [[("quote", _clip_words(bs[0], 22), bsrc)]] if bs else [[NOT_FOUND]]
        ind = _sentences(self.c.val("industry_summary") or "")
        if ind:
            about.append([("quote", _clip_words(ind[0].removeprefix("India "), 22), self.src("industry_summary"))])
        prom = self.c.val("promoters")
        if prom:
            about.append(["Promoters: ", (_name_case(prom), self.src("promoters"))])
        for a in about[:3]:
            D.line(L, a, size=8, bullet=True, after=1)
        D.h2(L, "What they offer")
        offer = [[("quote", _clip_words(s, 22), bsrc)] for s in bs[1:3]]
        if self.c.val("order_book") is not None:
            offer.append(["Order book ", self.fv("order_book"), ", ", self.mv("order_book_cover"), f" of {self.fy} revenue."])
        for a in offer[:3] or [[NOT_FOUND]]:
            D.line(L, a, size=8, bullet=True, after=1)
        D.h2(Rc, "Key numbers", before=2)
        kn = [(f"Revenue {self.fy}", self.fv(f"revenue_ops@{self.fy}")), (f"PAT {self.fy}", self.fv(f"pat@{self.fy}")),
              ("Revenue growth", self.mv(f"revenue_ops_growth@{self.fy}")), ("PAT growth", self.mv(f"pat_growth@{self.fy}")),
              ("ROE (return on equity)", self.mv(f"roe@{self.fy}")), ("Debt to equity", self.mv(f"de_ratio@{self.fy}")),
              ("P/E at upper band", self.mv("pe_high")),
              ("Peer median P/E", (f"{self.vi['peer_median']}x", "calc") if self.vi.get("peer_median") else (NOT_FOUND, None))]
        kt = D.table([3.6, 3.6], rows=len(kn), where=Rc)
        for i, (lab, (v, tg)) in enumerate(kn):
            a, b = kt.rows[i].cells
            D.cell_borders(a, LINE, "bottom")
            D.cell_borders(b, LINE, "bottom")
            D.run(D.para(a, after=0), lab, size=7.5, color=INK2)
            p = D.para(b, after=0, align="right")
            D.run(p, v, size=8, bold=True)
            D.tag(p, tg)
        gl = self.growth_line()
        if gl:
            D.means(Rc, gl + (" Debt is low." if (self.mnum(f"de_ratio@{self.fy}") or 9) < 0.5 else ""))
        # strengths | risks
        t = D.table([9.0, 9.0])
        L, Rc = t.rows[0].cells
        D.h2(L, "Top 3 strengths")
        for s in self.strengths()[:3] or [["No strength meets the stated rules; reviewer to add."]]:
            D.line(L, s, size=8, bullet=True, after=1)
        D.h2(Rc, "Top 3 risks")
        for r in risks[:3] or [{"level": "low", "parts": ["No risk meets the stated rules; reviewer to add."]}]:
            p = D.line(Rc, [], size=8, bullet=True, after=1)
            D.pill(p, r["level"], size=6.5)
            D.run(p, " ", size=8)
            for x in r["parts"]:
                if isinstance(x, tuple):
                    D.run(p, str(x[0]), size=8, bold=True)
                    D.tag(p, x[1])
                else:
                    D.run(p, x, size=8)
        # policy strip
        rows = self.policy_rows()
        cnt = collections.Counter(r["kind"] for r in rows)
        D.h2(None, f"Policy checks: {cnt['pass']} of {len(rows)} passed")
        t = D.table([18.0 / max(1, len(rows))] * len(rows))
        for i, r in enumerate(rows):
            c = t.rows[0].cells[i]
            D.shade(c, LIGHT[r["kind"]])
            D.cell_borders(c, CREAM, "left right", sz=12)
            D.run(D.para(c, after=0, align="center"), str(i + 1), size=7, bold=True, color="FFFFFF")
        p = D.para(after=1, before=2)
        need = [f"{i + 1} {r['label']}" for i, r in enumerate(rows) if r["kind"] in ("review", "cond")]
        fail = [f"{i + 1} {r['label']}" for i, r in enumerate(rows) if r["kind"] == "fail"]
        D.run(p, "Green pass  ·  amber needs your review  ·  red fail.  ", size=7, color=MUTED)
        if fail:
            D.run(p, "Fail: ", size=7.5, bold=True, color="A8352C")
            D.run(p, "; ".join(fail) + ".  ", size=7.5)
        if need:
            D.run(p, "Needs your review: ", size=7.5, bold=True, color="7E5209")
            D.run(p, "; ".join(need) + ".", size=7.5)
        D.tag(p, "limits: bank policy file and RBI rules")
        if self.pol.get("blocked"):
            p = D.para(after=1)
            D.run(p, "Overall: needs your review. ", size=7.5, bold=True, color="7E5209")
            D.run(p, " ".join(self.block_lines()[:2]), size=7.5)
            D.tag(p, "policy file")
        if any(t["synthetic_inputs"] for t in self.pol["tests"]) or self.run["proposal"].get("synthetic"):
            p = D.para(after=1)
            D.run(p, "Bank limits and the proposed amount are SYNTHETIC test values, not AU Bank data.", size=7.5, bold=True,
                  color="A8352C")
        # anchor line
        if self.c.m("anchor_amount"):
            D.line(None, ["Anchor investors: ", self.mv("anchor_amount"), " book; mutual funds ", self.mv("anchor_mutual_fund_pct"),
                          "; top 5 investors ", self.mv("anchor_top5_pct"), "."] + self.amc_line(), size=7.5, after=3)
        self.decision_box(D)
        p = D.para(after=0, before=2)
        D.run(p, "How to read the tags: ", size=6.5, bold=True, color=MUTED)
        D.run(p, "“p. 94” is the RHP (red herring prospectus) page a figure comes from. “calc” is calculated from those "
                 "figures; formulas are in the IPO Working. “summary” lines are written by the system from these figures and add "
                 "no new numbers. Risk and strength levels follow the stated rules in the system settings.", size=6.5, color=MUTED)

    def amc_line(self) -> list:
        ln = (self.aq.get("lines") or [None])[0]
        if not ln:
            return []
        txt = re.sub(r"\s*\([^()]*\)\.?$", "", ln["text"])
        txt = re.sub(r" by average AUM \([^)]*\)", "", txt).replace("domestic AMCs", "domestic asset managers (AMCs)")
        pg = (ln.get("citations") or [{}])[0].get("page")
        return [" ", ("quote", txt.rstrip(".") + ".", f"calc · Anchor letter p. {pg}" if pg else "calc")]

    def growth_line(self) -> str | None:
        g, pg = self.mnum(f"revenue_ops_growth@{self.fy}"), self.mnum(f"pat_growth@{self.fy}")
        if g is None or pg is None:
            return None
        m = ("profit grew faster than revenue, so margins improved" if pg > g else
             "profit fell faster than revenue, so margins narrowed" if pg < 0 else
             "profit grew more slowly than revenue, so margins narrowed")
        return f"Revenue {'fell' if g < 0 else 'grew'} in {self.fy} and {m}."

    def decision_box(self, D: Doc) -> None:
        t = D.table([18.0])
        c = t.rows[0].cells[0]
        D.shade(c, CARD)
        D.cell_borders(c, INDIGO, sz=10)
        p = D.para(c, after=2)
        D.run(p, "REVIEWER DECISION", size=7.5, bold=True, color=INDIGO)
        D.run(p, "   Human only: to be completed by the reviewer. The system does not recommend.", size=7, color=MUTED)
        p = D.para(c, after=3)
        for lab in ("Approve", "Reject", "Need more info"):
            D.run(p, "☐  ", size=10, color=INDIGO)
            D.run(p, f"{lab}        ", size=8.5, bold=True)
        sized = [a for a in self.c.actions if a.kind == "final_size"][-1:]
        amt = (f"₹{fmt_indian(Decimal(sized[0].after['amount_inr']), 0)} entered by {sized[0].user}" if sized else "")
        for lab, val in (("Amount and investor category", amt), ("Conditions", ""), ("Rationale", ""), ("", "")):
            p = D.para(c, after=2)
            D.run(p, (lab + ": ") if lab else " ", size=7.5, bold=True, color=INK2)
            D.run(p, val or "_" * (118 - len(lab)), size=7.5, color=LINE if not val else INK)
        p = D.para(c, after=0)
        D.run(p, "Name: ______________________   Signature: ______________________   Date: ____________", size=7.5, color=INK2)

    def page2(self, D: Doc) -> None:
        D.h1(PAGE_TITLES[1], "What the company does, who buys from it, and who runs it.")
        bs = _sentences(self.c.val("business_summary") or "")
        bsrc = self.src("business_summary")
        t = D.table([9.0, 9.0])
        L, Rc = t.rows[0].cells
        D.h2(L, "Business model", before=0)
        for s in bs[:2] or [NOT_FOUND]:
            D.line(L, [("quote", _clip_words(s, 30), bsrc)], size=8, bullet=True, after=1.5)
        D.h2(L, "Products and segments")
        for s in bs[2:4] or [NOT_FOUND]:
            D.line(L, [("quote", _clip_words(s, 30), bsrc)], size=8, bullet=True, after=1.5)
        D.h2(L, "Industry")
        ind = self.c.val("industry_summary")
        D.line(L, [("quote", _clip_words(str(ind).removeprefix("India "), 34), self.src("industry_summary"))] if ind else [NOT_FOUND],
               size=8, bullet=True)
        D.h2(Rc, "Revenue mix, customers and geography", before=0)
        rows = []
        for k, lab in (("export_pct", "Exports, share of revenue"), ("cust_top1_pct", "Largest customer"),
                       ("cust_top5_pct", "Top 5 customers"), ("cust_top10_pct", "Top 10 customers")):
            rows.append([f"{lab} ({self.fy})", self.fv(f"{k}@{self.fy}")])
        rows.append(["Order book", self.fv("order_book")])
        rows.append([f"Order book / {self.fy} revenue", self.mv("order_book_cover")])
        D.grid(["Item", "Value "], rows, [5.0, 3.8], size=7.5, where=Rc)
        D.h2(Rc, "Promoters and management")
        D.line(Rc, ["Promoters: ", (_name_case(self.c.val("promoters") or NOT_FOUND), self.src("promoters"))], size=8, bullet=True, after=1)
        D.line(Rc, ["Promoter group stake: ", self.fv("promoter_group_pre_pct"), " before, ", self.mv("promoter_post_pct"),
                    " after the IPO."], size=8, bullet=True, after=1)
        doc_id = ((self.run["facts"].get("business_summary") or {}).get("source") or {}).get("doc_id")
        mg = ((self.run.get("sections") or {}).get(doc_id) or {}).get("management")
        D.line(Rc, ["Board and key managers: see the RHP section 'Our Management'", ("", f"pp. {mg[0]}–{mg[1]}") if mg else ("", None), "."],
               size=8, bullet=True, after=1)
        D.line(Rc, ["Listing: ", (self.c.val("listing_exchanges") or NOT_FOUND, self.src("listing_exchanges"))], size=8, bullet=True)
        st = rhp_headings(self.run, self.var, "OUR STRENGTHS", "OUR STRATEGIES", 6)
        D.h2(None, "Strengths, as the company states them")
        if st:
            for h in st[:6]:
                D.line(None, [("quote", h["text"].rstrip("."), f"p. {h['page']}")], size=8, bullet=True, after=1)
        else:
            D.line(None, ["See the RHP section 'Our Strengths'; headings could not be read from the PDF."], size=8)
        lines = []
        t10, ex = _dec(self.c.val(f"cust_top10_pct@{self.fy}")), _dec(self.c.val(f"export_pct@{self.fy}"))
        if t10 is not None and t10 >= 50:
            lines.append("a few large customers drive most revenue, so losing one would hurt")
        if ex is not None:
            lines.append("most sales are in India" if ex < 50 else "most sales are abroad")
        pp = self.mnum("promoter_post_pct")
        if pp is not None and pp < 26:
            lines.append("promoters keep a small stake after the IPO")
        if lines:
            s = "; ".join(lines)
            D.means(None, s[:1].upper() + s[1:] + ".")

    def page3(self, D: Doc) -> None:
        D.h1(PAGE_TITLES[2], "Three years of results, then the price against listed peers.")
        per = self.fys + ([self.stub] if self.stub else [])
        hdr = ["₹ crore unless stated"] + [self.per(p).replace(" months to ", "M to ") + " " for p in per]
        rows = []

        at = ("AT-" + self.stub.split("M-", 1)[1]) if self.stub else None

        def frow(lab, key, bs=False):
            return [lab] + [self.fv(f"{key}@{at if (bs and p == self.stub) else p}") for p in per]

        def mrow(lab, key, stub=True):
            return [lab] + [self.mv(f"{key}@{p}") if (stub or p != self.stub) else ("Not comparable", None) for p in per]
        rows = [frow("Revenue from operations", "revenue_ops"), mrow("Revenue growth", "revenue_ops_growth", False),
                mrow("EBITDA (operating profit)", "ebitda"), mrow("EBITDA margin", "ebitda_margin"),
                frow("PAT (profit after tax)", "pat"), mrow("PAT margin", "pat_margin"),
                mrow("ROE (return on equity)", "roe", False), mrow("ROCE (return on capital)", "roce", False),
                mrow("Debt to equity", "de_ratio"), frow("Operating cash flow", "cfo"), frow("Net worth", "total_equity", bs=True)]
        for r in rows:  # figures read as ₹ cr already; drop the repeated unit inside the table
            for i in range(1, len(r)):
                v, tg = r[i]
                r[i] = (v.replace(" cr", "").replace("₹", ""), tg) if isinstance(v, str) else r[i]
        if per:
            D.grid(hdr, rows, [4.8] + [13.2 / len(per)] * len(per), size=7.5)
        else:
            D.line(None, ["Financial statements: " + NOT_FOUND + "."], size=8)
        rev = [_dec(self.c.val(f"revenue_ops@{p}")) for p in self.fys]
        pat = [_dec(self.c.val(f"pat@{p}")) for p in self.fys]
        img1 = chart_fin(self.fys, rev, pat, [self.fv(f"revenue_ops@{p}")[0].replace(" cr", "") for p in self.fys],
                         [self.fv(f"pat@{p}")[0].replace(" cr", "") for p in self.fys])
        peers = [(r["name"], Decimal(r["pe"]), f"{r['pe']}x", False) for r in self.vi.get("peers", [])]
        pe = self.mnum("pe_high")
        if pe is not None:
            peers.append((_short_company(_name_case(self.c.val("company_name") or "Issuer")) + " (upper band)", pe, self.mv("pe_high")[0], True))
        peers.sort(key=lambda r: -r[1])
        img2 = (chart_peers([(_short_company(n), v, lab, me) for n, v, lab, me in peers], _dec(self.vi.get("peer_median")))
                if len(peers) > 1 else None)
        if not any(x is not None for x in rev + pat):
            img1 = None
        from docx.shared import Cm
        t = D.table([9.0, 9.0])
        peer_pg = self.src(self.vi["peers"][0]["fact"]) if self.vi.get("peers") else None
        for i, (img, cap, none) in enumerate((
                (img1, f"Revenue and PAT from the RHP {self.src(f'revenue_ops@{self.fy}') or ''}", "Revenue and profit: not found in the RHP."),
                (img2, f"Peer P/E from the RHP {peer_pg or ''}; issuer at the upper band (calc)",
                 "Peer chart: the RHP names no listed peers with a P/E."))):
            c = t.rows[0].cells[i]
            if img is None:
                D.run(D.para(c, after=0), none, size=7.5, color=MUTED)
                continue
            D.para(c, after=0).add_run().add_picture(img, width=Cm(8.6))
            D.run(D.para(c, after=0), cap, size=6.5, color=TAG)
        s = self.growth_line()
        if s:
            stub_pat = _dec(self.c.val(f"pat@{self.stub}")) if self.stub else None
            if stub_pat is not None and stub_pat < 0:
                s += f" The {self.per(self.stub)} was a loss; it is not annualised."
            D.means(None, s)
        t = D.table([8.6, 0.8, 8.6])
        L, _, Rc = t.rows[0].cells
        D.h2(L, "Peer comparison (P/E)", before=2)
        prow = [[_short_company(r["name"]), (f"{r['pe']}x", self.src(r["fact"]))] for r in self.vi.get("peers", [])]
        prow += [["Peer median", (f"{self.vi['peer_median']}x", "calc")]] if self.vi.get("peer_median") else []
        prow += [["Peer average, as printed", self.fv("peer_pe_avg", "x")]]
        prow += [[_short_company(_name_case(self.c.val("company_name") or "Issuer")) + " at upper band", self.mv("pe_high")]]
        D.grid(["Company", "P/E "], prow, [5.3, 3.3], size=7.5, zebra=False, where=L)
        D.h2(Rc, "Valuation at the upper and lower band", before=2)
        hi, lo = self.fv("price_band_high"), self.fv("price_band_low")
        vrow = [["Price per share", hi, lo], ["Market cap (after IPO)", self.mv("mcap_high"), self.mv("mcap_low")],
                ["Issue size", self.mv("issue_size_high"), self.mv("issue_size_low")],
                ["P/E (price to earnings)", self.mv("pe_high"), self.mv("pe_low")],
                ["EV/EBITDA (value to operating profit)", self.mv("ev_ebitda_high"), self.mv("ev_ebitda_low")],
                ["P/B (price to book)", self.mv("pb_high"), self.mv("pb_low")], ["P/S (price to sales)", self.mv("ps_high"), self.mv("ps_low")]]
        D.grid(["Measure", "Upper band ", "Lower band "], vrow, [3.4, 2.6, 2.6], size=7.5, zebra=False, where=Rc)
        if self.vi.get("indicator"):
            prem = self.vi.get("premium_pct_upper")
            s = (f"{self.vi['indicator']}: the P/E at the upper band is {Decimal(prem).copy_abs()}% "
                 f"{'below' if Decimal(prem) < 0 else 'above'} the peer median." if prem else self.vi["indicator"] + ".")
            cav = [c for c in self.vi.get("caveats", []) if "PAT fell" in c]
            if cav:
                s += " Profit fell last year, so the P/E rests on a lower base."
            D.means(None, s)

    def page4(self, D: Doc, risks: list[dict]) -> None:
        D.h1(PAGE_TITLES[3], "The RHP's main risk factors with their level, then what the money is for and the growth plan.")
        rf = [k for k in sorted(self.run["facts"]) if re.fullmatch(r"risk_\d+", k) and self.c.val(k)][:8]
        link = {"customers": r"customers have contributed significantly|limited number of customers|customer concentration|top (five|ten|5|10) customers",
                "cyclical": r"cyclical|budget cycles", "cash": r"working capital|receivables|negative cash flow",
                "promoters": r"promoters? (will )?(hold|retain|control)", "valuation": r"offer price .*(not|may not) be indicative|valuation",
                "rating": r"credit rating", "ofs": r"offer for sale"}
        lv = {r["key"]: r["level"] for r in risks}
        rows = []
        for k in rf:
            txt = str(self.c.val(k))
            level = next((lv[key] for key, pat in link.items() if key in lv and re.search(pat, txt, re.I)), None)
            if level is None and re.search(r"export", txt, re.I):
                ex = _dec(self.c.val(f"export_pct@{self.fy}"))
                level = "low" if ex is not None and ex < 10 else None
            m = re.match(r"(?i)(while|although|though)\s+(.+?),\s+((?:some|our|we|there|the|it|this|such|any)\b.+)", txt)
            risk, mit = (m.group(3), m.group(1).capitalize() + " " + m.group(2)) if m else (txt, None)
            rows.append([[("quote", _clip_words(risk[:1].upper() + risk[1:], 26), None)], ("pill", level or "rate"),
                         [("quote", _clip_words(mit, 24), None)] if mit else "Not stated", ("", self.src(k))])
        D.h2(None, "Risk factors from the RHP", before=0)
        if rows:
            D.grid(["Risk", "Level", "Mitigant the RHP states", "Page "], rows, [9.6, 1.9, 5.0, 1.5], size=7.2)
        else:
            D.line(None, [NOT_FOUND], size=8)
        D.h2(None, "What the numbers show")
        for r in risks[:6]:
            p = D.line(None, [], size=8, bullet=True, after=1)
            D.pill(p, r["level"], size=6.5)
            D.run(p, " ", size=8)
            for x in r["parts"]:
                if isinstance(x, tuple):
                    D.run(p, str(x[0]), size=8, bold=True)
                    D.tag(p, x[1])
                else:
                    D.run(p, x, size=8)
        t = D.table([9.0, 9.0])
        L, Rc = t.rows[0].cells
        D.h2(L, "Objects of the issue (use of money)")
        obj = self.c.val("objects_of_offer")
        D.line(L, [("quote", _clip_words(obj, 40), self.src("objects_of_offer"))] if obj else [NOT_FOUND], size=8, bullet=True, after=1)
        if str(self.c.val("company_receives_proceeds") or "").lower().startswith("no"):
            D.line(L, ["The company receives none of the money", ("", self.src("company_receives_proceeds")),
                       "; it goes to the selling shareholders."], size=8, bullet=True, after=1)
        D.line(L, ["Offer for sale share of the issue: ", self.mv("ofs_pct"), "."], size=8, bullet=True)
        D.h2(Rc, "Growth strategy, as the RHP states it")
        strat = rhp_headings(self.run, self.var, "OUR STRATEGIES", "DESCRIPTION OF OUR BUSINESS", 5)
        for h in strat[:5]:
            D.line(Rc, [("quote", h["text"].rstrip("."), f"p. {h['page']}")], size=8, bullet=True, after=1)
        if not strat:
            D.line(Rc, ["See the RHP section 'Our Strategies'."], size=8)
        hi = sum(r["level"] == "high" for r in risks)
        D.means(None, f"{hi} risk{'s are' if hi != 1 else ' is'} rated high by the stated rules. "
                      + ("The IPO pays existing shareholders and does not fund the growth plan."
                         if str(self.c.val("company_receives_proceeds") or "").lower().startswith("no") else
                         "Part of the money funds the company."))

    def page5(self, D: Doc) -> None:
        D.h1(PAGE_TITLES[4], "How the issue is built, who anchored it, and where the bank's checks stand.")
        t = D.table([8.6, 0.8, 8.6])
        L, _, Rc = t.rows[0].cells
        D.h2(L, "Issue structure", before=0)
        rows = [["Price band", (f"{self.fv('price_band_low')[0]} to {self.fv('price_band_high')[0]}", self.src("price_band_high"))],
                ["Offer for sale (shares)", self.fv("ofs_shares")], ["Fresh issue (shares)", self.fv("fresh_issue_shares")],
                ["Bid lot (shares)", self.fv("lot_size")], ["Minimum bid at the upper band", self.mv("lot_value_high")],
                ["Split: institutions (QIB) / non-institutional / retail",
                 (" / ".join(self.fv(k)[0] for k in ("qib_portion_pct", "nii_portion_pct", "rii_portion_pct")), self.src("qib_portion_pct"))],
                ["Employee reservation (shares)", self.fv("employee_reservation_shares")],
                ["Anchor bidding", self.fv("anchor_bid_date")], ["Bids close", self.fv("bid_close_date")],
                ["Listing (indicative)", self.fv("listing_date_indicative")], ["Public float after the IPO", self.mv("free_float_post_pct")]]
        if self.sme:
            rows += [["Market maker reservation (shares)", self.fv("market_maker_shares")]]
        D.grid(["Item", "Value "], rows, [4.4, 4.2], size=7.2, where=L)
        if str(self.c.val("company_receives_proceeds") or "").lower().startswith("no"):
            D.means(L, "All shares on offer come from existing holders.")
        D.h2(Rc, "Anchor investors and lock-ins", before=0)
        arow = [["Anchor book", self.mv("anchor_amount")], ["Share of the QIB portion", self.mv("anchor_pct_qib")],
                ["Anchor price", self.fv("anchor_price")], ["Mutual funds", self.mv("anchor_mutual_fund_pct")],
                ["Insurers", self.mv("anchor_insurer_pct")], ["Top 5 investors", self.mv("anchor_top5_pct")]]
        for k, lab in (("anchor_lockin_a_days", "Lock-in, tranche 1"), ("anchor_lockin_b_days", "Lock-in, tranche 2")):
            v = self.fv(k)
            arow.append([lab, (f"{v[0]} days".replace(" days days", " days"), v[1]) if v[1] else v])
        D.grid(["Item", "Value "], arow, [4.4, 4.2], size=7.2, where=Rc)
        if self.aq.get("lines"):
            D.line(Rc, self.amc_line()[1:], size=7.2, after=1, color=INK2)
        la, lb = _dec(self.c.val("anchor_lockin_a_days")), _dec(self.c.val("anchor_lockin_b_days"))
        mf = self.mnum("anchor_mutual_fund_pct")
        bits = (["domestic mutual funds lead the anchor book"] if mf is not None and mf >= 40 else []) + (
            ["half the anchor shares can be sold after the shorter lock-in, the rest after the longer one"] if la and lb else [])
        if bits:
            t_ = "; ".join(bits)
            D.means(Rc, t_[:1].upper() + t_[1:] + ".")
        D.h2(None, "Bank policy and RBI checks")
        prow = []
        for i, r in enumerate(self.policy_rows(), 1):
            tt = r["t"]
            prow.append([f"{i}", r["label"] + (" (SYNTHETIC limit)" if tt["synthetic_inputs"] else ""),
                         (_clip_words(str(tt["threshold"]), 7), "RBI rule" if tt.get("regime") == "rbi" else "policy file"), ((_clip_words(str(tt["actual"]), 8), "calc") if str(tt["actual"]) != "not available" else (NOT_FOUND, None)),
                         ("pill", r["kind"])])
        D.grid(["#", "Check", "Limit", "Actual", "Result"], prow, [0.6, 7.0, 3.3, 4.8, 2.3], size=6.8)
        k = collections.Counter(r["kind"] for r in self.policy_rows())
        D.means(None, f"{k['pass']} checks pass and {k['review'] + k['cond']} need your review before a decision"
                      + (f"; {k['fail']} fail." if k["fail"] else ". No check fails."), after=1)
        t = D.table([8.6, 0.8, 8.6])
        L, _, Rc = t.rows[0].cells
        D.h2(L, "Open items for the reviewer")
        ex = [e for e in self.run["exceptions"] if e.get("status") == "open"]
        D.line(L, [f"{len(ex)} open items, by kind:"], size=7.5, after=1)
        grp: dict[str, list[str]] = {}
        for e in ex:
            f = self.run["facts"].get(e["subject"]) or {}
            mt = self.c.m(e["subject"]) or {}
            lab = f.get("field_name") or mt.get("metric") or ("Policy file" if e["type"] == "policy_uncertain"
                                                              else e["subject"].replace("_", " "))
            lab = re.sub(r"\d+M-\d{4}-\d{2}-\d{2}", lambda m_: self.per(m_.group(0)), lab)
            grp.setdefault(EXC_PLAIN.get(e["type"], "needs a reviewer's check"), []).append(re.sub(r"\s*\(.*?\)", "", lab))
        for k_, labs in list(grp.items())[:3]:
            D.line(L, [f"{k_[:1].upper() + k_[1:]}: ", ", ".join(labs[:4]) + (" and others" if len(labs) > 4 else "") + "."],
                   size=7.2, bullet=True, after=0.5)
        D.h2(Rc, "Version and audit")
        st = self.c.stamp or {}
        ap = st.get("approval")
        docs = [d for d in self.run["documents"] if d.get("use") != "integrity_check"]
        for s in (f"Version {st.get('version', 1)}, " + (f"approved by {ap['by']}." if ap else "not yet approved."),
                  f"Prepared from {len(docs)} documents, as of {self.date(self.deal.get('as_of'))}.",
                  f"Policy file: {'placeholder until AU sends its extract' if 'placeholder' in str(self.pol.get('version')) else self.pol.get('version')}.",
                  "Every change is logged with who, when and why in the audit trail file."):
            D.line(Rc, [s], size=7.2, bullet=True, after=0.5)
        D.h2(None, "Sign-off (maker and checker must be different people)")
        acts = self.c.actions
        maker = next((a for a in reversed(acts) if a.kind in ("correct", "accept", "mark_na")), None)
        checker = next((a for a in reversed(acts) if a.kind in ("section_status", "resolve_conflict")), None)
        rows = [["Prepared by (analyst)", maker.user if maker else "", maker.timestamp[:10] if maker else "", ""],
                ["Checked by (reviewer)", checker.user if checker else "", checker.timestamp[:10] if checker else "", ""],
                ["Approved by (committee)", ap["by"] if ap else "", ap["at"][:10] if ap else "", ""]]
        D.grid(["Role", "Name", "Date", "Signature"], rows, [4.6, 4.6, 3.2, 5.6], size=7.5, zebra=False)


# ===================================================================== checks and entry point
def doc_text(docx_path: pathlib.Path) -> str:
    from docx import Document
    d = Document(str(docx_path))
    out = [p.text for p in d.paragraphs]
    for t in d.tables:
        for row in t.rows:
            for c in row.cells:
                out.append(c.text)
    out += [p.text for s in d.sections for p in s.footer.paragraphs]
    return "\n".join(out)


def check_words(text: str, quotes: list[str]) -> list[str]:
    for q in sorted(set(quotes), key=len, reverse=True):
        text = text.replace(q, " ")
    hits = []
    for pat in BANNED:
        exact = pat in CASE_EXACT
        for m in re.finditer(pat, text, 0 if exact else re.I):
            hits.append(text[max(0, m.start() - 30):m.end() + 30].replace("\n", " "))
    return hits


def build_ic_brief(ctx, out: pathlib.Path, template: pathlib.Path | None, rules: dict, var: pathlib.Path) -> None:
    from tathya.ownership import stamp_docx
    D = Doc(template)
    Brief(ctx, rules, var).build(D)
    D.footer(f"TATHYA · {ctx.stamp_text()} · Draft for the Investment Committee, not investment advice")
    D.embed_fonts()
    stamp_docx(D.d, f"IC note draft – {ctx.run['run_id']}")
    out.parent.mkdir(parents=True, exist_ok=True)
    D.d.save(str(out))
    hits = check_words(doc_text(out), D.quotes)
    if hits:
        raise WordsError(f"IC note uses words a finance reader should not see: {hits[:5]}")


def ic_brief_pages(pdf: pathlib.Path, budget: int) -> dict:
    """Page count and where each page title landed; raises PageBudgetError past the budget or on a shifted page."""
    import pymupdf
    with pymupdf.open(str(pdf)) as d:
        texts = [p.get_text() for p in d]
    where = {t: next((i + 1 for i, x in enumerate(texts) if t.upper() in x.upper()), None) for t in PAGE_TITLES}
    res = {"ic_note_pages_total": len(texts), "ic_note_pages_body": len(texts), "ic_note_page_budget": budget,
           "ic_note_within_budget": len(texts) <= budget, "ic_note_page_titles": where}
    shifted = [t for i, t in enumerate(PAGE_TITLES, 1) if where[t] != i]
    if len(texts) > budget or shifted:
        raise PageBudgetError(f"IC note: {len(texts)} pages (budget {budget}); titles off their page: {shifted}")
    return res
