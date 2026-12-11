#!/usr/bin/env python3
"""
Content Performance & Conversion Attribution Analyzer for PK 4women Clinic.

Combines:
1. Meta Graph API v21.0 (Views, Organic/Ads, Follower/Non-follower, Video 3s/30s,
   Avg Watch Time, Reels replays & new followers, Posting Cadence & Timing)
2. Pancake API (Comment & Inbox conversations across 4 Facebook Fanpages,
   Comment->Inbox customer attribution, Ad Clicks attribution, and strict
   3-stage transcript-verified Booking Conversion Funnel:
   Connected -> Booking Intent [New vs Returning] -> Confirmed STT Booking)

Guarantees:
- 100% separated from CSKH SLA metrics (purely Content & Marketing KPIs).
- Zero customer PII stored or emitted in reports.
- Transparent attribution accounting (In-period Post, Evergreen Older Post,
  Click-to-Messenger Ads, Organic Direct Inbox by Topic).
"""

from __future__ import annotations

import re
import statistics
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, time, timedelta, timezone
from typing import Any, Dict, List, Optional, Set, Tuple
from zoneinfo import ZoneInfo

from meta_client import MetaGraphClient, parse_fb_iso
from pancake_client import PancakeClient, parse_utc_iso


HTML_TAG_REGEX = re.compile(r"<[^>]+>")
CONFIRMED_TIME_OR_STT_REGEX = re.compile(
    r"(?:stt\s*(?:khám)?\s*[:#\-]?\s*\d+)|"
    r"(?:thời\s*gian\s*khám\s*[:\-]?\s*[^\n]{3,})|"
    r"(?:lúc\s*\d{1,2}\s*(?:h|g|:)\s*\d{0,2})|"
    r"(?:\d{1,2}\s*/\s*\d{1,2}(?:\s*/\s*\d{2,4})?)",
    re.IGNORECASE,
)
CANCELLED_BOOKING_REGEX = re.compile(
    r"(?:hủy\s*lịch|huỷ\s*lịch|em\s*hủy|chị\s*hủy|không\s*qua\s*được\s*nữa|bận\s*đột\s*xuất.*hủy)",
    re.IGNORECASE,
)
REF_CODE_REGEX = re.compile(r"(?:ref\s*=\s*|#)(post_[a-z0-9_\-]+)", re.IGNORECASE)

VN_WEEKDAYS = {
    0: "Thứ 2",
    1: "Thứ 3",
    2: "Thứ 4",
    3: "Thứ 5",
    4: "Thứ 6",
    5: "Thứ 7",
    6: "CN",
}


def strip_html(text: str) -> str:
    if not text:
        return ""
    cleaned = HTML_TAG_REGEX.sub(" ", text)
    return re.sub(r"\s+", " ", cleaned).strip()


def _is_page_or_staff_message(msg: Dict[str, Any], page_id: str) -> bool:
    sender = msg.get("from") or {}
    if isinstance(sender, dict):
        if sender.get("admin_id") or sender.get("admin_name"):
            return True
        from_id = str(sender.get("id") or "")
        if from_id and from_id == str(page_id):
            return True
    if msg.get("is_page") is True or msg.get("sender_role") == "staff":
        return True
    return False


def _is_automated_message(msg: Dict[str, Any], auto_markers: List[str]) -> bool:
    if msg.get("is_automated") is True or msg.get("ai_generated") is True:
        return True
    sender = msg.get("from") or {}
    if isinstance(sender, dict):
        if sender.get("is_automated") is True or sender.get("ai_generated") is True:
            return True
    text = strip_html(str(msg.get("original_message") or msg.get("message") or "")).lower()
    for marker in auto_markers:
        if marker and marker.lower() in text:
            return True
    return False


def _extract_tags(conv: Dict[str, Any], tags_by_id: Dict[str, str]) -> List[str]:
    raw_tags = conv.get("tags") or []
    out: List[str] = []
    for item in raw_tags:
        if item is None:
            continue
        if isinstance(item, dict):
            name = str(item.get("text") or item.get("name") or "").strip()
            if not name and item.get("id") is not None:
                name = tags_by_id.get(str(item.get("id")), "")
            if name:
                out.append(name)
        else:
            name = tags_by_id.get(str(item), "")
            if name:
                out.append(name)
    return out


def _extract_customer_keys(conv: Dict[str, Any], extra_meta: Optional[Dict[str, Any]] = None) -> Set[str]:
    """Extract normalized non-PII customer identifiers for joining COMMENT -> INBOX."""
    keys: Set[str] = set()
    for fld in ("customer_id",):
        v = conv.get(fld)
        if v:
            keys.add(f"cid:{v}")
    frm = conv.get("from")
    if isinstance(frm, dict):
        if frm.get("id"):
            keys.add(f"fb:{frm['id']}")
    for c in conv.get("customers") or []:
        if isinstance(c, dict):
            if c.get("id"):
                keys.add(f"cid:{c['id']}")
            if c.get("fb_id"):
                keys.add(f"fb:{c['fb_id']}")
    if extra_meta:
        if extra_meta.get("global_id"):
            keys.add(f"gid:{extra_meta['global_id']}")
        for c in (extra_meta.get("customers") or []) + (extra_meta.get("conv_customers") or []):
            if isinstance(c, dict):
                if c.get("id"):
                    keys.add(f"cid:{c['id']}")
                if c.get("fb_id"):
                    keys.add(f"fb:{c['fb_id']}")
    return keys


def _strip_clinic_footer(text: str) -> str:
    """Remove boilerplate clinic contact signature appended to every 4Women post caption."""
    s = text or ""
    for sep in ("🏥", "____", "📍 Địa chỉ", "📍 Số 24"):
        idx = s.find(sep)
        if idx > 12:
            s = s[:idx]
    return s.strip()


def _normalize_for_nlp(text: str) -> str:
    """Normalize Facebook anti-moderation dot-splitting (e.g., 'â.m đạo' -> 'âm đạo')."""
    s = (text or "").lower()
    s = re.sub(r"(?<=[a-zà-ỹđ])\.(?=[a-zà-ỹđ])", "", s)
    return re.sub(r"\s+", " ", s).strip()


def _classify_service(text: str, service_categories: List[Dict[str, Any]], strip_footer: bool = False) -> Tuple[str, str]:
    src = _strip_clinic_footer(text) if strip_footer else (text or "")
    low = _normalize_for_nlp(src)
    best_id = "khac"
    best_name = "Chủ đề chung / Khác"
    best_hits = 0
    for cat in service_categories:
        kws = cat.get("keywords") or []
        if not kws:
            continue
        hits = sum(1 for kw in kws if kw.lower() in low)
        if hits > best_hits:
            best_hits = hits
            best_id = cat["id"]
            best_name = cat["name"]
    return best_id, best_name


def _classify_angle(text: str, content_angles: List[Dict[str, Any]]) -> Tuple[str, str]:
    low = _normalize_for_nlp(_strip_clinic_footer(text))
    best_id = "thuong_hieu"
    best_name = "Thương hiệu / Đời sống"
    best_hits = 0
    for ang in content_angles:
        kws = ang.get("keywords") or []
        if not kws:
            continue
        hits = sum(1 for kw in kws if kw.lower() in low)
        if hits > best_hits:
            best_hits = hits
            best_id = ang["id"]
            best_name = ang["name"]
    return best_id, best_name


