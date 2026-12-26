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
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from pathlib import Path
import urllib.parse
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
    # Analytics and Search Console are per-site values, so they live here rather
    # than in the template. Leave either empty ("") to emit nothing - local
    # previews and the github.io copy stay tag-free that way.
    "ga4_measurement_id": "",
    "google_site_verification": "",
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

try:
    SITE_TZ = ZoneInfo("America/Los_Angeles")
except Exception:  # no zoneinfo data on the machine: fall back to PST
    SITE_TZ = timezone(timedelta(hours=-8))


def analytics_head(include_ga4: bool = True) -> str:
    """Search Console ownership tag and the GA4 gtag, built from site.config.json.

    The gtag loader is `async`, so it never blocks the first paint, and the
    config call is the standard page_view + enhanced-measurement setup (scrolls
    and outbound clicks are switched on in the GA4 stream itself, not here).

    `include_ga4=False` keeps the Search Console tag but leaves the GA4 snippet
    out. 404.html uses it: an error page is bot noise in Analytics, not a visit.
    """
    parts = []
    verification = (SITE.get("google_site_verification") or "").strip()
    if verification:
        parts.append('<meta name="google-site-verification" content="%s">' % esc(verification))
    ga_id = (SITE.get("ga4_measurement_id") or "").strip()
    if ga_id and include_ga4:
        parts.append(
            '<script async src="https://www.googletagmanager.com/gtag/js?id=%s"></script>\n'
            "    <script>\n"
            "      window.dataLayer = window.dataLayer || [];\n"
            "      function gtag(){dataLayer.push(arguments);}\n"
            "      gtag('js', new Date());\n"
            "      gtag('config', '%s');\n"
            "    </script>" % (esc(ga_id), esc(ga_id))
        )
    return "\n    ".join(parts)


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


def publish_moment(iso: str) -> datetime:
    """The moment a guide goes live: 09:00 Pacific on its date.

    Pacific because the editor writes and publishes from Washington State; the
    offset follows daylight saving, so a July guide is -07:00 and a December one
    -08:00. Everything that shows a publication time (JSON-LD, article meta,
    RSS) reads it from here, so the page and the feed never disagree.
    """
    try:
        day = datetime.strptime(iso, "%Y-%m-%d")
    except (TypeError, ValueError):
        day = datetime.strptime(SITE["published"], "%Y-%m-%d")
    return day.replace(hour=9, tzinfo=SITE_TZ)


def iso_date(iso: str) -> str:
    """2026-12-05 -> 2026-12-05T09:00:00-08:00 (stable, deterministic)."""
    return publish_moment(iso).isoformat()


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
# figures, photos and the responsive image pipeline
# --------------------------------------------------------------------------

# Set by build_post so that every asset path inside a guide resolves from
# posts/<slug>.html.
_PREFIX = ""
_FIG_COUNT = 0
_PHOTO_COUNT = 0
DEFAULT_SOURCE_NOTE = (
    "Figures are rounded for readability; check the linked source for the full data."
)
DEFAULT_DISCLAIMER = (
    "This guide is educational. If your dog is showing signs of hypothermia or frostbite, "
    "is struggling to breathe, or has eaten something toxic, call your vet or an emergency "
    "clinic now."
)
PHOTO_WIDTHS = (480, 960, 1600)


def reset_figures() -> None:
    """Start a guide's counters at 1, whatever order the posts load in."""
    global _FIG_COUNT, _PHOTO_COUNT
    _FIG_COUNT = 0
    _PHOTO_COUNT = 0


def next_figure() -> int:
    """The next infographic number.

    Only the figures that print a number call this, so a photo between two
    infographics never leaves a gap in the sequence (Figure 1, 2, 3, 4 - not
    1, 3, 5).
    """
    global _FIG_COUNT
    _FIG_COUNT += 1
    return _FIG_COUNT


def next_photo() -> int:
    """The next photo anchor id, kept apart from the figure numbers."""
    global _PHOTO_COUNT
    _PHOTO_COUNT += 1
    return _PHOTO_COUNT


def photo_variants(rel: str) -> dict:
    """Resize one source photo into the widths the pages use, as WebP + JPEG.

    Returns {"variants": [(width, jpg, webp, height), ...], "width": W, "height": H}
    where the paths are relative to the site root. Files are only rebuilt when the
    source is newer, so a rebuild of the site is cheap.
    """
    src = ROOT / rel
    out_dir = ROOT / "assets" / "img"
    out_dir.mkdir(parents=True, exist_ok=True)
    src_mtime = src.stat().st_mtime

    try:
        from PIL import Image  # noqa: WPS433 (optional dependency)
    except Exception:
        Image = None  # type: ignore[assignment]

    master: tuple[int, int] | None = None
    variants = []
    for width in PHOTO_WIDTHS:
        jpg = out_dir / ("%s-%d.jpg" % (src.stem, width))
        webp = out_dir / ("%s-%d.webp" % (src.stem, width))
        if Image is None:
            master = master or (0, 0)
            variants.append((width, rel, rel, 0))
            continue
        if not jpg.exists() or jpg.stat().st_mtime < src_mtime or not webp.exists():
            im = Image.open(src).convert("RGB")
            if im.width > width:
                im = im.resize((width, round(im.height * width / im.width)), Image.LANCZOS)
            im.save(jpg, "JPEG", quality=82, optimize=True, progressive=True)
            im.save(webp, "WEBP", quality=78, method=6)
        with Image.open(jpg) as probe:
            h = probe.height
            # the master may be narrower than the widest step; record what the file
            # really is, so the srcset descriptor and the img box stay exact
            actual = probe.width
        if master is None:
            master = (actual, h)
        variants.append((actual, "assets/img/%s" % jpg.name, "assets/img/%s" % webp.name, h))

    # widest variant first is what srcset wants; the intrinsic box comes from the widest
    variants.sort(key=lambda v: v[0])
    widest = variants[-1] if variants else (1200, rel, rel, 800)
    return {
        "variants": variants,
        "width": widest[0],
        "height": widest[3],
    }


