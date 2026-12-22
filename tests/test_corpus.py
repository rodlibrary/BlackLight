"""Text datasets (python -m corpus) against a fake pyPreservica EntityAPI. No network."""
import csv
import io
import json
import zipfile
from types import SimpleNamespace as NS

import pytest

from corpus import __main__ as cli
from corpus import package, text, zenodo
from corpus.preservica import PreservicaSource

MODS = """<mods xmlns="http://www.loc.gov/mods/v3" xmlns:xlink="http://www.w3.org/1999/xlink">
<titleInfo><title>{title}</title></titleInfo>
<name type="personal"><namePart>Student, A.</namePart></name>
<originInfo><dateIssued>{year}</dateIssued></originInfo>
<identifier type="local">{ident}</identifier>
<accessCondition type="use and reproduction" xlink:href="{rights}">{rights_note}</accessCondition>
{restriction}
</mods>"""

ALTO = b"""<?xml version="1.0"?><alto xmlns="http://www.loc.gov/standards/alto/ns-v4#"><Layout><Page><PrintSpace>
<TextBlock><TextLine><String CONTENT="The" WC="0.98"/><SP/><String CONTENT="Students'" WC="0.91"/><SP/>
<String CONTENT="Offer-" WC="0.70"/><HYP CONTENT="-"/></TextLine>
<TextLine><String CONTENT="ing" WC="0.81"/></TextLine></TextBlock>
<TextBlock><TextLine><String CONTENT="Page" WC="0.9"/><SP/><String CONTENT="two" WC="0.9"/></TextLine></TextBlock>
</PrintSpace></Page></Layout></alto>"""

HOCR = b"""<html><body><div class="ocr_page">
<span class="ocr_line"><span class="ocrx_word" title="bbox 0 0 1 1; x_wconf 95">Cedar</span>
<span class="ocrx_word" title="x_wconf 85">Falls</span></span>
<span class="ocr_line"><span class="ocrx_word" title="x_wconf 75">&amp; more</span></span></div></body></html>"""

NOC = "http://rightsstatements.org/vocab/NoC-US/1.0/"
INC = "http://rightsstatements.org/vocab/InC/1.0/"


def entity(ref, title, kind="ASSET", tag="open", description=""):
    return NS(reference=ref, title=title, security_tag=tag, entity_type=NS(value=kind), description=description,
              parent=None)


class FakeAPI:
    """Folder F1 (public) > assets A1 (ALTO, 2 pages), A2 (txt), A3 (photo only), A4 (in copyright),
    A5 (restricted MODS), A6 (hOCR), closed asset C1, closed folder F9 > A9; public subfolder F2 > A7."""

    def __init__(self):
        self.folders = {
            "F1": entity("F1", "The Students' Offering", "FOLDER", description="A student literary magazine."),
            "F2": entity("F2", "Supplements", "FOLDER"),
            "F9": entity("F9", "Closed box", "FOLDER", tag="closed"),
        }
        self.tree = {
            "F1": ["A1", "A2", "A3", "A4", "A5", "C1", "F9", "A6", "F2"],
            "F2": ["A7"], "F9": ["A9"],
        }
        self.assets = {
            "A1": ("Issue 1", "1905", NOC, "", {"Access": [("p1.xml", ALTO), ("p2.alto", ALTO)],
                                                "Preservation": [("p1.tif", b"II*")]}),
            "A2": ("Issue 2", "1906", NOC, "", {"Access": [("issue2.txt", "Plain text\r\n\r\n\r\nissue two\n".encode())]}),
            "A3": ("Cover photo", "1906", NOC, "", {"Preservation": [("cover.tif", b"II*")]}),
            "A4": ("Issue 3", "1950", INC, "", {"Access": [("i3.txt", b"in copyright words")]}),
            "A5": ("Issue 4", "1907", NOC, "restricted", {"Access": [("i4.txt", b"secret")]}),
            "A6": ("Issue 5", "1908", NOC, "", {"Access": [("i5.hocr", HOCR)]}),
            "A7": ("Supplement", "1909", NOC, "", {"Access": [("s.txt", b"supplement text")]}),
            "A9": ("Hidden", "1909", NOC, "", {"Access": [("h.txt", b"hidden")]}),
            "C1": ("Closed item", "1909", NOC, "", {}),
        }
        self.reads = []

    def folder(self, ref):
        return self.folders[ref]

    def asset(self, ref):
        title = self.assets[ref][0]
        return entity(ref, title, tag="closed" if ref == "C1" else "open")

    def descendants(self, ref):
        for child in self.tree.get(ref, []):
            yield self.folders[child] if child in self.folders else self.asset(child)

    def metadata_for_entity(self, asset, schema):
        if "mods" not in schema:
            return None
        title, year, rights, restricted, _ = self.assets[asset.reference]
        restriction = ('<accessCondition type="restriction on access">Restricted</accessCondition>'
                       if restricted else "")
        return MODS.format(title=title, year=year, ident=f"SO-{asset.reference}", rights=rights,
                           rights_note="", restriction=restriction)

    def representations(self, asset):
        return [NS(rep_type=NS(value=name), asset=asset.reference, name=name)
                for name in self.assets[asset.reference][4]]

    def content_objects(self, rep):
        files = self.assets[rep.asset][4][rep.name]
        return [NS(reference=f"{rep.asset}-{rep.name}-{i}", file=f) for i, f in enumerate(files)]

    def generations(self, co):
        name, data = co.file
        return [NS(active=True, bitstreams=[NS(filename=name, length=len(data), data=data)])]

    def bitstream_bytes(self, b):
        self.reads.append(b.filename)
        return io.BytesIO(b.data)


