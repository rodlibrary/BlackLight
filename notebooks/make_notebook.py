"""Writes notebooks/starter.ipynb. Edit this file, run it from the repository root, and commit both."""
# flake8: noqa  (markdown prose in long strings)
import nbformat as nbf

md = nbf.v4.new_markdown_cell
code = nbf.v4.new_code_cell
cells = []

cells.append(md("""# Getting started with Rod Library Digital Collections as data

This notebook shows how to load Rod Library's Digital Collections into Python for text analysis. It covers two routes:

1. **A dataset download** (a ZIP from a collection page or Zenodo): a whole collection's full text and metadata. Best for text mining.
2. **The website's JSON and CSV**: any search on the site, as data. Best for metadata: who, what, when, where.

Then it explores the texts with **pandas**, **NLTK** and **spaCy**: word counts, keywords in context, words over time and named entities.

**Before you start**
- Python 3.10 or later. Install the libraries with the next cell (or `pip install -r notebooks/requirements.txt`).
- The notebook runs as is with `sample-dataset.zip`, a small **invented** dataset in the same format as the real ones. Change `DATASET` below to a real dataset to analyze a collection.
- Read the dataset's `README.txt`: it says how the text was made and how accurate it is likely to be. Most texts are uncorrected OCR, so expect misspellings and broken words, and treat counts as approximate.
- See **For Researchers** on the Digital Collections site for limits, rights and how to cite."""))

cells.append(code("""# Install what this notebook uses. Skip this if you've already installed them.
# The spaCy English model is about 12 MB; the spaCy section is skipped if it isn't installed.
# %pip install pandas requests nltk matplotlib spacy
# !python -m spacy download en_core_web_sm"""))

cells.append(md("""## Settings

- `DATASET`: a dataset ZIP: a file path, or the download address from a collection page or Zenodo.
- `SITE`: the Digital Collections address, for the JSON and CSV section. Leave it empty to skip that section.
- `CONTACT`: your email address. Scripts that call the site should say who they are (the `User-Agent` header) so the library can reach you."""))

cells.append(code("""DATASET = "sample-dataset.zip"     # or "https://zenodo.org/records/NNNNNNN/files/...zip"
SITE = ""                          # e.g. "https://<digital-collections-address>"
CONTACT = "you@example.edu"

MIN_CONFIDENCE = 0.80   # leave out texts whose OCR confidence is below this (see the datasheet)"""))

cells.append(md("""## 1. Load a dataset

A dataset ZIP holds one folder with:
- `README.txt`: the datasheet. **Read it.**
- `metadata.csv`: one row per text. The `filename` column names the text file exactly.
- `texts/`: one plain-text file per item.
- `ocr/`: the original OCR files with word positions, where they exist.

The next cell opens the ZIP (downloading it first if `DATASET` is a web address) and prints the datasheet."""))

cells.append(code('''import io
import zipfile
from pathlib import Path

import pandas as pd
import requests

HEADERS = {"User-Agent": f"digital-collections-notebook ({CONTACT})"}


SAMPLE_URL = "https://raw.githubusercontent.com/rodlibrary/BlackLight/main/notebooks/sample-dataset.zip"


def open_dataset(location):
    """A zipfile.ZipFile from a local path or a web address."""
    if location == "sample-dataset.zip" and not Path(location).exists():
        location = SAMPLE_URL                         # e.g. in Google Colab, where only the notebook is copied
    if str(location).startswith(("http://", "https://")):
        response = requests.get(location, headers=HEADERS, timeout=300)
        response.raise_for_status()
        return zipfile.ZipFile(io.BytesIO(response.content))
    return zipfile.ZipFile(location)


archive = open_dataset(DATASET)
top = archive.namelist()[0].split("/")[0]           # the folder inside the ZIP
print(archive.read(f"{top}/README.txt").decode("utf-8"))'''))

cells.append(md("""### Texts and metadata in one table

Read `metadata.csv`, then each row's text file into a `text` column. Several values in one cell (creators, subjects) are separated by ` | `; `split_values` turns them into lists."""))

