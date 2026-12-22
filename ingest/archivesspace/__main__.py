"""Command line: python -m ingest.archivesspace --out ead/ [--since EPOCH] [--repo N]

Connection details come from environment variables, never from a file:
  ASPACE_API_URL     backend API, e.g. https://archivesspace.example.edu/api
  ASPACE_USERNAME    read-only API user
  ASPACE_PASSWORD
  ASPACE_REPO_ID     repository number (default 2), or pass --repo

Then index the files in the ArcLight app:
  REPOSITORY_ID=uni-scua bin/rails arclight:index_dir DIR=<out>
"""
from __future__ import annotations

import argparse
import logging
import os
import sys
from pathlib import Path

from .export import ArchivesSpaceClient, ExportError, export


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m ingest.archivesspace",
                                     description="Export published finding aids from ArchivesSpace as EAD.")
    parser.add_argument("--out", type=Path, required=True, help="directory for the EAD files")
    parser.add_argument("--repo", type=int, default=int(os.environ.get("ASPACE_REPO_ID", "2")),
                        help="ArchivesSpace repository number (default: ASPACE_REPO_ID or 2)")
    parser.add_argument("--since", type=int, default=None,
                        help="only resources changed since this Unix time (no withdrawals on incremental runs)")
    parser.add_argument("--delay", type=float, default=0.0, help="seconds to wait between finding aids")
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO, format="%(levelname)s %(message)s")

    missing = [n for n in ("ASPACE_API_URL", "ASPACE_USERNAME", "ASPACE_PASSWORD") if not os.environ.get(n)]
    if missing:
        print(f"Set these environment variables first: {', '.join(missing)}", file=sys.stderr)
        return 2

    client = ArchivesSpaceClient(os.environ["ASPACE_API_URL"], os.environ["ASPACE_USERNAME"],
                                 os.environ["ASPACE_PASSWORD"])
    try:
        result = export(client, args.repo, args.out, modified_since=args.since, delay=args.delay)
    except ExportError as exc:
        logging.error("%s; nothing was deleted", exc)
        return 1
    for reason in result.skipped:
        logging.info("skipped %s", reason)
    for warning in result.warnings:
        logging.warning(warning)
    logging.info("exported %d finding aids to %s; %d withdrawn", len(result.exported), args.out,
                 len(result.withdrawn))
    return 0


if __name__ == "__main__":
    sys.exit(main())