def test_alto_text_joins_hyphenation_and_reports_confidence():
    page = text.alto_text(ALTO)
    assert page.text == "The Students' Offering\n\nPage two\n"
    assert page.kind == "alto" and page.words == 5
    assert page.confidence == pytest.approx(0.867, abs=0.001)


def test_hocr_text_and_confidence():
    page = text.hocr_text(HOCR)
    assert page.text == "Cedar Falls\n& more\n"
    assert page.confidence == 0.85


def test_page_text_detects_kind_from_content():
    assert text.page_text("page.xml", ALTO).kind == "alto"
    assert text.page_text("page.xml", b"<mets/>") is None          # XML, but not ALTO
    assert text.page_text("page.html", HOCR).kind == "hocr"
    assert text.page_text("a.txt", "caf\u00e9".encode("cp1252")).text == "caf\u00e9\n"
    assert text.page_text("img.tif", b"II*") is None


def test_walk_skips_closed_folders_and_items():
    source = PreservicaSource(FakeAPI())
    refs = [i.ref for i in source.walk("F1")]
    assert refs == ["A1", "A2", "A3", "A4", "A6", "A7"]                 # A5 restricted, C1 and F9>A9 closed
    reasons = {s.ref: s.reason for s in source.skipped}
    assert "restricted" in reasons["A5"] and "not public" in reasons["C1"] and "F9" in reasons


@pytest.fixture
def built(tmp_path):
    api = FakeAPI()
    opts = package.Options(folder="F1", out=tmp_path, site_url="https://dc.example.edu/", version="1.0")
    result = package.build(PreservicaSource(api), opts)
    return result, api


def test_build_writes_paired_texts_and_metadata(built):
    result, api = built
    folder = result.folder
    assert folder.name == "the-students-offering"
    rows = list(csv.DictReader(open(folder / "metadata.csv", encoding="utf-8")))
    assert [r["id"] for r in rows] == ["preservica-a1", "preservica-a2", "preservica-a6", "preservica-a7"]
    for r in rows:                                                    # every row names a file that exists
        assert (folder / r["filename"]).is_file()
    assert sorted(p.name for p in (folder / "texts").iterdir()) == sorted(r["filename"][6:] for r in rows)
    a1 = rows[0]
    assert a1["text_source"] == "alto" and a1["pages"] == "2" and a1["date"] == "1905"
    assert a1["creator"] == "Student, A." and a1["identifier"] == "SO-A1"
    assert a1["rights_statement"] == "No Copyright - United States"
    assert a1["url"] == "https://dc.example.edu/catalog/preservica-a1"
    assert rows[3]["series"] == "Supplements"
    assert (folder / "texts/preservica-a2.txt").read_text() == "Plain text\n\nissue two\n"
    assert (folder / "ocr/preservica-a1/p1.xml").is_file()            # ALTO kept for IIIF search
    assert "i4.txt" not in api.reads and "secret" not in (folder / "metadata.csv").read_text()


def test_build_holds_back_items_without_open_rights(built):
    result, _ = built
    assert [i.ref for i in result.rights_held_back] == ["A4"]
    assert [i.ref for i in result.no_text] == ["A3"]
    assert "Issue 3" not in (result.folder / "metadata.csv").read_text()


def test_all_rights_includes_reviewed_items(tmp_path):
    opts = package.Options(folder="F1", out=tmp_path, all_rights=True)
    result = package.build(PreservicaSource(FakeAPI()), opts)
    assert "preservica-a4" in [package.record_id(e.item.ref) for e in result.entries]


def test_readme_citation_and_checksums(built):
    result, _ = built
    folder = result.folder
    readme = (folder / "README.txt").read_text()
    for heading in ("HOW TO CITE", "HOW THE TEXT WAS MADE", "QUALITY AND KNOWN ERRORS", "SCOPE AND GAPS",
                    "RIGHTS AND REUSE"):
        assert heading in readme
    assert "uncorrected machine OCR" in readme and "(1 ALTO XML, 1 hOCR and 2 plain text)" in readme and "1905-1909" in readme
    assert "1 public item with no OCR text" in readme and "1 item whose rights statement needs review" in readme
    assert "Hidden" not in readme and "Closed" not in readme          # nothing about non-public material
    assert 'title: "The Students\' Offering: full text and metadata"' in (folder / "CITATION.cff").read_text()
    sums = (folder / "SHA256SUMS").read_text()
    assert "metadata.csv" in sums and "texts/preservica-a1.txt" in sums


