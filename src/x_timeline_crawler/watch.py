"""Poll timelines and surface tweets that were not seen before (persistent state)."""

from __future__ import annotations

import json
import logging
import time
from collections import OrderedDict
from pathlib import Path
from typing import Callable

from x_timeline_crawler.client import XTimelineClient
from x_timeline_crawler.models import Tweet

logger = logging.getLogger(__name__)


class SeenStore:
    """Persist tweet ids on disk so restarts do not re-fire old posts."""

    def __init__(self, path: Path | None, *, max_ids: int = 12_000) -> None:
        self.path = path
        self.max_ids = max_ids
        self._ids: OrderedDict[str, None] = OrderedDict()
        self._load()

    def _load(self) -> None:
        if not self.path or not self.path.exists():
            return
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return
        ids = raw.get("ids") if isinstance(raw, dict) else None
        if not isinstance(ids, list):
            return
        for tid in ids:
            if isinstance(tid, str) and tid:
                self._ids[tid] = None

    def __contains__(self, tweet_id: str) -> bool:
        return tweet_id in self._ids

    def remember(self, tweet_id: str) -> None:
        if tweet_id in self._ids:
            self._ids.move_to_end(tweet_id)
            return
        self._ids[tweet_id] = None
        while len(self._ids) > self.max_ids:
            self._ids.popitem(last=False)

    def persist(self) -> None:
        if not self.path:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {"ids": list(self._ids.keys())}
        self.path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    def is_empty(self) -> bool:
        return len(self._ids) == 0


def run_watch(
    handles: list[str],
    *,
    client: XTimelineClient,
    interval_sec: float = 90.0,
    count: int = 15,
    state_path: Path | str | None = ".x_timeline_seen.json",
    emit_on_first_cycle: bool = False,
    on_tweet: Callable[[Tweet], None] | None = None,
) -> None:
    """
    Forever poll ``handles`` every ``interval_sec`` seconds.

    On the **first** full pass, if the seen-store starts empty, tweets are only
    recorded (no emission) unless ``emit_on_first_cycle`` is True — mirroring a
    typical news-bot \"cold start\".

    ``on_tweet`` defaults to logging a one-line preview.
    """
    path = Path(state_path) if state_path else None
    store = SeenStore(path)
    bootstrap = store.is_empty() and not emit_on_first_cycle

    def _default_emit(tw: Tweet) -> None:
        preview = (tw.text or "").replace("\n", " ")[:120]
        logger.info("NEW @%s %s — %s", tw.handle, tw.tweet_id, preview)

    emit = on_tweet or _default_emit

    normalized = [h.lstrip("@") for h in handles]

    logger.info(
        "Watch started for %s every %ss (state=%s, bootstrap_quiet=%s)",
        ", ".join(f"@{h}" for h in normalized),
        interval_sec,
        path or "memory-only",
        bootstrap,
    )

    while True:
        try:
            for handle in normalized:
                tweets = client.fetch_recent(handle, count=count)
                for tw in tweets:
                    if not tw.tweet_id:
                        continue
                    if tw.tweet_id in store:
                        continue
                    store.remember(tw.tweet_id)
                    if bootstrap:
                        continue
                    emit(tw)
            store.persist()
            if bootstrap:
                logger.info("Cold start complete — emitting new tweets from now on.")
                bootstrap = False
        except Exception:
            logger.exception("Watch iteration failed")
        time.sleep(max(5.0, float(interval_sec)))
