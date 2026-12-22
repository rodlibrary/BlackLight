"""Put a dataset on Zenodo as a draft with a reserved DOI. A person reviews and publishes it there.

Steps (Zenodo REST API, https://developers.zenodo.org):
  1. POST /api/deposit/depositions                  create a draft, with prereserve_doi
  2. the reserved DOI goes into README.txt and CITATION.cff, checksums are redone, the zip is made
  3. PUT  {links.bucket}/<zip name>                  upload the zip
  4. PUT  /api/deposit/depositions/<id>              title, description, creators, license, keywords
Nothing is published: publishing makes the DOI permanent, so that stays a human decision.

The token comes from ZENODO_TOKEN (scopes deposit:write and deposit:actions), never from a file.
--sandbox uses sandbox.zenodo.org, for a trial run with a sandbox token.
"""
from __future__ import annotations

import logging
import os
import re
from pathlib import Path

import requests

from . import package

log = logging.getLogger(__name__)

LIVE = "https://zenodo.org"
SANDBOX = "https://sandbox.zenodo.org"


class ZenodoError(RuntimeError):
    pass


class Zenodo:
    def __init__(self, token: str, *, sandbox: bool = False, session: requests.Session | None = None):
        self.base = SANDBOX if sandbox else LIVE
        self.session = session or requests.Session()
        self.session.headers["Authorization"] = f"Bearer {token}"

    def _check(self, r, what: str) -> dict:
        if r.status_code >= 400:
            raise ZenodoError(f"{what} failed: HTTP {r.status_code} {r.text[:300]}")
        return r.json() if r.content else {}

    def create_draft(self) -> dict:
        r = self.session.post(f"{self.base}/api/deposit/depositions",
                              json={"metadata": {"prereserve_doi": True, "upload_type": "dataset"}}, timeout=60)
        return self._check(r, "creating the draft")

    def upload(self, bucket_url: str, path: Path) -> dict:
        with open(path, "rb") as fh:
            r = self.session.put(f"{bucket_url}/{path.name}", data=fh, timeout=3600)
        return self._check(r, "uploading the zip")

    def set_metadata(self, deposition_id: int, metadata: dict) -> dict:
        r = self.session.put(f"{self.base}/api/deposit/depositions/{deposition_id}",
                             json={"metadata": metadata}, timeout=60)
        return self._check(r, "setting the metadata")


COMMUNITY = "rod-library"   # https://zenodo.org/communities/rod-library


def deposit_metadata(folder: Path, *, title: str, version: str, collection_url: str = "",
                     keywords: list[str] | None = None, community: str = "") -> dict:
    readme = (folder / "README.txt").read_text(encoding="utf-8")
    what = readme.split("WHAT THIS IS", 1)[-1].split("FILES", 1)[0].strip()
    method = readme.split("HOW THE TEXT WAS MADE", 1)[-1].split("QUALITY AND KNOWN ERRORS", 1)[0].strip()
    meta = {
        "upload_type": "dataset",
        "title": title,
        "version": version,
        "description": f"<p>{what}</p><p>{method}</p><p>Files: README.txt (datasheet), metadata.csv, texts/, "
                       "CITATION.cff, SHA256SUMS.</p>",
        "creators": [{"name": "Rod Library, University of Northern Iowa"}],
        "access_right": "open",
        "license": "cc0-1.0",
        "keywords": keywords or ["collections as data", "OCR", "full text", "digital humanities",
                                 "University of Northern Iowa"],
        "language": "eng",
        "prereserve_doi": True,
    }
    if community:
        meta["communities"] = [{"identifier": community}]
    if collection_url:
        meta["related_identifiers"] = [{"identifier": collection_url, "relation": "isDerivedFrom",
                                        "resource_type": "dataset"}]
    return meta


def add_doi(folder: Path, doi: str) -> None:
    """Write the reserved DOI into README.txt and CITATION.cff, then redo the checksums."""
    readme = folder / "README.txt"
    text = readme.read_text(encoding="utf-8")
    lines = text.split("\n")
    if lines[3].startswith("Version") and "DOI:" not in lines[3]:
        lines[3] += f"   DOI: https://doi.org/{doi}"
    text = "\n".join(lines)
    text = re.sub(r"(HOW TO CITE\n[^\n]*?\.)(\n)", lambda m: f"{m.group(1)} https://doi.org/{doi}{m.group(2)}"
                  if doi not in m.group(1) else m.group(0), text, count=1)
    readme.write_text(text, encoding="utf-8")
    cff = folder / "CITATION.cff"
    c = cff.read_text(encoding="utf-8")
    if "doi:" not in c:
        cff.write_text(c + f'doi: "{doi}"\n', encoding="utf-8")
    package.write_checksums(folder)


def draft(folder: Path, *, title: str, version: str, sandbox: bool, collection_url: str = "",
          community: str | None = None, token: str | None = None,
          session: requests.Session | None = None) -> dict:
    """Upload as a draft. On live Zenodo the draft goes to the Rod Library community unless
    community="" is given; the sandbox has no such community, so none is set there."""
    if community is None:
        community = "" if sandbox else COMMUNITY
    token = token or os.environ.get("ZENODO_TOKEN")
    if not token:
        raise SystemExit("Set ZENODO_TOKEN (a Zenodo personal access token with deposit:write) first.")
    z = Zenodo(token, sandbox=sandbox, session=session)
    dep = z.create_draft()
    doi = (dep.get("metadata", {}).get("prereserve_doi") or {}).get("doi", "")
    if doi:
        add_doi(folder, doi)
    zip_path = package.make_zip(folder, version)
    z.upload(dep["links"]["bucket"], zip_path)
    meta = deposit_metadata(folder, title=title, version=version, collection_url=collection_url, community=community)
    z.set_metadata(dep["id"], meta)
    return {"id": dep["id"], "doi": doi, "zip": str(zip_path),
            "review_url": dep.get("links", {}).get("html") or f"{z.base}/deposit/{dep['id']}"}
