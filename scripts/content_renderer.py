#!/usr/bin/env python3
"""
Standalone Self-Contained HTML Report Renderer for PK 4women Clinic Content Team.

100% separated from CSKH SLA reports:
- Focuses strictly on Content Distribution (Meta Views, Organic/Ads, Non-follower,
  Video 3s/30s, Avg Watch Time, Followers, Posting Cadence & Golden Hours)
  and Conversion Funnel (Comment -> Inbox -> New/Returning Booking Intent -> Confirmed STT).
- Styled to PK 4women Clinic's official brand identity (#057079 Petrol Teal + #B5844C Gold).
- Interactive client-side filters, sorting, and archive switcher (zero external JS/CSS CDN).
"""

from __future__ import annotations

import base64
import html
import json
from pathlib import Path
from typing import Any, Dict, List, Optional


def _esc(val: Any) -> str:
    return html.escape(str(val if val is not None else ""), quote=True)


def _fmt_int(val: Any) -> str:
    try:
        n = int(round(float(val or 0)))
    except (TypeError, ValueError):
        return "0"
    return f"{n:,}".replace(",", ".")


def _fmt_dec(val: Any, digits: int = 1) -> str:
    try:
        f = float(val or 0.0)
    except (TypeError, ValueError):
        return "0"
    return f"{f:.{digits}f}".replace(".", ",")


def _fmt_pct(val: Any, digits: int = 1) -> str:
    return f"{_fmt_dec(val, digits)}%"


def _fmt_delta_badge(delta: Optional[float]) -> str:
    if delta is None:
        return '<span class="delta delta-flat">Kỳ đầu</span>'
    if delta > 0.5:
        return f'<span class="delta delta-up">▲ +{_fmt_dec(delta, 1)}%</span>'
    if delta < -0.5:
        return f'<span class="delta delta-down">▼ {_fmt_dec(delta, 1)}%</span>'
    return '<span class="delta delta-flat">≈ 0%</span>'


def _load_logo_html(brand: Dict[str, Any], base_dir: Path) -> str:
    candidates = []
    if brand.get("logo_path"):
        candidates.append(brand["logo_path"])
    candidates.extend(["logo_thumb.png", "logo.png"])
    for rel in candidates:
        p = Path(rel)
        if not p.is_absolute():
            p = base_dir / rel
        if p.exists() and p.is_file():
            ext = p.suffix.lower().lstrip(".")
            mime = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg", "webp": "image/webp", "svg": "image/svg+xml"}.get(ext, "image/png")
            b64 = base64.b64encode(p.read_bytes()).decode("ascii")
            return f'<img src="data:{mime};base64,{b64}" alt="{_esc(brand.get("name", "PK 4women Clinic"))}" class="brand-logo-img" />'
    return '<div class="brand-logo-fallback">4W</div>'


def _format_badge(fmt: str) -> str:
    cls = {
        "Reels": "b-reels",
        "Video thường": "b-video",
        "Ảnh đơn": "b-photo",
        "Album / Carousel": "b-album",
        "Chia sẻ / Link": "b-link",
    }.get(fmt, "b-neutral")
    return f'<span class="badge {cls}">{_esc(fmt)}</span>'


