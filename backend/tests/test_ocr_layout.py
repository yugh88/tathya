# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""OCR v2 helpers on hand-made word boxes (SYNTHETIC; no Tesseract needed)."""
import numpy as np
import pytest
from PIL import Image, ImageDraw

from tathya.ingest import ocr as O


def W(text, x0, y0, w=None, h=30):
    return O.OWord(text, x0, y0, x0 + (w or 14 * len(text)), y0 + h, 0.95)


def row(y, label, vals, label_x=100, cols=(900, 1200, 1500)):
    out, x = [], label_x
    for t in label.split():
        out.append(W(t, x, y))
        x += 14 * len(t) + 12
    for t, right in zip(vals, cols, strict=False):
        out.append(W(t, right - 14 * len(t), y))
    return out


def test_wrapped_label_below_figures_is_joined():
    ws = row(100, "Revenue from", ["2,333.48", "9,681.22", "7,163.48"]) + row(135, "operations", []) \
        + row(180, "Other income", ["27.19", "69.48", "88.67"]) + row(230, "Finance costs", ["24.85", "76.70", "59.45"]) \
        + row(280, "Total income", ["1.00", "2.00", "3.00"])
    text = O.table_text(ws)
    assert "Revenue from operations 2,333.48 9,681.22 7,163.48" in text.splitlines()
    assert "Other income 27.19 69.48 88.67" in text.splitlines()


def test_wrapped_label_above_figures_is_joined():
    ws = row(100, "Total expenses", ["1.00", "2.00", "3.00"]) + row(150, "V. Profit before exceptional", []) \
        + row(185, "items and tax", ["1,892.68", "1,264.20", "602.81"]) + row(235, "Tax expense:", []) \
        + row(285, "Current tax", ["492.44", "324.24", "157.03"]) + row(335, "Deferred tax", ["(9.79)", "(1.53)", "(16.48)"])
    lines = O.table_text(ws).splitlines()
    assert "V. Profit before exceptional items and tax 1,892.68 1,264.20 602.81" in lines
    assert "Tax expense:" in lines and "Current tax 492.44 324.24 157.03" in lines  # a heading ending ':' stays apart


def test_wrapped_column_header_read_per_column():
    head = [W("Particulars", 100, 20), W("For", 820, 20), W("the", 870, 20), W("year", 1120, 20), W("ended", 1180, 20),
            W("March", 820, 55), W("31,", 900, 55), W("2026", 950, 55), W("March", 1120, 55), W("31,", 1200, 55),
            W("2025", 1250, 55)]
    c = (1006, 1306)
    ws = head + row(110, "Revenue", ["10.00", "20.00"], cols=c) + row(160, "Other", ["1.00", "2.00"], cols=c) \
        + row(210, "Total", ["11.00", "22.00"], cols=c) + row(260, "Tax", ["3.00", "4.00"], cols=c)
    first = O.table_text(ws).splitlines()[0]
    assert first == "Particulars For the March 31, 2026 year ended March 31, 2025"


def test_years_and_days_are_not_figures():
    assert not O._is_num("2026") and not O._is_num("31,")
    assert O._is_num("2,333.48") and O._is_num("(1,140.74)") and O._is_num("24.88%")


def test_table_detection_needs_figure_rows():
    prose = row(100, "The Company was incorporated as a private limited company", [])
    assert not O.is_table(O.rows(prose))
    ws = sum((row(100 + 50 * k, f"Item {k}", ["1.00", "2.00", "3.00"]) for k in range(4)), [])
    assert O.is_table(O.rows(ws))


def test_otsu_and_deskew_on_a_synthetic_image():
    a = np.full((400, 600), 255, np.uint8)
    img = Image.fromarray(a)
    d = ImageDraw.Draw(img)
    for y in range(40, 380, 30):
        d.rectangle([40, y, 560, y + 8], fill=0)  # text-like bars
    t = O.otsu(np.asarray(img))
    assert 0 <= t < 255 and (np.asarray(img) <= t).mean() < 0.5  # the dark class is the ink
    assert abs(O.skew_angle(img)) < 0.3
    tilted = img.rotate(-2.0, fillcolor=255)
    assert O.skew_angle(tilted) == pytest.approx(2.0, abs=0.5)


def test_profile_selection(monkeypatch):
    monkeypatch.delenv("TATHYA_OCR_PROFILE", raising=False)
    assert O.settings({"ocr": {}})["name"] == "v1"
    s = O.settings({"ocr": {"profile": "v2", "dpi": 350}})
    assert s["name"] == "v2" and s["dpi"] == 350 and s["deskew"]
    monkeypatch.setenv("TATHYA_OCR_PROFILE", "v1")
    assert O.settings({"ocr": {"profile": "v2"}})["name"] == "v1"
    monkeypatch.delenv("TATHYA_OCR_PROFILE")
    with pytest.raises(ValueError):
        O.settings({"ocr": {"profile": "v9"}})


def _doc(route: str, text: str):
    from tathya.extract.common import Doc
    from tathya.ingest.parse import Page
    from tathya.models import Confidentiality, DocumentRecord
    rec = DocumentRecord(doc_id="d", filename="x.pdf", doc_type="rhp", source_owner="t",
                         confidentiality=Confidentiality.PUBLIC, sha256="0" * 64)
    return Doc(rec, [Page(number=1, text=text, route=route, ocr_confidence=0.93 if route == "ocr" else None)], "/x.pdf")


