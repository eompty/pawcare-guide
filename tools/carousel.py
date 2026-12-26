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
      - kind: scale      # a banded axis: zones on a from/to scale, one line each
      - kind: steps      # "Title | one-line detail"
      - kind: list       # bullets, plus an optional aside_label / aside block

Output, per guide:

    assets/carousel/<slug>/slide-1.jpg ... slide-5.jpg   (1080 x 1080, 1:1)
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

W, H = 1080, 1080  # 1:1, so the card reads whole on a phone and on a wide screen
PAD = 78
BAR = 96  # the cream brand bar at the top and the footer band at the foot
NOTE_Y = H - 206  # the rule above the small print, shared by every layout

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

KINDS = ("hook", "split", "bars", "scale", "steps", "list")

# the four tones a `scale` band can take, from quiet to the one that means drive now
TONES = {
    "cold": (188, 198, 187),
    "ok": PINE,
    "warn": (196, 122, 84),
    "alarm": CLAY,
}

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
    draw.rectangle([0, 0, W, BAR], fill=CREAM)
    draw.rectangle([0, 0, W, 8], fill=PINE)
    draw_mark(draw, PAD, 38, 36, PINE, 5)
    tracked(draw, (PAD + 50, 46), "PAWCARE GUIDE", font(SANS_MED, 20), PINE, 2.6)
    draw.text((W - PAD, 46), "eomblog.com", font=font(SANS, 21), fill=MUTED, anchor="ra")

    draw.line([(PAD, H - BAR), (W - PAD, H - BAR)], fill=LINE, width=2)
    draw.text((PAD, H - 64), footer, font=font(SANS, 21), fill=MUTED)
    draw.text((W - PAD, H - 66), page, font=font(SANS_MED, 22), fill=PINE, anchor="ra")


CONTENT_TOP = 148  # the kicker of every text card starts here, under the brand bar


def kicker(draw, y: int, text: str) -> int:
    tracked(draw, (PAD, y), text.upper(), font(SANS_MED, 22), CLAY, 3.2)
    return y + 40


def heading(draw, y: int, data: dict, top: int = 58, bottom: int = 46) -> int:
    """Kicker + serif title; returns the y under the title."""
    y = kicker(draw, y, data.get("kicker", ""))
    title_fnt, size, lines = fit_title(draw, data.get("title", ""), W - PAD * 2, 2, top, bottom)
    for line in lines:
        draw.text((PAD, y), line, font=title_fnt, fill=INK)
        y += round(size * 1.1)
    return y


def note_block(draw, y: int, text: str, fnt, fill=MUTED) -> None:
    """The hairline plus one or two lines of small print under a layout."""
    draw.line([(PAD, y), (W - PAD, y)], fill=LINE, width=2)
    paragraph(draw, (PAD, y + 24), text, fnt, fill, W - PAD * 2, 30)


# ---------------------------------------------------------------- slide kinds

def slide_hook(img, draw, data: dict, page: str, footer: str) -> None:
    """Photo on top, cream answer panel below, sized from the answer itself."""
    title_fnt, size, lines = fit_title(draw, data.get("title", ""), W - PAD * 2, 2, 70, 52)
    lead_fnt = font(SANS, 29)
    note_fnt = font(SANS_MED, 21)
    body_h = 40 + len(lines) * round(size * 1.1) + 20
    body_h += para_height(draw, data.get("lead", ""), lead_fnt, W - PAD * 2, 41)
    if data.get("note"):
        body_h += 14 + para_height(draw, data["note"], note_fnt, W - PAD * 2, 28)
    panel_y = max(430, H - BAR - 40 - body_h - 54)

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

    y = kicker(draw, panel_y + 56, data.get("kicker", "The short answer"))
    for line in lines:
        draw.text((PAD, y), line, font=title_fnt, fill=INK)
        y += round(size * 1.1)
    y += 20
    y = paragraph(draw, (PAD, y), data.get("lead", ""), lead_fnt, INK_2, W - PAD * 2, 41)
    if data.get("note"):
        draw.line([(PAD, y + 14), (PAD + 44, y + 14)], fill=CLAY, width=3)
        paragraph(draw, (PAD, y + 28), data["note"], note_fnt, CLAY, W - PAD * 2, 28)


def _mark_ok(draw, x: float, y: float, color) -> None:
    draw.ellipse([x, y, x + 34, y + 34], outline=color, width=3)
    draw.line([(x + 9, y + 19), (x + 15, y + 25)], fill=color, width=3)
    draw.line([(x + 15, y + 25), (x + 25, y + 12)], fill=color, width=3)


