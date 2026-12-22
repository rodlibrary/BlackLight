# Text datasets ("collections as data")

`python -m corpus` turns a Preservica collection into a dataset for text mining: every public
item's OCR text as a plain `.txt` file, a `metadata.csv` that pairs each text with its
description, a datasheet (`README.txt`) and citation metadata, zipped and, optionally, sent to
Zenodo for a DOI. Collection pages on Digital Collections then offer the download.

## What a dataset contains

```
the-students-offering/
  README.txt      datasheet: scope, how the text was made, OCR quality, rights, how to cite
  CITATION.cff    citation metadata (read by GitHub, Zotero and Zenodo)
  metadata.csv    one row per text; the filename column matches a file in texts/ exactly
  texts/          preservica-<ref>.txt, plain UTF-8, pages in order
  ocr/            the original ALTO or hOCR files, with word positions (used for IIIF text search)
  SHA256SUMS      checksums: sha256sum -c SHA256SUMS
```

`metadata.csv` columns: `filename, id, preservica_ref, title, date, date_start, date_end,
creator, identifier, series, subject, place, language, type, genre, rights_statement,
rights_statement_uri, text_source, pages, words, ocr_confidence, url`. The id is the record's id
on Digital Collections, so `url` opens its page.

## Rules it follows

- **Public material only.** The top folder must be public. Folders and items without a public
  security tag are skipped with everything inside them, as are items whose MODS restricts
  access (the catalog's rule). Nothing about skipped material goes into the dataset.
- **Open rights by default.** Only items whose rights statement allows open reuse
  (RightsStatements.org NoC-US or NKC, CC0, the Public Domain Mark, CC BY, CC BY-SA) are
  included. The rest are held back and counted. After someone has reviewed them, `--all-rights`
  includes every statement.
- **OCR in any of three forms.** It reads `.txt`, ALTO XML and hOCR from every representation
  (Access first), and prefers ALTO, then hOCR, then `.txt`, because ALTO and hOCR record word
  confidence. If the `.txt` files were corrected by hand, use `--prefer txt,alto,hocr` and say
  so with `--text-method`.
- **Honest quality notes.** The datasheet reports how each text was made and, where the OCR
  records it, the mean word confidence per text (also a column in `metadata.csv`), with a
  warning that confidence is the engine's estimate, not a measured error rate.
- **Nothing published automatically.** The Zenodo step creates a draft with a reserved DOI. A
  person checks it on Zenodo and presses Publish.

## Running it

Use the catalog's read-only Preservica service account. Credentials come from the
environment, never from a file:

```shell
pip install -r corpus/requirements.txt
export PRESERVICA_SERVER=uni.preservica.com PRESERVICA_TENANT=... \
       PRESERVICA_USERNAME=... PRESERVICA_PASSWORD=...
```

### Pilot: The Students' Offering

1. **See what OCR the collection has** (looks at 20 items, changes nothing):

   ```shell
   python -m corpus inspect 96d01708-c941-4c82-a18c-dd2ae44a0e98
   ```

   It lists each item's OCR files (`.txt`, `.xml`, `.hocr`) and every file type it saw. If no
   item has OCR files, the text is probably inside PDFs or doesn't exist yet: tell the project
   team before going further.

2. **Build a trial of 10 items, then the whole collection:**

   ```shell
   python -m corpus build 96d01708-c941-4c82-a18c-dd2ae44a0e98 --out datasets/ \
       --site-url https://<digital-collections-address> --limit 10
   python -m corpus build 96d01708-c941-4c82-a18c-dd2ae44a0e98 --out datasets/ \
       --site-url https://<digital-collections-address> --version 1.0
   ```

   Read the summary it prints (texts, items without text, items held back for rights, file
   types), open `README.txt` and a few texts, and edit the datasheet's "How the text was made"
   if you know more (for example, the OCR software, or that some issues were corrected).

3. **Zenodo draft** (try `--sandbox` first with a sandbox.zenodo.org token):

   ```shell
   export ZENODO_TOKEN=...          # personal access token with deposit:write
   python -m corpus zenodo datasets/the-students-offering --version 1.0 \
       --title "The Students' Offering: full text and metadata" \
       --collection-url https://<digital-collections-address>/catalog/preservica-96d01708-c941-4c82-a18c-dd2ae44a0e98
   ```

   This reserves a DOI, writes it into `README.txt` and `CITATION.cff`, zips the dataset and
   uploads it. On live Zenodo it also files the draft with the
   [Rod Library community](https://zenodo.org/communities/rod-library) (`--community ''` to
   leave it out; the sandbox has no such community). Review the draft on Zenodo (title,
   description, creators, license, keywords, community) and press Publish. A community curator
   may need to accept the record before it is listed in the community.

4. **Offer it on the collection page:** upload the zip to the access bucket (e.g.
   `datasets/the-students-offering-v1.0.zip` behind CloudFront), then add it to `config.yaml`
   and run the next harvest:

   ```yaml
   preservica:
     datasets:
       - folder: 96d01708-c941-4c82-a18c-dd2ae44a0e98
         label: "Full text and metadata (ZIP, 12 MB)"
         url: "https://<access-copies-address>/datasets/the-students-offering-v1.0.zip"
         doi: "10.5281/zenodo.NNNNNNN"
   ```

## Updating a dataset

Build again with a new `--version` (1.1 for added items or fixes, 2.0 if the files change
shape), then use Zenodo's "New version" on the published record so the DOIs stay linked, and
update `datasets` in `config.yaml`.
