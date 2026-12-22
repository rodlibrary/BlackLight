"""Digital assets in S3: MODS CSV batches (see metadata-kit/SPEC.md).

Digitized items with analog originals live in S3 rather than Preservica; each
batch of them is described in one MODS CSV.

Each batch is validated with metadata-kit/validate.py first; a batch with errors
is not indexed. Restricted rows are skipped. OCR text and VTT transcript text go
into full-text search; the VTT file is also offered as captions.

Settings (the digital_assets section of config.yaml):
  label            display name for the Source facet
  batches          list of batch CSV paths (relative to config.yaml), or a glob
  media_base_url   public base URL of the access copies (CloudFront), e.g. https://media.example.edu/
  validate         true (default) to run the metadata kit validator first
"""
from __future__ import annotations

import csv
import importlib.util
import logging
import re
from pathlib import Path
from typing import Iterator
from urllib.parse import quote

from .core import Record, infer_media_type

log = logging.getLogger(__name__)

KIT_VALIDATOR = Path(__file__).resolve().parents[1] / "metadata-kit" / "validate.py"
SEP = "|"
VTT_TIMING = re.compile(r"^\s*(\d{2,}:)?\d{2}:\d{2}\.\d{3}\s+-->")
TYPE_MAP = {  # MODS typeOfResource -> resource type facet
    "sound recording-musical": "sound recording",
    "sound recording-nonmusical": "sound recording",
}


class BatchInvalid(RuntimeError):
    pass


def _split(value: str | None) -> list[str]:
    return [v.strip() for v in (value or "").split(SEP) if v.strip()]


def _names(value: str | None) -> list[str]:
    """'Okafor, Grace [interviewee]' -> 'Okafor, Grace' (roles are kept out of the facet)."""
    return [re.sub(r"\s*\[[^\]]*\]\s*$", "", n) for n in _split(value)]


def _read_text(path: Path) -> str:
    return path.read_bytes().decode("utf-8-sig", errors="replace")


def vtt_text(path: Path) -> str:
    """Cue text only: drop the header, cue ids, timings and tags."""
    lines, out = _read_text(path).splitlines(), []
    for i, line in enumerate(lines):
        s = line.strip()
        if not s or s.startswith(("WEBVTT", "NOTE")) or VTT_TIMING.match(s):
            continue
        if i + 1 < len(lines) and VTT_TIMING.match(lines[i + 1].strip()):
            continue  # cue identifier line
        out.append(re.sub(r"<[^>]+>", "", s))
    return " ".join(out)


def _validate(csv_path: Path, files_dir: Path) -> None:
    spec = importlib.util.spec_from_file_location("metadata_kit_validate", KIT_VALIDATOR)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    report = mod.validate(csv_path, files_dir)
    if report.errors:
        first = "; ".join(f"row {e['row']} [{e['column']}]: {e['message']}" for e in report.errors[:5])
        raise BatchInvalid(f"{csv_path}: {len(report.errors)} validation error(s), e.g. {first}")
    log.info("%s passed validation with %d warning(s)", csv_path.name, len(report.warnings))


def _media_url(base: str | None, batch_prefix: str, rel: str | None) -> str | None:
    if not base or not rel:
        return None
    return base.rstrip("/") + "/" + quote(f"{batch_prefix}/{rel}".lstrip("/"))


def batch_paths(settings: dict, base_dir: Path) -> list[Path]:
    paths: list[Path] = []
    for entry in settings.get("batches", []):
        matches = sorted(base_dir.glob(entry)) if any(c in entry for c in "*?[") else [base_dir / entry]
        paths.extend(matches)
    if not paths:
        raise BatchInvalid("no batch CSVs configured or found")
    return paths


def to_record(row: dict, settings: dict, source: str, files_dir: Path, batch_prefix: str) -> Record:
    ident = row["identifier"].strip()
    rtype_mods = row.get("type_of_resource", "").strip()
    access = row.get("access_file") or None
    masters = _split(row.get("master_file"))
    base = settings.get("media_base_url")

    full_text = []
    if row.get("ocr_file"):
        full_text.append(_read_text(files_dir / row["ocr_file"]))
    if row.get("transcript_file"):
        full_text.append(vtt_text(files_dir / row["transcript_file"]))

    media_rel = access or (masters[0] if masters else None)
    media_type = infer_media_type(rtype_mods, media_rel)
    media_url = _media_url(base, batch_prefix, access) if access else None

    return Record(
        id=ident.lower(),
        source=source,
        source_label=settings["label"],
        title=" : ".join(x for x in (row.get("title", "").strip(), row.get("subtitle", "").strip()) if x),
        resource_type=[TYPE_MAP.get(rtype_mods, rtype_mods)],
        creators=_names(row.get("names_personal")) + _names(row.get("names_corporate")),
        date_display=row.get("date_display") or None,
        date_start=row.get("date_start") or None,
        date_end=row.get("date_end") or None,
        subjects=(_split(row.get("subjects_topic")) + _split(row.get("subjects_geographic"))
                  + _split(row.get("subjects_name")) + _split(row.get("subjects_temporal"))),
        genres=_split(row.get("genre")),
        abstract=row.get("abstract") or None,
        notes=_split(row.get("note")),
        full_text="\n".join(full_text) or None,
        full_text_url=_media_url(base, batch_prefix, row.get("ocr_file") or row.get("transcript_file")),
        languages=_split(row.get("language")),
        collection=[row["collection_title"]] if row.get("collection_title") else [],
        collection_id=row.get("collection_id") or None,
        rights_uri=row.get("rights_uri") or None,
        rights_note=_split(row.get("rights_note")),
        access_status=row.get("access_status", "").strip(),
        identifiers=[ident],
        aspace_ref=row.get("aspace_ref") or None,
        physical_location=row.get("physical_location") or None,
        shelf_locator=row.get("shelf_locator") or None,
        media_url=media_url,
        media_type=media_type if media_url else None,
        thumbnail_url=media_url if media_type == "image" else None,
        captions_url=_media_url(base, batch_prefix, row.get("transcript_file")) if media_type in ("audio", "video") else None,
        file_formats=sorted({Path(m).suffix.lstrip(".").lower() for m in masters if Path(m).suffix}),
        extra={k: v for k, v in {
            "alternative_title_tesim": _split(row.get("alternative_title")),
            "extent_ssm": [row["extent"]] if row.get("extent") else [],
            "digital_origin_ssi": row.get("digital_origin") or None,
        }.items() if v},
    )


def harvest(settings: dict, source: str, base_dir: Path) -> Iterator[Record]:
    for csv_path in batch_paths(settings, base_dir):
        files_dir = csv_path.parent / "files"
        if settings.get("validate", True):
            _validate(csv_path, files_dir)
        prefix = csv_path.parent.name
        with csv_path.open(encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                row = {(k or "").strip(): (v or "").strip() for k, v in row.items()}
                if not row.get("identifier"):
                    continue
                if row.get("access_status") != "public":
                    log.info("skipping %s: %s", row["identifier"], row.get("access_status") or "no access_status")
                    continue
                yield to_record(row, settings, source, files_dir, prefix)