def _detect_doctors(text: str, doctors_cfg: List[Dict[str, Any]]) -> List[Dict[str, str]]:
    low = (text or "").lower()
    found: List[Dict[str, str]] = []
    for doc in doctors_cfg:
        aliases = doc.get("aliases") or []
        if any(al.lower() in low for al in aliases):
            found.append({"id": doc["id"], "name": doc["name"]})
    return found


def _classify_time_slot(hour_local: int, slots: List[Dict[str, Any]]) -> Tuple[str, str]:
    for s in slots:
        sh = int(s["start_hour"])
        eh = int(s["end_hour"])
        h_adj = hour_local + 24 if (eh > 24 and hour_local < 6) else hour_local
        if sh <= h_adj < eh:
            return s["id"], s["label"]
    return "khuya", "Khuya (21h–06h)"


def _analyze_inbox_conversion(
    conv: Dict[str, Any],
    msgs: List[Dict[str, Any]],
    extra_meta: Dict[str, Any],
    page_id: str,
    tags_by_id: Dict[str, str],
    config: Dict[str, Any],
) -> Dict[str, Any]:
    """
    Evaluate an INBOX conversation against the strict 3-stage conversion funnel.
    Returns attribution hints + conversion booleans + clinical topic & doctors (NO PII).
    """
    kw_cfg = config.get("keywords") or {}
    tag_cfg = config.get("tags") or {}
    auto_markers = kw_cfg.get("auto_reply_markers") or []

    tags = _extract_tags(conv, tags_by_id)
    tags_low = [t.lower() for t in tags]

    cust_texts: List[str] = []
    staff_texts: List[str] = []
    has_cust_msg = False
    has_human_staff_msg = False

    for m in msgs:
        raw = strip_html(str(m.get("original_message") or m.get("message") or ""))
        is_staff = _is_page_or_staff_message(m, page_id)
        is_auto = _is_automated_message(m, auto_markers) if is_staff else False
        if is_staff:
            if not is_auto and raw:
                has_human_staff_msg = True
                staff_texts.append(raw)
        else:
            if raw or (m.get("attachments") or []):
                has_cust_msg = True
                if raw:
                    cust_texts.append(raw)

    if not cust_texts and not staff_texts:
        snippet = strip_html(str(conv.get("snippet") or ""))
        if snippet:
            cust_texts.append(snippet)

    cust_blob = "\n".join(cust_texts).lower()
    staff_blob = "\n".join(staff_texts).lower()
    full_blob = (cust_blob + "\n" + staff_blob).strip()

    # Check 1-way admin private reply (no customer response yet)
    is_two_way = has_cust_msg and has_human_staff_msg
    is_admin_only = (not has_cust_msg) and (has_human_staff_msg or len(msgs) > 0)

    # Pure medicine shipping check
    med_only_kws = kw_cfg.get("medicine_only_exclude") or []
    has_med_shipping = any(k in full_blob for k in med_only_kws)

    # Stage 3: Confirmed STT booking — strictly verify in staff transcript (NOT blindly tags)
    confirmed_phrases = kw_cfg.get("booking_confirmed") or []
    confirmed_in_transcript = False
    for st in staff_texts:
        stl = st.lower()
        # Exclude blank pasted booking templates where Thời gian khám / STT khám has empty value
        if "thời gian khám:" in stl and re.search(r"thời gian khám\s*:\s*(?:\n|$)", stl):
            # Only blank if no actual date/time appears anywhere in that message
            if not CONFIRMED_TIME_OR_STT_REGEX.search(stl):
                continue
        if any(p in stl for p in confirmed_phrases):
            if CONFIRMED_TIME_OR_STT_REGEX.search(stl) or "đặt lịch thành công" in stl or "đặt lịch hẹn thành công" in stl:
                confirmed_in_transcript = True
                break
        if "stt khám" in stl and re.search(r"stt\s*khám\s*[:#\-]?\s*\d+", stl):
            confirmed_in_transcript = True
            break

    # Check if customer cancelled after confirmation
    is_cancelled = False
    if confirmed_in_transcript and cust_texts:
        if CANCELLED_BOOKING_REGEX.search(cust_texts[-1].lower()):
            is_cancelled = True

    booking_confirmed = confirmed_in_transcript and (not is_cancelled) and (not (has_med_shipping and "đặt lịch" not in staff_blob))

    # Stage 2: Booking intent — strictly customer-side intent (or confirmed booking)
    intent_kws = kw_cfg.get("booking_intent") or []
    intent_tag_lows = [t.lower() for t in (tag_cfg.get("booking_intent") or []) + (tag_cfg.get("booking_confirmed") or [])]

    cust_has_intent_kw = any(k in cust_blob for k in intent_kws)
    has_intent_tag = any(t in intent_tag_lows for t in tags_low)
    # Exclude pure medicine shipping unless customer explicitly asks for in-clinic exam
    explicit_exam_kw = any(k in cust_blob for k in ("đặt lịch", "lịch khám", "qua khám", "đến khám", "siêu âm", "khám thai", "khám phụ khoa", "khám nam khoa", "lấy số"))
    if has_med_shipping and not explicit_exam_kw and not booking_confirmed:
        booking_intent = False
    else:
        booking_intent = booking_confirmed or cust_has_intent_kw or (has_cust_msg and has_intent_tag)

    # First visit vs Returning visit
    ret_kws = kw_cfg.get("returning_visit") or []
    first_kws = kw_cfg.get("first_visit") or []
    ret_tags = [t.lower() for t in (tag_cfg.get("returning_visit") or [])]
    first_tags = [t.lower() for t in (tag_cfg.get("first_visit") or [])]

    is_returning = any(k in full_blob for k in ret_kws) or any(t in ret_tags for t in tags_low)
    is_first = any(k in full_blob for k in first_kws) or any(t in first_tags for t in tags_low)
    if is_returning and not is_first:
        visit_type = "tai_kham"
    else:
        visit_type = "kham_moi"

    # Topic & doctor
    service_id, service_name = _classify_service(full_blob, config.get("service_categories") or [])
    doctors = _detect_doctors(full_blob, config.get("doctors") or [])

    # Attribution hints directly inside conversation / extra_meta
    direct_post_id = str(conv.get("post_id") or "")
    if not direct_post_id and isinstance(extra_meta.get("post"), dict):
        direct_post_id = str(extra_meta["post"].get("id") or "")

    # Check ad_ids / ads / ad_clicks
    ad_ids: List[str] = []
    for aid in conv.get("ad_ids") or []:
        if aid:
            ad_ids.append(str(aid))
    for ad in conv.get("ads") or []:
        if isinstance(ad, dict) and ad.get("ad_id"):
            ad_ids.append(str(ad["ad_id"]))
    for ac in extra_meta.get("ad_clicks") or []:
        if isinstance(ac, dict):
            if ac.get("ad_id"):
                ad_ids.append(str(ac["ad_id"]))
            if not direct_post_id and ac.get("post_id"):
                direct_post_id = str(ac["post_id"])
    has_ad_attribution = len(ad_ids) > 0

    # Check if customer used a ref code (e.g. post_20261210_noitiet)
    ref_match = REF_CODE_REGEX.search(cust_blob)
    ref_code = ref_match.group(1) if ref_match else ""

    return {
        "conv_id": str(conv.get("id") or ""),
        "page_id": str(page_id),
        "inserted_at": conv.get("inserted_at") or "",
        "updated_at": conv.get("updated_at") or "",
        "customer_keys": _extract_customer_keys(conv, extra_meta),
        "has_cust_msg": has_cust_msg,
        "is_two_way": is_two_way,
        "is_admin_only": is_admin_only,
        "booking_intent": booking_intent,
        "booking_confirmed": booking_confirmed,
        "is_cancelled": is_cancelled,
        "visit_type": visit_type,
        "service_id": service_id,
        "service_name": service_name,
        "doctors": doctors,
        "direct_post_id": direct_post_id,
        "has_ad_attribution": has_ad_attribution,
        "ad_ids": list(dict.fromkeys(ad_ids)),
        "ref_code": ref_code,
    }


