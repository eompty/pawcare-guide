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
hero_image: assets/art/apple.svg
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
build.py              static site generator (no dependencies except optional Pillow)
site.config.json      site URL, name, tagline, author, locale
posts/*.md            one Markdown file per guide
pages/about.md        the E-E-A-T page: who writes, standards, disclaimer
assets/style.css      the whole design, light and dark
assets/main.js        theme toggle and topic filter
assets/og/            generated social cards
markdown/             raw Markdown copies of each guide (for AI agents, rel=alternate)
ads.txt               AdSense placeholder, safe to leave as comments
llms.txt, llms-full.txt, sitemap.xml, robots.txt, rss.xml   generated
```
