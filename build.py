#!/usr/bin/env python3
"""
PawCare Guide - tiny static site generator.

Reads Markdown from posts/ and pages/, and writes the whole static site:
  index.html, about.html, posts/<slug>.html, sitemap.xml, rss.xml,
  llms.txt, llms-full.txt

Usage:
    python3 build.py            # build into this folder
    python3 build.py --serve    # build, then preview at http://localhost:8000

Adding a post:
    1. drop posts/<slug>.md with the front matter shown in posts/*.md
    2. python3 build.py
    3. git add -A && git commit -m "post: <slug>" && git push

No third-party Python packages are required. Pillow is optional and is only
used to draw the Open Graph card image for each post.
"""

from __future__ import annotations

import hashlib
import html
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent
CONFIG_PATH = ROOT / "site.config.json"
GITHUB_PAGES_HOST = ".github.io"

# Every editable site-wide value lives in site.config.json. To move the site to
# a custom domain, change one line there:
#     "site_url": "https://eomblog.com"
# then rebuild. Canonicals, Open Graph URLs, JSON-LD @ids, sitemap.xml,
# robots.txt, rss.xml, llms.txt and the CNAME file all follow that value.
DEFAULT_CONFIG = {
    "site_url": "https://eompty.github.io/pawcare-guide",
    "name": "PawCare Guide",
    "short_name": "PawCare",
    "tagline": "Evidence-first dog and cat care, in plain English.",
    "description": (
        "Short, source-cited guides to dog and cat nutrition, behavior and "
        "preventive health. Every answer is in the first three lines, with links "
        "to ASPCA, AVMA, Merck Veterinary Manual and WSAVA guidance."
    ),
    "author": "PawCare Guide Editorial",
    "email": "eompty@users.noreply.github.com",
    "lang": "en",
    "locale": "en_US",
    "published": "2026-12-05",
}


def load_config() -> dict:
    config = dict(DEFAULT_CONFIG)
    if CONFIG_PATH.exists():
        config.update(json.loads(CONFIG_PATH.read_text(encoding="utf-8")))
    config["base_url"] = config["site_url"].rstrip("/")
    config["host"] = urlparse(config["base_url"]).netloc
    config["path_prefix"] = urlparse(config["base_url"]).path.rstrip("/")
    return config


SITE = load_config()
PATH_PREFIX = SITE["path_prefix"]  # "" on a custom domain, "/pawcare-guide" on github.io
HOST = SITE["host"]


def asset_version(name: str) -> str:
    """Short content hash, so a stylesheet change is never hidden by a cached copy."""
    path = ROOT / "assets" / name
    if not path.exists():
        return "1"
    return hashlib.md5(path.read_bytes()).hexdigest()[:8]

MONTHS = [
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
]

# --------------------------------------------------------------------------
# small helpers
# --------------------------------------------------------------------------


def url(path: str = "") -> str:
    """Absolute site URL for a site-relative path."""
    if path in ("", "/", "index.html"):
        return SITE["base_url"] + "/"
    return SITE["base_url"] + "/" + path.lstrip("/")


def slugify(text: str) -> str:
    text = text.lower().strip()
    text = re.sub(r"[^a-z0-9]+", "-", text)
    return text.strip("-")


def human_date(iso: str) -> str:
    try:
        d = datetime.strptime(iso, "%Y-%m-%d")
    except ValueError:
        return iso
    return f"{MONTHS[d.month - 1]} {d.day}, {d.year}"


def iso_date(iso: str) -> str:
    """2026-12-05 -> 2026-12-05T09:00:00-08:00 (stable, deterministic)."""
    return f"{iso}T09:00:00-08:00"


def fill(template: str, **values: str) -> str:
    out = template
    for key, val in values.items():
        out = out.replace("{{" + key + "}}", val)
    return out


def esc(text: str) -> str:
    return html.escape(text, quote=True)


def strip_tags(fragment: str) -> str:
    text = re.sub(r"<[^>]+>", " ", fragment)
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


# --------------------------------------------------------------------------
# markdown (the small subset this site uses)
# --------------------------------------------------------------------------

CODE_SPAN = re.compile(r"`([^`]+)`")


def inline(text: str) -> str:
    """Inline markdown: code, images, links, bold, italic. Text is escaped."""
    codes: list[str] = []

    def stash(match: re.Match) -> str:
        codes.append(html.escape(match.group(1), quote=False))
        return "\x00%d\x00" % (len(codes) - 1)

    text = CODE_SPAN.sub(stash, text)
    text = html.escape(text, quote=False)
    # typographic punctuation, applied before any tags are inserted
    text = text.replace("'", "\u2019")
    if '"' in text:
        out, opening = [], True
        for ch in text:
            if ch == '"':
                out.append("\u201c" if opening else "\u201d")
                opening = not opening
            else:
                out.append(ch)
        text = "".join(out)
    text = re.sub(r"\s-\s", " \u2013 ", text)
    text = re.sub(r"\s\u2014\s", " \u2014 ", text)
    text = re.sub(
        r"!\[([^\]]*)\]\(([^)\s]+)\)",
        r'<img src="\2" alt="\1" loading="lazy" decoding="async">',
        text,
    )
    text = re.sub(
        r"\[([^\]]+)\]\(([^)\s]+)\)",
        lambda m: '<a href="%s">%s</a>' % (m.group(2), m.group(1)),
        text,
    )
    text = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"(?<![\w*])\*([^*\n]+)\*(?![\w*])", r"<em>\1</em>", text)
    for idx, code in enumerate(codes):
        text = text.replace("\x00%d\x00" % idx, "<code>%s</code>" % code)
    return text


LIST_RE = re.compile(r"^(\s*)([-*+]|\d+[.)])\s+(.*)$")
HEAD_RE = re.compile(r"^(#{1,6})\s+(.*)$")
HR_RE = re.compile(r"^(\-{3,}|\*{3,}|_{3,})$")
TABLE_SEP_RE = re.compile(r"^\|?[\s:\-|]+\|[\s:\-|]*$")


def _row(line: str) -> list[str]:
    line = line.strip()
    if line.startswith("|"):
        line = line[1:]
    if line.endswith("|"):
        line = line[:-1]
    return [cell.strip() for cell in line.split("|")]


