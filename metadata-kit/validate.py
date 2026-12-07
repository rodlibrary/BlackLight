#!/usr/bin/env python3
"""Validate a MODS CSV batch and the OCR/VTT/media files it references.

Usage:
    python3 validate.py BATCH.csv [--files DIR] [--json REPORT.json]

--files   Folder holding the batch's files (default: a "files" folder next to the CSV).
--json    Also write the report as JSON (for automation).

Exit code: 0 = no errors (warnings allowed), 1 = errors found, 2 = could not read the CSV.
Standard library only; Python 3.9+.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import re
import sys
from pathlib import Path

# --------------------------------------------------------------------------
# Specification. Keep in step with SPEC.md.
# --------------------------------------------------------------------------
SEP = " | "

# column: (required, repeatable)
COLUMNS = {
    "identifier": (True, False),
    "aspace_ref": (False, False),
    "collection_id": (True, False),
    "collection_title": (False, False),
    "title": (True, False),
    "subtitle": (False, False),
    "alternative_title": (False, True),
    "names_personal": (False, True),
    "names_corporate": (False, True),
    "type_of_resource": (True, False),
    "genre": (False, True),
    "date_display": (False, False),
    "date_start": (False, False),
    "date_end": (False, False),
    "date_qualifier": (False, False),
    "language": (False, True),
    "extent": (False, False),
    "form": (False, False),
    "digital_origin": (True, False),
    "abstract": (False, False),
    "note": (False, False),
    "subjects_topic": (False, True),
    "subjects_geographic": (False, True),
    "subjects_name": (False, True),
    "subjects_temporal": (False, True),
    "rights_uri": (True, False),
    "rights_note": (False, False),
    "access_status": (True, False),
    "physical_location": (True, False),
    "shelf_locator": (True, False),
    "master_file": (True, True),
    "access_file": (False, False),
    "ocr_file": (False, False),
    "transcript_file": (False, False),
}

CONTROLLED = {
    "type_of_resource": {
        "text", "cartographic", "notated music", "sound recording",
        "sound recording-musical", "sound recording-nonmusical", "still image",
        "moving image", "three dimensional object", "software, multimedia",
        "mixed material",
    },
    "digital_origin": {"reformatted digital", "digitized microfilm", "digitized other analog"},
    "date_qualifier": {"approximate", "inferred", "questionable"},
    "access_status": {"public", "restricted"},
}

AV_TYPES = {"sound recording", "sound recording-musical", "sound recording-nonmusical", "moving image"}
PLACEHOLDERS = {"n/a", "na", "none", "unknown", "tbd", "null", "-", "?"}
ID_RE = re.compile(r"^[A-Za-z0-9._-]+$")
DATE_RE = re.compile(r"^(\d{4})(?:-(\d{2})(?:-(\d{2}))?)?$")
LANG_RE = re.compile(r"^[a-z]{3}$")
NAME_RE = re.compile(r"^(?P<name>[^\[\]]+?)(?:\s*\[(?P<role>[^\[\]]+)\])?$")
RIGHTS_RE = re.compile(
    r"^https?://(rightsstatements\.org/vocab/[A-Za-z-]+/1\.0/?|creativecommons\.org/(licenses|publicdomain)/[^\s]+)$"
)
VTT_TS = r"(?:(\d{2,}):)?([0-5]\d):([0-5]\d)\.(\d{3})"
VTT_CUE_RE = re.compile(rf"^{VTT_TS}\s+-->\s+{VTT_TS}(?:\s+.*)?$")


# --------------------------------------------------------------------------
class Report:
    def __init__(self) -> None:
        self.issues: list[dict] = []

    def add(self, level: str, row: int | None, column: str | None, message: str) -> None:
        self.issues.append({"level": level, "row": row, "column": column, "message": message})

    def error(self, row, column, message):
        self.add("error", row, column, message)

    def warn(self, row, column, message):
        self.add("warning", row, column, message)

    @property
    def errors(self):
        return [i for i in self.issues if i["level"] == "error"]

    @property
    def warnings(self):
        return [i for i in self.issues if i["level"] == "warning"]


def split_rep(value: str) -> list[str]:
    return [v.strip() for v in value.split("|")]


def parse_date(value: str) -> tuple[dt.date, dt.date] | None:
    """Return (earliest, latest) day covered by a YYYY, YYYY-MM or YYYY-MM-DD value."""
    m = DATE_RE.match(value)
    if not m:
        return None
    y, mo, d = m.group(1), m.group(2), m.group(3)
    try:
        if d:
            day = dt.date(int(y), int(mo), int(d))
            return day, day
        if mo:
            first = dt.date(int(y), int(mo), 1)
            nxt = dt.date(int(y) + (int(mo) == 12), int(mo) % 12 + 1, 1)
            return first, nxt - dt.timedelta(days=1)
        return dt.date(int(y), 1, 1), dt.date(int(y), 12, 31)
    except ValueError:
        return None


def vtt_seconds(groups) -> float:
    h, m, s, ms = groups
    return int(h or 0) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000


# --------------------------------------------------------------------------
def check_ocr(path: Path, rownum: int, col: str, rep: Report) -> None:
    try:
        text = path.read_bytes().decode("utf-8-sig")
    except UnicodeDecodeError:
        rep.error(rownum, col, f"{path.name} is not valid UTF-8 text")
        return
    words = len(text.split())
    if words == 0:
        rep.error(rownum, col, f"{path.name} is empty")
    elif words < 20:
        rep.warn(rownum, col, f"{path.name} has only {words} words; check the OCR ran correctly")


def check_vtt(path: Path, rownum: int, col: str, rep: Report) -> None:
    try:
        text = path.read_bytes().decode("utf-8-sig")
    except UnicodeDecodeError:
        rep.error(rownum, col, f"{path.name} is not valid UTF-8 text")
        return
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    if not lines or not lines[0].startswith("WEBVTT"):
        rep.error(rownum, col, f"{path.name} does not start with the WEBVTT header")
    cues, last_start, bad = 0, -1.0, 0
    i = 1
    while i < len(lines):
        line = lines[i].strip()
        if "-->" in line:
            m = VTT_CUE_RE.match(line)
            if not m:
                bad += 1
                if bad <= 3:
                    rep.error(rownum, col, f"{path.name} line {i + 1}: malformed timestamp line '{line}'")
                i += 1
                continue
            g = m.groups()
            start, end = vtt_seconds(g[0:4]), vtt_seconds(g[4:8])
            cues += 1
            if end <= start:
                rep.error(rownum, col, f"{path.name} line {i + 1}: cue ends before it starts")
            if start < last_start:
                rep.warn(rownum, col, f"{path.name} line {i + 1}: cue starts earlier than the previous cue")
            last_start = start
            # cue text = following non-blank lines
            j, payload = i + 1, []
            while j < len(lines) and lines[j].strip():
                payload.append(lines[j])
                j += 1
            if not payload:
                rep.warn(rownum, col, f"{path.name} line {i + 1}: cue has no text")
            i = j
            continue
        i += 1
    if bad > 3:
        rep.error(rownum, col, f"{path.name}: {bad - 3} more malformed timestamp lines")
    if cues == 0 and bad == 0:
        rep.error(rownum, col, f"{path.name} contains no cues")


def check_file_ref(value: str, ident: str, files_dir: Path, rownum: int, col: str, rep: Report) -> Path | None:
    rel = value.strip()
    if rel.startswith("/") or ".." in Path(rel).parts:
        rep.error(rownum, col, f"'{rel}' must be a path inside the batch's files folder")
        return None
    path = files_dir / rel
    if ident and not Path(rel).name.startswith(ident):
        rep.error(rownum, col, f"file name '{Path(rel).name}' must start with the identifier '{ident}'")
    if not path.is_file():
        rep.error(rownum, col, f"file not found: {rel}")
        return None
    return path


# --------------------------------------------------------------------------
def validate(csv_path: Path, files_dir: Path) -> Report:
    rep = Report()
    try:
        raw = csv_path.read_bytes().decode("utf-8-sig")
    except UnicodeDecodeError:
        rep.error(None, None, "the CSV is not UTF-8; in Excel use 'Save As > CSV UTF-8'")
        return rep

    reader = csv.DictReader(raw.splitlines())
    headers = [h.strip() for h in (reader.fieldnames or [])]
    if not headers:
        rep.error(None, None, "the CSV has no header row")
        return rep
    reader.fieldnames = headers

    dupes = {h for h in headers if headers.count(h) > 1}
    for h in sorted(dupes):
        rep.error(None, h, "column appears more than once")
    for h in headers:
        if h and h not in COLUMNS:
            rep.warn(None, h, "unknown column (ignored by the indexer); check spelling")
    missing = [c for c, (req, _) in COLUMNS.items() if req and c not in headers]
    for c in missing:
        rep.error(None, c, "required column is missing")

    seen_ids: dict[str, int] = {}
    today = dt.date.today()
    rows = 0

    for rownum, row in enumerate(reader, start=2):  # row 1 is the header
        if None in row:
            rep.error(rownum, None, "row has more cells than there are columns (check for unquoted commas)")
            row.pop(None)
        vals = {k: (v or "").strip() for k, v in row.items() if k}
        if not any(vals.values()):
            continue
        rows += 1
        ident = vals.get("identifier", "")

        # required + placeholders + separators
        for col, (req, repeatable) in COLUMNS.items():
            v = vals.get(col, "")
            if req and col in headers and not v:
                rep.error(rownum, col, "required value is empty")
            if not v:
                continue
            if v.lower() in PLACEHOLDERS:
                rep.warn(rownum, col, f"placeholder value '{v}'; leave the cell empty instead")
            if repeatable and "|" in v:
                parts = split_rep(v)
                if any(p == "" for p in parts):
                    rep.error(rownum, col, "empty value between pipe separators")
                if not re.search(r"\S \| \S", v) or re.search(r"\S\||\|\S", v):
                    rep.warn(rownum, col, "use ' | ' (space, pipe, space) between values")
            elif not repeatable and "|" in v and col not in ("abstract", "note", "rights_note", "title"):
                rep.warn(rownum, col, "contains '|' but this column is not repeatable")

        # identifier
        if ident:
            if not ID_RE.match(ident):
                rep.error(rownum, "identifier", f"'{ident}' may contain only letters, digits, '.', '_' and '-'")
            if ident in seen_ids:
                rep.error(rownum, "identifier", f"duplicate of row {seen_ids[ident]}")
            else:
                seen_ids[ident] = rownum

        # controlled lists
        for col, allowed in CONTROLLED.items():
            v = vals.get(col, "")
            if v and v not in allowed:
                hint = next((a for a in allowed if a.lower() == v.lower()), None)
                extra = f" (did you mean '{hint}'?)" if hint else ""
                rep.error(rownum, col, f"'{v}' is not an allowed value{extra}")

        # dates
        start = end = None
        for col in ("date_start", "date_end"):
            v = vals.get(col, "")
            if v:
                parsed = parse_date(v)
                if not parsed:
                    rep.error(rownum, col, f"'{v}' is not a valid YYYY, YYYY-MM or YYYY-MM-DD date")
                else:
                    if parsed[0] > today:
                        rep.error(rownum, col, f"'{v}' is in the future")
                    if col == "date_start":
                        start = parsed
                    else:
                        end = parsed
        if start and end and end[1] < start[0]:
            rep.error(rownum, "date_end", "end date is earlier than start date")
        if not vals.get("date_start") and not vals.get("date_end"):
            rep.warn(rownum, "date_start", "no date; the item won't appear in date range searches")
        if vals.get("date_qualifier") and not vals.get("date_start"):
            rep.warn(rownum, "date_qualifier", "qualifier given without a date")

        # language
        langs = vals.get("language", "")
        if not langs:
            rep.warn(rownum, "language", "no language code")
        else:
            for code in split_rep(langs):
                if code and not LANG_RE.match(code):
                    rep.error(rownum, "language", f"'{code}' is not a three-letter ISO 639-2 code")

        # names
        for col in ("names_personal", "names_corporate"):
            v = vals.get(col, "")
            for name in (split_rep(v) if v else []):
                if not name:
                    continue
                m = NAME_RE.match(name)
                if not m:
                    rep.error(rownum, col, f"'{name}' doesn't match 'Name [role]'")
                elif not m.group("role"):
                    rep.warn(rownum, col, f"'{name}' has no [role]")
                if col == "names_personal" and m and "," not in m.group("name"):
                    rep.warn(rownum, col, f"'{name}' is not in 'Last, First' form")

        # rights
        uri = vals.get("rights_uri", "")
        if uri and not RIGHTS_RE.match(uri):
            rep.error(rownum, "rights_uri", f"'{uri}' is not a rightsstatements.org or Creative Commons URI")

        # context
        if not vals.get("aspace_ref"):
            rep.warn(rownum, "aspace_ref", "no ArchivesSpace ref; the item won't link to its finding aid")

        # files
        for f in split_rep(vals.get("master_file", "")) if vals.get("master_file") else []:
            if f:
                check_file_ref(f, ident, files_dir, rownum, "master_file", rep)
        if vals.get("access_file"):
            check_file_ref(vals["access_file"], ident, files_dir, rownum, "access_file", rep)

        rtype = vals.get("type_of_resource", "")
        ocr = vals.get("ocr_file", "")
        vtt = vals.get("transcript_file", "")
        if ocr:
            p = check_file_ref(ocr, ident, files_dir, rownum, "ocr_file", rep)
            if p:
                check_ocr(p, rownum, "ocr_file", rep)
        elif rtype == "text":
            rep.warn(rownum, "ocr_file", "text item has no OCR; full-text search won't find it")
        if vtt:
            if not vtt.lower().endswith(".vtt"):
                rep.error(rownum, "transcript_file", "transcript must be a .vtt file")
            p = check_file_ref(vtt, ident, files_dir, rownum, "transcript_file", rep)
            if p and vtt.lower().endswith(".vtt"):
                check_vtt(p, rownum, "transcript_file", rep)
            if rtype and rtype not in AV_TYPES:
                rep.warn(rownum, "transcript_file", f"transcript given for a '{rtype}' item")
        elif rtype in AV_TYPES:
            rep.warn(rownum, "transcript_file", "audiovisual item has no transcript; no captions or transcript search")

        if vals.get("access_status") == "restricted":
            rep.add("info", rownum, "access_status", "restricted: will not be indexed or published")

    if rows == 0:
        rep.error(None, None, "the CSV has no data rows")
    rep.rows = rows
    return rep


# --------------------------------------------------------------------------
def print_report(rep: Report, csv_path: Path) -> None:
    print(f"\nValidation report: {csv_path.name}")
    print(f"  {getattr(rep, 'rows', 0)} item(s), {len(rep.errors)} error(s), {len(rep.warnings)} warning(s)\n")
    for level, label in (("error", "ERRORS"), ("warning", "WARNINGS"), ("info", "NOTES")):
        items = [i for i in rep.issues if i["level"] == level]
        if not items:
            continue
        print(label)
        for i in items:
            where = f"row {i['row']}" if i["row"] else "file"
            col = f" [{i['column']}]" if i["column"] else ""
            print(f"  {where}{col}: {i['message']}")
        print()
    print("RESULT: " + ("FAIL - fix errors before uploading" if rep.errors else "PASS"))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Validate a MODS CSV batch.")
    ap.add_argument("csv", type=Path)
    ap.add_argument("--files", type=Path, help="folder holding the batch's files (default: ./files next to the CSV)")
    ap.add_argument("--json", type=Path, help="also write the report as JSON")
    args = ap.parse_args(argv)

    if not args.csv.is_file():
        print(f"Cannot find {args.csv}", file=sys.stderr)
        return 2
    files_dir = args.files or args.csv.parent / "files"
    rep = validate(args.csv, files_dir)
    print_report(rep, args.csv)
    if args.json:
        args.json.write_text(json.dumps({
            "csv": str(args.csv), "items": getattr(rep, "rows", 0),
            "errors": len(rep.errors), "warnings": len(rep.warnings), "issues": rep.issues,
        }, indent=2), encoding="utf-8")
    return 1 if rep.errors else 0


if __name__ == "__main__":
    sys.exit(main())
