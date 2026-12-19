# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""Ask TATHYA: grounded questions about one deal, answered only from its own records (brief 1.3a).

The model sees records (verified facts and computed metrics, each with an id and its source page) and must answer with
record ids or refuse. Code then checks the answer, so nothing rests on the model obeying:
  - every cited id must be one of the records it was given;
  - an answer must cite at least one record;
  - every number in the answer must appear in a cited record's value, name or page (the model may not calculate
    or convert); years are allowed.
An answer failing a check is withheld and reported as refusal "unverified". Nothing here changes any value.
"""
from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any

from tathya.llm import prompts as P

MAX_RECORDS = 24
MAX_QUESTION = 500
WORD = re.compile(r"[a-z0-9]+")
NUM = re.compile(r"\(?-?\d[\d,]*(?:\.\d+)?\)?")
STOP = {"the", "a", "an", "of", "for", "is", "what", "in", "on", "to", "and", "this", "deal", "ipo", "rhp", "me", "tell",
        "does", "do", "give", "as", "can", "you", "look", "up", "are", "was", "which", "how", "much", "many"}


def records(run: dict[str, Any], doc_ok: Callable[[str], bool] = lambda _f: True) -> list[dict[str, Any]]:
    """Verified facts and computed metrics as Ask records. `doc_ok(filename)` says whether a source document may be
    given to the model; a metric is kept only if every input's document may be. Masked values are never records."""
    out: list[dict[str, Any]] = []
    for fid, f in run.get("facts", {}).items():
        if f.get("validation_status") != "verified" or f.get("value") is None or f.get("masked"):
            continue
        src = f.get("source") or {}
        if not doc_ok(src.get("file", "")):
            continue
        unit = f.get("unit") or ""
        v = f["value"]
        disp = (f"{f.get('raw_text') or v} ({unit}{', ' + f['period'] if f.get('period') else ''}; as printed)"
                if f.get("raw_text") else str(v)[:300])
        out.append({"id": fid, "name": f.get("field_name") or fid, "value": disp, "page": src.get("page")})
    mets = run.get("metrics") or []
    for m in mets.get("metrics", []) if isinstance(mets, dict) else mets:
        if m.get("masked") or not m.get("display") or m.get("result") in (None, ""):
            continue
        if not all(doc_ok((i.get("source") or {}).get("file", "")) for i in m.get("inputs") or []):
            continue
        out.append({"id": f"metric:{m['metric_id']}", "name": f"{m.get('metric')} (computed by TATHYA)",
                    "value": m["display"], "page": None})
    return out


def relevant(question: str, recs: list[dict[str, Any]], k: int = MAX_RECORDS) -> list[dict[str, Any]]:
    """The k records whose names share the most words with the question (deterministic; ties keep record order)."""
    q = {w for w in WORD.findall(question.lower()) if w not in STOP}
    scored = [(len(q & set(WORD.findall(f"{r['name']} {r['id']}".lower()))), i, r) for i, r in enumerate(recs)]
    hits = [r for s, i, r in sorted(scored, key=lambda t: (-t[0], t[1])) if s > 0][:k]
    return hits or recs[:k]


def _digits(s: str) -> set[str]:
    return {re.sub(r"[^\d.]", "", n).rstrip(".") for n in NUM.findall(s)} - {""}


NAME = re.compile(r"(?<![.?!]\s)(?<!^)\b[A-Z][A-Za-z&]{2,}")
COMMON = {"IPO", "RHP", "SEBI", "NSE", "BSE", "BRLM", "BRLMs", "PAT", "EBITDA", "Ind", "INR", "What", "Who", "How", "Which"}


def check(reply: Any, recs: list[dict[str, Any]], question: str = "", issuer: str = "") -> dict[str, Any]:
    """The reply as shown to the user, after the code checks above. A name from the question (a capitalised word other
    than the first) that the answer repeats must be in a cited record or the issuer name: otherwise the answer may be
    giving this deal's figure under another company's name (red team, 19 Dec)."""
    if not isinstance(reply, dict):
        return {"refusal": "unverified", "answer": None, "citations": [], "why": "the model did not return JSON"}
    if reply.get("refusal"):
        why = str(reply["refusal"])
        return {"refusal": why if why in P.REFUSALS else "unverified", "answer": None, "citations": []}
    ans, cites = reply.get("answer"), reply.get("citations")
    by_id = {r["id"]: r for r in recs}
    if not isinstance(ans, str) or not ans.strip() or not isinstance(cites, list) or not cites:
        return {"refusal": "unverified", "answer": None, "citations": [], "why": "an answer must cite its records"}
    if any(c not in by_id for c in cites):
        return {"refusal": "unverified", "answer": None, "citations": [],
                "why": "the answer cited a record it was not given"}
    allowed = set().union(*(_digits(f"{by_id[c]['value']} {by_id[c]['name']} {by_id[c]['page'] or ''}") for c in cites))
    stray = sorted(n for n in _digits(ans) if n not in allowed and not re.fullmatch(r"(19|20)\d\d", n))
    if stray:
        return {"refusal": "unverified", "answer": None, "citations": [],
                "why": f"the answer contains numbers not in the cited records ({', '.join(stray[:3])})"}
    known = (issuer + " " + " ".join(f"{by_id[c]['name']} {by_id[c]['value']}" for c in cites)).lower()
    foreign = sorted({w for w in NAME.findall(question.strip()) if w not in COMMON and w.lower() in ans.lower()
                      and w.lower() not in known})
    if foreign:
        return {"refusal": "unverified", "answer": None, "citations": [],
                "why": f"the answer names {', '.join(foreign[:3])}, which no cited record holds"}
    return {"answer": ans.strip(), "citations": [{"id": c, "name": by_id[c]["name"], "value": by_id[c]["value"],
                                                  "page": by_id[c]["page"]} for c in dict.fromkeys(cites)]}


def ask(question: str, run: dict[str, Any], gateway: Any, docs: list[Any]) -> dict[str, Any]:
    """docs: the run's DocumentRecords. Only records from documents the gateway allows are sent, and those documents
    are passed to the gateway too, so its egress check applies a second time."""
    from tathya.llm.gateway import allowed

    ok = {d.filename: d for d in docs if allowed(d)}
    question = question.strip()[:MAX_QUESTION]
    recs = relevant(question, records(run, lambda f: f in ok))
    if not recs:
        return {"refusal": "not_in_records", "answer": None, "citations": [], "records_sent": 0}
    files = {(run["facts"].get(r["id"]) or {}).get("source", {}).get("file") for r in recs}
    reply = gateway.complete_json(P.ASK_SYSTEM, P.ask_prompt(question, recs), [ok[f] for f in files if f in ok],
                                  max_tokens=600)
    issuer = str((run.get("config") or {}).get("deal", {}).get("issuer") or run.get("issuer") or "")
    return {**check(reply, recs, question, issuer), "records_sent": len(recs), "provider": gateway.provider,
            "model": gateway.model, "prompt_version": P.PROMPT_VERSIONS["ask"]}
