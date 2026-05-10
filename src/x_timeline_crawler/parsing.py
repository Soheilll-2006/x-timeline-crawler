"""
GraphQL response parsing and vxTwitter JSON mapping.

Logic derived from production X timeline handling (note tweets, quotes, media).
"""

from __future__ import annotations

import logging
import re
from collections import OrderedDict
from x_timeline_crawler.models import MediaItem, QuoteTweet, Tweet

logger = logging.getLogger(__name__)

_VX_TEXT_CACHE_LIMIT = int(__import__("os").getenv("VX_TEXT_CACHE_LIMIT", "2000"))


def build_vx_text_cache() -> OrderedDict[str, str]:
    return OrderedDict()


def fetch_full_text_via_vx(
    tweet_id: str,
    cache: OrderedDict[str, str],
) -> str:
    """Resolve truncated text using vxTwitter single-tweet API."""
    import requests

    if not tweet_id:
        return ""
    if tweet_id in cache:
        cache.move_to_end(tweet_id)
        return cache[tweet_id]

    url = f"https://api.vxtwitter.com/Tweet/status/{tweet_id}"
    try:
        resp = requests.get(url, timeout=12)
        if resp.status_code == 200:
            data = resp.json()
            text = (data.get("text") or "").strip()
            if text:
                text = re.sub(r"https://t\.co/\w+", "", text).strip()
                cache[tweet_id] = text
                cache.move_to_end(tweet_id)
                if len(cache) > _VX_TEXT_CACHE_LIMIT:
                    cache.popitem(last=False)
                return text
    except Exception as e:
        logger.debug("vx single-tweet fallback failed for %s: %s", tweet_id, e)
    return ""


def unwrap_tweet_result(result_obj: dict) -> dict:
    if not isinstance(result_obj, dict):
        return {}

    cur = result_obj
    for _ in range(3):
        if not isinstance(cur, dict):
            break
        if cur.get("__typename") == "TweetWithVisibilityResults" and isinstance(
            cur.get("tweet"), dict
        ):
            cur = cur.get("tweet")
            continue
        if isinstance(cur.get("result"), dict) and cur.get("__typename") != "Tweet":
            cur = cur.get("result")
            continue
        if isinstance(cur.get("tweet"), dict) and cur.get("__typename") != "Tweet":
            cur = cur.get("tweet")
            continue
        break
    return cur if isinstance(cur, dict) else {}


def extract_note_text(tweet_obj: dict) -> str:
    if not isinstance(tweet_obj, dict):
        return ""
    return (
        tweet_obj.get("note_tweet", {})
        .get("note_tweet_results", {})
        .get("result", {})
        .get("text", "")
    ) or (
        tweet_obj.get("note_tweet_results", {})
        .get("result", {})
        .get("text", "")
    ) or ""


def extract_best_text(tweet_result: dict, legacy: dict) -> str:
    text_candidates = []

    tweet_obj = unwrap_tweet_result(tweet_result)
    note_text = extract_note_text(tweet_obj)
    if note_text:
        text_candidates.append(note_text)

    fallback_note = extract_note_text(tweet_result)
    if fallback_note:
        text_candidates.append(fallback_note)

    full_text = (legacy or {}).get("full_text", "")
    if full_text:
        text_candidates.append(full_text)

    text = max(text_candidates, key=len) if text_candidates else ""
    return re.sub(r"https://t\.co/\w+", "", text).strip()


def looks_truncated_text(
    text: str,
    raw_full_text: str = "",
    note_text: str = "",
) -> bool:
    if not text:
        return False
    stripped = text.strip()
    if stripped.endswith("…") or stripped.endswith("...") or stripped.endswith("…'"):
        return True
    if raw_full_text and re.search(r"https://t\.co/\w+\s*$", raw_full_text):
        if note_text and len(note_text.strip()) > len(stripped):
            return True
    return False


