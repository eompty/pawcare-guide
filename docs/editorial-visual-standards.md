# Visual standards for PawCare Guide

Every guide on this site is read against a wall of listicles. Text alone loses that fight, so
the visuals are part of the editorial standard, not decoration.

## The floor for every guide

1. **One hook image** (`hero_image` in the front matter): a wide editorial plate that also
   becomes the Open Graph card, the Pinterest card and the index thumbnail.
2. **At least two figures** inside the body — an infographic, a diagram or a photo. Aim for
   three or four: a guide that is all text between the hero and the FAQ is not finished.
3. **Alt text for every image**, and a caption that adds something the alt does not.
4. `python3 build.py --strict` fails the build when the floor is not met. `tools/verify.py`
   fails when an `<img>` has no alt text or no intrinsic `width`/`height`.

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
- Draw diagrams as inline SVG with the `.apple-art` palette classes, or as HTML with the site's
  CSS variables, so light and dark mode both work and the text stays selectable.
- Charts must show real values from the guide, with the unit on the axis or the label. A bar
  without a scale is decoration.
- Every figure needs an accessible name: `role="img"` plus `<title>` and `<desc>` on the SVG,
  or `role="img"` and `aria-label` on a CSS-drawn chart.
- Keep diagrams readable at 360 px: two columns at most, body text no smaller than 12 px at
  that width, no text under 10 px ever.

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

- [ ] Hero image present, alt text written, caption says something.
- [ ] Two or more figures, each with a title, a deck and a caption.
- [ ] Every number in a figure matches the body text and the linked source.
- [ ] Checked at 360 px, 768 px and 1440 px, and in dark mode.
- [ ] `python3 build.py --strict` and `python3 tools/verify.py` both clean.
