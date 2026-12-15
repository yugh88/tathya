# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""Workstream 2.1/2.2: SME clean-up (Indian GAAP labels, Unicode hyphens, wrapped headings, "Page N of M" folios,
unlabelled Shareholders' funds subtotal, public-company CIN) and the board-driven template."""
from __future__ import annotations

import pathlib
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
