"""IIIF Content Search: find words in a manuscript or printed item and highlight them on its pages.

The converter stores one small word index per item (search/<uuid>.json in the public bucket, not
served to the public directly). The search Lambda answers

    GET /search/2/<uuid>?q=words    IIIF Content Search 2.0 (Presentation 3 viewers)
    GET /search/1/<uuid>?q=words    IIIF Content Search 1.0 (Mirador 3, Universal Viewer)

with an annotation for each match, targeting the page and the box around the words. Matching is
case-insensitive, ignores punctuation at the ends of words, and treats several words as a phrase.

The same OCR also becomes "supplementing" annotations: the text of each line, placed on the page,
so viewers can show the text beside the image and tools such as Recogito can read it.
"""
from __future__ import annotations

import json
import re
import time
import unicodedata
from urllib.parse import quote

from .ocr import Page

SEARCH2_CONTEXT = "http://iiif.io/api/search/2/context.json"
SEARCH1_CONTEXT = ["http://iiif.io/api/presentation/2/context.json", "http://iiif.io/api/search/1/context.json"]
MAX_HITS = 500
CONTEXT_WORDS = 6


def normalize(word: str) -> str:
    word = unicodedata.normalize("NFKD", word.casefold())
    word = "".join(c for c in word if not unicodedata.combining(c))
    return re.sub(r"^\W+|\W+$", "", word)


def build_index(manifest_id: str, canvases: list[tuple[str, Page]]) -> dict:
    """canvases: (canvas id, page in canvas pixels). Words as [text, x, y, w, h], line by line."""
    return {
        "version": 1,
        "manifest": manifest_id,
        "canvases": [{"id": cid, "lines": [[[w.text, int(w.x), int(w.y), int(w.w), int(w.h)] for w in line]
                                           for line in page.lines]}
                     for cid, page in canvases],
    }


def _box(words: list) -> str:
    x0 = min(w[1] for w in words)
    y0 = min(w[2] for w in words)
    x1 = max(w[1] + w[3] for w in words)
    y1 = max(w[2] + w[4] for w in words)
    return f"{x0},{y0},{x1 - x0},{y1 - y0}"


def find(index: dict, query: str, limit: int = MAX_HITS) -> tuple[list[dict], int]:
    """Matches as {canvas, boxes (one per line the match spans), exact, before, after}, and the total."""
    terms = [t for t in (normalize(x) for x in query.split()) if t]
    if not terms:
        return [], 0
    hits, total = [], 0
    for canvas in index.get("canvases", []):
        flat = [(li, w) for li, line in enumerate(canvas["lines"]) for w in line]
        norm = [normalize(w[0]) for _, w in flat]
        for i in range(len(flat) - len(terms) + 1):
            if norm[i:i + len(terms)] != terms:
                continue
            total += 1
            if len(hits) >= limit:
                continue
            matched = flat[i:i + len(terms)]
            by_line: dict[int, list] = {}
            for li, w in matched:
                by_line.setdefault(li, []).append(w)
            hits.append({
                "canvas": canvas["id"],
                "boxes": [_box(ws) for ws in by_line.values()],
                "exact": " ".join(w[0] for _, w in matched),
                "before": " ".join(w[0] for _, w in flat[max(0, i - CONTEXT_WORDS):i]),
                "after": " ".join(w[0] for _, w in flat[i + len(terms):i + len(terms) + CONTEXT_WORDS]),
            })
    return hits, total


def response_v2(service_id: str, query: str, hits: list[dict]) -> dict:
    items, context = [], []
    for n, hit in enumerate(hits, 1):
        ids = []
        for b, box in enumerate(hit["boxes"], 1):
            aid = f"{service_id}/match/{n}" + (f"-{b}" if len(hit["boxes"]) > 1 else "")
            ids.append(aid)
            items.append({"id": aid, "type": "Annotation", "motivation": "highlighting",
                          "target": f"{hit['canvas']}#xywh={box}"})
        selector = {"type": "TextQuoteSelector", "exact": hit["exact"]}
        if hit["before"]:
            selector["prefix"] = hit["before"] + " "
        if hit["after"]:
            selector["suffix"] = " " + hit["after"]
        for aid in ids:
            context.append({"id": f"{aid}/context", "type": "Annotation", "motivation": "contextualizing",
                            "target": {"type": "SpecificResource", "source": aid, "selector": [selector]}})
    page = {"@context": SEARCH2_CONTEXT, "id": f"{service_id}?q={quote(query)}", "type": "AnnotationPage",
            "items": items}
    if context:
        page["annotations"] = [{"type": "AnnotationPage", "items": context}]
    return page


