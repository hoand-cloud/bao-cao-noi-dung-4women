#!/usr/bin/env python3
"""
Interactive 60-Day Client-Side Content Dashboard Renderer for PK 4women Clinic.

Features:
- Loads rolling 60-day PII-free dataset (`./data/dataset_60d.json`)
- Instant (<15ms) switching between:
  * Hôm qua (1 day)
  * 7 ngày qua (default)
  * 30 ngày qua
  * 60 ngày qua
  * Custom Date Range picker anywhere within the 60-day window
- Shares clean URL parameters (`?preset=7d` or `?from=YYYY-MM-DD&to=YYYY-MM-DD`)
- Zero CSKH SLA clutter, zero Zalo messaging dependencies, zero customer PII.
"""

from __future__ import annotations

import base64
import html
from pathlib import Path
from typing import Any, Dict, Optional


def _esc(val: Any) -> str:
    return html.escape(str(val if val is not None else ""), quote=True)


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


def render_interactive_dashboard(
    config: Dict[str, Any],
    dataset_meta: Dict[str, Any],
    base_dir: Optional[Path] = None,
) -> str:
    base_dir = base_dir or Path(".")
    brand = config.get("brand", {})
    colors = brand.get("colors", {})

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
    cache_bust = str(dataset_meta.get("end_date", "latest"))

    return f"""<!DOCTYPE html>
<html lang="vi">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{_esc(brand.get("report_title", "Báo Cáo Hiệu Quả Chuyển Đổi Nội Dung Fanpage"))} — {_esc(brand.get("name", "PK 4women Clinic"))}</title>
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
    .wrap {{ max-width: 1320px; margin: 0 auto; padding: 18px 18px 48px; }}

    /* Header */
    .hero {{
      background: linear-gradient(135deg, var(--primary-dark) 0%, var(--primary) 65%, #0a858e 100%);
      color: #fff;
      border-radius: 18px;
      padding: 20px 24px;
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 16px;
      box-shadow: 0 10px 30px rgba(3, 78, 85, 0.16);
      margin-bottom: 14px;
    }}
    .hero-left {{ display: flex; align-items: center; gap: 15px; }}
    .brand-logo-img {{
      width: 56px; height: 56px; border-radius: 14px; object-fit: cover;
      background: #fff; padding: 3px; box-shadow: 0 4px 12px rgba(0,0,0,0.18);
    }}
    .brand-logo-fallback {{
      width: 56px; height: 56px; border-radius: 14px; background: var(--cream);
      color: var(--primary-dark); font-weight: 800; display: grid; place-items: center; font-size: 20px;
    }}
    .audience-pill {{
      display: inline-block; background: rgba(240, 224, 202, 0.22); border: 1px solid rgba(240, 224, 202, 0.5);
      color: var(--cream); padding: 2px 10px; border-radius: 99px; font-size: 11px; font-weight: 600;
      letter-spacing: 0.3px; margin-bottom: 5px;
    }}
    .hero h1 {{ margin: 0; font-size: 21px; font-weight: 800; letter-spacing: -0.2px; }}
    .hero-sub {{ opacity: 0.9; font-size: 13px; margin-top: 3px; }}
    .hero-right {{ display: flex; flex-direction: column; align-items: flex-end; gap: 6px; text-align: right; }}
    .period-badge {{
      background: rgba(255,255,255,0.16); border: 1px solid rgba(255,255,255,0.3);
      padding: 6px 12px; border-radius: 10px; font-size: 13px; font-weight: 700;
    }}
    .update-meta {{ font-size: 11.5px; opacity: 0.85; }}

    /* Sticky Date Range Bar */
    .range-bar {{
      position: sticky;
      top: 10px;
      z-index: 40;
      background: rgba(255, 255, 255, 0.96);
      backdrop-filter: blur(8px);
      border: 1px solid var(--border);
      border-radius: 14px;
      padding: 12px 16px;
      margin-bottom: 18px;
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      box-shadow: 0 6px 20px rgba(5, 112, 121, 0.08);
    }}
    .preset-group {{ display: flex; flex-wrap: wrap; align-items: center; gap: 7px; }}
    .preset-btn {{
      border: 1px solid var(--border);
      background: var(--bg);
      color: var(--text);
      padding: 7px 14px;
      border-radius: 99px;
      font-size: 13px;
      font-weight: 700;
      cursor: pointer;
      transition: all 0.15s ease;
    }}
    .preset-btn:hover {{ border-color: var(--primary); color: var(--primary-dark); }}
    .preset-btn.active {{
      background: var(--primary);
      color: #fff;
      border-color: var(--primary);
      box-shadow: 0 3px 10px rgba(5, 112, 121, 0.25);
    }}
    .custom-range {{
      display: flex; flex-wrap: wrap; align-items: center; gap: 8px; font-size: 12.5px; color: var(--muted);
    }}
    .custom-range input[type="date"] {{
      border: 1px solid var(--border); border-radius: 9px; padding: 6px 10px;
      font-size: 13px; color: var(--text); background: #fff; font-family: inherit;
    }}
    .apply-btn {{
      border: none; background: var(--primary-dark); color: #fff; padding: 7px 14px;
      border-radius: 9px; font-size: 13px; font-weight: 700; cursor: pointer;
    }}
    .apply-btn:hover {{ background: var(--primary); }}
    .range-error {{ color: #DC2626; font-size: 12px; font-weight: 600; display: none; }}

    /* Loading & Error States */
    .loading-panel {{
      text-align: center; padding: 56px 20px; background: var(--surface);
      border: 1px solid var(--border); border-radius: 16px; color: var(--muted);
    }}
    .spinner {{
      width: 34px; height: 34px; border: 3px solid var(--primary-light);
      border-top-color: var(--primary); border-radius: 50%; margin: 0 auto 12px;
      animation: spin 0.75s linear infinite;
    }}
    @keyframes spin {{ to {{ transform: rotate(360deg); }} }}

    /* KPI Grid */
    .kpi-grid {{
      display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 14px; margin-bottom: 20px;
    }}
    @media (max-width: 1024px) {{ .kpi-grid {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }} }}
    @media (max-width: 560px) {{ .kpi-grid {{ grid-template-columns: 1fr; }} }}
    .kpi-card {{
      background: var(--surface); border: 1px solid var(--border); border-radius: 14px;
      padding: 15px 17px; box-shadow: 0 2px 8px rgba(5, 112, 121, 0.04);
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
      background: var(--surface); border: 1px solid var(--border); border-radius: 16px;
      padding: 20px 22px; margin-bottom: 20px; box-shadow: 0 2px 10px rgba(5, 112, 121, 0.04);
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
    .funnel-grid {{ display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 10px; margin-bottom: 18px; }}
    @media (max-width: 900px) {{ .funnel-grid {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }} }}
    .funnel-step {{ background: var(--bg); border: 1px solid var(--border); border-radius: 12px; padding: 13px 14px; text-align: center; }}
    .funnel-step.final {{ background: var(--primary-light); border-color: var(--primary); }}
    .f-stage {{ font-size: 11px; font-weight: 700; text-transform: uppercase; color: var(--muted); }}
    .f-num {{ font-size: 22px; font-weight: 800; color: var(--primary-dark); margin: 4px 0 2px; }}
    .f-sub {{ font-size: 11.5px; color: var(--muted); }}

    .grid-2 {{ display: grid; grid-template-columns: 1fr 1fr; gap: 18px; }}
    @media (max-width: 960px) {{ .grid-2 {{ grid-template-columns: 1fr; }} }}
    .sub-card {{ background: #FAFEFE; border: 1px solid #DFEEEE; border-radius: 12px; padding: 14px 16px; }}
    .sub-card-head {{ display: flex; flex-wrap: wrap; justify-content: space-between; align-items: baseline; gap: 8px; margin-bottom: 10px; }}
    .sub-card-head h4 {{ margin: 0; font-size: 14px; font-weight: 700; color: var(--primary-dark); }}

    /* Daily Cadence Chart */
    .cadence-scroll {{ overflow-x: auto; padding-bottom: 4px; }}
    .cadence-chart {{
      display: flex; align-items: flex-end; justify-content: space-between; gap: 4px;
      height: 175px; padding: 12px 4px 4px; border-bottom: 1px solid var(--border);
    }}
    .day-col {{ flex: 1; min-width: 14px; display: flex; flex-direction: column; align-items: center; height: 100%; justify-content: flex-end; }}
    .day-val {{ font-size: 10.5px; font-weight: 700; color: var(--primary-dark); margin-bottom: 3px; min-height: 15px; }}
    .day-stack {{
      width: 100%; max-width: 30px; height: 110px; display: flex; flex-direction: column-reverse;
      gap: 1.5px; border-radius: 5px; overflow: hidden; background: #EDF6F6;
    }}
    .bar-seg {{ width: 100%; border-radius: 1px; }}
    .day-lbl {{ font-size: 10px; color: var(--muted); text-align: center; margin-top: 5px; line-height: 1.15; white-space: nowrap; }}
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

    /* Watch Time & 24h Optimizer */
    .sec-controls {{ display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }}
    .sec-select {{
      padding: 6px 11px; border: 1px solid var(--border); border-radius: 9px;
      font-size: 12.5px; font-weight: 600; background: #fff; color: var(--text); cursor: pointer;
    }}
    .seg-toggle {{ display: inline-flex; background: var(--bg); border: 1px solid var(--border); border-radius: 9px; padding: 2px; gap: 2px; }}
    .seg-btn {{
      border: none; background: transparent; color: var(--muted); padding: 4px 10px;
      border-radius: 7px; font-size: 11.5px; font-weight: 700; cursor: pointer;
    }}
    .seg-btn.active {{ background: var(--primary); color: #fff; }}
    .wt-kpi-grid {{
      display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px; margin-bottom: 16px;
    }}
    @media (max-width: 980px) {{ .wt-kpi-grid {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }} }}
    @media (max-width: 540px) {{ .wt-kpi-grid {{ grid-template-columns: 1fr; }} }}
    .wt-kpi {{
      background: linear-gradient(180deg, #FFFFFF 0%, #F4FAFA 100%);
      border: 1px solid #D3E8EA; border-radius: 12px; padding: 12px 14px;
    }}
    .wt-kpi.gold {{ background: linear-gradient(180deg, #FFFFFF 0%, #FBF7F0 100%); border-color: #E5D5BE; }}
    .wt-kpi-lbl {{ font-size: 11.5px; font-weight: 700; color: var(--muted); display: flex; justify-content: space-between; align-items: center; gap: 6px; }}
    .wt-kpi-val {{ font-size: 20px; font-weight: 800; color: var(--primary-dark); margin: 4px 0 2px; }}
    .wt-kpi.gold .wt-kpi-val {{ color: #8A5E29; }}
    .wt-kpi-sub {{ font-size: 11.5px; color: var(--muted); }}
    .hour24-scroll {{ overflow-x: auto; padding-bottom: 4px; }}
    .hour24-chart {{
      display: grid; grid-template-columns: repeat(24, minmax(28px, 1fr)); gap: 5px;
      align-items: end; height: 205px; padding: 20px 4px 6px; border-bottom: 1px solid var(--border);
    }}
    .h24-col {{ display: flex; flex-direction: column; align-items: center; height: 100%; justify-content: flex-end; position: relative; }}
    .h24-top {{ font-size: 10px; font-weight: 700; color: #8A5E29; min-height: 14px; margin-bottom: 3px; white-space: nowrap; }}
    .h24-bars {{
      width: 100%; height: 128px; display: flex; align-items: flex-end; justify-content: center; gap: 2px;
      background: #F4F9F9; border-radius: 6px 6px 0 0; padding: 0 2px;
    }}
    .h24-bar-act {{ width: 46%; background: linear-gradient(180deg, #0E9488 0%, #057079 100%); border-radius: 4px 4px 0 0; min-height: 0; transition: height 0.2s; }}
    .h24-bar-wt {{ width: 46%; background: linear-gradient(180deg, #D4A166 0%, #B5844C 100%); border-radius: 4px 4px 0 0; min-height: 0; transition: height 0.2s; }}
    .h24-lbl {{ font-size: 10.5px; font-weight: 600; color: var(--muted); margin-top: 5px; }}
    .h24-lbl.peak {{ color: var(--primary-dark); font-weight: 800; }}
    .h24-col.gap-col .h24-bars {{ background: #FEF3C7; }}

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
    .filter-bar {{ display: flex; flex-wrap: wrap; gap: 10px; margin-bottom: 14px; align-items: center; }}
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
        <div class="hero-sub" id="heroSub">Đang tải dữ liệu 60 ngày gần nhất...</div>
      </div>
    </div>
    <div class="hero-right">
      <div class="period-badge" id="periodBadge">📅 Đang tải...</div>
      <div class="update-meta" id="updateMeta">Tự động cập nhật hằng ngày • Meta Graph API + Pancake API</div>
    </div>
  </header>

  <!-- INTERACTIVE TIMEFRAME BAR -->
  <div class="range-bar no-print">
    <div class="preset-group">
      <button class="preset-btn" data-preset="1d">Hôm qua</button>
      <button class="preset-btn active" data-preset="7d">7 ngày qua</button>
      <button class="preset-btn" data-preset="30d">30 ngày qua</button>
      <button class="preset-btn" data-preset="60d">60 ngày qua</button>
    </div>
    <div class="custom-range">
      <span>Tùy chọn (trong 60 ngày):</span>
      <input type="date" id="dateFrom" aria-label="Từ ngày" />
      <span>→</span>
      <input type="date" id="dateTo" aria-label="Đến ngày" />
      <button class="apply-btn" id="applyRangeBtn">Xem báo cáo</button>
      <span id="rangeError" class="range-error"></span>
    </div>
  </div>

  <!-- LOADING PANEL -->
  <div id="loadingPanel" class="loading-panel">
    <div class="spinner"></div>
    <div class="fw-600">Đang tải bộ dữ liệu 60 ngày (Meta Graph API + Pancake)...</div>
  </div>

  <!-- MAIN CONTENT (DYNAMICALLY RENDERED) -->
  <main id="dashboardRoot" style="display:none">
    <section class="kpi-grid" id="kpiGrid"></section>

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
          <tbody id="pagesBody"></tbody>
        </table>
      </div>
    </section>

    <section class="section">
      <div class="sec-head">
        <h2>2. Phễu chuyển đổi Nội dung & Phân bổ nguồn Attribution</h2>
        <span class="sec-desc">Xác minh từ nội dung hội thoại Pancake (loại bỏ đơn chỉ mua/ship thuốc & tin nhắn tự động)</span>
      </div>
      <div class="funnel-grid" id="funnelGrid"></div>
      <div class="sub-card">
        <div class="sub-card-head">
          <h4>Nguồn phát sinh Inbox & Chuyển đổi đặt lịch</h4>
          <span class="sub-text" id="attrNote">Cửa sổ ghép nối Comment → Inbox: 7 ngày</span>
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
            <tbody id="attrBody"></tbody>
          </table>
        </div>
      </div>
      <div id="evergreenWrap"></div>
    </section>

    <section class="section">
      <div class="sec-head">
        <div>
          <h2>3. Thời gian xem thực &amp; Nhịp xem theo Khung giờ hằng ngày (Tối ưu giờ đăng)</h2>
          <span class="sec-desc">Kết hợp <strong>Thời gian xem thực (Meta)</strong> theo giờ đăng bài với <strong>Nhịp khán giả tương tác &amp; nhắn tin 24h (Pancake)</strong> để chọn đúng khung giờ vàng</span>
        </div>
        <div class="sec-controls no-print">
          <select id="wtPageFilter" class="sec-select" aria-label="Lọc Fanpage phân tích giờ đăng">
            <option value="">Tất cả 4 Fanpage</option>
          </select>
        </div>
      </div>

      <div class="wt-kpi-grid" id="wtKpiGrid"></div>

      <div class="sub-card" style="margin-bottom:16px">
        <div class="sub-card-head">
          <div>
            <h4>⏱ Biểu đồ 24 giờ trong ngày (00h – 23h GMT+7): Khán giả hoạt động thực tế vs Thời gian xem thực theo giờ đăng</h4>
            <span class="sub-text">Cột xanh = Lượt khán giả Comment + Inbox tại giờ đó • Cột vàng = Giờ xem thực TB/video của bài đăng tại giờ đó • Nền vàng nhạt = Khung giờ đông khách nhưng đang trống bài</span>
          </div>
        </div>
        <div class="hour24-scroll">
          <div class="hour24-chart" id="hour24Chart"></div>
        </div>
        <div class="legend-bar">
          <span class="legend-item"><i style="background:#057079"></i>Nhịp khán giả hoạt động thực tế (Cmt + Inbox)</span>
          <span class="legend-item"><i style="background:#B5844C"></i>Giờ xem thực TB / video theo giờ đăng (Meta)</span>
          <span class="legend-item"><i style="background:#FEF3C7;border:1px solid #D97706"></i>Cơ hội bỏ trống (khách hoạt động mạnh, chưa có bài đăng)</span>
        </div>
      </div>

      <div class="grid-2">
        <div class="sub-card">
          <div class="sub-card-head">
            <h4 id="dailyTrendTitle">Xu hướng Thời gian xem thực hằng ngày (Meta)</h4>
            <div class="seg-toggle no-print" id="dailyTrendToggle">
              <button class="seg-btn active" data-mode="wt">⏱ Giờ xem thực</button>
              <button class="seg-btn" data-mode="posts">📝 Số bài đăng</button>
            </div>
          </div>
          <div class="sub-text" id="cadenceMeta" style="margin-bottom:6px"></div>
          <div class="cadence-scroll">
            <div class="cadence-chart" id="cadenceChart"></div>
          </div>
          <div class="legend-bar" id="cadenceLegend"></div>
        </div>
        <div class="sub-card">
          <div class="sub-card-head">
            <h4>Hiệu quả Thời gian xem thực theo 5 Khung giờ trong ngày</h4>
            <span class="sub-text">Giờ Việt Nam (GMT+7)</span>
          </div>
          <div class="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Khung giờ</th>
                  <th class="num">Bài đăng</th>
                  <th class="num">Giờ xem thực TB/vid</th>
                  <th class="num">Xem TB/lượt</th>
                  <th class="num">KH tương tác (Cmt+Ib)</th>
                  <th class="num">Chốt lịch</th>
                  <th>Đánh giá</th>
                </tr>
              </thead>
              <tbody id="slotBody"></tbody>
            </table>
          </div>
        </div>
      </div>

      <div class="sub-card" style="margin-top:16px">
        <div class="sub-card-head">
          <div>
            <h4 id="hmTitle">Heatmap Thứ × Khung giờ đăng (Thời gian xem thực TB/video)</h4>
            <span class="sub-text" id="hmSub">Ô càng đậm = Thời gian xem thực trung bình mỗi video càng cao</span>
          </div>
          <div class="seg-toggle no-print" id="hmModeToggle">
            <button class="seg-btn active" data-hm="wt">⏱ Thời gian xem thực</button>
            <button class="seg-btn" data-hm="views">👁 Views TB/bài</button>
            <button class="seg-btn" data-hm="act">💬 Nhịp KH tương tác</button>
          </div>
        </div>
        <div class="table-wrap">
          <table class="hm-table">
            <thead><tr id="hmHeader"></tr></thead>
            <tbody id="hmBody"></tbody>
          </table>
        </div>
      </div>

      <div class="sub-card" style="margin-top:16px">
        <div class="sub-card-head">
          <h4>🎯 Đề xuất Lịch đăng tối ưu theo từng Fanpage (dựa trên Thời gian xem thực &amp; Giờ đông khách)</h4>
          <span class="sub-text">Nguyên tắc thuật toán Meta: Đăng trước giờ khán giả hoạt động đỉnh điểm 30–60 phút để video kịp phân phối</span>
        </div>
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Fanpage</th>
                <th class="num">Tổng giờ xem thực</th>
                <th>Giờ đăng hiện tại tốt nhất</th>
                <th>Đỉnh khán giả hoạt động (Cmt + Ib)</th>
                <th>Khung giờ trống nên test</th>
                <th>Lịch đăng khuyến nghị</th>
              </tr>
            </thead>
            <tbody id="pageTimingBody"></tbody>
          </table>
        </div>
      </div>
    </section>

    <section class="section">
      <div class="sec-head">
        <h2>4. Phân tích theo Chủ đề Dịch vụ, Định dạng, Góc tiếp cận &amp; Bác sĩ</h2>
        <span class="sec-desc">Đối chiếu "Nguồn cung nội dung" (số bài đăng) với "Nhu cầu thực tế" (khách inbox &amp; chốt lịch)</span>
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
            <tbody id="topicBody"></tbody>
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
              <tbody id="fmtBody"></tbody>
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
              <tbody id="angleBody"></tbody>
            </table>
          </div>
        </div>
      </div>

      <div class="sub-card" style="margin-top:16px">
        <div class="sub-card-head">
          <h4>👨‍⚕️ Độ phủ nội dung &amp; Nhu cầu đặt lịch theo Bác sĩ</h4>
          <span class="sub-text">Số bài nhắc tên bác sĩ so với lượng khách chủ động hỏi &amp; chốt lịch khám bác sĩ đó</span>
        </div>
        <div class="table-wrap">
          <table>
            <thead>
              <tr><th>Bác sĩ</th><th class="num">Bài nhắc tên</th><th class="num">Views TB/bài</th><th class="num">Inbox nhắc BS</th><th class="num">Nhu cầu đặt lịch</th><th class="num">Chốt lịch STT</th><th class="num">Tỷ lệ chốt</th></tr>
            </thead>
            <tbody id="docBody"></tbody>
          </table>
        </div>
      </div>
    </section>

    <section class="section">
      <div class="sec-head">
        <h2>5. Nhóm bài viết nổi bật &amp; Cơ hội tối ưu chuyển đổi</h2>
        <span class="sec-desc">Tách riêng bài thắng chuyển đổi, bài viral mở rộng tệp mới, và bài nhiều view/comment cần tối ưu CTA</span>
      </div>
      <div class="tab-bar no-print">
        <button class="tab-btn active" data-tab="tab-conv" id="btnTabConv">🏆 Top Chuyển đổi</button>
        <button class="tab-btn" data-tab="tab-viral" id="btnTabViral">🔥 Top Lan tỏa / Views</button>
        <button class="tab-btn" data-tab="tab-leak" id="btnTabLeak">⚠️ Nhiều View/Cmt chưa ra lịch</button>
      </div>
      <div id="tab-conv" class="tab-panel active"><div class="diag-grid" id="diagConv"></div></div>
      <div id="tab-viral" class="tab-panel"><div class="diag-grid" id="diagViral"></div></div>
      <div id="tab-leak" class="tab-panel"><div class="diag-grid" id="diagLeak"></div></div>
    </section>

    <section class="section">
      <div class="sec-head">
        <h2>6. Khuyến nghị hành động cho Team Nội dung</h2>
        <span class="sec-desc" id="recDesc">Tổng hợp tự động theo khoảng thời gian đang chọn</span>
      </div>
      <div class="rec-grid" id="recGrid"></div>
    </section>

    <section class="section">
      <div class="sec-head">
        <h2 id="allPostsTitle">7. Chi tiết toàn bộ bài đăng</h2>
        <span class="sec-desc">Lọc nhanh theo Fanpage, Định dạng, Chủ đề hoặc sắp xếp theo Views, Thời gian xem thực, Chuyển đổi</span>
      </div>
      <div class="filter-bar no-print">
        <select id="fPage"></select>
        <select id="fFmt"></select>
        <select id="fTopic"></select>
        <select id="fTraffic">
          <option value="">Organic + Ads</option>
          <option value="Organic">Chỉ Organic</option>
          <option value="Paid Ads">Chỉ Paid Ads</option>
        </select>
        <select id="fSort">
          <option value="views">Sắp xếp: Views cao nhất</option>
          <option value="wt">Sắp xếp: Tổng giờ xem thực cao nhất</option>
          <option value="watch">Sắp xếp: Thời gian xem TB/lượt</option>
          <option value="conf">Sắp xếp: Chốt lịch nhiều nhất</option>
          <option value="intent">Sắp xếp: Nhu cầu đặt lịch</option>
          <option value="cmt">Sắp xếp: Bình luận Pancake</option>
          <option value="nf">Sắp xếp: % Ngoài Follower</option>
          <option value="dt">Sắp xếp: Mới đăng nhất</option>
        </select>
        <input id="fSearch" type="search" placeholder="Tìm theo nội dung caption..." />
        <span id="postCountChip" class="count-chip">0 bài</span>
      </div>
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Ngày đăng &amp; Trang</th>
              <th>Nội dung &amp; Phân loại</th>
              <th class="num">Views</th>
              <th class="num">Ngoài FL</th>
              <th class="num">Giờ xem thực / Xem TB</th>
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
  </main>

  <footer class="footer">
    <strong>{_esc(brand.get("name", "PK 4women Clinic"))}</strong> — Báo cáo Hiệu quả Chuyển đổi Nội dung (Độc lập với Báo cáo CSKH)<br/>
    <span id="footerMeta">Nguồn dữ liệu: Meta Graph API v21.0 + Pancake API • Tự động cập nhật định kỳ hằng ngày • Không chứa dữ liệu định danh cá nhân (PII).</span>
  </footer>
</div>

<script>
const PAGE_PALETTE = ['#057079', '#0E9488', '#B5844C', '#4F6D9A'];
const WEEKDAYS_VN = ['Thứ 2', 'Thứ 3', 'Thứ 4', 'Thứ 5', 'Thứ 6', 'Thứ 7', 'CN'];

let DATASET = null;
let CURRENT_POSTS = [];
let TIMING_CTX = null;
let DAILY_TREND_MODE = 'wt';
let HM_MODE = 'wt';

function esc(s) {{
  return String(s == null ? '' : s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');
}}
function fmtInt(n) {{
  return Math.round(Number(n || 0)).toString().replace(/\\B(?=(\\d{{3}})+(?!\\d))/g, '.');
}}
function fmtDec(n, d = 1) {{
  return Number(n || 0).toFixed(d).replace('.', ',');
}}
function fmtPct(n, d = 1) {{
  return fmtDec(n, d) + '%';
}}
function fmtWatchHours(sec, compact = false) {{
  const s = Number(sec || 0);
  if (s <= 0) return '0g';
  const hrs = s / 3600;
  if (hrs >= 100) return fmtInt(hrs) + (compact ? 'g' : ' giờ');
  if (hrs >= 1) return fmtDec(hrs, 1) + (compact ? 'g' : ' giờ');
  const mins = s / 60;
  return fmtDec(mins, 0) + (compact ? 'p' : ' phút');
}}
function pct(num, den) {{
  return den ? (num / den) * 100 : 0;
}}
function deltaPct(cur, prev) {{
  if (!prev) return null;
  return ((cur - prev) / prev) * 100;
}}
function deltaBadge(d) {{
  if (d === null || d === undefined || Number.isNaN(d)) return '<span class="delta delta-flat">—</span>';
  if (d > 0.5) return '<span class="delta delta-up">▲ +' + fmtDec(d, 1) + '%</span>';
  if (d < -0.5) return '<span class="delta delta-down">▼ ' + fmtDec(d, 1) + '%</span>';
  return '<span class="delta delta-flat">≈ 0%</span>';
}}
function fmtBadge(fmt) {{
  const map = {{'Reels':'b-reels','Video thường':'b-video','Ảnh đơn':'b-photo','Album / Carousel':'b-album','Chia sẻ / Link':'b-link'}};
  return '<span class="badge ' + (map[fmt] || 'b-neutral') + '">' + esc(fmt) + '</span>';
}}
function parseIsoDate(s) {{
  const [y, m, d] = s.split('-').map(Number);
  return new Date(Date.UTC(y, m - 1, d));
}}
function toIsoDate(dt) {{
  return dt.toISOString().slice(0, 10);
}}
function addDays(iso, delta) {{
  const dt = parseIsoDate(iso);
  dt.setUTCDate(dt.getUTCDate() + delta);
  return toIsoDate(dt);
}}
function diffDaysInclusive(fromIso, toIso) {{
  return Math.round((parseIsoDate(toIso) - parseIsoDate(fromIso)) / 86400000) + 1;
}}
function fmtDateVn(iso) {{
  const [y, m, d] = iso.split('-');
  return d + '/' + m + '/' + y;
}}
function fmtShortVn(iso) {{
  const [, m, d] = iso.split('-');
  return d + '/' + m;
}}
function weekdayIdxFromIso(iso) {{
  const day = parseIsoDate(iso).getUTCDay(); // 0=Sun..6=Sat
  return (day + 6) % 7; // 0=Mon..6=Sun
}}
function slotIdForHour(h, timeSlots) {{
  for (const sl of timeSlots) {{
    const sh = Number(sl.start_hour);
    const eh = Number(sl.end_hour);
    const hadj = (eh > 24 && h < 6) ? (h + 24) : h;
    if (hadj >= sh && hadj < eh) return sl.id;
  }}
  return 'khuya';
}}

function computeAndRender(fromIso, toIso, presetLabel) {{
  const ds = DATASET;
  const pages = ds.taxonomy.pages;
  const topics = ds.taxonomy.topics;
  const angles = ds.taxonomy.angles;
  const doctors = ds.taxonomy.doctors;
  const timeSlots = ds.taxonomy.time_slots;

  const topicNameById = Object.fromEntries(topics.map(t => [t.id, t.name]));
  const angleNameById = Object.fromEntries(angles.map(a => [a.id, a.name]));
  const pageShortById = Object.fromEntries(pages.map(p => [p.page_id, p.short_label]));
  const pageColorById = Object.fromEntries(pages.map((p, i) => [p.page_id, PAGE_PALETTE[i % PAGE_PALETTE.length]]));

  const daysCount = diffDaysInclusive(fromIso, toIso);
  const prevTo = addDays(fromIso, -1);
  const prevFrom = addDays(prevTo, -(daysCount - 1));
  const hasPrevPosts = prevFrom >= ds.meta.start_date;

  // Update header labels
  const rangeVn = daysCount === 1 ? fmtDateVn(fromIso) : (fmtDateVn(fromIso) + ' – ' + fmtDateVn(toIso));
  const prevVn = daysCount === 1 ? fmtDateVn(prevFrom) : (fmtDateVn(prevFrom) + ' – ' + fmtDateVn(prevTo));
  const titleLabel = presetLabel || ('Tùy chọn ' + daysCount + ' ngày');
  document.getElementById('heroSub').textContent = titleLabel + ' (' + rangeVn + ') • So sánh kỳ liền trước (' + prevVn + ')';
  document.getElementById('periodBadge').textContent = '📅 ' + rangeVn + ' (' + daysCount + ' ngày)';
  document.getElementById('recDesc').textContent = 'Tổng hợp tự động từ số liệu thực tế giai đoạn ' + rangeVn;

  // 1. Aggregate daily page insights for [fromIso, toIso] and [prevFrom, prevTo]
  function sumPageInsights(pid, d1, d2) {{
    const series = ds.daily_page_insights[pid] || {{}};
    const out = {{views:0, org:0, ads:0, foll:0, nf:0, v3s:0, v30s:0, wt_sec:0, eng:0, new_fl:0}};
    let cur = d1;
    while (cur <= d2) {{
      const row = series[cur];
      if (row) {{
        out.views += row.views || 0;
        out.org += row.org_views || 0;
        out.ads += row.ads_views || 0;
        out.foll += row.foll_views || 0;
        out.nf += row.nf_views || 0;
        out.v3s += row.v3s || 0;
        out.v30s += row.v30s || 0;
        out.wt_sec += row.wt_sec || 0;
        out.eng += row.eng || 0;
        out.new_fl += row.new_fl || 0;
      }}
      cur = addDays(cur, 1);
    }}
    return out;
  }}

  // 2. Daily comments in range
  const commentsByPage = {{}};
  const commentsByPost = {{}};
  for (const p of pages) {{
    let sumC = 0;
    const mapC = ds.daily_total_comments[p.page_id] || {{}};
    let cur = fromIso;
    while (cur <= toIso) {{
      sumC += mapC[cur] || 0;
      cur = addDays(cur, 1);
    }}
    commentsByPage[p.page_id] = sumC;
  }}
  for (const item of ds.daily_post_comments) {{
    if (item.d >= fromIso && item.d <= toIso) {{
      commentsByPost[item.pi] = (commentsByPost[item.pi] || 0) + (item.c || 0);
    }}
  }}

  // 3. Posts in range (and previous period post count for delta)
  const inPeriodPosts = [];
  const prevPostCountByPage = {{}};
  const postById = {{}};
  const shortIdToPost = {{}};

  for (const raw of ds.posts) {{
    if (raw.d >= prevFrom && raw.d <= prevTo) {{
      prevPostCountByPage[raw.p] = (prevPostCountByPage[raw.p] || 0) + 1;
    }}
    if (raw.d >= fromIso && raw.d <= toIso) {{
      const hr = (raw.hr !== undefined && raw.hr !== null) ? Number(raw.hr) : Number(String(raw.t || '00:00').split(':')[0] || 0);
      const wtSec = Number(raw.wt || 0) || Math.round(Number(raw.w || 0) * Number(raw.v3s || 0));
      const post = {{
        id: raw.id,
        vid: raw.vid || '',
        page_id: raw.p,
        page: pageShortById[raw.p] || raw.p,
        d: raw.d,
        hr: hr,
        dt: raw.d + ' ' + raw.t,
        dt_vn: fmtShortVn(raw.d) + ' ' + raw.t,
        wd: raw.wd,
        wd_vn: WEEKDAYS_VN[raw.wd] || '',
        sl: raw.sl,
        fmt: raw.fmt,
        topic_id: raw.tp,
        topic: topicNameById[raw.tp] || 'Chủ đề chung / Khác',
        angle_id: raw.an,
        angle: angleNameById[raw.an] || 'Thương hiệu / Đời sống',
        doctors: raw.dr || [],
        is_paid: !!raw.paid,
        traffic: raw.paid ? 'Paid Ads' : 'Organic',
        caption: raw.cap || '',
        url: raw.url,
        views: raw.v || 0,
        org_v: raw.ov || 0,
        ads_v: raw.av || 0,
        foll_v: raw.fv || 0,
        nf_v: raw.nfv || 0,
        nf_pct: pct(raw.nfv || 0, (raw.fv || 0) + (raw.nfv || 0)),
        v3s: raw.v3s || 0,
        v30s: raw.v30s || 0,
        watch: raw.w || 0,
        wt: wtSec,
        len: raw.len || 0,
        eng: raw.eng || 0,
        er: pct(raw.eng || 0, raw.v || 0),
        cmt: commentsByPost[raw.id] || 0,
        ib: 0,
        tw: 0,
        intent: 0,
        km: 0,
        tk: 0,
        conf: 0,
      }};
      inPeriodPosts.push(post);
      postById[post.id] = post;
      if (post.id.includes('_')) shortIdToPost[post.id.split('_')[1]] = post;
      if (post.vid) shortIdToPost[post.vid] = post;
    }}
  }}

  // 4. Filter & attribute Inboxes in [fromIso, toIso]
  const attrBuckets = {{
    in_period_post: {{label:'Gắn trực tiếp bài đăng trong kỳ', inbox:0, tw:0, intent:0, km:0, tk:0, conf:0}},
    evergreen_post: {{label:'Bài đăng trước kỳ đang chọn (Evergreen)', inbox:0, tw:0, intent:0, km:0, tk:0, conf:0}},
    paid_ad: {{label:'Quảng cáo Click-to-Messenger', inbox:0, tw:0, intent:0, km:0, tk:0, conf:0}},
    organic_direct: {{label:'Inbox tự nhiên (xem trang/Reels)', inbox:0, tw:0, intent:0, km:0, tk:0, conf:0}},
  }};
  const pageInboxAgg = Object.fromEntries(pages.map(p => [p.page_id, {{ib:0, tw:0, intent:0, km:0, tk:0, conf:0, km_conf:0, post_attr_ib:0, post_attr_conf:0}}]));
  const topicDemand = Object.fromEntries(topics.map(t => [t.id, {{ib:0, intent:0, km:0, conf:0}}]));
  const docDemand = Object.fromEntries(doctors.map(d => [d.id, {{ib:0, intent:0, conf:0}}]));
  const evergreenMap = {{}};

  for (const inb of ds.inboxes) {{
    if (inb.d < fromIso || inb.d > toIso) continue;
    const pid = inb.p;
    const pa = pageInboxAgg[pid];
    if (!pa) continue;
    pa.ib += 1;
    if (inb.tw) pa.tw += 1;
    if (inb.in) {{
      pa.intent += 1;
      if (inb.vt === 'tk') pa.tk += 1; else pa.km += 1;
    }}
    if (inb.cf) {{
      pa.conf += 1;
      if (inb.vt !== 'tk') pa.km_conf += 1;
    }}

    const td = topicDemand[inb.tp] || topicDemand['khac'];
    if (td) {{
      td.ib += 1;
      if (inb.in) {{ td.intent += 1; if (inb.vt !== 'tk') td.km += 1; }}
      if (inb.cf) td.conf += 1;
    }}
    for (const did of (inb.dr || [])) {{
      const dd = docDemand[did];
      if (dd) {{
        dd.ib += 1;
        if (inb.in) dd.intent += 1;
        if (inb.cf) dd.conf += 1;
      }}
    }}

    // Match post
    const api = inb.pi || '';
    let mp = null;
    if (api) {{
      if (postById[api]) mp = postById[api];
      else if (api.includes('_') && shortIdToPost[api.split('_')[1]]) mp = shortIdToPost[api.split('_')[1]];
      else if (shortIdToPost[api]) mp = shortIdToPost[api];
    }}

    let bkKey = 'organic_direct';
    if (mp) {{
      bkKey = 'in_period_post';
      mp.ib += 1;
      if (inb.tw) mp.tw += 1;
      if (inb.in) {{
        mp.intent += 1;
        if (inb.vt === 'tk') mp.tk += 1; else mp.km += 1;
      }}
      if (inb.cf) mp.conf += 1;
      pa.post_attr_ib += 1;
      if (inb.cf) pa.post_attr_conf += 1;
    }} else if (api) {{
      bkKey = 'evergreen_post';
      if (!evergreenMap[api]) {{
        evergreenMap[api] = {{
          post_id: api, page: pageShortById[pid] || pid,
          url: 'https://www.facebook.com/' + api,
          cmt: commentsByPost[api] || 0, ib: 0, intent: 0, conf: 0, topics: {{}}
        }};
      }}
      const ev = evergreenMap[api];
      ev.ib += 1;
      if (inb.in) ev.intent += 1;
      if (inb.cf) ev.conf += 1;
      const tname = topicNameById[inb.tp] || 'Chủ đề chung';
      ev.topics[tname] = (ev.topics[tname] || 0) + 1;
      pa.post_attr_ib += 1;
      if (inb.cf) pa.post_attr_conf += 1;
    }} else if (inb.as === 'paid_ad') {{
      bkKey = 'paid_ad';
    }}

    const bk = attrBuckets[bkKey];
    bk.inbox += 1;
    if (inb.tw) bk.tw += 1;
    if (inb.in) {{ bk.intent += 1; if (inb.vt === 'tk') bk.tk += 1; else bk.km += 1; }}
    if (inb.cf) bk.conf += 1;
  }}

  // 5. Build Page Summaries & Global KPIs
  const pageSummaries = [];
  let totPosts = 0, prevTotPosts = 0, totViews = 0, prevTotViews = 0;
  let totOrg = 0, totAds = 0, totV3s = 0, totV30s = 0, totWtSec = 0, prevTotWtSec = 0;
  let totEng = 0, totNewFl = 0, prevTotNewFl = 0, totFlNow = 0;
  let totCmt = 0, totIb = 0, totTw = 0, totIntent = 0, totKm = 0, totTk = 0, totConf = 0, totKmConf = 0;

  for (const p of pages) {{
    const pid = p.page_id;
    const curIns = sumPageInsights(pid, fromIso, toIso);
    const prevIns = sumPageInsights(pid, prevFrom, prevTo);
    const pPosts = inPeriodPosts.filter(x => x.page_id === pid);
    const activeDays = new Set(pPosts.map(x => x.d)).size;
    const pViewsSum = pPosts.reduce((s, x) => s + x.views, 0);
    const avgViewsPost = pPosts.length ? Math.round(pViewsSum / pPosts.length) : 0;
    const watchList = pPosts.filter(x => x.watch > 0).map(x => x.watch);
    const avgWatch = watchList.length ? watchList.reduce((a, b) => a + b, 0) / watchList.length : 0;
    const pa = pageInboxAgg[pid];
    const pCmt = commentsByPage[pid] || 0;
    const prevP = prevPostCountByPage[pid] || 0;

    totPosts += pPosts.length;
    prevTotPosts += prevP;
    totViews += curIns.views;
    prevTotViews += prevIns.views;
    totOrg += curIns.org;
    totAds += curIns.ads;
    totV3s += curIns.v3s;
    totV30s += curIns.v30s;
    totWtSec += curIns.wt_sec;
    prevTotWtSec += prevIns.wt_sec;
    totEng += curIns.eng;
    totNewFl += curIns.new_fl;
    prevTotNewFl += prevIns.new_fl;
    totFlNow += p.followers_count || 0;
    totCmt += pCmt;
    totIb += pa.ib;
    totTw += pa.tw;
    totIntent += pa.intent;
    totKm += pa.km;
    totTk += pa.tk;
    totConf += pa.conf;
    totKmConf += pa.km_conf;

    pageSummaries.push({{
      ...p,
      posts_count: pPosts.length,
      posts_per_week: (pPosts.length * 7) / daysCount,
      active_days: activeDays,
      reels_count: pPosts.filter(x => x.fmt === 'Reels').length,
      video_count: pPosts.filter(x => x.fmt === 'Video thường').length,
      views: curIns.views,
      views_delta: deltaPct(curIns.views, prevIns.views),
      wt_sec: curIns.wt_sec,
      prev_wt_sec: prevIns.wt_sec,
      v3s: curIns.v3s,
      v30s: curIns.v30s,
      org_pct: pct(curIns.org, curIns.org + curIns.ads),
      nf_pct: pct(curIns.nf, curIns.foll + curIns.nf),
      avg_views_post: avgViewsPost,
      avg_watch: avgWatch,
      eng: curIns.eng,
      new_fl: curIns.new_fl,
      cmt: pCmt,
      ib: pa.ib,
      post_attr_ib: pa.post_attr_ib,
      intent: pa.intent,
      km: pa.km,
      tk: pa.tk,
      conf: pa.conf,
      close_rate: pct(pa.conf, pa.intent),
      bookings_per_post: pPosts.length ? pa.conf / pPosts.length : 0,
    }});
  }}

  const allPostViews = inPeriodPosts.reduce((s, x) => s + x.views, 0);
  const avgViewsPerPost = inPeriodPosts.length ? Math.round(allPostViews / inPeriodPosts.length) : 0;
  const allFollV = inPeriodPosts.reduce((s, x) => s + x.foll_v, 0);
  const allNfV = inPeriodPosts.reduce((s, x) => s + x.nf_v, 0);
  const nfSharePct = pct(allNfV, allFollV + allNfV);
  const orgSharePct = pct(totOrg, totOrg + totAds);
  const allWatches = inPeriodPosts.filter(x => x.watch > 0).map(x => x.watch);
  const overallAvgWatch = allWatches.length ? allWatches.reduce((a, b) => a + b, 0) / allWatches.length : 0;

  // Render KPI Strip
  const postsDelta = hasPrevPosts ? deltaPct(totPosts, prevTotPosts) : null;
  const viewsDelta = deltaPct(totViews, prevTotViews);
  const wtDelta = deltaPct(totWtSec, prevTotWtSec);
  const flDelta = deltaPct(totNewFl, prevTotNewFl);
  document.getElementById('kpiGrid').innerHTML = `
    <div class="kpi-card">
      <div class="kpi-label"><span>📝 Tổng bài đăng (4 trang)</span>${{deltaBadge(postsDelta)}}</div>
      <div class="kpi-val">${{fmtInt(totPosts)}} <span style="font-size:14px;font-weight:600;color:var(--muted)">bài</span></div>
      <div class="kpi-sub">Tần suất: <strong>${{fmtDec((totPosts * 7) / daysCount)}} bài/tuần</strong> (${{fmtDec(totPosts / daysCount)}}/ngày)</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label"><span>👁 Tổng Views toàn trang</span>${{deltaBadge(viewsDelta)}}</div>
      <div class="kpi-val">${{fmtInt(totViews)}}</div>
      <div class="kpi-sub">Organic: <strong>${{fmtPct(orgSharePct)}}</strong> • Ads: ${{fmtPct(100 - orgSharePct)}}</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label"><span>🚀 Views TB / bài &amp; Khám phá mới</span></div>
      <div class="kpi-val">${{fmtInt(avgViewsPerPost)}}</div>
      <div class="kpi-sub">Từ <strong>Ngoài Follower: ${{fmtPct(nfSharePct)}}</strong></div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label"><span>⏱ Tổng giờ xem thực (Meta)</span>${{deltaBadge(wtDelta)}}</div>
      <div class="kpi-val">${{fmtWatchHours(totWtSec)}}</div>
      <div class="kpi-sub">Xem TB: <strong>${{fmtDec(overallAvgWatch)}}s/lượt</strong> • Video ≥3s: ${{fmtInt(totV3s)}}</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label"><span>➕ Followers mới</span>${{deltaBadge(flDelta)}}</div>
      <div class="kpi-val">+${{fmtInt(totNewFl)}}</div>
      <div class="kpi-sub">Tổng hiện tại: <strong>${{fmtInt(totFlNow)}}</strong> followers</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label"><span>💬 Tương tác &amp; Inbox Fanpage</span></div>
      <div class="kpi-val">${{fmtInt(totIb)}} <span style="font-size:14px;font-weight:600;color:var(--muted)">inbox</span></div>
      <div class="kpi-sub">Meta Eng: <strong>${{fmtInt(totEng)}}</strong> • Cmt Pancake: ${{fmtInt(totCmt)}}</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label"><span>🩺 Nhu cầu đặt lịch (Khách mới)</span></div>
      <div class="kpi-val">${{fmtInt(totIntent)}} <span style="font-size:14px;font-weight:600;color:var(--muted)">ca</span></div>
      <div class="kpi-sub">Khám mới: <strong>${{fmtInt(totKm)}} (${{fmtPct(pct(totKm, totIntent))}})</strong> • Tái khám: ${{fmtInt(totTk)}}</div>
    </div>
    <div class="kpi-card highlight">
      <div class="kpi-label"><span>✅ Lịch chốt thành công (STT)</span></div>
      <div class="kpi-val">${{fmtInt(totConf)}} <span style="font-size:15px;font-weight:700">lịch</span></div>
      <div class="kpi-sub">Chốt/Nhu cầu: <strong>${{fmtPct(pct(totConf, totIntent))}}</strong> • <strong>${{fmtDec(totPosts ? totConf / totPosts : 0, 2)}} lịch/bài</strong></div>
    </div>
  `;

  // Render Section 1: Pages Table
  document.getElementById('pagesBody').innerHTML = pageSummaries.map(p => {{
    const cadPct = Math.min(100, (p.posts_per_week / Math.max(1, p.target_posts_per_week)) * 100);
    const cadCls = cadPct >= 85 ? 'ok' : (cadPct >= 65 ? 'warn' : 'danger');
    return `<tr>
      <td><div class="page-cell"><span class="page-dot" style="background:${{pageColorById[p.page_id]}}"></span>
        <div><div class="fw-600">${{esc(p.short_label)}}</div><div class="sub-text">${{fmtInt(p.followers_count)}} followers • +${{fmtInt(p.new_fl)}} mới</div></div>
      </div></td>
      <td class="num"><div class="fw-600">${{fmtInt(p.posts_count)}} bài</div>
        <div class="sub-text">${{fmtDec(p.posts_per_week)}}/tuần • ${{p.active_days}}/${{daysCount}} ngày</div>
        <div class="mini-bar"><span class="fill-${{cadCls}}" style="width:${{cadPct.toFixed(0)}}%"></span></div>
      </td>
      <td class="num"><div class="fw-600">${{fmtInt(p.views)}}</div><div class="sub-text">${{deltaBadge(p.views_delta)}}</div></td>
      <td class="num"><div class="fw-600">${{fmtInt(p.avg_views_post)}}</div><div class="sub-text">Ngoài FL: ${{fmtPct(p.nf_pct)}}</div></td>
      <td class="num"><div class="fw-600">${{fmtWatchHours(p.wt_sec, true)}} • ${{fmtDec(p.avg_watch)}}s</div><div class="sub-text">${{p.reels_count}} Reels / ${{p.video_count}} Vid</div></td>
      <td class="num"><div class="fw-600">${{fmtInt(p.eng)}}</div><div class="sub-text">Organic: ${{fmtPct(p.org_pct)}}</div></td>
      <td class="num"><div class="fw-600">${{fmtInt(p.ib)}}</div><div class="sub-text">${{fmtInt(p.cmt)}} cmt • ${{fmtInt(p.post_attr_ib)}} gắn bài</div></td>
      <td class="num"><div class="fw-600">${{fmtInt(p.intent)}}</div><div class="sub-text">Mới: ${{p.km}} • Tái: ${{p.tk}}</div></td>
      <td class="num"><div class="fw-700 text-primary">${{fmtInt(p.conf)}}</div><div class="sub-text">Chốt: ${{fmtPct(p.close_rate)}} • ${{fmtDec(p.bookings_per_post, 2)}}/bài</div></td>
    </tr>`;
  }}).join('');

  // Render Section 2: Funnel & Attribution
  document.getElementById('funnelGrid').innerHTML = `
    <div class="funnel-step"><div class="f-stage">1. Phân phối (Views)</div><div class="f-num">${{fmtInt(totViews)}}</div><div class="f-sub">Organic ${{fmtPct(orgSharePct)}}</div></div>
    <div class="funnel-step"><div class="f-stage">2. Tương tác bài viết</div><div class="f-num">${{fmtInt(totEng)}}</div><div class="f-sub">${{fmtInt(totCmt)}} luồng bình luận</div></div>
    <div class="funnel-step"><div class="f-stage">3. Kết nối Inbox</div><div class="f-num">${{fmtInt(totIb)}}</div><div class="f-sub">${{fmtInt(totTw)}} hội thoại 2 chiều</div></div>
    <div class="funnel-step"><div class="f-stage">4. Nhu cầu đặt lịch</div><div class="f-num">${{fmtInt(totIntent)}}</div><div class="f-sub">${{fmtPct(pct(totIntent, totIb))}} trên Inbox • ${{totKm}} mới</div></div>
    <div class="funnel-step final"><div class="f-stage">5. Chốt lịch (STT)</div><div class="f-num">${{fmtInt(totConf)}}</div><div class="f-sub">${{fmtPct(pct(totConf, totIntent))}} chốt/nhu cầu • ${{totKmConf}} mới</div></div>
  `;

  document.getElementById('attrBody').innerHTML = ['in_period_post', 'evergreen_post', 'paid_ad', 'organic_direct'].map(k => {{
    const bk = attrBuckets[k];
    return `<tr>
      <td class="fw-600">${{esc(bk.label)}}</td>
      <td class="num">${{fmtInt(bk.inbox)}} <span class="sub-inline">(${{fmtPct(pct(bk.inbox, totIb))}})</span></td>
      <td class="num">${{fmtInt(bk.tw)}}</td>
      <td class="num">${{fmtInt(bk.intent)}} <span class="sub-inline">(Mới: ${{bk.km}})</span></td>
      <td class="num fw-700 text-primary">${{fmtInt(bk.conf)}}</td>
      <td class="num">${{fmtPct(pct(bk.conf, bk.intent))}}</td>
    </tr>`;
  }}).join('');

  const evList = Object.values(evergreenMap).sort((a, b) => (b.conf - a.conf) || (b.intent - a.intent) || (b.ib - a.ib)).slice(0, 6);
  document.getElementById('evergreenWrap').innerHTML = evList.length ? `
    <div class="sub-card" style="margin-top:16px">
      <div class="sub-card-head">
        <h4>🌱 Bài đăng trước kỳ đang chọn (Evergreen) tiếp tục sinh chuyển đổi</h4>
        <span class="sub-text">Các bài đăng trước ${{fmtDateVn(fromIso)}} vẫn nhận comment/inbox và tạo lịch hẹn</span>
      </div>
      <div class="table-wrap">
        <table>
          <thead><tr><th>Fanpage</th><th>Chủ đề hỏi</th><th class="num">Cmt kỳ này</th><th class="num">Inbox</th><th class="num">Nhu cầu</th><th class="num">Chốt lịch</th><th class="num">Link</th></tr></thead>
          <tbody>${{evList.map(ev => {{
            const topT = Object.entries(ev.topics).sort((a, b) => b[1] - a[1])[0]?.[0] || 'Chủ đề chung';
            return `<tr><td class="fw-600">${{esc(ev.page)}}</td><td>${{esc(topT)}}</td><td class="num">${{ev.cmt}}</td><td class="num">${{ev.ib}}</td><td class="num">${{ev.intent}}</td><td class="num fw-700 text-primary">${{ev.conf}}</td><td class="num"><a href="${{esc(ev.url)}}" target="_blank" rel="noopener" class="ext-link">Mở bài ↗</a></td></tr>`;
          }}).join('')}}</tbody>
        </table>
      </div>
    </div>` : '';

  // Render Section 3: Real Watch Time & 24h Posting-Time Optimizer
  const dateList = [];
  let dCur = fromIso;
  while (dCur <= toIso) {{
    dateList.push(dCur);
    dCur = addDays(dCur, 1);
  }}
  const wtSel = document.getElementById('wtPageFilter');
  const prevWtPage = wtSel.value;
  wtSel.innerHTML = '<option value="">Tất cả 4 Fanpage</option>' + pages.map(p => `<option value="${{esc(p.page_id)}}">${{esc(p.short_label)}}</option>`).join('');
  if ([...wtSel.options].some(o => o.value === prevWtPage)) wtSel.value = prevWtPage;

  const hourlyInPeriod = (ds.hourly_activity || []).filter(r => r.d >= fromIso && r.d <= toIso);
  TIMING_CTX = {{
    fromIso, toIso, prevFrom, prevTo, daysCount, dateList,
    pages, timeSlots, pageColorById, pageSummaries,
    inPeriodPosts, hourlyInPeriod,
  }};
  const slotSummaries = renderTimingSection();

  // Render Section 4: Topics, Formats, Angles, Doctors
  const topicRows = topics.map(t => {{
    const tPosts = inPeriodPosts.filter(x => x.topic_id === t.id);
    const td = topicDemand[t.id] || {{ib:0, intent:0, km:0, conf:0}};
    const vSum = tPosts.reduce((s, x) => s + x.views, 0);
    return {{
      id: t.id, name: t.name, posts: tPosts.length, post_share: pct(tPosts.length, totPosts),
      avg_views: tPosts.length ? Math.round(vSum / tPosts.length) : 0,
      ib: td.ib, demand_share: pct(td.ib, totIb), intent: td.intent, km: td.km, conf: td.conf,
      close_rate: pct(td.conf, td.intent)
    }};
  }}).sort((a, b) => (b.conf - a.conf) || (b.intent - a.intent) || (b.avg_views - a.avg_views));

  document.getElementById('topicBody').innerHTML = topicRows.map(t => {{
    const gap = t.demand_share - t.post_share;
    let badge = '<span class="badge b-ok">Cân bằng</span>';
    if (t.id === 'khac') badge = '<span class="badge b-neutral">Chung</span>';
    else if (gap >= 5) badge = '<span class="badge b-warn">Thiếu bài (+' + fmtDec(gap) + '%)</span>';
    else if (gap <= -8) badge = '<span class="badge b-info">Đăng nhiều (' + fmtDec(gap) + '%)</span>';
    return `<tr>
      <td class="fw-600">${{esc(t.name)}}</td>
      <td class="num">${{t.posts}} <span class="sub-inline">(${{fmtPct(t.post_share)}})</span></td>
      <td class="num">${{fmtInt(t.avg_views)}}</td>
      <td class="num">${{fmtInt(t.ib)}} <span class="sub-inline">(${{fmtPct(t.demand_share)}})</span></td>
      <td class="num">${{fmtInt(t.intent)}} <span class="sub-inline">(Mới: ${{t.km}})</span></td>
      <td class="num fw-700 text-primary">${{fmtInt(t.conf)}}</td>
      <td class="num">${{fmtPct(t.close_rate)}}</td>
      <td>${{badge}}</td>
    </tr>`;
  }}).join('');

  // Formats
  const fmtMap = {{}};
  for (const p of inPeriodPosts) (fmtMap[p.fmt] = fmtMap[p.fmt] || []).push(p);
  const fmtRows = Object.entries(fmtMap).map(([fmt, list]) => {{
    const vSum = list.reduce((s, x) => s + x.views, 0);
    const eSum = list.reduce((s, x) => s + x.eng, 0);
    const wList = list.filter(x => x.watch > 0).map(x => x.watch);
    const nfN = list.reduce((s, x) => s + x.nf_v, 0);
    const nfD = list.reduce((s, x) => s + x.nf_v + x.foll_v, 0);
    return {{
      fmt, posts: list.length, share: pct(list.length, totPosts),
      avg_views: Math.round(vSum / list.length), nf: pct(nfN, nfD),
      watch: wList.length ? wList.reduce((a, b) => a + b, 0) / wList.length : 0,
      er: pct(eSum, vSum), cmt: list.reduce((s, x) => s + x.cmt, 0),
      ib: list.reduce((s, x) => s + x.ib, 0), conf: list.reduce((s, x) => s + x.conf, 0),
    }};
  }}).sort((a, b) => b.posts - a.posts);
  document.getElementById('fmtBody').innerHTML = fmtRows.length ? fmtRows.map(f => `<tr>
    <td>${{fmtBadge(f.fmt)}}</td>
    <td class="num">${{f.posts}} <span class="sub-inline">(${{fmtPct(f.share)}})</span></td>
    <td class="num fw-600">${{fmtInt(f.avg_views)}}</td>
    <td class="num">${{fmtPct(f.nf)}}</td>
    <td class="num">${{fmtDec(f.watch)}}s</td>
    <td class="num">${{fmtPct(f.er, 2)}}</td>
    <td class="num">${{fmtInt(f.cmt)}}</td>
    <td class="num">${{f.ib}} / <strong class="text-primary">${{f.conf}}</strong></td>
  </tr>`).join('') : '<tr><td colspan="8" style="text-align:center;color:var(--muted)">Không có bài đăng trong khoảng ngày này.</td></tr>';

  // Angles
  const angRows = angles.map(a => {{
    const list = inPeriodPosts.filter(x => x.angle_id === a.id);
    const vSum = list.reduce((s, x) => s + x.views, 0);
    const eSum = list.reduce((s, x) => s + x.eng, 0);
    return {{
      name: a.name, posts: list.length, share: pct(list.length, totPosts),
      avg_views: list.length ? Math.round(vSum / list.length) : 0,
      er: pct(eSum, vSum), cmt: list.reduce((s, x) => s + x.cmt, 0),
      ib: list.reduce((s, x) => s + x.ib, 0), conf: list.reduce((s, x) => s + x.conf, 0),
    }};
  }}).sort((a, b) => b.posts - a.posts);
  document.getElementById('angleBody').innerHTML = angRows.map(a => `<tr>
    <td class="fw-600">${{esc(a.name)}}</td>
    <td class="num">${{a.posts}} <span class="sub-inline">(${{fmtPct(a.share)}})</span></td>
    <td class="num fw-600">${{fmtInt(a.avg_views)}}</td>
    <td class="num">${{fmtPct(a.er, 2)}}</td>
    <td class="num">${{fmtInt(a.cmt)}}</td>
    <td class="num">${{a.ib}} / <strong class="text-primary">${{a.conf}}</strong></td>
  </tr>`).join('');

  // Doctors
  const docRows = doctors.map(d => {{
    const list = inPeriodPosts.filter(x => x.doctors.includes(d.id));
    const dd = docDemand[d.id] || {{ib:0, intent:0, conf:0}};
    const vSum = list.reduce((s, x) => s + x.views, 0);
    return {{
      name: d.name, posts: list.length,
      avg_views: list.length ? Math.round(vSum / list.length) : 0,
      ib: dd.ib, intent: dd.intent, conf: dd.conf, close_rate: pct(dd.conf, dd.intent)
    }};
  }}).sort((a, b) => (b.conf - a.conf) || (b.intent - a.intent) || (b.avg_views - a.avg_views));
  document.getElementById('docBody').innerHTML = docRows.map(d => `<tr>
    <td class="fw-600">${{esc(d.name)}}</td>
    <td class="num">${{d.posts}}</td>
    <td class="num">${{fmtInt(d.avg_views)}}</td>
    <td class="num">${{fmtInt(d.ib)}}</td>
    <td class="num">${{fmtInt(d.intent)}}</td>
    <td class="num fw-700 text-primary">${{fmtInt(d.conf)}}</td>
    <td class="num">${{fmtPct(d.close_rate)}}</td>
  </tr>`).join('');

  // Render Section 5: Diagnostic Buckets
  const topConv = inPeriodPosts.filter(p => p.conf > 0 || p.intent > 0 || p.ib > 0)
    .sort((a, b) => (b.conf - a.conf) || (b.intent - a.intent) || (b.ib - a.ib) || (b.views - a.views)).slice(0, 8);
  const topViral = [...inPeriodPosts].sort((a, b) => (b.views - a.views) || (b.eng - a.eng)).slice(0, 8);
  const leakThresh = Math.max(1500, avgViewsPerPost);
  const leaky = inPeriodPosts.filter(p => p.conf === 0 && (p.views >= leakThresh || p.cmt >= 3))
    .sort((a, b) => (b.cmt - a.cmt) || (b.views - a.views)).slice(0, 8);

  document.getElementById('btnTabConv').textContent = '🏆 Top Chuyển đổi (' + topConv.length + ')';
  document.getElementById('btnTabViral').textContent = '🔥 Top Lan tỏa / Views (' + topViral.length + ')';
  document.getElementById('btnTabLeak').textContent = '⚠️ Nhiều View/Cmt chưa ra lịch (' + leaky.length + ')';

  function renderDiag(list, mode, emptyMsg) {{
    if (!list.length) return '<div class="empty-box">' + esc(emptyMsg) + '</div>';
    return list.map((p, i) => {{
      const pill = mode === 'conv'
        ? `<span class="pill pill-primary">${{p.conf}} lịch • ${{p.intent}} nhu cầu • ${{p.ib}} ib</span>`
        : (mode === 'viral'
          ? `<span class="pill pill-gold">${{fmtInt(p.views)}} views • ${{fmtPct(p.nf_pct)}} mới</span>`
          : `<span class="pill pill-warn">${{fmtInt(p.views)}} views • ${{p.cmt}} cmt • 0 lịch</span>`);
      const wStr = p.watch > 0 ? ' • Xem TB ' + fmtDec(p.watch) + 's' : '';
      return `<div class="diag-card">
        <div class="diag-top">
          <div class="diag-rank">#${{i + 1}}</div>
          <div class="diag-meta">
            <span class="fw-600">${{esc(p.page)}}</span>
            <span>• ${{esc(p.dt_vn)}}</span>
            ${{fmtBadge(p.fmt)}}
            <span class="badge b-neutral">${{esc(p.topic)}}</span>
          </div>
          ${{pill}}
        </div>
        <div class="diag-caption">${{esc(p.caption)}}</div>
        <div class="diag-foot">
          <span>Views: <strong>${{fmtInt(p.views)}}</strong> (${{esc(p.traffic)}}) • Tương tác: <strong>${{fmtInt(p.eng)}}</strong> • Cmt: <strong>${{p.cmt}}</strong>${{wStr}}</span>
          <a href="${{esc(p.url)}}" target="_blank" rel="noopener" class="ext-link">Xem bài ↗</a>
        </div>
      </div>`;
    }}).join('');
  }}
  document.getElementById('diagConv').innerHTML = renderDiag(topConv, 'conv', 'Chưa có bài đăng trong khoảng ngày này gắn trực tiếp Inbox/Lịch qua Comment hoặc Post ID.');
  document.getElementById('diagViral').innerHTML = renderDiag(topViral, 'viral', 'Chưa có bài đăng trong khoảng ngày đã chọn.');
  document.getElementById('diagLeak').innerHTML = renderDiag(leaky, 'leak', 'Không có bài nào rơi vào nhóm nhiều view/comment mà 0 lịch chốt.');

  // Render Section 6: Dynamic Recommendations
  const recs = [];
  const bestSlot = slotSummaries.filter(s => s.posts >= 1).sort((a, b) => b.avg_views - a.avg_views)[0];
  if (bestSlot) {{
    recs.push({{
      tag: 'Khung giờ vàng',
      title: 'Ưu tiên đẩy bài chủ lực vào khung ' + bestSlot.label,
      detail: 'Khung ' + bestSlot.label + ' đạt TB ' + fmtInt(bestSlot.avg_views) + ' lượt xem/bài (' + bestSlot.posts + ' bài, ' + fmtDec(bestSlot.avg_eng) + ' tương tác TB). Nên thử nghiệm thêm khung Tối vàng (18h–21h) nếu đang bỏ trống.'
    }});
  }}
  const gapTopic = topicRows.find(t => t.id !== 'khac' && t.intent >= 3 && t.demand_share > t.post_share + 4);
  if (gapTopic) {{
    recs.push({{
      tag: 'Thiếu nguồn cung nội dung',
      title: 'Tăng tỷ trọng bài viết nhóm ' + gapTopic.name,
      detail: 'Nhóm ' + gapTopic.name + ' chiếm ' + fmtPct(gapTopic.demand_share) + ' nhu cầu Inbox (' + gapTopic.intent + ' nhu cầu, ' + gapTopic.conf + ' lịch chốt) nhưng chỉ chiếm ' + fmtPct(gapTopic.post_share) + ' lượng bài đăng (' + gapTopic.posts + ' bài).'
    }});
  }}
  if (leaky.length) {{
    const l0 = leaky[0];
    recs.push({{
      tag: 'Tối ưu CTA chuyển đổi',
      title: 'Gắn CTA rõ ràng & bình luận ghim cho ' + leaky.length + ' bài nhiều View/Cmt chưa chốt lịch',
      detail: 'Tiêu biểu bài trên ' + l0.page + ' đạt ' + fmtInt(l0.views) + ' views (' + l0.cmt + ' bình luận) nhưng chưa ghi nhận lịch hẹn trực tiếp. Nên ghim bình luận kèm link m.me/<page>?ref=post_... và từ khóa nhận lịch khám.'
    }});
  }}
  const directAttrShare = pct(attrBuckets.in_period_post.inbox + attrBuckets.evergreen_post.inbox, totIb);
  if (totIb > 0) {{
    recs.push({{
      tag: 'Đo lường Attribution',
      title: 'Chuẩn hóa link m.me?ref= và từ khóa CTA cho tệp Inbox tự nhiên',
      detail: 'Giai đoạn này ' + fmtPct(directAttrShare) + ' Inbox được gắn trực tiếp về bài viết qua Comment/Post ID; phần lớn còn lại là khách xem Reels rồi tự bấm Nhắn tin. Gắn link m.me?ref=post_<mã> sẽ giúp đo chính xác bài nào mang khách mới về phòng khám.'
    }});
  }}
  document.getElementById('recGrid').innerHTML = recs.map(r => `<div class="rec-card"><div class="rec-tag">${{esc(r.tag)}}</div><div class="rec-title">${{esc(r.title)}}</div><div class="rec-detail">${{esc(r.detail)}}</div></div>`).join('');

  // Render Section 7: Populate Filter dropdowns & All Posts Table
  CURRENT_POSTS = inPeriodPosts;
  document.getElementById('allPostsTitle').textContent = '7. Chi tiết toàn bộ bài đăng (' + inPeriodPosts.length + ' bài)';
  const prevPageVal = document.getElementById('fPage').value;
  const prevFmtVal = document.getElementById('fFmt').value;
  const prevTopicVal = document.getElementById('fTopic').value;

  document.getElementById('fPage').innerHTML = '<option value="">Tất cả 4 Fanpage</option>' + pages.map(p => `<option value="${{esc(p.page_id)}}">${{esc(p.short_label)}}</option>`).join('');
  document.getElementById('fFmt').innerHTML = '<option value="">Tất cả Định dạng</option>' + fmtRows.map(f => `<option value="${{esc(f.fmt)}}">${{esc(f.fmt)}}</option>`).join('');
  document.getElementById('fTopic').innerHTML = '<option value="">Tất cả Chủ đề</option>' + topicRows.filter(t => t.posts > 0).map(t => `<option value="${{esc(t.name)}}">${{esc(t.name)}}</option>`).join('');

  if ([...document.getElementById('fPage').options].some(o => o.value === prevPageVal)) document.getElementById('fPage').value = prevPageVal;
  if ([...document.getElementById('fFmt').options].some(o => o.value === prevFmtVal)) document.getElementById('fFmt').value = prevFmtVal;
  if ([...document.getElementById('fTopic').options].some(o => o.value === prevTopicVal)) document.getElementById('fTopic').value = prevTopicVal;

  renderAllPostsTable();
}}

function renderTimingSection() {{
  if (!TIMING_CTX) return [];
  const ctx = TIMING_CTX;
  const ds = DATASET;
  const selPid = document.getElementById('wtPageFilter').value || '';
  const activePages = selPid ? ctx.pages.filter(p => p.page_id === selPid) : ctx.pages;
  const posts = selPid ? ctx.inPeriodPosts.filter(p => p.page_id === selPid) : ctx.inPeriodPosts;
  const hourlyRows = selPid ? ctx.hourlyInPeriod.filter(r => r.p === selPid) : ctx.hourlyInPeriod;
  const timeSlots = ctx.timeSlots;

  // 1. Aggregate real watch time from daily_page_insights for activePages
  let curWt = 0, prevWt = 0, curV3s = 0, curV30s = 0;
  const dailyWtByPage = {{}};
  const dailyPostsByPage = {{}};
  for (const d of ctx.dateList) {{
    dailyWtByPage[d] = Object.fromEntries(activePages.map(p => [p.page_id, 0]));
    dailyPostsByPage[d] = Object.fromEntries(activePages.map(p => [p.page_id, 0]));
  }}
  for (const p of activePages) {{
    const series = ds.daily_page_insights[p.page_id] || {{}};
    for (const d of ctx.dateList) {{
      const row = series[d];
      if (row) {{
        const w = row.wt_sec || 0;
        curWt += w;
        curV3s += row.v3s || 0;
        curV30s += row.v30s || 0;
        dailyWtByPage[d][p.page_id] = w;
      }}
    }}
    let cur = ctx.prevFrom;
    while (cur <= ctx.prevTo) {{
      const row = series[cur];
      if (row) prevWt += row.wt_sec || 0;
      cur = addDays(cur, 1);
    }}
  }}
  for (const post of posts) {{
    if (dailyPostsByPage[post.d] && dailyPostsByPage[post.d][post.page_id] !== undefined) {{
      dailyPostsByPage[post.d][post.page_id] += 1;
    }}
  }}

  // 2. Build 24-hour (00h..23h GMT+7) buckets: viewer activity (Pancake) + post watch time (Meta)
  const hours24 = Array.from({{length: 24}}, (_, h) => ({{
    h, label: String(h).padStart(2, '0') + 'h',
    cmt: 0, ib: 0, intent: 0, conf: 0, act: 0,
    posts: 0, videoPosts: 0, wtSec: 0, views: 0, watchSum: 0, watchCnt: 0,
  }}));

  for (const r of hourlyRows) {{
    const hb = hours24[Number(r.h)];
    if (!hb) continue;
    hb.cmt += r.c || 0;
    hb.ib += r.i || 0;
    hb.intent += r.in || 0;
    hb.conf += r.cf || 0;
    hb.act += (r.c || 0) + (r.i || 0);
  }}
  for (const post of posts) {{
    const hb = hours24[Number(post.hr)];
    if (!hb) continue;
    hb.posts += 1;
    hb.views += post.views || 0;
    if (post.wt > 0 || post.watch > 0) {{
      hb.videoPosts += 1;
      hb.wtSec += post.wt || 0;
      if (post.watch > 0) {{ hb.watchSum += post.watch; hb.watchCnt += 1; }}
    }}
  }}
  for (const hb of hours24) {{
    hb.avgWtPerVid = hb.videoPosts ? (hb.wtSec / hb.videoPosts) : 0;
    hb.avgWatchSec = hb.watchCnt ? (hb.watchSum / hb.watchCnt) : 0;
  }}

  const maxAct24 = Math.max(1, ...hours24.map(x => x.act));
  const maxAvgWt24 = Math.max(1, ...hours24.map(x => x.avgWtPerVid));
  const topActHours = [...hours24].sort((a, b) => b.act - a.act);
  const topPeakSet = new Set(topActHours.slice(0, 4).filter(x => x.act > 0).map(x => x.h));
  const gapHours = topActHours.filter(x => x.act >= maxAct24 * 0.55 && x.posts === 0);
  const gapSet = new Set(gapHours.map(x => x.h));

  // Best posting hour by real watch time
  const postedHours = hours24.filter(x => x.videoPosts > 0);
  const bestWatchHour = [...postedHours].sort((a, b) => (b.avgWtPerVid - a.avgWtPerVid) || (b.avgWatchSec - a.avgWatchSec))[0];
  const peakActHour = topActHours[0];
  const bestGapHour = gapHours[0];
  const watchList = posts.filter(x => x.watch > 0).map(x => x.watch);
  const avgWatchSecAll = watchList.length ? watchList.reduce((a, b) => a + b, 0) / watchList.length : 0;
  const v30sRatio = pct(curV30s, curV3s);

  // Render 4 Watch-Time KPI Cards
  const wtDelta = deltaPct(curWt, prevWt);
  const suggestHour = bestGapHour ? ((bestGapHour.h + 23) % 24) : (peakActHour ? ((peakActHour.h + 23) % 24) : 18);
  const suggestLabel = String(suggestHour).padStart(2, '0') + 'h30';
  document.getElementById('wtKpiGrid').innerHTML = `
    <div class="wt-kpi">
      <div class="wt-kpi-lbl"><span>⏱ Tổng thời gian xem thực</span>${{deltaBadge(wtDelta)}}</div>
      <div class="wt-kpi-val">${{fmtWatchHours(curWt)}}</div>
      <div class="wt-kpi-sub">TB <strong>${{fmtWatchHours(curWt / ctx.daysCount)}}/ngày</strong> • Xem ≥30s: <strong>${{fmtPct(v30sRatio)}}</strong></div>
    </div>
    <div class="wt-kpi gold">
      <div class="wt-kpi-lbl"><span>🏆 Giờ đăng có giờ xem thực cao nhất</span></div>
      <div class="wt-kpi-val">${{bestWatchHour ? bestWatchHour.label + ' (' + fmtWatchHours(bestWatchHour.avgWtPerVid, true) + '/vid)' : 'Chưa có bài'}}</div>
      <div class="wt-kpi-sub">${{bestWatchHour ? bestWatchHour.videoPosts + ' video • Xem TB ' + fmtDec(bestWatchHour.avgWatchSec) + 's/lượt • Tổng ' + fmtWatchHours(bestWatchHour.wtSec) : 'Không có video đăng trong kỳ'}}</div>
    </div>
    <div class="wt-kpi">
      <div class="wt-kpi-lbl"><span>🔥 Đỉnh khán giả tương tác (Cmt+Ib)</span></div>
      <div class="wt-kpi-val">${{peakActHour && peakActHour.act > 0 ? peakActHour.label + ' – ' + String((peakActHour.h + 1) % 24).padStart(2, '0') + 'h' : '—'}}</div>
      <div class="wt-kpi-sub">${{peakActHour && peakActHour.act > 0 ? fmtInt(peakActHour.act) + ' lượt (' + peakActHour.cmt + ' cmt, ' + peakActHour.ib + ' ib, ' + peakActHour.intent + ' nhu cầu)' : 'Chưa có tương tác'}}</div>
    </div>
    <div class="wt-kpi gold">
      <div class="wt-kpi-lbl"><span>🎯 Khung giờ nên thử nghiệm đăng</span></div>
      <div class="wt-kpi-val">${{bestGapHour ? suggestLabel + ' (trước đỉnh ' + bestGapHour.label + ')' : suggestLabel}}</div>
      <div class="wt-kpi-sub">${{bestGapHour ? 'Khung ' + bestGapHour.label + ' có ' + fmtInt(bestGapHour.act) + ' lượt KH nhưng 0 bài đăng' : 'Đăng trước đỉnh tương tác 30–60 phút để tối ưu phân phối'}}</div>
    </div>
  `;

  // Render 24-hour Dual-Bar Chart
  document.getElementById('hour24Chart').innerHTML = hours24.map(hb => {{
    const hAct = hb.act > 0 ? Math.max(4, Math.round((hb.act / maxAct24) * 100)) : 0;
    const hWt = hb.avgWtPerVid > 0 ? Math.max(4, Math.round((hb.avgWtPerVid / maxAvgWt24) * 100)) : 0;
    const isGap = gapSet.has(hb.h);
    const isPeak = topPeakSet.has(hb.h);
    const topTxt = hb.posts > 0 ? (hb.posts + 'b') : (isGap ? '⚡' : '');
    const tipAct = hb.label + ' (Khán giả): ' + hb.act + ' lượt (' + hb.cmt + ' cmt + ' + hb.ib + ' inbox, ' + hb.intent + ' nhu cầu, ' + hb.conf + ' lịch)';
    const tipWt = hb.label + ' (Bài đăng): ' + hb.posts + ' bài, TB ' + fmtWatchHours(hb.avgWtPerVid) + '/video, xem TB ' + fmtDec(hb.avgWatchSec) + 's/lượt';
    return `<div class="h24-col ${{isGap ? 'gap-col' : ''}}">
      <div class="h24-top" title="${{esc(tipWt)}}">${{topTxt}}</div>
      <div class="h24-bars">
        <div class="h24-bar-act" style="height:${{hAct}}%" title="${{esc(tipAct)}}"></div>
        <div class="h24-bar-wt" style="height:${{hWt}}%" title="${{esc(tipWt)}}"></div>
      </div>
      <div class="h24-lbl ${{isPeak ? 'peak' : ''}}">${{hb.label}}</div>
    </div>`;
  }}).join('');

  // Render Daily Trend Chart (toggle between Real Watch Hours and Posts Count)
  const tickStep = ctx.daysCount > 35 ? 5 : (ctx.daysCount > 15 ? 3 : 1);
  if (DAILY_TREND_MODE === 'wt') {{
    document.getElementById('dailyTrendTitle').textContent = 'Xu hướng Thời gian xem thực hằng ngày (Meta)';
    document.getElementById('cadenceMeta').textContent = 'Tổng: ' + fmtWatchHours(curWt) + ' / ' + ctx.daysCount + ' ngày (TB ' + fmtWatchHours(curWt / ctx.daysCount) + '/ngày)';
    const maxDayWt = Math.max(1, ...ctx.dateList.map(d => Object.values(dailyWtByPage[d]).reduce((a, b) => a + b, 0)));
    document.getElementById('cadenceChart').innerHTML = ctx.dateList.map((d, idx) => {{
      const vals = dailyWtByPage[d];
      const totD = Object.values(vals).reduce((a, b) => a + b, 0);
      const segs = activePages.map(p => {{
        const w = vals[p.page_id] || 0;
        if (!w) return '';
        return `<div class="bar-seg" style="height:${{((w / maxDayWt) * 100).toFixed(1)}}%;background:${{ctx.pageColorById[p.page_id]}}" title="${{esc(fmtDateVn(d) + ' • ' + p.short_label + ': ' + fmtWatchHours(w))}}"></div>`;
      }}).join('');
      const showLbl = (idx % tickStep === 0) || (idx === ctx.dateList.length - 1);
      const wdTxt = ctx.daysCount <= 10 ? '<br/><span>' + WEEKDAYS_VN[weekdayIdxFromIso(d)] + '</span>' : '';
      const valTxt = ctx.daysCount <= 14 ? fmtWatchHours(totD, true) : (totD && showLbl ? fmtWatchHours(totD, true) : '');
      return `<div class="day-col"><div class="day-val">${{valTxt}}</div><div class="day-stack">${{segs}}</div><div class="day-lbl">${{showLbl ? fmtShortVn(d) + wdTxt : '&nbsp;'}}</div></div>`;
    }}).join('');
  }} else {{
    document.getElementById('dailyTrendTitle').textContent = 'Số bài đăng theo ngày (tách 4 Fanpage)';
    document.getElementById('cadenceMeta').textContent = 'Tổng: ' + posts.length + ' bài / ' + ctx.daysCount + ' ngày';
    const maxDayP = Math.max(1, ...ctx.dateList.map(d => Object.values(dailyPostsByPage[d]).reduce((a, b) => a + b, 0)));
    document.getElementById('cadenceChart').innerHTML = ctx.dateList.map((d, idx) => {{
      const counts = dailyPostsByPage[d];
      const totalD = Object.values(counts).reduce((a, b) => a + b, 0);
      const segs = activePages.map(p => {{
        const c = counts[p.page_id] || 0;
        if (!c) return '';
        return `<div class="bar-seg" style="height:${{((c / maxDayP) * 100).toFixed(1)}}%;background:${{ctx.pageColorById[p.page_id]}}" title="${{esc(fmtDateVn(d) + ' • ' + p.short_label + ': ' + c + ' bài')}}"></div>`;
      }}).join('');
      const showLbl = (idx % tickStep === 0) || (idx === ctx.dateList.length - 1);
      const wdTxt = ctx.daysCount <= 10 ? '<br/><span>' + WEEKDAYS_VN[weekdayIdxFromIso(d)] + '</span>' : '';
      return `<div class="day-col"><div class="day-val">${{ctx.daysCount <= 16 ? totalD : (totalD && showLbl ? totalD : '')}}</div><div class="day-stack">${{segs}}</div><div class="day-lbl">${{showLbl ? fmtShortVn(d) + wdTxt : '&nbsp;'}}</div></div>`;
    }}).join('');
  }}
  document.getElementById('cadenceLegend').innerHTML = activePages.map(p => `<span class="legend-item"><i style="background:${{ctx.pageColorById[p.page_id]}}"></i>${{esc(p.short_label)}}</span>`).join('');

  // 3. 5-Slot Watch-Time & Audience Activity Table
  const slotActMap = Object.fromEntries(timeSlots.map(sl => [sl.id, {{cmt:0, ib:0, intent:0, conf:0, act:0}}]));
  for (const hb of hours24) {{
    const sid = slotIdForHour(hb.h, timeSlots);
    const sa = slotActMap[sid];
    if (sa) {{
      sa.cmt += hb.cmt; sa.ib += hb.ib; sa.intent += hb.intent; sa.conf += hb.conf; sa.act += hb.act;
    }}
  }}
  const totalActAll = Object.values(slotActMap).reduce((s, x) => s + x.act, 0);

  const slotSummaries = timeSlots.map(sl => {{
    const sPosts = posts.filter(x => x.sl === sl.id);
    const vPosts = sPosts.filter(x => x.wt > 0 || x.watch > 0);
    const vSum = sPosts.reduce((s, x) => s + x.views, 0);
    const eSum = sPosts.reduce((s, x) => s + x.eng, 0);
    const wtSum = vPosts.reduce((s, x) => s + x.wt, 0);
    const wList = sPosts.filter(x => x.watch > 0).map(x => x.watch);
    const sa = slotActMap[sl.id] || {{cmt:0, ib:0, intent:0, conf:0, act:0}};
    return {{
      ...sl,
      posts: sPosts.length,
      video_posts: vPosts.length,
      share: pct(sPosts.length, posts.length),
      avg_views: sPosts.length ? Math.round(vSum / sPosts.length) : 0,
      avg_eng: sPosts.length ? eSum / sPosts.length : 0,
      wt_sum: wtSum,
      avg_wt_per_vid: vPosts.length ? (wtSum / vPosts.length) : 0,
      avg_watch_sec: wList.length ? wList.reduce((a, b) => a + b, 0) / wList.length : 0,
      act: sa.act,
      act_share: pct(sa.act, totalActAll),
      act_intent: sa.intent,
      act_conf: sa.conf,
      ib: sPosts.reduce((s, x) => s + x.ib, 0),
      conf: sPosts.reduce((s, x) => s + x.conf, 0),
    }};
  }});

  const maxSlotAvgWt = Math.max(1, ...slotSummaries.map(s => s.avg_wt_per_vid));
  document.getElementById('slotBody').innerHTML = slotSummaries.map(s => {{
    let evalBadge = '<span class="badge b-neutral">Ít dữ liệu</span>';
    if (s.posts === 0 && s.act_share >= 15) evalBadge = '<span class="badge b-warn">⚡ Trống giờ đông KH</span>';
    else if (s.posts > 0 && s.avg_wt_per_vid >= maxSlotAvgWt * 0.85) evalBadge = '<span class="badge b-ok">🔥 Giờ vàng</span>';
    else if (s.posts > 0 && s.avg_wt_per_vid >= maxSlotAvgWt * 0.5) evalBadge = '<span class="badge b-info">✅ Ổn định</span>';
    else if (s.posts > 0) evalBadge = '<span class="badge b-neutral">📉 Thấp hơn TB</span>';
    return `<tr>
      <td class="fw-600">${{esc(s.label)}}</td>
      <td class="num">${{s.posts}} <span class="sub-inline">(${{fmtPct(s.share)}})</span></td>
      <td class="num fw-600">${{s.video_posts ? fmtWatchHours(s.avg_wt_per_vid, true) : '—'}}<div class="sub-text">${{s.wt_sum ? 'Tổng ' + fmtWatchHours(s.wt_sum, true) : ''}}</div></td>
      <td class="num">${{s.avg_watch_sec > 0 ? fmtDec(s.avg_watch_sec) + 's' : '—'}}</td>
      <td class="num">${{fmtInt(s.act)}} <span class="sub-inline">(${{fmtPct(s.act_share)}})</span><div class="sub-text">${{s.act_intent}} nhu cầu</div></td>
      <td class="num fw-700 text-primary">${{s.act_conf}}</td>
      <td>${{evalBadge}}</td>
    </tr>`;
  }}).join('');

  // 4. 3-Mode Heatmap (Weekday x TimeSlot)
  const hmMap = {{}};
  for (let w = 0; w < 7; w++) for (const sl of timeSlots) {{
    hmMap[w + ':' + sl.id] = {{posts:0, vPosts:0, wtSec:0, watchSum:0, watchCnt:0, views:0, act:0, intent:0, conf:0, ib:0}};
  }}
  for (const p of posts) {{
    const cell = hmMap[p.wd + ':' + p.sl];
    if (cell) {{
      cell.posts += 1; cell.views += p.views; cell.ib += p.ib; cell.conf += p.conf;
      if (p.wt > 0 || p.watch > 0) {{ cell.vPosts += 1; cell.wtSec += p.wt; }}
      if (p.watch > 0) {{ cell.watchSum += p.watch; cell.watchCnt += 1; }}
    }}
  }}
  for (const r of hourlyRows) {{
    const wi = weekdayIdxFromIso(r.d);
    const sid = slotIdForHour(Number(r.h), timeSlots);
    const cell = hmMap[wi + ':' + sid];
    if (cell) {{ cell.act += (r.c || 0) + (r.i || 0); cell.intent += (r.in || 0); }}
  }}

  if (HM_MODE === 'wt') {{
    document.getElementById('hmTitle').textContent = 'Heatmap Thứ × Khung giờ đăng (Thời gian xem thực TB / video)';
    document.getElementById('hmSub').textContent = 'Ô càng đậm = Thời gian xem thực trung bình mỗi video đăng ở khung đó càng cao';
  }} else if (HM_MODE === 'views') {{
    document.getElementById('hmTitle').textContent = 'Heatmap Thứ × Khung giờ đăng (Views TB / bài)';
    document.getElementById('hmSub').textContent = 'Ô càng đậm = Views trung bình mỗi bài càng cao';
  }} else {{
    document.getElementById('hmTitle').textContent = 'Heatmap Thứ × Khung giờ (Nhịp khán giả Comment + Inbox thực tế)';
    document.getElementById('hmSub').textContent = 'Ô càng đậm = Khán giả tương tác & hỏi đặt lịch càng đông (hiển thị cả những khung chưa đăng bài)';
  }}

  const maxHm = Math.max(1, ...Object.values(hmMap).map(c => {{
    if (HM_MODE === 'wt') return c.vPosts ? (c.wtSec / c.vPosts) : 0;
    if (HM_MODE === 'views') return c.posts ? (c.views / c.posts) : 0;
    return c.act;
  }}));
  document.getElementById('hmHeader').innerHTML = '<th>Thứ</th>' + timeSlots.map(sl => '<th>' + esc(sl.label) + '</th>').join('');
  document.getElementById('hmBody').innerHTML = WEEKDAYS_VN.map((wn, wi) => {{
    const tds = timeSlots.map(sl => {{
      const c = hmMap[wi + ':' + sl.id];
      if (HM_MODE === 'act') {{
        if (!c.act) return '<td class="hm-cell hm-empty">—</td>';
        const ratio = Math.min(1, c.act / maxHm);
        const alpha = (0.12 + 0.58 * ratio).toFixed(2);
        const dark = ratio >= 0.65 ? 'hm-dark' : '';
        return `<td class="hm-cell ${{dark}}" style="background:rgba(5,112,121,${{alpha}})"><div class="hm-v">${{fmtInt(c.act)}} lượt</div><div class="hm-sub">${{c.intent}} nhu cầu • ${{c.posts}} bài</div></td>`;
      }}
      if (HM_MODE === 'wt') {{
        if (!c.vPosts) return '<td class="hm-cell hm-empty">—</td>';
        const avgWt = c.wtSec / c.vPosts;
        const avgS = c.watchCnt ? (c.watchSum / c.watchCnt) : 0;
        const ratio = Math.min(1, avgWt / maxHm);
        const alpha = (0.14 + 0.58 * ratio).toFixed(2);
        const dark = ratio >= 0.62 ? 'hm-dark' : '';
        return `<td class="hm-cell ${{dark}}" style="background:rgba(181,132,76,${{alpha}})"><div class="hm-v">${{fmtWatchHours(avgWt, true)}}/vid</div><div class="hm-sub">${{c.vPosts}} vid • ${{fmtDec(avgS)}}s/lượt</div></td>`;
      }}
      if (!c.posts) return '<td class="hm-cell hm-empty">—</td>';
      const avgV = Math.round(c.views / c.posts);
      const ratio = Math.min(1, avgV / maxHm);
      const alpha = (0.12 + 0.58 * ratio).toFixed(2);
      const dark = ratio >= 0.65 ? 'hm-dark' : '';
      const extra = c.conf > 0 ? ' • ' + c.conf + ' lịch' : (c.ib > 0 ? ' • ' + c.ib + ' ib' : '');
      return `<td class="hm-cell ${{dark}}" style="background:rgba(5,112,121,${{alpha}})"><div class="hm-v">${{fmtInt(avgV)}}</div><div class="hm-sub">${{c.posts}} bài${{extra}}</div></td>`;
    }}).join('');
    return `<tr><td class="fw-600">${{wn}}</td>${{tds}}</tr>`;
  }}).join('');

  // 5. Per-Fanpage Optimal Posting Schedule Table (always shows all 4 pages for comparison)
  document.getElementById('pageTimingBody').innerHTML = ctx.pageSummaries.map(ps => {{
    const pid = ps.page_id;
    const pPosts = ctx.inPeriodPosts.filter(x => x.page_id === pid);
    const pHourly = ctx.hourlyInPeriod.filter(r => r.p === pid);
    const pH24 = Array.from({{length: 24}}, (_, h) => ({{h, act:0, intent:0, posts:0, vPosts:0, wtSec:0}}));
    for (const r of pHourly) {{
      const b = pH24[Number(r.h)];
      if (b) {{ b.act += (r.c || 0) + (r.i || 0); b.intent += (r.in || 0); }}
    }}
    for (const post of pPosts) {{
      const b = pH24[Number(post.hr)];
      if (b) {{ b.posts += 1; if (post.wt > 0 || post.watch > 0) {{ b.vPosts += 1; b.wtSec += post.wt; }} }}
    }}
    const bestPosted = [...pH24].filter(x => x.vPosts > 0).sort((a, b) => (b.wtSec / b.vPosts) - (a.wtSec / a.vPosts))[0];
    const sortedAct = [...pH24].sort((a, b) => b.act - a.act);
    const top2Act = sortedAct.slice(0, 2).filter(x => x.act > 0);
    const pMaxAct = Math.max(1, sortedAct[0]?.act || 1);
    const bestGap = sortedAct.find(x => x.act >= pMaxAct * 0.55 && x.posts === 0);

    const bestPostedTxt = bestPosted
      ? `<strong>${{String(bestPosted.h).padStart(2,'0')}}h</strong> (${{fmtWatchHours(bestPosted.wtSec / bestPosted.vPosts, true)}}/vid • ${{bestPosted.vPosts}} vid)`
      : '—';
    const peakActTxt = top2Act.length
      ? top2Act.map(x => `<strong>${{String(x.h).padStart(2,'0')}}h</strong> (${{x.act}})`).join(', ')
      : '—';
    const gapTxt = bestGap
      ? `<span class="badge b-warn">${{String(bestGap.h).padStart(2,'0')}}h (${{bestGap.act}} lượt, 0 bài)</span>`
      : '<span class="badge b-ok">Đã phủ giờ cao điểm</span>';

    // Recommended posting slots = keep best posted hour + add 30-60m before peak gap/activity
    const recSlots = [];
    if (bestPosted) recSlots.push(String(bestPosted.h).padStart(2, '0') + 'h15');
    if (bestGap) {{
      const rh = (bestGap.h + 23) % 24;
      const rs = String(rh).padStart(2, '0') + 'h30';
      if (!recSlots.includes(rs)) recSlots.push(rs);
    }} else if (top2Act[0]) {{
      const rh = (top2Act[0].h + 23) % 24;
      const rs = String(rh).padStart(2, '0') + 'h30';
      if (!recSlots.includes(rs)) recSlots.push(rs);
    }}
    return `<tr>
      <td><div class="page-cell"><span class="page-dot" style="background:${{ctx.pageColorById[pid]}}"></span><span class="fw-600">${{esc(ps.short_label)}}</span></div></td>
      <td class="num fw-600">${{fmtWatchHours(ps.wt_sec)}}</td>
      <td>${{bestPostedTxt}}</td>
      <td>${{peakActTxt}}</td>
      <td>${{gapTxt}}</td>
      <td class="fw-700 text-primary">${{recSlots.join(' & ') || '07h15 & 19h30'}}</td>
    </tr>`;
  }}).join('');

  return slotSummaries;
}}

function renderAllPostsTable() {{
  const pVal = document.getElementById('fPage').value;
  const fVal = document.getElementById('fFmt').value;
  const tVal = document.getElementById('fTopic').value;
  const trVal = document.getElementById('fTraffic').value;
  const sVal = document.getElementById('fSort').value;
  const qVal = (document.getElementById('fSearch').value || '').trim().toLowerCase();

  let rows = CURRENT_POSTS.filter(p => {{
    if (pVal && p.page_id !== pVal) return false;
    if (fVal && p.fmt !== fVal) return false;
    if (tVal && p.topic !== tVal) return false;
    if (trVal && p.traffic !== trVal) return false;
    if (qVal && !p.caption.toLowerCase().includes(qVal) && !p.page.toLowerCase().includes(qVal) && !p.topic.toLowerCase().includes(qVal)) return false;
    return true;
  }});

  rows.sort((a, b) => {{
    if (sVal === 'wt') return (b.wt - a.wt) || (b.views - a.views);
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
    const trafficBadge = p.is_paid ? '<span class="badge b-warn">Paid Ads</span>' : '<span class="badge b-ok">Organic</span>';
    const watchStr = p.watch > 0 ? fmtDec(p.watch) + 's' : '—';
    const wtStr = p.wt > 0 ? fmtWatchHours(p.wt, true) : (p.v3s > 0 ? fmtInt(p.v3s) + ' v3s' : '—');
    const convHtml = p.conf > 0
      ? '<strong class="text-primary">' + p.conf + ' chốt</strong> / ' + p.intent + ' nc'
      : (p.intent > 0 ? p.intent + ' nhu cầu' : '—');
    return `<tr>
      <td><div class="fw-600">${{esc(p.page)}}</div><div class="sub-text">${{esc(p.wd_vn)}}, ${{esc(p.dt_vn)}}</div></td>
      <td style="max-width:360px"><div style="margin-bottom:4px">${{fmtBadge(p.fmt)}} ${{trafficBadge}} <span class="badge b-neutral">${{esc(p.topic)}}</span></div>
      <div>${{esc(p.caption)}} <a href="${{esc(p.url)}}" target="_blank" rel="noopener" class="ext-link">↗</a></div></td>
      <td class="num fw-600">${{fmtInt(p.views)}}</td>
      <td class="num">${{fmtDec(p.nf_pct)}}%</td>
      <td class="num"><div class="fw-600">${{wtStr}}</div><div class="sub-text">TB: ${{watchStr}}</div></td>
      <td class="num"><div>${{fmtInt(p.eng)}}</div><div class="sub-text">ER ${{fmtDec(p.er)}}%</div></td>
      <td class="num">${{fmtInt(p.cmt)}}</td>
      <td class="num">${{fmtInt(p.ib)}}</td>
      <td class="num">${{convHtml}}</td>
    </tr>`;
  }}).join('');
}}

function selectPreset(presetKey, pushUrl = true) {{
  const endIso = DATASET.meta.end_date;
  const startMin = DATASET.meta.start_date;
  const daysMap = {{'1d': 1, '7d': 7, '30d': 30, '60d': 60}};
  const labelMap = {{'1d': 'Báo cáo Ngày hôm qua', '7d': 'Báo cáo 7 ngày qua', '30d': 'Báo cáo 30 ngày qua', '60d': 'Báo cáo 60 ngày qua'}};
  const n = daysMap[presetKey] || 7;
  let fromIso = addDays(endIso, -(n - 1));
  if (fromIso < startMin) fromIso = startMin;

  document.querySelectorAll('.preset-btn').forEach(b => b.classList.toggle('active', b.dataset.preset === presetKey));
  document.getElementById('dateFrom').value = fromIso;
  document.getElementById('dateTo').value = endIso;
  document.getElementById('rangeError').style.display = 'none';

  if (pushUrl) {{
    const url = new URL(window.location.href);
    url.searchParams.set('preset', presetKey);
    url.searchParams.delete('from');
    url.searchParams.delete('to');
    history.replaceState(null, '', url.toString());
  }}
  computeAndRender(fromIso, endIso, labelMap[presetKey]);
}}

function applyCustomRange(pushUrl = true) {{
  const startMin = DATASET.meta.start_date;
  const endMax = DATASET.meta.end_date;
  const fromIso = document.getElementById('dateFrom').value;
  const toIso = document.getElementById('dateTo').value;
  const errEl = document.getElementById('rangeError');

  if (!fromIso || !toIso) {{
    errEl.textContent = 'Vui lòng chọn đủ Từ ngày và Đến ngày.';
    errEl.style.display = 'inline';
    return;
  }}
  if (fromIso > toIso) {{
    errEl.textContent = 'Ngày bắt đầu phải nhỏ hơn hoặc bằng ngày kết thúc.';
    errEl.style.display = 'inline';
    return;
  }}
  if (fromIso < startMin || toIso > endMax) {{
    errEl.textContent = 'Chỉ hỗ trợ chọn trong 60 ngày gần nhất (' + fmtDateVn(startMin) + ' – ' + fmtDateVn(endMax) + ').';
    errEl.style.display = 'inline';
    return;
  }}
  errEl.style.display = 'none';
  document.querySelectorAll('.preset-btn').forEach(b => b.classList.remove('active'));
  if (pushUrl) {{
    const url = new URL(window.location.href);
    url.searchParams.delete('preset');
    url.searchParams.set('from', fromIso);
    url.searchParams.set('to', toIso);
    history.replaceState(null, '', url.toString());
  }}
  const n = diffDaysInclusive(fromIso, toIso);
  computeAndRender(fromIso, toIso, 'Tùy chọn (' + n + ' ngày)');
}}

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

// Section 3 interactive controls (Fanpage filter, Daily Trend toggle, Heatmap 3-mode toggle)
document.getElementById('wtPageFilter').addEventListener('change', () => renderTimingSection());
document.querySelectorAll('#dailyTrendToggle .seg-btn').forEach(btn => {{
  btn.addEventListener('click', () => {{
    DAILY_TREND_MODE = btn.dataset.mode;
    document.querySelectorAll('#dailyTrendToggle .seg-btn').forEach(b => b.classList.toggle('active', b === btn));
    renderTimingSection();
  }});
}});
document.querySelectorAll('#hmModeToggle .seg-btn').forEach(btn => {{
  btn.addEventListener('click', () => {{
    HM_MODE = btn.dataset.hm;
    document.querySelectorAll('#hmModeToggle .seg-btn').forEach(b => b.classList.toggle('active', b === btn));
    renderTimingSection();
  }});
}});

// Filter events
['fPage','fFmt','fTopic','fTraffic','fSort'].forEach(id => document.getElementById(id).addEventListener('change', renderAllPostsTable));
document.getElementById('fSearch').addEventListener('input', renderAllPostsTable);
document.querySelectorAll('.preset-btn').forEach(btn => btn.addEventListener('click', () => selectPreset(btn.dataset.preset, true)));
document.getElementById('applyRangeBtn').addEventListener('click', () => applyCustomRange(true));

// Bootstrap dataset
(async function init() {{
  try {{
    const resp = await fetch('./data/dataset_60d.json?v={_esc(cache_bust)}', {{cache: 'no-store'}});
    if (!resp.ok) throw new Error('HTTP ' + resp.status);
    DATASET = await resp.json();

    const startMin = DATASET.meta.start_date;
    const endMax = DATASET.meta.end_date;
    const df = document.getElementById('dateFrom');
    const dt = document.getElementById('dateTo');
    df.min = startMin; df.max = endMax;
    dt.min = startMin; dt.max = endMax;

    document.getElementById('updateMeta').textContent =
      'Cập nhật: ' + DATASET.meta.generated_at_vn + ' (GMT+7) • Dữ liệu 60 ngày (' + fmtShortVn(startMin) + ' – ' + fmtDateVn(endMax) + ')';
    document.getElementById('footerMeta').textContent =
      'Nguồn dữ liệu: Meta Graph API v21.0 + Pancake API • Cập nhật tự động lúc ' + DATASET.meta.generated_at_vn + ' (GMT+7) • Không chứa PII.';

    document.getElementById('loadingPanel').style.display = 'none';
    document.getElementById('dashboardRoot').style.display = 'block';

    // Check URL params
    const params = new URLSearchParams(window.location.search);
    const qFrom = params.get('from');
    const qTo = params.get('to');
    const qPreset = params.get('preset');
    if (qFrom && qTo && qFrom >= startMin && qTo <= endMax && qFrom <= qTo) {{
      df.value = qFrom; dt.value = qTo;
      applyCustomRange(false);
    }} else if (qPreset && ['1d','7d','30d','60d'].includes(qPreset)) {{
      selectPreset(qPreset, false);
    }} else {{
      selectPreset('7d', false);
    }}
  }} catch (err) {{
    document.getElementById('loadingPanel').innerHTML =
      '<div style="color:#DC2626;font-weight:700">Không thể tải dữ liệu 60 ngày (./data/dataset_60d.json): ' + esc(err.message) + '</div>';
  }}
}})();
</script>
</body>
</html>
"""