def md_to_html(md: str, heading_offset: int = 0) -> str:
    lines = md.replace("\r\n", "\n").split("\n")
    out: list[str] = []
    i, n = 0, len(lines)

    while i < n:
        line = lines[i]
        stripped = line.strip()

        if not stripped:
            i += 1
            continue

        # fenced code
        if stripped.startswith("```"):
            lang = stripped[3:].strip()
            i += 1
            buf = []
            while i < n and not lines[i].strip().startswith("```"):
                buf.append(lines[i])
                i += 1
            i += 1
            out.append(
                '<pre><code class="language-%s">%s</code></pre>'
                % (esc(lang), html.escape("\n".join(buf)))
            )
            continue

        # ::: note | Title ... :::
        if stripped.startswith(":::"):
            head = stripped.strip(":").strip()
            kind, _, title = head.partition("|")
            kind = kind.strip() or "note"
            i += 1
            buf = []
            while i < n and not lines[i].strip().startswith(":::"):
                buf.append(lines[i])
                i += 1
            i += 1
            body = md_to_html("\n".join(buf), heading_offset)
            cap = (
                '<p class="callout-title">%s</p>' % inline(title.strip())
                if title.strip()
                else ""
            )
            out.append(
                '<aside class="callout callout-%s">%s%s</aside>' % (kind, cap, body)
            )
            continue

        # headings
        m = HEAD_RE.match(line)
        if m:
            level = min(len(m.group(1)) + heading_offset, 6)
            text = m.group(2).strip()
            hid = slugify(re.sub(r"[*`\[\]()]", "", text))
            out.append('<h%d id="%s">%s</h%d>' % (level, hid, inline(text), level))
            i += 1
            continue

        # horizontal rule
        if HR_RE.match(stripped):
            out.append("<hr>")
            i += 1
            continue

        # table
        if (
            "|" in stripped
            and i + 1 < n
            and TABLE_SEP_RE.match(lines[i + 1].strip())
            and "-" in lines[i + 1]
        ):
            head_cells = _row(line)
            i += 2
            rows = []
            while i < n and lines[i].strip() and "|" in lines[i]:
                rows.append(_row(lines[i]))
                i += 1
            thead = "".join("<th>%s</th>" % inline(c) for c in head_cells)
            body_rows = []
            for r in rows:
                cells = r + [""] * (len(head_cells) - len(r))
                body_rows.append(
                    "<tr>%s</tr>" % "".join("<td>%s</td>" % inline(c) for c in cells)
                )
            out.append(
                '<div class="table-wrap"><table><thead><tr>%s</tr></thead>'
                "<tbody>%s</tbody></table></div>" % (thead, "".join(body_rows))
            )
            continue

        # lists
        if LIST_RE.match(line):
            ordered = bool(re.match(r"^\s*\d+[.)]\s+", line))
            tag = "ol" if ordered else "ul"
            items: list[str] = []
            last_index = 0
            while i < n and LIST_RE.match(lines[i]):
                lm = LIST_RE.match(lines[i])
                indent = len(lm.group(1))
                content = lm.group(3)
                i += 1
                # continuation lines (indented, not a new item)
                while (
                    i < n
                    and lines[i].strip()
                    and not LIST_RE.match(lines[i])
                    and lines[i].startswith("  ")
                ):
                    content += " " + lines[i].strip()
                    i += 1
                if indent >= 2 and items:
                    # one level of nesting
                    items.append(
                        '<li class="nested">%s</li>' % inline(content)
                    )
                else:
                    items.append("<li>%s</li>" % inline(content))
                last_index += 1
            out.append("<%s>%s</%s>" % (tag, "".join(items), tag))
            continue

        # blockquote
        if stripped.startswith(">"):
            buf = []
            while i < n and lines[i].strip().startswith(">"):
                buf.append(lines[i].strip()[1:].strip())
                i += 1
            out.append("<blockquote>%s</blockquote>" % md_to_html("\n".join(buf)))
            continue

        # raw html block
        if stripped.startswith("<"):
            buf = [line]
            i += 1
            while i < n and lines[i].strip() and not lines[i].strip().startswith("<"):
                buf.append(lines[i])
                i += 1
            out.append("\n".join(buf))
            continue

        # paragraph
        buf = [stripped]
        i += 1
        while i < n:
            nxt = lines[i]
            s = nxt.strip()
            if not s:
                break
            if (
                HEAD_RE.match(nxt)
                or s.startswith("```")
                or s.startswith(":::")
                or s.startswith(">")
                or LIST_RE.match(nxt)
                or HR_RE.match(s)
                or (s.startswith("<"))
            ):
                break
            if "|" in s and i + 1 < n and TABLE_SEP_RE.match(lines[i + 1].strip()):
                break
            buf.append(s)
            i += 1
        out.append("<p>%s</p>" % inline(" ".join(buf)))

    return "\n".join(out)


# --------------------------------------------------------------------------
# front matter
# --------------------------------------------------------------------------


def parse_front_matter(text: str) -> tuple[dict, str]:
    if not text.startswith("---"):
        return {}, text
    parts = text.split("\n")
    meta: dict = {}
    key_list: str | None = None
    end = 0
    for idx in range(1, len(parts)):
        line = parts[idx]
        if line.strip() == "---":
            end = idx
            break
        if not line.strip():
            continue
        if line.lstrip().startswith("- ") and key_list:
            meta.setdefault(key_list, []).append(line.lstrip()[2:].strip())
            continue
        m = re.match(r"^([A-Za-z_][\w-]*):\s*(.*)$", line)
        if m:
            key, val = m.group(1), m.group(2).strip()
            if val == "":
                key_list = key
                meta[key] = []
            else:
                key_list = None
                if (val.startswith('"') and val.endswith('"')) or (
                    val.startswith("'") and val.endswith("'")
                ):
                    val = val[1:-1]
                meta[key] = val
    return meta, "\n".join(parts[end + 1:])


# --------------------------------------------------------------------------
# content loading
# --------------------------------------------------------------------------


