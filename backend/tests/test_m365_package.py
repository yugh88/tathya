# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""The Microsoft 365 Copilot package (DECISIONS 53): schema-valid, read-only, and its checks can fail."""
from __future__ import annotations

import importlib.util
import json
import pathlib

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("m365_build", ROOT / "m365" / "build.py")
B = importlib.util.module_from_spec(spec)
spec.loader.exec_module(B)


@pytest.fixture(scope="module")
def files():
    B.icons()
    return B.render(B.SAMPLE)


def test_package_cross_checks_pass(files):
    assert B.cross_checks(files) == []


def test_web_search_or_extra_function_is_caught(files):
    da = json.loads(files["declarativeAgent.json"])
    da["capabilities"] = [{"name": "WebSearch"}]
    plugin = json.loads(files["tathya-plugin.json"])
    plugin["functions"].append({"name": "deleteDeal", "description": "x"})
    bad = B.cross_checks({**files, "declarativeAgent.json": json.dumps(da).encode(),
                          "tathya-plugin.json": json.dumps(plugin).encode()})
    assert any("no capabilities" in b for b in bad) and any("deleteDeal" in b for b in bad)


def test_unfilled_placeholder_refuses_to_package():
    with pytest.raises(SystemExit, match="set"):
        B.render({})


@pytest.mark.skipif(not B.CACHE.exists(), reason="schemas not downloaded yet: run m365/build.py validate once")
def test_schemas_accept_the_package_and_reject_a_broken_one(files):
    for name, url in B.SCHEMAS.items():
        sch, _ = B.schema(url)
        assert B.schema_errors(sch, json.loads(files[name])) == [], name
    sch, _ = B.schema(B.SCHEMAS["manifest.json"])
    broken = {**json.loads(files["manifest.json"]), "id": "not-a-guid"}
    assert B.schema_errors(sch, broken)
    sch, _ = B.schema(B.SCHEMAS["tathya-plugin.json"])
    assert B.schema_errors(sch, {**json.loads(files["tathya-plugin.json"]), "schema_version": "v9"})
