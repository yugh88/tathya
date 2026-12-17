# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""Precision guards found on the SYNTHETIC scanned dev RHP (travelstack_scan): OCR can wrap a column header so a
period is lost, or read a heading number "1." as "d.". In both cases the engine must say NOT FOUND, not guess."""
from tathya.extract.common import Doc, table_row
from tathya.ingest.parse import Page


def test_row_with_more_figures_than_periods_is_not_read():
    page = Page(number=1, text="Particulars March 31, 2026 March 31, 2025 March 31, 2024\n"
                               "Profit/(Loss) before tax\n29.70 56.14 (62.71) (1,140.74)\n", route="ocr")
    assert table_row(page, r"Profit/\(Loss\) before tax", 3) is None  # 4 figures, 3 periods: ambiguous
    assert table_row(page, r"Profit/\(Loss\) before tax", 4)[0][0].raw == "29.70"


def _risk_doc(first_heading: str):
    from tathya.models import Confidentiality, DocumentRecord
    pages = [Page(number=1, text="RISK FACTORS\nInternal Risks\n" + first_heading + " We have incurred net losses in "
                                 "Fiscals 2025 and 2024 and cannot assure profitability.", route="ocr"),
             Page(number=2, text="continued discussion of losses and clients", route="ocr"),
             Page(number=3, text="see Capital Structure 1. Equity share capital history of our Company on page 88.",
                  route="ocr")]
    pages += [Page(number=n, text="", route="ocr") for n in range(4, 201)]  # other extractors read fixed pages
    rec = DocumentRecord(doc_id="d", filename="x.pdf", doc_type="rhp", source_owner="t",
                         confidentiality=Confidentiality.PUBLIC, sha256="0" * 64)
    doc = Doc(rec, pages, "/nonexistent.pdf")
    doc.bbox = lambda *a, **k: None
    return doc


def test_risk_one_must_sit_under_internal_risks(monkeypatch):
    from tathya.extract import deterministic as D
    for heading, want in (("d.", []), ("1.", ["risk_01"])):  # OCR lost the number / control: number intact
        doc = _risk_doc(heading)
        monkeypatch.setattr(type(doc.sections), "pages", lambda self, name: [1] if name == "risk_factors" else [])
        got = [r.field_id for r in D.objects_and_profile(doc) if r.field_id.startswith("risk_")]
        assert got == want, (heading, got)


def test_no_model_file_means_bm25_only(tmp_path):
    from tathya.locate.embed import OnnxEmbedder
    assert OnnxEmbedder.available(tmp_path) is False


def test_ranker_never_promotes_a_value_the_engine_sent_to_review(monkeypatch):
    from tathya.rank import ranker as R
    x = [0.0] * len(R.FEATURES)
    x[R.FEATURES.index("bias")] = x[R.FEATURES.index("citation_ok")] = 1.0  # citation verified, no failed check
    monkeypatch.setattr(R, "features", lambda run, fid, f: list(x))
    model = {"coef": [10.0] + [0.0] * (len(R.FEATURES) - 1), "threshold": 0.5}  # every value scores ~1.0
    fact = {"value": "1", "extractor": "llm:x", "agreement": "llm_only", "source": {"page": 1, "snippet": "1"}}
    run = {"facts": {"a": {**fact, "validation_status": "needs_review"}, "b": {**fact, "validation_status": "verified"}}}
    R.apply_ranker(run, model)
    assert run["facts"]["a"]["validation_status"] == "needs_review"  # model value: stays with the reviewer
    assert run["facts"]["b"]["validation_status"] == "verified"      # control: a verified value above threshold


def test_heldout_v2_folder_is_locked(monkeypatch, tmp_path):
    import pytest

    from tathya.eval import splits
    monkeypatch.setattr(splits, "LOCKED_V2", tmp_path)
    monkeypatch.delenv("TATHYA_HELDOUT_V2", raising=False)
    with pytest.raises(splits.HeldOutError):
        splits.assert_unlocked(tmp_path / "x.pdf")
    splits.assert_unlocked(tmp_path.parent / "elsewhere.pdf")  # other paths are not affected
    monkeypatch.setenv("TATHYA_HELDOUT_V2", "final")
    splits.assert_unlocked(tmp_path / "x.pdf")


def test_retriever_download_is_checksum_verified(monkeypatch, tmp_path):
    import hashlib
    import io
    import json

    from tathya.locate import embed as E
    good = b"onnx-bytes"
    (tmp_path / "card.json").write_text(json.dumps({"sha256": hashlib.sha256(good).hexdigest(),
                                                    "url": "https://example.invalid/model.onnx"}))
    monkeypatch.setattr(E.urllib.request, "urlopen", lambda url, timeout=0: io.BytesIO(b"tampered"))
    assert E.ensure_model(tmp_path) is False and not (tmp_path / "model.onnx").exists()
    assert E.STATUS["retriever"].startswith("bm25 (downloaded file failed the sha256 check")
    monkeypatch.setattr(E.urllib.request, "urlopen", lambda url, timeout=0: io.BytesIO(good))
    assert E.ensure_model(tmp_path) is True and (tmp_path / "model.onnx").read_bytes() == good
    assert E.STATUS["retriever"] == "fine-tuned"


def test_heldout_v2_locked_by_hash_and_name(tmp_path, monkeypatch):
    """A held-out v2 RHP copied out of its folder (renamed) is still refused, and so is its deal name."""
    import pytest

    from tathya.eval import splits
    from tathya.ingest.registry import quarantine_check
    f = tmp_path / "renamed.pdf"
    f.write_bytes(b"%PDF-1.4 heldout bytes")
    import hashlib
    sha = hashlib.sha256(f.read_bytes()).hexdigest()
    monkeypatch.delenv("TATHYA_HELDOUT_V2", raising=False)
    monkeypatch.setattr(splits, "heldout_v2", lambda: {"some_v2_deal": {"sha256": sha}})
    with pytest.raises(splits.HeldOutError):
        quarantine_check(f)
    with pytest.raises(splits.HeldOutError):
        splits.assert_dev("some_v2_deal", "ranker training")
    monkeypatch.setattr(splits, "heldout_v2", lambda: {})
    splits.assert_dev("some_v2_deal", "ranker training")  # control: not locked once it is not listed


def test_ranker_threshold_holds_in_every_fold_and_scans_share_their_rhp_fold():
    from tathya.rank.ranker import choose_threshold_per_fold, rhp_of
    assert rhp_of("icel_scan") == "icel" and rhp_of("icel") == "icel"
    # fold b's only wrong candidate scores 0.7: no threshold at or below it can hold in fold b
    scores = [0.95, 0.9, 0.85, 0.8, 0.7, 0.6, 0.5]
    y = [1, 1, 1, 1, 0, 1, 1]
    folds = ["a", "b", "a", "b", "b", "a", "a"]
    sel = choose_threshold_per_fold(scores, y, folds, target=0.99)
    assert sel["threshold"] == 0.8 and sel["min_fold_precision"] == 1.0
    # with a looser target fold b (2 right of 3) passes and the threshold can go lower
    assert choose_threshold_per_fold(scores, y, folds, target=0.6)["threshold"] == 0.5


def test_ranker_trains_only_on_runs_of_the_current_committed_engine():
    from tathya.rank.ranker import _engine_ok
    assert _engine_ok({"engine": {"tree": "abc", "dirty": False}}, "abc")
    assert not _engine_ok({"engine": {"tree": "abc", "dirty": True}}, "abc")  # uncommitted edits
    assert not _engine_ok({"engine": {"tree": "old", "dirty": False}}, "abc")  # an earlier engine
    assert not _engine_ok({}, "abc")  # unstamped (older) run
    assert not _engine_ok({"engine": {"tree": "abc", "dirty": False, "units": "legacy"}}, "abc")  # ablation stage
    assert not _engine_ok({"engine": {"tree": "abc", "dirty": False, "gate": "off"}}, "abc")
    assert not _engine_ok({"engine": {"tree": None, "dirty": True}}, None)


def test_heldout_v3_locked_like_v2(monkeypatch, tmp_path):
    import pytest

    from tathya.eval import splits
    monkeypatch.setattr(splits, "LOCKED_V3", tmp_path)
    monkeypatch.delenv("TATHYA_HELDOUT_V3", raising=False)
    monkeypatch.setenv("TATHYA_HELDOUT_V2", "final")  # unlocking v2 does not unlock v3
    with pytest.raises(splits.HeldOutError, match="v3"):
        splits.assert_unlocked(tmp_path / "x.pdf")
    monkeypatch.setattr(splits, "heldout_v3", lambda: {"new_deal": {"sha256": "ab" * 32}})
    with pytest.raises(splits.HeldOutError):
        splits.assert_dev("new_deal", "tuning")
    with pytest.raises(splits.HeldOutError):
        splits.assert_unlocked(tmp_path.parent / "renamed.pdf", sha="ab" * 32)
    monkeypatch.setenv("TATHYA_HELDOUT_V3", "label")
    splits.assert_unlocked(tmp_path / "x.pdf")



def test_heldout_v4_locked_and_gold_frozen(monkeypatch):
    """v4 is locked by folder and id, and its gold is byte-identical to the hashes frozen before any run."""
    import hashlib
    import json

    import pytest

    from tathya.eval import splits
    monkeypatch.delenv("TATHYA_HELDOUT_V4", raising=False)
    monkeypatch.setenv("TATHYA_HELDOUT_V3", "final")  # unlocking another set does not unlock v4
    with pytest.raises(splits.HeldOutError, match="v4"):
        splits.assert_unlocked(splits.LOCKED_V4 / "x.pdf")
    v4 = json.loads(splits.SPLITS.read_text())["heldout_v4"]
    assert len(v4["deals"]) == 8 and sum(d["board"] == "SME" for d in v4["deals"].values()) == 1
    for deal in v4["deals"]:
        with pytest.raises(splits.HeldOutError):
            splits.assert_dev(deal, "tuning")
        assert deal not in splits.dev()
        gold = splits.ROOT / "deals" / deal / "gold.json"
        assert hashlib.sha256(gold.read_bytes()).hexdigest() == v4["labelled"]["frozen_gold_sha256"][deal]
