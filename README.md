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

Both modes share one **session**: env vars and/or a **cookie file**. The library **auto-detects** format — no manual conversion.

---

## Session: Chrome extension (easiest)

1. Install **[Get cookies.txt LOCALLY](https://chromewebstore.google.com/detail/get-cookiestxt-locally/cclelndahbckbenkjhflpdbgdldlbecc)** (or any exporter that saves JSON or Netscape `cookies.txt`).
2. Stay logged in on **[x.com](https://x.com)** → click the extension → export **this site** as **JSON** *or* **TXT**.
3. Save the file (e.g. `x.com_cookies.json`). It already contains **`auth_token`** and **`ct0`** — recognized automatically.
4. Cookie exports **never** include the **`Bearer`** token X uses for `/i/api` calls. Add it **once**, using either:
   - **Environment:** `export X_AUTHORIZATION='Bearer …'` (good for Docker/systemd — no secrets in the JSON file), **or**
   - **Same file:** append lines at the bottom of the JSON file (yes, mixed JSON + text works — `AUTHORIZATION=` is parsed separately):

```ini
AUTHORIZATION=Bearer PASTE_FROM_DEVTOOLS_NETWORK
```

Copy **Bearer** from: **F12 → Network →** pick any **Fetch/XHR** to `api.x.com` or `x.com/i/api` → **Headers → Request Headers → `authorization`**.

Then run:

```bash
export X_AUTHORIZATION='Bearer …'   # optional if you pasted it into the file instead
x-timeline fetch NASA -c ~/Downloads/x.com_cookies.json
# or
export X_SESSION_FILE=~/Downloads/x.com_cookies.json
x-timeline NASA
```

Full template: [`examples/session.example.txt`](examples/session.example.txt).

### Formats detected in one file

| Format | Example |
|--------|---------|
| **Chrome JSON array** | `[{"domain":".x.com","name":"auth_token","value":"…"}, …]` |
| **Netscape `cookies.txt`** | Tab-separated lines from the same extension (**TXT** export) |
| **`KEY=value`** | `AUTHORIZATION=`, `AUTH_TOKEN=`, `CT0=`, `GUEST_ID=`, … |

Files named **`.json`** are parsed as JSON **first**. You can also save **`cookies.json` + paste `AUTHORIZATION=` lines after the closing `]`** in the same file — the parser extracts the JSON block and then reads the footer keys.

Any **`AUTHORIZATION=`** line or env overlay is merged after cookies are loaded.

### Environment variables

Same keys as before — **env overrides file** when both are set (rotate Bearer without editing JSON):

| Variable | Role |
|----------|------|
| `X_SESSION_FILE` | Default path if you omit `-c` |
| `X_AUTHORIZATION` | **Bearer** string (often used + JSON cookie file only) |
| `X_AUTH_TOKEN` / `X_CT0` | Override cookies from file |
| `X_CSRF_TOKEN` | Alias for `ct0` if you prefer |
| `VX_TEXT_CACHE_LIMIT` | LRU cap for vx full-text helper (default `2000`) |

Use **`--no-env-override`** on the CLI if the file must be used **without** merging env.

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
