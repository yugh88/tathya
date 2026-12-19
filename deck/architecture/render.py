# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""Render tathya_architecture.excalidraw to architecture.png with Excalidraw's own exporter, in headless Chromium.

Needs a folder where `npm install @excalidraw/utils@0.1.10` was run (not part of the repo):
    backend/.venv/bin/python deck/architecture/render.py /path/to/that/folder
"""
from __future__ import annotations

import base64
import functools
import http.server
import shutil
import sys
import tempfile
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

HERE = Path(__file__).parent


def main(npm_dir: str) -> None:
    lib = Path(npm_dir) / "node_modules/@excalidraw/utils/dist/prod"
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for f in ("render.html", "tathya_architecture.excalidraw"):
            shutil.copy(HERE / f, root / f)
        (root / "lib").symlink_to(lib)
        handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(root))
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{srv.server_address[1]}/render.html?lib=./lib/index.js"
        with sync_playwright() as p:
            b = p.chromium.launch()
            pg = b.new_page()
            errors: list[str] = []
            pg.on("pageerror", lambda e: errors.append(str(e)))
            pg.goto(url)
            pg.wait_for_function("window.PNG || false", timeout=120000)
            png = base64.b64decode(pg.evaluate("window.PNG"))
            b.close()
        srv.shutdown()
    if errors:
        print("page errors:", errors[:3])
    (HERE / "architecture.png").write_bytes(png)
    print(f"wrote {HERE / 'architecture.png'} ({len(png) // 1024} KB)")


if __name__ == "__main__":
    main(sys.argv[1])
