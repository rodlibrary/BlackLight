"""Omeka S exhibit links: invented sites and items shaped like the Omeka S REST API's JSON-LD."""
import importlib
import json

from ingest.core import Record, exhibit_values
from ingest.omeka import exhibits

harvest = importlib.import_module("ingest.preservica.harvest")

REF = "0b8b4d3e-1111-4c4c-9a9a-123456789abc"
REF2 = "5f2e9d10-2222-4d4d-8b8b-abcdefabcdef"
BASE = "https://exhibits.example.edu"

SITES = [
    {"o:id": 1, "o:slug": "flood-1952", "o:title": "Rising Waters: The 1952 Flood", "o:is_public": True},
    {"o:id": 2, "o:slug": "drafts", "o:title": "Staff drafts", "o:is_public": False},
    {"o:id": 3, "o:slug": "campus", "o:title": "Campus at 150", "o:is_public": True},
]
ITEMS = {
    1: [
        {"o:is_public": True, "dcterms:identifier": [{"type": "literal", "@value": REF.upper()}]},
        {"o:is_public": True, "dcterms:source": [
            {"type": "uri", "@id": f"https://uni.access.preservica.com/uncategorized/IO_{REF2}/"}]},
        {"o:is_public": False, "dcterms:identifier": [{"type": "literal", "@value": "aaaaaaaa-0000-0000-0000-000000000000"}]},
        {"o:is_public": True, "dcterms:identifier": [{"type": "literal", "@value": "ffffffff-0000-0000-0000-000000000000",
                                                       "is_public": False}]},
    ],
    2: [{"o:is_public": True, "dcterms:identifier": [{"type": "literal", "@value": REF}]}],
    3: [{"o:is_public": True, "dcterms:relation": [{"type": "uri", "@id": f"https://collections.example.edu/catalog/preservica-{REF}"}]},
        {"o:is_public": True, "dcterms:description": [{"type": "literal", "@value": REF2}]}],
}


def fake_fetch(resource, params):
    return SITES if resource == "sites" else ITEMS[params["site_id"]]


def test_index_maps_refs_to_public_exhibits_only():
    index = exhibits.build_index(BASE, fake_fetch)["exhibits"]
    assert index[REF] == [
        {"title": "Rising Waters: The 1952 Flood", "url": f"{BASE}/s/flood-1952"},
        {"title": "Campus at 150", "url": f"{BASE}/s/campus"},
    ]
    # Only the matching properties count (dcterms:description is ignored by default).
    assert index[REF2] == [{"title": "Rising Waters: The 1952 Flood", "url": f"{BASE}/s/flood-1952"}]
    # Private items, private values and private sites are never linked.
    assert set(index) == {REF, REF2}


def test_other_properties_can_be_chosen():
    index = exhibits.build_index(BASE, fake_fetch, ["dcterms:description"])["exhibits"]
    assert index == {REF2: [{"title": "Campus at 150", "url": f"{BASE}/s/campus"}]}


def test_exhibit_values_drop_unsafe_links():
    assert exhibit_values([
        {"title": "Rising Waters", "url": f"{BASE}/s/flood"},
        {"title": "Rising Waters", "url": f"{BASE}/s/flood"},
        {"title": "Bad", "url": "javascript:alert(1)"},
        {"title": "", "url": f"{BASE}/s/x"},
        {"title": "A|B", "url": f"{BASE}/s/ab"},
    ]) == [f"Rising Waters|{BASE}/s/flood", f"A/B|{BASE}/s/ab"]


def test_record_stores_exhibits():
    rec = Record(id="preservica-x", source="preservica", source_label="Preservica", title="T", resource_type=["text"],
                 exhibits=[{"title": "Rising Waters", "url": f"{BASE}/s/flood"}])
    assert rec.to_solr("run")["exhibit_ssim"] == [f"Rising Waters|{BASE}/s/flood"]


def test_harvest_reads_the_index(tmp_path):
    path = tmp_path / "exhibits.json"
    path.write_text(json.dumps({"exhibits": {REF.upper(): [{"title": "X", "url": f"{BASE}/s/x"}]}}))
    assert harvest.load_exhibit_links(str(path)) == {REF: [{"title": "X", "url": f"{BASE}/s/x"}]}
    assert harvest.load_exhibit_links("") == {}
    assert harvest.load_exhibit_links(str(tmp_path / "missing.json")) == {}
