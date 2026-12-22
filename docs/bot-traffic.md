# Bot traffic

The expensive requests on a discovery site are searches, especially crawlers
working through every combination of facet values. Record and collection pages
are cheap, and they are what people and search engines should reach. So the plan
is to keep record pages open, give crawlers a sitemap instead of searches, and
limit the searches themselves.

The protections come in layers. The first is in the code and works the same on
the campus VMs and on AWS. The others belong to where the sites run.

## 1. In both apps (this repository)

`shared/` holds code both apps get from their setup scripts
(`bin/install_shared_overlay`):

| What | Where | Effect |
|---|---|---|
| robots.txt | `RobotsController`, `BotProtectionRules::DISALLOW` | Keeps polite crawlers out of search results, facet lists, exports, the map and advanced search, and points them at the sitemap. Record pages stay crawlable. |
| Sitemap | `SitemapsController`, `SitemapXml` | `/sitemap.xml` and `/sitemap/N.xml` list every record page (finding aids: every collection page), 10,000 per file. |
| Runaway searches refused (400) | `BotProtection` | Results past page 50, more than 12 filters at once, or a facet's "more" list past page 20. |
| Search rate limit (429) | `BotProtection` (Rails `rate_limit`) | 60 searches a minute per network (/24 for IPv4, /48 for IPv6). Record pages and the home page are never counted. Trusted networks are exempt. |
| Smaller pages, shorter queries | `BotProtection` | "Per page" capped at 50; Solr may spend at most 5 seconds on one search (`timeAllowed`). |
| Search results not indexed | `BotProtection` | `X-Robots-Tag: noindex, follow` on search result pages. |
| Facet links not followed | Blacklight (built in) | Facet links already carry `rel="nofollow"`. |

### Settings (environment variables)

| Variable | Default | Meaning |
|---|---|---|
| `BOT_PROTECTION` | `on` | `off` turns off the refusals and the rate limit (robots.txt and the sitemap stay) |
| `BOT_MAX_PAGE` | `50` | deepest results page served |
| `BOT_MAX_PER_PAGE` | `50` | largest "per page" choice |
| `BOT_MAX_FILTERS` | `12` | facet values selected at once |
| `BOT_MAX_FACET_PAGE` | `20` | deepest page of a facet's "more" list |
| `BOT_RATE_LIMIT` | `60` | searches per minute per network; `0` turns the limit off |
| `BOT_SOLR_TIME_ALLOWED` | `5000` | milliseconds Solr may spend on one search |
| `BOT_TRUSTED_NETWORKS` | (none) | comma-separated CIDR ranges never rate-limited: campus, the library's own harvesters, monitoring |
| `BOT_ROBOTS_BLOCK_AGENTS` | (none) | crawler names to disallow entirely in robots.txt, e.g. `GPTBot,CCBot,ClaudeBot,Google-Extended` |
| `BOT_CONTACT` | `the library` | who to contact, shown on refusal pages (e.g. `libarchives@uni.edu`) |

Whether to block AI training crawlers in robots.txt is a library policy
decision, so `BOT_ROBOTS_BLOCK_AGENTS` is empty by default. robots.txt only
stops crawlers that choose to obey it; the other layers handle the rest.

### What the rate limit needs

- **A shared cache.** Rails counts requests in its cache store. Rails 8's
  production default (Solid Cache, in the app's database) works on one server;
  with several app servers, all must use the same cache (Solid Cache on a shared
  database, Redis or Memcached). In development the cache is off unless you run
  `bin/rails dev:cache`.
- **The real client address.** Rails uses `request.remote_ip`, which trusts
  `X-Forwarded-For` only from private addresses. That is right behind Apache or
  Nginx on the same campus VM. Behind CloudFront it is not: every visitor would
  look like a CloudFront address. On AWS, either set
  `config.action_dispatch.trusted_proxies` to CloudFront's address ranges, or
  set `BOT_RATE_LIMIT=0` and let the AWS WAF rate rules (which see the real
  address) do this job.

## 2. On the campus VMs (Phases 1 to 2)

1. **Ask IT what already protects campus web servers.** If public sites sit
   behind a campus firewall or Cloudflare, use that instead of adding more.
2. **Otherwise, put a challenge in front of the search pages.** Two options;
   choose one:
   - [Anubis](https://github.com/TecharoHQ/anubis): a self-hosted proxy that
     asks each browser to do a small computation before it gets through. No
     third-party service. Duke University Libraries adopted it in 2025 after
     scraping caused outages of their catalog, repository and finding aids.
   - [bot_challenge_page](https://github.com/samvera-labs/bot_challenge_page):
     a Rails gem from the Samvera community that shows Cloudflare Turnstile
     only on searches with filters, or after a rate. Needs a free Cloudflare
     account, which IT may want to review.

   Both need JavaScript (and the gem, cookies). Include the challenge in the
   accessibility review and give a contact address on it.
3. **Server limits as a backstop:** Nginx `limit_req` or Apache `mod_evasive`
   on `/catalog` and `/map`.
4. **Keep Solr private.** Port 8983 only from the app and indexer hosts.
5. **Set `BOT_TRUSTED_NETWORKS`** to the campus ranges IT provides.

## 3. On AWS (Phase 3c onward)

1. **CloudFront caching.** The sites have no logins, so pages are the same for
   everyone. Cache record pages, the sitemap and robots.txt (they send
   `Cache-Control: public`) so repeat requests never reach Rails or Solr. IIIF
   images are already served this way.
2. **AWS WAF** on the CloudFront distribution:
   - a rate-based rule per IP address, scoped to `/catalog`, `/map` and facet URLs;
   - the AWS managed rules for known bad addresses (IP reputation, anonymous IP);
   - Bot Control at the common level, allowing verified search engines;
   - WAF's invisible **challenge** action on filtered searches, which can replace
     Anubis or the Turnstile gem after the move.

   Common Bot Control currently includes 10 million requests a month free; AWS
   is simplifying WAF pricing from February 1, 2027, when common Bot Control no
   longer carries a separate charge. Keep the targeted level for a real problem:
   it costs far more.
3. **Billing safeguards:** AWS Budgets alerts (set up on day one) and capped
   autoscaling, so a bot flood can't run up the bill.

## 4. Watching it

- Dashboard: requests per minute, 400s and 429s from these rules, WAF blocks and
  challenges, top networks. CloudWatch on AWS; the web server log on campus.
- Rails logs each rate-limit refusal through the `rate_limit.action_controller`
  notification, so it can be counted.
- Review false positives monthly at first, and add networks to
  `BOT_TRUSTED_NETWORKS` (or WAF allow lists) as needed.
- The MCP server gets its own API keys and rate limits rather than these rules.
