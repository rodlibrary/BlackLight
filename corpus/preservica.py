"""What the packager needs from Preservica, through pyPreservica.

`PreservicaSource` is the only class that talks to Preservica; the tests use a fake EntityAPI with the
same methods. Use the catalog's read-only service account: it sees only public material, and the
source checks security tags and MODS access conditions again (the catalog's rule).
"""
from __future__ import annotations

import logging
import os
import xml.etree.ElementTree as ET
from collections import Counter
from dataclasses import dataclass, field
from pathlib import PurePosixPath
from typing import Iterator

from .text import kind_from_name

log = logging.getLogger(__name__)

MODS_NS = "http://www.loc.gov/mods/v3"
DC_NS = "http://www.openarchives.org/OAI/2.0/oai_dc/"


@dataclass
class OcrFile:
    filename: str
    representation: str
    content_object: str
    order: int                        # the content object's position (page order)
    length: int = 0
    handle: object = None             # pyPreservica's Bitstream


@dataclass
class Item:
    ref: str
    title: str
    folders: list[str]                # folder titles from the dataset's top folder down
    metadata: dict = field(default_factory=dict)   # the ingest's MODS / Dublin Core mapping
    files: list[OcrFile] = field(default_factory=list)
    file_types: Counter = field(default_factory=Counter)   # every file suffix seen, for the report


@dataclass
class Skipped:
    ref: str
    title: str
    reason: str


def metadata_fields(xml_text: str | None) -> dict:
    """MODS or Dublin Core, mapped with the catalog ingest's own mappers so the dataset matches the site."""
    if not xml_text:
        return {}
    from ingest.preservica.metadata import dc_fields, mods_fields

    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return {}
    mods = root if root.tag == f"{{{MODS_NS}}}mods" else root.find(f".//{{{MODS_NS}}}mods")
    if mods is not None:
        return mods_fields(mods)
    dc = root if root.tag == f"{{{DC_NS}}}dc" else root.find(f".//{{{DC_NS}}}dc")
    if dc is not None:
        return dc_fields(dc)
    return {}


def entity_api_from_env():
    """pyPreservica's EntityAPI from PRESERVICA_USERNAME / _PASSWORD / _TENANT / _SERVER."""
    from pyPreservica import EntityAPI

    missing = [n for n in ("PRESERVICA_USERNAME", "PRESERVICA_PASSWORD", "PRESERVICA_SERVER") if not os.environ.get(n)]
    if missing:
        raise SystemExit(f"Set these environment variables first: {', '.join(missing)}")
    return EntityAPI(username=os.environ["PRESERVICA_USERNAME"], password=os.environ["PRESERVICA_PASSWORD"],
                     tenant=os.environ.get("PRESERVICA_TENANT"), server=os.environ["PRESERVICA_SERVER"])


class PreservicaSource:
    def __init__(self, api, public_tags: list[str] | tuple[str, ...] = ("open",),
                 representations: tuple[str, ...] = ("access", "preservation")):
        self.api = api
        self.public_tags = {t.lower() for t in public_tags}
        self.representations = tuple(r.lower() for r in representations)
        self.skipped: list[Skipped] = []

    def is_public(self, entity) -> bool:
        return (entity.security_tag or "").lower() in self.public_tags

    def folder(self, ref: str):
        return self.api.folder(ref)

    def walk(self, folder_ref: str, limit: int | None = None) -> Iterator[Item]:
        """Every public asset under the folder, depth first in Preservica's order. Non-public folders
        are skipped with everything in them."""
        top = self.api.folder(folder_ref)
        if not self.is_public(top):
            raise SystemExit(f"Folder {folder_ref} ({top.title}) isn't public (security tag {top.security_tag!r}).")
        count = 0
        stack: list[tuple[str, list[str]]] = [(folder_ref, [])]
        while stack:
            ref, path = stack.pop(0)
            children_folders = []
            for e in self.api.descendants(ref):
                kind = str(getattr(e.entity_type, "value", e.entity_type)).upper()
                if not self.is_public(e):
                    self.skipped.append(Skipped(e.reference, e.title or "", f"not public ({e.security_tag})"))
                    continue
                if kind.endswith("FOLDER") or kind == "SO":
                    children_folders.append((e.reference, path + [e.title or ""]))
                    continue
                item = self.item(e, path)
                if item is None:
                    continue
                yield item
                count += 1
                if limit and count >= limit:
                    return
            stack[0:0] = children_folders

    def item(self, entity, path: list[str]) -> Item | None:
        asset = self.api.asset(entity.reference)
        meta = {}
        for schema in (MODS_NS, DC_NS):
            try:
                meta = metadata_fields(self.api.metadata_for_entity(asset, schema))
            except Exception as exc:  # an odd fragment shouldn't stop the dataset
                log.warning("%s: couldn't read %s metadata: %s", entity.reference, schema, exc)
            if meta:
                break
        if meta.get("restricted"):
            self.skipped.append(Skipped(entity.reference, asset.title or "", "MODS says access is restricted"))
            return None
        item = Item(ref=entity.reference, title=meta.get("title") or asset.title or entity.reference,
                    folders=path, metadata=meta)
        item.files, item.file_types = self.ocr_files(asset)
        return item

    def ocr_files(self, asset) -> tuple[list[OcrFile], Counter]:
        """Candidate OCR files (.txt, ALTO, hOCR) in the active generation of each content object, from
        every representation (the packager picks by preference), and a count of every file type seen."""
        found: list[OcrFile] = []
        types: Counter = Counter()
        reps = list(self.api.representations(asset))
        reps.sort(key=lambda r: self._rep_rank(r))
        for rep in reps:
            rep_name = str(getattr(rep.rep_type, "value", rep.rep_type)).lower()
            for order, co in enumerate(self.api.content_objects(rep), start=1):
                gens = [g for g in self.api.generations(co) if getattr(g, "active", True)] or list(self.api.generations(co))
                if not gens:
                    continue
                for b in gens[-1].bitstreams or []:
                    suffix = PurePosixPath(b.filename).suffix.lower() or "(none)"
                    types[suffix] += 1
                    if kind_from_name(b.filename):
                        found.append(OcrFile(filename=b.filename, representation=rep_name, content_object=co.reference,
                                             order=order, length=int(getattr(b, "length", 0) or 0), handle=b))
        return found, types

    def _rep_rank(self, rep) -> int:
        name = str(getattr(rep.rep_type, "value", rep.rep_type)).lower()
        return self.representations.index(name) if name in self.representations else len(self.representations)

    def read(self, f: OcrFile) -> bytes:
        return self.api.bitstream_bytes(f.handle).getvalue()
