"""Turn Preservica's OAI-PMH records, folder tree and thumbnails into Records and Deletions.

The public checks, in order (any failure removes the record from the index):
  1. the service account's role: it should only see the tags you publish
  2. a SecurityTag in the OAI record that isn't in public_security_tags
  3. a MODS accessCondition "restriction on access" saying restricted, closed or embargoed
  4. with resolve_hierarchy: the entity's own SecurityTag from the Entity API,
     and a 403/404 from it (the account can no longer see the entity)
Breadcrumbs include only public folders (see hierarchy.py).
"""
from __future__ import annotations

import json
import logging
import re
import xml.etree.ElementTree as ET
from typing import Iterator

from ..core import Deletion, Record, record_id, safe_url
from urllib.parse import quote

from ..geo import parse_points
from .client import PreservicaClient
from .hierarchy import EntityInfo, Hierarchy
from .local_metadata import local_fields, validate as validate_local
from .metadata import check_strip_paths, dc_document, from_oai_record, media_type_for, mods_document, mods_fields
from .oai import NS, OAI_ID, get_record, list_records
from .thumbnails import ThumbnailCache

log = logging.getLogger(__name__)


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def security_tags(record: ET.Element) -> list[str]:
    """Any SecurityTag values in the record's header/about/XIP, whatever their namespace."""
    out = []
    for e in record.iter():
        if _local(e.tag) == "SecurityTag":
            t = "".join(e.itertext()).strip()
            if t:
                out.append(t)
    return out


def _fill(template: str | None, **values) -> str | None:
    """Fill {uuid} and, for georeference_url_template, {manifest} (the IIIF manifest URL, URL-encoded)."""
    if not template:
        return None
    try:
        return template.format(**values) or None
    except (KeyError, IndexError, ValueError):
        log.warning("bad URL template %r: use {uuid}", template)
        return None


def prefixes(settings: dict) -> list[str]:
    p = settings.get("metadata_prefix") or "MODS"
    return [p] if isinstance(p, str) else list(p)


def load_manifest_index(location: str | None) -> set[str] | None:
    """The refs with a IIIF manifest, from the IIIF pipeline's manifests/index.json (a URL or a file).
    None = no index configured, so the manifest template applies to every item."""
    if not location:
        return None
    try:
        if re.match(r"^https?://", location):
            import requests

            r = requests.get(location, timeout=60)
            r.raise_for_status()
            data = r.json()
        else:
            with open(location, encoding="utf-8") as fh:
                data = json.load(fh)
        refs = set(data.get("manifests") or [])
    except Exception as exc:
        # Better no viewers for one night than viewers pointing at manifests that don't exist.
        log.warning("couldn't read the IIIF manifest index %s (%s); no manifests this run", location, exc)
        return set()
    log.info("IIIF manifest index: %d items", len(refs))
    return refs


def _load_link_index(location: str | None, key: str, what: str) -> dict[str, list[dict]]:
    """Preservica ref -> links, from an index file or URL shaped {key: {ref: [{"title", "url"}]}}.
    Empty when none is configured or it can't be read: the records still index without the links."""
    if not location:
        return {}
    try:
        if re.match(r"^https?://", location):
            import requests

            r = requests.get(location, timeout=60)
            r.raise_for_status()
            data = r.json()
        else:
            with open(location, encoding="utf-8") as fh:
                data = json.load(fh)
        links = {str(k).lower(): list(v) for k, v in (data.get(key) or {}).items()}
    except Exception as exc:
        log.warning("couldn't read the %s %s (%s); no %s this run", what, location, exc, what)
        return {}
    log.info("%s: %d records", what, len(links))
    return links


def load_exhibit_links(location: str | None) -> dict[str, list[dict]]:
    """Preservica ref -> Omeka S exhibits that feature it, from the index written by
    ingest/omeka/exhibits.py (a URL or a file)."""
    return _load_link_index(location, "exhibits", "exhibit links")


