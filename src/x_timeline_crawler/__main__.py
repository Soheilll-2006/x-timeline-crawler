"""CLI: ``python -m x_timeline_crawler screen_name``."""

from __future__ import annotations

import argparse
import json
import logging
import sys

from .auth import load_auth_from_env
from .client import XTimelineClient


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Fetch recent posts from an X (Twitter) profile (unofficial API).",
    )
    parser.add_argument(
        "screen_name",
        help="Profile handle without @ (e.g. NASA)",
    )
    parser.add_argument(
        "--count",
        type=int,
        default=10,
        help="Maximum tweets to request from GraphQL (default: 10)",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Print JSON array instead of a short text summary",
    )
    parser.add_argument(
        "-q",
        "--quiet",
        action="store_true",
        help="Suppress info logs",
    )
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.WARNING if args.quiet else logging.INFO,
        format="%(levelname)s %(message)s",
    )

    try:
        auth = load_auth_from_env()
    except OSError as e:
        print(str(e), file=sys.stderr)
        return 2

    client = XTimelineClient(auth=auth)
    tweets = client.fetch_recent(args.screen_name.lstrip("@"), count=args.count)

    if args.json:
        print(json.dumps([t.to_dict() for t in tweets], indent=2, ensure_ascii=False))
        return 0

    if not tweets:
        print("No tweets returned (check credentials, rate limits, or handle).", file=sys.stderr)
        return 1

    for t in tweets:
        text_preview = (t.text or "").replace("\n", " ")[:200]
        print(f"@{t.handle} · {t.tweet_id}")
        print(f"  {text_preview}")
        print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
