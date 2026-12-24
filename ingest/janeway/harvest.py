"""Janeway journal articles, harvested over OAI-PMH, as Digital Collections records.

Janeway publishes every published article at ``<site>/api/oai/`` in two formats. This module
asks for JATS, which (unlike Janeway's oai_dc) carries absolute article addresses, keywords,
the licence and the DOI.

How Janeway's provider behaves (checked against Janeway 1.8 on Django 5.2):
  - no authentication; only published articles are listed
  - identifiers look like oai:<journal code>:id:<article id>
  - deletedRecord is "no": withdrawn articles simply stop appearing, so every run is a
    full harvest and the stale-record sweep removes them
  - sets: one per journal (``ijs``), issue (``ijs:issue:1``) and section

Each journal becomes a collection record (``janeway-<code>``, a top-level folder) and each
article an item inside it (``janeway-<code>-<id>``), so journals get collection pages with
"Browse all N items" and search within. The source is ``janeway``, which the About page's
Technology list already describes.
"""
from __future__ import annotations

import logging
import re
import xml.etree.ElementTree as ET
from typing import Callable, Iterator

from ..core import Record, record_id, safe_url

log = logging.getLogger(__name__)

OAI = "{http://www.openarchives.org/OAI/2.0/}"
XLINK = "{http://www.w3.org/1999/xlink}"
XML_LANG = "{http://www.w3.org/XML/1998/namespace}lang"
OAI_ID = re.compile(r"^oai:([a-z0-9_-]+):id:(\d+)$", re.I)
LANGUAGES = {"en": "English", "es": "Spanish", "fr": "French", "de": "German"}
DOI_URL = "https://doi.org/"

Fetch = Callable[[dict], ET.Element]


class JanewayError(RuntimeError):
    """An OAI-PMH error from Janeway, or a response that isn't OAI-PMH."""


def _text(el: ET.Element | None) -> str:
    """All the text inside an element, whitespace collapsed (titles can hold <italic> etc.)."""
    if el is None:
        return ""
    return re.sub(r"\s+", " ", "".join(el.itertext())).strip()


def _plain(el: ET.Element) -> ET.Element:
    """A copy of the JATS with element namespaces dropped. Janeway's JATS declares no namespace
    of its own, so inside an OAI-PMH response it inherits the OAI one; attributes (xlink:href,
    xml:lang) keep theirs."""
    import copy

    out = copy.deepcopy(el)
    for node in out.iter():
        if isinstance(node.tag, str) and node.tag.startswith("{"):
            node.tag = node.tag.split("}", 1)[1]
    return out


def list_records(fetch: Fetch, prefix: str = "jats", set_spec: str | None = None) -> Iterator[ET.Element]:
    """Every <record>, following resumption tokens."""
    params = {"verb": "ListRecords", "metadataPrefix": prefix}
    if set_spec:
        params["set"] = set_spec
    while True:
        root = fetch(params)
        err = root.find(f"{OAI}error")
        if err is not None:
            if err.get("code") == "noRecordsMatch":
                return
            raise JanewayError(f"OAI-PMH error {err.get('code')}: {(err.text or '').strip()}")
        lr = root.find(f"{OAI}ListRecords")
        if lr is None:
            raise JanewayError("OAI-PMH response has no ListRecords element")
        yield from lr.findall(f"{OAI}record")
        token = (lr.findtext(f"{OAI}resumptionToken") or "").strip()
        if not token:
            return
        params = {"verb": "ListRecords", "resumptionToken": token}


def journal_home(article_url: str | None) -> str | None:
    """The journal's home page, from an article address (everything before /article/)."""
    if not article_url or "/article/" not in article_url:
        return None
    return safe_url(article_url.split("/article/")[0] + "/")


