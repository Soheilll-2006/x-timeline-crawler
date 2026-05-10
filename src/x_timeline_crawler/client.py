"""High-level client: resolve query IDs, fetch UserTweets, GraphQL + vx fallback."""

from __future__ import annotations

import json
import logging
import re
from collections import OrderedDict
import requests

from x_timeline_crawler.auth import XAuth
from x_timeline_crawler.models import Tweet
from x_timeline_crawler.parsing import build_vx_text_cache, parse_graphql_timeline, parse_vx_timeline

logger = logging.getLogger(__name__)


class XTimelineClient:
    """
    Fetch recent posts for a screen name using X's internal GraphQL API.

    Requires browser-derived credentials (see ``load_auth_from_env``).
    On HTTP 420/429 the client falls back to the vxTwitter HTTP API (third-party).
    """

    def __init__(self, auth: XAuth | None = None) -> None:
        self.auth = auth
        self._page_meta: dict[str, dict] = {}
        self._vx_text_cache = build_vx_text_cache()

    def _headers(self) -> dict[str, str]:
        assert self.auth is not None
        return self.auth.api_headers()

    def _cookies(self) -> dict[str, str]:
        assert self.auth is not None
        return self.auth.api_cookies()

    def _main_js_url(self, screen_name: str) -> str | None:
        assert self.auth is not None
        url = f"https://x.com/{screen_name}/with_replies"
        headers = {"user-agent": self.auth.user_agent}
        try:
            resp = requests.get(
                url,
                headers=headers,
                cookies=self.auth.page_cookies(),
                timeout=15,
            )
            if resp.status_code == 200:
                m = re.search(
                    r'<script\b[^>]*\bsrc\s*=\s*["\'](https://abs\.twimg\.com/responsive-web/client-web/main[^"\']*\.js)["\']',
                    resp.text,
                    re.IGNORECASE,
                )
                if m:
                    return m.group(1)
        except Exception as e:
            logger.error("Failed to fetch main.js for @%s: %s", screen_name, e)
        return None

    def _find_query_ids(self, screen_name: str) -> dict[str, str]:
        js_url = self._main_js_url(screen_name)
        if not js_url:
            return {}
        try:
            resp = requests.get(
                js_url,
                headers={"User-Agent": self.auth.user_agent},
                timeout=15,
            )
            if resp.status_code != 200:
                return {}
            text = resp.text
            data: dict[str, str] = {}
            m1 = re.search(
                r'queryId\s*:\s*"([^"]+)"[^}]*?operationName\s*:\s*"UserTweets"',
                text,
            )
            if m1:
                data["UserTweets"] = m1.group(1)
            m2 = re.search(
                r'queryId\s*:\s*"([^"]+)"[^}]*?operationName\s*:\s*"UserByScreenName"',
                text,
            )
            if m2:
                data["UserByScreenName"] = m2.group(1)
            return data
        except Exception as e:
            logger.error("Failed to extract queryId for @%s: %s", screen_name, e)
            return {}

    def _user_id(self, screen_name: str, query_id: str) -> str | None:
        url = f"https://x.com/i/api/graphql/{query_id}/UserByScreenName"
        variables = json.dumps({"screen_name": screen_name, "withGrokTranslatedBio": True})
        params = {
            "variables": variables,
            "features": '{"hidden_profile_subscriptions_enabled":true,"profile_label_improvements_pcf_label_in_post_enabled":true}',
            "fieldToggles": '{"withPayments":false,"withAuxiliaryUserLabels":true}',
        }
        try:
            resp = requests.get(
                url,
                headers=self._headers(),
                cookies=self._cookies(),
                params=params,
                timeout=15,
            )
            if resp.status_code == 200:
                return resp.json()["data"]["user"]["result"]["rest_id"]
        except Exception as e:
            logger.error("Failed to resolve userId for @%s: %s", screen_name, e)
        return None

    def _ensure_meta(self, screen_name: str) -> bool:
        if screen_name in self._page_meta:
            return True

        logger.info("Resolving GraphQL metadata for @%s …", screen_name)
        query_ids = self._find_query_ids(screen_name)
        if not query_ids.get("UserTweets") or not query_ids.get("UserByScreenName"):
            logger.error("Could not find queryId for @%s", screen_name)
            return False

        uid = self._user_id(screen_name, query_ids["UserByScreenName"])
        if not uid:
            logger.error("Could not resolve userId for @%s", screen_name)
            return False

        self._page_meta[screen_name] = {"user_id": uid, "query_ids": query_ids}
        logger.info("@%s ready (userId=%s)", screen_name, uid)
        return True

    def fetch_recent(
        self,
        screen_name: str,
        *,
        count: int = 10,
        include_promoted: bool = True,
    ) -> list[Tweet]:
        """
        Return recent posts for ``screen_name`` (without retweets in the default parser).

        ``count`` is forwarded to the GraphQL variables (typically capped by X).
        """
        if self.auth is None:
            raise RuntimeError("XTimelineClient requires XAuth; pass auth= or use load_auth_from_env().")

        screen_name = screen_name.lstrip("@")
        if not self._ensure_meta(screen_name):
            return []

        meta = self._page_meta[screen_name]
        payload = {
            "userId": meta["user_id"],
            "count": count,
            "includePromotedContent": include_promoted,
            "withQuickPromoteEligibilityTweetFields": True,
            "withVoice": True,
        }
        params = {
            "variables": json.dumps(payload),
            "features": '{"rweb_video_screen_enabled":false,"profile_label_improvements_pcf_label_in_post_enabled":true,"articles_preview_enabled":true,"responsive_web_twitter_article_tweet_consumption_enabled":true,"longform_notetweets_consumption_enabled":true,"responsive_web_edit_tweet_api_enabled":true}',
            "fieldToggles": '{"withArticlePlainText":false}',
        }
        url = f"https://x.com/i/api/graphql/{meta['query_ids']['UserTweets']}/UserTweets"

        try:
            resp = requests.get(
                url,
                headers=self._headers(),
                cookies=self._cookies(),
                params=params,
                timeout=15,
            )
            if resp.status_code != 200:
                logger.warning(
                    "GraphQL returned %s for @%s",
                    resp.status_code,
                    screen_name,
                )
                if resp.status_code in (420, 429):
                    return self._fetch_via_vx(screen_name)
                return []

            return parse_graphql_timeline(
                resp.json(),
                screen_name,
                self._vx_text_cache,
            )
        except Exception as e:
            logger.error("Network error fetching @%s: %s", screen_name, e)
            return []

    def _fetch_via_vx(self, screen_name: str) -> list[Tweet]:
        try:
            resp = requests.get(f"https://api.vxtwitter.com/{screen_name}", timeout=20)
            if resp.status_code != 200:
                return []
            return parse_vx_timeline(resp.json(), screen_name)
        except Exception as e:
            logger.debug("vx timeline fallback failed for @%s: %s", screen_name, e)
            return []
