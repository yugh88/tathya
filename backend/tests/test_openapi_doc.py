# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""docs/api/openapi.json is the API as built: regenerate with `make openapi` after changing a route."""
from __future__ import annotations

import json
import pathlib

from tathya.api.app import app

DOC = pathlib.Path(__file__).resolve().parents[2] / "docs" / "api" / "openapi.json"


def test_committed_openapi_matches_the_code():
    assert json.loads(DOC.read_text()) == json.loads(json.dumps(app.openapi())), "run `make openapi`"
