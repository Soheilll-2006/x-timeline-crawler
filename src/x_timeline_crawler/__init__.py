"""Fetch public X (Twitter) timelines via unofficial GraphQL + vx fallback."""

from .auth import XAuth, load_auth, load_auth_from_env
from .client import XTimelineClient
from .models import MediaItem, QuoteTweet, Tweet
from .watch import run_watch

__all__ = [
    "XAuth",
    "XTimelineClient",
    "Tweet",
    "QuoteTweet",
    "MediaItem",
    "load_auth",
    "load_auth_from_env",
    "run_watch",
]

__version__ = "0.2.1"
