from __future__ import annotations

import html
from datetime import date, datetime
from typing import Dict, List, Optional

from .models import ProjectNotice, utc_now

_STYLE = """
:root { color-scheme: light dark; --bg:#fff; --fg:#1a1a1a; --muted:#666; --line:#e3e3e6;
  --chip:#eef1f5; --chip-fg:#333; --accent:#1f6feb; --urgent:#d1242f; --soon:#bf8700; --past:#999; }
@media (prefers-color-scheme: dark) { :root { --bg:#0f1115; --fg:#e6e6e6; --muted:#9aa0a6;
  --line:#2a2f37; --chip:#1c2128; --chip-fg:#c9d1d9; --accent:#4c8dff; --urgent:#ff6b6b;
  --soon:#e3b341; --past:#6b7280; } }
* { box-sizing: border-box; }
body { margin:0; font-family: system-ui, "Segoe UI", "Malgun Gothic", sans-serif;
  background:var(--bg); color:var(--fg); font-size:14px; }
header { padding:16px 20px; border-bottom:1px solid var(--line); }
h1 { margin:0; font-size:18px; } h1 span { color:var(--accent); }
.stats { color:var(--muted); font-size:12px; margin-top:4px; }
form.filters { display:flex; flex-wrap:wrap; gap:8px; align-items:center;
  padding:12px 20px; border-bottom:1px solid var(--line); }
form.filters select, form.filters input, form.filters button { font-size:13px; padding:6px 8px;
  border:1px solid var(--line); border-radius:6px; background:var(--bg); color:var(--fg); }
form.filters button { background:var(--accent); color:#fff; border:0; cursor:pointer; }
form.filters a.reset { color:var(--muted); font-size:12px; text-decoration:none; }
form.filters label.toggle { font-size:13px; color:var(--fg); display:inline-flex; align-items:center; gap:4px; }
.presets { display:flex; flex-wrap:wrap; gap:6px; align-items:center;
  padding:10px 20px; border-bottom:1px solid var(--line); font-size:12px; }
.presets .lead { color:var(--muted); }
.presets a { text-decoration:none; }
.presets a.chip:hover { background:var(--accent); color:#fff; }
.presets a.chip.active { background:var(--accent); color:#fff; }
.wrap { overflow-x:auto; }
table { border-collapse:collapse; width:100%; min-width:820px; }
th, td { text-align:left; padding:10px 12px; border-bottom:1px solid var(--line); vertical-align:top; }
th { font-size:12px; color:var(--muted); font-weight:600; white-space:nowrap; }
td.title a { color:var(--fg); text-decoration:none; font-weight:600; }
td.title a:hover { color:var(--accent); text-decoration:underline; }
.chip { display:inline-block; padding:2px 7px; border-radius:10px; background:var(--chip);
  color:var(--chip-fg); font-size:11px; margin:1px 2px 1px 0; white-space:nowrap; }
.dday { font-weight:700; white-space:nowrap; }
.dday.urgent { color:var(--urgent); } .dday.soon { color:var(--soon); }
.dday.past { color:var(--past); } .dday.normal { color:var(--muted); }
.muted { color:var(--muted); font-size:12px; }
.empty { padding:48px 20px; text-align:center; color:var(--muted); }
"""


def _dday(deadline: Optional[datetime], today: date) -> tuple[str, str]:
    if not deadline:
        return ("", "none")
    days = (deadline.date() - today).days
    if days < 0:
        return ("마감", "past")
    if days == 0:
        return ("D-DAY", "urgent")
    if days <= 7:
        return (f"D-{days}", "urgent")
    if days <= 30:
        return (f"D-{days}", "soon")
    return (f"D-{days}", "normal")


def _option(value: str, current: Optional[str], label: Optional[str] = None) -> str:
    selected = " selected" if (current or "") == value else ""
    text = label if label is not None else (value or "전체")
    return f'<option value="{html.escape(value)}"{selected}>{html.escape(text)}</option>'


def _select(name: str, options: List[str], current: Optional[str], all_label: str) -> str:
    opts = [_option("", current, all_label)]
    opts += [_option(o, current) for o in options]
    return f'<select name="{name}">{"".join(opts)}</select>'


