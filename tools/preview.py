#!/usr/bin/env python3
"""Render local preview screenshots (desktop/mobile, light/dark) with Playwright."""
import functools
import http.server
import socketserver
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / ".preview"
OUT.mkdir(exist_ok=True)
PORT = 8137

handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(ROOT))
socketserver.TCPServer.allow_reuse_address = True
httpd = socketserver.TCPServer(("127.0.0.1", PORT), handler)
threading.Thread(target=httpd.serve_forever, daemon=True).start()

PAGES = [
    ("index.html", "home"),
    ("posts/can-dogs-eat-apples-safely.html", "post"),
    ("about.html", "about"),
    ("privacy.html", "privacy"),
]
VIEWPORTS = [("desk", 1440, 950), ("mob", 390, 844)]

with sync_playwright() as p:
    CHROME = "/workspace/.cache/ms-playwright/chromium-1255/chrome-linux64/chrome"
    browser = p.chromium.launch(executable_path=CHROME, args=["--no-sandbox"])
    for scheme in ("light", "dark"):
        for vp_name, w, h in VIEWPORTS:
            ctx = browser.new_context(
                viewport={"width": w, "height": h},
                color_scheme=scheme,
                device_scale_factor=2 if vp_name == "mob" else 1,
            )
            page = ctx.new_page()
            for path, name in PAGES:
                page.goto(f"http://127.0.0.1:{PORT}/{path}", wait_until="networkidle")
                page.wait_for_timeout(400)
                full = name in ("home", "post", "about")
                page.screenshot(
                    path=str(OUT / f"{name}-{vp_name}-{scheme}.png"),
                    full_page=full,
                )
            ctx.close()
    browser.close()

httpd.shutdown()
print("screenshots in", OUT)
for f in sorted(OUT.glob("*.png")):
    print(f.name, f.stat().st_size // 1024, "KB")