def _mark_no(draw, x: float, y: float, color) -> None:
    draw.ellipse([x, y, x + 34, y + 34], outline=color, width=3)
    draw.line([(x + 11, y + 12), (x + 23, y + 24)], fill=color, width=3)
    draw.line([(x + 23, y + 12), (x + 11, y + 24)], fill=color, width=3)


def _mark_dot(draw, x: float, y: float, color) -> None:
    """A neutral marker: a ring with a dot, for panels that are both problems."""
    draw.ellipse([x, y, x + 34, y + 34], outline=color, width=3)
    draw.ellipse([x + 12, y + 12, x + 22, y + 22], fill=color)


def slide_split(img, draw, data: dict, page: str, footer: str) -> None:
    """Two tinted panels, safe on the left and danger on the right."""
    frame(draw, page, footer)
    top = heading(draw, CONTENT_TOP, data, 58, 44) + 32
    bottom = NOTE_Y - 28

    gap = 36
    col_w = (W - PAD * 2 - gap) // 2
    for col, (label_key, items_key, color, soft, mark) in enumerate(
        (
            ("left_label", "left", PINE, PINE_SOFT, _mark_ok),
            ("right_label", "right", CLAY, CLAY_SOFT, _mark_no),
        )
    ):
        if data.get("marks") == "neutral":
            mark = _mark_dot
        x = PAD + col * (col_w + gap)
        draw.rounded_rectangle([x, top, x + col_w, bottom], radius=6, fill=soft)
        label = data.get(label_key, "Safe" if col == 0 else "Danger").upper()
        chip_fnt = font(SANS_MED, 21)
        chip_w = draw.textlength(label, font=chip_fnt) + 52
        draw.rounded_rectangle([x + 26, top + 26, x + 26 + chip_w, top + 70], radius=22, fill=color)
        draw.text((x + 52, top + 36), label, font=chip_fnt, fill=CREAM)

        iy = top + 100
        items = data.get(items_key, [])
        if items:
            # centre the list in the panel, so the card reads as composed rather than
            # top-heavy: same air above the first item as below the last
            heights = [para_height(draw, item, font(SANS, 26), col_w - 104, 34) for item in items]
            room = bottom - 26 - (top + 100) - sum(heights)
            item_gap = max(20, min(38, room / max(1, len(items) - 1)))
            iy = top + 100 + max(0, min(26, (room - item_gap * (len(items) - 1)) / 2))
            for item, h in zip(items, heights):
                mark(draw, x + 26, iy + 1, color)
                paragraph(draw, (x + 74, iy - 3), item, font(SANS, 26), INK_2, col_w - 104, 34)
                iy += h + item_gap

    if data.get("note"):
        note_block(draw, NOTE_Y, data["note"], font(SANS, 23))


def slide_bars(img, draw, data: dict, page: str, footer: str) -> None:
    """One bar per body weight, the bar length in wedges, rows spread down the card."""
    frame(draw, page, footer)
    top = heading(draw, CONTENT_TOP, data, 58, 44) + 34
    bottom = NOTE_Y - 26

    rows = [[cell.strip() for cell in clean(r).split("|")] for r in data.get("rows", [])]
    if not rows:
        return
    unit = data.get("unit")
    trim = int(data.get("bar_trim", 0) or 0)

    def bar_value(cell: str) -> int:
        """The number a bar is drawn to.

        Without a `unit`, a card keeps the original apple behaviour: the digits of the
        cell read as one number. With a `unit`, a range such as "280-420" is read as a
        range and the bar is drawn to its middle, which is what a chart of ranges wants.
        """
        if unit is None:
            return int(re.sub(r"[^0-9]", "", cell) or 0)
        nums = [int(n) for n in re.findall(r"[0-9]+", cell.replace(",", ""))]
        if not nums:
            return 0
        return round(sum(nums) / len(nums))

    peak = max((bar_value(r[1]) for r in rows if len(r) > 1), default=1)

    label_w = 290
    bar_x = PAD + label_w + 16
    bar_w = W - PAD - 190 - trim - bar_x
    row_h = (bottom - top) / len(rows)
    for i, row in enumerate(rows):
        y = top + round(row_h * i)
        if i:
            draw.line([(PAD, y - 12), (W - PAD, y - 12)], fill=LINE, width=2)
        label = row[0]
        value = row[1] if len(row) > 1 else ""
        sub = row[2] if len(row) > 2 else ""
        draw.text((PAD, y + 20), label, font=font(SANS_MED, 28), fill=INK)
        count = bar_value(value)
        if unit is not None:
            shown = ("%s %s" % (value, unit)).strip()
        elif data.get("count_label"):
            # a card can name its own unit instead of inheriting the apple guide's wedges:
            # `count_label: grape` reads "1 grape" and "3 grapes" down the same card
            word = data["count_label"]
            shown = "%s %s" % (value, word if count == 1 else word + "s")
        else:
            shown = "%s wedges" % count
        draw.rounded_rectangle([bar_x, y + 24, bar_x + bar_w, y + 58], radius=6, fill=PINE_SOFT)
        filled = max(20, round(bar_w * count / peak)) if peak else 0
        draw.rounded_rectangle([bar_x, y + 24, bar_x + filled, y + 58], radius=6, fill=PINE)
        draw.text((W - PAD, y + 20), shown, font=font(SANS_MED, 26), fill=PINE, anchor="ra")
        if sub:
            draw.text((bar_x, y + 70), sub, font=font(SANS, 21), fill=MUTED)

    if data.get("note"):
        note_block(draw, NOTE_Y, data["note"], font(SANS, 23))