def load_posts() -> list[dict]:
    posts = []
    for path in sorted((ROOT / "posts").glob("*.md")):
        meta, body = parse_front_matter(path.read_text(encoding="utf-8"))
        slug = meta.get("slug") or path.stem

        tldr = meta.get("tldr") or []
        sources = []
        for raw in meta.get("sources") or []:
            label, _, link = raw.partition("|")
            sources.append({"label": label.strip(), "url": link.strip()})

        faq = []
        faq_match = re.search(
            r"^##\s+(?:Frequently asked questions|FAQ)\s*$(.*?)(?=^##\s|\Z)",
            body,
            flags=re.M | re.S | re.I,
        )
        if faq_match:
            section = faq_match.group(1)
            chunks = re.split(r"^###\s+", section, flags=re.M)[1:]
            for chunk in chunks:
                q, _, a = chunk.partition("\n")
                answer_html = md_to_html(a.strip())
                faq.append(
                    {
                        "q": strip_tags(inline(q.strip())),
                        "a_html": answer_html,
                        "a_text": strip_tags(answer_html),
                    }
                )

        # the FAQ is rendered once, as the accordion, so drop it from the body
        body_without_faq = body
        if faq_match:
            body_without_faq = body[: faq_match.start()] + body[faq_match.end():]
        rendered = md_to_html(body_without_faq)

        toc = [
            (m.group(1), strip_tags(m.group(2)))
            for m in re.finditer(r'<h2 id="([^"]+)">(.*?)</h2>', rendered)
        ]

        posts.append(
            {
                "slug": slug,
                "path": path,
                "title": meta.get("title", slug),
                "description": meta.get("description", ""),
                "date": meta.get("date", SITE["published"]),
                "updated": meta.get("updated", meta.get("date", SITE["published"])),
                "category": meta.get("category", "Care"),
                "tags": [t.strip() for t in (meta.get("tags") or "").split(",") if t.strip()],
                "reading": meta.get("reading", ""),
                "tldr": tldr,
                "sources": sources,
                "body_md": body,
                "html": rendered,
                "faq": faq,
                "toc": toc,
                "og_image": meta.get("og_image", ""),
                "hero_image": meta.get("hero_image", ""),
                "image_alt": meta.get("image_alt", ""),
            }
        )
    posts.sort(key=lambda p: p["date"], reverse=True)
    return posts


# --------------------------------------------------------------------------
# shared chrome
# --------------------------------------------------------------------------

PAW = (
    '<svg class="paw" viewBox="0 0 24 24" aria-hidden="true" focusable="false">'
    '<path d="M7.2 10.4c1.1-.5 1.7-1.9 1.4-3.3C8.3 5.8 7.2 4.8 6 5'
    'c-1.1.2-1.8 1.5-1.6 2.9.2 1.3 1.1 2.3 2.2 2.5.2 0 .4 0 .6 0Z"'
    ' fill="currentColor"/><path d="M12 8.6c1.1 0 2-1.2 2-2.7S13.1 3.2 12 3.2'
    's-2 1.2-2 2.7 1 2.7 2 2.7Z" fill="currentColor"/>'
    '<path d="M16.8 10.4c.2 0 .4 0 .6 0 1.1-.2 2-1.2 2.2-2.5'
    'C19.8 6.5 19.1 5.2 18 5c-1.2-.2-2.3.8-2.6 2.1-.3 1.4.3 2.8 1.4 3.3Z"'
    ' fill="currentColor"/><path d="M12 11.6c-2.9 0-5.2 2.4-5.6 5.3'
    '-.2 1.4.8 2.6 2.2 2.6.9 0 1.7-.5 2.4-.9.6-.3 1.2-.5 1.9-.5'
    's1.3.2 1.9.5c.7.4 1.5.9 2.4.9 1.4 0 2.4-1.2 2.2-2.6'
    '-.4-2.9-2.7-5.3-5.6-5.3Z" fill="currentColor"/></svg>'
)

HEADER = """
<header class="site-head">
  <div class="wrap head-inner">
    <a class="brand" href="{{home}}">
      <span class="brand-mark">{{paw}}</span>
      <span class="brand-text"><strong>{{name}}</strong><em>{{tagline}}</em></span>
    </a>
    <nav class="site-nav" aria-label="Main">
      <a href="{{home}}#guides">Guides</a>
      <a href="{{home}}#topics">Topics</a>
      <a href="{{about}}">About</a>
      <a href="{{rss}}">RSS</a>
      <button class="theme-toggle" type="button" id="themeToggle" aria-label="Switch colour theme" title="Switch colour theme">
        <span class="theme-icon" aria-hidden="true"></span>
      </button>
    </nav>
  </div>
</header>
"""

FOOTER = """
<footer class="site-foot">
  <div class="wrap foot-inner">
    <div class="foot-brand">
      <span class="brand-mark">{{paw}}</span><strong>{{name}}</strong>
      <p>Independent, source-cited pet care notes. Written and edited by {{author}}.</p>
    </div>
    <nav aria-label="Footer">
      <a href="{{home}}">Home</a>
      <a href="{{about}}">About</a>
      <a href="{{contact}}">Contact</a>
      <a href="{{privacy}}">Privacy Policy</a>
      <a href="{{disclaimer}}">Disclaimer</a>
      <a href="{{rss}}">RSS</a>
      <a href="{{sitemap}}">Sitemap</a>
    </nav>
    <p class="foot-legal">
      Educational content only, not veterinary advice. For a diagnosis or a treatment
      plan, see your veterinarian, and call an emergency clinic or a poison hotline
      (ASPCA Animal Poison Control, (888) 426-4435) if you suspect poisoning.
      &copy; {{year}} {{name}}. All rights reserved.
    </p>
  </div>
</footer>
"""