def load_citation_links(location: str | None) -> dict[str, list[dict]]:
    """Preservica ref -> journal articles that cite it, from the index written by
    ingest/janeway/citations.py (a URL or a file)."""
    return _load_link_index(location, "citations", "citation links")


def dataset_links(entries: list[dict]) -> dict[str, dict]:
    """Folder ref -> Solr fields for its published text datasets (the datasets setting):
    dataset_ssm "Label|URL" for each download, dataset_doi_ssim for each DOI."""
    out: dict[str, dict] = {}
    for entry in entries:
        ref = str(entry.get("folder") or "").strip().lower()
        url = safe_url(entry.get("url"))
        doi = str(entry.get("doi") or "").strip()
        if not ref or not (url or doi):
            log.warning("datasets entry needs folder and url or doi: %s", entry)
            continue
        fields = out.setdefault(ref, {"dataset_ssm": [], "dataset_doi_ssim": []})
        if url:
            fields["dataset_ssm"].append(f"{entry.get('label') or 'Text and metadata (ZIP)'}|{url}")
        if doi:
            fields["dataset_doi_ssim"].append(doi)
    return out


class Harvester:
    def __init__(self, settings: dict, source: str, client: PreservicaClient | None = None, *,
                 since: str | None = None, dry_run: bool = False, refresh_thumbnails: bool = False):
        self.s = settings
        self.source = source
        self.since = since
        self.client = client or PreservicaClient(settings)
        self.public = {t.lower() for t in settings.get("public_security_tags", ["open"])}
        self.hierarchy = (Hierarchy(self.client, list(self.public), settings.get("skip_top_levels", 0))
                          if settings.get("resolve_hierarchy", True) else None)
        self.thumbs = (ThumbnailCache(self.client, settings["thumbnail_dir"], settings.get("thumbnail_size", "medium"),
                                      refresh=refresh_thumbnails, dry_run=dry_run)
                       if settings.get("thumbnails") else None)
        self.handled: set[str] = set()          # record ids decided in this run (indexed or removed)
        self.chain_folders: dict[str, EntityInfo] = {}   # public folders that appear in breadcrumbs
        self.split_on = settings.get("dc_split", ";") or None
        self.local = validate_local(settings.get("local_metadata") or [])
        # "Download metadata" buttons on record pages: the public record's MODS and Dublin Core, stored in Solr.
        self.mods_download = bool(settings.get("mods_download"))
        self.mods_strip = check_strip_paths(settings.get("mods_download_strip"))
        self.dc_download = bool(settings.get("dc_download"))
        self.dc_strip = check_strip_paths(settings.get("dc_download_strip"), "dc_download_strip")
        # IIIF is optional (it needs the AWS pipeline in iiif/). Off: no manifests or map overlays,
        # whatever the templates say, so every item uses the Preservica hand-off.
        self.iiif = bool(settings.get("iiif_enabled"))
        if self.iiif and not settings.get("iiif_manifest_url_template"):
            log.warning("iiif_enabled is true but iiif_manifest_url_template is empty; no manifests this run")
        if not self.iiif and (settings.get("iiif_manifest_url_template") or settings.get("georeference_url_template")):
            log.info("IIIF templates are set but iiif_enabled is false; ignoring them")
        self.iiif_refs = load_manifest_index(settings.get("iiif_manifest_index_url")) if self.iiif else None
        # Digital exhibits (Omeka S) that feature each record; optional.
        self.exhibit_links = load_exhibit_links(settings.get("exhibit_links_url"))
        # Journal articles (Janeway) that cite each record; optional.
        self.citation_links = load_citation_links(settings.get("citation_links_url"))
        # Text datasets (python -m corpus) published for whole collections, shown on their pages.
        self.datasets = dataset_links(settings.get("datasets") or [])
        if self.local and not self.hierarchy:
            log.warning("local_metadata needs resolve_hierarchy: true (it reads the Entity API); ignored")
            self.local = []

    # ------------------------------------------------------------------ driver

    def __iter__(self) -> Iterator[Record | Deletion]:
        for prefix in prefixes(self.s):
            log.info("harvesting metadataPrefix=%s%s", prefix, f" since {self.since}" if self.since else "")
            for rec in list_records(self.client, prefix, since=self.since, set_spec=self.s.get("oai_set") or None):
                item = self.item(rec)
                if item is not None:
                    yield item
        if self.hierarchy and self.s.get("include_folders", True):
            for ref, info in self.chain_folders.items():
                rid = record_id(self.source, ref)
                if rid not in self.handled:
                    self.handled.add(rid)
                    yield self.folder_record(info)
        if self.hierarchy:
            log.info("Entity API: %d requests, %d folders", self.hierarchy.requests, len(self.hierarchy.folders_seen))
        if self.thumbs:
            log.info("thumbnails downloaded: %d", self.thumbs.fetched)

    # ------------------------------------------------------------------ one OAI record

    def remove(self, rid: str, ref: str, reason: str) -> Deletion:
        self.handled.add(rid)
        if self.thumbs:
            self.thumbs.remove(ref)
        return Deletion(rid, reason, ref)

    def item(self, record: ET.Element) -> Record | Deletion | None:
        header = record.find("oai:header", NS)
        oai_id = (header.findtext("oai:identifier", "", NS) or "").strip() if header is not None else ""
        m = OAI_ID.match(oai_id)
        if not m:
            log.warning("skipping record with unexpected identifier %r", oai_id)
            return None
        kind, ref = m.groups()
        ref = ref.lower()
        rid = record_id(self.source, ref)
        if rid in self.handled:
            return None   # already decided by an earlier metadata prefix in this run

        if header.get("status") == "deleted":
            return self.remove(rid, ref, "deleted in Preservica")
        if kind == "so" and not self.s.get("include_folders", True):
            return None

        tags = security_tags(record)
        if tags and not any(t.lower() in self.public for t in tags):
            return self.remove(rid, ref, f"security tag {tags[0]!r} is not public")

        f = from_oai_record(record, self.split_on)
        if f is None:
            log.debug("%s has no MODS or Dublin Core in this response; skipped", oai_id)
            return None
        if f["restricted"]:
            return self.remove(rid, ref, "MODS accessCondition restricts access")

        info, chain = None, []
        if self.hierarchy:
            info = self.hierarchy.folder(ref) if kind == "so" else self.hierarchy.entity("io", ref)
            if info is None:
                return self.remove(rid, ref, "not visible to the service account")
            if not self.hierarchy.is_public_tag(info.security_tag):
                return self.remove(rid, ref, f"security tag {info.security_tag!r} is not public")
            if kind == "so":
                own = self.hierarchy.chain(ref)
                if not own or own[-1].ref.lower() != ref:
                    return self.remove(rid, ref, "folder is above skip_top_levels or under a hidden folder")
                chain = own[:-1]
            else:
                chain = self.hierarchy.chain(info.parent)
            for folder in chain:
                self.chain_folders.setdefault(folder.ref.lower(), folder)

        title = f["title"] or (info.title if info else None)
        if not title:
            log.warning("%s has no title; skipped", oai_id)
            return None
        local = local_fields(self.client, info, self.local) if self.local and info else {}
        if self.mods_download and f["metadata_format"] == "mods":
            f["mods_xml"] = mods_document(record.find("oai:metadata/mods:mods", NS), self.mods_strip, oai_id)
        if self.dc_download:
            f["dc_xml"] = self.dc_download_for(record, f["metadata_format"], oai_id)
        self.handled.add(rid)
        return self.build(kind, ref, title, f, chain, local=local)

    def dc_download_for(self, record: ET.Element, metadata_format: str, oai_id: str) -> str | None:
        """Dublin Core for the download button. A record harvested as Dublin Core already has it; for a
        MODS record, Preservica's Dublin Core copy is fetched with GetRecord (one request per record)."""
        if metadata_format != "oai_dc":
            record = get_record(self.client, oai_id, "oai_dc")
        dc = record.find("oai:metadata/oai_dc:dc", NS) if record is not None else None
        return dc_document(dc, self.dc_strip, oai_id) if dc is not None else None

    # ------------------------------------------------------------------ building records

    def _hierarchy_fields(self, chain: list[EntityInfo]) -> dict:
        ids = [record_id(self.source, c.ref) for c in chain]
        return {
            "parent_id": ids[-1] if ids else None,
            "ancestor_ids": ids,
            "ancestor_titles": [c.title or "Untitled folder" for c in chain],
        }

    def _thumbnail(self, kind: str, ref: str, changed: bool) -> str | None:
        if not self.thumbs:
            return None
        return self.thumbs.get(kind, ref, changed=changed)

    def build(self, kind: str, ref: str, title: str, f: dict, chain: list[EntityInfo], *,
              changed: bool | None = None, local: dict | None = None) -> Record:
        # Records an incremental harvest returns have changed, so their thumbnails are fetched again.
        changed = self.since is not None if changed is None else changed
        is_folder = kind == "so"
        collection, collection_id = [], None
        how = self.s.get("collection_from", "hierarchy")
        if how in ("hierarchy", "both") and chain:
            collection.append(chain[0].title or "Untitled folder")
            collection_id = record_id(self.source, chain[0].ref)
        elif how in ("hierarchy", "both") and is_folder and self.hierarchy:
            # A top-level folder is its own collection, so the facet finds the collection record too.
            collection.append(title)
            collection_id = record_id(self.source, ref)
        if how in ("mods", "both") or (how == "hierarchy" and not chain and not is_folder):
            if f["collection"]:
                collection.append(f["collection"])
                collection_id = collection_id or f["collection_id"]

        media_type = None if is_folder else media_type_for(f)
        values = {"uuid": ref}
        media = None if is_folder else _fill(self.s.get("media_url_template"), **values)
        landing = _fill(self.s.get("folder_landing_url_template" if is_folder else "landing_url_template"), **values)
        thumb_url = _fill(self.s.get("thumbnail_url_template"), **values)
        ids = f["identifiers"]
        aspace = ids.get("aspace") or ids.get("archivesspace") or []
        local = dict(local or {})
        coordinates = list(f.get("coordinates", []))
        for point in parse_points(local.pop("coordinates", [])):
            if point not in coordinates:
                coordinates.append(point)
        has_manifest = self.iiif and not is_folder and (self.iiif_refs is None or ref in self.iiif_refs)
        manifest = _fill(self.s.get("iiif_manifest_url_template"), **values) if has_manifest else None
        georef = (_fill(self.s.get("georeference_url_template"), uuid=ref, manifest=quote(manifest, safe=""))
                  if manifest else None)

        return Record(
            id=record_id(self.source, ref),
            source=self.source,
            source_label=self.s.get("label", "Preservica"),
            title=title,
            resource_type=[f["resource_type"] or ("mixed material" if is_folder else "text")],
            entity_type="folder" if is_folder else "asset",
            preservica_ref=ref,
            **self._hierarchy_fields(chain),
            creators=f["creators"],
            contributors=f["contributors"],
            publishers=f["publishers"],
            date_display=f["date_display"],
            date_start=f["date_start"],
            date_end=f["date_end"],
            subjects=f["subjects"],
            places=f["places"],
            genres=f["genres"],
            abstract=f["abstract"],
            notes=f["notes"],
            languages=f["languages"],
            collection=collection,
            collection_id=collection_id,
            rights_uri=f["rights_uri"],
            rights_note=f["rights_note"],
            identifiers=[f"oai:{kind}:{ref}"] + [v for vals in ids.values() for v in vals],
            doi=next(iter(ids.get("doi", [])), None),
            aspace_ref=next(iter(aspace), None),
            exhibits=self.exhibit_links.get(ref.lower(), []),
            citations=self.citation_links.get(ref.lower(), []),
            physical_location=f["physical_location"],
            shelf_locator=f["shelf_locator"],
            url=landing,
            media_url=media,
            media_type=media_type if media else None,
            thumbnail_url=thumb_url or (media if media and media_type == "image" else None),
            thumbnail_file=None if thumb_url else self._thumbnail(kind, ref, changed),
            iiif_manifest_url=manifest,
            georeference_url=georef,
            coordinates=coordinates,
            file_formats=f["file_formats"],
            metadata_format=f["metadata_format"],
            mods_xml=f.get("mods_xml"),
            dc_xml=f.get("dc_xml"),
            extra={k: v for k, v in {
                "alternative_title_tesim": f["alt_titles"],
                "extent_ssm": f["extent"],
                "digital_origin_ssi": f["digital_origin"],
                "relation_ssm": f["relations"],
                **(self.datasets.get(ref.lower(), {}) if is_folder else {}),
                **local,
            }.items() if v},
        )

    def folder_record(self, info: EntityInfo) -> Record:
        """A collection record for a public folder known only from the Entity API."""
        ref = info.ref.lower()
        chain = self.hierarchy.chain(info.parent) if self.hierarchy else []
        description = info.description if info.description and not re.fullmatch(r"\s*", info.description) else None
        f = {
            "resource_type": "mixed material", "media_hint": "", "creators": [], "contributors": [],
            "publishers": [], "date_display": None, "date_start": None, "date_end": None, "subjects": [],
            "places": [], "genres": [], "abstract": description, "notes": [], "languages": [],
            "collection": None, "collection_id": None, "rights_uri": None, "rights_note": [],
            "identifiers": {}, "physical_location": None, "shelf_locator": None, "file_formats": [],
            "metadata_format": "entity", "alt_titles": [], "extent": [], "digital_origin": None, "relations": [],
            "coordinates": [],
        }
        f.update(self.folder_downloads(ref))
        # Not reported as changed by OAI-PMH: keep its cached thumbnail.
        return self.build("so", ref, info.title or "Untitled folder", f, chain, changed=False)

    def folder_downloads(self, ref: str) -> dict:
        """MODS and Dublin Core for the download buttons of a folder known only from the Entity API
        (a folder above a harvested item that this run's OAI-PMH results didn't include). Each is fetched
        with GetRecord and offered only if its OAI record has no non-public security tag. If the folder's
        MODS restricts access, neither is offered, as an item with that MODS is left out of the index."""
        out: dict = {}
        if not (self.mods_download or self.dc_download):
            return out
        oai_id = f"oai:so:{ref}"
        prefix = next((p for p in prefixes(self.s) if p.lower() == "mods"), "MODS")
        record = get_record(self.client, oai_id, prefix)
        mods = record.find("oai:metadata/mods:mods", NS) if record is not None else None
        if mods is not None:
            if mods_fields(mods)["restricted"]:
                log.info("%s: MODS restricts access; no metadata downloads for this folder", oai_id)
                return out
            if self.mods_download and self._record_is_public(record):
                out["mods_xml"] = mods_document(mods, self.mods_strip, oai_id)
        if self.dc_download:
            record = get_record(self.client, oai_id, "oai_dc")
            dc = record.find("oai:metadata/oai_dc:dc", NS) if record is not None else None
            if dc is not None and self._record_is_public(record):
                out["dc_xml"] = dc_document(dc, self.dc_strip, oai_id)
        return out

    def _record_is_public(self, record: ET.Element) -> bool:
        tags = security_tags(record)
        return not tags or any(t.lower() in self.public for t in tags)


def harvest(settings: dict, source: str, since: str | None = None, client: PreservicaClient | None = None,
            **kwargs) -> Iterator[Record | Deletion]:
    return iter(Harvester(settings, source, client, since=since, **kwargs))
