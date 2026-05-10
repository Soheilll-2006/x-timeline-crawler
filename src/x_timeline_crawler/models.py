from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class MediaItem:
    """Photo or video thumbnail URL with optional duration label."""

    url: str
    type: str  # "photo" | "video"
    duration: str = ""


@dataclass
class QuoteTweet:
    """Embedded quote tweet (when present)."""

    tweet_id: str
    name: str
    handle: str
    avatar_url: str
    date_str: str
    text: str
    media_data: list[MediaItem] = field(default_factory=list)
    media_urls: list[str] = field(default_factory=list)


@dataclass
class Tweet:
    """Normalized tweet from GraphQL or vx fallback."""

    tweet_id: str
    name: str
    handle: str
    avatar_url: str
    text: str
    date: str
    media_data: list[MediaItem] = field(default_factory=list)
    media_urls: list[str] = field(default_factory=list)
    quote: QuoteTweet | None = None
    reply_count: int = 0
    retweet_count: int = 0
    quote_count: int = 0
    like_count: int = 0
    view_count: int | str = 0

    def to_dict(self) -> dict[str, Any]:
        """JSON-serializable representation."""
        return {
            "tweet_id": self.tweet_id,
            "name": self.name,
            "handle": self.handle,
            "avatar_url": self.avatar_url,
            "text": self.text,
            "date": self.date,
            "media_data": [
                {"url": m.url, "type": m.type, "duration": m.duration} for m in self.media_data
            ],
            "media_urls": list(self.media_urls),
            "quote": None
            if not self.quote
            else {
                "tweet_id": self.quote.tweet_id,
                "name": self.quote.name,
                "handle": self.quote.handle,
                "avatar_url": self.quote.avatar_url,
                "date_str": self.quote.date_str,
                "text": self.quote.text,
                "media_data": [
                    {"url": m.url, "type": m.type, "duration": m.duration}
                    for m in self.quote.media_data
                ],
                "media_urls": list(self.quote.media_urls),
            },
            "reply_count": self.reply_count,
            "retweet_count": self.retweet_count,
            "quote_count": self.quote_count,
            "like_count": self.like_count,
            "view_count": self.view_count,
        }
