# Starter notebook

[`starter.ipynb`](starter.ipynb) shows researchers how to load Rod Library's Digital
Collections into Python and start analyzing them:

1. **A dataset download** (a ZIP from a collection page or Zenodo, made with
   `python -m corpus`): read the datasheet, join `metadata.csv` to the texts, check OCR
   confidence and leave weak texts out.
2. **NLTK:** word counts, keywords in context, and a word's use over time per 1,000 words.
3. **spaCy:** people, places and organizations, with a warning about historical OCR.
4. **The website as data:** any search as JSON (paged politely, handling HTTP 429) or as CSV.

It runs as is with [`sample-dataset.zip`](sample-dataset.zip), a small **invented** dataset in
the real format, so nobody needs a download or an internet connection to try it.

## Open it

- **Google Colab (nothing to install):**
  [Open in Colab](https://colab.research.google.com/github/rodlibrary/BlackLight/blob/main/notebooks/starter.ipynb).
  The notebook fetches the sample dataset from GitHub.
- **On your computer:**

  ```shell
  pip install -r notebooks/requirements.txt
  python -m spacy download en_core_web_sm
  jupyter lab notebooks/starter.ipynb
  ```

Then set `DATASET` to a real dataset (a file or its download address), `SITE` to the Digital
Collections address, and `CONTACT` to your email address.

## Maintaining it

The notebook is generated, so edits stay reviewable as Python:

- `make_notebook.py` writes `starter.ipynb`. Edit it, run `python notebooks/make_notebook.py`
  from the repository root, and commit both files.
- `make_sample_dataset.py` rebuilds `sample-dataset.zip` with the real packager
  (`python -m corpus`), from invented texts.
- CI runs the whole notebook against the sample, with spaCy and NLTK's data installed
  (`.github/workflows/python-app.yml`, job `notebook`).
