"""Links from Digital Collections records to the Omeka S digital exhibits that feature them.

Omeka S keeps each exhibit as a *site*; an exhibit's items are the items in its site's item pool.
Curators record where an item came from in one of its values (by default dcterms:identifier,
dcterms:source or dcterms:relation): a Preservica reference (a UUID), a Universal Access address,
or this site's record address, all of which contain the UUID.

This module reads the Omeka S REST API (public resources need no key) and writes an index:

    {"exhibits": {"<preservica ref>": [{"title": "Exhibit title", "url": "https://.../s/slug"}]}}

The Preservica harvest reads that index (``exhibit_links_url`` in config.yaml) and stores the
links on each record (``exhibit_ssim``), so item pages can link to their exhibits and collection
pages can list the exhibits that use their items. Run it before the nightly harvest:

    python -m ingest.omeka.exhibits https://exhibits.lib.uni.edu --out exhibits.json
"""
from __future__ import annotations

import argparse
import json
import logging
import re
from typing import Callable, Iterable

from ..core import safe_url

log = logging.getLogger(__name__)

UUID_RE = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.I)
DEFAULT_PROPERTIES = ("dcterms:identifier", "dcterms:source", "dcterms:relation")
PER_PAGE = 100

Fetch = Callable[[str, dict], list]


def refs_in_item(item: dict, properties: Iterable[str] = DEFAULT_PROPERTIES) -> set[str]:
    """Preservica references found in an Omeka S item's values (literals and URIs)."""
    refs: set[str] = set()
    for prop in properties:
        for value in item.get(prop) or []:
            if value.get("is_public") is False:
                continue
            for text in (value.get("@value"), value.get("@id")):
                if text:
                    refs.update(m.lower() for m in UUID_RE.findall(str(text)))
    return refs


def site_link(site: dict, base_url: str) -> dict | None:
    """Title and public address of an exhibit (an Omeka S site), or None if it isn't public."""
    if site.get("o:is_public") is False:
        return None
    title = (site.get("o:title") or "").strip()
    slug = site.get("o:slug")
    url = safe_url(site.get("o:url") if site.get("o:url", "").startswith("http") else None) or (
        safe_url(f"{base_url.rstrip('/')}/s/{slug}") if slug else None)
    if not title or not url or "|" in title:
        return None
    return {"title": title, "url": url}


def build_index(base_url: str, fetch: Fetch, properties: Iterable[str] = DEFAULT_PROPERTIES) -> dict:
    """Map Preservica refs to the public exhibits whose item pools include them."""
    props = tuple(properties)
    links: dict[str, list[dict]] = {}
    for site in fetch("sites", {}):
        link = site_link(site, base_url)
        if not link:
            continue
        found = 0
        for item in fetch("items", {"site_id": site.get("o:id")}):
            if item.get("o:is_public") is False:
                continue
            for ref in refs_in_item(item, props):
                bucket = links.setdefault(ref, [])
                if link not in bucket:
                    bucket.append(link)
                    found += 1
        log.info("exhibit %r: %d linked records", link["title"], found)
    return {"exhibits": links}


def rest_fetch(base_url: str, session=None, delay: float = 0.0) -> Fetch:
    """A fetch function for the Omeka S REST API, following its pages."""
    import time

    import requests

    http = session or requests.Session()

    def fetch(resource: str, params: dict) -> list:
        out, page = [], 1
        while True:
            r = http.get(f"{base_url.rstrip('/')}/api/{resource}",
                         params={**params, "page": page, "per_page": PER_PAGE}, timeout=60)
            r.raise_for_status()
            batch = r.json()
            out.extend(batch)
            if len(batch) < PER_PAGE:
                return out
            page += 1
            if delay:
                time.sleep(delay)

    return fetch


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Index the Omeka S exhibits that feature Digital Collections records.")
    p.add_argument("base_url", help="Omeka S address, e.g. https://exhibits.lib.uni.edu")
    p.add_argument("--out", default="exhibits.json", help="where to write the index (default exhibits.json)")
    p.add_argument("--property", action="append", dest="properties",
                   help=f"property holding the Preservica reference (repeatable; default {', '.join(DEFAULT_PROPERTIES)})")
    args = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    index = build_index(args.base_url, rest_fetch(args.base_url), args.properties or DEFAULT_PROPERTIES)
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(index, fh, indent=1, sort_keys=True)
    log.info("wrote %s: %d records in exhibits", args.out, len(index["exhibits"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
