# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""Statement location on weak RHPs: header styles taken from real RHP pages (dev)."""
from tathya.extract import deterministic as D
from tathya.extract.common import has_note_column, statement_periods, table_row
from tathya.ingest.parse import Page


def test_numeric_dates_under_period_phrase():  # Matangi p74, consolidated/standalone sub-headers
    t = ("Particulars For the year ended on Consolidated Standalone 30-06-2026 31-03-2026 31-03-2025 31-03-2024 "
         "Income Revenue from Operations 4,773.88")
    assert statement_periods(t) == ["3M-2026-06-30", "FY2026", "FY2025", "FY2024"]


def test_bare_dates_and_fy_labels():  # ICEL p86 / p87: no "As at", no "year ended"
    assert statement_periods("Particulars Notes March 31, 2026 March 31, 2025 March 31, 2024 EQUITY") == \
        ["FY2026", "FY2025", "FY2024"]
    assert statement_periods("Particulars Notes FY 25-26 FY 24-25 FY 23-24 I. Revenue from operations 19") == \
        ["FY2026", "FY2025", "FY2024"]


def test_split_year_header_unchanged():  # Shyamdhani p73: "March 31," then the years on their own lines
    t = "Particulars For the period ended on September 30, 2025 For the fiscal year ended on March 31,\n2025\n2024\n2023"
    assert statement_periods(t) == ["6M-2025-09-30", "FY2025", "FY2024", "FY2023"]


def test_sme_and_plural_headings():
    import re
    pl, bs = (re.compile(D.GENERIC_HEADING[k], re.I) for k in ("pl", "bs"))
    assert D._is_heading("ANNEXURE 2: RESTATED FINANCIAL STATEMENT OF PROFIT AND LOSS", pl)
    assert D._is_heading("RESTATED CONSOLIDATED STATEMENTS OF ASSETS AND LIABILITIES", bs)
    assert D._is_heading("CONSOLIDATED FINANCIAL STATEMENT OF ASSETS AND LIABILITIES AS RESTATED", bs)
    assert not D._is_heading("RESTATED CONSOLIDATED STATEMENT OF CASH FLOWS", bs)
    assert not D._is_heading("Statement of profit and loss for the year", pl)  # body text, not a heading


def test_mid_page_heading_slice_stops_at_next_statement():  # ICEL p87: BS tail, then the P&L
    pg = Page(1, "\n".join(["TOTAL", "19,344.45", "CONSOLIDATED FINANCIAL STATEMENT OF PROFIT & LOSS AS RESTATED",
                            "(Amount in Lakhs)", "Particulars", "Notes", "FY 25-26", "FY 24-25", "I. Revenue from operations",
                            "19", "14,304.15", "12,188.59", "INCOME", "RESTATED STATEMENT OF CASH FLOWS", "Revenue x",
                            "1.00", "2.00"]), "digital")
    sl = D._slice(pg, 2)
    assert sl.lines[0].startswith("CONSOLIDATED") and "INCOME" in sl.lines  # a bare sub-heading does not stop it
    assert "RESTATED STATEMENT OF CASH FLOWS" not in sl.lines
    assert has_note_column(sl.text)
    nums, _, _ = table_row(sl, r"Revenue from operations", 2, note_col=True)
    assert [str(n.value) for n in nums] == ["14304.15", "12188.59"]  # the note "19" is not FY2026's figure
    # without the header's "Notes" the bare "19" before two-decimal figures is still recognised as a note reference
    # (before this rule it became FY2026's figure and every period took its neighbour's value)
    assert [str(n.value) for n in table_row(sl, r"Revenue from operations", 2)[0]] == ["14304.15", "12188.59"]


def test_total_equity_is_not_the_balance_sheet_total():
    import re
    rx = re.compile(next(s[2] for s in D.BS_ROWS if s[0] == "total_equity"), re.I)
    assert rx.search("Total Equity") and rx.search("Total Shareholder's Fund")
    assert not rx.search("Total Equity and Liabilities") and not rx.search("Total Equity & Liability")


def test_model_locator_gets_a_page_number(monkeypatch):
    """The model path asks for the generic statement page too; it must receive a page number, not (page, line)."""
    from tathya.extract import llm
    monkeypatch.setattr(D, "_generic_statement_page", lambda doc, kind: (73, 9))
    assert llm._locate(object(), "bs") == [73]


def test_pat_is_the_final_line_not_the_pre_associate_subtotal():  # A J Packaging p61 (consolidated years)
    import re
    rxs = [re.compile(s[2], re.I) for s in D.PL_ROWS if s[0] == "pat"]
    assert not any(r.search("IX Profit after Tax and before share of Profit from Associate") for r in rxs)
    assert any(r.search("Net Profit after taxes") for r in rxs)  # "XI" is its own text line


def test_sme_annexure_heading_in_title_case_and_with_slash():
    import re
    bs, pl = (re.compile(D.GENERIC_HEADING[k], re.I) for k in ("bs", "pl"))
    assert D._is_heading("Annexure I - Restated Statement of Assets and Liabilities", bs)  # Shreyas p71
    assert D._is_heading("ANNEXURE - II: RESTATED STANDALONE/CONSOLIDATED STATEMENT OF PROFIT & LOSS", pl)  # AJ p61
    assert not D._is_heading("Annexure I - Restated Statement of Cash Flows", bs)
