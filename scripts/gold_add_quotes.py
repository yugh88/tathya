# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""Attach a verbatim quote to every gold value that has a page: the shortest window of the cited page's text that
contains the printed value (or the expected phrase). Values whose text cannot be found on the cited page are listed,
not guessed, so a person can fix the label. Usage: python scripts/gold_add_quotes.py tonbo crystal ...
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "backend"))
from tathya.ingest.parse import normalise, parse_pdf
from tathya.numbers import fmt_indian

ROOT = pathlib.Path(__file__).resolve().parents[1]


def gold_path(deal: str) -> pathlib.Path:
    return ROOT / "eval/gold/tonbo.json" if deal == "tonbo" else ROOT / "deals" / deal / "gold.json"


def doc_path(deal: str, name: str) -> pathlib.Path | None:
    base = ROOT / "inputs/public" if deal == "tonbo" else ROOT / "deals" / deal / "inputs/public"
    p = base / name
    return p if p.exists() else None


def needles(g: dict) -> list[str]:
    if g.get("type") == "number":
        out = [g["printed"]] if g.get("printed") else []
        try:
            from decimal import Decimal
            d = Decimal(g["expected"])
            out += [fmt_indian(d, 0) if d == d.to_integral() else fmt_indian(d, 2), f"{d:,}".replace(",", ","),
                    str(d.normalize()) if d == d.to_integral() else str(d)]
            if d == d.to_integral():
                out.append(f"{int(d):,}")
            if d < 0:  # negatives printed in parentheses
                out += [f"({abs(d)})", f"({fmt_indian(abs(d), 2)})"]
            for sc in (Decimal(10**6), Decimal(10**7), Decimal(10**5)):  # printed in ₹ million / crore / lakh
                q = d / sc
                if g.get("unit") == "INR" and q == q.quantize(Decimal("0.01")):
                    q2 = q.quantize(Decimal("0.01"))
                    sgn = "-" if q2 < 0 else ""
                    out += [f"{q2:,.2f}", fmt_indian(q2, 2), f"({abs(q2):,.2f})", f"({fmt_indian(abs(q2), 2)})",
                            f"{sgn}{abs(q2):,.2f}"]
        except Exception:  # noqa: BLE001, S110 - a non-numeric label just has fewer needles
            pass
        return [n for n in dict.fromkeys(out) if n]
    if g.get("field_id") == "company_receives_proceeds":
        return ["will not receive any proceeds", "shall not receive any proceeds", "will not receive any portion",
                "not receive any proceeds", "proceeds from the Offer for Sale", "proceeds of the Offer for Sale",
                "proceeds from the Fresh Issue", "proceeds of the Fresh Issue", "proceeds of the Issue"]
    return list(g.get("expected_contains") or [])


def window(text: str, needle: str, words: int = 10) -> str | None:
    t = normalise(text)
    i = t.lower().find(normalise(needle).lower())
    if i < 0:
        return None
    a = t.rfind(" ", 0, max(0, i - 1))
    for _ in range(words // 2):
        a = t.rfind(" ", 0, a) if a > 0 else 0
    b = i + len(needle)
    for _ in range(words // 2):
        nb = t.find(" ", b + 1)
        b = nb if nb > 0 else len(t)
    return t[max(0, a):b].strip()


def main(deals: list[str]) -> None:
    for deal in deals:
        gp = gold_path(deal)
        g = json.loads(gp.read_text())
        cache: dict[str, list] = {}
        missing = []
        for f in g["fields"]:
            if f.get("type") == "absent" or not f.get("page") or not f.get("doc"):
                continue
            dp = doc_path(deal, f["doc"])
            if dp is None:
                missing.append((f["field_id"], "document not present"))
                continue
            if f["doc"] not in cache:
                cache[f["doc"]] = parse_pdf(dp, ROOT / "var/cache", hashlib.sha256(dp.read_bytes()).hexdigest(), ocr=False)
            pages = cache[f["doc"]]
            lo, hi = (int(x) for x in (str(f["page"]).split("-") + [str(f["page"])])[:2])
            q = None
            for pn in range(lo, hi + 1):
                for nd in needles(f):
                    q = window(pages[pn - 1].text, nd)
                    if q:
                        f["quote"], f["quote_page"] = q, pn
                        break
                if q:
                    break
            if not q:
                missing.append((f["field_id"], f"no needle {needles(f)[:2]} on page {f['page']}"))
        g["quotes_added"] = "verbatim quote = shortest window of the cited page containing the labelled value " \
                            "(scripts/gold_add_quotes.py)"
        gp.write_text(json.dumps(g, indent=1, ensure_ascii=False))
        n = sum(1 for f in g["fields"] if f.get("quote"))
        print(f"{deal}: {n} quotes; {len(missing)} without a quote")
        for m in missing:
            print("   ", *m)


if __name__ == "__main__":
    main(sys.argv[1:])
