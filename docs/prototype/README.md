# Interface prototype

Screenshots of the Rod Library Digital Collections interface prototype. The header has the search bar, an Advanced search link and About; the site has no logins or bookmarks. They're
taken from the clickable design canvas, where reviewers can try the facets,
sorting, list/gallery view and the collection tree:
[Digital Collections prototype](https://claude.ai/artifact/Nt4kCfCB8Nqw7WZHaUvpCQ)
(private until shared).

All records, counts and collection names are **sample data**. Styling follows
UNI's brand: Panther Purple and Goldenrod, with headings in Bookmania (Georgia
fallback) and text in Proxima Nova (Figtree fallback). These screenshots were
rendered without web fonts, so they use the system fallbacks.

Screens 13–17 (December 22, 2026) show the collections-as-data features. Screens 01–12 were taken earlier, so their headers don't yet have the For Researchers link.

| Screen | What it shows |
| --- | --- |
| [01-home.png](01-home.png) | Search box; the two top-level Preservica folders (Special Collections & University Archives, Institutional Repository) with their collections; featured collections (Campus Newspapers, Theses and Dissertations); "Browse by" facets (Unit, Department, Collection, Name, Type of Resource, Genre, Subject, Date) |
| [02-search-results.png](02-search-results.png) | Results for "flood" with facets, removable filter chips, sorting, and breadcrumbs showing where each record sits in Preservica |
| [03-collection.png](03-collection.png) | A collection page: breadcrumbs, "Browse all items", search within the collection, the folder tree of series, what's in it by type, the digital exhibits (Omeka S) that use the collection, and collection details |
| [04-item-photograph-handoff.png](04-item-photograph-handoff.png) | An item page for a photograph, with the hand-off to Preservica: thumbnail and an "Open in Preservica" button to the item in Universal Access, and links to the digital exhibits that feature it |
| [05-item-thesis-handoff.png](05-item-thesis-handoff.png) | The same page for an Institutional Repository thesis, showing the Department field from DCDS_local |
| [06-about.png](06-about.png) | The About page, linked from the header: the library's text from the Universal Access About page, the two areas, how viewing works, a placeholder for the use policy, a boxed Technology section (systems and tools, and what each is used for), a link to the LibGuide, and the contact email |
| [07-advanced-search.png](07-advanced-search.png) | Advanced search, linked beside every search bar: one box per search field (all/any), checkbox limits for Unit, Type of Resource, Department and Genre, a date range, and sorting |
| [08-map.png](08-map.png) | The Map page: records in the current search that have coordinates, as pins with a thumbnail pop-up, "Search this area", and "Show as a list" |
| [09-item-scanned-map-overlay.png](09-item-scanned-map-overlay.png) | A georeferenced scanned map: the item page overlays it on today's streets with Allmaps, with a transparency slider and a link to the Allmaps Viewer. This needs IIIF, an optional later phase. Photographs with coordinates get a small Location map instead |
| [10-bento-search.png](10-bento-search.png) | Bento search (future, optional): one results page with a box per kind of material, in the agreed order: Digital Collections (Preservica); Finding Aids (ArchivesSpace), with folder matches, links to digitized items, and email archives with a link to browse correspondents in ePADD Discovery; Archived Websites (Archive-It), side by side in the top row; then Objects, Art & Botanical Specimens (UNI Museum, MuseumPlus), Journals & Monographs (ScholarWorks, later Janeway) Constituent Correspondence (congressional IQ / SCDIF data from IQViewer, counts and topics only, with groups under 10 messages hidden); and, across the bottom, Digital Exhibits (Omeka S exhibits and exhibit pages). Every result has a format tag. Each box has its count and a "See all" link. A "Customize layout" button lets each visitor move and resize the boxes (drag, Earlier/Later buttons, a width menu or the corner handle, with keyboard support); the layout is saved in their browser |
| [11-about-all-sources.png](11-about-all-sources.png) | The About page's Technology section once all planned sources are harvested: each source system is listed automatically when its records are in the index |
| [12-mobile-views.png](12-mobile-views.png) | Phone width (390px): bento results, a collection page, advanced search and About. The header search gets its own row and boxes and forms stack in one column |
| [13-for-researchers.png](13-for-researchers.png) | The For Researchers page, linked from every header (shortened to "Researchers" on phones): search results and records as JSON, CSV downloads, full text, IIIF manifests with searching inside documents and annotating in Recogito, reuse and rights, the search limits, collection datasets (ZIP with a Zenodo DOI) and the starter notebook, and how to cite |
| [14-search-results-csv.png](14-search-results-csv.png) | Search results with the Download CSV button beside Map: one row per record, up to 1,000 |
| [15-collection-download-as-data.png](15-collection-download-as-data.png) | A collection page with the Download as data box: the dataset ZIP, its DOI in the Rod Library Zenodo community, and a link to what's in a dataset |
| [16-item-photograph-iiif.png](16-item-photograph-iiif.png) | An item page with the Use as data box: the IIIF manifest address to copy into Mirador, Tropy or Recogito, and the record as JSON, MODS or Dublin Core |
| [17-item-thesis-full-text.png](17-item-thesis-full-text.png) | The same box for a thesis: a full-text (plain text) download instead of a IIIF manifest |

## Access model: hand-off to Preservica

Digital Collections indexes metadata and a small thumbnail. The files stay in
Preservica. Item pages link to the item in Rod Library's Universal Access
portal, set in `config.yaml`:

```yaml
landing_url_template: "https://uni.access.preservica.com/portal/en-US/asset/sdb%3AIO%7C{uuid}"
```
