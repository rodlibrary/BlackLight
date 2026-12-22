"""Export published finding aids from ArchivesSpace as EAD 2002 files for ArcLight.

Endpoints used (ArchivesSpace backend API):
  POST {api_url}/users/{username}/login                         form: password
  GET  {api_url}/repositories/{repo}/resources?all_ids=true[&modified_since=EPOCH]
  GET  {api_url}/repositories/{repo}/resources/{id}             publish, suppressed, ead_id
  GET  {api_url}/repositories/{repo}/resource_descriptions/{id}.xml   EAD, published parts only

Use an API user with read-only access to the repository. The export asks for
published content only (include_unpublished=false) and skips resources that
are unpublished or suppressed, so nothing staff have not released reaches the
public site. Digital objects are included (include_daos=true); give them ARK
file URIs in ArchivesSpace so "online content" links open the item in the
Digital Collections site.

Each run writes one file per finding aid, named after its EAD ID, plus a
manifest. On a full run, files exported last time whose resource is no longer
published are deleted and their EAD IDs listed in withdrawn.txt, so they can
be removed from the arclight Solr core (as ArcLight ids: dots become hyphens).
"""
from __future__ import annotations

import json
import logging
import re
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

log = logging.getLogger(__name__)

EAD_NS = "urn:isbn:1-931666-22-9"
MANIFEST = ".export-manifest.json"
WITHDRAWN = "withdrawn.txt"
SAFE_NAME = re.compile(r"[^A-Za-z0-9._-]+")
URL_SAFE_ID = re.compile(r"^[A-Za-z0-9_-]+$")


class ExportError(RuntimeError):
    """ArchivesSpace failed part-way; the run must not delete anything."""


class ArchivesSpaceClient:
    def __init__(self, api_url: str, username: str, password: str, *, session: requests.Session | None = None,
                 timeout: int = 120):
        self.api_url = api_url.rstrip("/")
        self.username = username
        self.password = password
        self.timeout = timeout
        self.session = session or self._new_session()
        self.token: str | None = None

    @staticmethod
    def _new_session() -> requests.Session:
        s = requests.Session()
        retry = Retry(total=3, backoff_factor=1, status_forcelist=(429, 500, 502, 503, 504),
                      allowed_methods=frozenset({"GET"}))
        s.mount("https://", HTTPAdapter(max_retries=retry))
        s.mount("http://", HTTPAdapter(max_retries=retry))
        return s

    def login(self) -> None:
        r = self.session.post(f"{self.api_url}/users/{self.username}/login",
                              data={"password": self.password}, timeout=self.timeout)
        if r.status_code != 200:
            raise ExportError(f"ArchivesSpace login failed (HTTP {r.status_code})")
        self.token = r.json()["session"]

    def get(self, path: str, **params) -> requests.Response:
        if self.token is None:
            self.login()
        r = self.session.get(f"{self.api_url}{path}", params=params or None,
                             headers={"X-ArchivesSpace-Session": self.token}, timeout=self.timeout)
        if r.status_code == 412:  # session expired: log in again once
            self.login()
            r = self.session.get(f"{self.api_url}{path}", params=params or None,
                                 headers={"X-ArchivesSpace-Session": self.token}, timeout=self.timeout)
        return r

    def resource_ids(self, repo_id: int, modified_since: int | None = None) -> list[int]:
        params = {"all_ids": "true"}
        if modified_since is not None:
            params["modified_since"] = str(modified_since)
        r = self.get(f"/repositories/{repo_id}/resources", **params)
        if r.status_code != 200:
            raise ExportError(f"listing resources failed (HTTP {r.status_code})")
        return [int(i) for i in r.json()]

    def resource(self, repo_id: int, resource_id: int) -> dict:
        r = self.get(f"/repositories/{repo_id}/resources/{resource_id}")
        if r.status_code != 200:
            raise ExportError(f"resource {resource_id} failed (HTTP {r.status_code})")
        return r.json()

    def ead(self, repo_id: int, resource_id: int) -> bytes:
        r = self.get(f"/repositories/{repo_id}/resource_descriptions/{resource_id}.xml",
                     include_unpublished="false", include_daos="true", numbered_cs="false",
                     print_pdf="false", ead3="false")
        if r.status_code != 200:
            raise ExportError(f"EAD for resource {resource_id} failed (HTTP {r.status_code})")
        return r.content


@dataclass
class ExportResult:
    exported: dict[str, str] = field(default_factory=dict)   # EAD ID -> file name
    skipped: list[str] = field(default_factory=list)          # reasons, for the log
    withdrawn: list[str] = field(default_factory=list)        # Solr ids of finding aids no longer published
    warnings: list[str] = field(default_factory=list)


def solr_id(ead_id: str) -> str:
    """The collection id ArcLight builds from an EAD ID (Arclight::NormalizedId: strip, dots to hyphens)."""
    return ead_id.strip().replace(".", "-")


def file_name(ead_id: str) -> str:
    return SAFE_NAME.sub("_", ead_id.strip()).strip("._") + ".xml"


def ead_id_from_xml(data: bytes) -> str | None:
    """The <eadid> ArcLight uses as the collection's id; None if missing or the file isn't EAD."""
    try:
        root = ET.fromstring(data)
    except ET.ParseError:
        return None
    node = root.find(f"{{{EAD_NS}}}eadheader/{{{EAD_NS}}}eadid")
    if node is None:
        node = root.find("eadheader/eadid")
    text = (node.text or "").strip() if node is not None else ""
    return text or None


def export(client: ArchivesSpaceClient, repo_id: int, out_dir: Path, *, modified_since: int | None = None,
           delay: float = 0.0) -> ExportResult:
    """Write published finding aids to out_dir. modified_since (Unix time) makes it incremental."""
    out_dir.mkdir(parents=True, exist_ok=True)
    full = modified_since is None
    result = ExportResult()

    for rid in client.resource_ids(repo_id, modified_since):
        res = client.resource(repo_id, rid)
        label = f"resource {rid} ({res.get('title', 'untitled')})"
        if not res.get("publish") or res.get("suppressed"):
            result.skipped.append(f"{label}: not published")
            continue
        data = client.ead(repo_id, rid)
        ead_id = ead_id_from_xml(data)
        if ead_id is None:
            result.skipped.append(f"{label}: no EAD ID; set one in ArchivesSpace before it can be indexed")
            continue
        if ead_id in result.exported:
            result.skipped.append(f"{label}: EAD ID {ead_id} is already used by another resource")
            continue
        if not URL_SAFE_ID.match(solr_id(ead_id)):
            result.warnings.append(f"{label}: EAD ID {ead_id!r} has spaces or symbols, which make awkward "
                                   "ArcLight URLs; letters, digits and hyphens work best")
        name = file_name(ead_id)
        (out_dir / name).write_bytes(data)
        result.exported[ead_id] = name
        if delay:
            time.sleep(delay)

    manifest_path = out_dir / MANIFEST
    previous = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else {}
    if full:
        for ead_id, name in previous.items():
            if ead_id not in result.exported:
                (out_dir / name).unlink(missing_ok=True)
                result.withdrawn.append(solr_id(ead_id))
        manifest = result.exported
    else:
        manifest = {**previous, **result.exported}
    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True), encoding="utf-8")
    (out_dir / WITHDRAWN).write_text("".join(f"{i}\n" for i in sorted(result.withdrawn)), encoding="utf-8")
    return result
