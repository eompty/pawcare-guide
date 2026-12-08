#!/usr/bin/env python3
"""Measure the sticky header at phone widths and save screenshots of it.

    python3 tools/headcheck.py

For each page and width it prints the header height, the right edge of the last
header child versus the viewport (must be <= innerWidth - 12), whether the page
scrolls sideways, and whether any header child is clipped by the viewport.
Screenshots of the header band go to .preview/head-*.png.
"""
import functools
import http.server
import json
import socketserver
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / ".preview"
OUT.mkdir(exist_ok=True)
PORT = 8138

handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(ROOT))
socketserver.TCPServer.allow_reuse_address = True
httpd = socketserver.TCPServer(("127.0.0.1", PORT), handler)
threading.Thread(target=httpd.serve_forever, daemon=True).start()

PAGES = ["index.html", "posts/can-dogs-eat-apples-safely.html", "about.html",
         "contact.html", "privacy.html", "disclaimer.html", "404.html"]
WIDTHS = [320, 360, 375, 390, 414, 430, 440, 480, 520, 600, 640, 700, 768]

JS = """() => {
  const head = document.querySelector('header.site-head');
  const r = head.getBoundingClientRect();
  const kids = [...head.querySelectorAll('.brand, .site-nav a, .theme-toggle')].map(el => {
    const b = el.getBoundingClientRect();
    const cs = getComputedStyle(el);
    return {
      label: (el.textContent || el.getAttribute('aria-label') || '').trim() || el.className,
      display: cs.display,
      left: +b.left.toFixed(1), right: +b.right.toFixed(1),
      w: +b.width.toFixed(1), h: +b.height.toFixed(1),
      clipped: b.right > window.innerWidth + 0.5 || b.left < -0.5
    };
  });
  const visible = kids.filter(k => k.display !== 'none');
  const last = kids[kids.length - 1];
  return {
    vw: window.innerWidth,
    headLeft: +r.left.toFixed(1), headRight: +r.right.toFixed(1), headH: +r.height.toFixed(1),
    lastRight: last.right,
    margin: +(window.innerWidth - last.right).toFixed(1),
    docScrollW: document.documentElement.scrollWidth,
    sideways: document.documentElement.scrollWidth > window.innerWidth + 1,
    clippedCount: visible.filter(k => k.clipped).length,
    kids
  };
}"""

with sync_playwright() as p:
    try:
        browser = p.chromium.launch(args=["--no-sandbox"])
    except Exception:
        # A build box that only has the headless shell installed.
        shell = Path("/workspace/.cache/ms-playwright/chromium_headless_shell-1255"
                     "/chrome-headless-shell-linux64/chrome-headless-shell")
        browser = p.chromium.launch(executable_path=str(shell), args=["--no-sandbox"])
    report = []
    for width in WIDTHS:
        ctx = browser.new_context(
            viewport={"width": width, "height": 844},
            device_scale_factor=2,
            is_mobile=True,
            has_touch=True,
            color_scheme="light",
            user_agent=("Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) "
                        "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.5 Mobile/15E148 Safari/604.1"),
        )
        page = ctx.new_page()
        for path in PAGES:
            page.goto(f"http://127.0.0.1:{PORT}/{path}", wait_until="networkidle")
            page.wait_for_timeout(250)
            m = page.evaluate(JS)
            m["page"] = path
            m["width"] = width
            report.append(m)
            if path in ("index.html", "posts/can-dogs-eat-apples-safely.html"):
                name = path.split("/")[-1].replace(".html", "")
                head_h = max(m["headH"], 60)
                page.screenshot(path=str(OUT / f"head-{name}-{width}.png"),
                                clip={"x": 0, "y": 0, "width": width, "height": head_h + 2})
        ctx.close()
    browser.close()

httpd.shutdown()

fail = 0
for m in report:
    ok = (m["margin"] >= 12 and not m["sideways"] and m["clippedCount"] == 0)
    if not ok:
        fail += 1
    print(f"{m['width']:>4} {m['page']:<40} margin={m['margin']:>7} "
          f"headH={m['headH']:>6} clipped={m['clippedCount']} sideways={m['sideways']} "
          f"{'OK' if ok else 'FAIL'}")
    if not ok:
        for k in m["kids"]:
            print("       ", json.dumps(k, ensure_ascii=False))
print("failures:", fail, "of", len(report))
