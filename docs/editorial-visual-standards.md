# Visual standards for PawCare Guide

Every guide on this site is read against a wall of listicles. Text alone loses that fight, so
the visuals are part of the editorial standard, not decoration.

## The floor for every guide

1. **One hook image** (`hero_image` in the front matter): a wide editorial plate that also
   becomes the Open Graph card, the Pinterest card and the index thumbnail. It counts as photo
   number one.
2. **At least three photographs** — the hero plus two more in the body. Aim for four or five:
   one per major section is the shape this site is going for. A guide whose only picture is the
   hero looks like a listicle with a stock photo on top.
3. **At least two infographics** in the body — a diagram, a chart, a table-as-graphic, a step
   strip. Aim for three or four. Prose that explains a number and no picture that shows it is
   half a guide.
4. **A summary carousel of 4 or 5 cards** at the end of the body, before the FAQ, with a
   save-and-share bar. It is the part of the guide that leaves the page: it gets screenshotted,
   saved and posted, so it is written and drawn to the same standard as the article.
5. **Alt text for every image**, and a caption that adds something the alt does not.
6. `python3 build.py --strict` fails the build when the photo or figure floor is not met, or when
   the summary carousel is missing, out of range, or missing alt text.
   `tools/verify.py` fails when an `<img>` has no alt text or no intrinsic `width`/`height`,
   when a post has fewer than three photos, or fewer than two infographics, when the carousel is
   absent or has the wrong number of cards, or when a card image is missing or is not 1080 x 1080.

## Units: the United States first

Readers are in the United States, so the site writes the unit they think in first and puts the
metric equivalent in parentheses. That also keeps the pages legible to a reader anywhere and
to the search and AI crawlers that index both forms:

| Quantity | Write it as | Not as |
| --- | --- | --- |
| Body weight | `22 lb (10 kg)` | `10 kg / 22 lb` |
| Food weight | `6.4 oz (182 g)` | `182 g` |
| Serving | `3 wedges (2.4 oz / 68 g)` | `3 wedges (68 g)` |
| Volume | `1 cup (240 mL)` | `240 mL` |
| Temperature | `350 °F (175 °C)` | `175 °C` |

- Weight and volume always lead with `lb`, `oz`, `cups`, `fl oz`, `°F`; the metric value goes
  in the parentheses directly after it.
- **Nutrient masses stay in grams and milligrams** — `10.4 g` of sugar, `107 mg` of potassium —
  because that is how a US nutrition label reads. Do not turn a nutrient into ounces.
- Named formulas keep their own units: resting energy requirement stays `70 x kg^0.75`, and the
  body weight is stated in kilograms there.
- Figures follow the same rule, including the axis label, the bar tip and the aria-label: the
  visible number is US, the metric is the secondary line.
- When a table column is a weight, the header carries the unit (`Weight (lb)`) or the cell does:
  `22 lb (10 kg)`. Never leave a column headless.

## Photos

Put the master file in `assets/src/` and reference it with the photo directive:

```text
::: photo | assets/src/apple-serving.jpg | Alt text, one sentence | Caption, what to look at | Illustration: PawCare Guide
```

- `build.py` resizes the master to 480 / 960 / 1600 px in both WebP and JPEG under
  `assets/img/` on every build where the source changed, and writes a `<picture>` with
  `srcset`, `sizes`, `width`, `height`, `loading` and `decoding`.
- Masters stay at 1600 px on the long edge, JPEG quality 88, so the repository stays small.
- The images used here are made for this site (AI-assisted editorial illustration). The credit
  line says so; never present one as a photograph of a real animal or a real study.
- Compose with air. A plate with text baked into it is not usable: text belongs in HTML, where
  it stays legible, translatable and themeable.

## Figures (infographics)

Figures are HTML partials in `assets/figures/<name>.html`, pulled into a guide with:

```text
::: figure | apple-parts | Title of the figure | One-line deck, what it answers | Caption with the source or the caveat
```

- The partial holds markup only — the figure number, kicker, title, deck and caption come from
  the directive, so numbering stays automatic and in document order.
- **Only infographics are numbered.** The numbers run `Figure 1, 2, 3, 4` over the `::: figure`
  blocks alone, in document order; a photo between two of them does not take a number and does
  not leave a gap. A photo carries its caption and its credit (`Figure N` never appears on one),
  and its anchor id is `photo-N`, not `figure-N`.
- When the body text refers to a figure by number, it is a reason to check the number after any
  reordering — the build numbers by position, not by name.
- Draw diagrams as inline SVG with the `.apple-art` palette classes, or as HTML with the site's
  CSS variables, so light and dark mode both work and the text stays selectable.
- Charts must show real values from the guide, with the unit on the axis or the label. A bar
  without a scale is decoration.
- Every figure needs an accessible name: `role="img"` plus `<title>` and `<desc>` on the SVG,
  or `role="img"` and `aria-label` on a CSS-drawn chart.
- Keep diagrams readable at 360 px: two columns at most, body text no smaller than 12 px at
  that width, no text under 10 px ever.

## Summary cards (the end of every guide)

Every guide closes with a 4 or 5 card version of itself: the same answers, sized for a phone
screen, saved as images. `build.py` draws them from the `carousel:` block in the front matter,
so the cards cannot drift away from the words on the page.

