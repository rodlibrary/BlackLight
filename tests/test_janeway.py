"""Janeway journal articles (OAI-PMH JATS) and the Collection Sources "Cited in" feed.

The JATS is shaped like Janeway 1.8's OAI-PMH output; journals, articles and people are invented.
"""
import json

from conftest import FakeSolr, oai_error, oai_page, oai_record

from ingest import cli
from ingest.core import Record
from ingest.janeway import citations, harvest

REF = "0b8b4d3e-1111-4c4c-9a9a-123456789abc"
REF2 = "5f2e9d10-2222-4d4d-8b8b-abcdefabcdef"


def jats(title="Reading the Prairie", article_id=2, journal="Iowa Journal of Scholarship", code="ijs",
         doi=None, licence=None, lang="en", authors=(("Lindqvist", "Hannah"),), extra=""):
    contribs = "".join(
        f'<contrib contrib-type="author"><name><surname>{s}</surname><given-names>{g}</given-names></name></contrib>'
        for s, g in authors)
    doi_el = f'<article-id pub-id-type="doi">{doi}</article-id>' if doi else ""
    lic = (f'<license xlink:href="{licence}"><license-p>This work is licensed under CC BY 4.0.</license-p></license>'
           if licence else "")
    return (
        f'<article article-type="research-article" xml:lang="{lang}"><front>'
        f'<journal-meta><journal-title-group><journal-title>{journal}</journal-title></journal-title-group>'
        f'<issn pub-type="epub">2998-1234</issn><publisher><publisher-name>Rod Library</publisher-name></publisher>'
        f'</journal-meta><article-meta>'
        f'<article-id pub-id-type="publisher-id">{article_id}</article-id>{doi_el}'
        f'<article-categories><subj-group><subject>Research Articles</subject></subj-group></article-categories>'
        f'<title-group><article-title>{title}</article-title></title-group>'
        f'<contrib-group>{contribs}<contrib contrib-type="editor"><name><surname>Ed</surname></name></contrib>'
        f'</contrib-group>'
        f'<pub-date date-type="pub" iso-8601-date="2026-12-06"><day>06</day><month>12</month><year>2026</year></pub-date>'
        f'<volume>1</volume><issue>1</issue>'
        f'<permissions><copyright-statement>Copyright: © 2026 The Author(s)</copyright-statement>{lic}</permissions>'
        f'<self-uri content-type="text/html" xlink:href="https://journals.example.edu/{code}/article/id/{article_id}/"/>'
        f'<abstract><p>How prairie landscapes structure memory.</p></abstract>'
        f'<kwd-group><kwd>literature</kwd><kwd>landscape</kwd></kwd-group>{extra}'
        f'</article-meta></front></article>')


def pages(*records_per_page):
    """A fetch function serving the given pages of records, linked by resumption tokens."""
    served = []

    def fetch(params):
        served.append(params)
        if params.get("verb") != "ListRecords":
            raise AssertionError(params)
        n = int(params.get("resumptionToken", "0"))
        token = str(n + 1) if n + 1 < len(records_per_page) else None
        return oai_page(records_per_page[n], token)

    fetch.served = served
    return fetch


SETTINGS = {"oai_url": "https://journals.example.edu/api/oai/", "label": "Rod Library journals",
            "journal_collections": True}


# --------------------------------------------------------------------------- articles


def test_article_maps_to_a_record_inside_its_journal():
    rec, journal = harvest.parse_article(
        oai_page([oai_record("oai:ijs:id:2", jats(
            title="Reading the <italic>Prairie</italic>", doi="10.99999/ijs.2",
            licence="https://creativecommons.org/licenses/by/4.0/"))]).find(
            "{http://www.openarchives.org/OAI/2.0/}ListRecords/{http://www.openarchives.org/OAI/2.0/}record"),
        "Rod Library journals")
    assert rec.id == "janeway-ijs-2"
    assert rec.source == "janeway"
    assert rec.title == "Reading the Prairie"
    assert rec.creators == ["Lindqvist, Hannah"]          # the editor isn't a creator
    assert rec.subjects == ["literature", "landscape"]
    assert rec.genres == ["Journal article", "Research Articles"]
    assert rec.parent_id == "janeway-ijs" and rec.ancestor_titles == ["Iowa Journal of Scholarship"]
    assert rec.url == "https://journals.example.edu/ijs/article/id/2/"
    assert rec.doi == "10.99999/ijs.2"
    assert rec.rights_uri == "https://creativecommons.org/licenses/by/4.0/"
    assert rec.languages == ["English"]
    assert rec.notes == ["Iowa Journal of Scholarship, vol. 1, no. 1 (2026)"]
    assert journal == {"id": "janeway-ijs", "code": "ijs", "title": "Iowa Journal of Scholarship",
                       "url": "https://journals.example.edu/ijs/"}
    doc = rec.to_solr("run")
    assert doc["entity_type_ssim"] == ["Item"]
    assert doc["source_ssi"] == "janeway"
    assert doc["year_isim"] == [2026]


