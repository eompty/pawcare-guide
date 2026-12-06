#!/usr/bin/env python3
"""
Summary-card renderer for PawCare Guide.

Every guide ends with a 4-5 card "short version" that the reader can swipe
through and save as an image. The cards are drawn with Pillow from the
`carousel:` block in the post's front matter, so the images can never drift
away from the words on the page:

    carousel_title: The guide, on five cards
    carousel_deck: One line about what the cards are for.
    carousel:
      - kind: hook
        kicker: The 10-second answer
        title: Can dogs eat apples?
        lead: One or two sentences of the answer.
        note: Five cards - safe parts, portions, prep, what to skip
        photo: assets/src/apple-hero.jpg
        alt: What the picture shows
      - kind: split      # a two-column safe / danger card
        left_label: Safe
        left:
          - Flesh, peeled or unpeeled
        right_label: Danger
        right:
          - Seeds - a cyanide compound
      - kind: bars       # one bar per row: "label | value | sub-line"
      - kind: steps      # "Title | one-line detail"
      - kind: list       # bullets, plus an optional aside_label / aside block

Output, per guide:

    assets/carousel/<slug>/slide-1.jpg ... slide-5.jpg   (1080 x 1350, 4:5)
    assets/carousel/<slug>/slide-1.webp ...             (same size, smaller)

The JPEG is the file a reader saves and the file Pinterest and X take; the
WebP is what the page loads.
"""

from __future__ import annotations

import re
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
FONT_DIR = ROOT / "tools" / "fonts"

W, H = 1080, 1350  # 4:5, the shape Instagram, Pinterest and a phone screenshot agree on
PAD = 84

PAPER = (246, 242, 234)      # #f6f2ea linen
PINE = (34, 65, 47)          # #22412f
PINE_SOFT = (228, 234, 224)
CLAY = (168, 69, 44)         # #a8452c
CLAY_SOFT = (244, 227, 216)
INK = (23, 22, 15)
INK_2 = (59, 56, 46)
MUTED = (114, 105, 91)
LINE = (224, 213, 194)
CREAM = (247, 243, 236)

KINDS = ("hook", "split", "bars", "steps", "list")

_FONTS: dict[tuple[str, int], ImageFont.FreeTypeFont] = {}


def font(name: str, size: int):
    key = (name, size)
    if key not in _FONTS:
        _FONTS[key] = ImageFont.truetype(str(FONT_DIR / name), size)
    return _FONTS[key]


SERIF = "Fraunces-600.ttf"
SANS = "Inter-400.ttf"
SANS_MED = "Inter-500.ttf"


# ---------------------------------------------------------------- text tools