def pick_media_preview_url(media_obj: dict) -> str:
    if not isinstance(media_obj, dict):
        return ""

    media_type = media_obj.get("type", "")

    if media_type in ("video", "animated_gif"):
        thumb = media_obj.get("media_url_https") or media_obj.get("media_url")
        if thumb:
            return thumb

    return (
        media_obj.get("media_url_https")
        or media_obj.get("media_url")
        or media_obj.get("url")
        or ""
    )


def extract_media_data(legacy: dict) -> list[MediaItem]:
    if not isinstance(legacy, dict):
        return []

    media_items = legacy.get("extended_entities", {}).get("media", []) or legacy.get(
        "entities", {}
    ).get("media", [])
    out: list[MediaItem] = []

    for m in media_items:
        if not isinstance(m, dict):
            continue

        media_type = m.get("type", "photo")
        preview_url = pick_media_preview_url(m)
        if not preview_url:
            continue

        item_type = "video" if media_type == "animated_gif" else media_type
        duration = ""
        if media_type in ("video", "animated_gif"):
            duration_ms = m.get("video_info", {}).get("duration_millis")
            if duration_ms:
                total_sec = int(duration_ms / 1000)
                duration = f"{total_sec // 60}:{total_sec % 60:02d}"

        out.append(MediaItem(url=preview_url, type=item_type, duration=duration))

    return out


def parse_graphql_timeline(
    raw_response: dict,
    page: str,
    vx_cache: OrderedDict[str, str],
) -> list[Tweet]:
    tweets: list[Tweet] = []
    instructions = (
        raw_response.get("data", {})
        .get("user", {})
        .get("result", {})
        .get("timeline", {})
        .get("timeline", {})
        .get("instructions", [])
    )

    for instruction in instructions:
        for entry in instruction.get("entries", []):
            content = entry.get("content", {})
            item = content.get("itemContent", {})
            tweet_result = unwrap_tweet_result(
                item.get("tweet_results", {}).get("result", {})
            )
            legacy = tweet_result.get("legacy")
            if not legacy:
                continue

            full_text = legacy.get("full_text", "")
            if full_text.startswith("RT @"):
                continue

            core_obj = tweet_result.get("core", {}).get("user_results", {}).get("result", {})
            user_core = core_obj.get("core", {})
            user_avatar = core_obj.get("avatar", {})

            name = user_core.get("name", page)
            handle = user_core.get("screen_name", page)
            avatar_url = user_avatar.get("image_url", "")
            if avatar_url:
                avatar_url = avatar_url.replace("_normal.", "_400x400.")

            text_clean = extract_best_text(tweet_result, legacy)
            tweet_id = tweet_result.get("rest_id", legacy.get("id_str", ""))
            if looks_truncated_text(
                text_clean,
                raw_full_text=legacy.get("full_text", ""),
                note_text=extract_note_text(tweet_result),
            ):
                vx_text = fetch_full_text_via_vx(tweet_id, vx_cache)
                if len(vx_text) > len(text_clean):
                    text_clean = vx_text

            media_data = extract_media_data(legacy)
            media_urls = [m.url for m in media_data]

            quote_obj: QuoteTweet | None = None
            quoted_status = unwrap_tweet_result(
                tweet_result.get("quoted_status_result", {}).get("result", {})
            )
            if quoted_status:
                q_legacy = quoted_status.get("legacy")
                if q_legacy:
                    q_result = quoted_status.get("core", {}).get("user_results", {}).get(
                        "result", {}
                    )
                    q_core = q_result.get("core", {})
                    q_avatar = q_result.get("avatar", {})
                    q_media_data = extract_media_data(q_legacy)
                    q_media_urls = [m.url for m in q_media_data]
                    q_text = extract_best_text(quoted_status, q_legacy)
                    q_tweet_id = quoted_status.get("rest_id", q_legacy.get("id_str", ""))
                    if looks_truncated_text(
                        q_text,
                        raw_full_text=q_legacy.get("full_text", ""),
                        note_text=extract_note_text(quoted_status),
                    ):
                        vx_q = fetch_full_text_via_vx(q_tweet_id, vx_cache)
                        if len(vx_q) > len(q_text):
                            q_text = vx_q

                    quote_obj = QuoteTweet(
                        tweet_id=q_tweet_id,
                        name=q_core.get("name", "User"),
                        handle=q_core.get("screen_name", ""),
                        avatar_url=(q_avatar.get("image_url", "") or "").replace(
                            "_normal.", "_400x400."
                        ),
                        date_str=q_legacy.get("created_at", ""),
                        text=q_text,
                        media_data=q_media_data,
                        media_urls=q_media_urls,
                    )

            view_raw = tweet_result.get("views", {}).get("count") or legacy.get(
                "view_count", 0
            )

            tweets.append(
                Tweet(
                    tweet_id=tweet_id,
                    name=name,
                    handle=handle,
                    avatar_url=avatar_url,
                    text=text_clean,
                    date=legacy.get("created_at", ""),
                    media_data=media_data,
                    media_urls=media_urls,
                    quote=quote_obj,
                    reply_count=legacy.get("reply_count", 0),
                    retweet_count=legacy.get("retweet_count", 0),
                    quote_count=legacy.get("quote_count", 0),
                    like_count=legacy.get("favorite_count", 0),
                    view_count=view_raw,
                )
            )

    return tweets


