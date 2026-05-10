"""CLI entry: ``x-timeline`` or ``python -m x_timeline_crawler``."""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

from .auth import load_auth
from .client import XTimelineClient
from .models import Tweet
from .watch import run_watch


def _session_args(p: argparse.ArgumentParser) -> None:
    p.add_argument(
        "--cookies",
        "-c",
        type=Path,
        metavar="FILE",
        help="Session file (Netscape export, JSON cookies, or AUTHORIZATION=/AUTH_TOKEN=/CT0= lines). "
        "Alternative: set X_SESSION_FILE.",
    )
    p.add_argument(
        "--no-env-override",
        action="store_true",
        help="Use only the session file — do not merge environment variables.",
    )


def main() -> int:
    # Backward compatibility: ``x-timeline NASA`` → ``x-timeline fetch NASA``
    if len(sys.argv) > 1:
        a = sys.argv[1]
        if not a.startswith("-") and a not in ("fetch", "watch"):
            sys.argv.insert(1, "fetch")

    parser = argparse.ArgumentParser(
        prog="x-timeline",
        description="X (Twitter) timelines — snapshot or watch for new tweets.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Quick start:
  x-timeline fetch NASA -c session.txt
  x-timeline watch NASA CNN -c session.txt -i 120 --json-lines

Session file + env: env vars override the file for the same keys (Bearer rotation).
        """.strip(),
    )
    sub = parser.add_subparsers(dest="command", required=True)

    fetch_p = sub.add_parser(
        "fetch",
        help="Fetch latest tweets once per handle (snapshot).",
    )
    _session_args(fetch_p)
    fetch_p.add_argument(
        "handles",
        nargs="+",
        metavar="HANDLE",
        help="Screen name(s), without @",
    )
    fetch_p.add_argument(
        "--count",
        "-n",
        type=int,
        default=15,
        metavar="N",
        help="Max tweets requested per handle (default: 15)",
    )
    fetch_p.add_argument("--json", action="store_true", help="Single JSON array output")
    fetch_p.add_argument("-q", "--quiet", action="store_true")

    watch_p = sub.add_parser(
        "watch",
        help="Poll forever; emit only tweets not seen before (news-bot style).",
    )
    _session_args(watch_p)
    watch_p.add_argument(
        "handles",
        nargs="+",
        metavar="HANDLE",
        help="Accounts to monitor",
    )
    watch_p.add_argument(
        "--interval",
        "-i",
        type=float,
        default=90.0,
        metavar="SEC",
        help="Seconds between full polling rounds (default: 90)",
    )
    watch_p.add_argument(
        "--count",
        "-n",
        type=int,
        default=15,
        metavar="N",
        help="Tweets pulled per handle each round (default: 15)",
    )
    watch_p.add_argument(
        "--state",
        type=Path,
        default=None,
        metavar="PATH",
        help="Seen tweet ids JSON (default: .x_timeline_seen.json)",
    )
    watch_p.add_argument(
        "--no-persist",
        action="store_true",
        help="Do not write seen ids to disk",
    )
    watch_p.add_argument(
        "--emit-first",
        action="store_true",
        help="Emit during first poll (disable silent cold start)",
    )
    watch_p.add_argument(
        "--json-lines",
        action="store_true",
        help="One JSON object per line for each new tweet",
    )
    watch_p.add_argument("-q", "--quiet", action="store_true")

    args = parser.parse_args()

    logging.basicConfig(
        level=logging.WARNING if args.quiet else logging.INFO,
        format="%(levelname)s %(message)s",
    )

    cf = getattr(args, "cookies", None)
    use_env = not getattr(args, "no_env_override", False)

    try:
        auth = load_auth(cookie_file=cf, use_env=use_env)
    except OSError as e:
        print(str(e), file=sys.stderr)
        return 2

    client = XTimelineClient(auth=auth)

    if args.command == "fetch":
        all_rows: list[dict] = []
        any_ok = False
        for raw in args.handles:
            handle = raw.lstrip("@")
            tweets = client.fetch_recent(handle, count=args.count)
            if tweets:
                any_ok = True
            if args.json:
                all_rows.extend(t.to_dict() for t in tweets)
            else:
                print(f"\n━━ @{handle} · {len(tweets)} tweets ━━")
                for t in tweets:
                    preview = (t.text or "").replace("\n", " ")[:220]
                    print(f"  [{t.tweet_id}] {preview}\n")
        if args.json:
            print(json.dumps(all_rows, indent=2, ensure_ascii=False))
        return 0 if any_ok or args.json else 1

    if args.command == "watch":
        state: Path | str | None
        if args.no_persist:
            state = None
        elif args.state is not None:
            state = args.state
        else:
            state = Path(".x_timeline_seen.json")

        def on_tweet(tw: Tweet) -> None:
            if args.json_lines:
                print(json.dumps(tw.to_dict(), ensure_ascii=False), flush=True)
            else:
                preview = (tw.text or "").replace("\n", " ")[:160]
                print(f"\n● NEW @{tw.handle} · {tw.tweet_id}\n  {preview}\n", flush=True)

        run_watch(
            list(args.handles),
            client=client,
            interval_sec=args.interval,
            count=args.count,
            state_path=state,
            emit_on_first_cycle=args.emit_first,
            on_tweet=on_tweet,
        )
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
