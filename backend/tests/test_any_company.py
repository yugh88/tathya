# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""Workstream 2.1/2.2: SME clean-up (Indian GAAP labels, Unicode hyphens, wrapped headings, "Page N of M" folios,
unlabelled Shareholders' funds subtotal, public-company CIN) and the board-driven template."""
from __future__ import annotations

import pathlib
from decimal import Decimal
from types import SimpleNamespace

import pytest
import yaml

from tathya.extract.common import Doc, statement_periods
from tathya.extract.deterministic import _gaap_rows, financials, issue_and_capital
from tathya.ingest.parse import Page, _folio, normalise
from tathya.models import DocumentRecord

ROOT = pathlib.Path(__file__).resolve().parents[2]


def _doc(pages: list[str], sections: dict | None = None) -> Doc:
    d = Doc(DocumentRecord.model_construct(doc_id="T", filename="t.pdf", doc_type="rhp", sha256="0" * 64),
            [Page(i + 1, t, "digital") for i, t in enumerate(pages + [""] * 200)], "t.pdf")
    if sections is not None:
        d._sections = SimpleNamespace(pages=lambda k: sections.get(k, []), ranges={})
    return d


GAAP_BS = """SUMMARY OF FINANCIAL INFORMATION
ANNEXURE - I: RESTATED STANDALONE STATEMENT OF ASSETS &
LIABILITIES
(Amount in Lakhs)
Particulars
As at
March 31, 2026
March 31, 2025
EQUITY AND LIABILITIES
Shareholders' funds
Share capital
1,342.20
385.00
Reserves and surplus
5,019.61
2,710.63
6,361.81
3,095.63
Non-current liabilities
Long‐term borrowings
230.73
300.70
Short-term borrowings
7,311.72
4,480.43
TOTAL
19,344.45
14,389.14
ASSETS
Inventories
9,770.90
7,561.50
Trade receivables
3,545.58
3,575.10
Cash and cash equivalents
39.94
22.38
"""


def test_gaap_map_is_tried_after_ind_as_labels():
    cfg = yaml.safe_load((ROOT / "config" / "gaap_map.yaml").read_text())
    assert cfg["version"] and {e["field"] for e in cfg["bs"]} >= {"lt_borrowings", "total_assets", "total_equity"}
    assert all(len(r) == 5 for r in _gaap_rows("bs") + _gaap_rows("pl"))


def test_indian_gaap_balance_sheet_reads_with_checked_subtotal():
    out = {r.field_id: r for r in financials(_doc([GAAP_BS], {"summary_financials": [1]}))}
    assert out["lt_borrowings@FY2026"].value == 23073000  # "Long‐term" with a Unicode hyphen, ₹ lakh → ₹
    assert out["total_assets@FY2026"].value == 1934445000  # bare TOTAL
    eq = out["total_equity@FY2026"]
    assert eq.value == 636181000 and "checked in code" in eq.note and "6,361.81" in eq.source.snippet
    assert out["total_equity@FY2025"].value == 309563000


def test_subtotal_not_read_when_it_does_not_add_up():
    bad = GAAP_BS.replace("6,361.81", "6,361.80")
    out = {r.field_id for r in financials(_doc([bad], {"summary_financials": [1]}))}
    assert not any(f.startswith("total_equity@") for f in out)


def test_cleanup_helpers():
    assert normalise("Long‐Term Borrowings") == "Long-Term Borrowings"
    assert _folio("Page 83 of 480\nSUMMARY") == "83" and _folio("12\nText") == "12" and _folio("Text only") is None
    assert statement_periods("Particulars As At 30/06/2026 (Standalone) As At 31/03/2026 (Standalone)") == \
        ["AT-2026-06-30", "AT-2026-03-31"]


