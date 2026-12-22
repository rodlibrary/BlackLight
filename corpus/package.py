"""Build a text dataset: texts/<id>.txt, metadata.csv, README.txt, CITATION.cff, SHA256SUMS, a zip.

Layout of a dataset folder (and of the zip, inside one top-level folder):

    README.txt          datasheet: scope, how the text was made, quality, rights, how to cite
    CITATION.cff        citation metadata (GitHub, Zotero and Zenodo read it)
    metadata.csv        one row per text; the filename column matches a file in texts/ exactly
    texts/<id>.txt      plain UTF-8 text, one file per item, pages in order
    ocr/<id>/...        the original ALTO or hOCR files, with word positions (if --keep-ocr)
    SHA256SUMS          checksums of every file above
"""
from __future__ import annotations

import csv
import datetime as dt
import hashlib
import io
import logging
import re
import statistics
import zipfile
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from .preservica import Item, OcrFile, PreservicaSource
from .text import PREFERENCE, PageText, page_text

log = logging.getLogger(__name__)

# Rights statements whose items may go into an openly published dataset without further review.
OPEN_RIGHTS = re.compile(
    r"rightsstatements\.org/(vocab|page)/(NoC-US|NKC)/|creativecommons\.org/(publicdomain/(zero|mark)|licenses/by(-sa)?/)",
    re.I)

RS_NAMES = {
    "InC": "In Copyright", "InC-OW-EU": "In Copyright - EU Orphan Work",
    "InC-EDU": "In Copyright - Educational Use Permitted", "InC-NC": "In Copyright - Non-Commercial Use Permitted",
    "InC-RUU": "In Copyright - Rights-holder(s) Unlocatable or Unidentifiable",
    "NoC-CR": "No Copyright - Contractual Restrictions", "NoC-NC": "No Copyright - Non-Commercial Use Only",
    "NoC-OKLR": "No Copyright - Other Known Legal Restrictions", "NoC-US": "No Copyright - United States",
    "CNE": "Copyright Not Evaluated", "UND": "Copyright Undetermined", "NKC": "No Known Copyright",
}

COLUMNS = ["filename", "id", "preservica_ref", "title", "date", "date_start", "date_end", "creator", "identifier",
           "series", "subject", "place", "language", "type", "genre", "rights_statement", "rights_statement_uri",
           "text_source", "pages", "words", "ocr_confidence", "url"]


def rights_name(uri: str | None) -> str:
    m = re.search(r"rightsstatements\.org/(?:vocab|page)/([A-Za-z-]+)/", uri or "")
    return RS_NAMES.get(m.group(1), "") if m else ""


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:60] or "dataset"


@dataclass
class Options:
    folder: str
    out: Path
    site_url: str = ""
    prefer: tuple[str, ...] = PREFERENCE
    keep_ocr: bool = True
    all_rights: bool = False          # include items whose rights statement isn't open (after review)
    limit: int | None = None
    version: str = "1.0"
    doi: str = ""
    text_method: str = ""             # how the text was made, if staff know it (else detected)
    title: str = ""


@dataclass
class Entry:
    item: Item
    text: str
    kind: str
    pages: int
    words: int
    confidence: float | None
    ocr_files: list[tuple[OcrFile, bytes]] = field(default_factory=list)


@dataclass
class Result:
    folder: Path
    title: str
    entries: list[Entry]
    no_text: list[Item]
    rights_held_back: list[Item]
    file_types: Counter
    skipped_not_public: int