def render_content_html(report: Dict[str, Any], base_dir: Optional[Path] = None) -> str:
    base_dir = base_dir or Path(".")
    meta = report["meta"]
    brand = meta.get("brand", {})
    colors = brand.get("colors", {})
    kpi = report["kpi"]
    pages = report["pages"]
    attribution = report["attribution"]
    formats = report["formats"]
    topics = report["topics"]
    angles = report["angles"]
    doctors = report["doctors"]
    daily_cadence = report["daily_cadence"]
    time_slots = report["time_slots"]
    heatmap = report["heatmap"]
    top_conv = report["top_conversion_posts"]
    top_viral = report["top_viral_posts"]
    leaky = report["leaky_posts"]
    evergreen = report["evergreen_posts"]
    posts = report["posts"]
    recommendations = report["recommendations"]

    c_primary = colors.get("primary", "#057079")
    c_primary_dark = colors.get("primary_dark", "#034E55")
    c_primary_light = colors.get("primary_light", "#E4F3F4")
    c_cream = colors.get("cream", "#F0E0CA")
    c_gold = colors.get("gold", "#B5844C")
    c_accent = colors.get("accent", "#0E9488")
    c_bg = colors.get("bg", "#F5FAFA")
    c_surface = colors.get("surface", "#FFFFFF")
    c_border = colors.get("border", "#CBE2E5")
    c_text = colors.get("text", "#0E2A2E")
    c_muted = colors.get("muted", "#4A6A6E")

    logo_html = _load_logo_html(brand, base_dir)

    # Page colors for daily stacked chart
    page_palette = ["#057079", "#0E9488", "#B5844C", "#4F6D9A"]
    page_color_map = {p["page_id"]: page_palette[idx % len(page_palette)] for idx, p in enumerate(pages)}

    # --- Build Page Comparison Cards & Table ---
    page_rows_html = []
    for idx, p in enumerate(pages):
        cadence_pct = min(100.0, (p["posts_per_week"] / max(1, p["target_posts_per_week"])) * 100.0)
        cadence_cls = "ok" if cadence_pct >= 85 else ("warn" if cadence_pct >= 65 else "danger")
        dot_color = page_color_map[p["page_id"]]
        page_rows_html.append(f"""
        <tr>
          <td>
            <div class="page-cell">
              <span class="page-dot" style="background:{dot_color}"></span>
              <div>
                <div class="fw-600">{_esc(p["short_label"])}</div>
                <div class="sub-text">{_fmt_int(p["followers_count"])} followers • {_fmt_int(p["new_followers"])} mới</div>
              </div>
            </div>
          </td>
          <td class="num">
            <div class="fw-600">{_fmt_int(p["posts_count"])} bài</div>
            <div class="sub-text">{_fmt_dec(p["posts_per_week"])}/tuần • {p["active_posting_days"]}/{p["period_days"]} ngày</div>
            <div class="mini-bar"><span class="fill-{cadence_cls}" style="width:{cadence_pct:.0f}%"></span></div>
          </td>
          <td class="num">
            <div class="fw-600">{_fmt_int(p["page_media_views"])}</div>
            <div class="sub-text">{_fmt_delta_badge(p["views_delta_pct"])}</div>
          </td>
          <td class="num">
            <div class="fw-600">{_fmt_int(p["avg_views_per_post"])}</div>
            <div class="sub-text">Ngoài FL: {_fmt_pct(p["non_follower_share_pct"])}</div>
          </td>
          <td class="num">
            <div class="fw-600">{_fmt_dec(p["avg_watch_sec"])}s</div>
            <div class="sub-text">{p["reels_count"]} Reels / {p["video_count"]} Vid</div>
          </td>
          <td class="num">
            <div class="fw-600">{_fmt_int(p["page_post_engagements"])}</div>
            <div class="sub-text">Organic: {_fmt_pct(p["organic_share_pct"])}</div>
          </td>
          <td class="num">
            <div class="fw-600">{_fmt_int(p["inbox_total"])}</div>
            <div class="sub-text">{_fmt_int(p["pancake_comments"])} cmt • {_fmt_int(p["post_attr_inbox"])} gắn bài</div>
          </td>
          <td class="num">
            <div class="fw-600">{_fmt_int(p["booking_intent"])}</div>
            <div class="sub-text">Mới: {p["kham_moi_intent"]} • Tái: {p["tai_kham_intent"]}</div>
          </td>
          <td class="num">
            <div class="fw-700 text-primary">{_fmt_int(p["booking_confirmed"])}</div>
            <div class="sub-text">Chốt: {_fmt_pct(p["close_rate_pct"])} • {_fmt_dec(p["bookings_per_post"], 2)}/bài</div>
          </td>
        </tr>
        """)

    # --- Attribution Rows ---
    attr_order = ["in_period_post", "evergreen_post", "paid_ad", "organic_direct"]
    attr_rows_html = []
    for key in attr_order:
        bk = attribution[key]
        share = (bk["inbox"] / kpi["total_inbox"] * 100.0) if kpi["total_inbox"] else 0.0
        close_r = (bk["confirmed"] / bk["intent"] * 100.0) if bk["intent"] else 0.0
        attr_rows_html.append(f"""
        <tr>
          <td class="fw-600">{_esc(bk["label"])}</td>
          <td class="num">{_fmt_int(bk["inbox"])} <span class="sub-inline">({_fmt_pct(share)})</span></td>
          <td class="num">{_fmt_int(bk["two_way"])}</td>
          <td class="num">{_fmt_int(bk["intent"])} <span class="sub-inline">(Mới: {bk["kham_moi"]})</span></td>
          <td class="num fw-700 text-primary">{_fmt_int(bk["confirmed"])}</td>
          <td class="num">{_fmt_pct(close_r)}</td>
        </tr>
        """)

    # --- Daily Cadence Stacked Bar Chart ---
    max_daily_posts = max([d["total"] for d in daily_cadence] + [1])
    daily_bars_html = []
    for d in daily_cadence:
        segs = []
        for p in pages:
            cnt = d["by_page"].get(p["page_id"], 0)
            if cnt > 0:
                h_pct = (cnt / max_daily_posts) * 100.0
                segs.append(
                    f'<div class="bar-seg" style="height:{h_pct:.1f}%;background:{page_color_map[p["page_id"]]}" '
                    f'title="{_esc(p["short_label"])}: {cnt} bài"></div>'
                )
        daily_bars_html.append(f"""
        <div class="day-col">
          <div class="day-val">{d["total"]}</div>
          <div class="day-stack">{''.join(segs)}</div>
          <div class="day-lbl">{_esc(d["date_vn"])}<br/><span>{_esc(d["weekday_vn"])}</span></div>
        </div>
        """)

    legend_html = "".join(
        f'<span class="legend-item"><i style="background:{page_color_map[p["page_id"]]}"></i>{_esc(p["short_label"])}</span>'
        for p in pages
    )

    # --- Heatmap Weekday x Time Slot ---
    hm_lookup = {(c["weekday_idx"], c["slot_id"]): c for c in heatmap}
    max_hm_views = max([c["avg_views"] for c in heatmap] + [1])
    hm_header = "".join(f'<th>{_esc(sl["slot_label"])}</th>' for sl in time_slots)
    hm_rows = []
    weekdays_vn = ["Thứ 2", "Thứ 3", "Thứ 4", "Thứ 5", "Thứ 6", "Thứ 7", "CN"]
    for w_idx, w_name in enumerate(weekdays_vn):
        tds = [f'<td class="fw-600">{w_name}</td>']
        for sl in time_slots:
            cell = hm_lookup.get((w_idx, sl["slot_id"]), {"posts": 0, "avg_views": 0, "confirmed_attr": 0, "inbox_attr": 0})
            cnt = cell["posts"]
            avg_v = cell["avg_views"]
            if cnt == 0:
                tds.append('<td class="hm-cell hm-empty">—</td>')
            else:
                intensity = min(1.0, avg_v / max_hm_views)
                alpha = round(0.12 + 0.58 * intensity, 2)
                text_cls = "hm-dark" if intensity >= 0.65 else ""
                extra = f' • {cell["confirmed_attr"]} lịch' if cell["confirmed_attr"] > 0 else (f' • {cell["inbox_attr"]} ib' if cell["inbox_attr"] > 0 else "")
                tds.append(
                    f'<td class="hm-cell {text_cls}" style="background:rgba(5,112,121,{alpha})">'
                    f'<div class="hm-v">{_fmt_int(avg_v)}</div>'
                    f'<div class="hm-sub">{cnt} bài{extra}</div></td>'
                )
        hm_rows.append(f"<tr>{''.join(tds)}</tr>")

    slot_rows_html = []
    for sl in time_slots:
        slot_rows_html.append(f"""
        <tr>
          <td class="fw-600">{_esc(sl["slot_label"])}</td>
          <td class="num">{sl["posts"]} <span class="sub-inline">({_fmt_pct(sl["share_pct"])})</span></td>
          <td class="num fw-600">{_fmt_int(sl["avg_views"])}</td>
          <td class="num">{_fmt_dec(sl["avg_engagements"])}</td>
          <td class="num">{sl["inbox_attr"]}</td>
          <td class="num fw-700 text-primary">{sl["confirmed_attr"]}</td>
        </tr>
        """)

    # --- Format, Topic, Angle, Doctor Tables ---
    format_rows_html = []
    for f in formats:
        format_rows_html.append(f"""
        <tr>
          <td>{_format_badge(f["format"])}</td>
          <td class="num">{f["posts"]} <span class="sub-inline">({_fmt_pct(f["share_pct"])})</span></td>
          <td class="num fw-600">{_fmt_int(f["avg_views"])}</td>
          <td class="num">{_fmt_pct(f["non_follower_pct"])}</td>
          <td class="num">{_fmt_dec(f["avg_watch_sec"])}s</td>
          <td class="num">{_fmt_pct(f["eng_rate_pct"], 2)}</td>
          <td class="num">{f["comments"]}</td>
          <td class="num">{f["inbox_attr"]} / <strong class="text-primary">{f["confirmed_attr"]}</strong></td>
        </tr>
        """)

    topic_rows_html = []
    for t in topics:
        gap = t["demand_share_pct"] - t["post_share_pct"]
        if t["topic_id"] == "khac":
            gap_badge = '<span class="badge b-neutral">Chung</span>'
        elif gap >= 5:
            gap_badge = f'<span class="badge b-warn">Thiếu bài (+{_fmt_dec(gap)}%)</span>'
        elif gap <= -8:
            gap_badge = f'<span class="badge b-info">Đăng nhiều ({_fmt_dec(gap)}%)</span>'
        else:
            gap_badge = '<span class="badge b-ok">Cân bằng</span>'
        topic_rows_html.append(f"""
        <tr>
          <td class="fw-600">{_esc(t["topic_name"])}</td>
          <td class="num">{t["posts"]} <span class="sub-inline">({_fmt_pct(t["post_share_pct"])})</span></td>
          <td class="num">{_fmt_int(t["avg_views"])}</td>
          <td class="num">{t["total_inbox_demand"]} <span class="sub-inline">({_fmt_pct(t["demand_share_pct"])})</span></td>
          <td class="num">{t["booking_intent"]} <span class="sub-inline">(Mới: {t["kham_moi_intent"]})</span></td>
          <td class="num fw-700 text-primary">{t["booking_confirmed"]}</td>
          <td class="num">{_fmt_pct(t["close_rate_pct"])}</td>
          <td>{gap_badge}</td>
        </tr>
        """)

    angle_rows_html = []
    for a in angles:
        angle_rows_html.append(f"""
        <tr>
          <td class="fw-600">{_esc(a["angle_name"])}</td>
          <td class="num">{a["posts"]} <span class="sub-inline">({_fmt_pct(a["share_pct"])})</span></td>
          <td class="num fw-600">{_fmt_int(a["avg_views"])}</td>
          <td class="num">{_fmt_pct(a["eng_rate_pct"], 2)}</td>
          <td class="num">{a["comments"]}</td>
          <td class="num">{a["inbox_attr"]} / <strong class="text-primary">{a["confirmed_attr"]}</strong></td>
        </tr>
        """)

    doc_rows_html = []
    for d in doctors:
        doc_rows_html.append(f"""
        <tr>
          <td class="fw-600">{_esc(d["doctor_name"])}</td>
          <td class="num">{d["posts_mentioned"]}</td>
          <td class="num">{_fmt_int(d["avg_views"])}</td>
          <td class="num">{d["inbox_demand"]}</td>
          <td class="num">{d["booking_intent"]}</td>
          <td class="num fw-700 text-primary">{d["booking_confirmed"]}</td>
          <td class="num">{_fmt_pct(d["close_rate_pct"])}</td>
        </tr>
        """)

    # --- Diagnostic Post Cards Helper ---
    def _render_diag_cards(items: List[Dict[str, Any]], empty_msg: str, mode: str) -> str:
        if not items:
            return f'<div class="empty-box">{_esc(empty_msg)}</div>'
        cards = []
        for idx, p in enumerate(items, 1):
            metric_pill = ""
            if mode == "conv":
                metric_pill = f'<span class="pill pill-primary">{p["booking_confirmed"]} lịch • {p["booking_intent"]} nhu cầu • {p["inbox_total"]} ib</span>'
            elif mode == "viral":
                metric_pill = f'<span class="pill pill-gold">{_fmt_int(p["media_views"])} views • {_fmt_pct(p["non_follower_pct"])} mới</span>'
            else:
                metric_pill = f'<span class="pill pill-warn">{_fmt_int(p["media_views"])} views • {p["pancake_comments"]} cmt • 0 lịch</span>'

            watch_str = f' • Xem TB {_fmt_dec(p["avg_watch_sec"])}s' if p["avg_watch_sec"] > 0 else ""
            cards.append(f"""
            <div class="diag-card">
              <div class="diag-top">
                <div class="diag-rank">#{idx}</div>
                <div class="diag-meta">
                  <span class="fw-600">{_esc(p["page_short"])}</span>
                  <span>• {_esc(p["published_date_vn"])} {_esc(p["published_time_vn"])}</span>
                  {_format_badge(p["content_format"])}
                  <span class="badge b-neutral">{_esc(p["topic_name"])}</span>
                </div>
                {metric_pill}
              </div>
              <div class="diag-caption">{_esc(p["caption_preview"])}</div>
              <div class="diag-foot">
                <span>Views: <strong>{_fmt_int(p["media_views"])}</strong> ({_esc(p["traffic_type"])}) • Tương tác: <strong>{_fmt_int(p["engagements"])}</strong> • Cmt: <strong>{p["pancake_comments"]}</strong>{watch_str}</span>
                <a href="{_esc(p["permalink_url"])}" target="_blank" rel="noopener" class="ext-link">Xem bài ↗</a>
              </div>
            </div>
            """)
        return "".join(cards)

    evergreen_html = ""
    if evergreen:
        ev_rows = []
        for ev in evergreen[:6]:
            ev_rows.append(f"""
            <tr>
              <td class="fw-600">{_esc(ev["page_short"])}</td>
              <td>{_esc(ev["top_topic"])}</td>
              <td class="num">{ev["comments_in_period"]}</td>
              <td class="num">{ev["inbox_total"]}</td>
              <td class="num">{ev["booking_intent"]}</td>
              <td class="num fw-700 text-primary">{ev["booking_confirmed"]}</td>
              <td class="num"><a href="{_esc(ev["permalink_url"])}" target="_blank" rel="noopener" class="ext-link">Mở bài ↗</a></td>
            </tr>
            """)
        evergreen_html = f"""
        <div class="sub-card" style="margin-top:16px">
          <div class="sub-card-head">
            <h4>🌱 Bài đăng kỳ trước (Evergreen) tiếp tục sinh chuyển đổi trong kỳ</h4>
            <span class="sub-text">Các bài đăng trước {_esc(meta["start_date"])} vẫn nhận comment/inbox và tạo lịch hẹn</span>
          </div>
          <div class="table-wrap">
            <table>
              <thead>
                <tr><th>Fanpage</th><th>Chủ đề hỏi</th><th class="num">Cmt kỳ này</th><th class="num">Inbox</th><th class="num">Nhu cầu</th><th class="num">Chốt lịch</th><th class="num">Link</th></tr>
              </thead>
              <tbody>{''.join(ev_rows)}</tbody>
            </table>
          </div>
        </div>
        """

    # --- Recommendations ---
    rec_cards_html = "".join(
        f"""
        <div class="rec-card">
          <div class="rec-tag">{_esc(r["tag"])}</div>
          <div class="rec-title">{_esc(r["title"])}</div>
          <div class="rec-detail">{_esc(r["detail"])}</div>
        </div>
        """
        for r in recommendations
    )

    # --- Compact JSON for Interactive All-Posts Table ---
    posts_for_js = [
        {
            "id": p["post_id"],
            "page_id": p["page_id"],
            "page": p["page_short"],
            "dt": p["published_local_iso"],
            "dt_vn": f"{p['published_date_vn']} {p['published_time_vn']}",
            "wd": p["weekday_vn"],
            "fmt": p["content_format"],
            "topic": p["topic_name"],
            "angle": p["angle_name"],
            "traffic": p["traffic_type"],
            "caption": p["caption_preview"],
            "url": p["permalink_url"],
            "views": p["media_views"],
            "org_v": p["organic_views"],
            "ads_v": p["ads_views"],
            "nf_pct": p["non_follower_pct"],
            "v3s": p["video_views_3s"],
            "watch": p["avg_watch_sec"],
            "ret_pct": p["retention_pct"],
            "eng": p["engagements"],
            "er": p["engagement_rate"],
            "cmt": p["pancake_comments"],
            "ib": p["inbox_total"],
            "intent": p["booking_intent"],
            "km": p["kham_moi_intent"],
            "conf": p["booking_confirmed"],
        }
        for p in posts
    ]
    posts_json = json.dumps(posts_for_js, ensure_ascii=False).replace("</", "<\\/")

    page_filter_opts = "".join(
        f'<option value="{_esc(p["page_id"])}">{_esc(p["short_label"])}</option>' for p in pages
    )
    fmt_filter_opts = "".join(
        f'<option value="{_esc(f["format"])}">{_esc(f["format"])}</option>' for f in formats
    )
    topic_filter_opts = "".join(
        f'<option value="{_esc(t["topic_name"])}">{_esc(t["topic_name"])}</option>' for t in topics if t["posts"] > 0
    )

    return f"""<!DOCTYPE html>
<html lang="vi">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{_esc(meta["period_title"])} — {_esc(brand.get("name", "PK 4women Clinic"))}</title>
  <style>
    :root {{
      --primary: {c_primary};
      --primary-dark: {c_primary_dark};
      --primary-light: {c_primary_light};
      --cream: {c_cream};
      --gold: {c_gold};
      --accent: {c_accent};
      --bg: {c_bg};
      --surface: {c_surface};
      --border: {c_border};
      --text: {c_text};
      --muted: {c_muted};
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
      background: var(--bg);
      color: var(--text);
      line-height: 1.5;
      font-size: 14px;
    }}
    .wrap {{ max-width: 1320px; margin: 0 auto; padding: 20px 18px 48px; }}

    /* Header */
    .hero {{
      background: linear-gradient(135deg, var(--primary-dark) 0%, var(--primary) 65%, #0a858e 100%);
      color: #fff;
      border-radius: 18px;
      padding: 22px 26px;
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 16px;
      box-shadow: 0 10px 30px rgba(3, 78, 85, 0.16);
      margin-bottom: 20px;
    }}
    .hero-left {{ display: flex; align-items: center; gap: 16px; }}
    .brand-logo-img {{
      width: 58px; height: 58px; border-radius: 14px; object-fit: cover;
      background: #fff; padding: 3px; box-shadow: 0 4px 12px rgba(0,0,0,0.18);
    }}
    .brand-logo-fallback {{
      width: 58px; height: 58px; border-radius: 14px; background: var(--cream);
      color: var(--primary-dark); font-weight: 800; display: grid; place-items: center; font-size: 20px;
    }}
    .audience-pill {{
      display: inline-block; background: rgba(240, 224, 202, 0.22); border: 1px solid rgba(240, 224, 202, 0.5);
      color: var(--cream); padding: 2px 10px; border-radius: 99px; font-size: 11px; font-weight: 600;
      letter-spacing: 0.3px; margin-bottom: 6px;
    }}
    .hero h1 {{ margin: 0; font-size: 22px; font-weight: 800; letter-spacing: -0.2px; }}
    .hero-sub {{ opacity: 0.88; font-size: 13px; margin-top: 3px; }}
    .hero-right {{ display: flex; flex-direction: column; align-items: flex-end; gap: 8px; }}
    .period-badge {{
      background: rgba(255,255,255,0.14); border: 1px solid rgba(255,255,255,0.28);
      padding: 6px 12px; border-radius: 10px; font-size: 13px; font-weight: 600;
    }}
    .archive-row {{ display: flex; align-items: center; gap: 8px; font-size: 12px; }}
    .archive-select {{
      background: #fff; color: var(--text); border: none; border-radius: 8px;
      padding: 5px 10px; font-size: 12px; font-weight: 600; cursor: pointer;
    }}

    /* KPI Grid */
    .kpi-grid {{
      display: grid;
      grid-template-columns: repeat(4, minmax(0, 1fr));
      gap: 14px;
      margin-bottom: 20px;
    }}
    @media (max-width: 1024px) {{ .kpi-grid {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }} }}
    @media (max-width: 560px) {{ .kpi-grid {{ grid-template-columns: 1fr; }} }}
    .kpi-card {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 14px;
      padding: 15px 17px;
      box-shadow: 0 2px 8px rgba(5, 112, 121, 0.04);
      position: relative;
      overflow: hidden;
    }}
    .kpi-card.highlight {{
      background: linear-gradient(180deg, #ffffff 0%, #f0fafa 100%);
      border-color: var(--primary);
    }}
    .kpi-label {{ font-size: 12px; font-weight: 600; color: var(--muted); display: flex; justify-content: space-between; align-items: center; gap: 6px; }}
    .kpi-val {{ font-size: 26px; font-weight: 800; color: var(--text); margin: 6px 0 4px; letter-spacing: -0.5px; }}
    .kpi-card.highlight .kpi-val {{ color: var(--primary-dark); }}
    .kpi-sub {{ font-size: 12px; color: var(--muted); }}
    .delta {{ font-size: 11px; font-weight: 700; padding: 2px 7px; border-radius: 99px; white-space: nowrap; }}
    .delta-up {{ background: #DCFCE7; color: #166534; }}
    .delta-down {{ background: #FEE2E2; color: #991B1B; }}
    .delta-flat {{ background: #E2E8F0; color: #475569; }}

    /* Sections */
    .section {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 16px;
      padding: 20px 22px;
      margin-bottom: 20px;
      box-shadow: 0 2px 10px rgba(5, 112, 121, 0.04);
    }}
    .sec-head {{
      display: flex; flex-wrap: wrap; justify-content: space-between; align-items: baseline;
      gap: 10px; margin-bottom: 14px; padding-bottom: 10px; border-bottom: 1px solid var(--primary-light);
    }}
    .sec-head h2 {{ margin: 0; font-size: 17px; font-weight: 800; color: var(--primary-dark); }}
    .sec-desc {{ font-size: 12.5px; color: var(--muted); }}

    /* Tables */
    .table-wrap {{ overflow-x: auto; }}
    table {{ width: 100%; border-collapse: collapse; font-size: 13px; }}
    th {{
      text-align: left; font-size: 11.5px; font-weight: 700; text-transform: uppercase;
      letter-spacing: 0.3px; color: var(--muted); background: var(--bg);
      padding: 10px 10px; border-bottom: 2px solid var(--border); white-space: nowrap;
    }}
    td {{ padding: 10px 10px; border-bottom: 1px solid #EDF5F6; vertical-align: middle; }}
    tbody tr:hover {{ background: #F7FCFC; }}
    .num {{ text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }}
    .fw-600 {{ font-weight: 600; }}
    .fw-700 {{ font-weight: 700; }}
    .text-primary {{ color: var(--primary-dark); }}
    .sub-text {{ font-size: 11.5px; color: var(--muted); margin-top: 2px; }}
    .sub-inline {{ font-size: 11.5px; color: var(--muted); font-weight: 400; }}
    .page-cell {{ display: flex; align-items: center; gap: 9px; }}
    .page-dot {{ width: 10px; height: 10px; border-radius: 50%; flex-shrink: 0; }}
    .mini-bar {{ width: 76px; height: 5px; background: #E2EFEF; border-radius: 99px; margin-left: auto; margin-top: 4px; overflow: hidden; }}
    .mini-bar span {{ display: block; height: 100%; border-radius: 99px; }}
    .fill-ok {{ background: #0E9488; }}
    .fill-warn {{ background: #D97706; }}
    .fill-danger {{ background: #DC2626; }}

    /* Badges */
    .badge {{ display: inline-block; padding: 2px 8px; border-radius: 99px; font-size: 11px; font-weight: 700; white-space: nowrap; }}
    .b-reels {{ background: #EDE9FE; color: #5B21B6; }}
    .b-video {{ background: #DBEAFE; color: #1E40AF; }}
    .b-photo {{ background: #CCFBF1; color: #0F766E; }}
    .b-album {{ background: #FEF3C7; color: #92400E; }}
    .b-link {{ background: #E0F2FE; color: #0369A1; }}
    .b-neutral {{ background: #E2E8F0; color: #334155; }}
    .b-ok {{ background: #DCFCE7; color: #166534; }}
    .b-warn {{ background: #FEF3C7; color: #92400E; }}
    .b-info {{ background: #E0F2FE; color: #075985; }}

    /* Funnel */
    .funnel-grid {{
      display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 10px; margin-bottom: 18px;
    }}
    @media (max-width: 900px) {{ .funnel-grid {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }} }}
    .funnel-step {{
      background: var(--bg); border: 1px solid var(--border); border-radius: 12px;
      padding: 13px 14px; text-align: center;
    }}
    .funnel-step.final {{ background: var(--primary-light); border-color: var(--primary); }}
    .f-stage {{ font-size: 11px; font-weight: 700; text-transform: uppercase; color: var(--muted); }}
    .f-num {{ font-size: 22px; font-weight: 800; color: var(--primary-dark); margin: 4px 0 2px; }}
    .f-sub {{ font-size: 11.5px; color: var(--muted); }}

    /* Two-column layouts */
    .grid-2 {{ display: grid; grid-template-columns: 1fr 1fr; gap: 18px; }}
    @media (max-width: 960px) {{ .grid-2 {{ grid-template-columns: 1fr; }} }}
    .sub-card {{
      background: #FAFEFE; border: 1px solid #DFEEEE; border-radius: 12px; padding: 14px 16px;
    }}
    .sub-card-head {{ display: flex; flex-wrap: wrap; justify-content: space-between; align-items: baseline; gap: 8px; margin-bottom: 10px; }}
    .sub-card-head h4 {{ margin: 0; font-size: 14px; font-weight: 700; color: var(--primary-dark); }}

    /* Daily Cadence Chart */
    .cadence-chart {{
      display: flex; align-items: flex-end; justify-content: space-between; gap: 8px;
      height: 175px; padding: 12px 6px 4px; border-bottom: 1px solid var(--border);
    }}
    .day-col {{ flex: 1; display: flex; flex-direction: column; align-items: center; height: 100%; justify-content: flex-end; }}
    .day-val {{ font-size: 11.5px; font-weight: 700; color: var(--primary-dark); margin-bottom: 4px; }}
    .day-stack {{
      width: 100%; max-width: 34px; height: 110px; display: flex; flex-direction: column-reverse;
      gap: 2px; border-radius: 6px; overflow: hidden; background: #EDF6F6;
    }}
    .bar-seg {{ width: 100%; border-radius: 2px; transition: opacity 0.15s; }}
    .day-lbl {{ font-size: 11px; color: var(--muted); text-align: center; margin-top: 6px; line-height: 1.2; }}
    .day-lbl span {{ font-size: 10px; opacity: 0.85; }}
    .legend-bar {{ display: flex; flex-wrap: wrap; gap: 12px; margin-top: 10px; font-size: 12px; color: var(--muted); }}
    .legend-item {{ display: inline-flex; align-items: center; gap: 5px; }}
    .legend-item i {{ display: inline-block; width: 10px; height: 10px; border-radius: 3px; }}

    /* Heatmap */
    .hm-table th, .hm-table td {{ text-align: center; padding: 7px 6px; }}
    .hm-table td:first-child {{ text-align: left; }}
    .hm-cell {{ border-radius: 6px; }}
    .hm-empty {{ color: #94A3B8; background: #F8FAFC; }}
    .hm-v {{ font-weight: 700; font-size: 12.5px; }}
    .hm-sub {{ font-size: 10.5px; opacity: 0.85; }}
    .hm-dark {{ color: #fff; }}

    /* Diagnostic Tabs */
    .tab-bar {{ display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 14px; }}
    .tab-btn {{
      border: 1px solid var(--border); background: var(--bg); color: var(--text);
      padding: 7px 14px; border-radius: 99px; font-size: 13px; font-weight: 700; cursor: pointer;
    }}
    .tab-btn.active {{ background: var(--primary); color: #fff; border-color: var(--primary); }}
    .tab-panel {{ display: none; }}
    .tab-panel.active {{ display: block; }}
    .diag-grid {{ display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; }}
    @media (max-width: 860px) {{ .diag-grid {{ grid-template-columns: 1fr; }} }}
    .diag-card {{
      background: #FAFEFE; border: 1px solid var(--border); border-radius: 12px; padding: 13px 14px;
      display: flex; flex-direction: column; gap: 8px;
    }}
    .diag-top {{ display: flex; flex-wrap: wrap; align-items: center; gap: 7px; }}
    .diag-rank {{
      width: 24px; height: 24px; border-radius: 8px; background: var(--primary-light);
      color: var(--primary-dark); font-weight: 800; font-size: 12px; display: grid; place-items: center;
    }}
    .diag-meta {{ display: flex; flex-wrap: wrap; align-items: center; gap: 6px; font-size: 12px; flex: 1; }}
    .diag-caption {{ font-size: 13px; color: var(--text); line-height: 1.45; }}
    .diag-foot {{ display: flex; justify-content: space-between; align-items: center; gap: 10px; font-size: 12px; color: var(--muted); border-top: 1px dashed #DFEEEE; padding-top: 7px; }}
    .pill {{ padding: 3px 9px; border-radius: 99px; font-size: 11.5px; font-weight: 700; white-space: nowrap; }}
    .pill-primary {{ background: #CCFBF1; color: #0F766E; }}
    .pill-gold {{ background: #FEF3C7; color: #92400E; }}
    .pill-warn {{ background: #FEE2E2; color: #991B1B; }}
    .ext-link {{ color: var(--primary); font-weight: 700; text-decoration: none; white-space: nowrap; }}
    .ext-link:hover {{ text-decoration: underline; }}
    .empty-box {{ padding: 20px; text-align: center; color: var(--muted); background: var(--bg); border-radius: 10px; }}

    /* Filters for All Posts */
    .filter-bar {{
      display: flex; flex-wrap: wrap; gap: 10px; margin-bottom: 14px; align-items: center;
    }}
    .filter-bar select, .filter-bar input {{
      padding: 7px 11px; border: 1px solid var(--border); border-radius: 9px;
      font-size: 13px; background: #fff; color: var(--text);
    }}
    .filter-bar input {{ flex: 1; min-width: 200px; }}
    .count-chip {{ font-size: 12px; font-weight: 700; color: var(--primary-dark); background: var(--primary-light); padding: 5px 10px; border-radius: 99px; }}

    /* Recommendations */
    .rec-grid {{ display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; }}
    @media (max-width: 820px) {{ .rec-grid {{ grid-template-columns: 1fr; }} }}
    .rec-card {{
      background: linear-gradient(180deg, #FFFFFF 0%, #FAF7F2 100%);
      border: 1px solid #E5D5BE; border-left: 4px solid var(--gold);
      border-radius: 12px; padding: 14px 16px;
    }}
    .rec-tag {{ font-size: 11px; font-weight: 800; text-transform: uppercase; color: var(--gold); letter-spacing: 0.4px; }}
    .rec-title {{ font-size: 14px; font-weight: 700; color: var(--text); margin: 4px 0; }}
    .rec-detail {{ font-size: 12.5px; color: var(--muted); }}

    .footer {{
      text-align: center; font-size: 12px; color: var(--muted); margin-top: 26px; padding-top: 14px;
      border-top: 1px solid var(--border);
    }}
    @media print {{
      body {{ background: #fff; }}
      .no-print {{ display: none !important; }}
      .section {{ box-shadow: none; break-inside: avoid; }}
    }}
  </style>
</head>
<body>
<div class="wrap">

  <!-- HEADER -->
  <header class="hero">
    <div class="hero-left">
      {logo_html}
      <div>
        <div class="audience-pill">🎯 {_esc(brand.get("audience_badge", "Dành riêng cho Team Nội dung & Marketing"))}</div>
        <h1>{_esc(brand.get("report_title", "Báo Cáo Hiệu Quả Chuyển Đổi Nội Dung Fanpage"))}</h1>
        <div class="hero-sub">{_esc(meta["period_title"])} • So sánh kỳ trước ({_esc(meta["prev_label_vn"])})</div>
      </div>
    </div>
    <div class="hero-right">
      <div class="period-badge">📅 {_esc(meta["period_label_vn"])} ({kpi["period_days"]} ngày)</div>
      <div class="archive-row no-print">
        <span style="opacity:0.85">Lịch sử kỳ báo cáo:</span>
        <select id="archiveSelect" class="archive-select" aria-label="Chọn kỳ báo cáo">
          <option value="">{_esc(meta["period_title"])}</option>
        </select>
      </div>
    </div>
  </header>

  <!-- EXECUTIVE KPI STRIP -->
  <section class="kpi-grid">
    <div class="kpi-card">
      <div class="kpi-label"><span>📝 Tổng bài đăng (4 trang)</span>{_fmt_delta_badge(kpi["posts_delta_pct"])}</div>
      <div class="kpi-val">{_fmt_int(kpi["total_posts"])} <span style="font-size:14px;font-weight:600;color:var(--muted)">bài</span></div>
      <div class="kpi-sub">Tần suất: <strong>{_fmt_dec(kpi["posts_per_week"])} bài/tuần</strong> ({_fmt_dec(kpi["posts_per_day"])}/ngày)</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label"><span>👁 Tổng Views toàn trang</span>{_fmt_delta_badge(kpi["views_delta_pct"])}</div>
      <div class="kpi-val">{_fmt_int(kpi["total_page_views"])}</div>
      <div class="kpi-sub">Organic: <strong>{_fmt_pct(kpi["organic_share_pct"])}</strong> • Ads: {_fmt_pct(100.0 - kpi["organic_share_pct"])}</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label"><span>🚀 Views TB / bài & Khám phá mới</span></div>
      <div class="kpi-val">{_fmt_int(kpi["avg_views_per_post"])}</div>
      <div class="kpi-sub">Từ <strong>Ngoài Follower: {_fmt_pct(kpi["non_follower_share_pct"])}</strong></div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label"><span>🎬 Video ≥ 3s & Giữ chân TB</span></div>
      <div class="kpi-val">{_fmt_int(kpi["total_video_views_3s"])}</div>
      <div class="kpi-sub">Thời gian xem TB: <strong>{_fmt_dec(kpi["overall_avg_watch_sec"])} giây/video</strong></div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label"><span>➕ Followers mới</span>{_fmt_delta_badge(kpi["new_followers_delta_pct"])}</div>
      <div class="kpi-val">+{_fmt_int(kpi["total_new_followers"])}</div>
      <div class="kpi-sub">Tổng hiện tại: <strong>{_fmt_int(kpi["total_followers_now"])}</strong> followers</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label"><span>💬 Tương tác & Inbox Fanpage</span></div>
      <div class="kpi-val">{_fmt_int(kpi["total_inbox"])} <span style="font-size:14px;font-weight:600;color:var(--muted)">inbox</span></div>
      <div class="kpi-sub">Meta Eng: <strong>{_fmt_int(kpi["total_engagements"])}</strong> • Cmt Pancake: {_fmt_int(kpi["total_comments_pancake"])}</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label"><span>🩺 Nhu cầu đặt lịch (Khách mới)</span></div>
      <div class="kpi-val">{_fmt_int(kpi["total_intent"])} <span style="font-size:14px;font-weight:600;color:var(--muted)">ca</span></div>
      <div class="kpi-sub">Khám mới: <strong>{kpi["total_kham_moi"]} ({_fmt_pct(kpi["kham_moi_share_pct"])})</strong> • Tái khám: {kpi["total_tai_kham"]}</div>
    </div>
    <div class="kpi-card highlight">
      <div class="kpi-label"><span>✅ Lịch chốt thành công (STT)</span></div>
      <div class="kpi-val">{_fmt_int(kpi["total_confirmed"])} <span style="font-size:15px;font-weight:700">lịch</span></div>
      <div class="kpi-sub">Chốt/Nhu cầu: <strong>{_fmt_pct(kpi["close_rate_pct"])}</strong> • <strong>{_fmt_dec(kpi["bookings_per_post"], 2)} lịch/bài</strong></div>
    </div>
  </section>

  <!-- SECTION 1: 4 FANPAGES COMPARISON -->
  <section class="section">
    <div class="sec-head">
      <h2>1. So sánh hiệu quả nội dung theo từng Fanpage</h2>
      <span class="sec-desc">Kết hợp Meta Graph API (Views, Organic/Ads, Non-follower, Watch time) + Pancake API (Comment, Inbox, Chốt lịch STT)</span>
    </div>
    <div class="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Fanpage</th>
            <th class="num">Bài đăng & Tần suất</th>
            <th class="num">Views toàn trang</th>
            <th class="num">Views TB / bài</th>
            <th class="num">Xem TB / Định dạng</th>
            <th class="num">Tương tác Meta</th>
            <th class="num">Inbox & Cmt</th>
            <th class="num">Nhu cầu đặt lịch</th>
            <th class="num">Chốt lịch (STT)</th>
          </tr>
        </thead>
        <tbody>
          {''.join(page_rows_html)}
        </tbody>
      </table>
    </div>
  </section>

  <!-- SECTION 2: CONVERSION FUNNEL & ATTRIBUTION -->
  <section class="section">
    <div class="sec-head">
      <h2>2. Phễu chuyển đổi Nội dung & Phân bổ nguồn Attribution</h2>
      <span class="sec-desc">Xác minh trực tiếp từ nội dung hội thoại Pancake (loại bỏ đơn chỉ mua/ship thuốc & tin nhắn tự động)</span>
    </div>
    <div class="funnel-grid">
      <div class="funnel-step">
        <div class="f-stage">1. Phân phối (Views)</div>
        <div class="f-num">{_fmt_int(kpi["total_page_views"])}</div>
        <div class="f-sub">Organic {_fmt_pct(kpi["organic_share_pct"])}</div>
      </div>
      <div class="funnel-step">
        <div class="f-stage">2. Tương tác bài viết</div>
        <div class="f-num">{_fmt_int(kpi["total_engagements"])}</div>
        <div class="f-sub">{_fmt_int(kpi["total_comments_pancake"])} luồng bình luận</div>
      </div>
      <div class="funnel-step">
        <div class="f-stage">3. Kết nối Inbox</div>
        <div class="f-num">{_fmt_int(kpi["total_inbox"])}</div>
        <div class="f-sub">{_fmt_int(kpi["total_two_way"])} hội thoại 2 chiều</div>
      </div>
      <div class="funnel-step">
        <div class="f-stage">4. Nhu cầu đặt lịch</div>
        <div class="f-num">{_fmt_int(kpi["total_intent"])}</div>
        <div class="f-sub">{_fmt_pct(kpi["intent_rate_pct"])} trên Inbox • {kpi["total_kham_moi"]} mới</div>
      </div>
      <div class="funnel-step final">
        <div class="f-stage">5. Chốt lịch (STT)</div>
        <div class="f-num">{_fmt_int(kpi["total_confirmed"])}</div>
        <div class="f-sub">{_fmt_pct(kpi["close_rate_pct"])} chốt/nhu cầu • {kpi["total_kham_moi_confirmed"]} mới</div>
      </div>
    </div>

    <div class="sub-card">
      <div class="sub-card-head">
        <h4>Nguồn phát sinh Inbox & Chuyển đổi đặt lịch</h4>
        <span class="sub-text">Cửa sổ ghép nối Comment → Inbox: {meta["attribution_window_days"]} ngày</span>
      </div>
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Nguồn Attribution</th>
              <th class="num">Inbox phát sinh</th>
              <th class="num">Hội thoại 2 chiều</th>
              <th class="num">Nhu cầu đặt lịch</th>
              <th class="num">Chốt lịch STT</th>
              <th class="num">Tỷ lệ chốt / Nhu cầu</th>
            </tr>
          </thead>
          <tbody>{''.join(attr_rows_html)}</tbody>
        </table>
      </div>
    </div>
    {evergreen_html}
  </section>

  <!-- SECTION 3: POSTING FREQUENCY & GOLDEN HOURS -->
  <section class="section">
    <div class="sec-head">
      <h2>3. Nhịp đăng bài hằng ngày & Khung giờ vàng</h2>
      <span class="sec-desc">Giúp team Nội dung tối ưu lịch lên bài theo ngày trong tuần và khung giờ có Views TB cao nhất</span>
    </div>
    <div class="grid-2">
      <div class="sub-card">
        <div class="sub-card-head">
          <h4>Số bài đăng theo ngày (tách 4 Fanpage)</h4>
          <span class="sub-text">Tổng: {kpi["total_posts"]} bài / {kpi["period_days"]} ngày</span>
        </div>
        <div class="cadence-chart">{''.join(daily_bars_html)}</div>
        <div class="legend-bar">{legend_html}</div>
      </div>
      <div class="sub-card">
        <div class="sub-card-head">
          <h4>Hiệu quả theo khung giờ đăng</h4>
          <span class="sub-text">Giờ Việt Nam (GMT+7)</span>
        </div>
        <div class="table-wrap">
          <table>
            <thead>
              <tr><th>Khung giờ</th><th class="num">Số bài</th><th class="num">Views TB/bài</th><th class="num">Tương tác TB</th><th class="num">Inbox gắn bài</th><th class="num">Chốt lịch</th></tr>
            </thead>
            <tbody>{''.join(slot_rows_html)}</tbody>
          </table>
        </div>
      </div>
    </div>

    <div class="sub-card" style="margin-top:16px">
      <div class="sub-card-head">
        <h4>Heatmap Thứ × Khung giờ đăng (Views TB/bài & Số bài)</h4>
        <span class="sub-text">Ô càng đậm = Views trung bình mỗi bài càng cao</span>
      </div>
      <div class="table-wrap">
        <table class="hm-table">
          <thead><tr><th>Thứ</th>{hm_header}</tr></thead>
          <tbody>{''.join(hm_rows)}</tbody>
        </table>
      </div>
    </div>
  </section>

  <!-- SECTION 4: FORMAT, TOPIC (SUPPLY VS DEMAND), ANGLE & DOCTOR -->
  <section class="section">
    <div class="sec-head">
      <h2>4. Phân tích theo Chủ đề Dịch vụ, Định dạng, Góc tiếp cận & Bác sĩ</h2>
      <span class="sec-desc">Đối chiếu "Nguồn cung nội dung" (số bài team đăng) với "Nhu cầu thực tế" (khách inbox & chốt lịch trên 4 Fanpage)</span>
    </div>

    <div class="sub-card" style="margin-bottom:16px">
      <div class="sub-card-head">
        <h4>📊 Ma trận Cung – Cầu theo Chủ đề Chuyên môn / Dịch vụ</h4>
        <span class="sub-text">Nhận diện ngay nhóm dịch vụ khách hỏi đặt lịch nhiều nhưng bài đăng còn ít</span>
      </div>
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Chủ đề / Nhóm dịch vụ</th>
              <th class="num">Bài đăng (Cung)</th>
              <th class="num">Views TB/bài</th>
              <th class="num">Inbox hỏi (Cầu)</th>
              <th class="num">Nhu cầu đặt lịch</th>
              <th class="num">Chốt lịch STT</th>
              <th class="num">Tỷ lệ chốt</th>
              <th>Đánh giá Cung–Cầu</th>
            </tr>
          </thead>
          <tbody>{''.join(topic_rows_html)}</tbody>
        </table>
      </div>
    </div>

    <div class="grid-2">
      <div class="sub-card">
        <div class="sub-card-head"><h4>🎬 Hiệu quả theo Định dạng nội dung</h4></div>
        <div class="table-wrap">
          <table>
            <thead>
              <tr><th>Định dạng</th><th class="num">Số bài</th><th class="num">Views TB</th><th class="num">Ngoài FL</th><th class="num">Xem TB</th><th class="num">ER%</th><th class="num">Cmt</th><th class="num">Ib / Lịch</th></tr>
            </thead>
            <tbody>{''.join(format_rows_html)}</tbody>
          </table>
        </div>
      </div>

      <div class="sub-card">
        <div class="sub-card-head"><h4>💡 Hiệu quả theo Góc tiếp cận nội dung</h4></div>
        <div class="table-wrap">
          <table>
            <thead>
              <tr><th>Góc tiếp cận</th><th class="num">Số bài</th><th class="num">Views TB</th><th class="num">ER%</th><th class="num">Cmt</th><th class="num">Ib / Lịch</th></tr>
            </thead>
            <tbody>{''.join(angle_rows_html)}</tbody>
          </table>
        </div>
      </div>
    </div>

    <div class="sub-card" style="margin-top:16px">
      <div class="sub-card-head">
        <h4>👨‍⚕️ Độ phủ nội dung & Nhu cầu đặt lịch theo Bác sĩ</h4>
        <span class="sub-text">Số bài nhắc tên bác sĩ (từ caption) so với lượng khách chủ động hỏi & chốt lịch khám bác sĩ đó</span>
      </div>
      <div class="table-wrap">
        <table>
          <thead>
            <tr><th>Bác sĩ</th><th class="num">Bài nhắc tên</th><th class="num">Views TB/bài</th><th class="num">Inbox nhắc BS</th><th class="num">Nhu cầu đặt lịch</th><th class="num">Chốt lịch STT</th><th class="num">Tỷ lệ chốt</th></tr>
          </thead>
          <tbody>{''.join(doc_rows_html)}</tbody>
        </table>
      </div>
    </div>
  </section>

  <!-- SECTION 5: DIAGNOSTIC BUCKETS -->
  <section class="section">
    <div class="sec-head">
      <h2>5. Nhóm bài viết nổi bật & Cơ hội tối ưu chuyển đổi</h2>
      <span class="sec-desc">Tách riêng bài thắng chuyển đổi, bài viral mở rộng tệp mới, và bài nhiều view/comment nhưng cần tối ưu CTA</span>
    </div>
    <div class="tab-bar no-print">
      <button class="tab-btn active" data-tab="tab-conv">🏆 Top Chuyển đổi ({len(top_conv)})</button>
      <button class="tab-btn" data-tab="tab-viral">🔥 Top Lan tỏa / Views ({len(top_viral)})</button>
      <button class="tab-btn" data-tab="tab-leak">⚠️ Nhiều View/Cmt chưa ra lịch ({len(leaky)})</button>
    </div>
    <div id="tab-conv" class="tab-panel active">
      <div class="diag-grid">{_render_diag_cards(top_conv, "Chưa có bài đăng trong kỳ gắn trực tiếp Inbox/Lịch qua Comment hoặc Post ID.", "conv")}</div>
    </div>
    <div id="tab-viral" class="tab-panel">
      <div class="diag-grid">{_render_diag_cards(top_viral, "Chưa có dữ liệu bài đăng trong kỳ.", "viral")}</div>
    </div>
    <div id="tab-leak" class="tab-panel">
      <div class="diag-grid">{_render_diag_cards(leaky, "Không có bài nào rơi vào nhóm nhiều view/comment mà 0 chuyển đổi.", "leak")}</div>
    </div>
  </section>

  <!-- SECTION 6: ACTIONABLE RECOMMENDATIONS -->
  <section class="section">
    <div class="sec-head">
      <h2>6. Khuyến nghị hành động cho Team Nội dung kỳ tới</h2>
      <span class="sec-desc">Tổng hợp tự động từ số liệu thực tế của kỳ {_esc(meta["period_label_vn"])}</span>
    </div>
    <div class="rec-grid">{rec_cards_html}</div>
  </section>

  <!-- SECTION 7: INTERACTIVE ALL POSTS TABLE -->
  <section class="section">
    <div class="sec-head">
      <h2>7. Chi tiết toàn bộ bài đăng trong kỳ ({len(posts)} bài)</h2>
      <span class="sec-desc">Lọc nhanh theo Fanpage, Định dạng, Chủ đề hoặc sắp xếp theo Views, Thời gian xem TB, Chuyển đổi</span>
    </div>
    <div class="filter-bar no-print">
      <select id="fPage"><option value="">Tất cả 4 Fanpage</option>{page_filter_opts}</select>
      <select id="fFmt"><option value="">Tất cả Định dạng</option>{fmt_filter_opts}</select>
      <select id="fTopic"><option value="">Tất cả Chủ đề</option>{topic_filter_opts}</select>
      <select id="fTraffic">
        <option value="">Organic + Ads</option>
        <option value="Organic">Chỉ Organic</option>
        <option value="Paid Ads">Chỉ Paid Ads</option>
      </select>
      <select id="fSort">
        <option value="views">Sắp xếp: Views cao nhất</option>
        <option value="conf">Sắp xếp: Chốt lịch nhiều nhất</option>
        <option value="intent">Sắp xếp: Nhu cầu đặt lịch</option>
        <option value="cmt">Sắp xếp: Bình luận Pancake</option>
        <option value="watch">Sắp xếp: Thời gian xem TB</option>
        <option value="nf">Sắp xếp: % Ngoài Follower</option>
        <option value="dt">Sắp xếp: Mới đăng nhất</option>
      </select>
      <input id="fSearch" type="search" placeholder="Tìm theo nội dung caption..." />
      <span id="postCountChip" class="count-chip">{len(posts)} bài</span>
    </div>
    <div class="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Ngày đăng & Trang</th>
            <th>Nội dung & Phân loại</th>
            <th class="num">Views</th>
            <th class="num">Ngoài FL</th>
            <th class="num">Video 3s / Xem TB</th>
            <th class="num">Tương tác</th>
            <th class="num">Cmt</th>
            <th class="num">Inbox</th>
            <th class="num">Nhu cầu / Chốt</th>
          </tr>
        </thead>
        <tbody id="allPostsBody"></tbody>
      </table>
    </div>
  </section>

  <footer class="footer">
    <strong>{_esc(brand.get("name", "PK 4women Clinic"))}</strong> — Báo cáo Hiệu quả Chuyển đổi Nội dung (Độc lập với Báo cáo CSKH)<br/>
    Nguồn dữ liệu: Meta Graph API v21.0 + Pancake API • Cập nhật lúc {_esc(meta["generated_at_vn"])} (GMT+7) • Không chứa dữ liệu định danh cá nhân (PII).
  </footer>
</div>

<script>
const POSTS = {posts_json};
const CURRENT_SLUG = {json.dumps(meta["slug"])};

// Diagnostic tabs
document.querySelectorAll('.tab-btn').forEach(btn => {{
  btn.addEventListener('click', () => {{
    document.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
    document.querySelectorAll('.tab-panel').forEach(p => p.classList.remove('active'));
    btn.classList.add('active');
    const panel = document.getElementById(btn.dataset.tab);
    if (panel) panel.classList.add('active');
  }});
}});

function fmtInt(n) {{
  return Math.round(Number(n || 0)).toString().replace(/\\B(?=(\\d{{3}})+(?!\\d))/g, '.');
}}
function fmtDec(n) {{
  return Number(n || 0).toFixed(1).replace('.', ',');
}}
function escHtml(s) {{
  return String(s || '').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');
}}
function fmtBadge(fmt) {{
  const map = {{'Reels':'b-reels','Video thường':'b-video','Ảnh đơn':'b-photo','Album / Carousel':'b-album','Chia sẻ / Link':'b-link'}};
  return '<span class="badge ' + (map[fmt] || 'b-neutral') + '">' + escHtml(fmt) + '</span>';
}}

function renderPostsTable() {{
  const pVal = document.getElementById('fPage').value;
  const fVal = document.getElementById('fFmt').value;
  const tVal = document.getElementById('fTopic').value;
  const trVal = document.getElementById('fTraffic').value;
  const sVal = document.getElementById('fSort').value;
  const qVal = (document.getElementById('fSearch').value || '').trim().toLowerCase();

  let rows = POSTS.filter(p => {{
    if (pVal && p.page_id !== pVal) return false;
    if (fVal && p.fmt !== fVal) return false;
    if (tVal && p.topic !== tVal) return false;
    if (trVal && p.traffic !== trVal) return false;
    if (qVal && !p.caption.toLowerCase().includes(qVal) && !p.page.toLowerCase().includes(qVal) && !p.topic.toLowerCase().includes(qVal)) return false;
    return true;
  }});

  rows.sort((a, b) => {{
    if (sVal === 'conf') return (b.conf - a.conf) || (b.intent - a.intent) || (b.views - a.views);
    if (sVal === 'intent') return (b.intent - a.intent) || (b.ib - a.ib) || (b.views - a.views);
    if (sVal === 'cmt') return (b.cmt - a.cmt) || (b.views - a.views);
    if (sVal === 'watch') return (b.watch - a.watch) || (b.views - a.views);
    if (sVal === 'nf') return (b.nf_pct - a.nf_pct) || (b.views - a.views);
    if (sVal === 'dt') return b.dt.localeCompare(a.dt);
    return (b.views - a.views) || (b.conf - a.conf);
  }});

  document.getElementById('postCountChip').textContent = rows.length + ' bài';
  const tbody = document.getElementById('allPostsBody');
  if (!rows.length) {{
    tbody.innerHTML = '<tr><td colspan="9" style="text-align:center;color:var(--muted);padding:20px">Không tìm thấy bài đăng phù hợp bộ lọc.</td></tr>';
    return;
  }}

  tbody.innerHTML = rows.map(p => {{
    const trafficBadge = p.traffic === 'Paid Ads' ? '<span class="badge b-warn">Paid Ads</span>' : '<span class="badge b-ok">Organic</span>';
    const watchStr = p.watch > 0 ? fmtDec(p.watch) + 's' : '—';
    const v3sStr = p.v3s > 0 ? fmtInt(p.v3s) : '—';
    const convHtml = p.conf > 0
      ? '<strong class="text-primary">' + p.conf + ' chốt</strong> / ' + p.intent + ' nc'
      : (p.intent > 0 ? p.intent + ' nhu cầu' : '—');
    return '<tr>' +
      '<td><div class="fw-600">' + escHtml(p.page) + '</div><div class="sub-text">' + escHtml(p.wd) + ', ' + escHtml(p.dt_vn) + '</div></td>' +
      '<td style="max-width:360px"><div style="margin-bottom:4px">' + fmtBadge(p.fmt) + ' ' + trafficBadge + ' <span class="badge b-neutral">' + escHtml(p.topic) + '</span></div>' +
      '<div>' + escHtml(p.caption) + ' <a href="' + escHtml(p.url) + '" target="_blank" rel="noopener" class="ext-link">↗</a></div></td>' +
      '<td class="num fw-600">' + fmtInt(p.views) + '</td>' +
      '<td class="num">' + fmtDec(p.nf_pct) + '%</td>' +
      '<td class="num"><div>' + v3sStr + '</div><div class="sub-text">TB: ' + watchStr + '</div></td>' +
      '<td class="num"><div>' + fmtInt(p.eng) + '</div><div class="sub-text">ER ' + fmtDec(p.er) + '%</div></td>' +
      '<td class="num">' + fmtInt(p.cmt) + '</td>' +
      '<td class="num">' + fmtInt(p.ib) + '</td>' +
      '<td class="num">' + convHtml + '</td>' +
    '</tr>';
  }}).join('');
}}

['fPage','fFmt','fTopic','fTraffic','fSort'].forEach(id => document.getElementById(id).addEventListener('change', renderPostsTable));
document.getElementById('fSearch').addEventListener('input', renderPostsTable);
renderPostsTable();

// Load archive.json for period switcher (works both on root /index.html and /<slug>/index.html)
(async function loadArchive() {{
  const sel = document.getElementById('archiveSelect');
  for (const path of ['./archive.json', '../archive.json']) {{
    try {{
      const resp = await fetch(path, {{cache: 'no-store'}});
      if (!resp.ok) continue;
      const items = await resp.json();
      if (!Array.isArray(items) || !items.length) continue;
      const prefix = path.startsWith('../') ? '../' : './';
      sel.innerHTML = items.map(it => {{
        const selected = it.slug === CURRENT_SLUG ? ' selected' : '';
        return '<option value="' + escHtml(prefix + it.slug + '/') + '"' + selected + '>' + escHtml(it.title) + '</option>';
      }}).join('');
      sel.addEventListener('change', () => {{ if (sel.value) window.location.href = sel.value; }});
      break;
    }} catch (_) {{}}
  }}
}})();
</script>
</body>
</html>
"""
