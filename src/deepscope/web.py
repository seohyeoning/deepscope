from __future__ import annotations

import html
import re
from datetime import date, datetime
from typing import Any, Dict, List, Optional
from urllib.parse import quote_plus

from .models import ProjectNotice, today_kst, utc_now

#: 페이지당 표시 개수 선택지
PAGE_SIZES = (25, 50)
DEFAULT_PAGE_SIZE = 25

_STYLE = """
:root { color-scheme: light dark; --bg:#fff; --fg:#1a1a1a; --muted:#666; --line:#e3e3e6;
  --chip:#eef1f5; --chip-fg:#333; --accent:#1f6feb; --urgent:#d1242f; --soon:#bf8700; --past:#999; --hover:#f7f8fa; }
@media (prefers-color-scheme: dark) { :root { --bg:#0f1115; --fg:#e6e6e6; --muted:#9aa0a6;
  --line:#2a2f37; --chip:#1c2128; --chip-fg:#c9d1d9; --accent:#4c8dff; --urgent:#ff6b6b;
  --soon:#e3b341; --past:#6b7280; --hover:#151922; } }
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
a.insight { font-size:11px; color:var(--accent); text-decoration:none; white-space:nowrap;
  border:1px solid var(--line); border-radius:10px; padding:2px 7px; }
a.insight:hover { background:var(--accent); color:#fff; }
main { padding:16px 20px; max-width:960px; }
main h2 { font-size:15px; margin:24px 0 8px; }
main h2:first-child { margin-top:0; }
.panel { border:1px solid var(--line); border-radius:8px; padding:12px 14px; margin-bottom:8px; }
.panel .lead { color:var(--muted); font-size:12px; }
ol.sim { margin:0; padding-left:20px; }
ol.sim li { padding:3px 0; }
.score { color:var(--muted); font-size:11px; font-variant-numeric:tabular-nums; }
.back { font-size:12px; color:var(--accent); text-decoration:none; }
.warn { color:var(--soon); font-size:12px; }
table.mini { min-width:0; width:auto; }
table.mini th, table.mini td { padding:5px 12px 5px 0; border:0; font-size:12px;
  font-variant-numeric:tabular-nums; }
header .top { display:flex; justify-content:space-between; align-items:flex-start; gap:12px; }
header nav a { font-size:12px; color:var(--accent); text-decoration:none; margin-left:10px;
  border:1px solid var(--line); border-radius:6px; padding:5px 10px; white-space:nowrap; }
header nav a:hover, header nav a.on { background:var(--accent); color:#fff; }
.presets a.chip.active::after { content:" ×"; }
.pager { display:flex; flex-wrap:wrap; gap:6px; align-items:center; padding:14px 20px;
  border-top:1px solid var(--line); font-size:12px; }
.pager a, .pager span.cur { padding:4px 9px; border:1px solid var(--line); border-radius:6px;
  text-decoration:none; color:var(--fg); }
.pager span.cur { background:var(--accent); color:#fff; border-color:var(--accent); }
.pager .gap { border:0; color:var(--muted); }
.pager .size { margin-left:auto; color:var(--muted); }
.pager .size a { margin-left:4px; }
footer { border-top:1px solid var(--line); padding:18px 20px 28px; color:var(--muted);
  font-size:12px; line-height:1.65; }
footer h3 { font-size:12px; margin:0 0 4px; color:var(--fg); }
footer .cols { display:flex; flex-wrap:wrap; gap:24px; }
footer .cols > div { min-width:220px; flex:1; }
footer a { color:var(--accent); }
footer .copy { margin-top:16px; padding-top:12px; border-top:1px solid var(--line); }
.grid { display:flex; flex-wrap:wrap; gap:10px; padding:0 20px 12px; }
.card { border:1px solid var(--line); border-radius:8px; padding:12px 14px; min-width:250px; flex:1; }
.card h3 { margin:0 0 6px; font-size:13px; display:flex; align-items:center; gap:6px; }
.kpi { font-size:22px; font-weight:700; font-variant-numeric:tabular-nums; }
.dot { width:8px; height:8px; border-radius:50%; display:inline-block; flex:none; }
.dot.up { background:#2da44e; } .dot.down { background:var(--urgent); }
.dot.idle { background:var(--past); }
.spark { display:flex; gap:2px; margin-top:6px; }
.spark i { width:9px; height:14px; border-radius:2px; background:#2da44e; display:block; }
.spark i.bad { background:var(--urgent); }
.bar { height:6px; border-radius:3px; background:var(--chip); overflow:hidden; margin-top:4px; }
.bar > i { display:block; height:100%; background:var(--accent); }
.err { color:var(--urgent); font-size:11px; word-break:break-all; margin-top:6px; }
mark { background:#ffe58f; color:#1a1a1a; padding:0 1px; border-radius:2px; }
@media (prefers-color-scheme: dark) { mark { background:#7a5c00; color:#fff; } }
.sub { color:var(--muted); font-size:11.5px; margin-top:3px; line-height:1.45; }
.quick { display:flex; flex-wrap:wrap; gap:6px; align-items:center;
  padding:10px 20px; border-bottom:1px solid var(--line); font-size:12px; }
.quick a { text-decoration:none; padding:3px 9px; border:1px solid var(--line);
  border-radius:12px; color:var(--fg); }
.quick a:hover, .quick a.on { background:var(--accent); color:#fff; border-color:var(--accent); }
.quick .sep { color:var(--line); }
.quick a.csv { margin-left:auto; color:var(--accent); }
a.star { text-decoration:none; font-size:13px; color:var(--past); }
a.star.on { color:#e3b341; }
[title] { cursor:help; }
th[title] { text-decoration:underline dotted 1px; text-underline-offset:3px; }
.banner { margin:0 20px 12px; padding:10px 14px; border-radius:8px; font-size:12.5px;
  border:1px solid var(--soon); color:var(--soon); background:rgba(191,135,0,.07); }
.cf { display:inline; } .cfrow { margin-top:10px; }
.cf button { font-size:11.5px; padding:4px 11px; border:1px solid var(--accent);
  background:transparent; color:var(--accent); border-radius:12px; cursor:pointer; }
.cf button:hover { background:var(--accent); color:#fff; }
.quick .cf { margin-left:auto; }

/* ── 공고 카드 리스트 ─────────────────────────────────────────────
   표(min-width 820px)는 제목이 평균 44자·최대 83자인 한글 공고에 맞지 않아
   가로 스크롤을 강제했다. 좌측 D-day 레일 + 본문 2단 그리드로 바꿔
   긴급도를 먼저 읽히게 하고, 좁은 화면에서는 세로로 접는다. */
.list { padding:4px 20px 8px; }
.item { display:grid; grid-template-columns:74px 1fr; gap:14px; align-items:start;
  padding:13px 0; border-bottom:1px solid var(--line); }
.item:hover { background:var(--hover); }
.rail { text-align:center; padding-top:1px; }
.rail .d { font-size:17px; font-weight:800; line-height:1.15; letter-spacing:-.4px;
  font-variant-numeric:tabular-nums; }
.rail .on { font-size:11px; color:var(--muted); margin-top:2px; font-variant-numeric:tabular-nums; }
.d.u1 { color:var(--urgent); }          /* D-DAY ~ D-3  : 즉시 대응 */
.d.u2 { color:var(--soon); }            /* D-4 ~ D-7    : 이번 주 */
.d.u3 { color:var(--accent); }          /* D-8 ~ D-30   : 준비 기간 */
.d.u4 { color:var(--muted); font-weight:700; }
.d.past { color:var(--past); font-weight:700; }
.d.none { color:var(--past); font-size:13px; font-weight:600; }
.item.dim { opacity:.55; }
.hd { display:flex; align-items:flex-start; gap:7px; }
.title { font-size:14.5px; font-weight:650; line-height:1.42; color:var(--fg);
  text-decoration:none; flex:1;
  display:-webkit-box; -webkit-line-clamp:2; -webkit-box-orient:vertical; overflow:hidden; }
.title:hover { color:var(--accent); text-decoration:underline; }
.sub { color:var(--muted); font-size:12px; line-height:1.5; margin-top:3px;
  display:-webkit-box; -webkit-line-clamp:2; -webkit-box-orient:vertical; overflow:hidden; }
.meta { display:flex; flex-wrap:wrap; gap:5px; align-items:center; margin-top:6px; font-size:11px; }
.meta .org { color:var(--muted); }
.src { padding:2px 7px; border-radius:10px; font-size:10.5px; font-weight:650;
  border:1px solid transparent; white-space:nowrap; }
.src.s0 { background:rgba(31,111,235,.12); color:var(--accent); border-color:rgba(31,111,235,.3); }
.src.s1 { background:rgba(45,164,78,.12); color:#2da44e; border-color:rgba(45,164,78,.3); }
.src.s2 { background:rgba(191,135,0,.14); color:var(--soon); border-color:rgba(191,135,0,.3); }
.src.s3 { background:rgba(163,113,247,.14); color:#a371f7; border-color:rgba(163,113,247,.32); }
.grp { display:flex; align-items:center; gap:8px; margin:16px 0 2px; font-size:11.5px;
  font-weight:700; color:var(--muted); letter-spacing:.2px; }
.grp::after { content:""; flex:1; height:1px; background:var(--line); }
.grp:first-child { margin-top:4px; }
.grp .n { font-weight:600; color:var(--past); }
/* 필터 영역 컨테이너.
   주의: `.bar`는 대시보드의 진행률 막대(height:6px; overflow:hidden)가 이미 쓰고 있다.
   같은 이름을 쓰면 필터 영역이 6px로 잘려 통째로 사라진다(실제로 겪음). */
.toolbar { position:sticky; top:0; z-index:5; background:var(--bg);
  border-bottom:1px solid var(--line); }
form.filters input[type=search] { min-width:210px; flex:1; }
/* 필터마다 라벨을 붙여, 드롭다운만 늘어놓았을 때 무엇을 고르는지 모르는 문제를 없앤다. */
.fgrp { display:inline-flex; align-items:center; gap:5px; }
.fgrp label { font-size:11px; color:var(--muted); white-space:nowrap; }
.fgrp select { max-width:150px; }
form.filters a.reset b { color:var(--accent); }
@media (max-width: 680px) {
  .item { grid-template-columns:1fr; gap:5px; }
  .rail { display:flex; align-items:baseline; gap:7px; text-align:left; }
  .rail .on { margin-top:0; }
  .list { padding:4px 14px 8px; }
  form.filters, .quick, .presets { padding-left:14px; padding-right:14px; }
}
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


#: D-day 구간 → (레일 색상 클래스, 목록 구분 헤더). 실측 분포(1~3일 45건 /
#: 4~7일 26건 / 8~30일 126건)를 반영해 "당장 해야 할 것"이 먼저 눈에 띄게 나눈다.
def _urgency(deadline: Optional[datetime], today: date) -> tuple[str, str, str]:
    """(표시문구, 색상클래스, 구간라벨)."""
    if not deadline:
        return ("상시", "none", "마감일 없음 (상시·수시 모집)")
    days = (deadline.date() - today).days
    if days < 0:
        return ("마감", "past", "접수 마감")
    if days == 0:
        return ("D-DAY", "u1", "오늘 마감")
    if days <= 3:
        return (f"D-{days}", "u1", "3일 내 마감")
    if days <= 7:
        return (f"D-{days}", "u2", "이번 주 마감")
    if days <= 30:
        return (f"D-{days}", "u3", "이번 달 마감")
    return (f"D-{days}", "u4", "여유 있음 (30일 초과)")


def _source_class(source: str, order: List[str]) -> str:
    """출처별 색상 슬롯. 기업마당이 82%를 차지해 전부 회색이면 IRIS가 묻힌다."""
    try:
        return f"s{order.index(source) % 4}"
    except ValueError:
        return "s0"


def _option(value: str, current: Optional[str], label: Optional[str] = None) -> str:
    selected = " selected" if (current or "") == value else ""
    text = label if label is not None else (value or "전체")
    return f'<option value="{html.escape(value)}"{selected}>{html.escape(text)}</option>'


def _select(name: str, options: List[str], current: Optional[str], all_label: str) -> str:
    opts = [_option("", current, all_label)]
    opts += [_option(o, current) for o in options]
    return f'<select name="{name}">{"".join(opts)}</select>'


# 프로젝트 정보 (푸터·대시보드 공통)
REPO_URL = "https://github.com/seohyeoning/deepscope"
FEEDBACK_EMAIL = "sh_park@deepnoid.com"
FEEDBACK_OWNER = "Seohyeon Park"
COPYRIGHT = "Deepnoid R&D Team"

#: 출처별 수집 방식 안내(푸터). 코드의 어댑터 구성과 일치시켜 유지한다.
SOURCE_GUIDE = [
    ("IRIS", "범부처통합연구지원시스템", "공식 목록 API", "접수중·접수예정 R&D 공고"),
    ("기업마당", "중소벤처기업부 bizinfo", "공공데이터포털 API", "비R&D 지원사업"),
    ("한국보건산업진흥원", "KHIDI", "웹 목록 수집", "보건·의료 사업공고"),
    ("나라장터", "조달청 g2b", "공공데이터포털 API", "용역·구축 입찰(활용신청 대기)"),
]


def _highlight(text_value: str, needle: Optional[str]) -> str:
    """검색어를 <mark>로 감싼다. **이스케이프 후** 치환해 XSS를 막는다."""
    escaped = html.escape(text_value)
    term = (needle or "").strip()
    if not term:
        return escaped
    pattern = re.compile(re.escape(html.escape(term)), re.IGNORECASE)
    return pattern.sub(lambda m: f"<mark>{m.group(0)}</mark>", escaped)


def _tag_list(filters: Dict[str, object]) -> List[str]:
    """필터의 tag 값(단일/복수)을 리스트로 정규화한다."""
    raw = filters.get("tag")
    if not raw:
        return []
    if isinstance(raw, str):
        return [t.strip() for t in raw.split(",") if t.strip()]
    return [str(t).strip() for t in raw if str(t).strip()]


def _query_string(filters: Dict[str, object], **overrides: object) -> str:
    """현재 필터를 유지한 채 일부만 바꾼 쿼리스트링을 만든다.

    태그는 여러 개가 될 수 있어 `tag=A&tag=B`로 반복 출력한다.
    """
    merged: Dict[str, object] = dict(filters)
    merged.update(overrides)
    pairs: List[str] = []
    for key, value in merged.items():
        if value in (None, "", [], False):
            continue
        if key == "tag":
            for tag in (value if isinstance(value, (list, tuple)) else [value]):
                if str(tag).strip():
                    pairs.append(f"tag={quote_plus(str(tag))}")
            continue
        pairs.append(f"{key}={quote_plus(str(value))}")
    return ("?" + "&".join(pairs)) if pairs else ""


def _pager(filters: Dict[str, object], page: int, pages: int, per_page: int, total: int) -> str:
    """페이지 이동 + 페이지당 개수 선택."""
    if total == 0:
        return ""

    def link(target: int, label: Optional[str] = None) -> str:
        text = html.escape(label or str(target))
        if target == page:
            return f'<span class="cur">{text}</span>'
        return f'<a href="/{_query_string(filters, page=target, per=per_page)}">{text}</a>'

    items: List[str] = []
    if pages > 1:
        if page > 1:
            items.append(link(page - 1, "‹ 이전"))
        # 현재 페이지 주변만 노출하고 나머지는 생략(페이지가 많아도 줄바꿈되지 않게)
        window = {1, pages, page, page - 1, page + 1, page - 2, page + 2}
        shown = sorted(p for p in window if 1 <= p <= pages)
        prev = 0
        for p in shown:
            if prev and p - prev > 1:
                items.append('<span class="gap">…</span>')
            items.append(link(p))
            prev = p
        if page < pages:
            items.append(link(page + 1, "다음 ›"))

    start = (page - 1) * per_page + 1
    end = min(page * per_page, total)
    sizes = " ".join(
        f'<span class="cur">{n}</span>' if n == per_page
        else f'<a href="/{_query_string(filters, page=1, per=n)}">{n}</a>'
        for n in PAGE_SIZES
    )
    return (
        f'<div class="pager">{"".join(items)}'
        f'<span class="size">{start:,}–{end:,} / {total:,}건 · 페이지당 {sizes}</span></div>'
    )


def _footer(refresh_hours: int) -> str:
    """화면 하단 안내: 유사과제 기준·출처·수집 주기·저작권·피드백."""
    esc = html.escape
    rows = "".join(
        f"<li><b>{esc(name)}</b>"
        + (f" <span class=\"muted\">({esc(full)})</span>" if full else "")
        + f" — {esc(method)} · {esc(scope)}</li>"
        for name, full, method, scope in SOURCE_GUIDE
    )
    return f"""<footer>
