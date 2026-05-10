<p align="center">
  <img src="https://img.shields.io/badge/X-Timeline-000000?style=for-the-badge&logo=x&logoColor=white" alt="X" /><br/><br/>
  <strong>x-timeline-crawler</strong><br/>
  <sub>GraphQL timeline fetch · cookie-file sessions · snapshot & watch modes</sub>
</p>

<p align="center">
  <a href="https://www.python.org/downloads/"><img src="https://img.shields.io/badge/python-3.10+-3670A0?style=flat-square&logo=python&logoColor=fff" alt="Python"/></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-48a6b5?style=flat-square" alt="License"/></a>
</p>

---

## Two ways to work with it

| Mode | What it does | Typical use |
|------|----------------|-------------|
| **`fetch`** | Pull the **latest tweets once** per handle — clean snapshot for scripts or dashboards. | Cron job, one-off inspection, piping JSON downstream. |
| **`watch`** | **Poll in a loop** and print **only tweets you have not seen** (state file on disk, same idea as a news bot). | Long-running service, alerting, pipelines. |

Both modes share the same **session model**: either classic env vars **or** a **single text file** that mixes `KEY=value` lines with an exported **cookies.txt**.

---

## Session file (easiest day-to-day)

Put cookies + Bearer in **one UTF-8 text file** (see [`examples/session.example.txt`](examples/session.example.txt)):

1. Log in to [x.com](https://x.com) → **F12** → **Network** → trigger any request to `api.x.com` or `x.com/i/api/…`
2. Copy the **`authorization`** request header (must look like `Bearer …`)
3. **Application → Cookies** for `x.com` → copy **`auth_token`** and **`ct0`**

Minimal file:

```ini
AUTHORIZATION=Bearer AAAAAAAAAAAAAAAA…
AUTH_TOKEN=your_auth_token_cookie
CT0=your_ct0_cookie
```

Supported formats in the **same file**:

- **`KEY=value`** lines (`AUTHORIZATION`, `AUTH_TOKEN`, `CT0`, optional `GUEST_ID`, `USER_AGENT`)
- **Netscape `cookies.txt`** (extension “Get cookies.txt LOCALLY”, etc.)
- **JSON** cookie dumps `[{"name":"auth_token","value":"…","domain":".x.com"}]`

Then:

```bash
export X_SESSION_FILE=/path/to/session.txt   # optional default
x-timeline fetch NASA -c /path/to/session.txt
```

Environment variables **override** the file for the same keys (handy to rotate only the Bearer): use `--no-env-override` to force **file-only**.

| Variable | Role |
|----------|------|
| `X_SESSION_FILE` | Default session file if `-c` is omitted |
| `X_AUTHORIZATION` | Overrides `AUTHORIZATION` in file |
| `X_AUTH_TOKEN` / `X_CT0` | Override cookies |
| `VX_TEXT_CACHE_LIMIT` | LRU cap for vx full-text helper (default `2000`) |

---

## Install

```bash
git clone https://github.com/Soheilll-2006/x-timeline-crawler.git
cd x-timeline-crawler
pip install -e .
```

Requires **Python 3.10+** and **requests**.

---

## CLI

Global idea:

```bash
x-timeline fetch  HANDLE [HANDLE …]  [-c session.txt] [-n COUNT] [--json]
x-timeline watch  HANDLE [HANDLE …]  [-c session.txt] [-i SECONDS] [--json-lines]
```

**Shorthand:** the first command can be omitted — these are equivalent:

```bash
x-timeline fetch NASA -n 10
x-timeline NASA -n 10
```

### Fetch (snapshot)

```bash
x-timeline fetch NASA CNN -c session.txt -n 20
x-timeline fetch NASA --json > tweets.json
```

### Watch (news-bot style)

```bash
x-timeline watch NASA elonmusk -c session.txt -i 120 --json-lines
```

- **`--state PATH`** — JSON file of seen tweet ids (default: `./.x_timeline_seen.json`)
- **`--no-persist`** — keep seen ids **in RAM only** (nothing written to disk)
- **`--emit-first`** — also print tweets during the **first** poll (default: first pass only **records** ids so you do not spam history)
- **`--json-lines`** — stdout is **one JSON object per line** for easy piping (`jq`, log shippers, etc.)

---

## Python API

```python
from pathlib import Path
from x_timeline_crawler import XTimelineClient, load_auth, run_watch

auth = load_auth(cookie_file=Path("session.txt"))
client = XTimelineClient(auth=auth)

for t in client.fetch_recent("NASA", count=15):
    print(t.tweet_id, t.text[:80])

run_watch(
    ["NASA", "CNNbrk"],
    client=client,
    interval_sec=90.0,
    state_path=".x_timeline_seen.json",
    emit_on_first_cycle=False,
)
```

---

## How it works (short)

```mermaid
flowchart LR
  A[Session file / env] --> B[XTimelineClient]
  B --> C[Discover queryId from main.js]
  C --> D[UserTweets GraphQL]
  D --> E[Parse tweets + quotes + media]
  D -.->|420 / 429| F[vxTwitter list API]
  E --> G[Optional vx single-tweet for long text]
```

---

## Ethics

Automating X may violate **Terms of Service** or risk account limits. Use responsibly, respect rate limits, and comply with applicable law. This project is for **personal tooling and education**.

---

## License

[MIT](LICENSE)