def photo_markup(rel: str, alt: str, sizes: str, eager: bool = False) -> str:
    info = photo_variants(rel)
    webps = ", ".join("%s%s %dw" % (_PREFIX, v[2], v[0]) for v in info["variants"])
    jpgs = ", ".join("%s%s %dw" % (_PREFIX, v[1], v[0]) for v in info["variants"])
    biggest = info["variants"][-1]
    loading = "eager" if eager else "lazy"
    priority = ' fetchpriority="high"' if eager else ""
    return (
        "<picture>"
        '<source type="image/webp" srcset="%s" sizes="%s">'
        '<img src="%s%s" srcset="%s" sizes="%s" width="%d" height="%d" alt="%s"'
        ' loading="%s" decoding="async"%s>'
        "</picture>"
        % (
            webps, sizes,
            _PREFIX, biggest[1], jpgs, sizes,
            info["width"], info["height"], esc(alt),
            loading, priority,
        )
    )


def thumb_markup(rel: str, alt: str, width: int = 480) -> str:
    """The smallest photo variant, for list thumbnails that are ~100 px wide."""
    info = photo_variants(rel)
    pick = info["variants"][0]
    for variant in info["variants"]:
        if variant[0] >= width:
            pick = variant
            break
    return (
        '<picture><source type="image/webp" srcset="%s%s">'
        '<img src="%s%s" width="%d" height="%d" alt="%s" loading="lazy" decoding="async"></picture>'
        % (_PREFIX, pick[2], _PREFIX, pick[1], pick[0], pick[3], esc(alt))
    )


def figure_block(name: str, title: str, deck: str, caption: str) -> str:
    path = ROOT / "assets" / "figures" / (name + ".html")
    if not path.exists():
        return '<p class="empty-note">Missing figure: %s</p>' % esc(name)
    body = path.read_text(encoding="utf-8")
    num = next_figure()
    head = '<div class="figure-head"><span class="figure-num">Figure %d</span>' % num
    if title:
        head += '<h3 class="figure-title">%s</h3>' % inline(title)
    if deck:
        head += '<p class="figure-deck">%s</p>' % inline(deck)
    head += "</div>"
    cap = '<figcaption>%s</figcaption>' % inline(caption) if caption else ""
    return (
        '<figure class="figure" id="figure-%d"><div class="figure-body">%s%s</div>%s</figure>'
        % (num, head, body, cap)
    )


def photo_block(rel: str, alt: str, caption: str, credit: str = "") -> str:
    """A photograph: a caption and a credit, never a figure number."""
    if not (ROOT / rel).exists():
        return '<p class="empty-note">Missing photo: %s</p>' % esc(rel)
    num = next_photo()
    sizes = "(min-width: 1040px) 640px, (min-width: 720px) 62vw, 100vw"
    cap_bits = []
    if caption:
        cap_bits.append('<span class="fig-caption">%s</span>' % inline(caption))
    if credit:
        cap_bits.append('<span class="fig-credit">%s</span>' % inline(credit))
    return (
        '<figure class="figure figure--photo" id="photo-%d">'
        '<div class="plate-frame">%s</div>%s</figure>'
        % (
            num,
            photo_markup(rel, alt, sizes),
            "<figcaption>%s</figcaption>" % "".join(cap_bits) if cap_bits else "",
        )
    )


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

        # ::: figure | name | title | deck | caption
        # ::: photo  | path | alt | caption | credit
        # ::: form   | contact
        if stripped.startswith(":::") and re.match(r":::\s*(figure|photo|form)\s*\|", stripped):
            pieces = [p.strip() for p in stripped.strip(":").split("|")]
            kind = pieces[0].strip()
            args = pieces[1:]
            args += [""] * (5 - len(args))
            i += 1
            if kind == "figure":
                out.append(figure_block(args[0], args[1], args[2], args[3]))
            elif kind == "photo":
                out.append(photo_block(args[0], args[1], args[2], args[3]))
            else:
                out.append(contact_form())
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


def parse_carousel(text: str) -> list[dict]:
    """Read the `carousel:` block of the front matter into a list of slide dicts.

    The front-matter reader above is deliberately flat, so the nested block gets its own
    small parser: a list of maps, where a value is either a string or a list of strings.

        carousel:
          - kind: split
            left:
              - Flesh
              - Skin
    """
    lines = text.split("\n")
    start = None
    for i, line in enumerate(lines[:200]):
        if re.match(r"^carousel:\s*$", line):
            start = i
            break
    if start is None:
        return []

    slides: list[dict] = []
    current: dict | None = None
    list_key: str | None = None
    for line in lines[start + 1:]:
        if line.strip() == "---" or (line and not line.startswith((" ", "\t"))):
            break
        if not line.strip():
            continue
        indent = len(line) - len(line.lstrip())
        body = line.strip()
        if body.startswith("- "):
            body = body[2:].strip()
            m = re.match(r"^([A-Za-z_][\w-]*):\s*(.*)$", body)
            if indent <= 2 and m:
                current = {}
                slides.append(current)
                list_key = None
                key, val = m.group(1), m.group(2)
                if val:
                    current[key] = _fm_value(val)
                else:
                    current[key] = []
                    list_key = key
                continue
            if current is not None and list_key:
                current[list_key].append(_fm_value(body))
            continue
        m = re.match(r"^([A-Za-z_][\w-]*):\s*(.*)$", body)
        if m and current is not None:
            key, val = m.group(1), m.group(2)
            if val:
                current[key] = _fm_value(val)
                list_key = None
            else:
                current[key] = []
                list_key = key
    return slides


def _fm_value(val: str) -> str:
    val = val.strip()
    if len(val) >= 2 and val[0] == val[-1] and val[0] in "\"'":
        val = val[1:-1]
    return val


def load_carousel(path: Path) -> tuple[list[dict], dict]:
    """Slides plus the two flat heading fields, read straight from the file."""
    text = path.read_text(encoding="utf-8")
    head = text.split("\n---", 1)[0]
    meta, _ = parse_front_matter(text)
    return parse_carousel(head), {
        "title": meta.get("carousel_title", "The guide, on five cards"),
        "deck": meta.get("carousel_deck", ""),
    }


# --------------------------------------------------------------------------
# content loading
# --------------------------------------------------------------------------