<div class="cols">
  <div>
    <h3>[유사과제] 는 어떤 기준인가요?</h3>
    공고 제목에서 연도·"공고"·"신규과제" 같은 정형 문구를 걷어낸 <b>핵심어</b>로
    NTIS 국가R&amp;D 과제를 <b>검색 랭킹순</b>으로 조회한 뒤, 가장 잘 맞는 과제의
    <b>유사 과제·논문·특허</b>와 그 <b>수행기관의 R&amp;D 실적</b>을 보여줍니다.
    키워드 기반 자동 매칭이라 <b>정확하지 않을 수 있어</b> 다른 후보 과제도 함께 제시합니다.
    출처: NTIS 국가과학기술지식정보서비스 OpenAPI.
  </div>
  <div>
    <h3>수집 출처</h3>
    <ul style="margin:4px 0 0; padding-left:18px">{rows}</ul>
  </div>
  <div>
    <h3>수집 주기</h3>
    스케줄러 가동 시 <b>{refresh_hours}시간</b>마다 전체 소스를 자동 수집하며,
    기동 직후 1회 즉시 수집합니다. 소스별 실제 수집 시각과 성공 여부는
    <a href="/status">헬스체크 대시보드</a>에서 확인할 수 있습니다.
    <div style="margin-top:6px">마감일이 <b>—</b> 로 표시되는 공고는 상시·예산소진시
    모집이거나, 원본이 마감일을 제공하지 않는 경우입니다.</div>
  </div>