def _fetch_pancake_page_data(
    pancake: PancakeClient,
    page_id: str,
    since_utc: datetime,
    until_utc: datetime,
    attribution_days: int,
    config: Dict[str, Any],
) -> Dict[str, Any]:
    """Fetch Pancake comments + inbox conversations for one Facebook page and analyze conversions."""
    since_ts = int(since_utc.timestamp())
    until_ts = int(until_utc.timestamp())
    lookback_ts = int((since_utc - timedelta(days=attribution_days)).timestamp())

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

    # Fetch conversations active in reporting window
    convs_in_period = pancake.get_conversations(page_id, since_ts, until_ts, max_pages=60)
    # Also fetch older comments in attribution lookback window to match Comment -> Inbox journeys
    comment_convs_lookback = pancake.get_conversations(
        page_id, lookback_ts, since_ts, conv_type="COMMENT", max_pages=30
    )

    # Deduplicate comments & build customer_key -> [(comment_dt, post_id)]
    comments_by_id: Dict[str, Dict[str, Any]] = {}
    comment_period_ids: Set[str] = set()
    for cv in convs_in_period:
        if cv.get("type") == "COMMENT":
            cid = str(cv.get("id") or "")
            if cid:
                comments_by_id[cid] = cv
                comment_period_ids.add(cid)
    for cv in comment_convs_lookback:
        if cv.get("type") == "COMMENT":
            cid = str(cv.get("id") or "")
            if cid and cid not in comments_by_id:
                comments_by_id[cid] = cv

    customer_to_comment_posts: Dict[str, List[Tuple[datetime, str]]] = defaultdict(list)
    comments_per_post_period: Dict[str, int] = defaultdict(int)
    comment_phone_per_post: Dict[str, int] = defaultdict(int)

    for cid, cv in comments_by_id.items():
        pid_post = str(cv.get("post_id") or "")
        if not pid_post:
            continue
        cdt = parse_utc_iso(cv.get("inserted_at")) or parse_utc_iso(cv.get("updated_at"))
        if cid in comment_period_ids:
            comments_per_post_period[pid_post] += 1
            if cv.get("has_phone"):
                comment_phone_per_post[pid_post] += 1
        ckeys = _extract_customer_keys(cv)
        if cdt:
            for ck in ckeys:
                customer_to_comment_posts[ck].append((cdt, pid_post))

    # Fetch messages for INBOX conversations active in period (parallelized per page)
    inbox_convs = [cv for cv in convs_in_period if cv.get("type") == "INBOX"]
    print(
        f"[Pancake] Page {page_id}: {len(inbox_convs)} INBOX, {len(comment_period_ids)} COMMENT in period "
        f"(+{len(comments_by_id) - len(comment_period_ids)} lookback comments)",
        flush=True,
    )
    inbox_analyzed: List[Dict[str, Any]] = []

    def _process_one_inbox(cv: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        cid = str(cv.get("id") or "")
        if not cid:
            return None
        msg_cnt = int(cv.get("message_count") or 0)
        if msg_cnt <= 1:
            msgs, extra_meta = [], {}
        else:
            try:
                msgs, extra_meta = pancake.get_messages(
                    page_id, cid, since_utc=since_utc - timedelta(days=14), max_batches=1
                )
            except Exception:
                msgs, extra_meta = [], {}

        res = _analyze_inbox_conversion(cv, msgs, extra_meta, page_id, tags_by_id, config)

        # Resolve attribution
        attributed_post_id = res["direct_post_id"]
        attribution_source = "direct_post" if attributed_post_id else ""

        if not attributed_post_id:
            inbox_dt = parse_utc_iso(cv.get("updated_at")) or parse_utc_iso(cv.get("inserted_at")) or until_utc
            best_match: Optional[Tuple[datetime, str]] = None
            for ck in res["customer_keys"]:
                for cdt, c_post_id in customer_to_comment_posts.get(ck, []):
                    delta_sec = (inbox_dt - cdt).total_seconds()
                    if -86400 <= delta_sec <= attribution_days * 86400:
                        if best_match is None or cdt > best_match[0]:
                            best_match = (cdt, c_post_id)
            if best_match:
                attributed_post_id = best_match[1]
                attribution_source = "comment_to_inbox"

        if not attributed_post_id:
            if res["has_ad_attribution"]:
                attribution_source = "paid_ad"
            else:
                attribution_source = "organic_direct"

        res["attributed_post_id"] = attributed_post_id
        res["attribution_source"] = attribution_source
        res.pop("customer_keys", None)
        return res

    with ThreadPoolExecutor(max_workers=4) as msg_pool:
        futs = [msg_pool.submit(_process_one_inbox, cv) for cv in inbox_convs]
        for fut in as_completed(futs):
            item = fut.result()
            if item is not None:
                inbox_analyzed.append(item)

    print(f"[Pancake] Page {page_id}: analyzed {len(inbox_analyzed)} INBOX conversations", flush=True)

    return {
        "page_id": str(page_id),
        "comment_convs_in_period": len(comment_period_ids),
        "comments_per_post_period": dict(comments_per_post_period),
        "comment_phone_per_post": dict(comment_phone_per_post),
        "inbox_analyzed": inbox_analyzed,
    }


def _pct(num: float, den: float) -> float:
    if not den:
        return 0.0
    return round((num / den) * 100.0, 2)


def _delta_pct(cur: float, prev: float) -> Optional[float]:
    if not prev:
        return None
    return round(((cur - prev) / prev) * 100.0, 1)


def _make_caption_preview(caption: str, max_len: int = 120) -> str:
    clean = re.sub(r"\s+", " ", _strip_clinic_footer(caption or "")).strip()
    if not clean:
        clean = re.sub(r"\s+", " ", (caption or "").strip())
    if not clean:
        return "(Bài đăng video/ảnh không có caption)"
    if len(clean) <= max_len:
        return clean
    return clean[: max_len - 1].rstrip() + "…"


def build_content_report(
    config: Dict[str, Any],
    start_date: date,
    end_date: date,
    period_mode: str = "weekly",
    meta_client: Optional[MetaGraphClient] = None,
    pancake_client: Optional[PancakeClient] = None,
) -> Dict[str, Any]:
    """
    Execute the full Meta + Pancake pipeline and return the structured report dictionary.
    """
    tz_name = config.get("timezone", "Asia/Ho_Chi_Minh")
    tz = ZoneInfo(tz_name)
    start_local = datetime.combine(start_date, time(0, 0, 0), tzinfo=tz)
    end_local = datetime.combine(end_date, time(23, 59, 59), tzinfo=tz)
    since_utc = start_local.astimezone(timezone.utc)
    until_utc = end_local.astimezone(timezone.utc)

    period_days = (end_date - start_date).days + 1
    prev_end_date = start_date - timedelta(days=1)
    prev_start_date = prev_end_date - timedelta(days=period_days - 1)
    prev_since_utc = datetime.combine(prev_start_date, time(0, 0, 0), tzinfo=tz).astimezone(timezone.utc)
    prev_until_utc = datetime.combine(prev_end_date, time(23, 59, 59), tzinfo=tz).astimezone(timezone.utc)

    pages_cfg = [p for p in config.get("pages", []) if p.get("enabled", True)]
    attribution_days = int(config.get("attribution_window_days", 7))

    meta = meta_client or MetaGraphClient()
    meta.load_accounts()

    pancake = pancake_client or PancakeClient(
        user_access_token=None if pancake_client else __import__("os").environ.get("PANCAKE_ACCESS_TOKEN", ""),
        min_interval_sec=0.08,
    )
    if not pancake.page_tokens:
        pancake.list_pages()

    # 1. Fetch Meta & Pancake data concurrently across all 4 pages
    meta_by_page: Dict[str, Dict[str, Any]] = {}
    pancake_by_page: Dict[str, Dict[str, Any]] = {}

    with ThreadPoolExecutor(max_workers=8) as pool:
        meta_futs = {
            pool.submit(
                meta.fetch_page_bundle,
                p["page_id"],
                since_utc,
                until_utc,
                prev_since_utc,
                prev_until_utc,
            ): p["page_id"]
            for p in pages_cfg
        }
        pancake_futs = {
            pool.submit(
                _fetch_pancake_page_data,
                pancake,
                p["page_id"],
                since_utc,
                until_utc,
                attribution_days,
                config,
            ): p["page_id"]
            for p in pages_cfg
        }
        for fut in as_completed(meta_futs):
            pid = meta_futs[fut]
            res_m = fut.result()
            meta_by_page[pid] = res_m
            print(f"[Meta] Page {pid}: {len(res_m.get('posts') or [])} posts fetched", flush=True)
        for fut in as_completed(pancake_futs):
            pid = pancake_futs[fut]
            pancake_by_page[pid] = fut.result()

    # 2. Join Meta posts with Pancake conversions
    all_posts: List[Dict[str, Any]] = []
    page_summaries: List[Dict[str, Any]] = []
    daily_posts_map: Dict[str, Dict[str, int]] = {}
    cur_d = start_date
    while cur_d <= end_date:
        daily_posts_map[cur_d.isoformat()] = {p["page_id"]: 0 for p in pages_cfg}
        cur_d += timedelta(days=1)

    # Attribution summary across all 4 pages
    attribution_buckets = {
        "in_period_post": {"label": "Gắn trực tiếp bài đăng trong kỳ", "inbox": 0, "two_way": 0, "intent": 0, "kham_moi": 0, "tai_kham": 0, "confirmed": 0},
        "evergreen_post": {"label": "Bài đăng kỳ trước (Evergreen)", "inbox": 0, "two_way": 0, "intent": 0, "kham_moi": 0, "tai_kham": 0, "confirmed": 0},
        "paid_ad": {"label": "Quảng cáo Click-to-Messenger", "inbox": 0, "two_way": 0, "intent": 0, "kham_moi": 0, "tai_kham": 0, "confirmed": 0},
        "organic_direct": {"label": "Inbox tự nhiên (xem trang/Reels)", "inbox": 0, "two_way": 0, "intent": 0, "kham_moi": 0, "tai_kham": 0, "confirmed": 0},
    }

    # All inbox conversations (for topic & doctor demand vs supply)
    all_inboxes: List[Dict[str, Any]] = []
    evergreen_post_stats: Dict[str, Dict[str, Any]] = {}

    service_cats = config.get("service_categories") or []
    content_angles = config.get("content_angles") or []
    doctors_cfg = config.get("doctors") or []
    time_slots = config.get("time_slots") or []

    for pcfg in pages_cfg:
        pid = pcfg["page_id"]
        mbundle = meta_by_page.get(pid, {})
        pbundle = pancake_by_page.get(pid, {})
        pmeta = mbundle.get("page_meta", {})
        pins = mbundle.get("page_insights", {})
        prev_ins = mbundle.get("prev_page_insights", {})
        raw_posts = mbundle.get("posts") or []
        inbox_list = pbundle.get("inbox_analyzed") or []
        comments_per_post = pbundle.get("comments_per_post_period") or {}
        comment_phone_per_post = pbundle.get("comment_phone_per_post") or {}

        # Index in-period posts by post_id (and also short numeric suffix for robust matching)
        post_lookup: Dict[str, Dict[str, Any]] = {}
        short_id_lookup: Dict[str, str] = {}
        page_posts: List[Dict[str, Any]] = []

        for rp in raw_posts:
            post_id = rp["post_id"]
            cdt_utc = parse_fb_iso(rp.get("created_time"))
            cdt_local = cdt_utc.astimezone(tz) if cdt_utc else start_local
            date_iso = cdt_local.date().isoformat()
            if date_iso in daily_posts_map:
                daily_posts_map[date_iso][pid] += 1

            slot_id, slot_label = _classify_time_slot(cdt_local.hour, time_slots)
            caption = rp.get("caption") or ""
            topic_id, topic_name = _classify_service(caption, service_cats, strip_footer=True)
            angle_id, angle_name = _classify_angle(caption, content_angles)
            doc_mentions = _detect_doctors(_strip_clinic_footer(caption), doctors_cfg)
            is_paid = (rp.get("ads_views", 0) > 0) or (rp.get("video_views_paid", 0) > 0)

            engagements = int(rp.get("reactions", 0)) + int(rp.get("comments_meta", 0)) + int(rp.get("shares", 0))
            media_views = int(rp.get("media_views", 0))
            eng_rate = _pct(engagements, media_views) if media_views > 0 else 0.0
            non_foll_pct = _pct(rp.get("non_follower_views", 0), rp.get("follower_views", 0) + rp.get("non_follower_views", 0))
            retention_pct = (
                _pct(rp.get("avg_watch_sec", 0.0), rp.get("video_length_sec", 0.0))
                if rp.get("video_length_sec", 0.0) > 0
                else 0.0
            )
            retention_pct = min(100.0, retention_pct)

            post_rec = {
                **rp,
                "page_label": pcfg["label"],
                "page_short": pcfg["short_label"],
                "published_local_iso": cdt_local.strftime("%Y-%m-%d %H:%M"),
                "published_date_vn": cdt_local.strftime("%d/%m"),
                "published_time_vn": cdt_local.strftime("%H:%M"),
                "weekday_idx": cdt_local.weekday(),
                "weekday_vn": VN_WEEKDAYS[cdt_local.weekday()],
                "hour_local": cdt_local.hour,
                "time_slot_id": slot_id,
                "time_slot_label": slot_label,
                "caption_preview": _make_caption_preview(caption),
                "topic_id": topic_id,
                "topic_name": topic_name,
                "angle_id": angle_id,
                "angle_name": angle_name,
                "doctors": doc_mentions,
                "traffic_type": "Paid Ads" if is_paid else "Organic",
                "is_paid": is_paid,
                "engagements": engagements,
                "engagement_rate": eng_rate,
                "non_follower_pct": non_foll_pct,
                "retention_pct": retention_pct,
                # Pancake conversion metrics (populated below)
                "pancake_comments": int(comments_per_post.get(post_id, 0)),
                "comment_phones": int(comment_phone_per_post.get(post_id, 0)),
                "inbox_total": 0,
                "inbox_two_way": 0,
                "booking_intent": 0,
                "kham_moi_intent": 0,
                "tai_kham_intent": 0,
                "booking_confirmed": 0,
                "kham_moi_confirmed": 0,
            }
            post_lookup[post_id] = post_rec
            if "_" in post_id:
                short_id_lookup[post_id.split("_", 1)[1]] = post_id
            if rp.get("video_id"):
                short_id_lookup[str(rp["video_id"])] = post_id
            page_posts.append(post_rec)

        # Match Pancake inboxes to posts or buckets
        page_inbox_total = 0
        page_two_way = 0
        page_admin_only = 0
        page_intent = 0
        page_kham_moi = 0
        page_tai_kham = 0
        page_confirmed = 0
        page_kham_moi_confirmed = 0
        page_post_attr_inbox = 0
        page_post_attr_confirmed = 0

        for inb in inbox_list:
            inb["page_label"] = pcfg["label"]
            inb["page_short"] = pcfg["short_label"]
            all_inboxes.append(inb)

            page_inbox_total += 1
            if inb["is_two_way"]:
                page_two_way += 1
            if inb["is_admin_only"]:
                page_admin_only += 1
            if inb["booking_intent"]:
                page_intent += 1
                if inb["visit_type"] == "kham_moi":
                    page_kham_moi += 1
                else:
                    page_tai_kham += 1
            if inb["booking_confirmed"]:
                page_confirmed += 1
                if inb["visit_type"] == "kham_moi":
                    page_kham_moi_confirmed += 1

            # Resolve post match
            attr_pid = inb.get("attributed_post_id") or ""
            matched_post: Optional[Dict[str, Any]] = None
            if attr_pid:
                if attr_pid in post_lookup:
                    matched_post = post_lookup[attr_pid]
                elif "_" in attr_pid and attr_pid.split("_", 1)[1] in short_id_lookup:
                    matched_post = post_lookup[short_id_lookup[attr_pid.split("_", 1)[1]]]
                elif attr_pid in short_id_lookup:
                    matched_post = post_lookup[short_id_lookup[attr_pid]]

            if matched_post is not None:
                bucket_key = "in_period_post"
                matched_post["inbox_total"] += 1
                if inb["is_two_way"]:
                    matched_post["inbox_two_way"] += 1
                if inb["booking_intent"]:
                    matched_post["booking_intent"] += 1
                    if inb["visit_type"] == "kham_moi":
                        matched_post["kham_moi_intent"] += 1
                    else:
                        matched_post["tai_kham_intent"] += 1
                if inb["booking_confirmed"]:
                    matched_post["booking_confirmed"] += 1
                    if inb["visit_type"] == "kham_moi":
                        matched_post["kham_moi_confirmed"] += 1
                if inb["has_ad_attribution"]:
                    matched_post["is_paid"] = True
                    matched_post["traffic_type"] = "Paid Ads"
                page_post_attr_inbox += 1
                if inb["booking_confirmed"]:
                    page_post_attr_confirmed += 1
            elif attr_pid:
                bucket_key = "evergreen_post"
                ev = evergreen_post_stats.setdefault(
                    attr_pid,
                    {
                        "post_id": attr_pid,
                        "page_id": pid,
                        "page_short": pcfg["short_label"],
                        "permalink_url": f"https://www.facebook.com/{attr_pid}",
                        "comments_in_period": int(comments_per_post.get(attr_pid, 0)),
                        "inbox_total": 0,
                        "booking_intent": 0,
                        "booking_confirmed": 0,
                        "topics": defaultdict(int),
                    },
                )
                ev["inbox_total"] += 1
                if inb["booking_intent"]:
                    ev["booking_intent"] += 1
                if inb["booking_confirmed"]:
                    ev["booking_confirmed"] += 1
                ev["topics"][inb["service_name"]] += 1
                page_post_attr_inbox += 1
                if inb["booking_confirmed"]:
                    page_post_attr_confirmed += 1
            elif inb["attribution_source"] == "paid_ad":
                bucket_key = "paid_ad"
            else:
                bucket_key = "organic_direct"

            bk = attribution_buckets[bucket_key]
            bk["inbox"] += 1
            if inb["is_two_way"]:
                bk["two_way"] += 1
            if inb["booking_intent"]:
                bk["intent"] += 1
                if inb["visit_type"] == "kham_moi":
                    bk["kham_moi"] += 1
                else:
                    bk["tai_kham"] += 1
            if inb["booking_confirmed"]:
                bk["confirmed"] += 1

        # Also check comments on in-period posts using short_id fallback if exact post_id missed
        for post_rec in page_posts:
            post_rec["conv_rate_from_intent"] = _pct(post_rec["booking_confirmed"], post_rec["booking_intent"])
            post_rec["conv_per_10k_views"] = round((post_rec["booking_intent"] / post_rec["media_views"]) * 10000, 2) if post_rec["media_views"] > 0 else 0.0
            all_posts.append(post_rec)

        # Posting cadence for this page
        posts_count = len(page_posts)
        active_days = len({p["published_local_iso"][:10] for p in page_posts})
        posts_per_week = round(posts_count * 7.0 / max(1, period_days), 1)
        post_views_sum = sum(p["media_views"] for p in page_posts)
        avg_views_per_post = round(post_views_sum / posts_count) if posts_count else 0
        post_eng_sum = sum(p["engagements"] for p in page_posts)
        watch_secs = [p["avg_watch_sec"] for p in page_posts if p["avg_watch_sec"] > 0]
        avg_watch_sec = round(statistics.mean(watch_secs), 1) if watch_secs else 0.0

        foll_v = pins.get("page_follower_views", 0)
        non_foll_v = pins.get("page_non_follower_views", 0)
        non_foll_share = _pct(non_foll_v, foll_v + non_foll_v)
        ads_v = pins.get("page_ads_views", 0)
        org_v = pins.get("page_organic_views", 0)
        organic_share = _pct(org_v, org_v + ads_v)

        page_summaries.append({
            "page_id": pid,
            "label": pcfg["label"],
            "short_label": pcfg["short_label"],
            "followers_count": pmeta.get("followers_count", 0),
            "new_followers": pins.get("page_new_followers", 0),
            "prev_new_followers": prev_ins.get("page_new_followers", 0),
            "posts_count": posts_count,
            "prev_posts_count": mbundle.get("prev_post_count", 0),
            "target_posts_per_week": pcfg.get("target_posts_per_week", 14),
            "posts_per_week": posts_per_week,
            "active_posting_days": active_days,
            "period_days": period_days,
            "reels_count": sum(1 for p in page_posts if p["is_reel"]),
            "video_count": sum(1 for p in page_posts if p["is_video"] and not p["is_reel"]),
            "photo_text_count": sum(1 for p in page_posts if not p["is_video"]),
            "page_media_views": pins.get("page_media_views", 0),
            "prev_page_media_views": prev_ins.get("page_media_views", 0),
            "views_delta_pct": _delta_pct(pins.get("page_media_views", 0), prev_ins.get("page_media_views", 0)),
            "page_organic_views": org_v,
            "page_ads_views": ads_v,
            "organic_share_pct": organic_share,
            "non_follower_share_pct": non_foll_share,
            "page_video_views_3s": pins.get("page_video_views_3s", 0),
            "page_post_engagements": pins.get("page_post_engagements", 0),
            "post_views_sum": post_views_sum,
            "avg_views_per_post": avg_views_per_post,
            "post_eng_sum": post_eng_sum,
            "avg_watch_sec": avg_watch_sec,
            "pancake_comments": pbundle.get("comment_convs_in_period", 0),
            "inbox_total": page_inbox_total,
            "inbox_two_way": page_two_way,
            "inbox_admin_only": page_admin_only,
            "post_attr_inbox": page_post_attr_inbox,
            "post_attr_confirmed": page_post_attr_confirmed,
            "booking_intent": page_intent,
            "kham_moi_intent": page_kham_moi,
            "tai_kham_intent": page_tai_kham,
            "booking_confirmed": page_confirmed,
            "kham_moi_confirmed": page_kham_moi_confirmed,
            "intent_rate_pct": _pct(page_intent, page_inbox_total),
            "close_rate_pct": _pct(page_confirmed, page_intent),
            "bookings_per_post": round(page_confirmed / posts_count, 2) if posts_count else 0.0,
            "inboxes_per_post": round(page_inbox_total / posts_count, 2) if posts_count else 0.0,
        })

    # 3. Aggregate Top-Level KPIs (Single Source of Truth = sum of pages)
    total_posts = sum(p["posts_count"] for p in page_summaries)
    prev_total_posts = sum(p["prev_posts_count"] for p in page_summaries)
    total_page_views = sum(p["page_media_views"] for p in page_summaries)
    prev_total_page_views = sum(p["prev_page_media_views"] for p in page_summaries)
    total_organic_views = sum(p["page_organic_views"] for p in page_summaries)
    total_ads_views = sum(p["page_ads_views"] for p in page_summaries)
    total_video_views_3s = sum(p["page_video_views_3s"] for p in page_summaries)
    total_engagements = sum(p["page_post_engagements"] for p in page_summaries)
    total_new_followers = sum(p["new_followers"] for p in page_summaries)
    prev_total_new_followers = sum(p["prev_new_followers"] for p in page_summaries)
    total_followers_now = sum(p["followers_count"] for p in page_summaries)

    total_comments_pancake = sum(p["pancake_comments"] for p in page_summaries)
    total_inbox = sum(p["inbox_total"] for p in page_summaries)
    total_two_way = sum(p["inbox_two_way"] for p in page_summaries)
    total_intent = sum(p["booking_intent"] for p in page_summaries)
    total_kham_moi = sum(p["kham_moi_intent"] for p in page_summaries)
    total_tai_kham = sum(p["tai_kham_intent"] for p in page_summaries)
    total_confirmed = sum(p["booking_confirmed"] for p in page_summaries)
    total_kham_moi_confirmed = sum(p["kham_moi_confirmed"] for p in page_summaries)

    all_watch_secs = [p["avg_watch_sec"] for p in all_posts if p["avg_watch_sec"] > 0]
    overall_avg_watch = round(statistics.mean(all_watch_secs), 1) if all_watch_secs else 0.0
    total_post_foll_v = sum(p["follower_views"] for p in all_posts)
    total_post_non_foll_v = sum(p["non_follower_views"] for p in all_posts)

    kpi = {
        "total_pages": len(page_summaries),
        "period_days": period_days,
        "total_posts": total_posts,
        "prev_total_posts": prev_total_posts,
        "posts_delta_pct": _delta_pct(total_posts, prev_total_posts),
        "posts_per_week": round(total_posts * 7.0 / max(1, period_days), 1),
        "posts_per_day": round(total_posts / max(1, period_days), 1),
        "total_page_views": total_page_views,
        "prev_total_page_views": prev_total_page_views,
        "views_delta_pct": _delta_pct(total_page_views, prev_total_page_views),
        "total_post_views": sum(p["media_views"] for p in all_posts),
        "avg_views_per_post": round(sum(p["media_views"] for p in all_posts) / total_posts) if total_posts else 0,
        "total_organic_views": total_organic_views,
        "total_ads_views": total_ads_views,
        "organic_share_pct": _pct(total_organic_views, total_organic_views + total_ads_views),
        "non_follower_share_pct": _pct(total_post_non_foll_v, total_post_foll_v + total_post_non_foll_v),
        "total_video_views_3s": total_video_views_3s,
        "overall_avg_watch_sec": overall_avg_watch,
        "total_engagements": total_engagements,
        "total_followers_now": total_followers_now,
        "total_new_followers": total_new_followers,
        "new_followers_delta_pct": _delta_pct(total_new_followers, prev_total_new_followers),
        "total_comments_pancake": total_comments_pancake,
        "total_inbox": total_inbox,
        "total_two_way": total_two_way,
        "total_intent": total_intent,
        "total_kham_moi": total_kham_moi,
        "total_tai_kham": total_tai_kham,
        "kham_moi_share_pct": _pct(total_kham_moi, total_intent),
        "total_confirmed": total_confirmed,
        "total_kham_moi_confirmed": total_kham_moi_confirmed,
        "intent_rate_pct": _pct(total_intent, total_inbox),
        "close_rate_pct": _pct(total_confirmed, total_intent),
        "overall_inbox_to_booking_pct": _pct(total_confirmed, total_inbox),
        "bookings_per_post": round(total_confirmed / total_posts, 2) if total_posts else 0.0,
        "direct_post_attr_share_pct": _pct(
            attribution_buckets["in_period_post"]["inbox"] + attribution_buckets["evergreen_post"]["inbox"],
            total_inbox,
        ),
    }

    # 4. Breakdown by Format
    fmt_groups: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for p in all_posts:
        fmt_groups[p["content_format"]].append(p)
    format_breakdown = []
    for fmt, plist in sorted(fmt_groups.items(), key=lambda kv: -len(kv[1])):
        vsum = sum(x["media_views"] for x in plist)
        esum = sum(x["engagements"] for x in plist)
        wlist = [x["avg_watch_sec"] for x in plist if x["avg_watch_sec"] > 0]
        nf_num = sum(x["non_follower_views"] for x in plist)
        nf_den = sum(x["non_follower_views"] + x["follower_views"] for x in plist)
        format_breakdown.append({
            "format": fmt,
            "posts": len(plist),
            "share_pct": _pct(len(plist), total_posts),
            "total_views": vsum,
            "avg_views": round(vsum / len(plist)) if plist else 0,
            "avg_engagements": round(esum / len(plist), 1) if plist else 0.0,
            "eng_rate_pct": _pct(esum, vsum),
            "non_follower_pct": _pct(nf_num, nf_den),
            "avg_watch_sec": round(statistics.mean(wlist), 1) if wlist else 0.0,
            "comments": sum(x["pancake_comments"] for x in plist),
            "inbox_attr": sum(x["inbox_total"] for x in plist),
            "intent_attr": sum(x["booking_intent"] for x in plist),
            "confirmed_attr": sum(x["booking_confirmed"] for x in plist),
        })

    # 5. Breakdown by Clinical Topic (Supply = Posts & Views vs Demand = All Fanpage Inboxes & Bookings!)
    topic_posts_map: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for p in all_posts:
        topic_posts_map[p["topic_id"]].append(p)
    topic_inboxes_map: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for inb in all_inboxes:
        topic_inboxes_map[inb["service_id"]].append(inb)

    topic_breakdown = []
    for cat in service_cats:
        cid = cat["id"]
        plist = topic_posts_map.get(cid, [])
        ilist = topic_inboxes_map.get(cid, [])
        vsum = sum(x["media_views"] for x in plist)
        esum = sum(x["engagements"] for x in plist)
        inb_cnt = len(ilist)
        int_cnt = sum(1 for x in ilist if x["booking_intent"])
        km_cnt = sum(1 for x in ilist if x["booking_intent"] and x["visit_type"] == "kham_moi")
        conf_cnt = sum(1 for x in ilist if x["booking_confirmed"])
        topic_breakdown.append({
            "topic_id": cid,
            "topic_name": cat["name"],
            "posts": len(plist),
            "post_share_pct": _pct(len(plist), total_posts),
            "total_views": vsum,
            "avg_views": round(vsum / len(plist)) if plist else 0,
            "engagements": esum,
            "post_attr_inbox": sum(x["inbox_total"] for x in plist),
            "total_inbox_demand": inb_cnt,
            "demand_share_pct": _pct(inb_cnt, total_inbox),
            "booking_intent": int_cnt,
            "kham_moi_intent": km_cnt,
            "booking_confirmed": conf_cnt,
            "close_rate_pct": _pct(conf_cnt, int_cnt),
        })
    topic_breakdown.sort(key=lambda x: (-x["booking_confirmed"], -x["booking_intent"], -x["total_views"]))

    # 6. Breakdown by Content Angle
    angle_map: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for p in all_posts:
        angle_map[p["angle_id"]].append(p)
    angle_breakdown = []
    for ang in content_angles:
        aid = ang["id"]
        plist = angle_map.get(aid, [])
        vsum = sum(x["media_views"] for x in plist)
        esum = sum(x["engagements"] for x in plist)
        angle_breakdown.append({
            "angle_id": aid,
            "angle_name": ang["name"],
            "posts": len(plist),
            "share_pct": _pct(len(plist), total_posts),
            "total_views": vsum,
            "avg_views": round(vsum / len(plist)) if plist else 0,
            "eng_rate_pct": _pct(esum, vsum),
            "comments": sum(x["pancake_comments"] for x in plist),
            "inbox_attr": sum(x["inbox_total"] for x in plist),
            "intent_attr": sum(x["booking_intent"] for x in plist),
            "confirmed_attr": sum(x["booking_confirmed"] for x in plist),
        })
    angle_breakdown.sort(key=lambda x: -x["posts"])

    # 7. Breakdown by Doctor (Content Appearances vs Patient Demand)
    doc_breakdown = []
    for dcfg in doctors_cfg:
        did = dcfg["id"]
        d_posts = [p for p in all_posts if any(d["id"] == did for d in p["doctors"])]
        d_inboxes = [i for i in all_inboxes if any(d["id"] == did for d in i["doctors"])]
        vsum = sum(x["media_views"] for x in d_posts)
        int_cnt = sum(1 for x in d_inboxes if x["booking_intent"])
        conf_cnt = sum(1 for x in d_inboxes if x["booking_confirmed"])
        doc_breakdown.append({
            "doctor_id": did,
            "doctor_name": dcfg["name"],
            "posts_mentioned": len(d_posts),
            "total_views": vsum,
            "avg_views": round(vsum / len(d_posts)) if d_posts else 0,
            "inbox_demand": len(d_inboxes),
            "booking_intent": int_cnt,
            "booking_confirmed": conf_cnt,
            "close_rate_pct": _pct(conf_cnt, int_cnt),
        })
    doc_breakdown.sort(key=lambda x: (-x["booking_confirmed"], -x["booking_intent"], -x["total_views"]))

    # 8. Posting Cadence & Golden Hours Heatmap (Weekday x TimeSlot)
    heatmap_cells: Dict[Tuple[int, str], Dict[str, Any]] = {}
    for w in range(7):
        for sl in time_slots:
            heatmap_cells[(w, sl["id"])] = {
                "weekday_idx": w,
                "weekday_vn": VN_WEEKDAYS[w],
                "slot_id": sl["id"],
                "slot_label": sl["label"],
                "posts": 0,
                "views": 0,
                "engagements": 0,
                "inbox_attr": 0,
                "intent_attr": 0,
                "confirmed_attr": 0,
            }
    for p in all_posts:
        cell = heatmap_cells[(p["weekday_idx"], p["time_slot_id"])]
        cell["posts"] += 1
        cell["views"] += p["media_views"]
        cell["engagements"] += p["engagements"]
        cell["inbox_attr"] += p["inbox_total"]
        cell["intent_attr"] += p["booking_intent"]
        cell["confirmed_attr"] += p["booking_confirmed"]

    for cell in heatmap_cells.values():
        cell["avg_views"] = round(cell["views"] / cell["posts"]) if cell["posts"] else 0

    slot_summary = []
    for sl in time_slots:
        s_posts = [p for p in all_posts if p["time_slot_id"] == sl["id"]]
        vsum = sum(x["media_views"] for x in s_posts)
        esum = sum(x["engagements"] for x in s_posts)
        slot_summary.append({
            "slot_id": sl["id"],
            "slot_label": sl["label"],
            "posts": len(s_posts),
            "share_pct": _pct(len(s_posts), total_posts),
            "total_views": vsum,
            "avg_views": round(vsum / len(s_posts)) if s_posts else 0,
            "avg_engagements": round(esum / len(s_posts), 1) if s_posts else 0.0,
            "inbox_attr": sum(x["inbox_total"] for x in s_posts),
            "intent_attr": sum(x["booking_intent"] for x in s_posts),
            "confirmed_attr": sum(x["booking_confirmed"] for x in s_posts),
        })

    daily_cadence = []
    for d_iso in sorted(daily_posts_map.keys()):
        dt_obj = date.fromisoformat(d_iso)
        counts = daily_posts_map[d_iso]
        daily_cadence.append({
            "date_iso": d_iso,
            "date_vn": dt_obj.strftime("%d/%m"),
            "weekday_vn": VN_WEEKDAYS[dt_obj.weekday()],
            "total": sum(counts.values()),
            "by_page": counts,
        })

    # 9. Diagnostic Post Lists
    top_conversion_posts = sorted(
        [p for p in all_posts if (p["booking_confirmed"] > 0 or p["booking_intent"] > 0 or p["inbox_total"] > 0)],
        key=lambda x: (-x["booking_confirmed"], -x["booking_intent"], -x["inbox_total"], -x["media_views"]),
    )[:8]

    top_viral_posts = sorted(
        all_posts,
        key=lambda x: (-x["media_views"], -x["engagements"]),
    )[:8]

    # High-reach / high-comment posts with ZERO attributed bookings (CTA / conversion optimization opportunities!)
    avg_v_threshold = max(1500, kpi["avg_views_per_post"])
    leaky_posts = sorted(
        [
            p for p in all_posts
            if p["booking_confirmed"] == 0 and (p["media_views"] >= avg_v_threshold or p["pancake_comments"] >= 3)
        ],
        key=lambda x: (-x["pancake_comments"], -x["media_views"]),
    )[:8]

    # Evergreen older posts that still generated bookings/inboxes this period
    evergreen_list = []
    for ev in evergreen_post_stats.values():
        top_topic = max(ev["topics"].items(), key=lambda kv: kv[1])[0] if ev["topics"] else "Chủ đề chung"
        evergreen_list.append({
            "post_id": ev["post_id"],
            "page_id": ev["page_id"],
            "page_short": ev["page_short"],
            "permalink_url": ev["permalink_url"],
            "comments_in_period": ev["comments_in_period"],
            "inbox_total": ev["inbox_total"],
            "booking_intent": ev["booking_intent"],
            "booking_confirmed": ev["booking_confirmed"],
            "top_topic": top_topic,
        })
    evergreen_list.sort(key=lambda x: (-x["booking_confirmed"], -x["booking_intent"], -x["inbox_total"]))

    # 10. Auto-generated Actionable Recommendations for Content Team
    recommendations: List[Dict[str, str]] = []

    best_slot = max([s for s in slot_summary if s["posts"] >= 2], key=lambda s: s["avg_views"], default=None)
    if best_slot:
        recommendations.append({
            "tag": "Khung giờ vàng",
            "title": f"Ưu tiên đẩy bài chủ lực vào khung {best_slot['slot_label']}",
            "detail": (
                f"Khung {best_slot['slot_label']} đang đạt trung bình {best_slot['avg_views']:,} lượt xem/bài "
                f"({best_slot['posts']} bài đăng, {best_slot['avg_engagements']} tương tác TB). "
                "Nên giữ nhịp đăng đều các video/Reels chuyển đổi vào khung giờ này."
            ).replace(",", "."),
        })

    # Topic supply-demand gap
    gap_topics = [
        t for t in topic_breakdown
        if t["topic_id"] != "khac" and t["booking_intent"] >= 3 and t["demand_share_pct"] > t["post_share_pct"] + 5
    ]
    if gap_topics:
        top_gap = gap_topics[0]
        recommendations.append({
            "tag": "Thiếu nguồn cung nội dung",
            "title": f"Tăng tỷ trọng bài viết nhóm {top_gap['topic_name']}",
            "detail": (
                f"Nhóm {top_gap['topic_name']} chiếm {top_gap['demand_share_pct']:.1f}% nhu cầu Inbox "
                f"({top_gap['booking_intent']} nhu cầu đặt lịch, {top_gap['booking_confirmed']} lịch chốt) "
                f"nhưng chỉ chiếm {top_gap['post_share_pct']:.1f}% lượng bài đăng ({top_gap['posts']} bài). "
                "Đây là cơ hội rõ ràng để sản xuất thêm Reels giải đáp & case thực tế."
            ).replace(".", ","),
        })

    # Leaky high-view posts
    if leaky_posts:
        top_leak = leaky_posts[0]
        recommendations.append({
            "tag": "Tối ưu CTA chuyển đổi",
            "title": f"Gắn CTA rõ ràng & bình luận ghim cho {len(leaky_posts)} bài nhiều View/Comment nhưng chưa chốt lịch",
            "detail": (
                f"Ví dụ bài trên {top_leak['page_short']} đạt {top_leak['media_views']:,} lượt xem "
                f"({top_leak['pancake_comments']} bình luận) nhưng chưa ghi nhận lịch hẹn chốt trực tiếp. "
                "Đề xuất ghim bình luận kèm link m.me/<page>?ref=post_... và từ khóa nhận lịch khám/bảng giá."
            ).replace(",", "."),
        })

    # Posting cadence check
    under_target = [p for p in page_summaries if p["posts_per_week"] < p["target_posts_per_week"] * 0.7]
    if under_target:
        names = ", ".join(f"{p['short_label']} ({p['posts_per_week']} bài/tuần)" for p in under_target)
        recommendations.append({
            "tag": "Kỷ luật tần suất",
            "title": "Bổ sung tần suất đăng ở các Fanpage dưới mục tiêu",
            "detail": (
                f"Các trang đang dưới 70% mục tiêu tần suất tuần: {names}. "
                "Nên rà soát lịch sản xuất để tránh các ngày trống bài liên tiếp làm tụt phân phối tự nhiên."
            ),
        })

    # Attribution improvement tip
    if kpi["direct_post_attr_share_pct"] < 40.0:
        recommendations.append({
            "tag": "Đo lường Attribution",
            "title": "Chuẩn hóa link m.me?ref= và từ khóa CTA để đo chính xác nguồn Inbox tự nhiên",
            "detail": (
                f"Hiện {kpi['direct_post_attr_share_pct']:.1f}% Inbox được gắn trực tiếp về bài đăng qua Comment/Post ID; "
                "phần lớn còn lại là khách xem Reels rồi tự bấm Nhắn tin. Thêm link m.me/<page>?ref=post_<mã> ở caption/comment ghim "
                "sẽ giúp đo chính xác 100% bài nào mang khách mới về phòng khám."
            ).replace(".", ","),
        })

    # Sort all_posts by media_views desc by default
    all_posts.sort(key=lambda x: (-x["media_views"], -x["booking_confirmed"]))

    period_label_vn = f"{start_date.strftime('%d/%m/%Y')} – {end_date.strftime('%d/%m/%Y')}"
    prev_label_vn = f"{prev_start_date.strftime('%d/%m/%Y')} – {prev_end_date.strftime('%d/%m/%Y')}"
    if period_mode == "monthly":
        period_title = f"Báo Cáo Tháng {start_date.strftime('%m/%Y')}"
        slug = start_date.strftime("thang-%m-%Y")
    else:
        iso_year, iso_week, _ = end_date.isocalendar()
        period_title = f"Báo Cáo Tuần {iso_week:02d}/{iso_year} ({start_date.strftime('%d/%m')} – {end_date.strftime('%d/%m/%Y')})"
        slug = f"{start_date.strftime('%d%m')}-{end_date.strftime('%d%m')}"

    return {
        "meta": {
            "brand": config.get("brand", {}),
            "period_mode": period_mode,
            "period_title": period_title,
            "period_label_vn": period_label_vn,
            "prev_label_vn": prev_label_vn,
            "start_date": start_date.isoformat(),
            "end_date": end_date.isoformat(),
            "slug": slug,
            "generated_at_vn": datetime.now(tz).strftime("%H:%M %d/%m/%Y"),
            "timezone": tz_name,
            "attribution_window_days": attribution_days,
        },
        "kpi": kpi,
        "pages": page_summaries,
        "attribution": attribution_buckets,
        "formats": format_breakdown,
        "topics": topic_breakdown,
        "angles": angle_breakdown,
        "doctors": doc_breakdown,
        "daily_cadence": daily_cadence,
        "time_slots": slot_summary,
        "heatmap": list(heatmap_cells.values()),
        "top_conversion_posts": top_conversion_posts,
        "top_viral_posts": top_viral_posts,
        "leaky_posts": leaky_posts,
        "evergreen_posts": evergreen_list[:10],
        "posts": all_posts,
        "recommendations": recommendations,
    }