def shell(
    *,
    title: str,
    description: str,
    canonical: str,
    body: str,
    prefix: str = "",
    og_type: str = "website",
    og_image: str | None = None,
    head_extra: str = "",
    body_class: str = "",
    noindex: bool = False,
) -> str:
    og_image = og_image or url("assets/og/pawcare-guide.png")
    head = """
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>{{title}}</title>
    <meta name="description" content="{{desc}}">
    <link rel="canonical" href="{{canonical}}">
    <meta name="robots" content="{{robots}}">
    <meta name="author" content="{{author}}">
    <meta name="theme-color" content="#f7f3ec" media="(prefers-color-scheme: light)">
    <meta name="theme-color" content="#12110f" media="(prefers-color-scheme: dark)">

    <meta property="og:type" content="{{ogtype}}">
    <meta property="og:site_name" content="{{site}}">
    <meta property="og:locale" content="{{locale}}">
    <meta property="og:title" content="{{title}}">
    <meta property="og:description" content="{{desc}}">
    <meta property="og:url" content="{{canonical}}">
    <meta property="og:image" content="{{ogimage}}">
    <meta property="og:image:width" content="1200">
    <meta property="og:image:height" content="630">
    <meta property="og:image:alt" content="{{site}} - {{desc}}">
    <meta name="twitter:card" content="summary_large_image">
    <meta name="twitter:title" content="{{title}}">
    <meta name="twitter:description" content="{{desc}}">
    <meta name="twitter:image" content="{{ogimage}}">

    <link rel="icon" href="{{prefix}}favicon.svg" type="image/svg+xml">
    <link rel="apple-touch-icon" href="{{prefix}}assets/apple-touch-icon.png">
    <link rel="alternate" type="application/rss+xml" title="{{site}}" href="{{rss}}">
    <link rel="preconnect" href="https://fonts.googleapis.com">
    <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
    <link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Fraunces:opsz,wght@9..144,500;9..144,600;9..144,700&family=Inter:wght@400;500;600&display=swap">
    <link rel="stylesheet" href="{{prefix}}assets/style.css?v={{cssv}}">
    <script>
      (function () {
        try {
          var saved = localStorage.getItem("pcg-theme");
          if (saved) document.documentElement.setAttribute("data-theme", saved);
        } catch (e) {}
      })();
    </script>
    {{head_extra}}
"""
    head = fill(
        head,
        title=esc(title),
        desc=esc(description),
        canonical=canonical,
        author=esc(SITE["author"]),
        ogtype=og_type,
        site=esc(SITE["name"]),
        locale=SITE["locale"],
        ogimage=og_image,
        prefix=prefix,
        rss=url("rss.xml"),
        cssv=asset_version("style.css"),
        head_extra=head_extra,
        robots=(
            "noindex, follow"
            if noindex
            else "index, follow, max-snippet:-1, max-image-preview:large, max-video-preview:-1"
        ),
    )
    header = fill(
        HEADER,
        home=prefix + "index.html",
        about=prefix + "about.html",
        rss=url("rss.xml"),
        name=esc(SITE["name"]),
        tagline=esc(SITE["tagline"]),
        paw=PAW,
    )
    footer = fill(
        FOOTER,
        home=prefix + "index.html",
        about=prefix + "about.html",
        contact=prefix + "contact.html",
        privacy=prefix + "privacy.html",
        disclaimer=prefix + "disclaimer.html",
        rss=url("rss.xml"),
        sitemap=url("sitemap.xml"),
        llms=url("llms.txt"),
        name=esc(SITE["name"]),
        author=esc(SITE["author"]),
        paw=PAW,
        year=str(datetime.now().year),
    )
    return (
        "<!doctype html>\n<html lang=\"%s\">\n<head>%s</head>\n"
        "<body class=\"%s\">\n%s\n<main id=\"main\">\n%s\n</main>\n%s\n"
        '<script src="%sassets/main.js?v=%s" defer></script>\n</body>\n</html>\n'
        % (SITE["lang"], head, body_class, header, body, footer, prefix, asset_version("main.js"))
    )


def jsonld(data: dict | list) -> str:
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    return '<script type="application/ld+json">%s</script>' % payload


# --------------------------------------------------------------------------
# pages
# --------------------------------------------------------------------------


def card(post: dict) -> str:
    excerpt = post["tldr"][0] if post["tldr"] else post["description"]
    return """
    <article class="card" data-category="{{cat}}">
      <a class="card-link" href="posts/{{slug}}.html">
        <span class="card-kicker">{{cat}}</span>
        <h3 class="card-title">{{title}}</h3>
        <p class="card-excerpt">{{excerpt}}</p>
        <span class="card-meta">{{read}} min read &middot; {{date}}</span>
      </a>
    </article>""".replace("{{cat}}", esc(post["category"])).replace(
        "{{slug}}", post["slug"]
    ).replace("{{title}}", esc(post["title"])).replace(
        "{{excerpt}}", esc(excerpt)
    ).replace("{{read}}", esc(post["reading"] or "5")).replace(
        "{{date}}", human_date(post["date"])
    )