</div>
<div class="copy">
  © {esc(COPYRIGHT)} · 개선 의견과 버그 제보는
  <a href="mailto:{esc(FEEDBACK_EMAIL)}">{esc(FEEDBACK_OWNER)} ({esc(FEEDBACK_EMAIL)})</a> 으로
  보내주시면 반영해 업데이트하겠습니다. ·
  <a href="{esc(REPO_URL)}" target="_blank" rel="noopener">{esc(REPO_URL)}</a>
</div>
</footer>"""


def _header(active: str, stats_line: str) -> str:
    def nav(href: str, label: str, key: str) -> str:
        on = " class=\"on\"" if key == active else ""
        return f'<a href="{href}"{on}>{label}</a>'

    return f"""<header><div class="top">
  <div>
    <h1><span>DeepScope</span> 공고 허브</h1>
    <div class="stats">{stats_line}</div>
  </div>
  <nav>{nav("/", "공고 목록", "board")}{nav("/status", "헬스체크 대시보드", "status")}</nav>
</div></header>"""


def render_board(
    notices: List[ProjectNotice],
    facets: Dict[str, List[str]],
    filters: Dict[str, Any],
    stats: Dict[str, object],
    *,
    page: int = 1,
    per_page: int = DEFAULT_PAGE_SIZE,
    refresh_hours: int = 6,
    bookmarks: Optional[set] = None,
) -> str:
    """공고 목록 화면. `notices`는 필터링된 **전체** 목록이며 여기서 페이지를 자른다."""
    # D-day는 한국 날짜 기준(UTC로 계산하면 KST 00~09시에 하루 밀린다).
    today = today_kst()
    total = stats.get("total", 0)
    relevant_total = stats.get("relevant", 0)
    last = stats.get("last_collected")
    last_txt = (
        last.strftime("%Y-%m-%d %H:%M UTC") if isinstance(last, datetime) else "수집 이력 없음"
    )

    # 필터 바
    cat_sel = _select("category", facets.get("categories", []), filters.get("category"), "전체 유형")
    src_sel = _select("source", facets.get("sources", []), filters.get("source"), "전체 출처")
    min_sel = _select("ministry", facets.get("ministries", []), filters.get("ministry"), "전체 부처")
    due = filters.get("due") or ""
    due_sel = (
        '<select name="due" title="접수 마감까지 남은 기간">'
        + _option("", due, "전체")
        + _option("3", due, "3일 이내")
        + _option("7", due, "7일 이내")
        + _option("14", due, "14일 이내")
        + _option("30", due, "30일 이내")
        + "</select>"
    )
    new = filters.get("new") or ""
    new_sel = (
        '<select name="new" title="공고 게시일 기준 (한국 날짜)">'
        + _option("", new, "전체")
        + _option("1", new, "어제 이후")
        + _option("3", new, "3일 이내")
        + _option("7", new, "7일 이내")
        + _option("30", new, "30일 이내")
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

    # 관심분야 칩 — 다중 선택. 클릭하면 해당 태그가 토글되고 나머지 필터는 유지된다.
    selected = _tag_list(filters)
    lowered = {t.lower() for t in selected}
    chips = ['<span class="lead">관심분야<span class="muted">(복수 선택)</span>:</span>']
    for t in facets.get("tags", []):
        on = t.lower() in lowered
        rest = [s for s in selected if s.lower() != t.lower()]
        target = rest if on else selected + [t]
        href = "/" + _query_string(filters, tag=target, page=1, per=per_page)
        chips.append(
            f'<a class="chip{" active" if on else ""}" href="{html.escape(href)}">'
            f"{html.escape(t)}</a>"
        )
    if selected:
        clear = "/" + _query_string(filters, tag=None, page=1, per=per_page)
        chips.append(f'<a class="chip" href="{html.escape(clear)}">분야 초기화</a>')
    presets_html = f'<div class="presets">{"".join(chips)}</div>' if len(chips) > 1 else ""

    # 선택된 태그는 폼 제출 시에도 유지돼야 하므로 hidden으로 실어 보낸다.
    tag_hidden = "".join(
        f'<input type="hidden" name="tag" value="{html.escape(t)}">' for t in selected
    )
    per_hidden = f'<input type="hidden" name="per" value="{per_page}">'

    # 페이지 계산 (필터 결과 전체 기준)
    total_filtered = len(notices)
    pages = max(1, -(-total_filtered // per_page))
    page = min(max(1, page), pages)
    page_items = notices[(page - 1) * per_page : page * per_page]

    # 결과 목록 — 카드형. 좌측 레일에 D-day, 본문에 제목/세부/메타.
    keyword = filters.get("q") or ""
    marked = bookmarks or set()
    src_order = facets.get("sources", [])
    grouped = (filters.get("sort") or "deadline") == "deadline"
    items: List[str] = []
    current_group = None

    for n in page_items:
        label, urgency, group = _urgency(n.deadline, today)
        # 마감순 정렬일 때만 구간 헤더를 넣는다(다른 정렬에선 순서가 섞여 무의미).
        if grouped and group != current_group:
            count = sum(1 for m in page_items if _urgency(m.deadline, today)[2] == group)
            items.append(
                f'<div class="grp">{html.escape(group)}'
                f'<span class="n">{count}건</span></div>'
            )
            current_group = group

        on = n.dedup_key in marked
        star = (
            f'<a class="star{" on" if on else ""}" href="/bookmark/{html.escape(n.dedup_key)}'
            f'{_query_string(filters, page=page, per=per_page)}" '
            f'title="{"관심 공고에서 빼기" if on else "관심 공고로 저장"}">{"★" if on else "☆"}</a>'
        )
        when = n.deadline.strftime("%m.%d") if n.deadline else "—"
        rail_tip = (
            "원본에 마감일이 없습니다 (상시·예산소진시 모집이거나 소스가 제공하지 않음)"
            if not n.deadline else f"접수 마감 {n.deadline.date().isoformat()}"
        )
        tags = "".join(f'<span class="chip">{html.escape(t)}</span>' for t in n.tags)
        # 요약은 소스마다 성격이 다르다(IRIS 76자 구조화 메타 vs 기업마당 268자 본문
        # 발췌). CSS로 2줄 클램프해 어떤 길이가 와도 레이아웃이 흔들리지 않게 한다.
        sub = f'<div class="sub">{_highlight(n.summary, keyword)}</div>' if n.summary else ""
        items.append(
            f'<div class="item{" dim" if urgency == "past" else ""}">'
            f'<div class="rail" title="{html.escape(rail_tip)}">'
            f'<div class="d {urgency}">{html.escape(label)}</div>'
            f'<div class="on">{html.escape(when)}</div></div>'
            f'<div><div class="hd">{star}'
            f'<a class="title" href="{html.escape(n.source_url)}" target="_blank" rel="noopener">'
            f"{_highlight(n.title, keyword)}</a></div>{sub}"
            f'<div class="meta">{tags}'
            f'<span class="src {_source_class(n.source, src_order)}">{html.escape(n.source)}</span>'
            f'<span class="chip">{html.escape(n.category)}</span>'
            f'<span class="org">{_highlight(n.agency or "—", keyword)}</span>'
            f'<a class="insight" href="/insights/{html.escape(n.dedup_key)}" '
            f'title="이 공고의 키워드로 NTIS 국가R&amp;D 유사 과제·논문·특허를 찾습니다. '
            f'첫 조회는 수 초 걸립니다.">유사과제 →</a>'
            "</div></div></div>"
        )

    body = (
        f'<div class="list">{"".join(items)}</div>'
        if items
        else '<div class="empty">조건에 맞는 공고가 없습니다.<br>'
             '<span class="muted">필터를 줄이거나 상단 “초기화”를 눌러 보세요.</span></div>'
    )

    # 원클릭 바로가기 — 실무에서 가장 자주 쓰는 조합을 한 번에.
    def quick(label: str, tip: str, **over: object) -> str:
        href = "/" + _query_string(filters, page=1, per=per_page, **over)
        on = all(str(filters.get(k) or "") == str(v or "") for k, v in over.items())
        return (f'<a class="{"on" if on else ""}" href="{html.escape(href)}" '
                f'title="{html.escape(tip)}">{html.escape(label)}</a>')

    quick_bar = (
        '<div class="quick">'
        + quick("R&D만", "연구개발과제 공고만 봅니다(전시회·수출지원 등 제외)", category="R&D")
        + quick("non-R&D만", "사업화·수출·인력양성 등 비연구개발 지원사업", category="non-R&D")
        + '<span class="sep">|</span>'
        + quick("어제 이후 신규", "공고 게시일이 어제 이후(한국 날짜 기준)", new="1")
        + quick("최근 7일 신규", "공고 게시일이 최근 7일 이내(한국 날짜 기준)", new="7")
        + '<span class="sep">|</span>'
        + quick("마감 3일 내", "3일 안에 접수가 끝나는 공고", due="3")
        + '<span class="sep">|</span>'
        + quick("마감 임박(7일)", "7일 안에 접수가 끝나는 공고", due="7")
        + quick("★ 관심 공고", "북마크한 공고만 모아 봅니다", marked="1")
        + f'<a class="csv" href="/export.csv{_query_string(filters)}" '
          f'title="현재 필터 결과를 엑셀에서 열 수 있는 CSV로 내려받습니다">⬇ CSV 내보내기</a>'
        + "</div>"
    )

    # 필터는 전부 한 줄에 노출한다. 접어 두면 "왜 결과가 적지?"를 알 수 없고
    # 매일 쓰는 도구에서는 발견성이 압축보다 중요하다.
    # 대신 몇 개가 걸려 있는지를 '초기화' 옆에 숫자로 알려 준다.
    active_count = sum(
        1 for key in ("category", "source", "ministry", "due", "new", "relevant", "marked", "q")
        if filters.get(key)
    ) + len(selected)
    active_badge = f" <b>{active_count}</b>" if active_count else ""
    reset_attr = ' title="걸려 있는 필터를 모두 해제합니다"' if active_count else ""

    stats_line = (
        f"전체 {total}건 · 관심분야 {relevant_total}건 · 조건 일치 {total_filtered}건 "
        f"· 마지막 수집 {html.escape(last_txt)}"
    )
    return f"""<!doctype html>
