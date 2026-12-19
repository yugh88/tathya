# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""Write deck/architecture/tathya_architecture.excalidraw: the system architecture as an Excalidraw scene.

Open the file at excalidraw.com (or in VS Code's Excalidraw extension) to edit it; `render.mjs` turns it into the PNG on
the deck's architecture slide. Components and labels follow the deployed design (docs/architecture.md).

Usage: python3 deck/architecture/make_scene.py
"""
from __future__ import annotations

import json
import random
from pathlib import Path

OUT = Path(__file__).with_name("tathya_architecture.excalidraw")
random.seed(7)
EL: list[dict] = []

INK, MUTED = "#1e1e1e", "#495057"
NAVY, NAVY_FILL = "#1c3a6e", "#1c3a6e"
BLUE, BLUE_FILL = "#1971c2", "#e7f5ff"
GREEN, GREEN_FILL = "#2f9e44", "#ebfbee"
RED = "#e03131"
GREY_FILL = "#f8f9fa"
FONT = 5  # Excalifont (Excalidraw's hand-drawn face)


def _base(kind: str, x: float, y: float, w: float, h: float, **o) -> dict:
    return {
        "id": f"{kind[:2]}{len(EL):03d}", "type": kind, "x": x, "y": y, "width": w, "height": h, "angle": 0,
        "strokeColor": o.get("stroke", INK), "backgroundColor": o.get("fill", "transparent"),
        "fillStyle": o.get("fillStyle", "solid"), "strokeWidth": o.get("sw", 2), "strokeStyle": o.get("style", "solid"),
        "roughness": o.get("rough", 1), "opacity": 100, "groupIds": [], "frameId": None,
        "roundness": o.get("roundness", {"type": 3}), "seed": random.randint(1, 2**31), "version": 1,
        "versionNonce": random.randint(1, 2**31), "isDeleted": False, "boundElements": [], "updated": 1, "link": None,
        "locked": False,
    }


def text(x: float, y: float, w: float, s: str, size: int = 20, color: str = INK, align: str = "center") -> dict:
    lines = s.split("\n")
    h = len(lines) * size * 1.25
    e = _base("text", x, y, w, h, stroke=color, roundness=None)
    e.update({"text": s, "originalText": s, "fontSize": size, "fontFamily": FONT, "textAlign": align,
              "verticalAlign": "top", "containerId": None, "lineHeight": 1.25, "autoResize": False})
    EL.append(e)
    return e


def box(x: float, y: float, w: float, h: float, title: str, sub: str = "", *, stroke: str = INK, fill: str = GREY_FILL,
        dark: bool = False, sw: float = 2, tsize: int = 22, ssize: int = 15, style: str = "solid") -> dict:
    r = _base("rectangle", x, y, w, h, stroke=NAVY if dark else stroke, fill=NAVY_FILL if dark else fill, sw=sw,
              style=style)
    EL.append(r)
    tc, sc = ("#ffffff", "#dbe4ff") if dark else (INK, MUTED)
    n_sub = len(sub.split("\n")) if sub else 0
    block = tsize * 1.25 + (n_sub * ssize * 1.25 + 4 if sub else 0)
    ty = y + (h - block) / 2
    text(x + 6, ty, w - 12, title, tsize, tc)
    if sub:
        text(x + 6, ty + tsize * 1.25 + 4, w - 12, sub, ssize, sc)
    return r


def arrow(x1: float, y1: float, x2: float, y2: float, color: str = MUTED, style: str = "solid", sw: float = 2,
          pts: list[tuple[float, float]] | None = None, sharp: bool = False) -> None:
    points = pts or [(0, 0), (x2 - x1, y2 - y1)]
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    a = _base("arrow", x1, y1, max(xs) - min(xs), max(ys) - min(ys), stroke=color, style=style, sw=sw,
              roundness=None if sharp else {"type": 2})
    a.update({"points": [list(p) for p in points], "lastCommittedPoint": None, "startBinding": None,
              "endBinding": None, "startArrowhead": None, "endArrowhead": "arrow", "elbowed": False})
    EL.append(a)


# ---- row A: people → edge → app → API
AY, AH = 0, 92
box(0, AY, 230, AH, "People", "Analyst · Reviewer\nApprover · Auditor")
box(290, AY, 250, AH, "Sign-in & edge", "AU SSO + MFA\nWAF · TLS")
box(600, AY, 250, AH, "Reviewer app", "Next.js · keyboard-first\nevery value beside its page")
box(910, AY, 290, AH, "API", "4 roles · maker ≠ checker\nFastAPI", dark=True)
for x1, x2 in ((230, 290), (540, 600), (850, 910)):
    arrow(x1 + 4, AY + AH / 2, x2 - 4, AY + AH / 2)

# ---- trust boundary
TB = 160
EL.append(_base("rectangle", -20, TB, 1240, 470, stroke=NAVY, style="dashed", sw=2, fill="transparent"))
text(110, TB + 12, 700, "AU's own cloud · Mumbai (ap-south-1) · private network · own keys", 17, NAVY, "left")
text(110, TB + 36, 700, "today: our AWS account in Mumbai, public filings + SYNTHETIC bank data only", 14, MUTED, "left")

# run starts from the API, drafts return to people
arrow(1000, AY + AH + 4, 1000, 250, color=MUTED, pts=[(0, 0), (0, 36), (-925, 36), (-925, 154)], sharp=True)
text(560, AY + AH + 12, 420, "start a run", 15, MUTED, "right")
arrow(1150, 246, 1150, AY + AH + 4, color=GREEN, sharp=True)
text(900, TB + 22, 240, "draft + exceptions\nback to people", 15, GREEN, "right")

# ---- row B: the seven stages
BY, BH, BW, GAP = 250, 118, 150, 22
STAGES = [("Quarantine", "SHA-256\nscripts blocked", None), ("Parse · OCR", "every page\ncached by hash", "nn"),
          ("Extract", "rules first\nmodel fills gaps", "nn"), ("Verify quote", "verbatim on\nthe cited page", "guard"),
          ("Compute", "Decimal engine\nno model maths", None), ("Policy", "board policy\n+ RBI · BLOCK", "guard"),
          ("Draft", "Working · IC note\naudit trail", None)]
for i, (t, sub, k) in enumerate(STAGES):
    x = i * (BW + GAP)
    st, fi = {"nn": (BLUE, BLUE_FILL), "guard": (GREEN, GREEN_FILL)}.get(k, (INK, GREY_FILL))
    box(x, BY, BW, BH, t, sub, stroke=st, fill=fi, sw=3 if k else 2, tsize=20, ssize=14)
    if i:
        arrow(x - GAP + 2, BY + BH / 2, x - 2, BY + BH / 2, sw=2)

# ---- row C: model (left), stores (right)
CY, CH = 450, 112
xe = 2 * (BW + GAP) + BW / 2
box(0, CY, 250, CH, "Local AU model", "Qwen2.5-7B fine-tuned\nsame host · loopback only", stroke=BLUE, fill=BLUE_FILL, sw=3,
    tsize=20, ssize=14)
box(300, CY, 290, CH, "Model gateway", "egress guard · logs model\nfalls back to rules", dark=True, tsize=20, ssize=14)
arrow(xe, BY + BH + 4, xe, CY - 4, color=BLUE)
arrow(298, CY + CH / 2, 254, CY + CH / 2, color=RED, style="dashed")
text(0, CY + CH + 8, 600, "no document leaves the host · Restricted documents never reach a model", 15, RED, "left")
for i, (t, sub) in enumerate((("Object store", "originals\nwrite-once"), ("Database", "facts · reviews\nversions"),
                              ("Audit chain", "SHA-256\nlinked events"))):
    box(660 + i * 185, CY, 170, CH, t, sub, tsize=19, ssize=14)
arrow(845, BY + BH + 4, 845, CY - 4)

# ---- legend
LY = 652
for i, (lab, st, fi) in enumerate((("neural model", BLUE, BLUE_FILL), ("guardrail", GREEN, GREEN_FILL),
                                    ("deterministic code", INK, GREY_FILL))):
    x = i * 250
    EL.append(_base("rectangle", x, LY, 40, 24, stroke=st, fill=fi, sw=3 if i < 2 else 2))
    text(x + 50, LY, 190, lab, 17, INK, "left")

OUT.write_text(json.dumps({"type": "excalidraw", "version": 2, "source": "https://github.com/yugh88/tathya",
                           "elements": EL, "appState": {"viewBackgroundColor": "#ffffff", "gridSize": None},
                           "files": {}}, indent=1, ensure_ascii=False) + "\n")
print(f"wrote {OUT} ({len(EL)} elements)")