def test_zip_has_one_top_folder(built):
    result, _ = built
    z = package.make_zip(result.folder, "1.0")
    names = zipfile.ZipFile(z).namelist()
    assert z.name == "the-students-offering-v1.0.zip"
    assert all(n.startswith("the-students-offering/") for n in names)
    assert "the-students-offering/metadata.csv" in names


class FakeZenodo:
    def __init__(self):
        self.headers = {}
        self.calls = []

    def post(self, url, json=None, timeout=None):
        self.calls.append(("POST", url, json))
        return NS(status_code=201, content=b"x", json=lambda: {
            "id": 42,
            "links": {"bucket": "https://sandbox.zenodo.org/api/files/b1", "html": "https://sandbox.zenodo.org/deposit/42"},
            "metadata": {"prereserve_doi": {"doi": "10.5072/zenodo.42"}}})

    def put(self, url, data=None, json=None, timeout=None):
        self.calls.append(("PUT", url, json if json is not None else "file"))
        return NS(status_code=200, content=b"x", json=lambda: {})


def test_zenodo_draft_reserves_doi_and_never_publishes(built):
    result, _ = built
    session = FakeZenodo()
    out = zenodo.draft(result.folder, title="The Students' Offering", version="1.0", sandbox=True,
                       collection_url="https://dc.example.edu/catalog/preservica-f1", token="t", session=session)
    assert out["doi"] == "10.5072/zenodo.42" and out["review_url"].endswith("/deposit/42")
    assert session.headers["Authorization"] == "Bearer t"
    methods = [(m, u.split("/api/")[-1]) for m, u, _ in session.calls]
    assert methods == [("POST", "deposit/depositions"), ("PUT", "files/b1/the-students-offering-v1.0.zip"),
                       ("PUT", "deposit/depositions/42")]
    assert not any("publish" in u for _, u, _ in session.calls)
    meta = session.calls[-1][2]["metadata"]
    assert meta["upload_type"] == "dataset" and meta["license"] == "cc0-1.0"
    assert meta["related_identifiers"][0]["relation"] == "isDerivedFrom"
    assert "communities" not in meta                                     # the sandbox has no Rod Library community
    readme = (result.folder / "README.txt").read_text()
    assert "DOI: https://doi.org/10.5072/zenodo.42" in readme
    assert readme.count("https://doi.org/10.5072/zenodo.42") == 2      # header and citation
    assert 'doi: "10.5072/zenodo.42"' in (result.folder / "CITATION.cff").read_text()
    zipped = zipfile.ZipFile(out["zip"]).read("the-students-offering/README.txt").decode()
    assert "10.5072/zenodo.42" in zipped                                 # the zip carries the DOI


def test_zenodo_live_draft_goes_to_rod_library_community(built):
    session = FakeZenodo()
    zenodo.draft(built[0].folder, title="x", version="1.0", sandbox=False, token="t", session=session)
    assert session.calls[0][1].startswith("https://zenodo.org/api/")
    assert session.calls[-1][2]["metadata"]["communities"] == [{"identifier": "rod-library"}]
    session = FakeZenodo()
    zenodo.draft(built[0].folder, title="x", version="1.1", sandbox=False, community="", token="t", session=session)
    assert "communities" not in session.calls[-1][2]["metadata"]


def test_zenodo_needs_a_token(built, monkeypatch):
    monkeypatch.delenv("ZENODO_TOKEN", raising=False)
    with pytest.raises(SystemExit, match="ZENODO_TOKEN"):
        zenodo.draft(built[0].folder, title="x", version="1", sandbox=True)


def test_cli_inspect_and_build(tmp_path, capsys):
    assert cli.main(["inspect", "F1"], api=FakeAPI()) == 0
    out = capsys.readouterr().out
    assert "6 items looked at" in out and ".xml" in out
    assert cli.main(["build", "F1", "--out", str(tmp_path), "--zip", "--limit", "2"], api=FakeAPI()) == 0
    out = capsys.readouterr().out
    assert "texts: 2" in out and "zip:" in out


def test_harvest_dataset_links():
    from ingest.preservica.harvest import dataset_links
    links = dataset_links([{"folder": "F1", "url": "https://media.example.edu/datasets/so.zip", "doi": "10.5281/zenodo.1",
                            "label": "Full text (ZIP, 12 MB)"}, {"folder": "", "url": "https://x"}])
    assert links == {"f1": {"dataset_ssm": ["Full text (ZIP, 12 MB)|https://media.example.edu/datasets/so.zip"],
                            "dataset_doi_ssim": ["10.5281/zenodo.1"]}}
    assert json.dumps(links)