def test_sme_cover_fields_and_public_company_cin():
    cover = ('Red Herring Prospectus 100% Book Building Offer IC ELECTRICALS COMPANY LIMITED ("Formerly known as "IC '
             'Electricals Company Private Limited") CIN: U31909DL2005PLC139412 REGISTERED OFFICE NAME OF PROMOTER(S) OF '
             'THE COMPANY MR. SUNIL KUMAR VERMA DETAILS OF THE OFFER TO PUBLIC ... proposed to be listed on the Emerge '
             'Platform of National Stock Exchange of India Limited ("NSE Emerge") ...')
    out = {r.field_id: r.value for r in issue_and_capital(_doc([cover]))}
    assert out["company_name"] == "IC ELECTRICALS COMPANY LIMITED" and out["cin"] == "U31909DL2005PLC139412"
    assert out["issue_type"] == "100% Book Building Offer" and "SUNIL KUMAR VERMA" in out["promoters"]
    assert "Emerge Platform of National Stock Exchange" in out["listing_exchanges"]
    registrar_first = "REGISTRAR CIN: U74899DL1995PTC071324 " + cover  # a private company's CIN is never the issuer's
    assert {r.field_id: r.value for r in issue_and_capital(_doc([registrar_first]))}["cin"] == "U31909DL2005PLC139412"


def test_market_maker_reservation_from_glossary_only():
    g = 'Market Maker Reservation Portion" The Reserved Portion of up to 2,80,000 Equity Shares of face value of ₹ 10/-'
    assert {r.field_id: r.value for r in issue_and_capital(_doc([g]))}["market_maker_shares"] == 280000
    net = "Net Issue (excluding Market Maker Reservation Portion) of 45,97,200 Equity Shares"
    assert "market_maker_shares" not in {r.field_id for r in issue_and_capital(_doc([net]))}


def test_board_detection_auto_and_mismatch():
    from tathya.pipeline import _board_check
    from tathya.validate.verify import ExceptionBook
    sme = _doc(["proposed to be listed on the Emerge Platform of National Stock Exchange of India"])
    cfg, book = {"deal": {"board": "auto"}}, ExceptionBook()
    _board_check(cfg, sme, book, _NullAudit())
    assert cfg["deal"]["board"] == "sme" and not book.items
    cfg = {"deal": {"board": "mainboard"}}
    _board_check(cfg, sme, book, _NullAudit())
    assert cfg["deal"]["board"] == "mainboard" and book.items and "reviewer to confirm" in book.items[0].message


class _NullAudit:
    def append(self, **kw):
        return None


def test_templates_per_board():
    t = yaml.safe_load((ROOT / "config" / "tathya.yaml").read_text())["templates"]["ic_note"]
    assert (ROOT / t["mainboard"]).exists() and (ROOT / t["sme"]).exists()


@pytest.mark.parametrize("deal", ["aj_packaging_sme"])
def test_sme_working_builds_without_promoter_holding(deal, tmp_path):
    import json

    from tathya.outputs.build import build_all
    v = ROOT / "var" / "deals" / deal
    runs = sorted((v / "runs").glob("RUN-*.json")) if v.exists() else []
    if not runs or "board_detected" not in json.loads(runs[-1].read_text())["config"]["deal"]:
        pytest.skip("needs a current run of the SME deal")
    res = build_all(run_path=runs[-1], var=v, outdir=tmp_path, pdf=False, update_latest=False)
    assert res["working"]["checks"] > 0 and (tmp_path / "IC_Note_AJPACK-2026.docx").exists() or \
        list(tmp_path.glob("IC_Note_*.docx"))


# ---- held-out v3 diagnosis (2026-12-15): each fix below is a failure seen on an unseen RHP


def test_period_header_never_shifts_columns():
    sp = statement_periods
    assert sp("Particulars As at June 30, 2026 As at March 31,2025 As at March 31, 2024 X") == \
        ["AT-2026-06-30", "AT-2025-03-31", "AT-2024-03-31"]  # no space after the comma
    assert sp("Particulars As at June 30, 2026 As at 31st March, 2025 X") == ["AT-2026-06-30", "AT-2025-03-31"]
    # a column header that cannot be read: nothing, rather than every figure one period off
    assert sp("Particulars As at June 30, 2026 As at Marhc 31, 2025 As at March 31, 2024 X") == []


def test_pl_headed_as_at_reads_as_periods():
    pl = ("SUMMARY OF RESTATED STATEMENT OF PROFIT AND LOSS\n(₹ in lakhs)\nParticulars As at June 30, 2026 As at March 31, 2026\n"
          "1. Revenue from Operations\n6,430.39\n22,461.87\nTotal Income\n6,454.10\n22,536.78\n")
    out = {r.field_id: r.value for r in financials(_doc([pl], {"summary_financials": [1]}))}
    assert out.get("revenue_ops@3M-2026-06-30") == 643039000 and out.get("revenue_ops@FY2026") == 2246187000


