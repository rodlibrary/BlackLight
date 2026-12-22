"""Page text and IIIF Content Search: OCR parsing, pairing, search, responses, the Lambda and the converter."""
import json

import pytest

from preservica_iiif import ocr, search
from preservica_iiif.convert import process, withdraw
from preservica_iiif.repository import SourceFile
from preservica_iiif.settings import Settings

from conftest import make_image

# A 1200 x 800 page in ALTO pixels; the converted image (canvas) is 600 x 400, so boxes halve.
ALTO = b"""<?xml version="1.0"?>
<alto xmlns="http://www.loc.gov/standards/alto/ns-v3#"><Layout><Page WIDTH="1200" HEIGHT="800"><PrintSpace>
<TextBlock>
<TextLine><String CONTENT="The" HPOS="100" VPOS="100" WIDTH="80" HEIGHT="40"/><SP/>
<String CONTENT="Cedar" HPOS="200" VPOS="100" WIDTH="120" HEIGHT="40"/><SP/>
<String CONTENT="River" HPOS="340" VPOS="100" WIDTH="110" HEIGHT="40"/></TextLine>
<TextLine><String CONTENT="flooded," HPOS="100" VPOS="160" WIDTH="160" HEIGHT="40"/><SP/>
<String CONTENT="Cedar" HPOS="280" VPOS="160" WIDTH="120" HEIGHT="40"/></TextLine>
<TextLine><String CONTENT="Falls." HPOS="100" VPOS="220" WIDTH="120" HEIGHT="40"/></TextLine>
</TextBlock></PrintSpace></Page></Layout></alto>"""

HOCR = b"""<html><body><div class="ocr_page" title="bbox 0 0 600 400">
<span class="ocr_line" title="bbox 10 10 300 40"><span class="ocrx_word" title="bbox 10 10 90 40; x_wconf 90">Students</span>
<span class="ocrx_word" title="bbox 100 10 200 40">gathered</span></span></div></body></html>"""


def test_parse_alto_and_scale_to_canvas():
    page = ocr.parse("p1.xml", ALTO)
    assert page.kind == "alto" and (page.width, page.height) == (1200, 800)
    assert page.text() == "The Cedar River\nflooded, Cedar\nFalls."
    w = page.scaled(600, 400).lines[0][1]
    assert (w.text, w.x, w.y, w.w, w.h) == ("Cedar", 100, 50, 60, 20)


def test_parse_hocr_and_reject_other_xml():
    page = ocr.parse("p1.hocr", HOCR)
    assert page.kind == "hocr" and page.lines[0][1].text == "gathered" and page.lines[0][1].x == 100
    assert ocr.parse("mets.xml", b"<mets/>") is None
    assert ocr.parse("p1.tif", ALTO) is None


def f(co, name):
    return SourceFile(co, name, 1, {}, "Access", None)


def test_pair_by_content_object_then_stem_then_order():
    images = [f("co1", "p0001.tif"), f("co2", "p0002.tif")]
    assert ocr.pair(images, [f("co1", "x.xml"), f("co2", "y.xml")]) == {0: f("co1", "x.xml"), 1: f("co2", "y.xml")}
    by_stem = ocr.pair(images, [f("o9", "p0002_alto.xml"), f("o8", "p0001.xml")])
    assert by_stem[0].filename == "p0001.xml" and by_stem[1].filename == "p0002_alto.xml"
    in_order = ocr.pair(images, [f("a", "b.xml"), f("c", "a.xml")])
    assert in_order[0].filename == "a.xml"
    assert ocr.pair(images, [f("a", "z.xml")]) == {}                   # one file for two pages: no guess


@pytest.fixture
def index():
    page = ocr.parse("p1.xml", ALTO).scaled(600, 400)
    return search.build_index("https://iiif.example.edu/manifests/u1.json",
                              [("https://iiif.example.edu/manifests/u1.json/canvas/1", page)])


def test_find_words_and_phrases(index):
    hits, total = search.find(index, "cedar")
    assert total == 2 and hits[0]["boxes"] == ["100,50,60,20"]
    assert hits[0]["before"] == "The" and hits[0]["after"].startswith("River flooded,")
    hits, total = search.find(index, "Flooded Cedar")                 # case and punctuation ignored
    assert total == 1 and hits[0]["exact"] == "flooded, Cedar" and hits[0]["boxes"] == ["50,80,150,20"]
    hits, _ = search.find(index, "cedar falls")                       # a phrase across two lines: two boxes
    assert hits[0]["boxes"] == ["140,80,60,20", "50,110,60,20"]
    assert search.find(index, "   ") == ([], 0)
    assert search.find(index, "Mississippi") == ([], 0)