def test_harvest_follows_pages_and_adds_one_collection_per_journal():
    fetch = pages(
        [oai_record("oai:ijs:id:1", jats(article_id=1)), oai_record("oai:ijs:id:2", jats(article_id=2))],
        [oai_record("oai:mvr:id:7", jats(article_id=7, code="mvr", journal="Midwest Visual Review")),
         oai_record("oai:ijs:id:9", deleted=True),
         oai_record("not-janeway", jats())],
    )
    records = list(harvest.harvest(SETTINGS, fetch=fetch))
    ids = [r.id for r in records]
    assert ids == ["janeway-ijs-1", "janeway-ijs-2", "janeway-mvr-7", "janeway-ijs", "janeway-mvr"]
    assert fetch.served[0]["metadataPrefix"] == "jats"
    ijs = records[3]
    assert ijs.entity_type == "folder" and ijs.url == "https://journals.example.edu/ijs/"
    assert "(2 in this index)" in ijs.abstract
    assert ijs.to_solr("run")["depth_isi"] == 0          # a top-level collection


def test_harvest_can_limit_journals_and_skip_collections():
    fetch = pages([oai_record("oai:ijs:id:1", jats(article_id=1)),
                   oai_record("oai:mvr:id:7", jats(article_id=7, code="mvr"))])
    records = list(harvest.harvest({**SETTINGS, "journals": ["MVR"], "journal_collections": False}, fetch=fetch))
    assert [r.id for r in records] == ["janeway-mvr-7"]


def test_no_records_is_not_an_error():
    assert list(harvest.harvest(SETTINGS, fetch=lambda params: oai_error("noRecordsMatch"))) == []


def test_run_janeway_indexes_then_sweeps_withdrawn_articles(tmp_path):
    solr = FakeSolr([{"id": "janeway-ijs-99", "source_ssi": "janeway", "ingest_run_ssi": "old"},
                     {"id": "preservica-x", "source_ssi": "preservica", "ingest_run_ssi": "old"}]
                    + [{"id": f"janeway-ijs-{n}", "source_ssi": "janeway", "ingest_run_ssi": "old"}
                       for n in range(100, 110)])
    fetch = pages([oai_record("oai:ijs:id:1", jats(article_id=1))]
                  + [oai_record(f"oai:ijs:id:{n}", jats(article_id=n)) for n in range(100, 110)])
    summary = cli.run_janeway({"janeway": SETTINGS, "solr_url": ""}, solr=solr, fetch=fetch,
                              backup_dir=tmp_path)
    assert summary["indexed"] == 12                        # 11 articles + 1 journal
    assert summary["swept"] == 1
    assert "janeway-ijs-99" not in solr.docs               # no longer published
    assert "preservica-x" in solr.docs                     # other sources untouched
    assert json.loads(next(tmp_path.iterdir()).read_text())[0]["id"] == "janeway-ijs-1"


# --------------------------------------------------------------------------- Cited in

FEED = {
    "count": 4,
    "sources": [
        {"record_url": f"https://collections.example.edu/catalog/preservica-{REF}",
         "manifest_url": f"https://iiif.lib.uni.edu/manifests/{REF}.json",
         "title": "The Students' Offering, 1910",
         "article": {"title": "Reading the Prairie", "url": "https://journals.example.edu/ijs/article/id/2/",
                     "journal": "Iowa Journal of Scholarship", "date_published": "2026-12-06", "doi": None}},
        {"record_url": f"https://collections.example.edu/catalog/preservica-{REF}",
         "article": {"title": "Campus Maps, 1925–1950", "url": "https://journals.example.edu/ijs/article/id/5/",
                     "journal": "Iowa Journal of Scholarship", "date_published": "2026-12-20"}},
        {"record_url": "https://collections.example.edu/catalog/scholarworks-123",
         "manifest_url": f"https://iiif.lib.uni.edu/manifests/{REF2}.json",
         "article": {"title": "Only the manifest names it", "doi": "10.99999/ijs.7",
                     "journal": "Iowa Journal of Scholarship", "date_published": "2026-11-01"}},
        {"record_url": "https://collections.example.edu/catalog/no-uuid-here",
         "article": {"title": "Unmatched", "url": "https://journals.example.edu/ijs/article/id/8/"}},
    ],
}


def test_citation_index_maps_refs_to_articles_newest_first():
    index = citations.build_index(FEED)["citations"]
    assert [a["title"] for a in index[REF]] == ["Campus Maps, 1925–1950", "Reading the Prairie"]
    assert index[REF2] == [{"title": "Only the manifest names it", "url": "https://doi.org/10.99999/ijs.7",
                            "journal": "Iowa Journal of Scholarship"}]
    assert len(index) == 2


def test_cited_in_reaches_solr_as_title_and_url():
    rec = Record(id="preservica-x", source="preservica", source_label="Digital Archive", title="An item",
                 resource_type=["text"],
                 citations=citations.build_index(FEED)["citations"][REF] + [{"title": "Bad|title", "url": "x"}])
    assert rec.to_solr("run")["cited_in_ssim"] == [
        "Campus Maps, 1925–1950|https://journals.example.edu/ijs/article/id/5/",
        "Reading the Prairie|https://journals.example.edu/ijs/article/id/2/",
    ]


def test_preservica_harvest_reads_the_citation_index(tmp_path):
    import importlib

    preservica_harvest = importlib.import_module("ingest.preservica.harvest")
    path = tmp_path / "citations.json"
    path.write_text(json.dumps(citations.build_index(FEED)), encoding="utf-8")
    links = preservica_harvest.load_citation_links(str(path))
    assert links[REF][0]["title"] == "Campus Maps, 1925–1950"
    assert preservica_harvest.load_citation_links(str(tmp_path / "missing.json")) == {}