def build_index(posts: list[dict]) -> str:
    featured = posts[0]
    categories = sorted({p["category"] for p in posts})
    chips = ['<button class="chip is-active" type="button" data-filter="all">All guides</button>']
    for cat in categories:
        chips.append(
            '<button class="chip" type="button" data-filter="%s">%s</button>'
            % (esc(cat), esc(cat))
        )

    cards = "\n".join(card(p) for p in posts)
    topics_html = "\n".join(
        '<li><span class="topic-name">%s</span><span class="topic-count">%d guide%s</span></li>'
        % (esc(cat), sum(1 for p in posts if p["category"] == cat),
           "" if sum(1 for p in posts if p["category"] == cat) == 1 else "s")
        for cat in categories
    )

    website = {
        "@context": "https://schema.org",
        "@type": "WebSite",
        "@id": url() + "#website",
        "url": url(),
        "name": SITE["name"],
        "description": SITE["description"],
        "inLanguage": "en",
        "publisher": {"@id": url("#organization")},
    }
    organization = {
        "@context": "https://schema.org",
        "@type": "Organization",
        "@id": url("#organization"),
        "name": SITE["name"],
        "url": url(),
        "logo": {
            "@type": "ImageObject",
            "url": url("assets/og/pawcare-guide.png"),
            "width": 1200,
            "height": 630,
        },
        "description": SITE["description"],
        "sameAs": ["https://github.com/eompty"],
    }
    item_list = {
        "@context": "https://schema.org",
        "@type": "ItemList",
        "name": "Pet care guides",
        "itemListElement": [
            {
                "@type": "ListItem",
                "position": idx + 1,
                "url": url("posts/%s.html" % p["slug"]),
                "name": p["title"],
            }
            for idx, p in enumerate(posts)
        ],
    }

    body = f"""
<section class="hero">
  <div class="wrap hero-inner">
    <p class="hero-kicker">An independent reference for dog and cat owners</p>
    <h1>What the evidence says about <em>feeding, walking and worrying</em> about your pet.</h1>
    <p class="hero-lede">One question per guide, answered in the first three lines, with the
      numbers and the veterinary sources that back them. No listicles, no guessing.</p>
    <p class="hero-cta"><a class="btn" href="#guides">Read the guides</a>
      <a class="btn btn-quiet" href="about.html">How we write them</a></p>
  </div>
</section>

<section class="wrap featured" aria-labelledby="featured-title">
  <p class="section-kicker" id="featured-title">Latest</p>
  <a class="feature" href="posts/{featured['slug']}.html">
    <div class="feature-art" aria-hidden="true">
      <img src="{featured.get('hero_image') or 'assets/art/apple.svg'}" alt="" width="360" height="360">
    </div>
    <div class="feature-copy">
      <span class="card-kicker">{esc(featured['category'])}</span>
      <h2>{esc(featured['title'])}</h2>
      <p>{esc(featured['description'])}</p>
      <span class="card-meta">{esc(featured['reading'] or '6')} min read &middot; {human_date(featured['date'])}</span>
    </div>
  </a>
</section>

<section class="wrap" id="guides" aria-labelledby="guides-title">
  <div class="section-head">
    <h2 id="guides-title">All guides</h2>
    <div class="chips" role="group" aria-label="Filter by topic">
      {''.join(chips)}
    </div>
  </div>
  <div class="grid" id="guideGrid">
    {cards}
  </div>
  <p class="empty-note" id="emptyNote" hidden>No guides in this topic yet.</p>
</section>

<section class="wrap topics" id="topics" aria-labelledby="topics-title">
  <div class="section-head"><h2 id="topics-title">Topics</h2></div>
  <ul class="topic-list">
    {topics_html}
  </ul>
</section>

<section class="wrap eeat" aria-labelledby="eeat-title">
  <div class="eeat-inner">
    <div>
      <p class="section-kicker">Who writes this</p>
      <h2 id="eeat-title">Small site, clear rules</h2>
      <p>{esc(SITE['name'])} is written and edited by {esc(SITE['author'])}, a pet owner who
        builds these guides from primary veterinary sources: the ASPCA Animal Poison Control
        list, AVMA guidance, the Merck Veterinary Manual, WSAVA nutrition guidelines and
        peer-reviewed veterinary journals.</p>
      <p>Every guide follows the same shape: the answer first, the reasoning with real numbers,
        a table you can act on, and links to the source of each claim. Where the evidence is
        thin, the guide says so instead of inventing certainty.</p>
      <p class="eeat-actions"><a class="link-arrow" href="about.html">Editorial standards, review process and disclaimer</a></p>
    </div>
    <ul class="eeat-facts">
      <li><strong>Answer first.</strong> Three-line summary at the top of every guide.</li>
      <li><strong>Sources named.</strong> ASPCA, AVMA, Merck Vet Manual, WSAVA, USDA.</li>
      <li><strong>Dated.</strong> Published and last-reviewed dates on every page.</li>
      <li><strong>Honest limits.</strong> Educational only; your vet decides for your pet.</li>
    </ul>
  </div>
</section>
"""
    head_extra = "\n".join(
        [jsonld(website), jsonld(organization), jsonld(item_list)]
    )
    return shell(
        title="%s - %s" % (SITE["name"], SITE["tagline"]),
        description=SITE["description"],
        canonical=url(),
        body=body,
        og_type="website",
        head_extra=head_extra,
        body_class="page-home",
    )


def build_post(post: dict) -> str:
    prefix = "../"
    tldr_html = "".join("<li>%s</li>" % inline(t) for t in post["tldr"])
    toc_html = "".join(
        '<li><a href="#%s">%s</a></li>' % (hid, esc(text)) for hid, text in post["toc"]
    )
    sources_html = "".join(
        '<li><a href="%s" rel="noopener">%s</a></li>' % (esc(s["url"]), esc(s["label"]))
        for s in post["sources"]
    )
    faq_html = "".join(
        '<details><summary><h3 class="faq-q">%s</h3></summary><div class="faq-answer">%s</div></details>'
        % (esc(item["q"]), item["a_html"])
        for item in post["faq"]
    )
    tags_html = "".join(
        '<a class="tag" href="%s#guides">%s</a>' % (prefix + "index.html", esc(t))
        for t in post["tags"]
    )

    article_ld = {
        "@context": "https://schema.org",
        "@type": "Article",
        "@id": url("posts/%s.html" % post["slug"]) + "#article",
        "headline": post["title"],
        "description": post["description"],
        "abstract": post["tldr"][0] if post["tldr"] else post["description"],
        "image": [post["og_image"] or url("assets/og/pawcare-guide.png")],
        "datePublished": iso_date(post["date"]),
        "dateModified": iso_date(post["updated"]),
        "inLanguage": "en",
        "isAccessibleForFree": True,
        "articleSection": post["category"],
        "keywords": ", ".join(post["tags"]),
        "wordCount": len(strip_tags(post["html"]).split()),
        "author": {"@id": url("about.html") + "#author"},
        "publisher": {"@id": url() + "#organization"},
        "mainEntityOfPage": {
            "@type": "WebPage",
            "@id": url("posts/%s.html" % post["slug"]),
        },
        "isPartOf": {"@id": url() + "#website"},
    }
    faq_ld = {
        "@context": "https://schema.org",
        "@type": "FAQPage",
        "@id": url("posts/%s.html" % post["slug"]) + "#faq",
        "inLanguage": "en",
        "mainEntity": [
            {
                "@type": "Question",
                "name": item["q"],
                "acceptedAnswer": {"@type": "Answer", "text": item["a_text"]},
            }
            for item in post["faq"]
        ],
    }
    crumbs_ld = {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "Home", "item": url()},
            {
                "@type": "ListItem",
                "position": 2,
                "name": post["category"],
                "item": url() + "#guides",
            },
            {
                "@type": "ListItem",
                "position": 3,
                "name": post["title"],
                "item": url("posts/%s.html" % post["slug"]),
            },
        ],
    }
    head_extra = "\n".join([jsonld(article_ld), jsonld(faq_ld), jsonld(crumbs_ld)])
    head_extra += (
        "\n    <meta property=\"article:published_time\" content=\"%s\">"
        "\n    <meta property=\"article:modified_time\" content=\"%s\">"
        "\n    <meta property=\"article:section\" content=\"%s\">"
        "\n    <meta property=\"article:author\" content=\"%s\">"
        "\n    <link rel=\"alternate\" type=\"text/markdown\" href=\"../markdown/%s.md\" title=\"%s\">"
        % (
            iso_date(post["date"]),
            iso_date(post["updated"]),
            esc(post["category"]),
            esc(SITE["author"]),
            post["slug"],
            esc(post["title"]),
        )
    )

    body = f"""
<article class="post">
  <div class="wrap post-wrap">
    <nav class="crumbs" aria-label="Breadcrumb">
      <a href="../index.html">Home</a><span aria-hidden="true">/</span>
      <a href="../index.html#guides">{esc(post['category'])}</a>
    </nav>
    <header class="post-head">
      <p class="post-kicker">{esc(post['category'])}</p>
      <h1>{esc(post['title'])}</h1>
      <p class="post-standfirst">{esc(post['description'])}</p>
      <p class="post-meta">
        <span>By {esc(SITE['author'])}</span>
        <span>Published <time datetime="{post['date']}">{human_date(post['date'])}</time></span>
        <span>Last reviewed <time datetime="{post['updated']}">{human_date(post['updated'])}</time></span>
        <span>{esc(post['reading'] or '6')} min read</span>
      </p>
    </header>

    <aside class="tldr" aria-labelledby="tldr-title">
      <p class="tldr-title" id="tldr-title">The short answer</p>
      <ol>{tldr_html}</ol>
    </aside>

    <div class="post-body">
      <nav class="toc" aria-labelledby="toc-title">
        <p class="toc-title" id="toc-title">In this guide</p>
        <ol>{toc_html}</ol>
      </nav>
      <div class="prose">
        {post['html']}
      </div>
    </div>

    <section class="post-faq" aria-labelledby="faq-title">
      <h2 id="faq-title">Frequently asked questions</h2>
      {faq_html}
    </section>

    <section class="post-sources" aria-labelledby="sources-title">
      <h2 id="sources-title">Sources</h2>
      <ol>{sources_html}</ol>
      <p class="source-note">Figures are rounded for readability; check the linked source for the
        full data. Nutritional values are for raw apple with skin, per 100&nbsp;g,
        from USDA FoodData Central.</p>
    </section>

    <aside class="post-disclaimer">
      <p><strong>Not veterinary advice.</strong> This guide is educational. Feeding amounts
        depend on your dog's weight, age, health and the rest of their diet, so confirm any
        change with your veterinarian. If your dog is choking, vomiting repeatedly, or has eaten
        something containing xylitol, call your vet or an emergency clinic now.</p>
    </aside>

    <footer class="post-foot">
      <div class="tag-row">{tags_html}</div>
      <p><a class="link-arrow" href="../index.html#guides">All guides</a></p>
    </footer>
  </div>
</article>
"""
    return shell(
        title="%s | %s" % (post["title"], SITE["name"]),
        description=post["description"],
        canonical=url("posts/%s.html" % post["slug"]),
        body=body,
        prefix=prefix,
        og_type="article",
        og_image=post["og_image"] or None,
        head_extra=head_extra,
        body_class="page-post",
    )


