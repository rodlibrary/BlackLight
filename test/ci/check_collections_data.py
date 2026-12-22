"""CI check for the collections-as-data responses of the generated Blacklight app.

  python3 test/ci/check_collections_data.py search.json          # /catalog.json?q=flood
  python3 test/ci/check_collections_data.py --record record.json # /catalog/<sandbagging id>.json
  python3 test/ci/check_collections_data.py --csv results.csv    # /catalog.csv?q=flood

Exits non-zero with a message on the first problem.
"""
import csv
import json
import re
import sys

HTML = re.compile(r"<(a|p|span|br|div)\b", re.I)
NOC_US = "http://rightsstatements.org/vocab/NoC-US/1.0/"
SANDBAG = "preservica-a0000000-0000-4000-8000-000000000002"   # the demo record with a rights statement


def fail(msg):
    sys.exit(f"FAIL: {msg}")


def check_attributes(attrs, where):
    for name, field in attrs.items():
        if name == "title" and isinstance(field, str):
            continue
        value = field["attributes"]["value"]
        if not isinstance(value, list):
            fail(f"{where}: {name} is not a list: {value!r}")
        for v in value:
            if isinstance(v, str) and HTML.search(v):
                fail(f"{where}: {name} has HTML: {v!r}")


def check_search(path):
    data = json.load(open(path))["data"]
    if not data:
        fail("no search results")
    for doc in data:
        check_attributes(doc["attributes"], doc["id"])
    sandbag = next((d for d in data if d["id"] == SANDBAG), None)
    attrs = (sandbag or {}).get("attributes", {})
    if attrs.get("rights_uri_ssi", {}).get("attributes", {}).get("value") != [NOC_US]:
        fail(f"search result lacks the rights URI: {json.dumps(attrs)[:500]}")
    if attrs["rights_statement"]["attributes"]["value"] != ["No Copyright - United States"]:
        fail("search result lacks the rights statement name")
    print(f"ok: {len(data)} JSON results, plain values, rights included")


def check_record(path):
    doc = json.load(open(path))["data"]
    attrs = doc["attributes"]
    check_attributes(attrs, doc["id"])
    for name in ("rights_uri_ssi", "rights_statement", "identifier_ssim"):
        if name not in attrs:
            fail(f"record JSON lacks {name}: {sorted(attrs)}")
    print(f"ok: record JSON has {len(attrs)} fields, plain values")


def check_csv(path):
    rows = list(csv.DictReader(open(path, newline="", encoding="utf-8")))
    if not rows:
        fail("empty CSV")
    if list(rows[0])[:3] != ["id", "url", "title"]:
        fail(f"unexpected CSV header: {list(rows[0])}")
    sandbag = [r for r in rows if r["id"] == SANDBAG]
    if not sandbag or sandbag[0]["rights_statement"] != "No Copyright - United States":
        fail(f"CSV row lacks the rights statement: {sandbag}")
    if not sandbag[0]["url"].startswith("http"):
        fail("CSV url column is not a full link")
    print(f"ok: {len(rows)} CSV rows")


if __name__ == "__main__":
    args = sys.argv[1:]
    if args[0] == "--record":
        check_record(args[1])
    elif args[0] == "--csv":
        check_csv(args[1])
    else:
        check_search(args[0])