def test_responses_v2_and_v1(index):
    hits, total = search.find(index, "cedar")
    sid = "https://iiif.example.edu/search/2/u1"
    v2 = search.response_v2(sid, "cedar", hits)
    assert v2["@context"] == search.SEARCH2_CONTEXT and v2["type"] == "AnnotationPage"
    assert v2["id"] == sid + "?q=cedar"
    assert v2["items"][0]["motivation"] == "highlighting"
    assert v2["items"][0]["target"] == "https://iiif.example.edu/manifests/u1.json/canvas/1#xywh=100,50,60,20"
    selector = v2["annotations"][0]["items"][0]["target"]["selector"][0]
    assert selector["type"] == "TextQuoteSelector" and selector["exact"] == "Cedar" and selector["prefix"] == "The "
    v1 = search.response_v1(sid.replace("/2/", "/1/"), "cedar", hits, total)
    assert v1["within"]["total"] == 2 and v1["resources"][0]["on"].endswith("#xywh=100,50,60,20")
    assert v1["hits"][0]["match"] == "Cedar" and v1["hits"][0]["annotations"] == [v1["resources"][0]["@id"]]


def test_annotation_page_has_line_text(index):
    page = ocr.parse("p1.xml", ALTO).scaled(600, 400)
    ap = search.annotation_page("https://x/text/u1/0001.json", "https://x/canvas/1", page)
    assert [a["body"]["value"] for a in ap["items"]] == ["The Cedar River", "flooded, Cedar", "Falls."]
    assert ap["items"][0]["motivation"] == "supplementing"
    assert ap["items"][0]["target"] == "https://x/canvas/1#xywh=50,50,175,20"


class DictStore:
    def __init__(self, data):
        self.data = data

    def get_json(self, key):
        return self.data.get(key)


def event(version="2", ref="0f8e6a2c-1111-4222-8333-444455556666", q="cedar"):
    return {"pathParameters": {"version": version, "ref": ref}, "queryStringParameters": {"q": q} if q else None}


def test_search_lambda(index):
    s = Settings(public_base_url="https://iiif.example.edu")
    ref = "0f8e6a2c-1111-4222-8333-444455556666"
    store = DictStore({s.search_index_key(ref): index})
    search._cache.clear()
    ok = search.handle(event(), store, s)
    assert ok["statusCode"] == 200 and ok["headers"]["Access-Control-Allow-Origin"] == "*"
    body = json.loads(ok["body"])
    assert body["id"] == f"https://iiif.example.edu/search/2/{ref}?q=cedar" and len(body["items"]) == 2
    assert json.loads(search.handle(event(version="1"), store, s)["body"])["within"]["total"] == 2
    assert search.handle(event(q=None), store, s)["statusCode"] == 400
    assert search.handle(event(version="3"), store, s)["statusCode"] == 404
    assert search.handle(event(ref="../etc/passwd"), store, s)["statusCode"] == 404
    search._cache.clear()
    assert search.handle(event(), DictStore({}), s)["statusCode"] == 404


@pytest.fixture
def search_settings():
    return Settings(public_base_url="https://iiif.example.edu/", content_search=True)


def test_converter_publishes_page_text_and_search(repo, store, search_settings, tmp_path):
    img = make_image(tmp_path / "p1.tif", 600, 400)
    repo.add("folder", "F1").add("asset", "u1", parent="F1", files=[("p1.tif", img)], meta={"title": "Flood"})
    repo.ocr_map["u1"] = [("p1.xml", ALTO)]
    r = process("u1", repo, store, search_settings)
    assert r.status == "published"
    m = store.get_json(search_settings.manifest_key("u1"))
    assert m["service"][0] == {"id": "https://iiif.example.edu/search/2/u1", "type": "SearchService2"}
    assert m["service"][1]["@type"] == "SearchService1"
    canvas = m["items"][0]
    assert canvas["annotations"] == [{"id": "https://iiif.example.edu/text/u1/0001.json", "type": "AnnotationPage"}]
    assert canvas["seeAlso"][0]["id"] == "https://iiif.example.edu/text/u1/0001.xml"
    assert canvas["seeAlso"][0]["profile"] == "http://www.loc.gov/standards/alto/"
    text = store.get_json("text/u1/0001.json")
    assert text["items"][0]["body"]["value"] == "The Cedar River"
    assert (store.public / "text/u1/0001.xml").read_bytes() == ALTO
    idx = store.get_json(search_settings.search_index_key("u1"))
    assert search.find(idx, "cedar river")[1] == 1

    # New OCR rewrites the manifest and text without converting the image again.
    downloads = repo.downloads
    repo.ocr_map["u1"] = [("p1.xml", ALTO.replace(b"River", b"Valley"))]
    assert process("u1", repo, store, search_settings).status == "published"
    assert repo.downloads == downloads
    assert search.find(store.get_json(search_settings.search_index_key("u1")), "valley")[1] == 1

    withdraw("u1", store, search_settings, "test")
    assert store.get_json(search_settings.search_index_key("u1")) is None
    assert not (store.public / "text/u1").exists()


def test_converter_without_ocr_or_with_search_off(repo, store, settings, search_settings, tmp_path):
    img = make_image(tmp_path / "p1.tif", 600, 400)
    repo.add("asset", "u2", files=[("p1.tif", img)])
    process("u2", repo, store, search_settings)
    m = store.get_json(search_settings.manifest_key("u2"))
    assert "service" not in m and "annotations" not in m["items"][0]
    repo.add("asset", "u3", files=[("p1.tif", img)])
    repo.ocr_map["u3"] = [("p1.xml", ALTO)]
    process("u3", repo, store, settings)                               # content_search off (the default)
    assert "service" not in store.get_json(settings.manifest_key("u3"))
    assert not (store.public / "text/u3").exists()