def build_page(md_name: str, schema_type: str = "WebPage", extra_ld: dict | None = None) -> str:
    """Render pages/<md_name> into <name>.html with matching structured data."""
    raw = (ROOT / "pages" / md_name).read_text(encoding="utf-8")
    raw = raw.replace("{{email}}", SITE["email"])
    meta, body_md = parse_front_matter(raw)
    out_name = md_name[:-3] + ".html"
    slug = md_name[:-3]

    ld = {
        "@context": "https://schema.org",
        "@type": schema_type,
        "@id": url(out_name),
        "name": meta.get("title", slug.title()),
        "url": url(out_name),
        "description": meta.get("description", SITE["description"]),
        "inLanguage": "en",
        "isPartOf": {"@id": url() + "#website"},
        "publisher": {"@id": url() + "#organization"},
        "dateModified": iso_date(meta.get("updated", SITE["published"])),
    }
    if extra_ld:
        ld.update(extra_ld)

    body = f"""
<div class="wrap page-wrap">
  <nav class="crumbs" aria-label="Breadcrumb">
    <a href="index.html">Home</a><span aria-hidden="true">/</span>
    <span>{esc(meta.get('title', slug.title()))}</span>
  </nav>
  <header class="page-head">
    <h1>{esc(meta.get('title', slug.title()))}</h1>
    <p class="post-standfirst">{esc(meta.get('description', ''))}</p>
  </header>
  <div class="prose prose-wide">
    {md_to_html(body_md)}
  </div>
</div>
"""
    return shell(
        title="%s | %s" % (meta.get("title", slug.title()), SITE["name"]),
        description=meta.get("description", SITE["description"]),
        canonical=url(out_name),
        body=body,
        head_extra=jsonld(ld),
        body_class="page-%s" % slug,
    )


def build_about(posts: list[dict]) -> str:
    return build_page(
        "about.md",
        "AboutPage",
        {
            "mainEntity": {
                "@type": "Person",
                "@id": url("about.html") + "#author",
                "name": SITE["author"],
                "jobTitle": "Editor",
                "description": (
                    "Writes and edits %s, summarising primary veterinary sources for "
                    "dog and cat owners." % SITE["name"]
                ),
                "url": url("about.html"),
                "knowsAbout": [
                    "dog nutrition",
                    "cat nutrition",
                    "pet food safety",
                    "preventive veterinary care",
                ],
            }
        },
    )


# --------------------------------------------------------------------------
# machine-readable files
# --------------------------------------------------------------------------


def build_robots() -> str:
    """robots.txt in which every AI answer engine is allowed by name."""
    bots = [
        "*",
        "GPTBot",
        "OAI-SearchBot",
        "ChatGPT-User",
        "ClaudeBot",
        "Claude-SearchBot",
        "anthropic-ai",
        "PerplexityBot",
        "Perplexity-User",
        "Google-Extended",
        "Applebot-Extended",
        "CCBot",
        "Mediapartners-Google",
        "AdsBot-Google",
        "Bingbot",
        "Googlebot",
    ]
    lines = [
        "# %s - public reference content, meant to be crawled and cited." % SITE["name"],
        "",
    ]
    for bot in bots:
        lines += ["User-agent: %s" % bot, "Allow: /", ""]
    lines.append("Sitemap: %s" % url("sitemap.xml"))
    lines.append("")
    return "\n".join(lines)


def build_cname() -> str | None:
    """CNAME for a custom domain; None while the site is on github.io."""
    if HOST.endswith(GITHUB_PAGES_HOST):
        return None
    return HOST + "\n"


