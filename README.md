# PawCare Guide

A small, source-cited dog and cat care site: plain static HTML, generated from Markdown by
`build.py`, served by GitHub Pages.

Live: https://eomblog.com/ (also served at https://eompty.github.io/pawcare-guide/)

## Adding a post

1. Write `posts/<slug>.md` with the front matter used by the existing post.
2. Run `python3 build.py`.
3. `git add -A && git commit -m "post: <slug>" && git push`.

`build.py` writes the post page, `index.html`, `about.html`, `404.html`, `sitemap.xml`,
`rss.xml`, `llms.txt`, `llms-full.txt` and `robots.txt`, and draws the Open Graph cards in
`assets/og/` (needs Pillow; without it the site still builds and falls back to the default
card).

## Visuals

Every guide carries one hook image, at least three photographs in total and at least two
infographics in the body; `python3 build.py --strict` fails the build without them. Body weight
and food weight lead in US units (`lb`, `oz`) with the metric in parentheses. The rules, the
directives and the image pipeline are in
[docs/editorial-visual-standards.md](docs/editorial-visual-standards.md).

Every guide also ends with a summary carousel: 4 or 5 cards at 1080 x 1350, drawn from the
`carousel:` block in the front matter by `tools/carousel.py`, with a save-and-share bar under
the viewer. The cards are in `assets/carousel/<slug>/` as JPEG and WebP and double as the OSMU
set for X, Pinterest and Instagram.

```text
::: photo  | assets/src/<file>.jpg | alt text | caption | credit
::: figure | <name in assets/figures/ | title | deck | caption
```

Photos are resized to 480/960/1600 px in WebP and JPEG under `assets/img/` at build time, and
the Open Graph and Pinterest cards in `assets/og/` are drawn from the hero photo. Masters live
in `assets/src/`; figure partials (inline SVG or HTML, themed by `assets/style.css`) live in
`assets/figures/`.

## Front matter

```yaml
---
title: Can Dogs Eat Apples? How Much Is Safe, and What to Avoid
description: One or two sentences, also used for the meta description and cards.
slug: can-dogs-eat-apples-safely
date: 2026-12-05
updated: 2026-12-05
category: Nutrition
tags: apples, dog treats, food safety
reading: 9
hero_image: assets/src/apple-hero.jpg
image_alt: What the picture shows, for screen readers
hero_caption: One line under the plate
hero_credit: Illustration: PawCare Guide
og_hook: The question the guide answers
og_deck: The promise of the answer, in one line
carousel_title: The guide, on five cards
carousel_deck: One line about what the cards are for.
carousel:
  - kind: hook
    kicker: The 10-second answer
    title: The question, as a card
    lead: The answer in one or two sentences.
    photo: assets/src/apple-hero.jpg
    alt: What the card's picture shows
tldr:
  - First of the three lines in the summary box.
  - Second.
  - Third.
sources:
  - Label of the source | https://link.to/source
---
```

The FAQ section is read from `## Frequently asked questions` - each `### Question` becomes an
`FAQPage` entry, so the questions are also the structured data.

Markdown supported: headings, paragraphs, bold/italic, links, images, ordered and unordered
lists, tables, blockquotes, horizontal rules, fenced code, and two directives:

```text
::: note | Small heading
Body text.
:::
```

`note` (green) and `warn` (red) are styled; `card` is the printable checklist box.

## Moving to a custom domain

Change one line in `site.config.json`:

```json
"site_url": "https://eomblog.com"
```

then run `python3 build.py`. Canonicals, Open Graph URLs, JSON-LD `@id`s, `sitemap.xml`,
`robots.txt`, `rss.xml`, `llms.txt` and the `CNAME` file all follow it. On GitHub:
Settings -> Pages -> Custom domain should then show `eomblog.com`, with "Enforce HTTPS"
ticked once the certificate is issued.

## Layout of the repo

```text
build.py              static site generator (Pillow optional: OG cards, image resizes, summary cards)
tools/carousel.py     draws the 4:5 summary cards at the end of every guide
assets/src/           master photos (1600 px, JPEG q88)
assets/carousel/      generated summary cards, 1080x1350 JPEG + WebP, one folder per guide
assets/img/           generated 480/960/1600 WebP + JPEG variants
assets/figures/       figure partials, inlined into guides by the ::: figure directive
docs/                 editorial and visual standards
site.config.json      site URL, name, tagline, author, locale
posts/*.md            one Markdown file per guide
pages/about.md        the E-E-A-T page: who writes, standards, disclaimer
assets/style.css      the whole design, light and dark
assets/main.js        theme toggle and topic filter
assets/og/            generated social cards (Open Graph 1200x630, Pinterest 1000x1500)
markdown/             raw Markdown copies of each guide (for AI agents, rel=alternate)
ads.txt               AdSense placeholder, safe to leave as comments
llms.txt, llms-full.txt, sitemap.xml, robots.txt, rss.xml   generated
```
