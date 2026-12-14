#!/usr/bin/env python3
"""
Meta Graph API v21.0 Client for PK 4women Clinic Content Analytics.
Zero external pip dependencies (Python 3.9+ stdlib only).

Fetches:
- Page metadata & follower counts via System User Token (`/me/accounts`)
- Page-level daily insights (`page_media_view` + Organic/Ads & Follower/Non-follower breakdowns,
  `page_video_views`, `page_post_engagements`, `page_follows`, `page_daily_follows_unique`)
- Published posts within a target date window (`/{page_id}/published_posts`)
- Reels metadata (`/{page_id}/video_reels`) + Reel video insights (`blue_reels_play_count`,
  `fb_reels_total_plays`, `fb_reels_replay_count`, `post_video_followers`)
- Post-level insights (`post_media_view` + Organic/Ads & Follower/Non-follower breakdowns,
  `post_clicks`, `post_clicks_by_type`, `post_reactions_by_type_total`,
  `post_video_views`, `post_video_views_organic`, `post_video_views_paid`,
  `post_video_complete_views_30s`, `post_video_avg_time_watched`)

Security:
- Reads `META_ACCESS_TOKEN` from environment (proxy-swapped Bearer header).
- Page access tokens returned by `/me/accounts` stay strictly in memory and are never persisted or printed.
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple


GRAPH_API_BASE = "https://graph.facebook.com/v21.0"


def parse_fb_iso(ts: Optional[str]) -> Optional[datetime]:
    """Parse Facebook ISO-8601 timestamps (e.g. '2026-12-10T15:20:48+0000') into UTC datetime."""
    if not ts:
        return None
    text = str(ts).strip()
    if not text:
        return None
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    elif len(text) >= 5 and text[-5] in ("+", "-") and text[-3] != ":":
        text = text[:-2] + ":" + text[-2:]
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


class MetaAPIError(RuntimeError):
    """Raised when Meta Graph API returns an unrecoverable error."""


class MetaGraphClient:
    """Thread-safe Meta Graph API v21.0 client using System User Bearer auth."""

    def __init__(
        self,
        system_token: Optional[str] = None,
        timeout_sec: int = 25,
        max_retries: int = 3,
    ) -> None:
        self.system_token = (system_token or os.environ.get("META_ACCESS_TOKEN") or "").strip()
        if not self.system_token:
            raise MetaAPIError("Thiếu biến môi trường META_ACCESS_TOKEN.")
        self.timeout_sec = timeout_sec
        self.max_retries = max_retries
        self._page_tokens: Dict[str, str] = {}
        self._pages_meta: Dict[str, Dict[str, Any]] = {}

    def _get(
        self,
        path_or_url: str,
        params: Optional[Dict[str, Any]] = None,
        page_token: Optional[str] = None,
        allow_error: bool = False,
    ) -> Dict[str, Any]:
        if path_or_url.startswith("http://") or path_or_url.startswith("https://"):
            full_url = path_or_url
        else:
            clean = path_or_url.lstrip("/")
            full_url = f"{GRAPH_API_BASE}/{clean}"
            if params:
                q = urllib.parse.urlencode(
                    {k: v for k, v in params.items() if v is not None}
                )
                if q:
                    full_url = f"{full_url}?{q}"

        headers = {
            "Accept": "application/json",
            "Authorization": f"Bearer {page_token or self.system_token}",
            "User-Agent": "PK4women-Content-Report/1.0",
        }

        for attempt in range(1, self.max_retries + 1):
            req = urllib.request.Request(full_url, headers=headers, method="GET")
            try:
                with urllib.request.urlopen(req, timeout=self.timeout_sec) as resp:
                    raw = resp.read().decode("utf-8", errors="replace")
                    return json.loads(raw) if raw else {}
            except urllib.error.HTTPError as exc:
                body = ""
                try:
                    body = exc.read().decode("utf-8", errors="replace")[:350]
                except Exception:
                    pass
                if exc.code in (429, 500, 502, 503, 504) and attempt < self.max_retries:
                    time.sleep(min(6.0, 1.5**attempt))
                    continue
                if allow_error:
                    return {"_error": exc.code, "_body": body}
                raise MetaAPIError(f"Meta Graph HTTP {exc.code} on {path_or_url}: {body}") from exc
            except urllib.error.URLError as exc:
                if attempt < self.max_retries:
                    time.sleep(1.5 * attempt)
                    continue
                if allow_error:
                    return {"_error": "network", "_body": str(exc)}
                raise MetaAPIError(f"Meta Graph network error on {path_or_url}: {exc}") from exc

        if allow_error:
            return {"_error": "retries", "_body": "max retries exceeded"}
        raise MetaAPIError(f"Exceeded max retries on {path_or_url}")

    def load_accounts(self) -> Dict[str, Dict[str, Any]]:
        """Load accessible Facebook pages and cache their Page Access Tokens in memory."""
        data = self._get(
            "me/accounts",
            params={"fields": "id,name,fan_count,followers_count,username,link,access_token", "limit": 100},
        )
        for p in data.get("data") or []:
            pid = str(p.get("id") or "")
            if not pid:
                continue
            ptok = str(p.get("access_token") or "")
            if ptok:
                self._page_tokens[pid] = ptok
            # Store metadata WITHOUT access_token
            self._pages_meta[pid] = {
                "page_id": pid,
                "name": p.get("name") or "",
                "username": p.get("username") or "",
                "link": p.get("link") or f"https://www.facebook.com/{pid}",
                "followers_count": int(p.get("followers_count") or 0),
                "fan_count": int(p.get("fan_count") or 0),
            }
        return self._pages_meta

    def _require_page_token(self, page_id: str) -> str:
        tok = self._page_tokens.get(str(page_id))
        if not tok:
            self.load_accounts()
            tok = self._page_tokens.get(str(page_id))
        if not tok:
            raise MetaAPIError(f"Không có quyền truy cập Page ID {page_id} trong META_ACCESS_TOKEN.")
        return tok

    def get_page_daily_insights(
        self,
        page_id: str,
        since_utc: datetime,
        until_utc: datetime,
    ) -> Dict[str, Any]:
        """Fetch page-level daily insights for a UTC date range."""
        ptok = self._require_page_token(page_id)
        # Expand +/- 1 day so Meta's Pacific-midnight day buckets fully cover VN local days
        since_ts = int((since_utc - timedelta(days=1)).timestamp())
        until_ts = int((until_utc + timedelta(days=1)).timestamp())

        def _fetch_metric(metric: str, breakdown: Optional[str] = None) -> List[Dict[str, Any]]:
            params: Dict[str, Any] = {
                "metric": metric,
                "period": "day",
                "since": since_ts,
                "until": until_ts,
            }
            if breakdown:
                params["breakdown"] = breakdown
            resp = self._get(f"{page_id}/insights", params=params, page_token=ptok, allow_error=True)
            if "_error" in resp:
                return []
            items = resp.get("data") or []
            if not items:
                return []
            # When breakdown is used, Meta may return multiple series or values with breakdown keys
            out: List[Dict[str, Any]] = []
            for series in items:
                for val in series.get("values") or []:
                    out.append(val)
            return out

        def _sum_window(values: List[Dict[str, Any]], key_filter: Optional[Tuple[str, str]] = None) -> int:
            total = 0
            for v in values:
                if key_filter and str(v.get(key_filter[0])) != key_filter[1]:
                    continue
                et = parse_fb_iso(v.get("end_time"))
                # Meta daily insights use end_time = next day 08:00 UTC (midnight PT).
                # Attribute bucket to midpoint = end_time - 12h so it falls cleanly inside [since_utc, until_utc].
                if et:
                    mid = et - timedelta(hours=12)
                    if not (since_utc <= mid <= until_utc):
                        continue
                val = v.get("value")
                if isinstance(val, (int, float)):
                    total += int(val)
            return total

        media_vals = _fetch_metric("page_media_view")
        ads_vals = _fetch_metric("page_media_view", "is_from_ads")
        foll_vals = _fetch_metric("page_media_view", "is_from_followers")
        video_vals = _fetch_metric("page_video_views")
        eng_vals = _fetch_metric("page_post_engagements")
        new_foll_vals = _fetch_metric("page_daily_follows_unique")

        total_views = _sum_window(media_vals)
        ads_views = _sum_window(ads_vals, ("is_from_ads", "1"))
        organic_views = _sum_window(ads_vals, ("is_from_ads", "0"))
        if organic_views == 0 and ads_views == 0 and total_views > 0:
            organic_views = total_views

        follower_views = _sum_window(foll_vals, ("is_from_followers", "1"))
        non_follower_views = _sum_window(foll_vals, ("is_from_followers", "0"))

        return {
            "page_media_views": total_views,
            "page_organic_views": organic_views,
            "page_ads_views": ads_views,
            "page_follower_views": follower_views,
            "page_non_follower_views": non_follower_views,
            "page_video_views_3s": _sum_window(video_vals),
            "page_post_engagements": _sum_window(eng_vals),
            "page_new_followers": _sum_window(new_foll_vals),
        }

    def get_page_daily_insights_series(
        self,
        page_id: str,
        since_utc: datetime,
        until_utc: datetime,
        tz: Any,
    ) -> Dict[str, Dict[str, int]]:
        """
        Fetch per-day page insights keyed by local date string 'YYYY-MM-DD'.
        Automatically chunks windows > 85 days to respect Meta's 93-day Insights API limit.
        """
        ptok = self._require_page_token(page_id)
        by_day: Dict[str, Dict[str, int]] = {}

        def _ensure_day(d_iso: str) -> Dict[str, int]:
            if d_iso not in by_day:
                by_day[d_iso] = {
                    "views": 0,
                    "org_views": 0,
                    "ads_views": 0,
                    "foll_views": 0,
                    "nf_views": 0,
                    "v3s": 0,
                    "v30s": 0,
                    "wt_sec": 0,
                    "eng": 0,
                    "new_fl": 0,
                }
            return by_day[d_iso]

        # Build chunks <= 85 days
        chunks: List[Tuple[datetime, datetime]] = []
        cur = since_utc - timedelta(days=1)
        hard_end = until_utc + timedelta(days=1)
        while cur < hard_end:
            nxt = min(hard_end, cur + timedelta(days=85))
            chunks.append((cur, nxt))
            cur = nxt

        def _fetch_chunk(metric: str, c_start: datetime, c_end: datetime, breakdown: Optional[str] = None) -> List[Dict[str, Any]]:
            params: Dict[str, Any] = {
                "metric": metric,
                "period": "day",
                "since": int(c_start.timestamp()),
                "until": int(c_end.timestamp()),
            }
            if breakdown:
                params["breakdown"] = breakdown
            resp = self._get(f"{page_id}/insights", params=params, page_token=ptok, allow_error=True)
            if "_error" in resp:
                return []
            out: List[Dict[str, Any]] = []
            for series in resp.get("data") or []:
                for val in series.get("values") or []:
                    out.append(val)
            return out

        def _bucket_date_iso(end_time_str: Optional[str]) -> Optional[str]:
            et = parse_fb_iso(end_time_str)
            if not et:
                return None
            # Meta daily bucket ends at 08:00 UTC (midnight PT); midpoint minus 12h maps to the local calendar day
            mid_local = (et - timedelta(hours=12)).astimezone(tz)
            return mid_local.date().isoformat()

        seen_day_metric = set()
        for c_start, c_end in chunks:
            for metric, field_key in [
                ("page_media_view", "views"),
                ("page_video_views", "v3s"),
                ("page_video_complete_views_30s", "v30s"),
                ("page_video_view_time", "wt_sec"),
                ("page_post_engagements", "eng"),
                ("page_daily_follows_unique", "new_fl"),
            ]:
                for v in _fetch_chunk(metric, c_start, c_end):
                    d_iso = _bucket_date_iso(v.get("end_time"))
                    if not d_iso or (d_iso, field_key) in seen_day_metric:
                        continue
                    seen_day_metric.add((d_iso, field_key))
                    val = v.get("value")
                    if isinstance(val, (int, float)):
                        # page_video_view_time is returned in milliseconds -> convert to integer seconds
                        _ensure_day(d_iso)[field_key] = int(round(val / 1000.0)) if field_key == "wt_sec" else int(val)

            for v in _fetch_chunk("page_media_view", c_start, c_end, "is_from_ads"):
                d_iso = _bucket_date_iso(v.get("end_time"))
                flag = str(v.get("is_from_ads"))
                fk = "ads_views" if flag == "1" else ("org_views" if flag == "0" else "")
                if not d_iso or not fk or (d_iso, fk) in seen_day_metric:
                    continue
                seen_day_metric.add((d_iso, fk))
                val = v.get("value")
                if isinstance(val, (int, float)):
                    _ensure_day(d_iso)[fk] = int(val)

            for v in _fetch_chunk("page_media_view", c_start, c_end, "is_from_followers"):
                d_iso = _bucket_date_iso(v.get("end_time"))
                flag = str(v.get("is_from_followers"))
                fk = "foll_views" if flag == "1" else ("nf_views" if flag == "0" else "")
                if not d_iso or not fk or (d_iso, fk) in seen_day_metric:
                    continue
                seen_day_metric.add((d_iso, fk))
                val = v.get("value")
                if isinstance(val, (int, float)):
                    _ensure_day(d_iso)[fk] = int(val)

        # Fallback: if org_views + ads_views == 0 while views > 0, attribute to organic
        for row in by_day.values():
            if row["org_views"] == 0 and row["ads_views"] == 0 and row["views"] > 0:
                row["org_views"] = row["views"]

        return by_day

    def get_video_reels(
        self,
        page_id: str,
        since_utc: datetime,
        until_utc: datetime,
        max_pages: int = 8,
    ) -> Dict[str, Dict[str, Any]]:
        """Fetch recent Reels for a page and return a mapping keyed by video_id."""
        ptok = self._require_page_token(page_id)
        reels_by_id: Dict[str, Dict[str, Any]] = {}
        # Expand window by 2 days on both sides so Reel creation time matches Post publish time
        min_dt = since_utc - timedelta(days=2)
        max_dt = until_utc + timedelta(days=2)

        next_url: Optional[str] = None
        for page_idx in range(max_pages):
            if page_idx == 0:
                resp = self._get(
                    f"{page_id}/video_reels",
                    params={
                        "fields": "id,created_time,description,length,permalink_url,views,likes.summary(true),comments.summary(true)",
                        "limit": 50,
                    },
                    page_token=ptok,
                    allow_error=True,
                )
            elif next_url:
                resp = self._get(next_url, page_token=ptok, allow_error=True)
            else:
                break

            if "_error" in resp:
                break
            batch = resp.get("data") or []
            if not batch:
                break

            reached_older = False
            for r in batch:
                rid = str(r.get("id") or "")
                cdt = parse_fb_iso(r.get("created_time"))
                if cdt and cdt < min_dt:
                    reached_older = True
                    continue
                if cdt and cdt > max_dt:
                    continue
                if rid:
                    reels_by_id[rid] = r

            if reached_older:
                break
            next_url = (resp.get("paging") or {}).get("next")
            if not next_url:
                break

        return reels_by_id

    def get_published_posts(
        self,
        page_id: str,
        since_utc: datetime,
        until_utc: datetime,
        max_pages: int = 12,
    ) -> List[Dict[str, Any]]:
        """Fetch all published posts for a page strictly within [since_utc, until_utc]."""
        ptok = self._require_page_token(page_id)
        posts: List[Dict[str, Any]] = []
        seen = set()
        since_ts = int(since_utc.timestamp())
        until_ts = int(until_utc.timestamp())

        next_url: Optional[str] = None
        for page_idx in range(max_pages):
            if page_idx == 0:
                resp = self._get(
                    f"{page_id}/published_posts",
                    params={
                        "fields": (
                            "id,created_time,message,story,permalink_url,status_type,"
                            "shares,attachments{media_type,type,title,url,target{id}},"
                            "comments.summary(true).limit(0),reactions.summary(true).limit(0)"
                        ),
                        "since": since_ts,
                        "until": until_ts,
                        "limit": 50,
                    },
                    page_token=ptok,
                )
            elif next_url:
                resp = self._get(next_url, page_token=ptok)
            else:
                break

            batch = resp.get("data") or []
            if not batch:
                break
            for p in batch:
                pid = str(p.get("id") or "")
                if not pid or pid in seen:
                    continue
                cdt = parse_fb_iso(p.get("created_time"))
                if cdt and not (since_utc <= cdt <= until_utc):
                    continue
                seen.add(pid)
                posts.append(p)

            next_url = (resp.get("paging") or {}).get("next")
            if not next_url:
                break

        return posts

    def enrich_post_insights(
        self,
        page_id: str,
        post: Dict[str, Any],
        reels_by_id: Dict[str, Dict[str, Any]],
    ) -> Dict[str, Any]:
        """Fetch post-level and (if Reel) reel-level insights for a single post."""
        ptok = self._require_page_token(page_id)
        post_id = str(post.get("id") or "")
        status_type = str(post.get("status_type") or "")

        # Inspect attachments to detect media type & target video/reel id
        att_list = ((post.get("attachments") or {}).get("data") or [])
        media_type = ""
        att_type = ""
        target_id = ""
        if att_list and isinstance(att_list[0], dict):
            a0 = att_list[0]
            media_type = str(a0.get("media_type") or "")
            att_type = str(a0.get("type") or "")
            target_id = str((a0.get("target") or {}).get("id") or "")

        reel_obj = reels_by_id.get(target_id) if target_id else None
        permalink = str(post.get("permalink_url") or "")
        is_reel = bool(reel_obj) or ("/reel/" in permalink.lower())
        is_video = is_reel or media_type == "video" or "video" in status_type.lower()

        # Core post insights (comma-separated batch call for speed!)
        base_metrics = ["post_media_view", "post_clicks", "post_clicks_by_type", "post_reactions_by_type_total"]
        if is_video:
            base_metrics.extend([
                "post_video_views",
                "post_video_views_organic",
                "post_video_views_paid",
                "post_video_complete_views_30s",
                "post_video_avg_time_watched",
                "post_video_view_time",
            ])

        ins_map: Dict[str, Any] = {}
        resp = self._get(
            f"{post_id}/insights",
            params={"metric": ",".join(base_metrics)},
            page_token=ptok,
            allow_error=True,
        )
        if "_error" not in resp:
            for item in resp.get("data") or []:
                vals = item.get("values") or []
                if vals:
                    ins_map[item.get("name")] = vals[0].get("value")
        else:
            # Fallback individually if any single metric isn't supported for this post type
            for m in ["post_media_view", "post_clicks", "post_reactions_by_type_total", "post_video_view_time", "post_video_avg_time_watched"]:
                r1 = self._get(f"{post_id}/insights", params={"metric": m}, page_token=ptok, allow_error=True)
                if "_error" not in r1 and r1.get("data"):
                    vals = r1["data"][0].get("values") or []
                    if vals:
                        ins_map[m] = vals[0].get("value")

        # Breakdown: Organic vs Ads views
        organic_views = 0
        ads_views = 0
        bd_ads = self._get(
            f"{post_id}/insights",
            params={"metric": "post_media_view", "breakdown": "is_from_ads"},
            page_token=ptok,
            allow_error=True,
        )
        if "_error" not in bd_ads:
            for item in bd_ads.get("data") or []:
                for v in item.get("values") or []:
                    flag = str(v.get("is_from_ads"))
                    val = int(v.get("value") or 0)
                    if flag == "1":
                        ads_views += val
                    elif flag == "0":
                        organic_views += val

        # Breakdown: Follower vs Non-follower views
        follower_views = 0
        non_follower_views = 0
        bd_foll = self._get(
            f"{post_id}/insights",
            params={"metric": "post_media_view", "breakdown": "is_from_followers"},
            page_token=ptok,
            allow_error=True,
        )
        if "_error" not in bd_foll:
            for item in bd_foll.get("data") or []:
                for v in item.get("values") or []:
                    flag = str(v.get("is_from_followers"))
                    val = int(v.get("value") or 0)
                    if flag == "1":
                        follower_views += val
                    elif flag == "0":
                        non_follower_views += val

        # Reel-specific insights (plays, replays, length, watch time, new followers gained)
        reel_plays = 0
        reel_replays = 0
        reel_new_followers = 0
        video_length_sec = 0.0
        if reel_obj:
            video_length_sec = float(reel_obj.get("length") or 0.0)
            reel_id = str(reel_obj.get("id") or target_id)
            r_ins = self._get(
                f"{reel_id}/video_insights",
                params={"metric": "blue_reels_play_count,fb_reels_total_plays,fb_reels_replay_count,post_video_avg_time_watched,post_video_view_time,post_video_followers"},
                page_token=ptok,
                allow_error=True,
            )
            if "_error" not in r_ins:
                for item in r_ins.get("data") or []:
                    vals = item.get("values") or []
                    if not vals:
                        continue
                    nm = item.get("name")
                    val = vals[0].get("value")
                    if nm == "blue_reels_play_count" and isinstance(val, (int, float)):
                        reel_plays = int(val)
                    elif nm == "fb_reels_replay_count" and isinstance(val, (int, float)):
                        reel_replays = int(val)
                    elif nm == "post_video_followers" and isinstance(val, (int, float)):
                        reel_new_followers = int(val)
                    elif nm == "post_video_avg_time_watched" and isinstance(val, (int, float)) and not ins_map.get("post_video_avg_time_watched"):
                        ins_map["post_video_avg_time_watched"] = int(val)
                    elif nm == "post_video_view_time" and isinstance(val, (int, float)) and not ins_map.get("post_video_view_time"):
                        ins_map["post_video_view_time"] = int(val)

        media_views = int(ins_map.get("post_media_view") or 0)
        if media_views == 0 and reel_obj:
            media_views = int(reel_obj.get("views") or 0)
        if organic_views == 0 and ads_views == 0 and media_views > 0:
            organic_views = media_views

        # Reactions, shares, comments
        reactions_by_type = ins_map.get("post_reactions_by_type_total")
        if isinstance(reactions_by_type, dict):
            reactions_total = sum(int(v or 0) for v in reactions_by_type.values())
        else:
            reactions_total = int(((post.get("reactions") or {}).get("summary") or {}).get("total_count") or 0)

        shares_total = int((post.get("shares") or {}).get("count") or 0)
        comments_total = int(((post.get("comments") or {}).get("summary") or {}).get("total_count") or 0)
        clicks_total = int(ins_map.get("post_clicks") or 0)
        clicks_by_type = ins_map.get("post_clicks_by_type") or {}
        link_clicks = int(clicks_by_type.get("link clicks") or 0) if isinstance(clicks_by_type, dict) else 0

        video_views_3s = int(ins_map.get("post_video_views") or 0)
        video_views_organic = int(ins_map.get("post_video_views_organic") or 0)
        video_views_paid = int(ins_map.get("post_video_views_paid") or 0)
        video_views_30s = int(ins_map.get("post_video_complete_views_30s") or 0)
        avg_watch_ms = int(ins_map.get("post_video_avg_time_watched") or 0)
        avg_watch_sec = round(avg_watch_ms / 1000.0, 1) if avg_watch_ms > 0 else 0.0
        total_watch_ms = int(ins_map.get("post_video_view_time") or 0)
        watch_time_sec = int(round(total_watch_ms / 1000.0)) if total_watch_ms > 0 else 0

        # Determine clean content format
        if is_reel:
            content_format = "Reels"
        elif is_video:
            content_format = "Video thường"
        elif media_type == "album" or att_type == "album":
            content_format = "Album / Carousel"
        elif media_type == "photo" or "photo" in status_type.lower():
            content_format = "Ảnh đơn"
        elif "link" in status_type.lower() or att_type == "share":
            content_format = "Chia sẻ / Link"
        else:
            content_format = "Bài viết Text"

        # Prefer full permalink
        if reel_obj and reel_obj.get("permalink_url"):
            rlink = str(reel_obj["permalink_url"])
            if rlink.startswith("/"):
                permalink = f"https://www.facebook.com{rlink}"
            elif rlink.startswith("http"):
                permalink = rlink
        if not permalink:
            permalink = f"https://www.facebook.com/{post_id}"

        caption = str(post.get("message") or "").strip()
        if not caption and reel_obj:
            caption = str(reel_obj.get("description") or "").strip()
        if not caption:
            caption = str(post.get("story") or "").strip()

        return {
            "post_id": post_id,
            "page_id": str(page_id),
            "video_id": target_id if is_video else "",
            "created_time": post.get("created_time") or "",
            "permalink_url": permalink,
            "caption": caption,
            "status_type": status_type,
            "content_format": content_format,
            "is_reel": is_reel,
            "is_video": is_video,
            "video_length_sec": round(video_length_sec, 1),
            "media_views": media_views,
            "organic_views": organic_views,
            "ads_views": ads_views,
            "follower_views": follower_views,
            "non_follower_views": non_follower_views,
            "video_views_3s": video_views_3s,
            "video_views_organic": video_views_organic,
            "video_views_paid": video_views_paid,
            "video_views_30s": video_views_30s,
            "avg_watch_sec": avg_watch_sec,
            "watch_time_sec": watch_time_sec,
            "reel_plays": reel_plays,
            "reel_replays": reel_replays,
            "reel_new_followers": reel_new_followers,
            "reactions": reactions_total,
            "comments_meta": comments_total,
            "shares": shares_total,
            "clicks": clicks_total,
            "link_clicks": link_clicks,
        }

    def fetch_page_bundle(
        self,
        page_id: str,
        since_utc: datetime,
        until_utc: datetime,
        prev_since_utc: Optional[datetime] = None,
        prev_until_utc: Optional[datetime] = None,
        max_workers: int = 6,
    ) -> Dict[str, Any]:
        """Fetch complete Meta dataset for one page (insights + enriched posts + previous period)."""
        if not self._pages_meta:
            self.load_accounts()

        page_meta = dict(self._pages_meta.get(str(page_id), {"page_id": str(page_id)}))
        daily_insights = self.get_page_daily_insights(page_id, since_utc, until_utc)
        prev_insights: Dict[str, Any] = {}
        prev_post_count = 0
        if prev_since_utc and prev_until_utc:
            prev_insights = self.get_page_daily_insights(page_id, prev_since_utc, prev_until_utc)
            prev_posts = self.get_published_posts(page_id, prev_since_utc, prev_until_utc)
            prev_post_count = len(prev_posts)

        reels_by_id = self.get_video_reels(page_id, since_utc, until_utc)
        raw_posts = self.get_published_posts(page_id, since_utc, until_utc)

        enriched_posts: List[Dict[str, Any]] = []
        if raw_posts:
            with ThreadPoolExecutor(max_workers=max_workers) as pool:
                futures = [
                    pool.submit(self.enrich_post_insights, page_id, p, reels_by_id)
                    for p in raw_posts
                ]
                for fut in as_completed(futures):
                    enriched_posts.append(fut.result())

        # Sort newest first
        enriched_posts.sort(
            key=lambda x: parse_fb_iso(x.get("created_time")) or datetime.min.replace(tzinfo=timezone.utc),
            reverse=True,
        )

        return {
            "page_meta": page_meta,
            "page_insights": daily_insights,
            "prev_page_insights": prev_insights,
            "prev_post_count": prev_post_count,
            "posts": enriched_posts,
        }