def render_board(
    notices: List[ProjectNotice],
    facets: Dict[str, List[str]],
    filters: Dict[str, Optional[str]],
    stats: Dict[str, object],
) -> str:
    today = utc_now().date()
    total = stats.get("total", 0)
    relevant_total = stats.get("relevant", 0)
    last = stats.get("last_collected")
    last_txt = (
        last.strftime("%Y-%m-%d %H:%M UTC") if isinstance(last, datetime) else "수집 이력 없음"
    )

    # 필터 바
    cat_sel = _select("category", facets.get("categories", []), filters.get("category"), "전체 유형")
    src_sel = _select("source", facets.get("sources", []), filters.get("source"), "전체 출처")
    tag_sel = _select("tag", facets.get("tags", []), filters.get("tag"), "전체 분야")
    due = filters.get("due") or ""
    due_sel = (
        '<select name="due">'
        + _option("", due, "마감 전체")
        + _option("7", due, "마감 임박(7일)")
        + "</select>"
    )
    sort = filters.get("sort") or "deadline"
    sort_sel = (
        '<select name="sort">'
        + _option("deadline", sort, "마감 임박순")
        + _option("published", sort, "최신 게시순")
        + "</select>"
    )
    q = html.escape(filters.get("q") or "")
    relevant_on = bool(filters.get("relevant"))
    relevant_checkbox = (
        '<label class="toggle"><input type="checkbox" name="relevant" value="1"'
        + (" checked" if relevant_on else "")
        + "> 관심분야만</label>"
    )

    # 관심분야 프리셋 칩 (원클릭 필터)
    current_tag = filters.get("tag") or ""
    chips = ['<span class="lead">관심분야:</span>']
    for t in facets.get("tags", []):
        active = " active" if t == current_tag else ""
        chips.append(f'<a class="chip{active}" href="/?tag={html.escape(t)}">{html.escape(t)}</a>')
    presets_html = f'<div class="presets">{"".join(chips)}</div>' if len(chips) > 1 else ""

    # 결과 행
    rows = []
    for n in notices:
        label, cls = _dday(n.deadline, today)
        deadline_txt = n.deadline.date().isoformat() if n.deadline else "—"
        badge = f'<span class="dday {cls}">{html.escape(label)}</span> ' if label else ""
        tags = "".join(f'<span class="chip">{html.escape(t)}</span>' for t in n.tags)
        published = n.published_at.date().isoformat() if n.published_at else ""
        rows.append(
            "<tr>"
            f'<td class="dday-cell">{badge}<span class="muted">{html.escape(deadline_txt)}</span></td>'
            f'<td class="title"><a href="{html.escape(n.source_url)}" target="_blank" rel="noopener">'
            f"{html.escape(n.title)}</a>{(' ' + tags) if tags else ''}</td>"
            f"<td>{html.escape(n.agency or '—')}</td>"
            f'<td><span class="chip">{html.escape(n.source)}</span></td>'
            f'<td><span class="chip">{html.escape(n.category)}</span></td>'
            f'<td class="muted">{html.escape(published)}</td>'
            "</tr>"
        )

    body = (
        '<div class="wrap"><table><thead><tr>'
        "<th>마감(D-day)</th><th>공고 제목</th><th>기관</th><th>출처</th><th>유형</th><th>게시일</th>"
        "</tr></thead><tbody>" + "".join(rows) + "</tbody></table></div>"
        if rows
        else '<div class="empty">조건에 맞는 공고가 없습니다. 필터를 초기화해 보세요.</div>'
    )

    return f"""<!doctype html>
<html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>DeepScope 공고 허브</title><style>{_STYLE}</style></head>
<body>
<header>
  <h1><span>DeepScope</span> 공고 허브</h1>
  <div class="stats">전체 {total}건 · 관심분야 {relevant_total}건 · 표시 {len(notices)}건 · 마지막 수집 {html.escape(last_txt)}</div>
</header>
<form class="filters" method="get" action="/">
  {cat_sel}{src_sel}{tag_sel}{due_sel}{sort_sel}
  <input type="search" name="q" value="{q}" placeholder="제목·기관·요약 검색">
  {relevant_checkbox}
  <button type="submit">필터</button>
  <a class="reset" href="/">초기화</a>
</form>
{presets_html}
{body}
</body></html>"""