def load_posts() -> list[dict]:
    global _PREFIX
    _PREFIX = "../"  # guide bodies are rendered as posts/<slug>.html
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
        # every guide numbers its own figures from 1, whatever order the posts load in
        reset_figures()
        rendered = md_to_html(body_without_faq)

        carousel_slides, carousel_head = load_carousel(path)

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
                "figures": rendered.count('<figure class="figure'),
                # the visual floor, counted the way the standards define it: photographs (hero
                # included) and infographics are separate budgets, not one pool of "figures".
                "photos": rendered.count('class="figure figure--photo"')
                + (1 if meta.get("hero_image") else 0),
                "infographics": rendered.count('<figure class="figure" id="figure-'),
                "og_image": meta.get("og_image", ""),
                "hero_image": meta.get("hero_image", ""),
                "image_alt": meta.get("image_alt", ""),
                "hero_caption": meta.get("hero_caption", ""),
                "og_hook": meta.get("og_hook", ""),
                "og_deck": meta.get("og_deck", ""),
                "hero_credit": meta.get("hero_credit", ""),
                "source_note": meta.get("source_note", ""),
                "disclaimer": meta.get("disclaimer", ""),
                "carousel": carousel_slides,
                "carousel_head": carousel_head,
            }
        )
    posts.sort(key=lambda p: p["date"], reverse=True)
    return posts


# --------------------------------------------------------------------------
# shared chrome
# --------------------------------------------------------------------------

# The brandmark: an arch (the vault of a reference/reading room) holding a single
# apple pip. Drawn as one solid shape so it stays legible at 16 px in a favicon.
BRANDMARK = (
    '<svg viewBox="0 0 32 32" role="img" aria-hidden="true" focusable="false">'
    '<path fill="currentColor" d="M5.6 27.4V15.2a10.4 10.4 0 0 1 20.8 0v12.2H22V15.2'
    'a6.4 6.4 0 0 0-12.8 0v12.2H5.6Z"/>'
    '<path fill="currentColor" d="M16 13.4c2.6 2.2 4.1 4.2 4.1 6.3a4.1 4.1 0 0 1-8.2 0'
    'c0-2.1 1.5-4.1 4.1-6.3Z"/></svg>'
)

HEADER = """
<header class="site-head">
  <div class="wrap head-inner">
    <a class="brand" href="{{home}}" aria-label="{{name}} - home">
      <span class="brand-mark">{{mark}}</span>
      <span class="brand-lock">
        <span class="brand-word"><span>PawCare</span><span class="brand-thin">Guide</span></span>
        <span class="brand-by">by EomBlog</span>
      </span>
    </a>
    <nav class="site-nav" aria-label="Main">
      <a href="{{home}}#guides">Guides</a>
      <a href="{{home}}#topics">Topics</a>
      <a href="{{about}}">About</a>
      <a href="{{contact}}">Contact</a>
      <a href="{{rss}}">RSS</a>
      <button class="theme-toggle" type="button" id="themeToggle" aria-label="Switch color theme" title="Switch color theme">
        <span class="theme-icon" aria-hidden="true"></span>
      </button>
    </nav>
  </div>
</header>
"""

# One button on every page. It sits outside <main> and is revealed by CSS once
# the reader is 400px down; main.js only toggles the class and scrolls.
TO_TOP = """
<button class="to-top" type="button" data-to-top aria-label="Back to top" title="Back to top">
  <svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M12 18.4V6.3M6.7 11.6 12 6.3l5.3 5.3" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/></svg>
</button>
"""

FOOTER = """
<footer class="site-foot">
  <div class="wrap foot-inner">
    <div class="foot-brand">
      <span class="brand-mark">{{mark}}</span><strong>{{name}}</strong>
      <span class="brand-by">by EomBlog</span>
      <p>Independent, source-cited pet care notes. Written and edited by {{author}},
        published by EomBlog at <a href="{{home}}">eomblog.com</a>.</p>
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
    <p class="foot-colophon">PawCare Guide is a publication of EomBlog &middot; eomblog.com. Set in Fraunces and Inter. Static HTML &middot; fast, lightweight pages.</p>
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
    analytics: bool = True,
) -> str:
    og_image = og_image or url("assets/og/pawcare-guide.jpg")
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
    {{analytics_head}}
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
        analytics_head=analytics_head(include_ga4=analytics),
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
        contact=prefix + "contact.html",
        rss=url("rss.xml"),
        name=esc(SITE["name"]),
        tagline=esc(SITE["tagline"]),
        mark=BRANDMARK,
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
        mark=BRANDMARK,
        year=str(datetime.now().year),
    )
    return (
        "<!doctype html>\n<html lang=\"%s\">\n<head>%s</head>\n"
        "<body class=\"%s\">\n%s\n<main id=\"main\">\n%s\n</main>\n%s\n%s\n"
        '<script src="%sassets/main.js?v=%s" defer></script>\n</body>\n</html>\n'
        % (SITE["lang"], head, body_class, header, body, footer, TO_TOP,
           prefix, asset_version("main.js"))
    )


def jsonld(data: dict | list) -> str:
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    return '<script type="application/ld+json">%s</script>' % payload


# --------------------------------------------------------------------------
# pages
# --------------------------------------------------------------------------


def summary_html(text: str) -> str:
    """Inline markdown for a guide summary, rendered as HTML.

    The home-page summary comes from the first TL;DR line, which is written
    in markdown (**bold**, links). It sits inside the whole-row <a>, so bold
    and italic become tags while links keep only their label and images are
    dropped: a nested anchor would make the row link invalid HTML.
    """
    out = inline(text)
    out = re.sub(r'<a href="[^"]*">(.*?)</a>', r"\1", out)
    out = re.sub(r"<img [^>]*>", "", out)
    return out


def summary_text(text: str) -> str:
    """The same summary as plain text, for JSON-LD and other text-only fields.

    Inline tags are dropped without leaving a space behind, so a bold phrase
    ending a sentence keeps its full stop attached: "...calendar month."
    """
    out = re.sub(r"</?(?:strong|em|code)>", "", summary_html(text))
    return re.sub(r"\s+", " ", html.unescape(out)).strip()


def guide_row(post: dict, index: int) -> str:
    """One line of the editorial index: number, title, summary, meta, plate."""
    thumb = ""
    if post.get("hero_image"):
        thumb = thumb_markup(post["hero_image"], post.get("image_alt") or "")
    return """
    <a class="guide-row" href="posts/{{slug}}.html" data-category="{{cat}}">
      <span class="guide-num">{{num}}</span>
      <span class="guide-body">
        <h3 class="guide-title">{{title}}</h3>
        <p class="guide-sum">{{sum}}</p>
      </span>
      <span class="guide-meta">{{cat}} &middot; {{read}} min</span>
      <span class="guide-thumb">{{thumb}}</span>
    </a>""".replace("{{slug}}", post["slug"]).replace(
        "{{cat}}", esc(post["category"])
    ).replace("{{num}}", "%02d" % index).replace(
        "{{title}}", esc(post["title"])
    ).replace(
        "{{sum}}", summary_html(post["tldr"][0] if post["tldr"] else post["description"])
    ).replace("{{read}}", esc(post["reading"] or "6")).replace("{{thumb}}", thumb)


def build_index(posts: list[dict]) -> str:
    global _PREFIX
    _PREFIX = ""
    featured = posts[0]
    categories = sorted({p["category"] for p in posts})
    chips = ['<button class="chip is-active" type="button" data-filter="all">All guides</button>']
    for cat in categories:
        chips.append(
            '<button class="chip" type="button" data-filter="%s">%s</button>'
            % (esc(cat), esc(cat))
        )

    rows = "\n".join(guide_row(p, i + 1) for i, p in enumerate(posts))
    topics_html = "\n".join(
        '<li><span class="topic-name">%s</span><span class="topic-count">%d guide%s</span></li>'
        % (esc(cat), sum(1 for p in posts if p["category"] == cat),
           "" if sum(1 for p in posts if p["category"] == cat) == 1 else "s")
        for cat in categories
    )

    home_hero = SITE.get("home_hero", "")
    if home_hero and (ROOT / home_hero).exists():
        plate = photo_markup(
            home_hero,
            SITE.get("home_hero_alt", "A still life of apple wedges on linen"),
            "(min-width: 860px) 40vw, 100vw",
            eager=True,
        )
        plate_note = SITE.get("home_hero_note", "Plate 01 &middot; Apples, cored")
    else:
        plate = photo_markup(
            featured["hero_image"], featured.get("image_alt") or "",
            "(min-width: 860px) 40vw, 100vw", eager=True,
        )
        plate_note = "Plate 01"

    bit_list = ["%s min read" % esc(featured["reading"] or "6")]
    if featured.get("figures"):
        bit_list.append("%d figures" % featured["figures"])
    if featured["sources"]:
        bit_list.append("%d sources" % len(featured["sources"]))
    feature_meta = "".join("<span>%s</span>" % bit for bit in bit_list)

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
        "@id": url() + "#organization",
        "name": SITE["name"],
        "url": url(),
        "logo": {
            "@type": "ImageObject",
            "url": url("assets/og/pawcare-guide.jpg"),
            "width": 1200,
            "height": 630,
        },
        "description": SITE["description"],
        "parentOrganization": {
            "@type": "Organization",
            "name": SITE.get("publisher", "EomBlog"),
            "url": SITE.get("publisher_url", "https://eomblog.com"),
        },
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

    feature_art = ""
    if featured["hero_image"]:
        feature_art = photo_markup(
            featured["hero_image"], featured.get("image_alt") or "",
            "(min-width: 820px) 55vw, 100vw",
        )

    body = f"""
