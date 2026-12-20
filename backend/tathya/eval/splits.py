# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""Dev / held-out split (data/splits.json) and the guard that keeps tuning off the held-out set.

Rules enforced here, not by convention:
  * anything that learns or tunes (ranker training, threshold choice, rule debugging tools) must call
    assert_dev(deal) and gets HeldOutError for a held-out deal;
  * the held-out set is scored by one final run, recorded in eval/heldout_log.json with date and commit. A second
    final run is refused unless a reason is given, and the reason is recorded next to the first result.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import pathlib
import subprocess
from functools import lru_cache
from typing import Any

ROOT = pathlib.Path(__file__).resolve().parents[3]
SPLITS = ROOT / "data" / "splits.json"
LOG = ROOT / "eval" / "heldout_log.json"
LOG_V2 = ROOT / "eval" / "heldout_v2_log.json"
LOG_V3 = ROOT / "eval" / "heldout_v3_log.json"
LOG_V4 = ROOT / "eval" / "heldout_v4_log.json"
LOG_V5 = ROOT / "eval" / "heldout_v5_log.json"
LOGS = {"v2": LOG_V2, "v3": LOG_V3, "v4": LOG_V4, "v5": LOG_V5}


class HeldOutError(RuntimeError):
    pass


@lru_cache(maxsize=1)
def splits() -> dict[str, Any]:
    return json.loads(SPLITS.read_text())


def heldout() -> list[str]:
    return list(splits()["heldout"])


def dev() -> list[str]:
    return list(splits()["dev"])


def board(deal: str) -> str:
    return splits()["board"].get(deal, "mainboard")


def _set_deals(tag: str) -> dict[str, Any]:
    v = splits().get(f"heldout_{tag}") or {}
    return v.get("deals") if isinstance(v.get("deals"), dict) else {}


def heldout_v2() -> dict[str, Any]:
    return _set_deals("v2")


def heldout_v3() -> dict[str, Any]:
    return _set_deals("v3")


def heldout_v4() -> dict[str, Any]:
    return _set_deals("v4")


def heldout_v5() -> dict[str, Any]:
    return _set_deals("v5")


def locked_set(tag: str) -> dict[str, Any]:
    """Deals of a locked held-out set ("v2" ... "v5"), by deal id."""
    return {"v2": heldout_v2, "v3": heldout_v3, "v4": heldout_v4, "v5": heldout_v5}[tag]()


def heldout_v2_shas() -> set[str]:
    return {d["sha256"] for d in heldout_v2().values() if d.get("sha256")}


def locked_shas(tag: str) -> set[str]:
    return {d["sha256"] for d in locked_set(tag).values() if d.get("sha256")}


def assert_dev(deal: str, purpose: str) -> None:
    """Call before using a deal to tune, train or debug. Held-out deals (v1 list and v2) are refused."""
    for tag in LOCKED:
        if deal in locked_set(tag):
            raise HeldOutError(f"'{deal}' is in the LOCKED held-out {tag} set (data/splits.json); refusing to use it "
                               f"for {purpose}. It is scored once, at the end of the round.")
    if deal in heldout():
        raise HeldOutError(f"'{deal}' is in the LOCKED held-out set (data/splits.json); refusing to use it for "
                           f"{purpose}. Held-out deals are scored once, by eval/run_eval.py --final-heldout.")


LOCKED_V2 = ROOT / "data" / "corpus" / "heldout_v2"
LOCKED_V3 = ROOT / "data" / "corpus" / "heldout_v3"
LOCKED_V4 = ROOT / "data" / "corpus" / "heldout_v4"
LOCKED_V5 = ROOT / "data" / "corpus" / "heldout_v5"
LOCKED = ("v2", "v3", "v4", "v5")


def _folder(tag: str) -> pathlib.Path:
    return {"v2": LOCKED_V2, "v3": LOCKED_V3, "v4": LOCKED_V4, "v5": LOCKED_V5}[tag]


def assert_unlocked(path: str | pathlib.Path, purpose: str = "reading", sha: str | None = None) -> None:
    """Held-out PDFs (data/corpus/heldout_v2, heldout_v3) are not opened or parsed until the round's code is frozen:
    TATHYA_HELDOUT_V<n>=label unlocks a set for gold labelling (pages only), =final for its one scoring run."""
    path = pathlib.Path(path)
    for tag in LOCKED:
        try:
            path.resolve().relative_to(_folder(tag).resolve())
            locked = True
        except ValueError:  # a copy elsewhere (renamed, re-uploaded) is still the held-out document
            locked = sha is not None and sha in locked_shas(tag)
        env = f"TATHYA_HELDOUT_{tag.upper()}"
        if locked and os.environ.get(env) not in ("label", "final"):
            raise HeldOutError(f"{path} is in the LOCKED held-out {tag} folder; refusing {purpose}. Set {env}="
                               "label (gold labelling, after code freeze) or =final (the single scoring run).")


def assert_dev_all(deals: list[str], purpose: str) -> None:
    for d in deals:
        assert_dev(d, purpose)


def _commit() -> str:
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True,
                              check=True).stdout.strip()
    except Exception:  # noqa: BLE001
        return "unknown"


def final_runs(v2: bool | str = False) -> list[dict[str, Any]]:
    log = LOGS.get(v2, LOG_V2) if isinstance(v2, str) else (LOG_V2 if v2 else LOG)
    return json.loads(log.read_text()) if log.exists() else []


def tree_clean() -> bool:
    """The final scoring must run on committed code: the commit it records is then exactly the code it scored."""
    try:
        out = subprocess.run(["git", "status", "--porcelain", "--untracked-files=no"], cwd=ROOT, capture_output=True,
                             text=True, check=True).stdout
    except Exception:  # noqa: BLE001
        return False
    return not [ln for ln in out.splitlines() if ln.strip()]


def record_final(results: dict[str, Any], rerun_reason: str | None = None, v2: bool | str = False) -> dict[str, Any]:
    """Record a final held-out scoring (v2=True or a set tag such as "v3"). Refuses a second one without a reason."""
    log = LOGS.get(v2, LOG_V2) if isinstance(v2, str) else (LOG_V2 if v2 else LOG)
    runs = final_runs(v2)
    if runs and not rerun_reason:
        raise HeldOutError("The held-out set was already scored on "
                           f"{runs[0]['date']} (commit {runs[0]['commit']}). Re-scoring after seeing it would make it "
                           "a dev set; pass a reason (e.g. 'crash fix only, no tuning') to record a re-run.")
    entry = {"date": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"), "commit": _commit(),
             "heldout": sorted(locked_set(v2) if isinstance(v2, str) else heldout_v2()) if v2 else heldout(), "rerun_reason": rerun_reason, "results": results}
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text(json.dumps(runs + [entry], indent=1))
    return entry