def slide_scale(img, draw, data: dict, page: str, footer: str) -> None:
    """A banded scale - the thermometer card - with a named zone for the reader to

    find, and a line of advice under each band. Zones are read from a flat list, one
    string each, in the same `a | b | c` shape as `rows` and `steps`:

        "96-99 | Cold | cold | Under 99 °F (37.2 °C) | Hypothermia. Warm and call."

    The bands share one axis (`min` and `max`), so the card cannot drift out of step
    with the numbers in the guide, and Celsius is derived from Fahrenheit here rather
    than typed a second time.
    """
    frame(draw, page, footer)
    top = heading(draw, CONTENT_TOP, data, 58, 44) + 34
    bottom = NOTE_Y - 26

    zones = []
    for raw in data.get("zones", []):
        cells = [cell.strip() for cell in clean(raw).split("|")]
        bounds = re.findall(r"\d+(?:\.\d+)?", cells[0]) if cells else []
        if len(bounds) < 2:
            continue
        zones.append(
            {
                "from": float(bounds[0]),
                "to": float(bounds[1]),
                "label": cells[1] if len(cells) > 1 else "",
                "tone": (cells[2] if len(cells) > 2 else "ok").lower(),
                "range": cells[3] if len(cells) > 3 else "",
                "text": cells[4] if len(cells) > 4 else "",
            }
        )
    if not zones:
        return

    lo = float(data.get("min", zones[0]["from"]))
    hi = float(data.get("max", zones[-1]["to"]))
    span = max(hi - lo, 0.001)
    track_w = W - PAD * 2
    track_h = 84

    if data.get("axis_label"):
        tracked(draw, (PAD, top), data["axis_label"].upper(), font(SANS_MED, 18), MUTED, 2.2)
        top += 40
    track_y = top

    def x_at(value: float) -> float:
        return track_w * (value - lo) / span

    layer = Image.new("RGB", (track_w, track_h), PAPER)
    layer_draw = ImageDraw.Draw(layer)
    for zone in zones:
        layer_draw.rectangle(
            [round(x_at(zone["from"])), 0, round(x_at(zone["to"])), track_h],
            fill=TONES.get(zone["tone"], PINE),
        )
    mask = Image.new("L", (track_w, track_h), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, track_w - 1, track_h - 1], radius=8, fill=255)
    img.paste(layer, (PAD, track_y), mask)

    for zone in zones:
        color = CREAM if zone["tone"] in ("ok", "alarm") else INK_2
        band = x_at(zone["to"]) - x_at(zone["from"])
        size = 22
        while size > 14 and draw.textlength(zone["label"], font=font(SANS_MED, size)) > band - 20:
            size -= 1
        draw.text(
            (PAD + x_at(zone["from"]) + band / 2, track_y + track_h / 2),
            zone["label"], font=font(SANS_MED, size), fill=color, anchor="mm",
        )

    for value in sorted({zone["from"] for zone in zones} | {hi}):
        x = PAD + x_at(value)
        draw.line([(x, track_y + track_h + 4), (x, track_y + track_h + 12)], fill=MUTED, width=2)
        anchor = "la" if value == lo else ("ra" if value == hi else "ma")
        draw.text((x, track_y + track_h + 16), "%g" % value, font=font(SANS_MED, 22),
                  fill=INK, anchor=anchor)
        draw.text((x, track_y + track_h + 44), "%.1f" % ((value - 32) * 5 / 9),
                  font=font(SANS, 17), fill=MUTED, anchor=anchor)

    legend_top = track_y + track_h + 92
    range_fnt = font(SANS_MED, 25)
    text_fnt = font(SANS, 22)
    widths = track_w - 30
    heights = [para_height(draw, zone["text"], text_fnt, widths, 29) for zone in zones]
    total = sum(36 + height for height in heights)
    gap = max(14, min(44, (bottom - legend_top - total) / max(1, len(zones) - 1)))
    y = legend_top + max(0, min(18, (bottom - legend_top - total - gap * (len(zones) - 1)) / 2))
    for zone, height in zip(zones, heights):
        draw.rectangle([PAD, y + 8, PAD + 14, y + 22], fill=TONES.get(zone["tone"], PINE))
        draw.text((PAD + 28, y), zone["range"], font=range_fnt, fill=INK)
        paragraph(draw, (PAD + 28, y + 34), zone["text"], text_fnt, INK_2, widths, 29)
        y += 36 + height + gap

    if data.get("note"):
        note_block(draw, NOTE_Y, data["note"], font(SANS, 23))


