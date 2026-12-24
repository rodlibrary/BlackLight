# Changelog

Notable changes to this repository, newest first. The project has no version
numbers yet, so entries are grouped by the date their pull requests were merged.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

Add an entry under **Unreleased** with each pull request that changes what the
sites do, how they are set up, or what they depend on.

## Unreleased

### Added

- Janeway journal articles in Digital Collections search (digital humanities roadmap, step 1a).
  `python -m ingest janeway` harvests published articles from Janeway's OAI-PMH endpoint as
  JATS. Each journal becomes a top-level collection (`janeway-<code>`) and each article an item
  in it (`janeway-<code>-<id>`), with authors, abstract, keywords, licence, DOI and a citation
  note. Every run is a full run; its sweep removes only `janeway` records. Settings are in a
  new `janeway` section of `config.yaml`.
- Article and journal pages hand readers off to the journal site ("Read the article", "Go to
  the journal") instead of Preservica.
- **Cited in** on item and collection pages (step 1b): the journal articles that cite a record.
  `python -m ingest.janeway.citations` reads the feed from Janeway's Collection Sources plugin
  (rodlibrary/Janeway) and writes an index; the Preservica harvest reads it from
  `citation_links_url` into `cited_in_ssim`.
- Two demo records (a demo journal and article), a "Cited in" link on a demo item, and CI
  checks for the hand-off and "Cited in".

- Prototype screenshots 13–17 for collections as data: the For Researchers
  page, the CSV download, a collection's Download as data box, and the item
  page's Use as data box (IIIF manifest, full text, record formats). The
  clickable prototype has the same changes, plus a For Researchers link in
  every header.
- Dataset drafts on live Zenodo go to the
  [Rod Library community](https://zenodo.org/communities/rod-library)
  (`python -m corpus zenodo --community` to change it or `''` for none).
- Searching inside items (IIIF Content Search) and page text, in the IIIF
  pipeline, off until `ContentSearch` is `true`. The converter matches each
  page's ALTO or hOCR to its image, scales the word boxes, and publishes per page
  a text annotation page and the original OCR file (linked from the canvas), plus
  a word index. A new search Lambda answers IIIF Content Search 2.0 and 1.0 at
  `/search/{2|1}/<uuid>?q=...` through CloudFront, with phrase matching,
  highlight boxes and the words around each match. Manifests advertise both
  versions, so Mirador and Universal Viewer show a search box.
- Record pages show the **IIIF manifest** address with a pointer to IIIF tools,
  and the For Researchers page explains searching inside items and annotating our
  images and texts in **Recogito**.
- A starter Jupyter notebook (`notebooks/starter.ipynb`, also in Google Colab)
  that loads a dataset ZIP or the site's JSON and CSV into pandas, checks OCR
  confidence, and explores the text with NLTK (counts, keywords in context, words
  over time) and spaCy (people, places, organizations). It runs as is with an
  invented sample dataset made by the real packager; CI runs it end to end. The
  For Researchers page links to it.
- Text datasets ("collections as data"): `python -m corpus` packages a Preservica
  collection's OCR text and metadata for text mining.
  - `inspect` reports what OCR a collection has; `build` writes `texts/<id>.txt`,
    a `metadata.csv` whose `filename` column matches each text exactly, a
    datasheet `README.txt` (scope, how the text was made, OCR confidence, rights,
    citation), `CITATION.cff`, the original ALTO/hOCR files and `SHA256SUMS`, and
    a zip; `zenodo` creates a Zenodo draft with a reserved DOI (never published
    automatically).
  - Reads `.txt`, ALTO and hOCR through pyPreservica; public items only; items
    without an open rights statement are held back unless `--all-rights`.
  - Collection pages show a "Download as data" link and the dataset DOI
    (`datasets` in config.yaml); the For Researchers page explains datasets.

### Fixed

- Collection pages, and other record pages without coordinates, failed to load:
  the item map asked for a view helper before it was rendered. Collection pages
  also silently missed the digital exhibits that use their items, for the same
  reason.

## 2026-12-22: Collections as data, finding aids (ArcLight) and bot traffic

### Added

- Collections as data, on the Digital Collections site:
  - **CSV downloads** of any search (`/catalog.csv?q=...`, and a "Download CSV"
    button), up to 1,000 records, one column per field, with spreadsheet formulas
    neutralised.
  - **JSON results** now carry identifiers, collection, subjects, places, years,
    coordinates, the rights statement (name and URI) and links to the IIIF
    manifest, access copy and full text; record JSON adds the source page,
    captions and hierarchy. These fields appear only in JSON and CSV.
  - **Rights statements by name** ("No Copyright - United States") on record
    pages, in a new **Reuse rights** filter, and in JSON and CSV, for
    RightsStatements.org and Creative Commons URIs.
  - **Full-text downloads**: a "Download the full text" link on records with OCR
    or a transcript (`full_text_url_ssi`, from the digital-assets ingest).
  - A **For Researchers** page (`/researchers`) on JSON, CSV, metadata downloads,
    full text, IIIF, reuse rights, the site's limits and how to cite.
  - A CI job that generates the Digital Collections app and checks all of these.
  ([#48](https://github.com/rodlibrary/BlackLight/pull/48))
- Bot-traffic protection for both apps, in `shared/` (copied in by
  `bin/install_shared_overlay`):
  - a dynamic `robots.txt` that keeps crawlers out of search URLs and points them
    at a new sitemap (`/sitemap.xml`; the finding-aids app lists collections);
  - runaway searches refused: results past page 50, more than 12 filters, or a
    facet list past page 20;
  - searches rate-limited to 60 a minute per network, with trusted networks
    exempt; record pages are never limited;
  - "per page" capped at 50, a 5-second Solr time limit, and `noindex` on search
    result pages.
  Settings are `BOT_*` environment variables. `docs/bot-traffic.md` covers these
  and the campus (Anubis or Turnstile) and AWS (CloudFront, WAF) layers.
  ([#47](https://github.com/rodlibrary/BlackLight/pull/47))
- A starter finding-aids app for Special Collections & University Archives
  (SCUA), Phase 3d of the Digital Collections plan
  ([#42](https://github.com/rodlibrary/BlackLight/pull/42)):
  - `arclight/template.rb` installs ArcLight 2.0.0.rc1 from the library's fork
    ([rodlibrary/arclight](https://github.com/rodlibrary/arclight)), pinned to
    one commit, with Blacklight 9 like the Digital Collections site and no logins.
  - `bin/setup_arclight_app` generates the app, copies the `arclight/` overlay and
    the shared Digital Collections stylesheet, and points it at the `arclight` core.
  - Solr now creates two cores, `preservica` and `arclight`. The `arclight`
    configset in `solr/arclight/conf` is a copy of the fork's.
  - `python -m ingest.archivesspace` exports published finding aids (EAD 2002)
    from the ArchivesSpace API. Credentials come from `ASPACE_*` environment
    variables. It skips unpublished or suppressed resources and those without
    an EAD ID, and lists withdrawn finding aids for removal from Solr.
  - An invented sample finding aid (`samples/ead/`), `docs/arclight.md`, and a
    CI job that generates the app, indexes the sample and loads its pages.
- SCUA's name, address, phone and email on the finding-aids site
  ([#44](https://github.com/rodlibrary/BlackLight/pull/44)).
- SCUA's reading room hours, appointment and walk-in times, and how to request
  materials (by email) in "Before you visit", plus the repository photo
  ([#45](https://github.com/rodlibrary/BlackLight/pull/45)).
- Clickable links in "Before you visit": `[link text](https://...)`, bare web
  addresses and email addresses become links, and nothing else is treated as HTML
  ([#45](https://github.com/rodlibrary/BlackLight/pull/45)).

### Fixed

- JSON results returned HTML for fields drawn with a helper (links, summaries,
  formatted text); they now return the stored values, always as lists. ([#48](https://github.com/rodlibrary/BlackLight/pull/48))
- The sample finding aid was hidden by the new `ead/` ignore rule; the rule is now
  `/ead/` ([#43](https://github.com/rodlibrary/BlackLight/pull/43)).
- Generated apps failed to build their CSS because cssbundling-rails installs Dart
  Sass 2, which can't compile Bootstrap 5. Both setup templates (Blacklight and
  ArcLight) now pin Sass 1.x ([#43](https://github.com/rodlibrary/BlackLight/pull/43)).
- The finding-aids home page failed without a repository image; SCUA's entry now
  has one ([#43](https://github.com/rodlibrary/BlackLight/pull/43)).

### Changed

- README: requirements raised to Ruby 3.3, Rails 8.1 and Node.js LTS (22 or 24);
  sections on both Solr cores, the finding-aids site and the Ruby unit tests.

## 2026-12-16: Maintenance and security

### Added

- Design note on calendar collections (`docs/calendar-collections.md`)
  ([#39](https://github.com/rodlibrary/BlackLight/pull/39)).

### Fixed

- flake8 errors that failed the Python ingest checks on Python 3.10 and 3.12
  ([#40](https://github.com/rodlibrary/BlackLight/pull/40)).

### Security

- Raised the minimum urllib3 and pytest versions past known vulnerabilities
  ([#41](https://github.com/rodlibrary/BlackLight/pull/41)).
- Dependabot updates to GitHub Actions (checkout, setup-python, setup-ruby), the
  IIIF container's Python image, and Python packages (boto3, cfn-lint,
  pyPreservica, pysolr, pytest, pyvips, PyYAML, requests)
  ([#21](https://github.com/rodlibrary/BlackLight/pull/21) to
  [#35](https://github.com/rodlibrary/BlackLight/pull/35),
  [#38](https://github.com/rodlibrary/BlackLight/pull/38)).

## 2026-12-07: Digital assets in S3

### Added

- Ingest for digitized items kept in S3 and described in MODS CSV batches
  (`python -m ingest assets`), with the metadata kit (spec, template, validator
  and samples), consolidated from UnifiedSearch
  ([#37](https://github.com/rodlibrary/BlackLight/pull/37)).

## 2026-12-01 to 2026-12-04: More sources and mobile layouts

### Added

- About page entries and prototype screens for ArchivesSpace finding aids,
  email archives, constituent correspondence (IQ / SCDIF), featured collections
  and a customizable bento search layout ([#14](https://github.com/rodlibrary/BlackLight/pull/14) to
  [#16](https://github.com/rodlibrary/BlackLight/pull/16),
  [#18](https://github.com/rodlibrary/BlackLight/pull/18),
  [#36](https://github.com/rodlibrary/BlackLight/pull/36)).
- Links to Omeka S digital exhibits on item and collection pages
  ([#19](https://github.com/rodlibrary/BlackLight/pull/19)).
- Responsive, mobile-ready layouts ([#17](https://github.com/rodlibrary/BlackLight/pull/17)).

### Security

- Dependabot configuration (weekly, grouped updates) and every GitHub Action
  pinned to a full commit SHA ([#20](https://github.com/rodlibrary/BlackLight/pull/20)).

## 2026-11-20 to 2026-11-25: First release of the discovery site

### Added

- Preservica discovery site: Python ingest (OAI-PMH, Entity API, Content API),
  the Solr configset and the Blacklight 9 overlay
  ([#1](https://github.com/rodlibrary/BlackLight/pull/1)).
- Department facet from the DCDS_local metadata fragment
  ([#2](https://github.com/rodlibrary/BlackLight/pull/2)).
- "Open in Preservica" hand-off to Universal Access
  ([#3](https://github.com/rodlibrary/BlackLight/pull/3)).
- About page, advanced search and library footer; no logins or bookmarks
  ([#4](https://github.com/rodlibrary/BlackLight/pull/4),
  [#9](https://github.com/rodlibrary/BlackLight/pull/9)).
- Map view for records with coordinates, and groundwork for georeferenced maps
  ([#5](https://github.com/rodlibrary/BlackLight/pull/5)).
- Serverless IIIF pipeline on AWS for Preservica images and IIIF manifests,
  optional and off by default ([#6](https://github.com/rodlibrary/BlackLight/pull/6),
  [#8](https://github.com/rodlibrary/BlackLight/pull/8),
  [#11](https://github.com/rodlibrary/BlackLight/pull/11)).
- Source systems listed on the About page automatically from the index
  ([#12](https://github.com/rodlibrary/BlackLight/pull/12)).
- MODS and Dublin Core metadata downloads for items and collections
  ([#13](https://github.com/rodlibrary/BlackLight/pull/13)).

### Changed

- WCAG 2.1 AA accessibility fixes, with notes in `docs/accessibility.md`
  ([#10](https://github.com/rodlibrary/BlackLight/pull/10)).
- Home page: removed the "Explore the collections" heading
  ([#7](https://github.com/rodlibrary/BlackLight/pull/7)).