<section class="hero">
  <div class="wrap hero-grid">
    <div class="hero-copy">
      <p class="kicker">An independent reference for dog and cat owners</p>
      <h1>What the evidence says about <em>feeding, walking and worrying</em> about your pet.</h1>
      <p class="hero-lede">One question per guide, answered in the first three lines, with the
        numbers and the veterinary sources behind them.</p>
      <p class="hero-cta"><a class="btn" href="#guides">Read the guides</a>
        <a class="btn btn-quiet" href="about.html">How we write them</a></p>
    </div>
    <figure class="hero-plate">
      <div class="plate-frame">{plate}</div>
      <figcaption><span>{plate_note}</span><span>PawCare Guide</span></figcaption>
    </figure>
  </div>
</section>

<section class="wrap block" aria-labelledby="featured-title">
  <div class="section-head">
    <h2 id="featured-title">Latest</h2>
    <p class="section-note">Issue 01 &middot; December 2026</p>
  </div>
  <a class="feature" href="posts/{featured['slug']}.html">
    <div class="feature-art">
      <span class="plate-num">Fig. 01</span>
      {feature_art}
    </div>
    <div class="feature-copy">
      <p class="kicker">{esc(featured['category'])}</p>
      <h2>{esc(featured['title'])}</h2>
      <p>{esc(featured['description'])}</p>
      <p class="feature-meta">{feature_meta}</p>
      <span class="feature-more">Read the guide</span>
    </div>
  </a>
</section>

<section class="wrap block" id="guides" aria-labelledby="guides-title">
  <div class="section-head">
    <h2 id="guides-title">All guides</h2>
    <div class="chips" role="group" aria-label="Filter by topic">
      {''.join(chips)}
    </div>
  </div>
  <div class="guide-index" id="guideGrid">
    {rows}
  </div>
  <p class="empty-note" id="emptyNote" hidden>No guides in this topic yet.</p>
</section>

<section class="wrap block topics" id="topics" aria-labelledby="topics-title">
  <div class="section-head"><h2 id="topics-title">Topics</h2></div>
  <ul class="topic-list">
    {topics_html}
  </ul>
</section>

<section class="wrap block eeat" aria-labelledby="eeat-title">
  <div class="eeat-inner">
    <div>
      <p class="kicker">Who writes this</p>
      <h2 id="eeat-title">Small site, clear rules</h2>
      <p>{esc(SITE['name'])} is written and edited by {esc(SITE['author'])}, a pet owner who
        builds these guides from primary veterinary sources: the ASPCA Animal Poison Control
        list, AVMA guidance, the Merck Veterinary Manual, WSAVA nutrition guidelines and
        peer-reviewed veterinary journals.</p>
      <p>Every guide follows the same shape: the answer first, the reasoning with real numbers,
        figures you can act on, and links to the source of each claim. Where the evidence is
        thin, the guide says so instead of inventing certainty.</p>
      <p><a class="link-arrow" href="about.html">Editorial standards, review process and disclaimer</a></p>
    </div>
    <ul class="eeat-facts">
      <li><span class="fact-num">01</span><span><strong>Answer first.</strong>Three-line summary at the top of every guide.</span></li>
      <li><span class="fact-num">02</span><span><strong>Sources named.</strong>ASPCA, AVMA, Merck Vet Manual, WSAVA, USDA.</span></li>
      <li><span class="fact-num">03</span><span><strong>Dated.</strong>Published and last-reviewed dates on every page.</span></li>
      <li><span class="fact-num">04</span><span><strong>Honest limits.</strong>Educational only; your vet decides for your pet.</span></li>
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


