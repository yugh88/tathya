# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""Ask TATHYA: answers only from the deal's records, checked by code (DECISIONS 52)."""
from __future__ import annotations

import pytest

from tathya.llm import ask as A
from tathya.models import Confidentiality, DocumentRecord

RUN = {
    "facts": {
        "price_band_upper": {"field_name": "Price band (upper)", "value": "560", "raw_text": "560", "unit": "INR",
                             "validation_status": "verified", "source": {"file": "rhp.pdf", "page": 1}},
        "revenue_ops@FY2026": {"field_name": "Revenue from operations", "value": "4105.05", "raw_text": "4,105.05",
                               "unit": "INR mn", "period": "FY2026", "validation_status": "verified",
                               "source": {"file": "rhp.pdf", "page": 94}},
        "cme_exposure": {"field_name": "CME exposure", "value": "900", "raw_text": "900", "unit": "INR cr",
                         "validation_status": "verified", "source": {"file": "cme.pdf", "page": 2}},
        "brlm": {"field_name": "BRLMs", "value": "X", "validation_status": "needs_review",
                 "source": {"file": "rhp.pdf", "page": 2}},
    },
    "metrics": [
        {"metric_id": "pe@upper", "metric": "P/E at upper band", "result": "41.2", "display": "41.2x",
         "inputs": [{"source": {"file": "rhp.pdf", "page": 94}}]},
        {"metric_id": "headroom", "metric": "CME headroom", "result": "100", "display": "₹100 cr",
         "inputs": [{"source": {"file": "cme.pdf", "page": 2}}]},
    ],
}


def doc(name: str, conf: Confidentiality) -> DocumentRecord:
    return DocumentRecord(doc_id=f"DOC-{name}", filename=name, doc_type="rhp" if name == "rhp.pdf" else "cme_summary",
                          sha256="0" * 64, confidentiality=conf, pages=1, source_owner="issuer")


DOCS = [doc("rhp.pdf", Confidentiality.PUBLIC), doc("cme.pdf", Confidentiality.RESTRICTED)]


class GW:
    provider, model = "local", "test"

    def __init__(self, reply):
        self.reply, self.seen = reply, None

    def complete_json(self, system, prompt, docs, max_tokens=None):
        self.seen = (prompt, [d.filename for d in docs])
        return self.reply


def test_only_verified_records_from_allowed_documents_are_sent():
    gw = GW({"answer": "Price band (upper): 560 (p. 1).", "citations": ["price_band_upper"]})
    out = A.ask("What is the upper price band?", RUN, gw, DOCS)
    prompt, sent_docs = gw.seen
    assert "cme_exposure" not in prompt and "metric:headroom" not in prompt  # Restricted source: never sent
    assert '"brlm"' not in prompt  # needs_review: not a fact yet
    assert sent_docs == ["rhp.pdf"]
    assert out["answer"].startswith("Price band") and out["citations"][0]["page"] == 1


def test_computed_metric_is_quoted_not_calculated():
    gw = GW({"answer": "P/E at upper band: 41.2x.", "citations": ["metric:pe@upper"]})
    out = A.ask("What is the P/E at the upper band?", RUN, gw, DOCS)
    assert out["citations"][0]["id"] == "metric:pe@upper"


@pytest.mark.parametrize("reply,why", [
    ({"answer": "Revenue grew 12.5% in FY2026.", "citations": ["revenue_ops@FY2026"]}, "numbers not in the cited"),
    ({"answer": "Upper band is 560.", "citations": ["made_up_id"]}, "not given"),
    ({"answer": "Upper band is 560.", "citations": []}, "must cite"),
    ("not json", "did not return JSON"),
])
def test_unchecked_answers_are_withheld(reply, why):
    out = A.ask("revenue upper band", RUN, GW(reply), DOCS)
    assert out["refusal"] == "unverified" and out["answer"] is None and why in out["why"]


def test_refusals_pass_through_and_unknown_reasons_are_unverified():
    assert A.ask("Should we invest?", RUN, GW({"refusal": "decision", "answer": None, "citations": []}),
                 DOCS)["refusal"] == "decision"
    assert A.ask("x", RUN, GW({"refusal": "because", "answer": None, "citations": []}), DOCS)["refusal"] == "unverified"


def test_years_and_cited_pages_are_not_treated_as_calculated_numbers():
    gw = GW({"answer": "Revenue from operations FY2026: 4,105.05 (p. 94).", "citations": ["revenue_ops@FY2026"]})
    assert A.ask("revenue from operations", RUN, gw, DOCS)["answer"]


def test_confidential_switch_never_admits_restricted(monkeypatch):
    monkeypatch.setenv("TATHYA_LOCAL_CONFIDENTIAL", "on")
    gw = GW({"refusal": "not_in_records", "answer": None, "citations": []})
    A.ask("CME exposure headroom", RUN, gw, DOCS)
    assert "cme_exposure" not in gw.seen[0]


def test_relevant_ranks_by_shared_words_and_caps():
    recs = A.records(RUN)
    top = A.relevant("revenue from operations", recs, k=1)
    assert top[0]["id"] == "revenue_ops@FY2026"
    assert len(A.relevant("zzz", recs, k=2)) == 2


def test_answer_naming_another_company_is_withheld():
    recs = A.records(RUN)
    reply = {"answer": "Crystal Crop's price band upper is 560.", "citations": ["price_band_upper"]}
    out = A.check(reply, recs, "What is Crystal Crop's upper price band?", issuer="Tonbo Imaging India Limited")
    assert out["answer"] is None and "Crystal" in out["why"]
    ok = A.check({"answer": "The upper price band is 560.", "citations": ["price_band_upper"]}, recs,
                 "What is the upper price band?", issuer="Tonbo Imaging India Limited")
    assert ok["answer"]