def _basis(stmt_fy25: str, adjusted: bool) -> list[str]:
    stmt = ("SUMMARY OF RESTATED STATEMENT OF PROFIT AND LOSS\n(₹ in lakhs)\nParticulars For the year ended March 31, 2026 "
            "For the year ended March 31, 2025\nRevenue from Operations\n10.00\n9.00\n"
            f"Earnings per Equity Share\nBasic\n10.87\n{stmt_fy25}\n")
    note = "Restated Basic and diluted EPS is calculated after adjusting for Bonus. " if adjusted else ""
    basis = ("BASIS FOR ISSUE PRICE 1. Basic & Diluted Earnings per share (EPS), as restated: " + note +
             "Sr. No. Period Restated Basic & Diluted EPS (in ₹ ) Weights 1. FY 2025-26 10.87 3 2. FY 2024-25 8.07 2 "
             "Weighted Average 9.94")
    return [stmt] + [""] * 70 + [basis]


@pytest.mark.parametrize("adjusted", [False, True])
def test_two_eps_figures_are_a_conflict_not_a_choice(adjusted, monkeypatch):
    from tathya.extract.deterministic import _eps_cross_check
    from tathya.models import ValidationStatus
    monkeypatch.delenv("TATHYA_EPS_TWO_BASES", raising=False)
    doc = _doc(_basis("16.14", adjusted), {"summary_financials": [1]})
    recs = {r.field_id: r for r in _eps_cross_check(doc, financials(doc))}
    assert recs["eps_basic@FY2026"].value == Decimal("10.87")  # both print the same: kept
    fy25 = recs["eps_basic@FY2025"]
    assert fy25.value is None and fy25.validation_status == ValidationStatus.CONFLICT and "8.07" in fy25.note
    monkeypatch.setenv("TATHYA_EPS_TWO_BASES", "prefer_adjusted")
    recs = {r.field_id: r for r in _eps_cross_check(doc, financials(doc))}
    assert (recs["eps_basic@FY2025"].value == Decimal("8.07")) is adjusted


def test_brlm_table_names_and_exclusions():
    from tathya.extract.deterministic import _brlm_table
    cover = ('Designated Stock Exchange will be BSE Limited ("BSE"). NAME OF THE BOOK RUNNING LEAD MANAGER AND LOGO '
             "CONTACT PERSON Contact Person Email and Telephone Equirus Capital Limited Jenny B Email: a@b.com Tel: +91 22 "
             "4332 0724 JM Financial Limited Prachee Dhuri NAME OF THE REGISTRAR Bigshare Services Private Limited")
    v = _brlm_table(_doc([cover]))[0].value
    assert v == "Equirus Capital Limited; JM Financial Limited"


def test_ofs_not_applicable_only_as_a_statement():
    ids = lambda t: {r.field_id: r.value for r in issue_and_capital(_doc([t]))}  # noqa: E731
    assert ids("OFFER FOR SALE Not Applicable RISKS IN RELATION TO THE FIRST ISSUE").get("ofs_shares") == 0
    assert "ofs_shares" not in ids("TOTAL OFFER SIZE Offer for Sale Not applicable Up to [●] Equity Shares")


def test_issue_structure_split_wins_over_regulatory_cover():
    cover = ("not more than 50% of the Net Issue shall be available for allocation on a proportionate basis to "
             "Qualified Institutional Buyers")
    st = ("362 ISSUE STRUCTURE Number of Equity Shares Not more than 1.06% of the Net Issue being available for "
          "allocation to QIB Bidders. Not less than 25.09% of the Net Issue or the Issue less allocation to QIB Bidders "
          "and Individual Investors shall be available Not less 73.85% than of the Net Issue Basis of Allotment")
    out = {r.field_id: r.value for r in issue_and_capital(_doc([cover] + [""] * 45 + [st]))}
    assert (out["qib_portion_pct"], out["nii_portion_pct"], out["rii_portion_pct"]) == (
        Decimal("1.06"), Decimal("25.09"), Decimal("73.85"))