def cards_block(post: dict) -> str:
    """The end-of-guide summary carousel: the cards, the viewer, the save and share bar."""
    slides = post.get("carousel") or []
    if not slides:
        return ""
    prefix = "../"
    n = len(slides)
    head = post.get("carousel_head") or {}
    title = head.get("title") or "The guide, on %d cards" % n
    deck = head.get("deck") or ""
    canonical = url("posts/%s.html" % post["slug"])
    share_text = post.get("og_hook") or post["title"]

    figures = []
    for i, slide in enumerate(slides, 1):
        base = prefix + "assets/carousel/%s/slide-%d" % (post["slug"], i)
        alt = slide.get("alt") or "%s - summary card %d of %d from %s" % (
            slide.get("title", post["title"]), i, n, post["title"])
        figures.append(
            """
          <figure class="card" role="group" aria-roledescription="slide" aria-label="%d of %d" data-card>
            <picture>
              <source type="image/webp" srcset="%s.webp">
              <img src="%s.jpg" width="1080" height="1080" alt="%s" loading="lazy" decoding="async">
            </picture>
          </figure>"""
            % (i, n, base, base, esc(alt))
        )

    save_name = "pawcare-%s-card-1.jpg" % post["slug"]
    x_url = "https://twitter.com/intent/tweet?url=%s&text=%s" % (
        urllib.parse.quote(canonical, safe=""),
        urllib.parse.quote(share_text, safe=""),
    )
    pin_url = "https://pinterest.com/pin/create/button/?url=%s&media=%s&description=%s" % (
        urllib.parse.quote(canonical, safe=""),
        urllib.parse.quote(url("assets/carousel/%s/slide-1.jpg" % post["slug"]), safe=""),
        urllib.parse.quote(share_text, safe=""),
    )

    return """
    <section class="post-cards" id="summary-cards" aria-labelledby="cards-title">
      <header class="cards-head">
        <p class="cards-kicker">Save &amp; share</p>
        <h2 id="cards-title">%s</h2>
        %s
      </header>
      <div class="cards" data-carousel data-count="%d">
        <div class="cards-track" data-track role="group" aria-roledescription="carousel"
             aria-label="Summary cards for this guide" tabindex="0">%s
        </div>
        <div class="cards-bar">
          <button class="cards-step" type="button" data-step="-1" aria-label="Previous card" disabled>
            <svg viewBox="0 0 16 16" aria-hidden="true" focusable="false"><path d="M10.5 2.5 5 8l5.5 5.5" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></svg>
          </button>
          <p class="cards-count" aria-live="polite" aria-label="Card 1 of %d"><span data-count-current>1</span><span class="cards-count-sep" aria-hidden="true">/</span><span>%d</span></p>
          <button class="cards-step" type="button" data-step="1" aria-label="Next card">
            <svg viewBox="0 0 16 16" aria-hidden="true" focusable="false"><path d="M5.5 2.5 11 8l-5.5 5.5" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></svg>
          </button>
        </div>
        <div class="cards-actions">
          <a class="cards-action cards-action--primary" data-save href="%sassets/carousel/%s/slide-1.jpg" download="%s">Save card</a>
          <button class="cards-action" type="button" data-share>Share</button>
          <a class="cards-action" data-x href="%s" rel="noopener" target="_blank">X</a>
          <a class="cards-action" data-pin href="%s" rel="noopener" target="_blank">Pinterest</a>
          <button class="cards-action" type="button" data-copy>Copy link</button>
        </div>
        <p class="cards-toast" data-toast role="status" aria-live="polite"></p>
      </div>
    </section>""" % (
        esc(title),
        ('<p class="cards-deck">%s</p>' % inline(deck)) if deck else "",
        n,
        "".join(figures),
        n,
        n,
        prefix,
        post["slug"],
        save_name,
        esc(x_url),
        esc(pin_url),
    )


