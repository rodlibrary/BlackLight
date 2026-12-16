# Calendar collections (design note)

Draft for review, December 2026.

BlackLight will find calendar collections and hand visitors off to
[CollectionViewer](https://github.com/rodlibrary/CalendarViewer) to browse
them, the way email archives hand off to ePADD Discovery. Each processed
calendar becomes one public **collection record** with its dates, extent and
subjects. Individual events are indexed only when an archivist has cleared
them as public. BlackLight never reads `.pst` or `.ics` files itself and never
masks anything: what is not public is not indexed, as everywhere else in the
ingest.

## What changes

| Part | Change |
| --- | --- |
| Ingest | New source `ingest/calendars.py` and command `python -m ingest calendars`, modeled on `s3assets.py` |
| Input | One reviewed **calendar batch** (JSON) per collection, exported from CalendarViewer or CollectionViewer after processing |
| Records | One collection record per calendar; optional public event records under it |
| Solr | Four new fields (below); everything else uses existing fields |
| Interface | "Calendar" format tag, a "Browse this calendar" hand-off button, and a place in the bento layout |
| Not changed | No logins, no restricted records, no masking, no item-level email |

## Where the data comes from

1. The donor's Outlook `.pst` or Google Calendar export is preserved in
   Preservica, like any other born-digital accession.
2. An archivist processes it in CalendarViewer or CollectionViewer: approves
   LCSH headings, marks restrictions and chooses any events to open.
3. The viewer exports a calendar batch. Only the collection summary and the
   events marked public go into it.
4. `python -m ingest calendars` validates the batch and indexes it.

## Calendar batch format

One JSON file per collection, listed under `calendars.batches` in `config.yaml`. The example is invented.

```json
{
  "collection_id": "ms-0187-calendar",
  "title": "Grace Okafor calendar, 2018-2021",
  "creator": "Okafor, Grace",
  "date_start": "2018-08-21",
  "date_end": "2021-12-15",
  "event_count": 1240,
  "subjects": ["Water quality", "Research grants", "Archives"],
  "abstract": "Work calendar of a hydrologist ...",
  "aspace_ref": "/repositories/2/resources/187",
  "viewer_url": "https://collections.library.uni.edu/calendars/ms-0187/",
  "access_status": "public",
  "events": [
    {
      "id": "pst-2104836",
      "title": "Community meeting: drinking water quality",
      "start": "2019-04-10T18:30",
      "end": "2019-04-10T20:00",
      "location": "Millbrook Public Library",
      "subjects": ["Drinking water", "Public meetings"],
      "description": "Public meeting with residents ...",
      "access_status": "public"
    }
  ]
}
```

Rules, checked before anything is indexed (a batch with errors indexes nothing,
as with the metadata kit):

- The batch and each event need `access_status: "public"`; anything else is skipped.
- Events carry no attendee names or email addresses. The collection carries counts only.
- Subjects are the archivist-approved LCSH headings, not the viewer's suggestions.
- `event_count` and the date range describe the whole calendar, including restricted events,
  so they reveal size and span but nothing about individual entries.

## Records and fields

**Collection record**

| Field | Value |
| --- | --- |
| `id` | `calendars-<collection_id>` |
| `source_ssi` / `source_ssim` | `calendars` / `Calendars` (the `label` setting) |
| `entity_type_ssi` | `folder` (shows as Collection) |
| `resource_type_ssim` | `calendar` (the format tag) |
| `title_tesim`, `creator_ssim`, `subject_ssim`, `abstract_tesim`, `aspace_ref_ssi` | from the batch |
| `date_display_ssm`, `date_sort_dtsi`, `year_isim` | from `date_start` and `date_end` |
| `extent_ssm` | for example "1,240 events" |
| `event_count_isi` | **new**: number of events in the whole calendar |
| `viewer_url_ssi` | **new**: CollectionViewer address for the hand-off button |

**Event record** (only events cleared as public)

| Field | Value |
| --- | --- |
| `id` | `calendars-<collection_id>-<event id>` |
| `entity_type_ssi` | `asset` (shows as Item) |
| `resource_type_ssim` | `event` |
| `parent_id_ssi`, `ancestor_ids_ssim`, `collection_ssim` | the collection record |
| `title_tesim`, `subject_ssim`, `abstract_tesim` | from the event |
| `place_ssim` | `location` |
| `event_start_dtsi`, `event_end_dtsi` | **new**: start and end, for sorting and the date facet |
| `date_display_ssm`, `date_sort_dtsi`, `year_isim` | from `start` |

`Record` in `ingest/core.py` gains `event_count`, `viewer_url`, `event_start`
and `event_end`; `docs/solr-fields.md` gains the four fields. The sweep removes
only `calendars` records, like the digital assets sweep.

## Interface

- **Format tag:** "Calendar" on collection records and "Event" on event records,
  in results and the bento boxes.
- **Collection page:** extent and date range, approved subjects, the finding aid link,
  and a **Browse this calendar** button to `viewer_url`, in the place where other
  collections show "Open in Preservica".
- **Event page:** breadcrumbs to the calendar, date and time, place and description,
  and the same button.
- **Bento:** calendars appear in the Finding Aids box with the email archives, each
  with its event count and the hand-off link. Any public events appear in
  Digital Collections. (See open question 1.)

## Open questions

1. Should calendars stay in the Finding Aids box, or get their own "Calendars" box
   once there are several?
2. Where does CollectionViewer run for public use: a static build per collection
   (only cleared events), or the reading room only?
3. Should event counts by year be shown on the collection page, or only the total?
4. Email: should mailboxes processed in CollectionViewer follow the same pattern
   (collection record plus hand-off), or keep using ePADD Discovery?
