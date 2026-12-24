""""Cited in": links from Digital Collections records to the journal articles that cite them.

Janeway's Collection Sources plugin (rodlibrary/Janeway, src/plugins/collection_sources)
lets editors list the Digital Collections items an article cites, and publishes them at

    <janeway site>/plugins/collection-sources/feed.json

Each entry has the item's Digital Collections address (``record_url``) and, optionally, its
IIIF manifest (``manifest_url``). Both contain the item's Preservica reference (a UUID):
``.../catalog/preservica-<uuid>`` and ``https://iiif.lib.uni.edu/manifests/<uuid>.json``.

This module reads the feed and writes an index, the same shape as the exhibits index:

    {"citations": {"<preservica ref>": [{"title": "Article title", "url": "https://...", "journal": "..."}]}}

The Preservica harvest reads that index (``citation_links_url`` in config.yaml) and stores the
links on each record (``cited_in_ssim``), so item pages list the articles that cite them and
collection pages list the articles that cite their items. Run it before the nightly harvest:

    python -m ingest.janeway.citations https://journals.example.edu/plugins/collection-sources/feed.json \\
        --out citations.json
"""
from __future__ import annotations

import argparse
import json
import logging
import re
from typing import Callable

from ..core import safe_url

log = logging.getLogger(__name__)

UUID_RE = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.I)

Fetch = Callable[[str], dict]


def refs_in_source(source: dict) -> set[str]:
    """Preservica references in a feed entry's record and manifest addresses."""
    refs: set[str] = set()
    for key in ("record_url", "manifest_url"):
        refs.update(m.lower() for m in UUID_RE.findall(str(source.get(key) or "")))
    return refs


def article_link(source: dict) -> dict | None:
    """Title, address and journal of the citing article, or None without a usable title and URL."""
    article = source.get("article") or {}
    title = re.sub(r"\s+", " ", str(article.get("title") or "")).strip()
    doi = str(article.get("doi") or "").strip()
    url = safe_url(article.get("url")) or (safe_url(f"https://doi.org/{doi}") if doi else None)
    if not title or not url or "|" in title:
        return None
    link = {"title": title, "url": url}
    if article.get("journal"):
        link["journal"] = str(article["journal"]).strip()
    return link


def build_index(feed: dict) -> dict:
    """Map Preservica refs to the published articles that cite them, most recent first."""
    links: dict[str, list[dict]] = {}
    unmatched = 0
    entries = sorted(feed.get("sources") or [],
                     key=lambda s: str((s.get("article") or {}).get("date_published") or ""), reverse=True)
    for source in entries:
        link = article_link(source)
        refs = refs_in_source(source)
        if not link:
            continue
        if not refs:
            unmatched += 1
            log.info("no Preservica reference in %s", source.get("record_url"))
            continue
        for ref in refs:
            bucket = links.setdefault(ref, [])
            if all(existing["url"] != link["url"] for existing in bucket):
                bucket.append(link)
    if unmatched:
        log.warning("%d cited items had no Preservica reference in their addresses", unmatched)
    return {"citations": links}


def http_fetch(session=None) -> Fetch:
    import requests

    http = session or requests.Session()

    def fetch(url: str) -> dict:
        r = http.get(url, timeout=60)
        r.raise_for_status()
        return r.json()

    return fetch


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Index the journal articles that cite Digital Collections records.")
    p.add_argument("feed_url", help="the Collection Sources feed, e.g. https://<janeway>/plugins/collection-sources/feed.json")
    p.add_argument("--out", default="citations.json", help="where to write the index (default citations.json)")
    args = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    index = build_index(http_fetch()(args.feed_url))
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(index, fh, indent=1, sort_keys=True)
    log.info("wrote %s: %d records cited", args.out, len(index["citations"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
