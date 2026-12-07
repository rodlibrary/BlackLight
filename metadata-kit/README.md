# Metadata Kit (draft v0.1)

Tools for preparing MODS CSV batches for the S3 digital assets bucket and the
discovery platform.

| File | What it is |
| --- | --- |
| `SPEC.md` | The MODS CSV specification: columns, MODS mapping, controlled values, file naming |
| `template.csv` | Blank template with every column header |
| `validate.py` | Validator for a batch CSV and the files it references |
| `samples/good/` | A valid batch: a multi-page text item with OCR, a photograph, an oral history with a VTT transcript, and a restricted item |
| `samples/bad/` | A batch with deliberate mistakes, to show what the validator catches |

The sample records are invented for illustration; the master files in
`samples/*/files` are placeholders.

## Batch layout

```
my-batch/
  batch.csv
  files/
    uni-ms123-0001_p001.tif
    uni-ms123-0001.txt
    uni-ms123-0003.wav
    uni-ms123-0003.vtt
    ...
```

## Running the validator

Requires Python 3.9 or later; no extra packages.

```
python3 validate.py my-batch/batch.csv
python3 validate.py my-batch/batch.csv --files /path/to/files --json report.json
```

- **Errors** must be fixed before a batch is uploaded. The script exits with
  code 1 so it can block an automated upload.
- **Warnings** are worth reviewing but don't block upload.
- **Notes** are informational (e.g. restricted items that won't be published).

Try it on the samples:

```
python3 validate.py samples/good/batch.csv
python3 validate.py samples/bad/batch.csv
```

## Working in Excel

- Save with **File > Save As > CSV UTF-8 (Comma delimited)**. Plain "CSV" can
  corrupt accented characters; the validator will flag that.
- Format the date columns as **Text** before typing, or Excel will turn
  `1952-04` into a date and change it.
- Use ` | ` (space, pipe, space) between repeated values in one cell.

## Decisions for metadata staff to confirm

These defaults are drafts. Changing one means updating both `SPEC.md` and the
`COLUMNS` / `CONTROLLED` tables at the top of `validate.py`.

1. Column names and which columns are required.
2. The ` | ` separator and the `Name [role]` convention.
3. `access_status` (`public`/`restricted`) as the publication gate, alongside the
   rights statement URI.
4. Identifier pattern and the file naming rules.
5. Whether a missing `aspace_ref` should be an error rather than a warning.
6. Preferred vocabularies for genre and subjects (AAT, LCGFT, LCSH, FAST).
