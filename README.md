<p align="center">
  <strong>X Timeline Crawler</strong><br/>
  <sub>GraphQL-first timeline fetch · structured tweet models · vxTwitter fallback</sub>
</p>

<p align="center">
  <a href="https://www.python.org/downloads/"><img src="https://img.shields.io/badge/python-3.10+-3670A0?style=flat-square&logo=python&logoColor=fff" alt="Python"/></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-48a6b5?style=flat-square" alt="License"/></a>
</p>

---

## Overview

**x-timeline-crawler** is a small Python library that pulls **recent posts** from an X (Twitter) profile using the same **internal GraphQL** endpoints the web app loads — without Playwright or headless browsers.

It is built for **clarity and resilience**:

| Capability | What it does |
|------------|----------------|
| **Dynamic GraphQL IDs** | Loads `main.js`, extracts current `queryId` values for `UserByScreenName` / `UserTweets` (IDs change when X ships new bundles). |
| **Rich parsing** | Handles wrappers (`TweetWithVisibilityResults`), **long-form note tweets**, quoted tweets, photos, videos/GIF thumbnails, and strips `t.co` noise. |
| **Truncation repair** | If the REST payload still looks clipped, optionally resolves full text via **vxTwitter** single-tweet metadata. |
| **Rate-limit escape hatch** | On HTTP `420` / `429`, falls back to **`api.vxtwitter.com/{user}`** so your pipeline keeps moving (subject to that service’s availability). |

---

## Architecture

```mermaid
flowchart LR
    subgraph bootstrap [Bootstrap]
        HTML[Profile HTML]
        JS[main.js bundle]
        HTML --> JS
        JS --> QID[queryId map]
    end
    subgraph api [Primary path]
        UID[UserByScreenName]
        TW[UserTweets GraphQL]
        QID --> UID
        UID --> TW
        TW --> PARSE[Parse timeline JSON]
    end
    subgraph fallback [Fallback]
        VX[vxTwitter REST]
        TW -.->|420 / 429| VX
        PARSE -.->|truncated text| VX2[vx single tweet]
    end
    PARSE --> Tweets[List of Tweet models]
```

---

## Installation

```bash
git clone https://github.com/Soheilll-2006/x-timeline-crawler.git
cd x-timeline-crawler
pip install -e .
```

Requires **Python 3.10+** and **requests**.

---

## Credentials (browser session)

X does not offer these calls as a stable public API. You must supply **your own** session values (typically copied while logged in at `x.com`):

| Variable | Description |
|----------|-------------|
| `X_AUTHORIZATION` | `authorization` header value (starts with `Bearer …`) |
| `X_CSRF_TOKEN` | Same as cookie `ct0` |
| `X_AUTH_TOKEN` | Cookie `auth_token` |
| `X_CT0` | Cookie `ct0` |

Optional:

| Variable | Description |
|----------|-------------|
| `X_PAGE_AUTH_TOKEN` | Cookie used when fetching profile HTML (defaults to `X_AUTH_TOKEN`) |
| `X_PAGE_CT0` | Cookie pair for HTML fetch (defaults to `X_CT0`) |
| `X_GUEST_ID` | `guest_id` cookie for unauthenticated bootstrap requests |
| `X_USER_AGENT` | Override Chrome user-agent string |
| `VX_TEXT_CACHE_LIMIT` | LRU cap for vx tweet-text cache (default `2000`) |

Store them in a **local** `.env` file and export before running, or use your orchestrator’s secret manager — **never commit secrets.**

---

## Usage

### Python API

```python
import os
from x_timeline_crawler import XTimelineClient, load_auth_from_env

os.environ.setdefault("X_AUTHORIZATION", "Bearer …")
os.environ.setdefault("X_CSRF_TOKEN", "…")
os.environ.setdefault("X_AUTH_TOKEN", "…")
os.environ.setdefault("X_CT0", "…")

client = XTimelineClient(auth=load_auth_from_env())
tweets = client.fetch_recent("NASA", count=10)

for t in tweets:
    print(t.handle, t.text[:80], "…")
    print(t.to_dict())
```

### Command line

After installation:

```bash
export X_AUTHORIZATION="Bearer …"
export X_CSRF_TOKEN="…"
export X_AUTH_TOKEN="…"
export X_CT0="…"

python -m x_timeline_crawler NASA --count 10
python -m x_timeline_crawler NASA --json --quiet
```

Or use the console script:

```bash
x-timeline NASA --json
```

---

## Data model

Each row is a **`Tweet`** dataclass with:

- Identity: `tweet_id`, `name`, `handle`, `avatar_url`
- Content: `text`, `date`
- Media: `media_data` (`MediaItem`: `url`, `type`, optional `duration`), `media_urls`
- Quote tweet (optional): nested **`QuoteTweet`**
- Counters: replies, reposts, quotes, likes, views

Call **`Tweet.to_dict()`** for JSON-serializable output.

---

## Ethics & compliance

- Automating X may violate the **Terms of Service** or risk account restrictions.
- This project is intended for **personal tooling, research, and interoperability**.
- Respect robots/rate limits, do not redistribute sessions, and comply with applicable law.

---

## License

[MIT](LICENSE)