def test_ocr_rows_read_on_one_line_with_exact_column_count():
    from tathya.extract.common import table_row
    from tathya.ingest.parse import Page
    t = ("Particulars Notes March 31, 2026 March 31, 2025 March 31, 2024\n"
         "Inventories 14 9,770.90 8,559.67 7,561.50\nOther income 27.19 69.48\n")
    pg = Page(number=1, text=t, route="ocr")
    nums, snip, _ = table_row(pg, r"Inventories", 3, note_col=True)
    assert [n.raw for n in nums] == ["9,770.90", "8,559.67", "7,561.50"] and "9,770.90" in snip
    # a header that does not name its Notes column: the bare "14" before three two-decimal figures is still a note
    nums2, _, _ = table_row(pg, r"Inventories", 3, note_col=False)
    assert [n.raw for n in nums2] == ["9,770.90", "8,559.67", "7,561.50"]
    amb = Page(number=1, text="Particulars March 31, 2026 March 31, 2025 March 31, 2024\n"
                              "Inventories 1,014.20 9,770.90 8,559.67 7,561.50\n", route="ocr")
    assert table_row(amb, r"Inventories", 3) is None  # 4 real figures for 3 periods: not guessed
    assert table_row(pg, r"Other income", 3) is None  # a column lost: not read
    dig = Page(number=1, text=t, route="digital")  # digital pages keep the old reader (one figure per line)
    assert table_row(dig, r"Other income", 3) is None


def test_a_fact_cited_from_an_ocr_page_is_never_auto_verified():
    from tathya.extract.common import rec
    from tathya.models import SourceRef, ValidationStatus
    from tathya.validate.verify import verify_citation
    text = "BOOK RUNNING LEAD MANAGERS\nILFL Capital Services Limited\n"  # the scan says IIFL; OCR read ILFL
    for route, want in (("digital", ValidationStatus.VERIFIED), ("ocr", ValidationStatus.NEEDS_REVIEW)):
        r = rec("brlms", "BRLMs", "issue", "ILFL Capital Services Limited", raw="ILFL Capital Services Limited",
                source=SourceRef(doc_id="d", file="x.pdf", page=1, snippet="ILFL Capital Services Limited"))
        out = verify_citation(r, _doc(route, text))
        assert out.validation_status == want, route
    assert "read by OCR (confidence 0.93)" in out.note


def test_unnamed_notes_column_does_not_shift_periods():
    """SME statements may print a Notes column the header does not name: each figure must stay in its own period."""
    from tathya.extract.common import table_row
    from tathya.ingest.parse import Page
    t = ("Particulars March 31, 2026 March 31, 2025 March 31, 2024\nRevenue from operations\n23\n5,115.78\n3,297.48\n"
         "2,827.25\nOther income\n24\n3.21\n2.26\n0.47\n")
    pg = Page(number=1, text=t, route="digital")
    nums, _, _ = table_row(pg, r"Revenue from operations", 3)
    assert [n.raw for n in nums] == ["5,115.78", "3,297.48", "2,827.25"]
    nums, _, _ = table_row(pg, r"Other income", 3)
    assert [n.raw for n in nums] == ["3.21", "2.26", "0.47"]
    eps = Page(number=1, text="Particulars 2026 2025\nBasic EPS\n4.50\n10.20\n6.96\n", route="digital")
    assert [n.raw for n in table_row(eps, r"Basic EPS", 2)[0]] == ["4.50", "10.20"]  # two-decimal first figure: not a note


def test_issue_structure_allocation_row_must_sum_to_100():
    from tathya.extract.deterministic import _allocation_row

    class D:
        def __init__(self, texts):
            from tathya.ingest.parse import Page
            self.pages = [Page(number=i + 1, text=x, route="digital") for i, x in enumerate(texts)]

        def page(self, n):
            return self.pages[n - 1]

        def cite(self, n, snip, section=None, bbox_needle=None):
            from tathya.models import SourceRef
            return SourceRef(doc_id="d", file="x.pdf", page=n, snippet=snip, section=section)

    row = ("Percentage of Issue size available for allocation 5.04% of the issue size Not more than 1.06% of the Net "
           "Issue being available for allocation to QIB Bidders. However, up to 5% of the Net QIB Portion may be "
           "available. Not less than 25.09% of the Net Issue or the Issue less allocation to QIB Bidders and "
           "Individual Investors Not less than 73.85% than of the Net Issue")
    got = _allocation_row(D([""] * 40 + [row]))
    assert [(r.field_id, str(r.value)) for r in got] == [("qib_portion_pct", "1.06"), ("nii_portion_pct", "25.09"),
                                                         ("rii_portion_pct", "73.85")]
    assert _allocation_row(D([""] * 40 + [row.replace("73.85", "70.00")])) == []  # does not add up: not read
    alt = row.replace("available for allocation 5.04%", "available for allotment/ allocation 5.04%")
    assert [str(r.value) for r in _allocation_row(D([""] * 40 + [alt]))] == ["1.06", "25.09", "73.85"]