def build_post(post: dict) -> str:
    global _PREFIX
    _PREFIX = "../"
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

    hero_html = ""
    if post["hero_image"] and (ROOT / post["hero_image"]).exists():
        hero_html = """
    <figure class="post-hero">
      <div class="plate-frame">%s</div>
      <figcaption><span>%s</span><span>%s</span></figcaption>
    </figure>""" % (
            photo_markup(
                post["hero_image"],
                post.get("image_alt") or post["title"],
                "(min-width: 1000px) 960px, 100vw",
                eager=True,
            ),
            inline(post.get("hero_caption") or ""),
            inline(post.get("hero_credit") or "Illustration: PawCare Guide"),
        )

    canonical = url("posts/%s.html" % post["slug"])
    share_image = post["og_image"] or url("assets/og/pawcare-guide.jpg")
    share_html = (
        '<div class="share"><span>Share</span>'
        '<a href="https://twitter.com/intent/tweet?url=%s&text=%s" rel="noopener">X</a>'
        '<a href="https://pinterest.com/pin/create/button/?url=%s&media=%s&description=%s" rel="noopener">Pinterest</a>'
        '<a href="https://www.facebook.com/sharer/sharer.php?u=%s" rel="noopener">Facebook</a>'
        "</div>"
        % (
            urllib.parse.quote(canonical, safe=""),
            urllib.parse.quote(post["title"], safe=""),
            urllib.parse.quote(canonical, safe=""),
            urllib.parse.quote(share_image, safe=""),
            urllib.parse.quote(post["title"], safe=""),
            urllib.parse.quote(canonical, safe=""),
        )
    )

    images = [share_image]
    if post["hero_image"]:
        images.insert(0, url("assets/img/%s-1600.jpg" % Path(post["hero_image"]).stem))

    article_ld = {
        "@context": "https://schema.org",
        "@type": "Article",
        "@id": canonical + "#article",
        "headline": post["title"],
        "description": post["description"],
        "abstract": summary_text(post["tldr"][0]) if post["tldr"] else post["description"],
        "image": images,
        "datePublished": iso_date(post["date"]),
        "dateModified": iso_date(post["updated"]),
        "inLanguage": "en",
        "isAccessibleForFree": True,
        "articleSection": post["category"],
        "keywords": ", ".join(post["tags"]),
        "wordCount": len(strip_tags(post["html"]).split()),
        "author": {"@id": url("about.html") + "#author"},
        "publisher": {"@id": url() + "#organization"},
        "mainEntityOfPage": {"@type": "WebPage", "@id": canonical},
        "isPartOf": {"@id": url() + "#website"},
    }
    faq_ld = {
        "@context": "https://schema.org",
        "@type": "FAQPage",
        "@id": canonical + "#faq",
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
            {"@type": "ListItem", "position": 3, "name": post["title"], "item": canonical},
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
        <span class="byline">{esc(SITE['author'])}</span>
        <span>Published <time datetime="{post['date']}">{human_date(post['date'])}</time></span>
        <span>Reviewed <time datetime="{post['updated']}">{human_date(post['updated'])}</time></span>
        <span>{esc(post['reading'] or '6')} min read</span>
      </p>
    </header>
    {hero_html}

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

    {cards_block(post)}

    <section class="post-faq" aria-labelledby="faq-title">
      <h2 id="faq-title">Frequently asked questions</h2>
      {faq_html}
    </section>

    <section class="post-sources" aria-labelledby="sources-title">
      <h2 id="sources-title">Sources</h2>
      <ol>{sources_html}</ol>
      <p class="source-note">{esc(post['source_note'] or DEFAULT_SOURCE_NOTE)}</p>
    </section>

    <aside class="post-disclaimer">
      <p><strong>Not veterinary advice.</strong> {esc(post['disclaimer'] or DEFAULT_DISCLAIMER)}</p>
    </aside>

    <footer class="post-foot">
      <div class="tag-row">{tags_html}</div>
      {share_html}
      <p><a class="link-arrow" href="../index.html#guides">All guides</a></p>
    </footer>
  </div>
</article>
"""
    return shell(
        title="%s | %s" % (post["title"], SITE["name"]),
        description=post["description"],
        canonical=canonical,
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


# --------------------------------------------------------------------------
# contact form (backend-less, spam-gated)
# --------------------------------------------------------------------------

def contact_form() -> str:
    """The contact form.

    The form posts to FormSubmit, which forwards each submission to the editor's
    inbox. The endpoint is stored base64'd in site.config.json so the address is
    not sitting in plain text for a scraper to lift, and the action is set by
    assets/main.js; the submit button stays disabled until it is. The honeypot
    field plus a minimum fill time turn away most bots before that.
    """
    endpoint_b64 = SITE.get("contact_endpoint_b64", "")
    next_url = url("contact.html") + "?sent=1"
    topics = [
        "A correction to a guide",
        "A question about my pet",
        "A privacy or data request",
        "Something else",
    ]
    options = "".join('<option value="%s">%s</option>' % (esc(t), esc(t)) for t in topics)
    return f"""
<div class="form-card" id="contact-form">
  <h2>Send a message</h2>
  <p class="form-intro">Corrections, questions and privacy requests. Write in English or
    Korean; replies come from the editor, usually within a few days.</p>

  <form class="contact-form" method="POST" action="" data-endpoint="{endpoint_b64}" data-sent-note="Message sent. Thank you - it is in the editor's inbox.">
    <div class="field">
      <label for="cf-name">Your name</label>
      <input type="text" id="cf-name" name="name" required maxlength="80" autocomplete="name">
    </div>
    <div class="field">
      <label for="cf-email">Email</label>
      <input type="email" id="cf-email" name="email" required maxlength="120" autocomplete="email">
    </div>
    <div class="field">
      <label for="cf-topic">What is this about?</label>
      <select id="cf-topic" name="topic" required>
        {options}
      </select>
    </div>
    <div class="field">
      <label for="cf-message">Message</label>
      <p class="field-hint">The page address helps if it is about a guide.</p>
      <textarea id="cf-message" name="message" required maxlength="4000"></textarea>
    </div>

    <div class="hp" aria-hidden="true">
      <label for="cf-company" aria-hidden="true">Leave this field empty</label>
      <input type="text" id="cf-company" name="_honey" tabindex="-1" autocomplete="off" aria-hidden="true">
    </div>

    <input type="hidden" name="_subject" value="PawCare Guide: contact form">
    <input type="hidden" name="_template" value="table">
    <input type="hidden" name="_captcha" value="false">
    <input type="hidden" name="_next" value="{next_url}">

    <p class="form-status" id="formStatus" role="status" aria-live="polite"></p>
    <div class="form-foot">
      <button class="btn" type="submit" disabled>Send message</button>
      <p class="form-note">No email address is published on this page. Your message goes
        straight to the editor's inbox and is not used for anything else.</p>
    </div>
    <noscript>
      <p class="form-note">This form needs JavaScript. You can also open an issue at
        <a href="https://github.com/eompty">github.com/eompty</a>.</p>
    </noscript>
  </form>
</div>
"""


def build_contact() -> str:
    raw = (ROOT / "pages" / "contact.md").read_text(encoding="utf-8")
    meta, body_md = parse_front_matter(raw)
    ld = {
        "@context": "https://schema.org",
        "@type": "ContactPage",
        "@id": url("contact.html"),
        "name": meta.get("title", "Contact"),
        "url": url("contact.html"),
        "description": meta.get("description", SITE["description"]),
        "inLanguage": "en",
        "isPartOf": {"@id": url() + "#website"},
        "publisher": {"@id": url() + "#organization"},
    }
    body = f"""
<div class="wrap page-wrap">
  <nav class="crumbs" aria-label="Breadcrumb">
    <a href="index.html">Home</a><span aria-hidden="true">/</span>
    <span>Contact</span>
  </nav>
  <header class="page-head">
    <p class="kicker">Contact</p>
    <h1>{esc(meta.get('title', 'Contact'))}</h1>
    <p class="post-standfirst">{esc(meta.get('description', ''))}</p>
  </header>

  <div class="contact-grid">
    {contact_form()}
    <aside class="contact-aside">
      {md_to_html(body_md)}
    </aside>
  </div>
</div>
"""
    return shell(
        title="%s | %s" % (meta.get("title", "Contact"), SITE["name"]),
        description=meta.get("description", SITE["description"]),
        canonical=url("contact.html"),
        body=body,
        head_extra=jsonld(ld),
        body_class="page-contact",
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
        # 09:00 Pacific on the publication date, with the real offset for that
        # day (-08:00 PST, -07:00 PDT). A bare +0000 put the item eight hours
        # early in every reader.
        pub = publish_moment(post["date"])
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
                pub.strftime("%a, %d %b %Y %H:%M:%S %z"),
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
        "%s is a static, ad-light reference site for dog and cat owners, published by %s"
        " at %s. Each guide" % (SITE["name"], SITE.get("publisher", "EomBlog"),
                                SITE.get("base_url", "https://eomblog.com")),
        "opens with a three-line answer, gives measurable amounts and a table, names the",
        "veterinary source for every claim (AVMA, AAHA, Cornell, Merck Veterinary Manual,",
        "ASPCA, WSAVA, USDA FoodData Central) and carries published and",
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
  <p class="post-standfirst">The guide you wanted isn't here. Every guide is listed on
    the <a href="{{prefix}}index.html#guides">guides index</a>, and the
    <a href="{{sitemap}}">sitemap</a> lists every page on the site.</p>
  <p><a class="btn" href="{{prefix}}index.html">Back to the guides</a></p>
</div>
"""
    body = body.replace("{{prefix}}", prefix).replace("{{sitemap}}", url("sitemap.xml"))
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
        analytics=False,
    )


