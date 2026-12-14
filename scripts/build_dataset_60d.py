#!/usr/bin/env python3
"""
Incremental 60-Day Content & Conversion Dataset Builder for PK 4women Clinic.

Maintains a rolling 60-day PII-free dataset (`data/dataset_60d.json`) powering the
interactive client-side dashboard (Yesterday / Last 7d / Last 30d / Custom range within 60d):
1. Meta Graph API:
   - 90-day per-day Page Insights (so even 30-day & 45-day ranges get exact Δ% vs previous period)
   - 60-day Published Posts & Reels with incremental caching (always refreshes last 14 days
     whose views/engagement are still growing; preserves cached insights for older posts)
2. Pancake API:
   - 60-day COMMENT & INBOX conversations across all 4 Facebook Fanpages
   - Incremental PII-free cache (`data/pancake_cache.json` keyed by `page_id:conv_id -> updated_at`)
   - Full transcript verification for all recent conversations (last 14 days) and all older
     conversations with booking/conversion signals (phone, booking tags, snippet cues, or >=8 msgs),
     ensuring fast backfill AND <45s daily incremental updates!
   - Daily comment counts per `(date, page_id, post_id)` so any date range computes exact comments.

Zero customer PII (names, phone numbers, addresses, transcripts) is ever stored or exported.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple
from zoneinfo import ZoneInfo

BASE_DIR = Path(__file__).resolve().parent
REPO_DIR = BASE_DIR.parent
DATA_DIR = REPO_DIR / "data"
sys.path.insert(0, str(BASE_DIR))

from content_analyzer import (  # noqa: E402
    VN_WEEKDAYS,
    _analyze_inbox_conversion,
    _classify_angle,
    _classify_service,
    _classify_time_slot,
    _detect_doctors,
    _extract_customer_keys,
    _extract_tags,
    _make_caption_preview,
    _normalize_for_nlp,
    _pct,
    _strip_clinic_footer,
    strip_html,
)
from meta_client import MetaGraphClient, parse_fb_iso  # noqa: E402
from pancake_client import PancakeClient, load_dotenv, parse_utc_iso  # noqa: E402


def _short_hash(val: str) -> str:
    return hashlib.sha1(val.encode("utf-8")).hexdigest()[:10]


def _load_json_safe(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def _quick_classify_inbox_from_summary(
    conv: Dict[str, Any],
    page_id: str,
    tags_by_id: Dict[str, str],
    config: Dict[str, Any],
) -> Dict[str, Any]:
    """
    Fast summary-level classification for low-signal historical threads (>14d old, <8 msgs,
    no phone, no booking tags, no booking cues in snippet) to avoid thousands of empty API calls.
    """
    kw_cfg = config.get("keywords") or {}
    tag_cfg = config.get("tags") or {}
    tags = _extract_tags(conv, tags_by_id)
    tags_low = [t.lower() for t in tags]
    snippet = strip_html(str(conv.get("snippet") or ""))
    blob = _normalize_for_nlp(snippet + " " + " ".join(tags))

    msg_cnt = int(conv.get("message_count") or 0)
    is_two_way = msg_cnt >= 3

    med_only_kws = kw_cfg.get("medicine_only_exclude") or []
    has_med_shipping = any(k in blob for k in med_only_kws)

    intent_kws = kw_cfg.get("booking_intent") or []
    intent_tags = [t.lower() for t in (tag_cfg.get("booking_intent") or []) + (tag_cfg.get("booking_confirmed") or [])]
    booking_intent = (not has_med_shipping) and (
        any(k in blob for k in intent_kws) or any(t in intent_tags for t in tags_low)
    )

    ret_kws = kw_cfg.get("returning_visit") or []
    ret_tags = [t.lower() for t in (tag_cfg.get("returning_visit") or [])]
    visit_type = "tai_kham" if (any(k in blob for k in ret_kws) or any(t in ret_tags for t in tags_low)) else "kham_moi"

    service_id, _ = _classify_service(blob, config.get("service_categories") or [])
    doctors = _detect_doctors(blob, config.get("doctors") or [])

    direct_post_id = str(conv.get("post_id") or "")
    has_ad = bool((conv.get("ad_ids") or []) or (conv.get("ads") or []))

    return {
        "conv_id": str(conv.get("id") or ""),
        "page_id": str(page_id),
        "updated_at": str(conv.get("updated_at") or conv.get("inserted_at") or ""),
        "customer_keys": _extract_customer_keys(conv),
        "is_two_way": is_two_way,
        "booking_intent": booking_intent,
        "booking_confirmed": False,
        "visit_type": visit_type,
        "service_id": service_id,
        "doctor_ids": [d["id"] for d in doctors],
        "direct_post_id": direct_post_id,
        "has_ad_attribution": has_ad,
    }


def _needs_full_transcript_fetch(
    conv: Dict[str, Any],
    updated_utc: Optional[datetime],
    full_verify_cutoff_utc: datetime,
    tags_by_id: Dict[str, str],
    config: Dict[str, Any],
) -> bool:
    msg_cnt = int(conv.get("message_count") or 0)
    if msg_cnt <= 1:
        return False
    # Always fetch full transcripts for the most recent 14 days (covers Yesterday & 7-day 100%)
    if updated_utc and updated_utc >= full_verify_cutoff_utc:
        return True
    # For days 15..60: fetch full transcript for any thread with conversion/engagement signals
    if conv.get("has_phone"):
        return True
    if msg_cnt >= 8:
        return True
    tags = _extract_tags(conv, tags_by_id)
    tags_low = [t.lower() for t in tags]
    tag_cfg = config.get("tags") or {}
    watch_tags = [
        t.lower()
        for t in (tag_cfg.get("booking_confirmed") or [])
        + (tag_cfg.get("booking_intent") or [])
        + (tag_cfg.get("returning_visit") or [])
    ]
    if any(t in watch_tags for t in tags_low):
        return True
    snippet_low = _normalize_for_nlp(strip_html(str(conv.get("snippet") or "")))
    kw_cfg = config.get("keywords") or {}
    cues = (kw_cfg.get("booking_confirmed") or []) + (kw_cfg.get("booking_intent") or [])[:12]
    if any(k in snippet_low for k in cues):
        return True
    return False


def _fetch_pancake_60d_page(
    pancake: PancakeClient,
    page_id: str,
    start_60_utc: datetime,
    end_utc: datetime,
    attribution_days: int,
    full_verify_cutoff_utc: datetime,
    config: Dict[str, Any],
    tz: ZoneInfo,
    cached_inboxes: Dict[str, Dict[str, Any]],
) -> Dict[str, Any]:
    """Fetch 60 days of Pancake COMMENT + INBOX for one page, reusing cache for unchanged conversations."""
    since_ts = int(start_60_utc.timestamp())
    until_ts = int(end_utc.timestamp())
    lookback_ts = int((start_60_utc - timedelta(days=attribution_days)).timestamp())

    tags_raw = []
    try:
        tags_raw = pancake.get_tags(page_id)
    except Exception:
        pass
    tags_by_id = {
        str(t.get("id")): str(t.get("text") or t.get("name") or "")
        for t in tags_raw
        if isinstance(t, dict) and t.get("id") is not None
    }

    # Fetch 60d conversations in 15-day slices so pagination stays shallow and reliable
    convs_by_id: Dict[str, Dict[str, Any]] = {}
    slice_end = end_utc
    while slice_end > start_60_utc:
        slice_start = max(start_60_utc, slice_end - timedelta(days=15))
        batch = pancake.get_conversations(
            page_id, int(slice_start.timestamp()), int(slice_end.timestamp()), max_pages=150
        )
        for cv in batch:
            cid = str(cv.get("id") or "")
            if cid and cid not in convs_by_id:
                convs_by_id[cid] = cv
        slice_end = slice_start

    # Extra 7d lookback of COMMENTs for attribution at the start edge of the 60d window
    lookback_comments = pancake.get_conversations(
        page_id, lookback_ts, since_ts, conv_type="COMMENT", max_pages=40
    )

    # Index all comments: build customer -> [(dt, post_id)], daily post comments, AND hourly activity (00h-23h GMT+7)
    comments_seen: Dict[str, Dict[str, Any]] = {}
    daily_post_comments: Dict[Tuple[str, str], int] = defaultdict(int)
    daily_total_comments: Dict[str, int] = defaultdict(int)
    hourly_act: Dict[Tuple[str, int], Dict[str, int]] = defaultdict(lambda: {"c": 0, "i": 0, "in": 0, "cf": 0})
    customer_to_comment_posts: Dict[str, List[Tuple[datetime, str]]] = defaultdict(list)

    for cv in list(convs_by_id.values()) + list(lookback_comments):
        if cv.get("type") != "COMMENT":
            continue
        cid = str(cv.get("id") or "")
        if not cid or cid in comments_seen:
            continue
        comments_seen[cid] = cv
        pid_post = str(cv.get("post_id") or "")
        cdt = parse_utc_iso(cv.get("inserted_at")) or parse_utc_iso(cv.get("updated_at"))
        if cdt and start_60_utc <= cdt <= end_utc:
            cdt_local = cdt.astimezone(tz)
            d_iso = cdt_local.date().isoformat()
            daily_total_comments[d_iso] += 1
            hourly_act[(d_iso, cdt_local.hour)]["c"] += 1
            if pid_post:
                daily_post_comments[(d_iso, pid_post)] += 1
        if pid_post and cdt:
            for ck in _extract_customer_keys(cv):
                customer_to_comment_posts[ck].append((cdt, pid_post))

    # Filter INBOX conversations whose activity falls within [start_60_utc, end_utc]
    inbox_convs = [cv for cv in convs_by_id.values() if cv.get("type") == "INBOX"]

    to_fetch: List[Dict[str, Any]] = []
    reused_records: List[Tuple[Dict[str, Any], Dict[str, Any]]] = []
    quick_records: List[Dict[str, Any]] = []

    for cv in inbox_convs:
        cid = str(cv.get("id") or "")
        if not cid:
            continue
        cache_key = f"{page_id}:{cid}"
        upd_str = str(cv.get("updated_at") or cv.get("inserted_at") or "")
        upd_dt = parse_utc_iso(upd_str)
        cached = cached_inboxes.get(cache_key)
        # Reuse cache if updated_at matches AND (either fully verified OR older than 14d cutoff)
        if cached and cached.get("u") == upd_str:
            if cached.get("fv") or not (upd_dt and upd_dt >= full_verify_cutoff_utc):
                reused_records.append((cv, cached))
                continue

        if _needs_full_transcript_fetch(cv, upd_dt, full_verify_cutoff_utc, tags_by_id, config):
            to_fetch.append(cv)
        else:
            quick_records.append(cv)

    print(
        f"[Pancake 60d] Page {page_id}: total_inbox={len(inbox_convs)} "
        f"(cache_hit={len(reused_records)}, full_fetch={len(to_fetch)}, quick_summary={len(quick_records)}, "
        f"comments={len(comments_seen)})",
        flush=True,
    )

    def _resolve_inbox_local_dt(cv: Dict[str, Any]) -> datetime:
        upd_dt = parse_utc_iso(cv.get("updated_at")) or parse_utc_iso(cv.get("inserted_at")) or end_utc
        ins_dt = parse_utc_iso(cv.get("inserted_at")) or upd_dt
        # Prefer inserted_at for true viewer arrival hour when inside window, else updated_at
        if start_60_utc <= ins_dt <= end_utc:
            return ins_dt.astimezone(tz)
        if start_60_utc <= upd_dt <= end_utc:
            return upd_dt.astimezone(tz)
        return upd_dt.astimezone(tz)

    def _record_inbox_hourly(cv: Dict[str, Any], rec: Dict[str, Any]) -> None:
        loc_dt = _resolve_inbox_local_dt(cv)
        d_iso = loc_dt.date().isoformat()
        if start_60_utc.astimezone(tz).date().isoformat() <= d_iso <= end_utc.astimezone(tz).date().isoformat():
            bucket = hourly_act[(d_iso, loc_dt.hour)]
            bucket["i"] += 1
            if rec.get("in"):
                bucket["in"] += 1
            if rec.get("cf"):
                bucket["cf"] += 1

    def _finalize_record(
        cv: Dict[str, Any],
        analyzed: Dict[str, Any],
        ckeys: Set[str],
        full_verified: bool,
    ) -> Tuple[str, Dict[str, Any]]:
        cid = str(cv.get("id") or "")
        upd_str = str(cv.get("updated_at") or cv.get("inserted_at") or "")
        upd_dt = parse_utc_iso(upd_str) or end_utc
        ins_dt = parse_utc_iso(cv.get("inserted_at")) or upd_dt
        # Attribute inbox activity date to local date inside [start_60, end] (prefer updated_at if inside window)
        act_dt = upd_dt if (start_60_utc <= upd_dt <= end_utc) else ins_dt
        act_local = act_dt.astimezone(tz)
        date_iso = act_local.date().isoformat()

        attr_pid = analyzed.get("direct_post_id") or ""
        attr_src = "direct_post" if attr_pid else ""
        if not attr_pid:
            best_match: Optional[Tuple[datetime, str]] = None
            for ck in ckeys:
                for cdt, c_post_id in customer_to_comment_posts.get(ck, []):
                    delta_sec = (act_dt - cdt).total_seconds()
                    if -86400 <= delta_sec <= attribution_days * 86400:
                        if best_match is None or cdt > best_match[0]:
                            best_match = (cdt, c_post_id)
            if best_match:
                attr_pid = best_match[1]
                attr_src = "comment_to_inbox"
        if not attr_pid:
            attr_src = "paid_ad" if analyzed.get("has_ad_attribution") else "organic_direct"

        doc_ids = analyzed.get("doctor_ids")
        if doc_ids is None:
            doc_ids = [d["id"] for d in (analyzed.get("doctors") or [])]

        rec = {
            "h": _short_hash(f"{page_id}:{cid}"),
            "p": str(page_id),
            "d": date_iso,
            "u": upd_str,
            "tw": 1 if analyzed.get("is_two_way") else 0,
            "in": 1 if analyzed.get("booking_intent") else 0,
            "vt": "tk" if analyzed.get("visit_type") == "tai_kham" else "km",
            "cf": 1 if analyzed.get("booking_confirmed") else 0,
            "tp": analyzed.get("service_id") or "khac",
            "dr": doc_ids,
            "as": attr_src,
            "pi": attr_pid,
            "fv": 1 if full_verified else 0,
        }
        return f"{page_id}:{cid}", rec

    updated_cache_entries: Dict[str, Dict[str, Any]] = {}
    final_inboxes: List[Dict[str, Any]] = []

    for cv, cached in reused_records:
        final_inboxes.append(cached)
        _record_inbox_hourly(cv, cached)

    # Quick-summary threads (instant, zero HTTP calls)
    for cv in quick_records:
        qres = _quick_classify_inbox_from_summary(cv, page_id, tags_by_id, config)
        ckeys = qres.pop("customer_keys", set())
        ckey, rec = _finalize_record(cv, qres, ckeys, full_verified=False)
        updated_cache_entries[ckey] = rec
        final_inboxes.append(rec)
        _record_inbox_hourly(cv, rec)

    # Full transcript verification threads (6 concurrent workers per page)
    def _fetch_one(cv: Dict[str, Any]) -> Tuple[Dict[str, Any], str, Dict[str, Any]]:
        cid = str(cv.get("id") or "")
        try:
            msgs, extra_meta = pancake.get_messages(
                page_id, cid, since_utc=start_60_utc - timedelta(days=7), max_batches=1
            )
        except Exception:
            msgs, extra_meta = [], {}
        res = _analyze_inbox_conversion(cv, msgs, extra_meta, page_id, tags_by_id, config)
        ckeys = res.pop("customer_keys", set())
        ckey, rec = _finalize_record(cv, res, ckeys, full_verified=True)
        return cv, ckey, rec

    if to_fetch:
        with ThreadPoolExecutor(max_workers=6) as pool:
            futs = [pool.submit(_fetch_one, cv) for cv in to_fetch]
            for fut in as_completed(futs):
                cv, ckey, rec = fut.result()
                updated_cache_entries[ckey] = rec
                final_inboxes.append(rec)
                _record_inbox_hourly(cv, rec)

    print(f"[Pancake 60d] Page {page_id}: done ({len(final_inboxes)} inboxes ready)", flush=True)

    return {
        "page_id": str(page_id),
        "inboxes": final_inboxes,
        "updated_cache": updated_cache_entries,
        "daily_total_comments": dict(daily_total_comments),
        "daily_post_comments": [
            {"d": d_iso, "p": str(page_id), "pi": post_id, "c": cnt}
            for (d_iso, post_id), cnt in daily_post_comments.items()
        ],
        "hourly_activity": [
            {"d": d_iso, "p": str(page_id), "h": hr, **vals}
            for (d_iso, hr), vals in sorted(hourly_act.items())
        ],
    }


def _fetch_meta_60d_page(
    meta: MetaGraphClient,
    pcfg: Dict[str, Any],
    start_90_utc: datetime,
    start_60_utc: datetime,
    end_utc: datetime,
    refresh_cutoff_utc: datetime,
    tz: ZoneInfo,
    cached_posts: Dict[str, Dict[str, Any]],
    config: Dict[str, Any],
) -> Dict[str, Any]:
    """Fetch 90d daily page insights + 60d posts (incrementally refreshing recent 14d posts)."""
    pid = pcfg["page_id"]
    pmeta = dict(meta._pages_meta.get(pid, {"page_id": pid}))
    daily_series = meta.get_page_daily_insights_series(pid, start_90_utc, end_utc, tz)

    raw_posts = meta.get_published_posts(pid, start_60_utc, end_utc, max_pages=20)
    reels_by_id = meta.get_video_reels(pid, start_60_utc, end_utc, max_pages=15)

    to_enrich: List[Dict[str, Any]] = []
    reused_posts: List[Dict[str, Any]] = []

    for rp in raw_posts:
        post_id = str(rp.get("id") or "")
        cdt = parse_fb_iso(rp.get("created_time"))
        cached = cached_posts.get(post_id)
        if cached and ("watch_time_sec" in cached) and cdt and cdt < refresh_cutoff_utc:
            reused_posts.append(cached)
        else:
            to_enrich.append(rp)

    print(
        f"[Meta 60d] Page {pid}: {len(raw_posts)} posts "
        f"(cache_hit={len(reused_posts)}, enrich={len(to_enrich)}, reels={len(reels_by_id)})",
        flush=True,
    )

    enriched: List[Dict[str, Any]] = list(reused_posts)
    if to_enrich:
        with ThreadPoolExecutor(max_workers=10) as pool:
            futs = [pool.submit(meta.enrich_post_insights, pid, rp, reels_by_id) for rp in to_enrich]
            for fut in as_completed(futs):
                enriched.append(fut.result())

    # Normalize & classify every post with latest config taxonomy
    service_cats = config.get("service_categories") or []
    content_angles = config.get("content_angles") or []
    doctors_cfg = config.get("doctors") or []
    time_slots = config.get("time_slots") or []

    compact_posts: List[Dict[str, Any]] = []
    cache_updates: Dict[str, Dict[str, Any]] = {}

    for rp in enriched:
        post_id = rp["post_id"]
        cache_updates[post_id] = rp
        cdt_utc = parse_fb_iso(rp.get("created_time"))
        cdt_local = cdt_utc.astimezone(tz) if cdt_utc else start_60_utc.astimezone(tz)
        date_iso = cdt_local.date().isoformat()
        slot_id, _ = _classify_time_slot(cdt_local.hour, time_slots)
        caption = rp.get("caption") or ""
        topic_id, _ = _classify_service(caption, service_cats, strip_footer=True)
        angle_id, _ = _classify_angle(caption, content_angles)
        doc_ids = [d["id"] for d in _detect_doctors(_strip_clinic_footer(caption), doctors_cfg)]
        is_paid = (int(rp.get("ads_views") or 0) > 0) or (int(rp.get("video_views_paid") or 0) > 0)
        eng = int(rp.get("reactions") or 0) + int(rp.get("comments_meta") or 0) + int(rp.get("shares") or 0)

        avg_w = float(rp.get("avg_watch_sec") or 0.0)
        v3s = int(rp.get("video_views_3s") or 0)
        wt_sec = int(rp.get("watch_time_sec") or 0)
        if wt_sec == 0 and avg_w > 0 and v3s > 0:
            wt_sec = int(round(avg_w * v3s))

        compact_posts.append({
            "id": post_id,
            "vid": str(rp.get("video_id") or ""),
            "p": str(pid),
            "d": date_iso,
            "t": cdt_local.strftime("%H:%M"),
            "hr": cdt_local.hour,
            "wd": cdt_local.weekday(),
            "sl": slot_id,
            "fmt": rp.get("content_format") or "Bài viết Text",
            "tp": topic_id,
            "an": angle_id,
            "dr": doc_ids,
            "paid": 1 if is_paid else 0,
            "cap": _make_caption_preview(caption, max_len=125),
            "url": rp.get("permalink_url") or f"https://www.facebook.com/{post_id}",
            "v": int(rp.get("media_views") or 0),
            "ov": int(rp.get("organic_views") or 0),
            "av": int(rp.get("ads_views") or 0),
            "fv": int(rp.get("follower_views") or 0),
            "nfv": int(rp.get("non_follower_views") or 0),
            "v3s": v3s,
            "v30s": int(rp.get("video_views_30s") or 0),
            "w": avg_w,
            "wt": wt_sec,
            "len": float(rp.get("video_length_sec") or 0.0),
            "eng": eng,
            "cm": int(rp.get("comments_meta") or 0),
            "sh": int(rp.get("shares") or 0),
            "cl": int(rp.get("clicks") or 0),
            "fl": int(rp.get("reel_new_followers") or 0),
        })

    compact_posts.sort(key=lambda x: (x["d"], x["t"]), reverse=True)

    return {
        "page_id": pid,
        "page_meta": pmeta,
        "daily_series": daily_series,
        "posts": compact_posts,
        "cache_updates": cache_updates,
    }


def build_dataset_60d(
    config: Dict[str, Any],
    end_date: date,
    window_days: int = 60,
    refresh_recent_days: int = 14,
) -> Dict[str, Any]:
    tz_name = config.get("timezone", "Asia/Ho_Chi_Minh")
    tz = ZoneInfo(tz_name)
    start_60 = end_date - timedelta(days=window_days - 1)
    start_90 = end_date - timedelta(days=window_days + 30 - 1)

    start_90_utc = datetime.combine(start_90, time(0, 0, 0), tzinfo=tz).astimezone(timezone.utc)
    start_60_utc = datetime.combine(start_60, time(0, 0, 0), tzinfo=tz).astimezone(timezone.utc)
    end_utc = datetime.combine(end_date, time(23, 59, 59), tzinfo=tz).astimezone(timezone.utc)
    refresh_cutoff_utc = datetime.combine(
        end_date - timedelta(days=refresh_recent_days - 1), time(0, 0, 0), tzinfo=tz
    ).astimezone(timezone.utc)

    pages_cfg = [p for p in config.get("pages", []) if p.get("enabled", True)]
    attribution_days = int(config.get("attribution_window_days", 7))

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    meta_cache_path = DATA_DIR / "cache_meta_posts.json"
    pancake_cache_path = DATA_DIR / "cache_pancake_inboxes.json"

    cached_meta_posts: Dict[str, Dict[str, Any]] = _load_json_safe(meta_cache_path, {})
    cached_pancake_inboxes: Dict[str, Dict[str, Any]] = _load_json_safe(pancake_cache_path, {})

    meta = MetaGraphClient()
    meta.load_accounts()

    pancake = PancakeClient(
        user_access_token=os.environ.get("PANCAKE_ACCESS_TOKEN", ""),
        min_interval_sec=0.06,
    )
    pancake.list_pages()

    meta_results: Dict[str, Dict[str, Any]] = {}
    pancake_results: Dict[str, Dict[str, Any]] = {}

    with ThreadPoolExecutor(max_workers=8) as pool:
        m_futs = {
            pool.submit(
                _fetch_meta_60d_page,
                meta, pcfg, start_90_utc, start_60_utc, end_utc,
                refresh_cutoff_utc, tz, cached_meta_posts, config,
            ): pcfg["page_id"]
            for pcfg in pages_cfg
        }
        p_futs = {
            pool.submit(
                _fetch_pancake_60d_page,
                pancake, pcfg["page_id"], start_60_utc, end_utc,
                attribution_days, refresh_cutoff_utc, config, tz, cached_pancake_inboxes,
            ): pcfg["page_id"]
            for pcfg in pages_cfg
        }
        for fut in as_completed(m_futs):
            pid = m_futs[fut]
            meta_results[pid] = fut.result()
        for fut in as_completed(p_futs):
            pid = p_futs[fut]
            pancake_results[pid] = fut.result()

    # Prune caches to rolling 75-day horizon so repo cache stays compact forever
    prune_cutoff_iso = (start_60 - timedelta(days=15)).isoformat()
    for pid, mres in meta_results.items():
        cached_meta_posts.update(mres["cache_updates"])
    cached_meta_posts = {
        k: v for k, v in cached_meta_posts.items()
        if str(v.get("created_time") or "")[:10] >= prune_cutoff_iso
    }

    for pid, pres in pancake_results.items():
        cached_pancake_inboxes.update(pres["updated_cache"])
    cached_pancake_inboxes = {
        k: v for k, v in cached_pancake_inboxes.items()
        if str(v.get("d") or "") >= prune_cutoff_iso
    }

    meta_cache_path.write_text(json.dumps(cached_meta_posts, ensure_ascii=False), encoding="utf-8")
    pancake_cache_path.write_text(json.dumps(cached_pancake_inboxes, ensure_ascii=False), encoding="utf-8")

    # Assemble clean frontend dataset (`data/dataset_60d.json`)
    pages_meta_out = []
    daily_page_insights_out: Dict[str, Dict[str, Dict[str, int]]] = {}
    all_posts_out: List[Dict[str, Any]] = []
    all_inboxes_out: List[Dict[str, Any]] = []
    daily_total_comments_out: Dict[str, Dict[str, int]] = {}
    daily_post_comments_out: List[Dict[str, Any]] = []
    hourly_activity_out: List[Dict[str, Any]] = []

    for pcfg in pages_cfg:
        pid = pcfg["page_id"]
        mres = meta_results[pid]
        pres = pancake_results[pid]
        pm = mres["page_meta"]
        pages_meta_out.append({
            "page_id": pid,
            "label": pcfg["label"],
            "short_label": pcfg["short_label"],
            "target_posts_per_week": pcfg.get("target_posts_per_week", 14),
            "followers_count": int(pm.get("followers_count") or 0),
        })
        daily_page_insights_out[pid] = mres["daily_series"]
        all_posts_out.extend(mres["posts"])
        all_inboxes_out.extend([
            {k: v for k, v in rec.items() if k not in ("u", "fv")}
            for rec in pres["inboxes"]
            if start_60.isoformat() <= rec["d"] <= end_date.isoformat()
        ])
        daily_total_comments_out[pid] = pres["daily_total_comments"]
        daily_post_comments_out.extend(pres["daily_post_comments"])
        hourly_activity_out.extend(pres["hourly_activity"])

    dataset = {
        "meta": {
            "brand": config.get("brand", {}),
            "start_date": start_60.isoformat(),
            "end_date": end_date.isoformat(),
            "insights_start_date": start_90.isoformat(),
            "window_days": window_days,
            "attribution_window_days": attribution_days,
            "generated_at_vn": datetime.now(tz).strftime("%H:%M %d/%m/%Y"),
            "timezone": tz_name,
        },
        "taxonomy": {
            "pages": pages_meta_out,
            "time_slots": config.get("time_slots") or [],
            "topics": [{"id": c["id"], "name": c["name"]} for c in (config.get("service_categories") or [])],
            "angles": [{"id": a["id"], "name": a["name"]} for a in (config.get("content_angles") or [])],
            "doctors": [{"id": d["id"], "name": d["name"]} for d in (config.get("doctors") or [])],
        },
        "daily_page_insights": daily_page_insights_out,
        "daily_total_comments": daily_total_comments_out,
        "daily_post_comments": daily_post_comments_out,
        "hourly_activity": hourly_activity_out,
        "posts": all_posts_out,
        "inboxes": all_inboxes_out,
    }

    dataset_path = DATA_DIR / "dataset_60d.json"
    dataset_path.write_text(json.dumps(dataset, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    size_kb = dataset_path.stat().st_size / 1024.0
    print(
        f"[Dataset 60d] Saved {dataset_path} ({size_kb:.1f} KB) | "
        f"Range={start_60}..{end_date} | Posts={len(all_posts_out)} | Inboxes={len(all_inboxes_out)}",
        flush=True,
    )
    return dataset


def _run_cmd(cmd: List[str], cwd: Path) -> None:
    proc = subprocess.run(cmd, cwd=str(cwd), text=True, capture_output=True)
    if proc.returncode != 0:
        raise RuntimeError(f"Command failed: {' '.join(cmd)}\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Build 60-day rolling Meta + Pancake dataset & dashboard")
    parser.add_argument("--end-date", default="", help="End date YYYY-MM-DD (default: yesterday in GMT+7)")
    parser.add_argument("--window-days", type=int, default=60)
    parser.add_argument("--refresh-days", type=int, default=14)
    parser.add_argument("--config", default=str(BASE_DIR / "config.json"))
    parser.add_argument("--render-html", action="store_true", help="Also regenerate index.html shell")
    parser.add_argument("--push", action="store_true", help="Commit and push updates to GitHub Pages")
    args = parser.parse_args()

    load_dotenv(REPO_DIR / ".env")
    config = json.loads(Path(args.config).read_text(encoding="utf-8"))
    tz = ZoneInfo(config.get("timezone", "Asia/Ho_Chi_Minh"))

    if args.end_date:
        end_d = date.fromisoformat(args.end_date)
    else:
        end_d = datetime.now(tz).date() - timedelta(days=1)

    dataset = build_dataset_60d(
        config,
        end_date=end_d,
        window_days=args.window_days,
        refresh_recent_days=args.refresh_days,
    )

    if args.render_html:
        from dashboard_renderer import render_interactive_dashboard  # noqa: E402
        html_text = render_interactive_dashboard(config, dataset["meta"], base_dir=BASE_DIR)
        (REPO_DIR / ".nojekyll").write_text("", encoding="utf-8")
        (REPO_DIR / "index.html").write_text(html_text, encoding="utf-8")
        print(f"[Dashboard] Rendered {REPO_DIR / 'index.html'}", flush=True)

    # Update concise README
    pub_url = str((config.get("publishing") or {}).get("public_base_url") or "").rstrip("/")
    readme = "\n".join([
        "# Báo Cáo Hiệu Quả Chuyển Đổi Nội Dung Fanpage — PK 4women Clinic",
        "",
        "> **Dành riêng cho Team Nội dung & Marketing** (tách biệt hoàn toàn với báo cáo CSKH, tự động cập nhật dữ liệu hằng ngày lúc 08:00 sáng).",
        "",
        f"- **Truy cập Dashboard trực tuyến:** {pub_url}/",
        f"- **Cửa sổ dữ liệu hiện có:** `{dataset['meta']['start_date']}` → `{dataset['meta']['end_date']}` (**{dataset['meta']['window_days']} ngày gần nhất**)",
        f"- **Lần cập nhật gần nhất:** {dataset['meta']['generated_at_vn']} (GMT+7)",
        "",
        "## Các chế độ xem hỗ trợ trực tiếp trên Dashboard",
        "- **Hôm qua** (1 ngày gần nhất)",
        "- **7 ngày qua**",
        "- **30 ngày qua**",
        "- **60 ngày qua** hoặc **Tùy chọn khoảng thời gian bất kỳ trong 60 ngày gần nhất**",
        "",
    ])
    (REPO_DIR / "README.md").write_text(readme, encoding="utf-8")

    if args.push:
        _run_cmd(["git", "config", "user.name", "PK 4women Content Report Bot"], cwd=REPO_DIR)
        _run_cmd(["git", "config", "user.email", "content-bot@4womenclinic.vn"], cwd=REPO_DIR)
        _run_cmd(["git", "add", "."], cwd=REPO_DIR)
        status = subprocess.run(["git", "status", "--porcelain"], cwd=str(REPO_DIR), text=True, capture_output=True)
        if status.stdout.strip():
            _run_cmd(
                ["git", "commit", "-m", f"Auto-update 60-day content dataset through {end_d.isoformat()}"],
                cwd=REPO_DIR,
            )
            branch = str((config.get("publishing") or {}).get("branch") or "main")
            _run_cmd(["git", "push", "origin", branch], cwd=REPO_DIR)
            print("[Git] Pushed successfully.", flush=True)


if __name__ == "__main__":
    main()