def choose_text(source: PreservicaSource, item: Item, prefer: tuple[str, ...]) -> Entry | None:
    """The item's text from its OCR files, trying each kind in order of preference."""
    by_guess: dict[str, list[OcrFile]] = {}
    for f in item.files:
        guess = f.filename.lower().rsplit(".", 1)[-1]
        key = "txt" if guess == "txt" else ("xml" if guess in ("xml", "alto") else "html")
        by_guess.setdefault(key, []).append(f)
    cache: dict[str, bytes] = {}
    for kind in prefer:
        candidates = by_guess.get({"txt": "txt", "alto": "xml", "hocr": "html"}[kind], [])
        pages: list[tuple[OcrFile, PageText, bytes]] = []
        for f in sorted(candidates, key=lambda c: (c.representation, c.order, c.filename)):
            data = cache.setdefault(f.content_object + f.filename, source.read(f))
            page = page_text(f.filename, data)
            if page and page.kind == kind and page.text.strip():
                pages.append((f, page, data))
        if pages:
            text = "\n\n".join(p.text.strip() for _, p, _ in pages) + "\n"
            confs = [p.confidence for _, p, _ in pages if p.confidence is not None]
            return Entry(item=item, text=text, kind=kind, pages=len(pages), words=sum(p.words for _, p, _ in pages),
                         confidence=round(statistics.mean(confs), 3) if confs else None,
                         ocr_files=[(f, d) for f, _, d in pages] if kind in ("alto", "hocr") else [])
    return None


def record_id(ref: str) -> str:
    return f"preservica-{ref.lower()}"


def metadata_row(entry: Entry, site_url: str) -> dict:
    m = entry.item.metadata
    rid = record_id(entry.item.ref)
    ids = [v for values in (m.get("identifiers") or {}).values() for v in values]
    join = " | ".join
    return {
        "filename": f"texts/{rid}.txt",
        "id": rid,
        "preservica_ref": entry.item.ref,
        "title": entry.item.title,
        "date": m.get("date_display") or "",
        "date_start": m.get("date_start") or "",
        "date_end": m.get("date_end") or "",
        "creator": join(m.get("creators") or []),
        "identifier": join(ids),
        "series": " > ".join(entry.item.folders),
        "subject": join(m.get("subjects") or []),
        "place": join(m.get("places") or []),
        "language": join(m.get("languages") or []),
        "type": m.get("resource_type") or "",
        "genre": join(m.get("genres") or []),
        "rights_statement": rights_name(m.get("rights_uri")),
        "rights_statement_uri": m.get("rights_uri") or "",
        "text_source": entry.kind,
        "pages": entry.pages,
        "words": entry.words,
        "ocr_confidence": "" if entry.confidence is None else entry.confidence,
        "url": f"{site_url.rstrip('/')}/catalog/{rid}" if site_url else "",
    }