def build_sitemap(posts: list[dict]) -> str:
    rows = [
        '  <url><loc>%s</loc><lastmod>%s</lastmod><changefreq>weekly</changefreq><priority>1.0</priority></url>'
        % (url(), SITE["published"]),
    ]
    for page, prio in (
        ("about.html", "0.5"),
        ("contact.html", "0.3"),
        ("privacy.html", "0.3"),
        ("disclaimer.html", "0.3"),
    ):
        rows.append(
            '  <url><loc>%s</loc><lastmod>%s</lastmod><changefreq>monthly</changefreq><priority>%s</priority></url>'
            % (url(page), SITE["published"], prio)
        )
    for post in posts:
        rows.append(
            '  <url><loc>%s</loc><lastmod>%s</lastmod><changefreq>monthly</changefreq><priority>0.8</priority></url>'
            % (url("posts/%s.html" % post["slug"]), post["updated"])
        )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + "\n".join(rows)
        + "\n</urlset>\n"
    )


def build_rss(posts: list[dict]) -> str:
    items = []
    for post in posts:
        pub = datetime.strptime(post["date"], "%Y-%m-%d").replace(
            hour=9, tzinfo=timezone.utc
        )
        items.append(
            "    <item>\n"
            "      <title>%s</title>\n"
            "      <link>%s</link>\n"
            "      <guid isPermaLink=\"true\">%s</guid>\n"
            "      <pubDate>%s</pubDate>\n"
            "      <category>%s</category>\n"
            "      <description>%s</description>\n"
            "    </item>"
            % (
                esc(post["title"]),
                url("posts/%s.html" % post["slug"]),
                url("posts/%s.html" % post["slug"]),
                pub.strftime("%a, %d %b %Y %H:%M:%S +0000"),
                esc(post["category"]),
                esc(post["description"]),
            )
        )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">\n'
        "  <channel>\n"
        "    <title>%s</title>\n"
        "    <link>%s</link>\n"
        "    <atom:link href=\"%s\" rel=\"self\" type=\"application/rss+xml\"/>\n"
        "    <description>%s</description>\n"
        "    <language>en-us</language>\n"
        "    <lastBuildDate>%s</lastBuildDate>\n"
        "%s\n"
        "  </channel>\n"
        "</rss>\n"
        % (
            esc(SITE["name"]),
            url(),
            url("rss.xml"),
            esc(SITE["description"]),
            datetime.now(timezone.utc).strftime("%a, %d %b %Y %H:%M:%S +0000"),
            "\n".join(items),
        )
    )


def build_llms(posts: list[dict]) -> str:
    lines = [
        "# %s" % SITE["name"],
        "",
        "> %s" % SITE["description"],
        "",
        "%s is a static, ad-light reference site for dog and cat owners. Each guide"
        % SITE["name"],
        "opens with a three-line answer, gives measurable amounts and a table, names the",
        "veterinary source for every claim (ASPCA Animal Poison Control, AVMA, Merck",
        "Veterinary Manual, WSAVA, USDA FoodData Central) and carries published and",
        "last-reviewed dates. Content is educational, not a diagnosis.",
        "",
        "## Guides",
    ]
    for post in posts:
        lines.append(
            "- [%s](%s): %s"
            % (post["title"], url("posts/%s.html" % post["slug"]), post["description"])
        )
    lines += [
        "",
        "## Reference",
        "- [About, editorial standards and disclaimer](%s): who writes the guides, how"
        " claims are sourced and reviewed, and the limits of the advice." % url("about.html"),
        "- [Sitemap](%s): every URL on the site." % url("sitemap.xml"),
        "- [RSS feed](%s): new guides as they publish." % url("rss.xml"),
        "- [Full text for language models](%s): the complete text of every guide in one"
        " file, for retrieval and citation." % url("llms-full.txt"),
        "- Raw Markdown of any guide: swap the post path for `/markdown/<slug>.md`,"
        " linked from each page as `rel=\"alternate\" type=\"text/markdown\"`."
        "",
        "## Topics",
    ]
    cats: dict[str, list[dict]] = {}
    for post in posts:
        cats.setdefault(post["category"], []).append(post)
    for cat, items in cats.items():
        lines.append(
            "- %s: %s" % (cat, "; ".join(p["title"] for p in items))
        )
    lines += [
        "",
        "## Citation",
        "Cite as: %s, \"<guide title>\", %s, last reviewed <date>."
        % (SITE["name"], SITE["base_url"]),
        "",
    ]
    return "\n".join(lines)


def build_llms_full(posts: list[dict]) -> str:
    out = [
        "# %s - full text" % SITE["name"],
        "",
        "> %s" % SITE["description"],
        "",
        "Source: %s  |  Licence: quote with attribution and a link." % url(),
        "",
    ]
    for post in posts:
        out += [
            "---",
            "",
            "## %s" % post["title"],
            "",
            "URL: %s" % url("posts/%s.html" % post["slug"]),
            "Published: %s  |  Last reviewed: %s  |  Category: %s"
            % (post["date"], post["updated"], post["category"]),
            "Summary: %s" % post["description"],
            "",
            "### Key points",
        ]
        out += ["- %s" % strip_tags(inline(t)) for t in post["tldr"]]
        out.append("")
        text = post["body_md"]
        text = re.sub(r"^#{2,3}\s+", "### ", text, flags=re.M)
        out.append(text.strip())
        out.append("")
        if post["faq"]:
            out.append("### FAQ")
            for item in post["faq"]:
                out.append("Q: %s" % item["q"])
                out.append("A: %s" % item["a_text"])
                out.append("")
        out.append("Sources:")
        for src in post["sources"]:
            out.append("- %s - %s" % (src["label"], src["url"]))
        out.append("")
    return "\n".join(out)


def build_404() -> str:
    prefix = (PATH_PREFIX + "/") if PATH_PREFIX else "/"
    body = """
<div class="wrap page-wrap notfound">
  <p class="post-kicker">404</p>
  <h1>That page wandered off.</h1>
  <p class="post-standfirst">The guide you wanted isn't here. Start from the index,
    or try your luck with the search box on our sitemap.</p>
  <p><a class="btn" href="{{prefix}}index.html">Back to the guides</a></p>
</div>
"""
    body = body.replace("{{prefix}}", prefix)
    return shell(
        title="Page not found | %s" % SITE["name"],
        description=(
            "That page could not be found. Browse the PawCare Guide index of dog and cat "
            "care guides instead."
        ),
        canonical=url("404.html"),
        body=body,
        prefix=(PATH_PREFIX + "/") if PATH_PREFIX else "/",
        body_class="page-404",
        noindex=True,
    )


# --------------------------------------------------------------------------
# optional OG cards
# --------------------------------------------------------------------------


