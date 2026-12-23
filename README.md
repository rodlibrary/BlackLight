# BlackLight

A public search and browse site for the collections in Preservica (and additional platforms down the road), built with:

- **Python ingest** (`ingest/`): harvests Preservica and writes public records to Solr
  - OAI-PMH for descriptive metadata (MODS where embedded, Dublin Core for everything else)
  - the Entity API for the folder hierarchy: breadcrumbs, collection pages, "search within"
  - the Content API for thumbnails, cached as static files
- **Apache Solr** (`solr/conf`): the index, with a configset based on Blacklight's
- **Blacklight 9 on Rails** (`blacklight/`): the discovery interface
- **ArcLight 2 on Rails** (`arclight/`): a separate finding-aids site for Special
  Collections & University Archives (SCUA), fed by a published-EAD export from
  ArchivesSpace (`ingest/archivesspace/`), on the same Solr server in its own core

See [CHANGELOG.md](CHANGELOG.md) for what changed and when.

It grew out of the Preservica adapter in
[UnifiedSearch](https://github.com/rodlibrary/UnifiedSearch) and keeps its
safety rules (public records only, guarded deletes, no secrets in files,
sanitized HTML).

## What the site offers

- Keyword, title, creator, subject and full-text search with facets for kind
  (item or collection), collection, type, creator, subject, place, genre, year and language
- Home page listing the top-level collections; an **About** page (/about), linked from the header
- On every record, breadcrumbs through the Preservica folders it sits in
- On a collection (folder) page: its subcollections, "Browse all N items",
  and a search box limited to that collection
- Thumbnails in results. Item and collection pages hand visitors off to
  Preservica Universal Access with an "Open in Preservica" button (the
  library's chosen access model), or show an image, audio, video, PDF or IIIF
  preview instead if access copies or manifests are published elsewhere (IIIF is
  optional and off by default; see below)
- **Map** (/map), linked beside the search results: records with coordinates as
  pins, with "Search this area"; a "Location: On the map" facet; a small map on
  each record page with a location; and, once IIIF is turned on, georeferenced
  scanned maps overlaid on a modern basemap with Allmaps (transparency slider,
  link to the Allmaps Viewer)
- **Download metadata** buttons on item and collection pages, in MODS and Dublin Core
  (`mods_download`, `dc_download` in `config.yaml`): the public record as an XML file at
  `/catalog/<id>.mods` or `/catalog/<id>.dc`, and a page of search results as one
  `<modsCollection>` at `/catalog.mods?q=...`. Records without MODS get the Dublin Core button only
- **Journal articles** from Rod Library's Janeway journals (optional, `python -m ingest janeway`):
  each journal is a collection, each article an item with a "Read the article" button, and
  item pages list the articles that cite them under **Cited in**
- Advanced search (/advanced), linked beside the search bar: one box per search field, plus checkbox limits. Citations and autocomplete from Blacklight. There are no logins, bookmarks or search history: the site has no user accounts.

## Repository layout

```
ingest/                     Python ingest package (python -m ingest)
  core.py                   the Record and its Solr fields
  cli.py                    check / run commands, checkpoints, sweep
  solr.py                   batched writes and stale-record sweep
  preservica/
    client.py               token login, OAI-PMH, Entity API, Content API
    oai.py                  ListRecords paging, Identify, ListMetadataFormats
    metadata.py             MODS and Dublin Core mapping
    hierarchy.py            folder tree from the Entity API
    thumbnails.py           thumbnail cache
    harvest.py              public checks and Record building
  s3assets.py               digital assets in S3, from MODS CSV batches
  omeka/exhibits.py         links to Omeka S digital exhibits
  janeway/harvest.py        Janeway journal articles over OAI-PMH (JATS)
  janeway/citations.py      "Cited in" index from Janeway's Collection Sources feed
  archivesspace/            published EAD export for the finding-aids app (python -m ingest.archivesspace)
metadata-kit/               MODS CSV spec, template, validator and sample batches
config.example.yaml         settings (copy to config.yaml)
solr/conf/                  Solr configset for the 'preservica' core
solr/arclight/conf/         Solr configset for the 'arclight' core (copied from the ArcLight fork)
docker-compose.yml          Solr for development
blacklight/                 files copied into the generated Rails app
  template.rb               Rails template (pins Blacklight 9)
  app/controllers/catalog_controller.rb
  app/components/           breadcrumbs, collection contents, media preview
  app/helpers/application_helper.rb
  app/views/                home page, About page and its header link
  config/locales/           site name and wording
bin/setup_blacklight_app    generates the app and copies the overlay
arclight/                   files copied into the finding-aids (ArcLight) app
  template.rb               Rails template (ArcLight 2 from github.com/rodlibrary/arclight, Blacklight 9)
  config/repositories.yml   SCUA's name, address, contact, reading room hours and requests
  app/                      clickable links in "Before you visit" (LinkedText, FindingAidsHelper)
  public/                   repository photo
bin/setup_arclight_app      generates the finding-aids app and copies its overlay
shared/                     code both apps get: bot protection, robots.txt, sitemaps
bin/install_shared_overlay  copies shared/ into an app (called by both setup scripts)
docs/bot-traffic.md         limiting bot traffic: in the apps, on the campus VMs and on AWS
samples/ead/                an invented finding aid for testing the ArcLight app
docs/arclight.md            finding aids: setup, ArchivesSpace export, indexing, upgrades
samples/demo-docs.json      nine invented records for trying the interface (one a Janeway article)
docs/solr-fields.md         field profile
docs/accessibility.md       WCAG 2.1 AA checks, fixes and what still needs testing
tests/                      pytest suite (no network or Solr needed)
test/                       Ruby unit tests for the Blacklight and ArcLight overlays
CHANGELOG.md                what changed and when
iiif/                       serverless IIIF pipeline on AWS (see iiif/README.md)
```

## Requirements

- Python 3.10 or later
- Ruby 3.3 or later and Rails 8.1 (Blacklight 9 needs Ruby 3.2+ and Rails 7.2+;
  the ArcLight app needs Ruby 3.3+ and Rails 8.1+, so use those for both)
- Docker (for Solr), or Java 17+ to run Solr with `solr_wrapper`
- Node.js LTS (22 or 24) and Yarn, Git. Both setup scripts pin Dart Sass 1.x, because
  Bootstrap 5 doesn't compile with Sass 2

## Quick start

### 1. Solr

```shell
docker compose up -d solr          # http://localhost:8983/solr/#/preservica (and #/arclight)
```

This creates two cores on first start: `preservica` (this site, from `solr/conf`) and
`arclight` (finding aids, from `solr/arclight/conf`). Existing cores and their data are kept.

### 2. Blacklight

```shell
bin/setup_blacklight_app           # creates ./preservica_app and copies blacklight/ into it
cd preservica_app && bin/rails server   # http://localhost:3000
```

Rerun `bin/setup_blacklight_app` after changing anything in `blacklight/`.
Without Docker, run `bundle exec solr_wrapper` inside `preservica_app`
instead; the script points it at `solr/conf`.

To look at the interface before connecting Preservica, load the demo records,
and remove them before the first real harvest:

```shell
curl 'http://localhost:8983/solr/preservica/update?commit=true' \
  -H 'Content-Type: application/json' --data-binary @samples/demo-docs.json
# later:
curl 'http://localhost:8983/solr/preservica/update?commit=true' \
  -H 'Content-Type: text/xml' --data-binary '<delete><query>ingest_run_ssi:demo</query></delete>'
```

### 3. Ingest

```shell
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
cp config.example.yaml config.yaml

# A read-only service account whose role sees only the security tags you publish.
export PRESERVICA_BASE_URL=https://<server>.preservica.com
export PRESERVICA_OAI_URL=<your OAI-PMH endpoint>
export PRESERVICA_USERNAME=...
export PRESERVICA_PASSWORD=...
export PRESERVICA_TENANT=...        # if your login needs it

python -m ingest check                                # login, Identify, formats on a sample asset
python -m ingest run --dry-run -v --backup-dir data   # harvest and map; review data/*.json
python -m ingest run                                  # full harvest
python -m ingest run --incremental                    # only changes since the last successful run
python -m ingest assets --dry-run                     # S3 digital assets: validate and map the MODS CSV batches
python -m ingest assets                               # index them (source_ssi: digital_assets)
python -m ingest janeway --dry-run --backup-dir data  # Janeway journals: harvest and map the articles
python -m ingest janeway                              # index them (source_ssi: janeway)
```

A sensible schedule: `--incremental` nightly (or hourly) and a full run weekly.

| Option | Effect |
| --- | --- |
| `--incremental` | harvest only changes since the last successful run (`state_dir` holds the checkpoint) |
| `--dry-run` | harvest and map; don't write to Solr, download thumbnails or move the checkpoint |
| `--backup-dir DIR` | also save the Solr documents as JSON |
| `--no-sweep` | don't remove records missing from a full harvest |
| `--allow-large-delete` | let the sweep remove more than `max_delete_fraction` of the index |
| `--refresh-thumbnails` | download every thumbnail again |

#### Digital assets in S3

Digitized items with analog originals are kept in S3 rather than Preservica and described
in MODS CSV batches. `metadata-kit/` holds the specification (`SPEC.md`), a blank template,
the validator and sample batches:

```shell
python metadata-kit/validate.py my-batch/batch.csv          # check a batch and its files before upload
```

List the batches under `digital_assets.batches` in `config.yaml` and set `MEDIA_BASE_URL` to the
public address of the access copies (CloudFront). `python -m ingest assets` validates each batch
first and indexes nothing from a batch with errors; rows whose `access_status` isn't `public`
are skipped, OCR and transcript text become searchable, and VTT files are offered as captions.
Each run is a full run of the digital assets, and its sweep removes only `digital_assets` records.

#### Janeway journals

Rod Library's journals are published in Janeway ([rodlibrary/Janeway](https://github.com/rodlibrary/Janeway)).
Set `janeway.oai_url` in `config.yaml` to its OAI-PMH address (`https://<janeway address>/api/oai/`)
and run `python -m ingest janeway`. It harvests published articles as JATS, which carries the
article address, authors, abstract, keywords, licence and DOI. Each journal becomes a top-level
collection (`janeway-<code>`) and each article an item in it (`janeway-<code>-<id>`). Record pages
hand readers off to the article with "Read the article". Janeway doesn't report deletions, so
every run is a full run, and its sweep removes only `janeway` records.

Janeway's Collection Sources plugin lets editors list the Digital Collections items an article
cites, and publishes them as a feed. Turn that into "Cited in" links on item and collection
pages before the Preservica harvest:

```shell
python -m ingest.janeway.citations https://<janeway address>/plugins/collection-sources/feed.json --out citations.json
```

and set `preservica.citation_links_url` to the file (or a URL where it's published). Items are
matched by the Preservica reference in their Digital Collections or IIIF manifest address.

### 4. Finding aids (optional)

See [Finding aids (ArcLight)](#finding-aids-arclight) below.

### 5. Tests

```shell
pip install -r requirements-dev.txt
python -m pytest                                    # ingest, including the ArchivesSpace export
ruby test/blacklight/indexed_sources_test.rb         # Ruby unit tests run outside Rails
ruby test/blacklight/metadata_export_test.rb
ruby test/blacklight/exhibit_link_test.rb
ruby test/arclight/linked_text_test.rb
ruby test/shared/bot_protection_rules_test.rb
```

GitHub Actions also starts Solr with both cores and queries the demo records, and generates the
finding-aids app from its template, indexes `samples/ead/demo-flood-papers.xml` and loads its
pages.

## Configuration highlights

All settings are in `config.example.yaml`, with comments. The ones to decide first:

- **`metadata_prefix`**: `[MODS, oai_dc]` indexes MODS where an asset has it and
  Dublin Core otherwise. Use `python -m ingest check` to see what your assets carry.
- **`mods_download`, `dc_download`**: store each public record's MODS and Dublin Core for the
  download buttons. Dublin Core for a MODS record, and both formats for folders that only
  appear above harvested items, cost one OAI-PMH `GetRecord` each. Elements outside each
  format's namespace are always dropped; list any others to keep out of the files (staff
  notes, say) in `mods_download_strip` and `dc_download_strip`. Takes effect at the next full harvest.
- **`public_security_tags`**: the tags you publish (default `open`).
- **`resolve_hierarchy`**: costs one Entity API request per asset, plus one per
  folder, on each run that sees the asset. Turn it off for a quick first look.
- **`skip_top_levels`**: hide administrative folders at the top of the tree,
  so the first level users see is your real collections.
- **`thumbnails`**: download thumbnails into `thumbnail_dir`, which the Rails
  app serves at `/thumbnails` (set `THUMBNAIL_BASE_URL` if a CDN serves them).
- **Link templates**: set `landing_url_template` (and `folder_landing_url_template`)
  to your Universal Access URL pattern so item pages hand visitors off to
  Preservica. If you also publish access
  copies, set `media_url_template` so record pages preview them. IIIF manifests
  are a separate, optional step: see "IIIF images and manifests (optional)" below.

## How the ingest stays safe

- **Public records only.** A record is removed from the index (not added) if the
  service account can't see it, if its security tag (in the OAI record or from
  the Entity API) isn't in `public_security_tags`, or if its MODS
  `accessCondition type="restriction on access"` says restricted, closed or
  embargoed. `to_solr()` refuses anything not marked public, and only
  `http(s)` URLs are stored.
- **Hidden folders stay hidden.** A folder that isn't public, and everything
  above it, is left out of breadcrumbs and never becomes a collection record.
  If a folder is closed later, its own record goes at the next run that sees
  the change; the breadcrumbs of the items inside it are rebuilt by the next
  full run, so schedule one regularly.
- **Deleted and withdrawn items disappear.** Incremental runs apply the
  deletions Preservica reports. A full run also removes records it didn't see,
  but stops rather than delete more than 20% of the index (configurable), and a
  failed harvest never sweeps or moves the checkpoint. Thumbnails of removed
  records are deleted too.
- **Secrets stay out of files.** `config.yaml` refers to `${ENV_VARS}` and is in `.gitignore`.
- **Harvested HTML is sanitized.** Descriptions and notes render through an
  allowlist; nothing from Preservica is marked `html_safe`.

## Maps

- **Coordinates** come from MODS `subject/cartographics/coordinates`, Dublin Core
  `coverage` values that are points, or a DCDS_local element mapped to
  `coordinates` in `local_metadata`. Accepted forms: `42.51, -92.46`,
  `42.51N 92.46W`, `POINT(-92.46 42.51)`, and decimal bounding boxes (centre point).
- **Georeferenced maps** need IIIF, so they arrive with it: with `iiif_enabled: true`,
  set `georeference_url_template` (the item's IIIF Georeference Annotation, for
  example from Allmaps). Record pages then overlay the scanned map. Points on the
  Map page don't need IIIF.
- **Outside services** the browser loads: Leaflet and the Allmaps plugin from
  cdn.jsdelivr.net, and map tiles from tile.openstreetmap.org. OpenStreetMap's
  tile servers are for light use; for production set `MAP_TILE_URL` (and
  `MAP_TILE_ATTRIBUTION`) to a tile provider the university uses. Allow these
  hosts if the site sets a Content Security Policy.

## Adding a source system

Each record's `source_ssi` field names the system it came from (`source` in `config.yaml`,
`preservica` today), and each source's full harvest only removes its own records. The About
page's Technology section lists a system automatically once its records are in the index:
`IndexedSources` reads the `source_ssi` facet (cached for an hour) and shows the wording under
`preservica.about.systems` in `config/locales/preservica.en.yml`. ArchivesSpace (`archivesspace`), MuseumPlus (`museumplus`),
UNI ScholarWorks (`scholarworks`), Janeway (`janeway`), Archive-It (`archiveit`), Omeka S (`omekas`),
IQViewer (`iqviewer`) and the S3 digital assets (`digital_assets`) already have wording there. A new source needs a key there with the same name as its `source` value, or it
is left off the page. Set `DC_SOURCES=preservica,museumplus` to override the list, for example
on staging.

## IIIF images and manifests (optional)

IIIF is **off by default**. Until it's turned on, every item keeps the "Open in Preservica"
hand-off and nothing depends on AWS. Turn it on once the AWS pipeline is running:

1. Deploy [`iiif/`](iiif/README.md).
2. In `config.yaml`, set `iiif_enabled: true` and fill in the manifest URLs, then run a full
   harvest.
3. For the Blacklight app, set `IIIF_ENABLED=true` (this shows IIIF on the About page) and
   `IIIF_VIEWER_URL` (e.g. `https://uv-v4.netlify.app/#?manifest=`) to embed a viewer.

Turning it off again is the reverse: `iiif_enabled: false` and a full harvest.

Preservica Enterprise doesn't publish IIIF, so [`iiif/`](iiif/README.md) adds it on AWS.
Preservica webhooks and a nightly check queue public image assets. A converter
(pyPreservica and libvips) makes tiled TIFFs for serverless-iiif and writes IIIF
Presentation 3 manifests, and CloudFront serves both. Set `iiif_manifest_url_template`
and `iiif_manifest_index_url` from its outputs. Items in the index then get a viewer (and
the map overlay); everything else keeps the Open in Preservica hand-off.

## Finding aids (ArcLight)

SCUA's finding aids from ArchivesSpace get their own small ArcLight app beside this
site, on the same Solr server in an `arclight` core (Phase 3d of the Digital Collections
plan). ArcLight comes from the library's fork,
[rodlibrary/arclight](https://github.com/rodlibrary/arclight), pinned to one commit
(2.0.0.rc1) in `arclight/template.rb`. The fork is kept as an unchanged copy of upstream;
local changes live in `arclight/` here. ArcLight 2 uses Blacklight 9, like this site.
Full guide: [docs/arclight.md](docs/arclight.md).

```shell
bin/setup_arclight_app                               # creates arclight_app/ and copies arclight/ into it

# Export published finding aids. Credentials come from the environment, never a file.
export ASPACE_API_URL=https://<archivesspace-host>/api
export ASPACE_USERNAME=...                           # read-only API user
export ASPACE_PASSWORD=...
python -m ingest.archivesspace --out ead/            # --since <Unix time> for changes only

cd arclight_app
REPOSITORY_ID=uni-scua bin/rails arclight:index_dir DIR=../ead
bin/dev -p 3001                                      # http://localhost:3001
```

- **The export** asks ArchivesSpace for published content only, skips unpublished or
  suppressed resources and those without an EAD ID, and on full runs lists withdrawn
  finding aids in `ead/withdrawn.txt` for removal from Solr.
- **SCUA's details** (name, address, phone, email, reading room hours, how to request
  materials) are in `arclight/config/repositories.yml`. In `visit_note`, write links as
  `[link text](https://...)`; bare web and email addresses become links too. Hours vary, so
  keep them in step with SCUA's [location and hours page](https://scua.library.uni.edu/about-us/location-hours).
- **The repository photo** is `arclight/public/scua-repository.jpg`.
- **Upgrading ArcLight**: sync the fork, change `ARCLIGHT_REF`, and refresh
  `solr/arclight/conf` at the same commit (see `solr/arclight/README.md`).

## Collections as data

The Digital Collections site serves researchers as well as browsers. Every search is
available as JSON (`/catalog.json?q=...`) and CSV (`/catalog.csv?q=...`, up to
`CSV_MAX_ROWS`, default 1,000), with identifiers, rights statements (name and URI) and
links to IIIF manifests, access copies and full text. Records with OCR or a transcript
link to the text file. The **For Researchers** page (`/researchers`) explains these, the
site's limits and how to cite. Rights statement names come from `RightsStatement`
(RightsStatements.org and Creative Commons URIs).

### Starter notebook

[`notebooks/starter.ipynb`](notebooks/starter.ipynb) shows researchers how to load a dataset
or the site's JSON and CSV into pandas, NLTK and spaCy (also in Google Colab). See
[notebooks/README.md](notebooks/README.md).

### Searching inside items (IIIF Content Search)

With the IIIF pipeline's `ContentSearch` on, each page's OCR (ALTO or hOCR) is published with
its manifest, and IIIF viewers can search inside items and highlight the words on the pages.
Record pages show the manifest address for Mirador, Tropy and Recogito. See
[iiif/README.md](iiif/README.md#page-text-and-searching-inside-items-optional).

### Text datasets

`python -m corpus` packages a Preservica collection's OCR text and metadata as a
dataset (texts, `metadata.csv`, a datasheet, checksums) and can send it to Zenodo
as a draft with a reserved DOI. Collection pages then link to it. See
[corpus/README.md](corpus/README.md).

## Bot traffic

Both apps keep record pages open and protect the costly search pages: a dynamic
`robots.txt` and a sitemap steer polite crawlers away from searches, runaway searches
(very deep pages, piles of filters) are refused, and searches are rate-limited per network,
with trusted networks such as campus exempt. Settings are environment variables
(`BOT_RATE_LIMIT`, `BOT_TRUSTED_NETWORKS`, `BOT_CONTACT`, ...). The campus and AWS
layers (a challenge proxy, CloudFront caching, AWS WAF) are in
[docs/bot-traffic.md](docs/bot-traffic.md).

## Deployment notes

- Keep Solr on a private network; only the Rails apps should reach it.
- Set `BOT_TRUSTED_NETWORKS` (campus ranges) and `BOT_CONTACT`, and give the apps a
  production cache so the search rate limit works (see docs/bot-traffic.md).
- Serve `public/thumbnails` (or a CDN copy) as static files.
- Run the ingest from cron or a scheduler with the environment variables set,
  on the same host as the thumbnail folder.
- Run the ArchivesSpace export and indexing on a schedule too: changes nightly
  (`--since`), with a weekly full run so withdrawn finding aids are removed.
