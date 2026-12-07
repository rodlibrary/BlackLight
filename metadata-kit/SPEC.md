# MODS CSV Specification (draft v0.1)

One CSV file per batch, one row per digital item. Each row is a flattened MODS
record plus the file references the indexer needs. This is a starting point for
metadata staff to adjust; change the spec and the validator together
(`validate.py`, the `COLUMNS` table at the top).

## File rules

- UTF-8 encoding (a byte-order mark from Excel is accepted). Comma-delimited,
  standard double-quote escaping.
- The first row is the header row, with column names exactly as below.
  Column order does not matter. Unknown columns are reported as warnings.
- **Repeatable fields** use ` | ` (space, pipe, space) between values,
  e.g. `Floods | Rescue work`. No empty values between pipes.
- **Names with roles** use `Name [role]`, with the role taken from the
  MARC relator terms list, e.g. `Okafor, Grace [interviewee] | Lindqvist, Paul [interviewer]`.
- Leave a cell empty rather than writing "n/a", "none" or "unknown".

## Columns

Required columns are marked **R**. Repeatable columns are marked **[rep]**.

### Identification and context

| Column | Req | MODS element | Notes |
| --- | --- | --- | --- |
| `identifier` | R | `identifier[@type="local"]` | Unique across all batches. Letters, digits, `.` `_` `-` only. Every file name for the item starts with it. |
| `aspace_ref` | | `relatedItem[@type="host"]/identifier` | ArchivesSpace archival object ref_id (the shared identifier). Strongly recommended. |
| `collection_id` | R | `relatedItem[@type="host"]/identifier` | Collection identifier as used in ArchivesSpace. |
| `collection_title` | | `relatedItem[@type="host"]/titleInfo/title` | |

### Description

| Column | Req | MODS element | Notes |
| --- | --- | --- | --- |
| `title` | R | `titleInfo/title` | Supplied titles in square brackets are fine. |
| `subtitle` | | `titleInfo/subTitle` | |
| `alternative_title` | [rep] | `titleInfo[@type="alternative"]/title` | |
| `names_personal` | [rep] | `name[@type="personal"]` + `role/roleTerm` | `Last, First [role]` |
| `names_corporate` | [rep] | `name[@type="corporate"]` + `role/roleTerm` | `Name [role]` |
| `type_of_resource` | R | `typeOfResource` | Controlled, see below. |
| `genre` | [rep] | `genre` | Prefer AAT or LCGFT terms. |
| `date_display` | | `originInfo/dateCreated` | Human-readable date, e.g. `circa 1952`. |
| `date_start` | | `originInfo/dateCreated[@point="start"]` | `YYYY`, `YYYY-MM` or `YYYY-MM-DD`. Drives date search. |
| `date_end` | | `originInfo/dateCreated[@point="end"]` | Same formats; must not be earlier than `date_start`. |
| `date_qualifier` | | `dateCreated/@qualifier` | `approximate`, `inferred` or `questionable`. |
| `language` | [rep] | `language/languageTerm[@type="code"]` | ISO 639-2 codes, e.g. `eng`. |
| `extent` | | `physicalDescription/extent` | Of the analog original, e.g. `1 audiocassette (45 min.)`. |
| `form` | | `physicalDescription/form` | |
| `digital_origin` | R | `physicalDescription/digitalOrigin` | Controlled, see below. |
| `abstract` | | `abstract` | Summary shown in search results; also searchable. |
| `note` | | `note` | |
| `subjects_topic` | [rep] | `subject/topic` | LCSH preferred. |
| `subjects_geographic` | [rep] | `subject/geographic` | |
| `subjects_name` | [rep] | `subject/name` | |
| `subjects_temporal` | [rep] | `subject/temporal` | |

### Rights and access

| Column | Req | MODS element | Notes |
| --- | --- | --- | --- |
| `rights_uri` | R | `accessCondition[@type="use and reproduction"]/@xlink:href` | A rightsstatements.org or Creative Commons URI. |
| `rights_note` | | `accessCondition[@type="use and reproduction"]` | Free text shown with the item. |
| `access_status` | R | `accessCondition[@type="restriction on access"]` | `public` or `restricted`. Only `public` items are indexed. |

### The analog original

| Column | Req | MODS element | Notes |
| --- | --- | --- | --- |
| `physical_location` | R | `location/physicalLocation` | Repository or department holding the original. |
| `shelf_locator` | R | `location/shelfLocator` | e.g. `Box 4, Folder 12`. |

### Files

File columns hold paths relative to the batch's files folder (later, S3 keys
under the batch prefix). Each file name must start with the item's
`identifier`.

| Column | Req | Notes |
| --- | --- | --- |
| `master_file` | R | Preservation-quality master (TIFF, WAV, MKV, etc.). |
| `access_file` | | Access copy; generated later if empty. |
| `ocr_file` | | Plain UTF-8 text. Expected for `text` items. |
| `transcript_file` | | WebVTT (`.vtt`). Expected for sound and moving image items. |

## Controlled values

**type_of_resource:** `text`, `cartographic`, `notated music`, `sound recording`,
`sound recording-musical`, `sound recording-nonmusical`, `still image`,
`moving image`, `three dimensional object`, `software, multimedia`,
`mixed material`

**digital_origin:** `reformatted digital`, `digitized microfilm`,
`digitized other analog`

**date_qualifier:** `approximate`, `inferred`, `questionable`

**access_status:** `public`, `restricted`

## File naming

```
<identifier>.<ext>                 master, e.g. uni-ms123-0004.tif
<identifier>_access.<ext>          access copy, e.g. uni-ms123-0004_access.jpg
<identifier>.txt                   OCR text
<identifier>.vtt                   transcript
<identifier>_p001.tif ...          multi-page items: one master per page
```

For multi-page items, list each page in `master_file` as a repeatable field.

## What the validator checks

Errors (the batch should not be uploaded):

- Missing required columns or empty required fields
- Duplicate or malformed identifiers
- Values outside a controlled list
- Invalid dates, or an end date before the start date
- Rights URI not from rightsstatements.org or Creative Commons
- Referenced files that don't exist, or whose names don't start with the identifier
- OCR files that aren't UTF-8 or are empty
- VTT files that lack the `WEBVTT` header, have malformed timestamps, or
  cues that end before they start

Warnings (review, but uploading is allowed):

- Unknown columns, placeholder values ("n/a", "unknown")
- Missing `aspace_ref`, missing dates, missing language
- `text` items without OCR; sound or moving image items without a transcript
- Names without a role, malformed pipe separators
- Very short OCR files, VTT cues out of order or empty