# --------------------------------------------------------------------------
# optional OG cards
# --------------------------------------------------------------------------


FONT_DIR = ROOT / "tools" / "fonts"
CREAM = (247, 243, 236)
INK = (23, 22, 15)
PINE = (34, 65, 47)
CLAY = (168, 69, 44)


def _font(name: str, size: int):
    from PIL import ImageFont

    return ImageFont.truetype(str(FONT_DIR / name), size)


def _wrap(draw, text: str, font, width: int) -> list[str]:
    words, lines, line = text.split(), [], ""
    for word in words:
        trial = (line + " " + word).strip()
        if draw.textlength(trial, font=font) <= width:
            line = trial
        else:
            if line:
                lines.append(line)
            line = word
    if line:
        lines.append(line)
    return lines


def _cover(path: Path, width: int, height: int):
    """Crop-to-fill, so a 3:2 photo fits any card without stretching."""
    from PIL import Image

    im = Image.open(path).convert("RGB")
    scale = max(width / im.width, height / im.height)
    im = im.resize((round(im.width * scale), round(im.height * scale)), Image.LANCZOS)
    left = (im.width - width) // 2
    top = (im.height - height) // 2
    return im.crop((left, top, left + width, top + height))


def _draw_mark(draw, x: float, y: float, size: float, color, weight: float) -> None:
    """The arch-and-pip brandmark, drawn with lines so it works on any background."""
    r = size / 2
    cx = x + r
    draw.arc([x, y, x + size, y + size], 180, 360, fill=color, width=round(weight))
    draw.line([(x + weight / 2, y + r), (x + weight / 2, y + size)], fill=color, width=round(weight))
    draw.line([(x + size - weight / 2, y + r), (x + size - weight / 2, y + size)], fill=color, width=round(weight))
    pip_w = size * 0.25
    pip_top = y + size * 0.46
    draw.polygon(
        [
            (cx, pip_top),
            (cx - pip_w / 2, pip_top + size * 0.3),
            (cx + pip_w / 2, pip_top + size * 0.3),
        ],
        fill=color,
    )
    draw.ellipse(
        [cx - pip_w / 2, pip_top + size * 0.18, cx + pip_w / 2, pip_top + size * 0.5],
        fill=color,
    )


def _shade_bottom(img, from_ratio: float = 0.3, alpha: int = 252):
    from PIL import Image, ImageDraw

    W, H = img.size
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    start = int(H * from_ratio)
    for y in range(start, H):
        t = (y - start) / max(1, H - start)
        d.line([(0, y), (W, y)], fill=(18, 17, 14, int(alpha * (t ** 1.25))))
    return Image.alpha_composite(img.convert("RGBA"), overlay)


def _share_card(photo: Path | None, kicker: str, title: str, footer: str, out: Path,
                W: int = 1200, H: int = 630, title_size: int = 70, mark: bool = True) -> None:
    """A 1200x630 Open Graph card: photo, bottom shade, kicker, serif headline."""
    from PIL import Image, ImageDraw

    if photo and photo.exists():
        base = _cover(photo, W, H)
        img = _shade_bottom(base)
    else:
        img = Image.new("RGBA", (W, H), CREAM + (255,))
        d0 = ImageDraw.Draw(img)
        d0.rectangle([0, 0, W, 10], fill=PINE)

    draw = ImageDraw.Draw(img)
    pad = 72
    f_kick = _font("Inter-500.ttf", 21)
    f_title = _font("Fraunces-600.ttf", title_size)
    f_foot = _font("Inter-400.ttf", 19)

    if mark:
        # the top of the frame decides whether the mark reads better in ink or cream
        light_top = True
        if photo and photo.exists():
            corner = img.convert("L").crop((0, 0, 300, 150))
            light_top = (sum(corner.getdata()) / (300 * 150)) > 128
        _draw_mark(draw, pad, 46, 44, PINE if light_top else CREAM, 6)

    kicker = kicker.upper()
    title_lines = _wrap(draw, title, f_title, W - pad * 2)
    line_h = round(title_size * 1.12)
    block_h = len(title_lines) * line_h
    y_title = H - pad - 34 - block_h
    draw.text((pad, y_title - 40), kicker, font=f_kick, fill=(236, 226, 208) if photo else PINE)
    for i, line in enumerate(title_lines):
        draw.text((pad, y_title + i * line_h), line, font=f_title, fill=CREAM if photo else INK)
    draw.text((pad, H - pad + 2), footer, font=f_foot, fill=(228, 219, 203) if photo else (114, 105, 91))
    img.convert("RGB").save(out, format="JPEG", quality=86, optimize=True, progressive=True)