cells.append(code('''meta = pd.read_csv(archive.open(f"{top}/metadata.csv"), dtype=str).fillna("")
meta["text"] = [archive.read(f"{top}/{name}").decode("utf-8") for name in meta["filename"]]

# Numbers and lists where they help.
meta["words"] = pd.to_numeric(meta["words"], errors="coerce")
meta["ocr_confidence"] = pd.to_numeric(meta["ocr_confidence"], errors="coerce")
meta["year"] = pd.to_numeric(meta["date_start"].str[:4], errors="coerce")


def split_values(cell):
    return [v for v in cell.split(" | ") if v]


meta["subjects"] = meta["subject"].map(split_values)

print(f"{len(meta)} texts, {int(meta['words'].sum()):,} words")
meta[["id", "title", "year", "words", "ocr_confidence", "rights_statement"]].head(10)'''))

cells.append(md("""### Check OCR quality first

`ocr_confidence` is the OCR engine's own average confidence for each text, from 0 to 1 (empty when the OCR didn't record it). It isn't a measured error rate, but texts below about 0.80 usually have many wrong words. Look at the spread, then decide whether to leave weak texts out."""))

cells.append(code('''print(meta["ocr_confidence"].describe())
weak = meta[meta["ocr_confidence"] < MIN_CONFIDENCE]
print(f"\\n{len(weak)} texts below {MIN_CONFIDENCE}:", ", ".join(weak["title"]))

texts = meta[(meta["ocr_confidence"].isna()) | (meta["ocr_confidence"] >= MIN_CONFIDENCE)].copy()
print(f"Analyzing {len(texts)} of {len(meta)} texts.")'''))

cells.append(md("""## 2. Words with NLTK

Tokenize (split into words), drop common words ("the", "and") and count. NLTK needs two small downloads the first time; if they fail (no internet), a simple regular-expression tokenizer and a short stop-word list are used instead."""))

cells.append(code('''import re
from collections import Counter

import nltk

try:
    nltk.download("punkt_tab", quiet=True)
    nltk.download("stopwords", quiet=True)
    from nltk.corpus import stopwords
    from nltk.tokenize import word_tokenize
    STOP = set(stopwords.words("english"))
    word_tokenize("test")
except Exception:  # offline or blocked: fall back to something simple
    print("NLTK's data isn't available; using a simple tokenizer and stop-word list instead.")
    STOP = set("a an and are as at be by for from had has have he her his in is it its of on or she that the "
               "their they this to was were which will with".split())

    def word_tokenize(text):
        return re.findall(r"[A-Za-z']+", text)


def words(text):
    """Lower-case alphabetic words, without stop words or one-letter fragments (common in OCR)."""
    return [w.lower() for w in word_tokenize(text) if w.isalpha() and len(w) > 1 and w.lower() not in STOP]


texts["tokens"] = texts["text"].map(words)
counts = Counter(w for tokens in texts["tokens"] for w in tokens)
pd.DataFrame(counts.most_common(20), columns=["word", "count"])'''))

cells.append(md("""### Keywords in context

A concordance shows every use of a word with the words around it, so you can read how it was used rather than just count it."""))

cells.append(code('''corpus = nltk.Text([w for tokens in texts["text"].map(word_tokenize) for w in tokens])
corpus.concordance("library", width=90, lines=10)'''))

cells.append(md("""### A word over time

How often a word appears per 1,000 words in each year. Normalizing by length matters: later years may simply have more pages."""))

cells.append(code('''import matplotlib.pyplot as plt


def per_thousand(term, frame):
    by_year = frame.groupby("year")["tokens"].sum()
    return by_year.map(lambda tokens: 1000 * tokens.count(term) / max(len(tokens), 1))


for term in ["library", "orchestra", "football"]:
    per_thousand(term, texts).plot(marker="o", label=term)
plt.ylabel("uses per 1,000 words")
plt.title("Words over time")
plt.legend()
plt.show()'''))

