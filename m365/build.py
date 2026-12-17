# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""Microsoft 365 Copilot package for TATHYA (brief 1.3b, DECISIONS 53): validate it and zip it.

    backend/.venv/bin/python m365/build.py validate   # schemas + cross-checks on a SAMPLE rendering -> m365/validation.json
    backend/.venv/bin/python m365/build.py package    # real values from the environment -> build/m365/tathya-copilot.zip

Placeholders ${{NAME}} in appPackage/ are filled from environment variables when packaging:
TEAMS_APP_ID (GUID), TATHYA_API_URL (https://...), TATHYA_API_HOST, AAD_TENANT_ID, OAUTH_REFERENCE_ID (from the Teams
Developer Portal's OAuth client registration). Validation uses obviously fake SAMPLE values instead.

Schemas are Microsoft's published JSON schemas, downloaded once into var/m365-schemas (not committed); their sha256 is
recorded in m365/validation.json.
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import pathlib
import re
import sys
import urllib.request
import zipfile

import yaml

ROOT = pathlib.Path(__file__).resolve().parents[1]
PKG = ROOT / "m365" / "appPackage"
CACHE = ROOT / "var" / "m365-schemas"
OUT = ROOT / "build" / "m365"
SCHEMAS = {  # file in the package -> published schema
    "manifest.json": "https://developer.microsoft.com/json-schemas/teams/v1.19/MicrosoftTeams.schema.json",
    "declarativeAgent.json": "https://developer.microsoft.com/json-schemas/copilot/declarative-agent/v1.5/schema.json",
    "tathya-plugin.json": "https://developer.microsoft.com/json-schemas/copilot/plugin/v2.2/schema.json",
}
SAMPLE = {"TEAMS_APP_ID": "00000000-0000-4000-8000-000000000000", "TATHYA_API_URL": "https://tathya.example.invalid",
          "TATHYA_API_HOST": "tathya.example.invalid", "AAD_TENANT_ID": "00000000-0000-4000-8000-000000000001",
          "OAUTH_REFERENCE_ID": "SAMPLE-REFERENCE-ID"}
PLACEHOLDER = re.compile(r"\$\{\{([A-Z_]+)\}\}")
TEXT = (".json", ".yaml")


def icons() -> None:
    """192x192 colour and 32x32 outline icons (white on transparent), drawn here so no image asset is borrowed."""
    from PIL import Image, ImageDraw

    if not (PKG / "color.png").exists():
        im = Image.new("RGB", (192, 192), "#2F4A7A")
        d = ImageDraw.Draw(im)
        d.rectangle((44, 44, 148, 66), fill="white")
        d.rectangle((85, 44, 107, 150), fill="white")
        im.save(PKG / "color.png")
    if not (PKG / "outline.png").exists():
        im = Image.new("RGBA", (32, 32), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.rectangle((7, 7, 24, 10), fill="white")
        d.rectangle((14, 7, 17, 25), fill="white")
        im.save(PKG / "outline.png")


def render(values: dict[str, str]) -> dict[str, bytes]:
    out: dict[str, bytes] = {}
    for p in sorted(PKG.iterdir()):
        data = p.read_bytes()
        if p.suffix in TEXT:
            text = data.decode()
            missing = sorted({m for m in PLACEHOLDER.findall(text) if m not in values})
            if missing:
                raise SystemExit(f"{p.name}: set {', '.join(missing)}")
            data = PLACEHOLDER.sub(lambda m: values[m.group(1)], text).encode()
        out[p.name] = data
    return out


def schema(url: str) -> tuple[dict, str]:
    CACHE.mkdir(parents=True, exist_ok=True)
    f = CACHE / (re.sub(r"[^a-zA-Z0-9.]+", "_", url.split("json-schemas/")[1]))
    if not f.exists():
        with urllib.request.urlopen(url, timeout=60) as r:  # Microsoft's published schema
            f.write_bytes(r.read())
    raw = f.read_bytes()
    return json.loads(raw), hashlib.sha256(raw).hexdigest()


def cross_checks(files: dict[str, bytes]) -> list[str]:
    """Package invariants the schemas cannot express. Returns the problems (empty = all good)."""
    from PIL import Image

    bad = []
    man = json.loads(files["manifest.json"])
    da_ref = man["copilotAgents"]["declarativeAgents"][0]["file"]
    da = json.loads(files[da_ref])
    plugin = json.loads(files[da["actions"][0]["file"]])
    spec = yaml.safe_load(files[plugin["runtimes"][0]["spec"]["url"]])
    if da.get("capabilities"):
        bad.append("the agent must have no capabilities (no web search, no files): TATHYA actions only")
    ops = {op["operationId"]: (path, method) for path, item in spec["paths"].items() for method, op in item.items()}
    fns = [f["name"] for f in plugin["functions"]]
    if set(fns) != set(ops) or set(plugin["runtimes"][0]["run_for_functions"]) != set(fns):
        bad.append(f"plugin functions {fns} must equal the OpenAPI operationIds {sorted(ops)}")
    for name, (path, method) in ops.items():
        if method not in ("get", "post"):
            bad.append(f"{name}: {method} is not read-only")
    sys.path.insert(0, str(ROOT / "backend"))
    from tathya.api.app import app

    routes = {(r.path, m.lower()) for r in app.routes for m in getattr(r, "methods", set())}
    for name, (path, method) in ops.items():
        if (path, method) not in routes:
            bad.append(f"{name}: {method.upper()} {path} is not a TATHYA API route")
    from tathya.api.app import AskIn

    body = spec["paths"]["/api/ask"]["post"]["requestBody"]["content"]["application/json"]["schema"]
    if set(body["properties"]) != set(AskIn.model_fields):
        bad.append("askTathya request body differs from the API's AskIn model")
    for words in ("never calculate", "Never recommend"):
        if words.lower() not in da["instructions"].lower():
            bad.append(f"instructions must say: {words}")
    for f, size in (("color.png", (192, 192)), ("outline.png", (32, 32))):
        if Image.open(io.BytesIO(files[f])).size != size:
            bad.append(f"{f} must be {size}")
    return bad


def schema_errors(sch: dict, doc: dict) -> list:
    """Microsoft's schemas declare draft-04 but use later keywords (const, if/then, $defs). A draft-04 validator
    silently ignores those (it accepted schema_version "v9"), so they are checked as JSON Schema 2020-12, with
    formats enforced."""
    import jsonschema

    body = {k: v for k, v in sch.items() if k != "$schema"}
    v = jsonschema.Draft202012Validator(body, format_checker=jsonschema.Draft202012Validator.FORMAT_CHECKER)
    return sorted(v.iter_errors(doc), key=str)


def validate() -> dict:
    from openapi_spec_validator import validate as validate_openapi

    icons()
    files = render(SAMPLE)
    result: dict = {"rendered_with": "SAMPLE values (not real identifiers)", "schemas": {}, "errors": []}
    for name, url in SCHEMAS.items():
        sch, sha = schema(url)
        errs = schema_errors(sch, json.loads(files[name]))
        result["schemas"][name] = {"schema": url, "sha256": sha, "checked_as": "JSON Schema 2020-12 + formats",
                                   "valid": not errs}
        result["errors"] += [f"{name}: {e.message[:300]} at {'/'.join(map(str, e.absolute_path))}" for e in errs]
    try:
        validate_openapi(yaml.safe_load(files["openapi.yaml"]))
        result["schemas"]["openapi.yaml"] = {"schema": "OpenAPI 3.0.3 (openapi-spec-validator)", "valid": True}
    except Exception as e:  # noqa: BLE001
        result["schemas"]["openapi.yaml"] = {"schema": "OpenAPI 3.0.3 (openapi-spec-validator)", "valid": False}
        result["errors"].append(f"openapi.yaml: {str(e)[:300]}")
    result["cross_checks"] = cross_checks(files)
    result["valid"] = not result["errors"] and not result["cross_checks"]
    (ROOT / "m365" / "validation.json").write_text(json.dumps(result, indent=1) + "\n")
    return result


def package() -> pathlib.Path:
    if not validate()["valid"]:
        raise SystemExit("validation failed: see m365/validation.json")
    files = render({k: os.environ[k] for k in SAMPLE if k in os.environ})
    OUT.mkdir(parents=True, exist_ok=True)
    z = OUT / "tathya-copilot.zip"
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as f:
        for name, data in files.items():
            f.writestr(name, data)
    return z


if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) > 1 else "validate"
    if what == "validate":
        r = validate()
        print(json.dumps({k: r[k] for k in ("valid", "errors", "cross_checks")}, indent=1))
        sys.exit(0 if r["valid"] else 1)
    print(package())