def slide_steps(img, draw, data: dict, page: str, footer: str) -> None:
    """Numbered steps, spread down the card."""
    frame(draw, page, footer)
    top = heading(draw, CONTENT_TOP, data, 58, 44) + 52
    bottom = NOTE_Y - 26

    steps = [[cell.strip() for cell in clean(s).split("|")] for s in data.get("steps", [])]
    if not steps:
        return
    row_h = (bottom - top) / len(steps)
    for i, step in enumerate(steps, 1):
        y = top + round(row_h * (i - 1))
        head = step[0]
        detail = step[1] if len(step) > 1 else ""
        draw.text((PAD, y - 8), "%02d" % i, font=font(SERIF, 48), fill=CLAY)
        tx = PAD + 90
        draw.text((tx, y + 2), head, font=font(SANS_MED, 30), fill=INK)
        if detail:
            paragraph(draw, (tx, y + 44), detail, font(SANS, 23), MUTED, W - tx - PAD, 31)
        if i < len(steps):
            draw.line([(tx, y + row_h - 20), (W - PAD, y + row_h - 20)], fill=LINE, width=2)

    if data.get("note"):
        note_block(draw, NOTE_Y, data["note"], font(SANS_MED, 22), CLAY)


def slide_list(img, draw, data: dict, page: str, footer: str) -> None:
    """Bullets spread down the card, with a tinted aside sitting above the note."""
    frame(draw, page, footer)
    top = heading(draw, CONTENT_TOP, data, 56, 44) + 44
    note_y = NOTE_Y

    body_fnt = font(SERIF, 29)
    label_h = 24 if data.get("aside_label") else 0
    pad = 32
    box_h = 0
    if data.get("aside"):
        body_h = para_height(draw, data["aside"], body_fnt, W - PAD * 2 - pad * 2, 39)
        box_h = pad * 2 + label_h + (14 if label_h else 0) + body_h
    box_bottom = note_y - 40
    box_top = box_bottom - box_h

    items = data.get("items", [])
    widths = W - PAD * 2 - 44
    limit = (box_top - 34) if data.get("aside") else (note_y - 34)

    # a long list has to give way somewhere, so it gives way in type size rather than
    # running on under the aside box: the largest size that still clears the box wins
    bottom_limit = (box_top - 8) if data.get("aside") else (note_y - 8)
    gap_min, leading = 23, 36
    item_fnt = font(SANS, 27)
    heights = [para_height(draw, item, item_fnt, widths, leading) for item in items]
    for size, lead in ((25, 33), (23, 31), (21, 28), (19, 26)):
        if sum(heights) + gap_min * (len(items) - 1) <= bottom_limit - top:
            break
        item_fnt, leading = font(SANS, size), lead
        heights = [para_height(draw, item, item_fnt, widths, leading) for item in items]

    gap = 24
    if len(items) > 1:
        gap = max(24, min(70, (limit - top - sum(heights)) / (len(items) - 1)))
    y = top
    for item, h in zip(items, heights):
        draw.rectangle([PAD, y + 14, PAD + 24, y + 18], fill=CLAY)
        paragraph(draw, (PAD + 44, y - 2), item, item_fnt, INK_2, widths, leading)
        y += h + gap

    if data.get("aside"):
        draw.rounded_rectangle([PAD, box_top, W - PAD, box_bottom], radius=4, fill=PINE_SOFT)
        block_y = box_top + pad
        if data.get("aside_label"):
            tracked(draw, (PAD + pad, block_y), data["aside_label"].upper(), font(SANS_MED, 18), PINE, 2.4)
            block_y += label_h + 14
        paragraph(draw, (PAD + pad, block_y), data["aside"], body_fnt, INK_2, W - PAD * 2 - pad * 2, 39)

    if data.get("note"):
        note_block(draw, note_y, data["note"], font(SANS_MED, 21), CLAY)


RENDERERS = {
    "hook": slide_hook,
    "split": slide_split,
    "bars": slide_bars,
    "scale": slide_scale,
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