<html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>DeepScope 공고 허브</title><style>{_STYLE}</style></head>
<body>
{_header("board", stats_line)}
<div class="toolbar">
<form class="filters" method="get" action="/">
  <input type="search" name="q" value="{q}" placeholder="제목·기관·세부과제 검색">
  <span class="fgrp"><label>유형</label>{cat_sel}</span>
  <span class="fgrp"><label>부처</label>{min_sel}</span>
  <span class="fgrp"><label>출처</label>{src_sel}</span>
  <span class="fgrp"><label>마감</label>{due_sel}</span>
  <span class="fgrp"><label>신규</label>{new_sel}</span>
  <span class="fgrp"><label>정렬</label>{sort_sel}</span>
  {relevant_checkbox}
  <button type="submit">적용</button>
  <a class="reset" href="/"{reset_attr}>초기화{active_badge}</a>
  {tag_hidden}{per_hidden}
</form>
{quick_bar}
{presets_html}
</div>
{body}
{_pager(filters, page, pages, per_page, total_filtered)}
{_footer(refresh_hours)}
</body></html>"""


_COLLECTION_LABEL = {
    "project": "유사 과제",
    "paper": "관련 논문",
    "patent": "관련 특허",
    "researchreport": "관련 연구보고서",
}


def render_insights(notice: ProjectNotice, insights) -> str:
    """공고 1건의 NTIS 분석 페이지.

    NTIS 대외용 노출 제한을 지키기 위해, 여기서 찍는 값은 `insights` 조립 단계에서
    이미 `exposure`를 통과한 것만 사용한다(연구비·사업자등록번호 등은 넣지 않는다).
    """
    esc = html.escape
    parts: List[str] = []

    deadline_txt = notice.deadline.date().isoformat() if notice.deadline else "—"
    parts.append(
        '<div class="panel">'
        f'<div class="lead">{esc(notice.source)} · {esc(notice.agency or "—")} · 마감 {esc(deadline_txt)}</div>'
        f'<h2><a href="{esc(notice.source_url)}" target="_blank" rel="noopener">{esc(notice.title)}</a></h2>'
        f'<div class="lead">검색어: {esc(" ".join(insights.search_terms)) or "—"}</div>'
        "</div>"
    )

    # 신뢰도가 낮으면 결과보다 먼저 경고를 띄운다. 무관한 과제를 확신에 차서
    # 보여주는 것이 가장 나쁜 실패 방식이라, 숨기지 않되 판단 근거를 준다.
    if getattr(insights, "is_low_confidence", False) and insights.caveat:
        parts.append(f'<div class="banner">⚠ 매칭 신뢰도 낮음 — {esc(insights.caveat)}</div>')

    if insights.matched:
        m = insights.matched
        meta = " · ".join(filter(None, [
            str(m.year) if m.year else None, m.ministry, m.manage_agency, m.business_name,
        ]))
        heading = "참고 과제 (신뢰도 낮음)" if insights.is_low_confidence else "대표 매칭 과제"
        parts.append(
            f"<h2>{esc(heading)}</h2>"
            '<div class="panel">'
            f'<a href="{esc(m.detail_url)}" target="_blank" rel="noopener">{esc(m.title)}</a>'
            f'<div class="lead">{esc(meta)}</div>'
            f'<div class="lead">수행기관 {esc(m.research_agency or "—")} · '
            f"검색 결과 총 {insights.total_hits:,}건</div>"
            '<div class="lead">※ 공고 제목의 키워드로 찾은 결과입니다. '
            "아래 후보와 견줘 직접 확인하세요.</div>"
            "</div>"
        )

    others = insights.other_candidates
    if others:
        lis = "".join(
            f'<li><a href="{esc(c.detail_url)}" target="_blank" rel="noopener">{esc(c.title)}</a>'
            f' <span class="score">{esc(str(c.year or "—"))} · '
            f'{esc(c.research_agency or "—")}</span></li>'
            for c in others
        )
        parts.append(f'<h2>다른 후보 과제</h2><div class="panel"><ol class="sim">{lis}</ol></div>')

    for collection, items in insights.related.items():
        label = _COLLECTION_LABEL.get(collection, collection)
        lis = "".join(
            f'<li>{esc(i.title)} <span class="score">유사도 {i.similarity:.3f}</span></li>'
            for i in items
        )
        parts.append(f"<h2>{esc(label)}</h2><div class=\"panel\"><ol class=\"sim\">{lis}</ol></div>")

    agency = insights.agency
    if agency and agency.get("yearly"):
        recent = agency["yearly"][-5:]
        head = "".join(f"<th>{y['year']}</th>" for y in recent)
        rows = ""
        for key, label in (("project_count", "과제"), ("paper_count", "논문"),
                           ("patent_count", "특허"), ("report_count", "보고서")):
            cells = "".join(f"<td>{y[key]:,}</td>" for y in recent)
            rows += f"<tr><th>{label}</th>{cells}</tr>"
        keywords = "".join(f'<span class="chip">{esc(k)}</span>' for k in agency["kor_keywords"])
        link = agency.get("org_page_url")
        more = (
            f' · <a href="{esc(link)}" target="_blank" rel="noopener">NTIS 기관 상세</a>'
            if link else ""
        )
        parts.append(
            f'<h2>수행기관 R&amp;D 현황 — {esc(agency["org_name"])}</h2>'
            '<div class="panel">'
            f'<table class="mini"><tr><th></th>{head}</tr>{rows}</table>'
            f'<div class="lead" style="margin-top:8px">주요 키워드 {keywords}{more}</div>'
            '<div class="lead">※ NTIS 이용조건에 따라 연구비 정보는 표시하지 않습니다.</div>'
            "</div>"
        )

    if not insights.has_any:
        parts.append('<div class="empty">이 공고와 매칭되는 국가R&amp;D 과제를 찾지 못했습니다.</div>')

    if insights.errors:
        errs = "<br>".join(esc(e) for e in insights.errors)
        parts.append(f'<div class="panel warn">{errs}</div>')

    return f"""<!doctype html>