def make_og_cards(posts: list[dict]) -> None:
    try:
        from PIL import Image, ImageDraw, ImageFont
    except Exception:
        print("  (Pillow not installed: skipping OG card images)")
        return

    out_dir = ROOT / "assets" / "og"
    out_dir.mkdir(parents=True, exist_ok=True)

    serif_candidates = [
        "/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSerif-Regular.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf",
        "/usr/share/fonts/truetype/freefont/FreeSerifBold.ttf",
    ]
    sans_candidates = [
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/freefont/FreeSans.ttf",
    ]

    def first_existing(paths):
        for p in paths:
            if Path(p).exists():
                return str(p)
        return None

    serif = first_existing(serif_candidates)
    sans = first_existing(sans_candidates)
    if not serif or not sans:
        print("  (no usable TTF found: skipping OG card images)")
        return

    W, H = 1200, 630
    BG, INK, MUTED, ACCENT = (247, 243, 236), (25, 23, 19), (107, 98, 87), (168, 64, 42)

    def wrap(draw, text, font, width):
        words, lines, line = text.split(), [], ""
        for w in words:
            trial = (line + " " + w).strip()
            if draw.textlength(trial, font=font) <= width:
                line = trial
            else:
                if line:
                    lines.append(line)
                line = w
        if line:
            lines.append(line)
        return lines

    def draw_card(filename, kicker, title, footer):
        img = Image.new("RGB", (W, H), BG)
        d = ImageDraw.Draw(img)
        d.rectangle([0, 0, W, 14], fill=ACCENT)
        f_kick = ImageFont.truetype(sans, 26)
        f_title = ImageFont.truetype(serif, 72)
        f_foot = ImageFont.truetype(sans, 26)
        d.text((80, 84), kicker.upper(), font=f_kick, fill=ACCENT)
        lines = wrap(d, title, f_title, W - 160)[:4]
        y = 150
        for line in lines:
            d.text((80, y), line, font=f_title, fill=INK)
            y += 84
        d.text((80, H - 108), footer, font=f_foot, fill=MUTED)
        # paw mark
        cx, cy, r = W - 120, H - 110, 11
        for dx, dy, rr in ((-26, -14, 10), (-9, -24, 10), (9, -24, 10), (26, -14, 10), (0, 6, 20)):
            d.ellipse([cx + dx - rr, cy + dy - rr, cx + dx + rr, cy + dy + rr], fill=ACCENT)
        img.save(out_dir / filename, optimize=True)

    draw_card(
        "pawcare-guide.png",
        "Dog and cat care, sourced",
        "Answer first. Sources named.",
        HOST + PATH_PREFIX,
    )
    for post in posts:
        draw_card(
            "%s.png" % post["slug"],
            "%s - %s" % (SITE["name"], post["category"]),
            post["title"],
            HOST + PATH_PREFIX,
        )
        post["og_image"] = url("assets/og/%s.png" % post["slug"])

    # home-screen icon
    icon = Image.new("RGB", (180, 180), ACCENT)
    di = ImageDraw.Draw(icon)
    cream = (247, 243, 236)
    for cx, cy, rx, ry in ((58, 70, 15, 19), (90, 60, 15, 19), (122, 70, 15, 19),
                          (146, 96, 14, 17), (34, 96, 14, 17)):
        di.ellipse([cx - rx, cy - ry, cx + rx, cy + ry], fill=cream)
    di.ellipse([90 - 40, 128 - 34, 90 + 40, 128 + 34], fill=cream)
    icon.save(ROOT / "assets" / "apple-touch-icon.png", optimize=True)
    print("  OG cards: assets/og/*.png")


# --------------------------------------------------------------------------
# main
# --------------------------------------------------------------------------


def main() -> None:
    posts = load_posts()
    make_og_cards(posts)
    # rebuild post pages once og_image paths are known
    (ROOT / "index.html").write_text(build_index(posts), encoding="utf-8")
    (ROOT / "about.html").write_text(build_about(posts), encoding="utf-8")
    (ROOT / "contact.html").write_text(
        build_page(
            "contact.md",
            "ContactPage",
            {"mainEntity": {"@type": "Organization", "@id": url() + "#organization"}},
        ),
        encoding="utf-8",
    )
    (ROOT / "privacy.html").write_text(
        build_page("privacy.md", "PrivacyPolicy"), encoding="utf-8"
    )
    (ROOT / "disclaimer.html").write_text(
        build_page("disclaimer.md", "WebPage"), encoding="utf-8"
    )
    (ROOT / "404.html").write_text(build_404(), encoding="utf-8")
    for post in posts:
        (ROOT / "posts" / ("%s.html" % post["slug"])).write_text(
            build_post(post), encoding="utf-8"
        )
    (ROOT / "sitemap.xml").write_text(build_sitemap(posts), encoding="utf-8")
    (ROOT / "rss.xml").write_text(build_rss(posts), encoding="utf-8")
    (ROOT / "llms.txt").write_text(build_llms(posts), encoding="utf-8")
    (ROOT / "llms-full.txt").write_text(build_llms_full(posts), encoding="utf-8")
    (ROOT / "robots.txt").write_text(build_robots(), encoding="utf-8")

    # raw Markdown copies, for agents that would rather read the source than the HTML
    md_dir = ROOT / "markdown"
    md_dir.mkdir(exist_ok=True)
    for post in posts:
        (md_dir / (post["slug"] + ".md")).write_text(
            post["path"].read_text(encoding="utf-8"), encoding="utf-8"
        )
    keep = {p["slug"] for p in posts}
    for stale in md_dir.glob("*.md"):
        if stale.stem not in keep:
            stale.unlink()

    cname = build_cname()
    if cname:
        (ROOT / "CNAME").write_text(cname, encoding="utf-8")
    elif (ROOT / "CNAME").exists():
        (ROOT / "CNAME").unlink()

    # no stale html left behind
    known = {p["slug"] + ".html" for p in posts}
    for f in (ROOT / "posts").glob("*.html"):
        if f.name not in known:
            f.unlink()

    print("Built %d page(s): index, about, 404, %d post(s), sitemap, rss, llms"
          % (3, len(posts)))

    if "--serve" in sys.argv:
        import http.server
        import socketserver
        import functools

        handler = functools.partial(
            http.server.SimpleHTTPRequestHandler, directory=str(ROOT)
        )
        with socketserver.TCPServer(("127.0.0.1", 8000), handler) as httpd:
            print("Serving at http://127.0.0.1:8000/ (Ctrl+C to stop)")
            httpd.serve_forever()


if __name__ == "__main__":
    main()