def parse_vx_timeline(data: dict, default_screen_name: str) -> list[Tweet]:
    """Map vxtwitter.com/{user} JSON to ``Tweet`` models."""
    out: list[Tweet] = []
    for item in (data.get("tweets") or [])[:20]:
        if not isinstance(item, dict):
            continue

        text = (item.get("text") or "").strip()
        if not text or text.startswith("RT @"):
            continue

        media_data: list[MediaItem] = []
        for m in item.get("media_extended") or []:
            if not isinstance(m, dict):
                continue
            m_type = m.get("type") or "photo"
            if m_type == "video":
                media_data.append(
                    MediaItem(
                        url=m.get("thumbnail_url") or m.get("url") or "",
                        type="video",
                        duration=str(m.get("duration") or ""),
                    )
                )
            else:
                media_data.append(
                    MediaItem(url=m.get("url") or "", type="photo", duration="")
                )
        media_data = [x for x in media_data if x.url]

        quote_obj: QuoteTweet | None = None
        q = item.get("qrt")
        if isinstance(q, dict):
            q_text = (q.get("text") or "").strip()
            q_media_data: list[MediaItem] = []
            for qm in q.get("media_extended") or []:
                if not isinstance(qm, dict):
                    continue
                q_type = qm.get("type") or "photo"
                if q_type == "video":
                    q_media_data.append(
                        MediaItem(
                            url=qm.get("thumbnail_url") or qm.get("url") or "",
                            type="video",
                            duration=str(qm.get("duration") or ""),
                        )
                    )
                else:
                    q_media_data.append(
                        MediaItem(url=qm.get("url") or "", type="photo", duration="")
                    )
            q_media_data = [x for x in q_media_data if x.url]
            quote_obj = QuoteTweet(
                tweet_id=str(q.get("conversationID") or q.get("tweetID") or ""),
                name=q.get("user_name") or "User",
                handle=q.get("user_screen_name") or "",
                avatar_url=q.get("user_profile_image_url") or "",
                date_str=q.get("date") or "",
                text=q_text,
                media_data=q_media_data,
                media_urls=[mm.url for mm in q_media_data],
            )

        avatar_url = item.get("user_profile_image_url") or ""
        if avatar_url:
            avatar_url = avatar_url.replace("_normal.", "_400x400.")

        sn = item.get("user_screen_name") or default_screen_name

        out.append(
            Tweet(
                tweet_id=str(item.get("conversationID") or item.get("tweetID") or ""),
                name=item.get("user_name") or default_screen_name,
                handle=sn,
                avatar_url=avatar_url,
                text=text,
                date=item.get("date") or "",
                media_data=media_data,
                media_urls=[mm.url for mm in media_data],
                quote=quote_obj,
                reply_count=int(item.get("replies") or 0),
                retweet_count=int(item.get("retweets") or 0),
                quote_count=int(item.get("quotes") or 0),
                like_count=int(item.get("likes") or 0),
                view_count=int(item.get("views") or 0),
            )
        )

    return out