<html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>유사과제 — {esc(notice.title)}</title><style>{_STYLE}</style></head>
<body>
<header>
  <h1><span>DeepScope</span> 유사과제 분석</h1>
  <div class="stats"><a class="back" href="/">← 공고 목록</a> · 출처 NTIS 국가R&amp;D</div>
</header>
<main>{"".join(parts)}</main>
</body></html>"""


def _ago(iso: Optional[str], now: datetime) -> str:
    """ISO 문자열 → "3시간 전" 같은 상대 표기. 파싱 불가면 원문."""
    if not iso:
        return "기록 없음"
    try:
        then = datetime.fromisoformat(iso)
    except (TypeError, ValueError):
        return str(iso)
    seconds = int((now - then).total_seconds())
    if seconds < 0:
        return "방금"
    for limit, div, unit in ((60, 1, "초"), (3600, 60, "분"), (86400, 3600, "시간")):
        if seconds < limit:
            return f"{seconds // div}{unit} 전"
    return f"{seconds // 86400}일 전"


def render_status(
    stats: Dict[str, object],
    source_status: List[Dict[str, Any]],
    coverage: List[Dict[str, Any]],
    *,
    refresh_hours: int = 6,
    scheduler_enabled: bool = False,
    storage_path: str = "",
    adapters: Optional[List[str]] = None,
    last_result: Optional[tuple] = None,
) -> str:
    """헬스체크 대시보드.

    수집이 **언제 마지막으로 돌았고, 어느 소스가 실패 중이며, 소스별 데이터 품질이
    어떤지**를 한 화면에서 본다. 차트 라이브러리 없이 CSS 막대/점으로 그린다.
    """
    esc = html.escape
    now = utc_now()
    by_source = {s["source"]: s for s in source_status}
    cov_by_source = {c["source"]: c for c in coverage}
    registered = list(adapters or [])
    all_sources = sorted(set(by_source) | set(cov_by_source) | set(registered))

    def collect_btn(source: Optional[str]) -> str:
        """수동 수집 버튼. POST 후 리다이렉트라 새로고침으로 중복 실행되지 않는다."""
        if source is not None and source not in registered:
            return '<span class="muted" title="인증키가 없어 어댑터가 등록되지 않았습니다">수집 불가</span>'
        label = "지금 수집" if source else "전체 수집"
        tip = ("이 기관만 즉시 수집합니다. 완료까지 수십 초 걸릴 수 있습니다."
               if source else "등록된 모든 소스를 즉시 수집합니다.")
        action = f"/collect?source={quote_plus(source)}" if source else "/collect"
        return (f'<form method="post" action="{action}" class="cf">'
                f'<button title="{esc(tip)}">{label}</button></form>')


    total = stats.get("total", 0)
    failing = [s for s in source_status if not s["ok"]]
    last_any = max((s["last_run"] for s in source_status), default=None)

    # --- 상단 요약 KPI ---
    sched_txt = f"{refresh_hours}시간 주기" if scheduler_enabled else "꺼짐(수동 수집)"
    sched_dot = "up" if scheduler_enabled else "idle"
    health_dot = "down" if failing else ("up" if source_status else "idle")
    health_txt = (
        f"{len(failing)}개 소스 실패" if failing
        else ("정상" if source_status else "수집 이력 없음")
    )
    kpis = "".join([
        f'<div class="card"><h3><span class="dot {health_dot}"></span>수집 상태</h3>'
        f'<div class="kpi">{esc(health_txt)}</div>'
        f'<div class="muted">소스 {len(all_sources)}개 등록</div></div>',
        f'<div class="card"><h3>보유 공고</h3><div class="kpi">{total:,}</div>'
        f'<div class="muted">관심분야 {stats.get("relevant", 0):,}건</div></div>',
        f'<div class="card"><h3>마지막 수집</h3>'
        f'<div class="kpi">{esc(_ago(last_any, now))}</div>'
        f'<div class="muted">{esc(last_any or "—")}</div></div>',
        f'<div class="card"><h3><span class="dot {sched_dot}"></span>스케줄러</h3>'
        f'<div class="kpi">{esc(sched_txt)}</div>'
        f'<div class="muted">DEEPSCOPE_ENABLE_SCHEDULER</div></div>',
    ])

    # --- 소스별 카드 ---
    cards = []
    for name in all_sources:
        st = by_source.get(name)
        cov = cov_by_source.get(name, {})
        if st is None:
            # 이력은 없는데 데이터는 있는 소스(이력 도입 전에 수집된 경우)
            cards.append(
                f'<div class="card"><h3><span class="dot idle"></span>{esc(name)}</h3>'
                f'<div class="muted">수집 이력 없음 · 보유 {cov.get("total", 0):,}건</div>'
                f'<div class="cfrow">{collect_btn(name)}</div></div>'
            )
            continue
        dot = "up" if st["ok"] else "down"
        spark = "".join(
            f'<i class="{"" if ok else "bad"}"></i>' for ok in st["history"]
        )
        rate = cov.get("deadline_rate", 0)
        detail = (
            f'수집 {st["fetched"]:,}건 · 신규 {st["new_count"]:,} · 갱신 {st["updated"]:,}'
            if st["ok"] else "이번 회차 실패"
        )
        streak = (
            f' <span class="err">연속 실패 {st["fail_streak"]}회</span>'
            if st["fail_streak"] > 1 else ""
        )
        err = f'<div class="err">{esc(st["error"])}</div>' if st.get("error") else ""
        cards.append(
            f'<div class="card"><h3><span class="dot {dot}"></span>{esc(name)}</h3>'
            f'<div class="muted">{esc(detail)}{streak}</div>'
            f'<div class="muted">최근 {esc(_ago(st["last_run"], now))} · '
            f'최근 {len(st["history"])}회 성공률 {st["success_rate"]}%</div>'
            f'<div class="spark">{spark}</div>'
            f'<div class="muted" style="margin-top:8px">보유 {cov.get("total", 0):,}건 · '
            f'마감일 확보 {rate}%</div><div class="bar"><i style="width:{rate}%"></i></div>'
            f'{err}<div class="cfrow">{collect_btn(name)}</div></div>'
        )

    # --- 소스별 상세 표 ---
    trs = ""
    for name in all_sources:
        st = by_source.get(name, {})
        cov = cov_by_source.get(name, {})
        ok = st.get("ok")
        badge = (
            '<span class="dday urgent">실패</span>' if ok is False
            else ('<span class="dday normal">성공</span>' if ok else '<span class="muted">—</span>')
        )
        trs += (
            f"<tr><td>{esc(name)}</td><td>{badge}</td>"
            f'<td class="muted">{esc(_ago(st.get("last_run"), now))}</td>'
            f'<td>{st.get("fetched", 0):,}</td><td>{st.get("new_count", 0):,}</td>'
            f'<td>{cov.get("total", 0):,}</td>'
            f'<td>{cov.get("deadline_rate", 0)}%</td>'
            f'<td>{cov.get("tagged", 0):,}</td></tr>'
        )
    table = (
        '<div class="wrap"><table><thead><tr>'
        "<th>출처</th><th>최근 결과</th><th>마지막 수집</th><th>수집</th><th>신규</th>"
        "<th>보유</th><th>마감일 확보율</th><th>관심분야</th>"
        "</tr></thead><tbody>" + trs + "</tbody></table></div>"
        if trs else '<div class="empty">아직 수집 이력이 없습니다. 수집을 한 번 실행해 보세요.</div>'
    )

    if source_status:
        hint = (
            '<div class="panel" style="margin:0 20px 12px"><div class="lead">'
            "마감일 확보율이 낮은 소스는 원본이 마감일을 구조화해 제공하지 않아, "
            "제목에서 추출할 수 있을 때만 채워지는 경우입니다."
            "</div></div>"
        )
    else:
        # 보유 공고는 있는데 이력만 없는 상태(이력 기록 도입 전 수집분)도 여기에 해당한다.
        hint = (
            '<div class="panel warn" style="margin:0 20px 12px">'
            "아직 <b>수집 이력이 없습니다</b>. "
            "<code>python -m src.deepscope.runner</code> 를 실행하거나 "
            "<code>DEEPSCOPE_ENABLE_SCHEDULER=1</code> 로 스케줄러를 켜면 "
            "이 화면에 소스별 성공/실패와 수집 시각이 쌓입니다."
            "</div>"
        )

    banner = ""
    if last_result:
        who, detail = last_result
        banner = (f'<div class="banner" style="border-color:var(--accent);color:var(--accent);'
                  f'background:rgba(31,111,235,.07)">✔ <b>{esc(who)}</b> 수동 수집 완료 — '
                  f'{esc(detail or "")}</div>')

    return f"""<!doctype html>
<html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>헬스체크 대시보드 — DeepScope</title><style>{_STYLE}</style></head>
<body>
{_header("status", f"저장소 {esc(storage_path or '—')}")}
<div class="quick"><span class="muted">수집을 즉시 실행합니다 · 완료까지 수십 초</span>{collect_btn(None)}</div>
{banner}
<div class="grid">{kpis}</div>
<div class="grid">{"".join(cards)}</div>
{hint}
{table}
{_footer(refresh_hours)}
</body></html>"""