def response_v1(service_id: str, query: str, hits: list[dict], total: int) -> dict:
    resources, hit_list = [], []
    for n, hit in enumerate(hits, 1):
        ids = []
        for b, box in enumerate(hit["boxes"], 1):
            aid = f"{service_id}/match/{n}" + (f"-{b}" if len(hit["boxes"]) > 1 else "")
            ids.append(aid)
            resources.append({"@id": aid, "@type": "oa:Annotation", "motivation": "sc:painting",
                              "resource": {"@type": "cnt:ContentAsText", "chars": hit["exact"]},
                              "on": f"{hit['canvas']}#xywh={box}"})
        hit_list.append({"@type": "search:Hit", "annotations": ids, "match": hit["exact"],
                         "before": hit["before"], "after": hit["after"]})
    return {"@context": SEARCH1_CONTEXT, "@id": f"{service_id}?q={quote(query)}", "@type": "sc:AnnotationList",
            "within": {"@type": "sc:Layer", "total": total}, "resources": resources, "hits": hit_list}


def services(search_base: str, ref: str) -> list[dict]:
    """The manifest's search services, both versions, so older and newer viewers can search."""
    return [{"id": f"{search_base}/2/{ref}", "type": "SearchService2"},
            {"@id": f"{search_base}/1/{ref}", "@type": "SearchService1",
             "profile": "http://iiif.io/api/search/1/search"}]


def annotation_page(page_id: str, canvas_id: str, page: Page, language: str = "en") -> dict:
    """The page's text as one supplementing annotation per line, placed on the canvas."""
    items = []
    for n, line in enumerate(page.lines, 1):
        if not line:
            continue
        box = _box([[w.text, int(w.x), int(w.y), int(w.w), int(w.h)] for w in line])
        items.append({"id": f"{page_id}#line-{n}", "type": "Annotation", "motivation": "supplementing",
                      "body": {"type": "TextualBody", "value": " ".join(w.text for w in line),
                               "format": "text/plain", "language": language},
                      "target": f"{canvas_id}#xywh={box}"})
    return {"@context": "http://iiif.io/api/presentation/3/context.json", "id": page_id, "type": "AnnotationPage",
            "items": items}


# ------------------------------------------------------------------------------- the Lambda
UUID = re.compile(r"^[0-9a-fA-F-]{8,64}$")
_cache: dict[str, tuple[float, dict | None]] = {}
CACHE_SECONDS = 300


def _response(status: int, body: dict) -> dict:
    return {"statusCode": status,
            "headers": {"Content-Type": "application/json", "Access-Control-Allow-Origin": "*",
                        "Cache-Control": "public, max-age=300" if status == 200 else "no-store"},
            "body": json.dumps(body, ensure_ascii=False)}


def handle(event: dict, store, settings) -> dict:
    """API Gateway (HTTP API) event -> a Search 1.0 or 2.0 response."""
    params = event.get("pathParameters") or {}
    version, ref = params.get("version"), params.get("ref", "")
    query = ((event.get("queryStringParameters") or {}).get("q") or "").strip()
    if version not in ("1", "2") or not UUID.match(ref):
        return _response(404, {"error": "not found"})
    if not query:
        return _response(400, {"error": "add ?q= with the words to find"})
    if len(query) > 200:
        return _response(400, {"error": "query too long"})
    now = time.monotonic()
    cached = _cache.get(ref)
    if cached and now - cached[0] < CACHE_SECONDS:
        index = cached[1]
    else:
        index = store.get_json(settings.search_index_key(ref))
        _cache[ref] = (now, index)
        if len(_cache) > 200:
            _cache.pop(next(iter(_cache)))
    if not index:
        return _response(404, {"error": "this item has no searchable text"})
    service_id = f"{settings.search_base}/{version}/{ref}"
    hits, total = find(index, query)
    body = response_v2(service_id, query, hits) if version == "2" else response_v1(service_id, query, hits, total)
    return _response(200, body)
