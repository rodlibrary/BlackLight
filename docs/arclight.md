# Finding aids (ArcLight)

Phase 3d of the Digital Collections plan brings SCUA's finding aids from
ArchivesSpace into search through [ArcLight](https://github.com/rodlibrary/arclight),
Blacklight's finding-aid companion. It runs as its own small Rails app beside
the Digital Collections site, on the same Solr server, in a separate core.

| Part | Where |
|---|---|
| ArcLight engine | the library's fork, github.com/rodlibrary/arclight, pinned in `arclight/template.rb` |
| App overlay | `arclight/` (repository details, site name, photo, clickable visit-note links), copied in by `bin/setup_arclight_app` |
| Solr core | `arclight`, from `solr/arclight/conf` (a copy of the fork's configset) |
| EAD export | `python -m ingest.archivesspace` (`ingest/archivesspace/`) |
| Sample EAD | `samples/ead/demo-flood-papers.xml` (invented, for tests) |

## Versions

ArcLight 2.0.0.rc1 uses Blacklight 9, so both sites run the same Blacklight
major version. It needs Ruby 3.3+, Rails 8.1+, Node.js LTS and Yarn, and Solr 9
with the `analysis-extras` module (docker-compose.yml loads it for both cores).

The fork is an unchanged copy of upstream ArcLight. Keep it that way: put local
changes in `arclight/` here, and sync the fork from upstream with GitHub's
"Sync fork" button. To move to a newer ArcLight (2.0.0 final, for example):

1. Sync the fork.
2. Change `ARCLIGHT_REF` in `arclight/template.rb` to the new commit.
3. Refresh `solr/arclight/conf` from the fork at that commit (see
   `solr/arclight/README.md`) and recreate the core.
4. Run the update generator in the app: `bin/rails generate arclight:update`.

## Run it locally

    docker compose up -d solr                 # preservica and arclight cores
    bin/setup_arclight_app                    # creates arclight_app/
    cd arclight_app
    REPOSITORY_ID=uni-scua bin/rails arclight:index FILE=../samples/ead/demo-flood-papers.xml
    bin/dev -p 3001                           # http://localhost:3001

## Export finding aids from ArchivesSpace

Ask IT for a read-only ArchivesSpace API user (part of IT-330699). Credentials
go in environment variables, never in a file:

    export ASPACE_API_URL=https://<archivesspace-host>/api
    export ASPACE_USERNAME=<read-only user>
    export ASPACE_PASSWORD=<password>
    export ASPACE_REPO_ID=2                   # SCUA's repository number
    python -m ingest.archivesspace --out ead/

The export:

- requests published content only and skips resources that are unpublished or
  suppressed;
- names each file after its EAD ID, which becomes the collection's id in
  ArcLight. Resources without an EAD ID are skipped and listed in the log, so
  staff can add one in ArchivesSpace;
- includes digital objects. Give them ARK file URIs in ArchivesSpace so
  "online content" in a finding aid opens the item in the Digital Collections
  site;
- warns about EAD IDs with spaces or symbols. ArcLight turns dots into hyphens
  but keeps everything else, so letters, digits and hyphens make the cleanest
  URLs;
- on a full run, deletes files whose resource is no longer published and lists
  their ArcLight ids in `ead/withdrawn.txt`. Remove those from Solr:

      while read id; do
        curl -fsS "$SOLR_URL/update?commit=true" -H 'Content-Type: application/json' \
          --data-binary "{\"delete\":{\"query\":\"_root_:\\\"$id\\\"\"}}"
      done < ead/withdrawn.txt

- with `--since <Unix time>`, exports only resources changed since then (no
  withdrawals on these runs).

Then index:

    cd arclight_app
    REPOSITORY_ID=uni-scua SOLR_URL=http://127.0.0.1:8983/solr/arclight bin/rails arclight:index_dir DIR=../ead

## Before launch

- Keep the reading room hours (`visit_note`) in `arclight/config/repositories.yml` in step with
  https://scua.library.uni.edu/about-us/location-hours. Requests go by email; if SCUA
  adopts Aeon or a form, add it as a `request_types` entry. In `visit_note`,
  write links as `[link text](https://...)`; bare web and email addresses
  become links too.
- Add a "View finding aid" link on Digital Collections item pages for items that
  belong to a collection, and optionally index collection-level records into the
  `preservica` core so the main search finds finding aids.
- Include ArcLight pages in the pre-launch WCAG 2.1 AA review (ArcLight's own
  test suite already runs axe checks).
- Deploy on AWS after the move from the campus VMs (Phase 3c), with the same
  Docker setup as the Blacklight site, and schedule the export and indexing
  (nightly, with a weekly full run for withdrawals).
- Review the UAlbany ArcLight Integration Project specifications for anything
  worth reusing.