cells.append(md("""## 3. People and places with spaCy

spaCy's named-entity recognizer finds names of people (`PERSON`), places (`GPE`, `LOC`), organizations (`ORG`) and dates. It was trained on modern, clean text, so expect misses and mistakes on historical OCR: check its results against the page images (the `url` column opens each record) before relying on them."""))

cells.append(code('''try:
    import spacy
    nlp = spacy.load("en_core_web_sm")
except (ImportError, OSError):
    nlp = None
    print("spaCy or its English model isn't installed; skipping. Install with:\\n"
          "  pip install spacy && python -m spacy download en_core_web_sm")

if nlp:
    rows = []
    for doc_id, doc in zip(texts["id"], nlp.pipe(texts["text"])):
        rows += [{"id": doc_id, "entity": ent.text, "type": ent.label_} for ent in doc.ents]
    entities = pd.DataFrame(rows)
    display(entities[entities["type"].isin(["PERSON", "GPE", "LOC", "ORG"])]
            .value_counts(["type", "entity"]).head(20).rename("mentions").reset_index())'''))

cells.append(md("""## 4. The website as data (JSON and CSV)

Every search on Digital Collections is also available as **JSON** (add `.json`) and **CSV** (add `.csv`), with identifiers, dates, subjects, places, rights statements and links to images and full text. This section runs only when `SITE` is set.

Be polite: the site allows a limited number of searches a minute per network, so the helper waits a second between pages and, if it's told to slow down (HTTP 429), waits and tries again."""))

cells.append(code('''import time


def search_json(query, max_pages=5, per_page=50, **filters):
    """Records matching a search, as a DataFrame (one column per field). filters: f_<field>=value."""
    params = {"q": query, "per_page": per_page, "format": "json"}
    for key, value in filters.items():
        params[f"f[{key.removeprefix('f_')}][]"] = value
    url, records = f"{SITE}/catalog", []
    for page in range(1, max_pages + 1):
        params["page"] = page
        response = requests.get(url, params=params, headers=HEADERS, timeout=60)
        if response.status_code == 429:                # too many searches: wait, then retry once
            time.sleep(int(response.headers.get("Retry-After", 60)))
            response = requests.get(url, params=params, headers=HEADERS, timeout=60)
        response.raise_for_status()
        body = response.json()
        for item in body["data"]:
            row = {"id": item["id"], "url": item["links"]["self"]}
            for name, field in item["attributes"].items():
                value = field if isinstance(field, str) else field["attributes"]["value"]
                row[name] = " | ".join(map(str, value)) if isinstance(value, list) else value
            records.append(row)
        if not body["links"].get("next"):
            break
        time.sleep(1)
    return pd.DataFrame(records)


if SITE:
    flood = search_json("flood")
    display(flood.head())
    # The same search as a spreadsheet, in one request (up to the site's CSV limit):
    flood_csv = pd.read_csv(f"{SITE}/catalog.csv?q=flood", storage_options=HEADERS)
    display(flood_csv[["title", "date", "rights_statement", "url"]].head())
else:
    print("Set SITE to try the JSON and CSV section.")'''))

cells.append(md("""## Citing and reuse

- **Cite the dataset** with its DOI (in `README.txt` and `CITATION.cff`), including the version you used.
- **Cite items** you quote with their record link (the `url` column).
- **Reuse:** each item's rights statement is in `metadata.csv` (`rights_statement`, `rights_statement_uri`). The metadata is dedicated to the public domain (CC0).
- Please tell the library about work that uses the collections: library@uni.edu.

This notebook is CC0: copy it, change it and share it."""))

for number, cell in enumerate(cells):      # fixed ids, so regenerating doesn't change the file
    cell["id"] = f"cell-{number:02d}"

nb = nbf.v4.new_notebook(cells=cells, metadata={
    "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
    "language_info": {"name": "python"}})
nbf.write(nb, "notebooks/starter.ipynb")
print("written")
