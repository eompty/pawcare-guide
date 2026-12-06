# Custom domain: eomblog.com on GitHub Pages

The site is built so this is a one-line change on the build side:

```json
// site.config.json
"site_url": "https://eomblog.com"
```

then `python3 build.py && git add -A && git commit -m "domain: eomblog.com" && git push`.
That rewrites the canonical URLs, Open Graph URLs, JSON-LD `@id`s, `sitemap.xml`,
`robots.txt` (Sitemap line), `rss.xml`, `llms.txt`, `llms-full.txt` and writes a `CNAME`
file containing `eomblog.com`.

## DNS records

Add these at the DNS host that owns the domain (Squarespace Domains → eomblog.com →
DNS settings). Do not keep a root A/AAAA record pointing anywhere else.

| Type | Host | Value | TTL |
| --- | --- | --- | --- |
| A | `@` | `185.199.108.153` | 3600 |
| A | `@` | `185.199.109.153` | 3600 |
| A | `@` | `185.199.110.153` | 3600 |
| A | `@` | `185.199.111.153` | 3600 |
| CNAME | `www` | `eompty.github.io` | 3600 |

Optional IPv6 (recommended, harmless):

| Type | Host | Value |
| --- | --- | --- |
| AAAA | `@` | `2606:50c0:8000::153` |
| AAAA | `@` | `2606:50c0:8001::153` |
| AAAA | `@` | `2606:50c0:8002::153` |
| AAAA | `@` | `2606:50c0:8003::153` |

Notes:

- The `www` CNAME points at the **GitHub Pages host**, not at the repository path.
- Remove any old `A`/`CNAME` records for `@` and `www` first; leftovers cause "domain
  already taken" or a redirect loop.
- If the domain's nameservers are custom (the registrar shows something other than the
  provider's own `ns*.squarespacedns.com`), the DNS editor is not authoritative: either
  switch back to the provider's nameservers or add the records in the DNS zone those
  nameservers serve.

## GitHub side

1. Repository → Settings → Pages → **Custom domain**: `eomblog.com` → Save.
   (This is what makes GitHub serve the site for that host and issue the certificate.)
2. Wait for the DNS check to pass (minutes to a few hours), then tick **Enforce HTTPS**.
3. Confirm `https://eomblog.com/` loads and `https://eompty.github.io/pawcare-guide/`
   redirects to it.

## Verify

```bash
curl -sI https://eomblog.com/ | head -3
curl -s https://eomblog.com/llms.txt | head -3
curl -s https://eomblog.com/sitemap.xml | head -3
```

If the certificate is still pending, GitHub serves the site over HTTP only for a while;
nothing else needs to change in the repository.
