#!/usr/bin/env python3
"""
Pre-flight check for the built site. Run after `python3 build.py`, before pushing.

    python3 tools/verify.py                 # check the files on disk
    python3 tools/verify.py --serve         # serve the folder and check over HTTP

Checks: every page 200s, internal links resolve, meta/canonical/OG present,
JSON-LD parses and carries the expected types, TL;DR and source links on posts,
robots.txt allows the AI crawlers, sitemap.xml and rss.xml parse.
"""

from __future__ import annotations

import json
import re
import sys
import threading
import urllib.parse
import urllib.request
from html.parser import HTMLParser
from pathlib import Path
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parent.parent
CONFIG = json.loads((ROOT / "site.config.json").read_text(encoding="utf-8"))
BASE = CONFIG["site_url"].rstrip("/")

PAGES = ["index.html", "about.html", "contact.html", "privacy.html", "disclaimer.html", "404.html"]
POSTS = sorted(p.name for p in (ROOT / "posts").glob("*.html"))

ok, bad = [], []


def check(cond, label, detail=""):
    (ok if cond else bad).append(label + ((" - " + detail) if detail and not cond else ""))
    return cond


class LinkCollector(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links, self.meta, self.scripts, self.ids = [], {}, [], set()
        self.title = ""
        self._in_title = False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "a" and a.get("href"):
            self.links.append(a["href"])
        elif tag == "meta":
            key = a.get("name") or a.get("property")
            if key:
                self.meta[key] = a.get("content", "")
        elif tag == "link" and a.get("rel") == "canonical":
            self.meta["canonical"] = a.get("href", "")
        elif tag == "link" and a.get("rel") == "icon":
            self.links.append(a.get("href", ""))
        elif tag == "script" and a.get("type") == "application/ld+json":
            self.scripts.append(a)
        elif tag == "title":
            self._in_title = True
        if a.get("id"):
            self.ids.add(a["id"])

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False

    def handle_data(self, data):
        if self._in_title:
            self.title += data


def jpeg_size(path: Path):
    """Width and height straight from the JPEG header, so verify stays dependency-free."""
    try:
        data = path.read_bytes()
    except OSError:
        return None
    i = 2
    while i + 9 < len(data):
        if data[i] != 0xFF:
            i += 1
            continue
        marker = data[i + 1]
        if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
            height = int.from_bytes(data[i + 5:i + 7], "big")
            width = int.from_bytes(data[i + 7:i + 9], "big")
            return width, height
        if marker in (0xD8, 0xD9) or 0xD0 <= marker <= 0xD7 or marker == 0x01:
            i += 2
            continue
        length = int.from_bytes(data[i + 2:i + 4], "big")
        if length < 2:
            return None
        i += 2 + length
    return None


def local_target(page: str, href: str) -> Path | None:
    if href.startswith(("http://", "https://", "mailto:", "tel:", "#", "prompt:")):
        return None
    path = href.split("#")[0]
    if not path:
        return None
    base = (ROOT / page).parent
    return (base / path).resolve()


def main() -> int:
    pages = PAGES + ["posts/" + p for p in POSTS]
    html_files = {p: (ROOT / p) for p in pages if (ROOT / p).exists()}
    check(len(html_files) == len(pages), "all expected pages exist",
          "missing: " + ", ".join(set(pages) - set(html_files)))

    total_ld = 0
    for page, path in html_files.items():
        text = path.read_text(encoding="utf-8")
        lc = LinkCollector()
        lc.feed(text)

        check(bool(lc.title.strip()), f"{page}: <title>", lc.title)
        check(len(lc.meta.get("description", "")) >= 50, f"{page}: meta description")
        if page != "404.html":
            check(len(lc.meta.get("description", "")) <= 165,
                  f"{page}: meta description length", str(len(lc.meta.get("description", ""))))
        check(lc.meta.get("canonical", "").startswith(BASE), f"{page}: canonical on site URL",
              lc.meta.get("canonical", ""))
        for prop in ("og:title", "og:description", "og:image", "og:url", "og:type"):
            check(prop in lc.meta, f"{page}: {prop}")
        check(lc.meta.get("twitter:card") == "summary_large_image", f"{page}: twitter card")

        for href in lc.links:
            if page == "404.html":
                # served from the domain root for any missing path, so links must be absolute
                site_path = urllib.parse.urlparse(BASE).path.rstrip("/")
                absolute = href.startswith(BASE) or (
                    href.startswith(site_path + "/") if site_path else href.startswith("/")
                )
                check(absolute, f"{page}: absolute link -> {href}")
                continue
            target = local_target(page, href)
            if target is None:
                continue
            check(target.exists(), f"{page}: link resolves -> {href}")
            if "#" in href and target.suffix == ".html":
                frag = href.split("#", 1)[1]
                if frag and target.exists():
                    tgt = LinkCollector()
                    tgt.feed(target.read_text(encoding="utf-8"))
                    check(frag in tgt.ids, f"{page}: anchor exists -> {href}")

        scripts = re.findall(
            r'<script type="application/ld\+json">(.*?)</script>', text, flags=re.S
        )
        types = []
        for raw in scripts:
            total_ld += 1
            try:
                data = json.loads(raw)
            except json.JSONDecodeError as exc:
                check(False, f"{page}: JSON-LD parses", str(exc))
                continue
            types.append(data.get("@type"))
        if page != "404.html":
            check(bool(types), f"{page}: JSON-LD present")

        if page.startswith("posts/"):
            need = {"Article", "FAQPage", "BreadcrumbList"}
            check(need.issubset(set(types)), f"{page}: JSON-LD types {sorted(need)}",
                  str(types))
            check('class="tldr"' in text, f"{page}: TL;DR box")
            check(text.count("<li>") >= 3, f"{page}: TL;DR items")
            check('class="post-sources"' in text, f"{page}: sources section")
            check(text.count("https://") >= 10, f"{page}: outbound source links")
            check(re.search(r"<time datetime=\"\d{4}-\d{2}-\d{2}\"", text) is not None,
                  f"{page}: published date markup")
            check("<table" in text, f"{page}: data table")
            check('class="post-hero"' in text, f"{page}: hero image")
            figures = re.findall(r'<figure class="figure[^"]*" id="(figure-\d+)"', text)
            check(len(figures) >= 2, f"{page}: at least 2 figures", str(figures))
            check(len(figures) == len(set(figures)), f"{page}: figure ids unique", str(figures))
            # a photo is a caption and a credit, not a numbered figure: the numbers run
            # 1, 2, 3, 4 over the infographics alone, in document order
            fig_nums = [int(f.rsplit("-", 1)[1]) for f in figures]
            check(fig_nums == list(range(1, len(fig_nums) + 1)),
                  f"{page}: figures numbered 1..N in order", str(fig_nums))
            photo_ids = re.findall(r'<figure class="figure figure--photo" id="(photo-\d+)"', text)
            check(len(photo_ids) == len(set(photo_ids)), f"{page}: photo ids unique",
                  str(photo_ids))
            check('fig-label' not in text, f"{page}: no figure label on a photo")
            # the visual floor: three photographs (hero included) and two infographics
            photo_figs = len(re.findall(r'<figure class="figure figure--photo"', text))
            info_figs = len(re.findall(r'<figure class="figure" id="figure-\d+"', text))
            photos = photo_figs + (1 if 'class="post-hero"' in text else 0)
            check(photos >= 3, f"{page}: at least 3 photos, hero included", str(photos))
            check(info_figs >= 2, f"{page}: at least 2 infographics", str(info_figs))
            # US-first units: never a metric-first pair such as "10 kg / 22 lb"
            check(" kg / " not in text, f"{page}: units lead with lb, oz, cups, °F",
                  "metric-first unit pair found")
            # the summary carousel at the end of the guide: 4-5 cards, a save and
            # share bar, and the images actually on disk at 1080 x 1080
            check('class="post-cards"' in text, f"{page}: summary carousel")
            cards = re.findall(r'<figure class="card"', text)
            check(4 <= len(cards) <= 5, f"{page}: 4-5 summary cards", str(len(cards)))
            for marker in ("data-save", "data-share", "data-copy", "data-pin", "data-count-current"):
                check(marker in text, f"{page}: carousel has {marker}")
            slug = page[len("posts/"):-len(".html")]
            for i in range(1, len(cards) + 1):
                jpg = ROOT / "assets" / "carousel" / slug / ("slide-%d.jpg" % i)
                webp = ROOT / "assets" / "carousel" / slug / ("slide-%d.webp" % i)
                check(jpg.exists(), f"{page}: card image {i} (jpg)")
                check(webp.exists(), f"{page}: card image {i} (webp)")
                if jpg.exists():
                    check(jpeg_size(jpg) == (1080, 1080), f"{page}: card {i} is 1080x1080",
                          str(jpeg_size(jpg)))

        # every image carries alt text and an intrinsic box, so nothing jumps or goes unnamed
        for tag in re.findall(r"<img\b[^>]*>", text):
            check(" alt=" in tag, f"{page}: img has alt")
            if "width=" in tag or "loading=" in tag:
                check(" width=" in tag and " height=" in tag, f"{page}: img has width/height", tag[:80])

    # machine-readable files
    robots = (ROOT / "robots.txt").read_text(encoding="utf-8")
    for bot in ("GPTBot", "OAI-SearchBot", "ClaudeBot", "PerplexityBot", "Google-Extended"):
        check(re.search(rf"User-agent: {bot}\s*\nAllow: /", robots) is not None,
              f"robots.txt allows {bot}")
    check("Sitemap: %s/sitemap.xml" % BASE in robots, "robots.txt points at the sitemap")

    sm = ElementTree.parse(ROOT / "sitemap.xml").getroot()
    locs = [e.text for e in sm.iter("{http://www.sitemaps.org/schemas/sitemap/0.9}loc")]
    check(len(locs) >= len(POSTS) + 5, "sitemap lists every page", str(locs))
    check(all(u.startswith(BASE) for u in locs), "sitemap URLs on site URL")

    rss = ElementTree.parse(ROOT / "rss.xml").getroot()
    check(len(list(rss.iter("item"))) == len(POSTS), "rss has one item per post")

    llms = (ROOT / "llms.txt").read_text(encoding="utf-8")
    check(llms.startswith("# "), "llms.txt starts with the site name")
    check("## Guides" in llms, "llms.txt has a guides section")
    for post in POSTS:
        check(post[:-5] in llms, f"llms.txt links {post}")

    check((ROOT / "ads.txt").exists(), "ads.txt exists")
    check((ROOT / ".nojekyll").exists(), ".nojekyll exists")

    # optional live check
    if "--serve" in sys.argv:
        import functools
        import http.server
        import socketserver

        handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(ROOT))
        socketserver.TCPServer.allow_reuse_address = True
        httpd = socketserver.TCPServer(("127.0.0.1", 8123), handler)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        urls = ["/", "/llms.txt", "/robots.txt", "/sitemap.xml", "/rss.xml", "/ads.txt"] + [
            "/" + p for p in pages
        ]
        for u in urls:
            try:
                with urllib.request.urlopen("http://127.0.0.1:8123" + u, timeout=5) as r:
                    check(r.status == 200, f"HTTP 200 {u}", str(r.status))
            except Exception as exc:  # noqa: BLE001
                check(False, f"HTTP 200 {u}", str(exc))
        httpd.shutdown()

    print("PASS %d / FAIL %d, JSON-LD blocks: %d" % (len(ok), len(bad), total_ld))
    for item in bad:
        print("  FAIL  " + item)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
