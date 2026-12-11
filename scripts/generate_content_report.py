#!/usr/bin/env python3
"""
CLI Runner & Publisher for PK 4women Clinic Content Conversion Reports.

Supports:
- Weekly reports (`--mode weekly`, default: last 7 complete days ending yesterday in GMT+7,
  or previous completed Mon-Sun week via `--last-full-week`)
- Monthly reports (`--mode monthly`, default: previous completed calendar month)
- Custom ranges (`--start YYYY-MM-DD --end YYYY-MM-DD`)
- Automatic publishing to `hoand-cloud/bao-cao-noi-dung-4women` GitHub Pages (`--publish`)
- Optional Zalo summary notification to the dedicated Content Team group (`--notify-zalo`)
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Tuple
from zoneinfo import ZoneInfo

BASE_DIR = Path(__file__).resolve().parent
REPO_DIR = BASE_DIR.parent
sys.path.insert(0, str(BASE_DIR))

from content_analyzer import build_content_report  # noqa: E402
from content_renderer import render_content_html  # noqa: E402
from pancake_client import PancakeClient, load_dotenv  # noqa: E402


def _resolve_date_range(
    mode: str,
    tz_name: str,
    start_str: str = "",
    end_str: str = "",
    last_full_week: bool = False,
) -> Tuple[date, date, str]:
    tz = ZoneInfo(tz_name)
    today_vn = datetime.now(tz).date()

    if start_str and end_str:
        s = date.fromisoformat(start_str)
        e = date.fromisoformat(end_str)
        return s, e, mode

    if mode == "monthly":
        first_this_month = today_vn.replace(day=1)
        last_prev_month = first_this_month - timedelta(days=1)
        first_prev_month = last_prev_month.replace(day=1)
        return first_prev_month, last_prev_month, "monthly"

    # Weekly mode
    if last_full_week:
        # Most recent completed Monday -> Sunday
        days_since_sunday = (today_vn.weekday() + 1) % 7
        if days_since_sunday == 0:
            days_since_sunday = 7
        end_d = today_vn - timedelta(days=days_since_sunday)
        start_d = end_d - timedelta(days=6)
        return start_d, end_d, "weekly"

    # Default: rolling last 7 complete days ending yesterday
    end_d = today_vn - timedelta(days=1)
    start_d = end_d - timedelta(days=6)
    return start_d, end_d, "weekly"


def _fmt_int(val: Any) -> str:
    return f"{int(round(float(val or 0))):,}".replace(",", ".")


def _fmt_pct(val: Any) -> str:
    return f"{float(val or 0):.1f}%".replace(".", ",")


def format_content_zalo_summary(report: Dict[str, Any], report_url: str, latest_url: str) -> str:
    meta = report["meta"]
    kpi = report["kpi"]
    pages = report["pages"]
    top_conv = report.get("top_conversion_posts") or []

    page_lines = [
        f"   • {p['short_label']}: {p['posts_count']} bài | {_fmt_int(p['page_media_views'])} views | {p['booking_confirmed']}/{p['booking_intent']} lịch"
        for p in pages
    ]

    lines = [
        f"📣 {meta['period_title'].upper()} — TEAM NỘI DUNG 4WOMEN",
        f"(Nguồn: Meta Graph API + Pancake • 4 Fanpage)",
        "",
        f"📝 Bài đăng: {kpi['total_posts']} bài ({str(kpi['posts_per_week']).replace('.', ',')} bài/tuần)",
        f"👁 Tổng Views: {_fmt_int(kpi['total_page_views'])} (Organic {_fmt_pct(kpi['organic_share_pct'])} • Ngoài FL {_fmt_pct(kpi['non_follower_share_pct'])})",
        f"🎬 Video ≥3s: {_fmt_int(kpi['total_video_views_3s'])} | Xem TB: {str(kpi['overall_avg_watch_sec']).replace('.', ',')}s | +{ _fmt_int(kpi['total_new_followers']) } followers",
        f"📅 Chuyển đổi Fanpage: {kpi['total_inbox']} inbox → {kpi['total_intent']} nhu cầu ({kpi['total_kham_moi']} mới) → {kpi['total_confirmed']} lịch chốt ({_fmt_pct(kpi['close_rate_pct'])})",
        "",
        "📌 Theo từng Fanpage:",
        *page_lines,
    ]
    if top_conv:
        t0 = top_conv[0]
        lines.extend([
            "",
            f"🏆 Bài chuyển đổi nổi bật: [{t0['page_short']}] {t0['booking_confirmed']} lịch / {t0['booking_intent']} nhu cầu ({_fmt_int(t0['media_views'])} views)",
        ])
    lines.extend([
        "",
        f"🔗 Xem báo cáo đầy đủ: {report_url}",
        f"📌 Link cố định (luôn cập nhật kỳ mới nhất): {latest_url}",
    ])
    return "\n".join(lines)


def _update_readme(repo_dir: Path, archive: List[Dict[str, Any]], public_base_url: str) -> None:
    rows = []
    for it in archive[:20]:
        url = f"{public_base_url.rstrip('/')}/{it['slug']}/"
        rows.append(
            f"| {it['title']} | [{url}]({url}) | {it['total_posts']} | {_fmt_int(it['total_views'])} | "
            f"{it['total_inbox']} | {it['total_confirmed']}/{it['total_intent']} |"
        )
    readme = "\n".join([
        "# Báo Cáo Hiệu Quả Chuyển Đổi Nội Dung Fanpage — PK 4women Clinic",
        "",
        "> **Dành riêng cho Team Nội dung & Marketing** (tách biệt hoàn toàn với báo cáo CSKH).",
        "",
        f"- **Báo cáo mới nhất (tự động cập nhật sáng Thứ 2 hằng tuần & mùng 1 hằng tháng):** {public_base_url.rstrip('/')}/",
        "",
        "## Lịch sử các kỳ báo cáo",
        "",
        "| Kỳ báo cáo | Link chi tiết | Bài đăng | Tổng Views (Meta) | Inbox Fanpage | Đặt lịch (Chốt/Nhu cầu) |",
        "|---|---|---:|---:|---:|---:|",
        *rows,
        "",
    ])
    (repo_dir / "README.md").write_text(readme, encoding="utf-8")


def _run_cmd(cmd: List[str], cwd: Path) -> None:
    proc = subprocess.run(cmd, cwd=str(cwd), text=True, capture_output=True)
    if proc.returncode != 0:
        raise RuntimeError(f"Command failed: {' '.join(cmd)}\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}")


def publish_to_repo(
    report: Dict[str, Any],
    html_text: str,
    config: Dict[str, Any],
    push: bool = True,
) -> Tuple[str, str]:
    pub = config.get("publishing") or {}
    repo_dir = Path(pub.get("local_repo_dir") or str(REPO_DIR))
    base_url = str(pub.get("public_base_url") or "").rstrip("/")
    branch = str(pub.get("branch") or "main")

    meta = report["meta"]
    kpi = report["kpi"]
    slug = meta["slug"]

    # Write root index.html (latest) and <slug>/index.html (permalink)
    (repo_dir / ".nojekyll").write_text("", encoding="utf-8")
    (repo_dir / "index.html").write_text(html_text, encoding="utf-8")
    slug_dir = repo_dir / slug
    slug_dir.mkdir(parents=True, exist_ok=True)
    (slug_dir / "index.html").write_text(html_text, encoding="utf-8")

    # Update archive.json
    archive_path = repo_dir / "archive.json"
    archive: List[Dict[str, Any]] = []
    if archive_path.exists():
        try:
            archive = json.loads(archive_path.read_text(encoding="utf-8"))
        except Exception:
            archive = []
    entry = {
        "slug": slug,
        "title": meta["period_title"],
        "mode": meta["period_mode"],
        "start_date": meta["start_date"],
        "end_date": meta["end_date"],
        "total_posts": kpi["total_posts"],
        "total_views": kpi["total_page_views"],
        "total_inbox": kpi["total_inbox"],
        "total_intent": kpi["total_intent"],
        "total_confirmed": kpi["total_confirmed"],
        "generated_at_vn": meta["generated_at_vn"],
    }
    archive = [it for it in archive if it.get("slug") != slug]
    archive.insert(0, entry)
    archive.sort(key=lambda x: (x.get("end_date", ""), x.get("slug", "")), reverse=True)
    archive_path.write_text(json.dumps(archive, ensure_ascii=False, indent=2), encoding="utf-8")

    _update_readme(repo_dir, archive, base_url)

    # Also write .gitignore so scratch/output JSONs or .env never get committed
    gitignore = repo_dir / ".gitignore"
    if not gitignore.exists():
        gitignore.write_text(".env\n__pycache__/\n*.pyc\noutput/\n", encoding="utf-8")

    if push:
        _run_cmd(["git", "config", "user.name", "PK 4women Content Report Bot"], cwd=repo_dir)
        _run_cmd(["git", "config", "user.email", "content-bot@4womenclinic.vn"], cwd=repo_dir)
        _run_cmd(["git", "add", "."], cwd=repo_dir)
        status = subprocess.run(["git", "status", "--porcelain"], cwd=str(repo_dir), text=True, capture_output=True)
        if status.stdout.strip():
            _run_cmd(["git", "commit", "-m", f"Publish content report: {meta['period_title']}"], cwd=repo_dir)
            _run_cmd(["git", "push", "origin", branch], cwd=repo_dir)

    return f"{base_url}/{slug}/", f"{base_url}/"


def main() -> None:
    parser = argparse.ArgumentParser(description="PK 4women Clinic — Content Conversion Report Generator")
    parser.add_argument("--mode", choices=["weekly", "monthly"], default="weekly")
    parser.add_argument("--last-full-week", action="store_true", help="Use most recent completed Monday–Sunday week")
    parser.add_argument("--start", default="", help="Custom start date YYYY-MM-DD")
    parser.add_argument("--end", default="", help="Custom end date YYYY-MM-DD")
    parser.add_argument("--config", default=str(BASE_DIR / "config.json"))
    parser.add_argument("--out-json", default="", help="Optional path to save structured report JSON")
    parser.add_argument("--out-html", default="", help="Optional path to save standalone HTML report")
    parser.add_argument("--publish", action="store_true", help="Publish to GitHub Pages repo and push")
    parser.add_argument("--no-push", action="store_true", help="Write repo files without git push")
    parser.add_argument("--notify-zalo", action="store_true", help="Send summary to Content Team Zalo group if configured")
    args = parser.parse_args()

    load_dotenv(REPO_DIR / ".env")
    config = json.loads(Path(args.config).read_text(encoding="utf-8"))

    start_d, end_d, mode = _resolve_date_range(
        args.mode,
        config.get("timezone", "Asia/Ho_Chi_Minh"),
        args.start,
        args.end,
        args.last_full_week,
    )
    print(f"[ContentReport] Pulling Meta + Pancake data for {start_d} -> {end_d} ({mode})...", flush=True)

    report = build_content_report(config, start_d, end_d, period_mode=mode)
    html_text = render_content_html(report, base_dir=BASE_DIR)

    if args.out_json:
        p_json = Path(args.out_json)
        p_json.parent.mkdir(parents=True, exist_ok=True)
        p_json.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"[ContentReport] Saved JSON -> {p_json}", flush=True)

    if args.out_html:
        p_html = Path(args.out_html)
        p_html.parent.mkdir(parents=True, exist_ok=True)
        p_html.write_text(html_text, encoding="utf-8")
        print(f"[ContentReport] Saved HTML -> {p_html}", flush=True)

    report_url, latest_url = "", ""
    if args.publish:
        report_url, latest_url = publish_to_repo(report, html_text, config, push=not args.no_push)
        print(f"[ContentReport] Published -> {report_url} (latest: {latest_url})", flush=True)

    zalo_cfg = config.get("zalo_notification") or {}
    if args.notify_zalo and zalo_cfg.get("enabled") and zalo_cfg.get("conversation_id"):
        pc = PancakeClient(user_access_token=os.environ.get("PANCAKE_ACCESS_TOKEN", ""))
        pc.list_pages()
        msg = format_content_zalo_summary(report, report_url or latest_url, latest_url)
        pc.send_message(zalo_cfg["page_id"], zalo_cfg["conversation_id"], msg)
        print(f"[ContentReport] Sent Zalo notification to {zalo_cfg.get('group_name')}", flush=True)

    # Print concise CLI summary
    kpi = report["kpi"]
    print(
        f"[Summary] {report['meta']['period_title']} | "
        f"Posts={kpi['total_posts']} | PageViews={kpi['total_page_views']} | "
        f"Inbox={kpi['total_inbox']} | Intent={kpi['total_intent']} (New={kpi['total_kham_moi']}) | "
        f"Confirmed={kpi['total_confirmed']} ({kpi['close_rate_pct']}%)",
        flush=True,
    )


if __name__ == "__main__":
    main()