def _pin_card(photo: Path | None, kicker: str, title: str, deck: str, footer: str, out: Path) -> None:
    """A 2:3 vertical card for Pinterest: photo on top, hook and promise below."""
    from PIL import Image, ImageDraw

    W, H = 1000, 1500
    img = Image.new("RGBA", (W, H), CREAM + (255,))
    top_h = 800
    if photo and photo.exists():
        img.paste(_cover(photo, W, top_h), (0, 0))
    draw = ImageDraw.Draw(img)

    pad = 78
    _draw_mark(draw, pad, top_h + 48, 38, PINE, 5)
    draw.text((pad + 54, top_h + 56), "PAWCARE GUIDE", font=_font("Inter-500.ttf", 20), fill=PINE)
    draw.text((pad, top_h + 110), kicker.upper(), font=_font("Inter-500.ttf", 20), fill=CLAY)

    # title: largest size that fits three lines above the deck
    y_title = top_h + 152
    room = 1250 - y_title
    chosen, lines = 88, []
    for size in range(88, 55, -4):
        f = _font("Fraunces-600.ttf", size)
        lines = _wrap(draw, title, f, W - pad * 2)
        if len(lines) <= 3 and len(lines) * round(size * 1.1) <= room:
            chosen = size
            break
    line_h = round(chosen * 1.1)
    for i, line in enumerate(lines[:3]):
        draw.text((pad, y_title + i * line_h), line, font=_font("Fraunces-600.ttf", chosen), fill=INK)

    f_deck = _font("Inter-400.ttf", 32)
    y_deck = y_title + len(lines[:3]) * line_h + 18
    for i, line in enumerate(_wrap(draw, deck, f_deck, W - pad * 2)[:2]):
        draw.text((pad, y_deck + i * 44), line, font=f_deck, fill=(59, 56, 46))

    draw.line([(pad, H - 118), (W - pad, H - 118)], fill=(220, 208, 188), width=2)
    draw.text((pad, H - 92), footer, font=_font("Inter-400.ttf", 23), fill=(114, 105, 91))
    img.convert("RGB").save(out, format="JPEG", quality=86, optimize=True, progressive=True)


def make_og_cards(posts: list[dict]) -> None:
    try:
        from PIL import Image, ImageDraw  # noqa: F401
    except Exception:
        print("  (Pillow not installed: skipping OG card images)")
        return

    out_dir = ROOT / "assets" / "og"
    out_dir.mkdir(parents=True, exist_ok=True)
    host = HOST + PATH_PREFIX

    home_photo = None
    for candidate in (SITE.get("home_hero"), posts[0]["hero_image"] if posts else ""):
        if candidate and (ROOT / candidate).exists():
            home_photo = ROOT / candidate
            break

    _share_card(
        home_photo,
        "PawCare Guide \u00b7 by EomBlog",
        "Answer first. Sources named.",
        host,
        out_dir / "pawcare-guide.jpg",
    )

    for post in posts:
        photo = ROOT / post["hero_image"] if post["hero_image"] else None
        _share_card(
            photo,
            "%s \u00b7 %s" % (SITE["name"], post["category"]),
            post["title"],
            host,
            out_dir / ("%s.jpg" % post["slug"]),
            title_size=64,
        )
        _pin_card(
            photo,
            post["category"],
            post.get("og_hook") or post["title"],
            post.get("og_deck") or post["description"],
            host + "/posts/%s.html" % post["slug"],
            out_dir / ("%s-pinterest.jpg" % post["slug"]),
        )
        post["og_image"] = url("assets/og/%s.jpg" % post["slug"])

    # home-screen icon: the brandmark in cream on pine
    size = 180
    icon = Image.new("RGB", (size, size), PINE)
    di = ImageDraw.Draw(icon)
    _draw_mark(di, 40, 46, 100, CREAM, 13)
    icon.save(ROOT / "assets" / "apple-touch-icon.png", optimize=True)
    print("  OG cards: assets/og/*.jpg")


# --------------------------------------------------------------------------
# main
# --------------------------------------------------------------------------


def main() -> None:
    posts = load_posts()
    make_og_cards(posts)

    # Summary cards: the 1:1 images at the end of every guide, drawn from the same
    # front matter the page is built from.
    cards_made = {}
    try:
        sys.path.insert(0, str(ROOT / "tools"))
        import carousel as carousel_mod  # noqa: E402  (needs Pillow)

        cards_made = carousel_mod.make_all(posts, HOST + PATH_PREFIX)
        if cards_made:
            print("  Summary cards: %s" % ", ".join(
                "assets/carousel/%s (%d)" % (slug, count) for slug, count in cards_made.items()))
    except Exception as exc:  # noqa: BLE001 - Pillow missing or a bad slide must not stop the site
        print("  (Summary cards skipped: %s)" % exc)

    # rebuild post pages once og_image paths are known
    (ROOT / "index.html").write_text(build_index(posts), encoding="utf-8")
    (ROOT / "about.html").write_text(build_about(posts), encoding="utf-8")
    (ROOT / "contact.html").write_text(build_contact(), encoding="utf-8")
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

    # The visual floor every guide has to clear: a hook image, three photographs in total and
    # two infographics in the body.
    problems = []
    for post in posts:
        if not post["hero_image"]:
            problems.append("%s: no hero_image (every guide needs a hook image)" % post["slug"])
        elif not post["image_alt"]:
            problems.append("%s: hero_image without image_alt" % post["slug"])
        if post["photos"] < 3:
            problems.append(
                "%s: %d photo(s); every guide needs at least 3 photographs, the hero included"
                % (post["slug"], post["photos"])
            )
        if post["infographics"] < 2:
            problems.append(
                "%s: %d infographic(s); every guide needs at least 2 figures in the body"
                % (post["slug"], post["infographics"])
            )
        slides = post.get("carousel") or []
        if not slides:
            problems.append(
                "%s: no summary carousel; every guide ends with 4-5 saved-and-shared cards"
                % post["slug"]
            )
        elif not 4 <= len(slides) <= 5:
            problems.append(
                "%s: %d summary card(s); the standard is 4 or 5" % (post["slug"], len(slides))
            )
        else:
            for i, slide in enumerate(slides, 1):
                if not slide.get("alt"):
                    problems.append(
                        "%s: summary card %d has no alt text" % (post["slug"], i)
                    )
                if not (ROOT / "assets" / "carousel" / post["slug"] / ("slide-%d.jpg" % i)).exists():
                    problems.append(
                        "%s: summary card %d was not rendered (is Pillow installed?)"
                        % (post["slug"], i)
                    )
    for item in problems:
        print("  WARNING " + item)
    if problems and "--strict" in sys.argv:
        print("  (strict mode: failing the build on the warnings above)")
        sys.exit(1)

    print("Built %d page(s): index, about, contact, 404, %d post(s), sitemap, rss, llms"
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
