# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""Every source file we wrote starts with the TATHYA copyright header (CI fails otherwise).

    python scripts/check_headers.py          # check: lists files missing the header, exit 1 if any
    python scripts/check_headers.py --fix    # add the header where it is missing

Scope: tracked .py .ts .tsx .js .mjs .cjs .css .sql .sh .tf .yaml .yml files. Out of scope: data/, lockfiles,
generated files (next-env.d.ts) and the design-mock package in docs/ui/mocks/. The header goes on line 1, or right
after a shebang or encoding line, in the file's own comment style.
"""
import pathlib
import re
import subprocess
import sys

OWNER_ID = "TATHYA-OWNER-C1DACF1DD0F09CE0"  # also in NOTICE and the web bundle; search for it to find copies
HEADER = "TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya"
STYLE = {".py": "# {}", ".sh": "# {}", ".tf": "# {}", ".yaml": "# {}", ".yml": "# {}",
         ".ts": "// {}", ".tsx": "// {}", ".js": "// {}", ".mjs": "// {}", ".cjs": "// {}",
         ".css": "/* {} */", ".sql": "-- {}"}
SKIP_PREFIXES = ("data/", "docs/ui/mocks/")
SKIP_NAMES = {"next-env.d.ts"}
ROOT = pathlib.Path(__file__).resolve().parents[1]


def in_scope(rel: str) -> bool:
    p = pathlib.PurePosixPath(rel)
    return (p.suffix in STYLE and not rel.startswith(SKIP_PREFIXES) and p.name not in SKIP_NAMES
            and "lock" not in p.name.lower() and "node_modules/" not in rel)


def files() -> list[str]:
    out = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True).stdout
    return sorted(f for f in out.splitlines() if in_scope(f) and (ROOT / f).is_file())


def has_header(text: str) -> bool:
    return HEADER in "\n".join(text.splitlines()[:3])


def add_header(rel: str, text: str) -> str:
    line = STYLE[pathlib.PurePosixPath(rel).suffix].format(HEADER)
    lines = text.splitlines(keepends=True)
    at = 0
    while at < len(lines) and at < 2 and (lines[at].startswith("#!") or re.match(r"#.*coding[:=]", lines[at])):
        at += 1
    return "".join(lines[:at]) + line + "\n" + "".join(lines[at:])


def main(argv: list[str]) -> int:
    fix = "--fix" in argv
    missing = []
    for rel in files():
        path = ROOT / rel
        text = path.read_text(encoding="utf-8")
        if has_header(text):
            continue
        if fix:
            path.write_text(add_header(rel, text), encoding="utf-8")
        missing.append(rel)
    if fix:
        print(f"header added to {len(missing)} file(s)")
        return 0
    if missing:
        print(f"{len(missing)} source file(s) without the TATHYA header (run: python scripts/check_headers.py --fix):")
        print("\n".join(f"  {m}" for m in missing))
        return 1
    print(f"all {len(files())} source files carry the TATHYA header ({OWNER_ID})")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