def build(source: PreservicaSource, opts: Options) -> Result:
    top = source.folder(opts.folder)
    title = opts.title or f"{top.title}: full text and metadata"
    folder = opts.out / slugify(top.title)
    (folder / "texts").mkdir(parents=True, exist_ok=True)
    entries: list[Entry] = []
    no_text: list[Item] = []
    held: list[Item] = []
    types: Counter = Counter()
    for item in source.walk(opts.folder, limit=opts.limit):
        types.update(item.file_types)
        if not opts.all_rights and not OPEN_RIGHTS.search(item.metadata.get("rights_uri") or ""):
            held.append(item)
            continue
        entry = choose_text(source, item, opts.prefer)
        if entry is None:
            no_text.append(item)
            continue
        entries.append(entry)
        rid = record_id(item.ref)
        (folder / "texts" / f"{rid}.txt").write_text(entry.text, encoding="utf-8")
        if opts.keep_ocr:
            for f, data in entry.ocr_files:
                path = folder / "ocr" / rid / Path(f.filename).name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
        log.info("%s: %s, %d pages, %d words", rid, entry.kind, entry.pages, entry.words)

    with open(folder / "metadata.csv", "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=COLUMNS)
        writer.writeheader()
        for entry in entries:
            writer.writerow(metadata_row(entry, opts.site_url))

    result = Result(folder=folder, title=title, entries=entries, no_text=no_text, rights_held_back=held,
                    file_types=types, skipped_not_public=len(source.skipped))
    write_readme(result, top, opts)
    write_citation(result, top, opts)
    write_checksums(folder)
    return result


def plural(n: int, noun: str) -> str:
    return f"{n} {noun}" + ("" if n == 1 else "s")


def _years(entries: list[Entry]) -> str:
    years = sorted(int(y) for e in entries for y in re.findall(r"\b(1[5-9]\d\d|20\d\d)\b",
                   " ".join(filter(None, [e.item.metadata.get("date_start"), e.item.metadata.get("date_end"),
                                          e.item.metadata.get("date_display")]))))
    return f"{years[0]}-{years[-1]}" if years else "undated"


def detected_method(result: Result) -> str:
    kinds = Counter(e.kind for e in result.entries)
    names = {"alto": "ALTO XML", "hocr": "hOCR", "txt": "plain text"}
    parts = [f"{kinds[k]} {names[k]}" for k in ("alto", "hocr", "txt") if kinds.get(k)]
    if not parts:
        return ""
    listed = parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " and " + parts[-1]
    return (f"The texts come from OCR files stored with the digitized items in Preservica ({listed}). "
            "Unless noted below, the text is uncorrected machine OCR (optical character recognition): "
            "it has not been checked against the page images by a person.")


def quality_text(result: Result) -> str:
    confs = [e.confidence for e in result.entries if e.confidence is not None]
    if not confs:
        return ("The OCR files don't record word confidence, so no error estimate is available. Expect errors, "
                "especially in handwriting, tables, small or faded print and non-English text.")
    low = sum(1 for c in confs if c < 0.8)
    return (f"{len(confs)} of {len(result.entries)} texts record OCR word confidence. Mean confidence per text: "
            f"median {statistics.median(confs):.2f}, lowest {min(confs):.2f}, highest {max(confs):.2f}; "
            f"{plural(low, 'text')} below 0.80 (see the ocr_confidence column). Confidence is the OCR engine's own "
            "estimate, not a measured error rate; texts below about 0.80 usually have many wrong words.")


def write_readme(result: Result, top, opts: Options) -> None:
    rights = Counter(rights_name(e.item.metadata.get("rights_uri")) or e.item.metadata.get("rights_uri") or "none"
                     for e in result.entries)
    words = sum(e.words for e in result.entries)
    today = dt.date.today().isoformat()
    cite_doi = f" https://doi.org/{opts.doi}" if opts.doi else ""
    method = opts.text_method or detected_method(result)
    lines = [
        result.title,
        "=" * len(result.title),
        "",
        f"Version {opts.version}, {today}" + (f"   DOI: https://doi.org/{opts.doi}" if opts.doi else ""),
        "Rod Library, University of Northern Iowa. Digital Collections.",
        "",
        "HOW TO CITE",
        f"Rod Library, University of Northern Iowa. {result.title} (version {opts.version}). {today[:4]}.{cite_doi}",
        "",
        "WHAT THIS IS",
        f"The full text and descriptive metadata of {len(result.entries)} items from \"{top.title}\" in Rod "
        f"Library's Digital Collections ({_years(result.entries)}), about {words:,} words, packaged for text "
        "mining, corpus linguistics and other computational research.",
        (top.description or "").strip(),
        "",
        "FILES",
        "  README.txt      this datasheet",
        "  CITATION.cff    citation metadata",
        "  metadata.csv    one row per text; 'filename' matches a file in texts/ exactly",
        "  texts/          one plain UTF-8 text file per item, pages in order, separated by a blank line",
    ]
    if any(e.ocr_files for e in result.entries) and opts.keep_ocr:
        lines.append("  ocr/            the original OCR files (ALTO or hOCR) with word positions, by item")
    lines += [
        "  SHA256SUMS      checksums; check with: sha256sum -c SHA256SUMS",
        "",
        "metadata.csv columns: " + ", ".join(COLUMNS) + ". Several values in one cell are separated by ' | '.",
        "Each item's catalog record (url column) has its images and full description.",
        "",
        "HOW THE TEXT WAS MADE",
        method,
        "",
        "QUALITY AND KNOWN ERRORS",
        quality_text(result),
        "",
        "SCOPE AND GAPS",
        f"Included: public items in the collection that have text and an open rights statement"
        f"{' (all rights statements, after review)' if opts.all_rights else ''}.",
        f"Not included: {plural(len(result.no_text), 'public item')} with no OCR text (photographs, or pages not "
        "yet OCRed)" + ("" if opts.all_rights else f", and {plural(len(result.rights_held_back), 'item')} whose rights "
                        "statement needs review before open publication") + ". Restricted material is never included.",
        "",
        "RIGHTS AND REUSE",
        "Rights statements of the included items: " + "; ".join(f"{n} ({c})" for n, c in rights.most_common()) + ".",
        "Each item's statement is in metadata.csv (rights_statement, rights_statement_uri). The metadata and this "
        "packaging are dedicated to the public domain (CC0 1.0).",
        "",
        "CONTACT",
        "Rod Library, University of Northern Iowa: library@uni.edu. Please tell us about work that uses this dataset.",
        "",
        f"Made with python -m corpus (github.com/rodlibrary/BlackLight) from Preservica folder {opts.folder} on {today}.",
        "",
    ]
    (result.folder / "README.txt").write_text("\n".join(lines), encoding="utf-8")


def write_citation(result: Result, top, opts: Options) -> None:
    def q(text: str) -> str:
        return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'

    lines = [
        "cff-version: 1.2.0",
        'message: "If you use this dataset, please cite it as below."',
        "type: dataset",
        f"title: {q(result.title)}",
        f"version: {q(opts.version)}",
        f"date-released: {dt.date.today().isoformat()}",
        "authors:",
        '  - name: "Rod Library, University of Northern Iowa"',
        'license: "CC0-1.0"',
        f"abstract: {q(f'Full text and metadata of {len(result.entries)} items from {top.title}.')}",
    ]
    if opts.doi:
        lines.append(f"doi: {q(opts.doi)}")
    if opts.site_url:
        lines.append(f"url: {q(opts.site_url.rstrip('/') + '/catalog/' + record_id(opts.folder))}")
    (result.folder / "CITATION.cff").write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_checksums(folder: Path) -> None:
    lines = []
    for path in sorted(p for p in folder.rglob("*") if p.is_file() and p.name != "SHA256SUMS"):
        lines.append(f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.relative_to(folder).as_posix()}")
    (folder / "SHA256SUMS").write_text("\n".join(lines) + "\n", encoding="utf-8")


def make_zip(folder: Path, version: str) -> Path:
    """<folder>-v<version>.zip next to the folder, with everything inside one top-level folder."""
    target = folder.parent / f"{folder.name}-v{version}.zip"
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        for path in sorted(p for p in folder.rglob("*") if p.is_file()):
            zf.write(path, f"{folder.name}/{path.relative_to(folder).as_posix()}")
    target.write_bytes(buffer.getvalue())
    return target


def report(result: Result) -> str:
    """A summary for the person running the build (not put in the dataset)."""
    types = ", ".join(f"{s} {n}" for s, n in result.file_types.most_common(12)) or "none"
    kinds = Counter(e.kind for e in result.entries)
    return "\n".join([
        f"Dataset: {result.folder}",
        f"  texts: {len(result.entries)} ({', '.join(f'{k} {n}' for k, n in kinds.items()) or 'none'})",
        f"  public items without text: {len(result.no_text)}",
        f"  held back for rights review: {len(result.rights_held_back)} (use --all-rights after review)",
        f"  skipped as not public: {result.skipped_not_public}",
        f"  file types seen in Preservica: {types}",
    ])