def clean(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        value = value[1:-1]
    return value


def wrap(draw, text: str, fnt, width: int) -> list[str]:
    words, lines, line = text.split(), [], ""
    for word in words:
        trial = (line + " " + word).strip()
        if draw.textlength(trial, font=fnt) <= width or not line:
            line = trial
        else:
            lines.append(line)
            line = word
    if line:
        lines.append(line)
    return lines


def tracked(draw, xy, text: str, fnt, fill, tracking: float = 2.4) -> float:
    """Draw uppercase Inter with a little letter-spacing - the brand bar look."""
    total = sum(draw.textlength(ch, font=fnt) for ch in text) + tracking * (len(text) - 1)
    x, y = xy
    for ch in text:
        draw.text((x, y), ch, font=fnt, fill=fill)
        x += draw.textlength(ch, font=fnt) + tracking
    return total


def paragraph(draw, xy, text: str, fnt, fill, width: int, leading: float) -> int:
    """Draw wrapped text; return the y just below the last line."""
    x, y = xy
    for line in wrap(draw, text, fnt, width):
        draw.text((x, y), line, font=fnt, fill=fill)
        y += leading
    return y


def para_height(draw, text: str, fnt, width: int, leading: float) -> float:
    return len(wrap(draw, text, fnt, width)) * leading


def fit_title(draw, text: str, width: int, max_lines: int, top: int = 82, bottom: int = 60):
    """Largest Fraunces size that keeps a title inside `max_lines` lines."""
    for size in range(top, bottom - 1, -2):
        fnt = font(SERIF, size)
        lines = wrap(draw, text, fnt, width)
        if len(lines) <= max_lines:
            return fnt, size, lines
    fnt = font(SERIF, bottom)
    return fnt, bottom, wrap(draw, text, fnt, width)[:max_lines]


# ---------------------------------------------------------------- brand frame

def draw_mark(draw, x: float, y: float, size: float, color, weight: float) -> None:
    """The arch-and-pip brandmark, the same one the site uses."""
    r = size / 2
    cx = x + r
    draw.arc([x, y, x + size, y + size], 180, 360, fill=color, width=round(weight))
    draw.line([(x + weight / 2, y + r), (x + weight / 2, y + size)], fill=color, width=round(weight))
    draw.line([(x + size - weight / 2, y + r), (x + size - weight / 2, y + size)], fill=color, width=round(weight))
    pip_w = size * 0.25
    pip_top = y + size * 0.46
    draw.polygon(
        [(cx, pip_top), (cx - pip_w / 2, pip_top + size * 0.3), (cx + pip_w / 2, pip_top + size * 0.3)],
        fill=color,
    )
    draw.ellipse([cx - pip_w / 2, pip_top + size * 0.18, cx + pip_w / 2, pip_top + size * 0.5], fill=color)


def frame(draw, page: str, footer: str) -> None:
    """Top and bottom mini brand bars."""
    draw.rectangle([0, 0, W, 104], fill=CREAM)
    draw.rectangle([0, 0, W, 8], fill=PINE)
    draw_mark(draw, PAD, 46, 38, PINE, 5)
    tracked(draw, (PAD + 52, 53), "PAWCARE GUIDE", font(SANS_MED, 20), PINE, 2.6)
    draw.text((W - PAD, 53), "eomblog.com", font=font(SANS, 21), fill=MUTED, anchor="ra")

    draw.line([(PAD, H - 104), (W - PAD, H - 104)], fill=LINE, width=2)
    draw.text((PAD, H - 72), footer, font=font(SANS, 21), fill=MUTED)
    draw.text((W - PAD, H - 74), page, font=font(SANS_MED, 22), fill=PINE, anchor="ra")


def kicker(draw, y: int, text: str) -> int:
    tracked(draw, (PAD, y), text.upper(), font(SANS_MED, 22), CLAY, 3.2)
    return y + 44


def heading(draw, y: int, data: dict, top: int = 60, bottom: int = 46) -> int:
    """Kicker + serif title; returns the y under the title."""
    y = kicker(draw, y, data.get("kicker", ""))
    title_fnt, size, lines = fit_title(draw, data.get("title", ""), W - PAD * 2, 2, top, bottom)
    for line in lines:
        draw.text((PAD, y), line, font=title_fnt, fill=INK)
        y += round(size * 1.12)
    return y


# ---------------------------------------------------------------- slide kinds

def slide_hook(img, draw, data: dict, page: str, footer: str) -> None:
    """Photo on top, cream answer panel below."""
    panel_y = 726
    photo_path = ROOT / data["photo"] if data.get("photo") else None
    if photo_path and photo_path.exists():
        photo = Image.open(photo_path).convert("RGB")
        scale = max(W / photo.width, panel_y / photo.height)
        photo = photo.resize((round(photo.width * scale), round(photo.height * scale)), Image.LANCZOS)
        focus = float(data.get("photo_focus", 0.5))
        left = (photo.width - W) // 2
        top = round((photo.height - panel_y) * focus)
        img.paste(photo.crop((left, top, left + W, top + panel_y)), (0, 0))
    draw.rectangle([0, panel_y, W, H], fill=PAPER)
    draw.rectangle([0, panel_y, W, panel_y + 3], fill=PINE)
    frame(draw, page, footer)

    y = kicker(draw, panel_y + 92, data.get("kicker", "The short answer"))
    title_fnt, size, lines = fit_title(draw, data.get("title", ""), W - PAD * 2, 2, 78, 56)
    for line in lines:
        draw.text((PAD, y), line, font=title_fnt, fill=INK)
        y += round(size * 1.1)
    y += 22
    y = paragraph(draw, (PAD, y), data.get("lead", ""), font(SANS, 30), INK_2, W - PAD * 2, 43)
    if data.get("note"):
        draw.line([(PAD, y + 16), (PAD + 46, y + 16)], fill=CLAY, width=3)
        paragraph(draw, (PAD, y + 32), data["note"], font(SANS_MED, 21), CLAY, W - PAD * 2, 29)


def _mark_ok(draw, x: float, y: float, color) -> None:
    draw.ellipse([x, y, x + 34, y + 34], outline=color, width=3)
    draw.line([(x + 9, y + 19), (x + 15, y + 25)], fill=color, width=3)
    draw.line([(x + 15, y + 25), (x + 25, y + 12)], fill=color, width=3)


def _mark_no(draw, x: float, y: float, color) -> None:
    draw.ellipse([x, y, x + 34, y + 34], outline=color, width=3)
    draw.line([(x + 11, y + 12), (x + 23, y + 24)], fill=color, width=3)
    draw.line([(x + 23, y + 12), (x + 11, y + 24)], fill=color, width=3)


def slide_split(img, draw, data: dict, page: str, footer: str) -> None:
    """Two tinted panels, safe on the left and danger on the right."""
    frame(draw, page, footer)
    top = heading(draw, 168, data, 62, 46) + 44
    bottom = H - 236

    gap = 40
    col_w = (W - PAD * 2 - gap) // 2
    for col, (label_key, items_key, color, soft, mark) in enumerate(
        (
            ("left_label", "left", PINE, PINE_SOFT, _mark_ok),
            ("right_label", "right", CLAY, CLAY_SOFT, _mark_no),
        )
    ):
        x = PAD + col * (col_w + gap)
        draw.rounded_rectangle([x, top, x + col_w, bottom], radius=6, fill=soft)
        label = data.get(label_key, "Safe" if col == 0 else "Danger").upper()
        chip_fnt = font(SANS_MED, 21)
        chip_w = draw.textlength(label, font=chip_fnt) + 56
        draw.rounded_rectangle([x + 30, top + 30, x + 30 + chip_w, top + 76], radius=23, fill=color)
        draw.text((x + 58, top + 41), label, font=chip_fnt, fill=CREAM)

        iy = top + 118
        items = data.get(items_key, [])
        if items:
            # centre the list in the panel, so the card reads as composed rather than
            # top-heavy: same air above the first item as below the last
            heights = [para_height(draw, item, font(SANS, 27), col_w - 110, 36) for item in items]
            gap = 28
            block = sum(heights) + gap * (len(items) - 1)
            iy = top + 118 + max(0, (bottom - 24 - (top + 118) - block) / 2)
            for item, h in zip(items, heights):
                mark(draw, x + 30, iy + 2, color)
                paragraph(draw, (x + 80, iy - 2), item, font(SANS, 27), INK_2, col_w - 110, 36)
                iy += h + gap

    if data.get("note"):
        ny = bottom + 36
        draw.line([(PAD, ny), (W - PAD, ny)], fill=LINE, width=2)
        paragraph(draw, (PAD, ny + 26), data["note"], font(SANS, 23), MUTED, W - PAD * 2, 32)


def slide_bars(img, draw, data: dict, page: str, footer: str) -> None:
    """One bar per body weight, the bar length in wedges, rows spread down the card."""
    frame(draw, page, footer)
    top = heading(draw, 168, data, 60, 44) + 44
    bottom = H - 252

    rows = [[cell.strip() for cell in clean(r).split("|")] for r in data.get("rows", [])]
    if not rows:
        return
    peak = max((int(re.sub(r"[^0-9]", "", r[1]) or 1) for r in rows if len(r) > 1), default=1)

    label_w = 306
    bar_x = PAD + label_w + 18
    bar_w = W - PAD - 200 - bar_x
    row_h = (bottom - top) / len(rows)
    for i, row in enumerate(rows):
        y = top + round(row_h * i)
        if i:
            draw.line([(PAD, y - 14), (W - PAD, y - 14)], fill=LINE, width=2)
        label = row[0]
        value = row[1] if len(row) > 1 else ""
        sub = row[2] if len(row) > 2 else ""
        draw.text((PAD, y + 22), label, font=font(SANS_MED, 29), fill=INK)
        count = int(re.sub(r"[^0-9]", "", value) or 0)
        draw.rounded_rectangle([bar_x, y + 28, bar_x + bar_w, y + 64], radius=6, fill=PINE_SOFT)
        filled = max(20, round(bar_w * count / peak)) if peak else 0
        draw.rounded_rectangle([bar_x, y + 28, bar_x + filled, y + 64], radius=6, fill=PINE)
        draw.text((W - PAD, y + 24), "%s wedges" % count, font=font(SANS_MED, 27), fill=PINE, anchor="ra")
        if sub:
            draw.text((bar_x, y + 78), sub, font=font(SANS, 22), fill=MUTED)

    if data.get("note"):
        ny = bottom + 30
        draw.line([(PAD, ny), (W - PAD, ny)], fill=LINE, width=2)
        paragraph(draw, (PAD, ny + 26), data["note"], font(SANS, 23), MUTED, W - PAD * 2, 32)


def slide_steps(img, draw, data: dict, page: str, footer: str) -> None:
    """Numbered steps, spread down the card."""
    frame(draw, page, footer)
    top = heading(draw, 168, data, 60, 44) + 40
    bottom = H - 252

    steps = [[cell.strip() for cell in clean(s).split("|")] for s in data.get("steps", [])]
    if not steps:
        return
    row_h = (bottom - top) / len(steps)
    for i, step in enumerate(steps, 1):
        y = top + round(row_h * (i - 1))
        head = step[0]
        detail = step[1] if len(step) > 1 else ""
        draw.text((PAD, y - 10), "%02d" % i, font=font(SERIF, 54), fill=CLAY)
        tx = PAD + 96
        draw.text((tx, y), head, font=font(SANS_MED, 31), fill=INK)
        if detail:
            paragraph(draw, (tx, y + 46), detail, font(SANS, 24), MUTED, W - tx - PAD, 33)
        if i < len(steps):
            draw.line([(tx, y + row_h - 24), (W - PAD, y + row_h - 24)], fill=LINE, width=2)

    if data.get("note"):
        ny = bottom + 30
        draw.line([(PAD, ny), (W - PAD, ny)], fill=LINE, width=2)
        paragraph(draw, (PAD, ny + 26), data["note"], font(SANS_MED, 22), CLAY, W - PAD * 2, 31)


def slide_list(img, draw, data: dict, page: str, footer: str) -> None:
    """Bullets spread down the card, with a tinted aside sitting above the note."""
    frame(draw, page, footer)
    top = heading(draw, 168, data, 58, 44) + 40
    note_y = H - 240

    body_fnt = font(SERIF, 31)
    label_h = 26 if data.get("aside_label") else 0
    pad = 38
    box_h = 0
    body_h = 0
    if data.get("aside"):
        body_h = para_height(draw, data["aside"], body_fnt, W - PAD * 2 - pad * 2, 42)
        box_h = pad * 2 + label_h + (18 if label_h else 0) + body_h
    box_bottom = note_y - 44
    box_top = box_bottom - box_h

    items = data.get("items", [])
    item_fnt = font(SANS, 28)
    widths = W - PAD * 2 - 48
    heights = [para_height(draw, item, item_fnt, widths, 38) for item in items]
    limit = (box_top - 40) if data.get("aside") else (note_y - 40)
    gap = 26
    if len(items) > 1:
        gap = max(26, min(88, (limit - top - sum(heights)) / (len(items) - 1)))
    y = top
    for item, h in zip(items, heights):
        draw.rectangle([PAD, y + 15, PAD + 26, y + 19], fill=CLAY)
        paragraph(draw, (PAD + 48, y - 2), item, item_fnt, INK_2, widths, 38)
        y += h + gap

    if data.get("aside"):
        draw.rounded_rectangle([PAD, box_top, W - PAD, box_bottom], radius=4, fill=PINE_SOFT)
        block_y = box_top + pad
        if data.get("aside_label"):
            tracked(draw, (PAD + pad, block_y), data["aside_label"].upper(), font(SANS_MED, 19), PINE, 2.6)
            block_y += label_h + 18
        paragraph(draw, (PAD + pad, block_y), data["aside"], body_fnt, INK_2, W - PAD * 2 - pad * 2, 42)

    if data.get("note"):
        draw.line([(PAD, note_y), (W - PAD, note_y)], fill=LINE, width=2)
        paragraph(draw, (PAD, note_y + 26), data["note"], font(SANS_MED, 22), CLAY, W - PAD * 2, 31)


RENDERERS = {
    "hook": slide_hook,
    "split": slide_split,
    "bars": slide_bars,
    "steps": slide_steps,
    "list": slide_list,
}


# ---------------------------------------------------------------- driver

def render(post: dict, out_dir: Path, host: str) -> list[Path]:
    """Draw every slide for one post. Returns the JPEG paths, in order."""
    slides = post.get("carousel") or []
    if not slides:
        return []
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    total = len(slides)
    post_url = "%s/posts/%s.html" % (host, post["slug"])

    for i, data in enumerate(slides, 1):
        kind = data.get("kind", "list")
        if kind not in RENDERERS:
            raise SystemExit("carousel: unknown slide kind %r in %s" % (kind, post["slug"]))
        page = "%02d / %02d" % (i, total)
        footer = "Save & share - %s" % host if i == total else post_url.replace("https://", "")
        canvas = Image.new("RGB", (W, H), PAPER)
        draw = ImageDraw.Draw(canvas)
        RENDERERS[kind](canvas, draw, data, page, footer)

        jpg = out_dir / ("slide-%d.jpg" % i)
        canvas.save(jpg, format="JPEG", quality=86, optimize=True, progressive=True)
        canvas.save(out_dir / ("slide-%d.webp" % i), format="WEBP", quality=84, method=6)
        paths.append(jpg)
    return paths


def make_all(posts: list[dict], host: str) -> dict[str, int]:
    """Render every post's cards; return {slug: count} for the build log."""
    made = {}
    for post in posts:
        if not post.get("carousel"):
            continue
        out = ROOT / "assets" / "carousel" / post["slug"]
        made[post["slug"]] = len(render(post, out, host))
        # a slide removed since the last build should not linger in the repo
        keep = {"slide-%d.%s" % (i, ext) for i in range(1, made[post["slug"]] + 1) for ext in ("jpg", "webp")}
        for stale in out.glob("slide-*"):
            if stale.name not in keep:
                stale.unlink()
    return made
