"""python -m corpus: text datasets from Preservica collections.

  python -m corpus inspect FOLDER_REF [--sample 20]
      What OCR the collection has: file types and which items have text. Changes nothing.

  python -m corpus build FOLDER_REF --out datasets/ [--site-url URL] [--version 1.0] [--zip]
      Writes the dataset folder (texts/, metadata.csv, README.txt, CITATION.cff, SHA256SUMS) and,
      with --zip, the zip. Only items with an open rights statement unless --all-rights.

  python -m corpus zenodo DATASET_FOLDER --title "..." [--version 1.0] [--sandbox]
      Creates a Zenodo draft with a reserved DOI, writes the DOI into the dataset, zips and uploads
      it. A person reviews and publishes the draft on Zenodo.

Preservica credentials: PRESERVICA_USERNAME, PRESERVICA_PASSWORD, PRESERVICA_SERVER, PRESERVICA_TENANT
(the catalog's read-only service account). Zenodo: ZENODO_TOKEN. Never put these in a file.
"""
from __future__ import annotations

import argparse
import logging
import sys
from collections import Counter
from pathlib import Path

from . import package, zenodo
from .preservica import PreservicaSource, entity_api_from_env
from .text import PREFERENCE


def main(argv: list[str] | None = None, api=None) -> int:
    p = argparse.ArgumentParser(prog="python -m corpus", description=__doc__.split("\n")[0])
    sub = p.add_subparsers(dest="command", required=True)

    i = sub.add_parser("inspect", help="report what OCR a collection has")
    i.add_argument("folder")
    i.add_argument("--sample", type=int, default=20, help="items to look at (0 = all)")

    b = sub.add_parser("build", help="build a dataset folder")
    b.add_argument("folder")
    b.add_argument("--out", type=Path, required=True)
    b.add_argument("--site-url", default="", help="Digital Collections address, for record links")
    b.add_argument("--version", default="1.0")
    b.add_argument("--title", default="")
    b.add_argument("--prefer", default=",".join(PREFERENCE), help="OCR kinds in order of preference")
    b.add_argument("--text-method", default="", help="how the text was made, if known (else detected)")
    b.add_argument("--all-rights", action="store_true", help="include every rights statement (after review)")
    b.add_argument("--no-ocr", action="store_true", help="leave the ALTO/hOCR files out")
    b.add_argument("--limit", type=int, default=None, help="stop after this many items (a trial run)")
    b.add_argument("--zip", action="store_true", help="also make the zip")

    z = sub.add_parser("zenodo", help="upload a dataset to Zenodo as a draft")
    z.add_argument("dataset", type=Path)
    z.add_argument("--title", required=True)
    z.add_argument("--version", default="1.0")
    z.add_argument("--collection-url", default="", help="the collection's page, linked as the source")
    z.add_argument("--sandbox", action="store_true", help="use sandbox.zenodo.org")
    z.add_argument("--community", default=None,
                   help="Zenodo community (default: rod-library on live Zenodo, none on the sandbox; '' for none)")

    for parser in (i, b):
        parser.add_argument("--public-tags", default="open", help="comma-separated public security tags")
    p.add_argument("-v", "--verbose", action="store_true")
    args = p.parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO, format="%(levelname)s %(message)s")

    if args.command == "zenodo":
        result = zenodo.draft(args.dataset, title=args.title, version=args.version, sandbox=args.sandbox,
                              collection_url=args.collection_url, community=args.community)
        print(f"Draft created: {result['review_url']}\n  reserved DOI: {result['doi'] or '(none)'}\n"
              f"  uploaded: {result['zip']}\nReview it on Zenodo and press Publish to make the DOI live.")
        return 0

    source = PreservicaSource(api or entity_api_from_env(), public_tags=args.public_tags.split(","))

    if args.command == "inspect":
        types: Counter = Counter()
        with_ocr = 0
        n = 0
        for item in source.walk(args.folder, limit=args.sample or None):
            n += 1
            types.update(item.file_types)
            kinds = sorted({f.filename.rsplit(".", 1)[-1].lower() for f in item.files})
            with_ocr += bool(item.files)
            print(f"{item.ref}  {item.title[:60]!r}  OCR candidates: {', '.join(kinds) or 'none'}")
        print(f"\n{n} items looked at; {with_ocr} have .txt/.xml/.hocr files; {len(source.skipped)} skipped as not public")
        print("File types: " + ", ".join(f"{s} {c}" for s, c in types.most_common()))
        return 0

    opts = package.Options(folder=args.folder, out=args.out, site_url=args.site_url, version=args.version,
                           title=args.title, prefer=tuple(k.strip() for k in args.prefer.split(",") if k.strip()),
                           keep_ocr=not args.no_ocr, all_rights=args.all_rights, limit=args.limit,
                           text_method=args.text_method)
    result = package.build(source, opts)
    print(package.report(result))
    if args.zip:
        print(f"  zip: {package.make_zip(result.folder, args.version)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