```yaml
carousel_title: The guide, on five cards
carousel_deck: The short version, sized for a phone screen. Swipe through it, then save the card you need.
carousel:
  - kind: hook
    kicker: The 10-second answer
    title: Can dogs eat apples?
    lead: One or two sentences of the answer, in the guide's own words.
    note: Five cards - safe parts, portions, prep, what to skip
    photo: assets/src/apple-hero.jpg
    alt: What the picture shows, for screen readers
  - kind: split          # two tinted panels: what is safe, what is not
    kicker: Safe vs danger
    title: In the bowl, or in the bin
    left_label: Safe
    left:
      - Flesh, peeled or unpeeled
    right_label: Danger
    right:
      - Seeds - a cyanide compound
  - kind: bars           # label | value | sub-line
    rows:
      - "22 lb (10 kg) | 5 | Typical serving: 2-3 wedges"
  - kind: steps          # Title | one-line detail
    steps:
      - "Wash | Rub the skin under running water."
  - kind: list           # bullets, with an optional aside_label / aside block
    items:
      - Applesauce - a small spoon, rarely, and check the label
    aside_label: Cats
    aside: One pea-sized piece, and usually they walk away.
    note: The one thing worth an emergency call.
```

- **Shape:** 1080 x 1080 (1:1), JPEG quality 86 plus a WebP, written to
  `assets/carousel/<slug>/slide-1.jpg ... slide-5.webp`. The JPEG is what a reader saves and
  what Pinterest and X take; the WebP is what the page loads. The same files are the OSMU set
  for an X thread, a Pinterest idea pin or an Instagram carousel.
- **Brand bar:** every card carries the arch mark, `PAWCARE GUIDE` and `eomblog.com` on a cream
  bar at the top, and `eomblog.com/posts/<slug>.html` (or `Save & share - eomblog.com` on the
  last card) with the page number at the foot. Palette: linen `#f6f2ea`, pine `#22412f`,
  clay `#a8452c`, Fraunces for titles, Inter for everything else.
- **Content:** the five cards are the hook (the answer in one line), safe vs danger, amounts by
  body weight in US units first, the preparation steps, and what to skip plus the other species.
  Every number on a card must match the body text and its source; a card never introduces a
  claim the article does not make.
- **Alt text on every slide** (`alt:`), because the card is an `<img>` in the page.
- **The viewer:** a scroll-snap carousel (one card at a time, arrows plus a `1 / 5` counter,
  keyboard arrows, dark mode, no horizontal page overflow at 375 px) and a bar under it:
  `Save card` (downloads the current JPEG), `Share` (the native share sheet with the image
  where the browser can take a file, the link where it cannot), `X`, `Pinterest` (with the
  current card as the media) and `Copy link` (with a copied confirmation).
- **The layout of the block:** on a phone the heading sits above the cards and the five
  buttons run as two rows of three, so the card, the arrows and the share bar are all on one
  375 px screen. From 1000 px the heading moves into the gutter beside the card (the column the
  contents list uses), the card takes the width of the article measure (or less on a short
  screen, `min(42rem, 100vh - 12.9rem)`) and the arrows and buttons share one row under it, so
  a 1440 x 900 laptop screen holds the heading, the square card and the controls at once —
  the card is never taller than the screen it is read on.
- **No JavaScript, still readable:** without `main.js` the cards scroll horizontally and the save
  link still points at the first card.

## Share cards

`build.py` draws two cards per guide from the hero photo:

- `assets/og/<slug>.jpg` — 1200 × 630, headline over the photo, for X, Facebook, Slack, iMessage.
- `assets/og/<slug>-pinterest.jpg` — 1000 × 1500, hook headline (`og_hook`) and promise
  (`og_deck`) on paper below the photo, for Pinterest.

Front matter for the hook:

```yaml
og_hook: Can dogs eat apples?
og_deck: Cored, in wedges, inside the 10% treat budget.
```

The hook is a question the reader already has; the deck is the promise of the answer. No
clickbait, no invented numbers, and the headline must be one that the guide actually answers.

## Checklist before pushing

- [ ] Header bar checked from 320 px up: the mark, `PawCare Guide / by EomBlog`, `Guides`,
      `Topics`, `RSS` and the theme button all sit on one line with at least 12 px of air at the
      right edge (`python3 tools/headcheck.py` prints the margin for every width). `About` and
      `Contact` step out of the bar below 700 px and 560 px and stay in the footer.
- [ ] Hero image present, alt text written, caption says something.
- [ ] Three or more photographs in total (hero included), and two or more infographics.
- [ ] Summary carousel present: 4 or 5 cards, every number matching the body text, `alt` on
      every card, and the save/share bar under the viewer.
- [ ] Every number in a figure matches the body text and the linked source.
- [ ] Units are US-first (`lb`, `oz`, `cups`, `°F`) with the metric in parentheses; nutrient
      masses stay in `g`/`mg`.
- [ ] Checked at 320 px, 375 px, 768 px and 1440 px, and in dark mode; no horizontal overflow at
      any of them, and at 1440 x 900 the whole summary block (heading, card, controls) fits one
      screen.
- [ ] `python3 build.py --strict` and `python3 tools/verify.py` both clean.