def parse_article(record: ET.Element, source_label: str) -> tuple[Record, dict] | None:
    """(article Record, journal info) for one OAI <record>, or None if it can't be used."""
    header = record.find(f"{OAI}header")
    if header is None or header.get("status") == "deleted":
        return None
    match = OAI_ID.match((header.findtext(f"{OAI}identifier") or "").strip())
    metadata = record.find(f"{OAI}metadata")
    article = _plain(metadata[0]) if metadata is not None and len(metadata) else None
    if article is not None and article.tag != "article":
        article = None
    if not match or article is None:
        log.warning("skipped an OAI record without a Janeway identifier or JATS metadata")
        return None
    code, article_id = match.group(1).lower(), match.group(2)

    meta = article.find("front/article-meta")
    jmeta = article.find("front/journal-meta")
    if meta is None or jmeta is None:
        log.warning("skipped %s: no article-meta or journal-meta", code)
        return None
    journal_title = _text(jmeta.find("journal-title-group/journal-title")) or code.upper()

    url = None
    for uri in meta.findall("self-uri"):
        if uri.get("content-type", "text/html") == "text/html":
            url = safe_url(uri.get(f"{XLINK}href"))
            break

    creators = []
    for contrib in meta.findall("contrib-group/contrib"):
        if contrib.get("contrib-type", "author") != "author":
            continue
        surname = _text(contrib.find("name/surname"))
        given = _text(contrib.find("name/given-names"))
        name = ", ".join(p for p in (surname, given) if p) or _text(contrib.find("collab"))
        if name:
            creators.append(name)

    doi = next((_text(a) for a in meta.findall("article-id") if a.get("pub-id-type") == "doi"), None)
    date = None
    for pub in meta.findall("pub-date"):
        date = pub.get("iso-8601-date") or "-".join(
            p for p in (_text(pub.find("year")), _text(pub.find("month")), _text(pub.find("day"))) if p)
        if pub.get("date-type") in ("pub", None):
            break

    licence = meta.find("permissions/license")
    rights_uri = safe_url(licence.get(f"{XLINK}href")) if licence is not None else None
    rights_note = [t for t in (
        _text(meta.find("permissions/copyright-statement")),
        _text(licence.find("license-p")) if licence is not None else "",
    ) if t]

    volume, issue = _text(meta.find("volume")), _text(meta.find("issue"))
    citation = journal_title
    if volume:
        citation += f", vol. {volume}"
    if issue:
        citation += f", no. {issue}"
    if date:
        citation += f" ({date[:4]})"

    lang = (article.get(XML_LANG) or "").lower()
    journal_id = record_id("janeway", code)
    rec = Record(
        id=record_id("janeway", f"{code}-{article_id}"),
        source="janeway",
        source_label=source_label,
        title=_text(meta.find("title-group/article-title")),
        resource_type=["text"],
        entity_type="asset",
        parent_id=journal_id,
        ancestor_ids=[journal_id],
        ancestor_titles=[journal_title],
        creators=creators,
        publishers=[t for t in [_text(jmeta.find("publisher/publisher-name"))] if t],
        date_display=date,
        date_start=date,
        date_end=date,
        subjects=[_text(k) for k in meta.findall("kwd-group/kwd") if _text(k)],
        genres=["Journal article"] + [
            _text(s) for s in meta.findall("article-categories/subj-group/subject") if _text(s)],
        abstract=_text(meta.find("abstract")) or None,
        notes=[citation],
        languages=[LANGUAGES.get(lang, lang)] if lang else [],
        collection=[journal_title],
        collection_id=journal_id,
        rights_uri=rights_uri,
        rights_note=rights_note,
        identifiers=[t for t in [_text(jmeta.find("issn"))] if t],
        doi=doi,
        url=url or (f"{DOI_URL}{doi}" if doi else None),
        file_formats=["text/html"],
        metadata_format="jats",
    )
    return rec, {"id": journal_id, "code": code, "title": journal_title, "url": journal_home(url)}


def journal_record(journal: dict, source_label: str, count: int) -> Record:
    """The collection record for one journal."""
    return Record(
        id=journal["id"],
        source="janeway",
        source_label=source_label,
        title=journal["title"],
        resource_type=["text"],
        entity_type="folder",
        abstract=f"Articles published in {journal['title']}, a Rod Library journal ({count} in this index).",
        genres=["Journal"],
        collection=[journal["title"]],
        collection_id=journal["id"],
        url=journal.get("url"),
        metadata_format="jats",
    )


def harvest(settings: dict, fetch: Fetch | None = None) -> Iterator[Record]:
    """Article records as they arrive, then one collection record per journal seen."""
    fetch = fetch or http_fetch(settings["oai_url"], delay=float(settings.get("request_delay", 0)))
    label = settings.get("label", "Rod Library journals")
    only = {c.lower() for c in settings.get("journals") or []}
    journals: dict[str, dict] = {}
    counts: dict[str, int] = {}
    for record in list_records(fetch, prefix="jats"):
        parsed = parse_article(record, label)
        if not parsed:
            continue
        rec, journal = parsed
        if only and journal["code"] not in only:
            continue
        journals.setdefault(journal["id"], journal)
        counts[journal["id"]] = counts.get(journal["id"], 0) + 1
        yield rec
    if settings.get("journal_collections", True):
        for jid, journal in journals.items():
            yield journal_record(journal, label, counts[jid])


def http_fetch(oai_url: str, session=None, delay: float = 0.0) -> Fetch:
    """A fetch function for Janeway's OAI-PMH endpoint."""
    import time

    import requests

    http = session or requests.Session()
    http.headers.setdefault("User-Agent", "RodLibrary-DigitalCollections-ingest")

    def fetch(params: dict) -> ET.Element:
        r = http.get(oai_url, params=params, timeout=120)
        r.raise_for_status()
        if delay:
            time.sleep(delay)
        try:
            return ET.fromstring(r.content)
        except ET.ParseError as e:
            raise JanewayError(f"{oai_url} did not return XML: {e}") from e

    return fetch
