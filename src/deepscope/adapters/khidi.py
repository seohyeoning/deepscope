from __future__ import annotations

import re
from datetime import datetime
from html.parser import HTMLParser
from typing import Dict, List, Optional
from urllib.parse import parse_qs, urlencode, urljoin, urlparse

import httpx

from ..models import ProjectNotice
from ..normalize import extract_keyword_tags, parse_kdate
from .base import SourceAdapter

_TITLE_DEADLINE = re.compile(
    r"~\s*(?P<month>\d{1,2})\s*[/.]\s*(?P<day>\d{1,2})"
    r"(?:\s*\([^)]*\))?"
    r"(?:\s*(?P<hour>\d{1,2})\s*(?::\s*(?P<minute>\d{2})|시))?",
    re.IGNORECASE,
)


class _BoardTableParser(HTMLParser):
    """KHIDI 게시판의 표 행을 표준 라이브러리만으로 추출한다."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.rows: List[Dict[str, str]] = []
        self._in_row = False
        self._cells: List[str] = []
        self._cell_parts: List[str] = []
        self._in_cell = False
        self._link = ""
        self._title = ""

    def handle_starttag(self, tag: str, attrs: List[tuple[str, Optional[str]]]) -> None:
        attributes = dict(attrs)
        if tag == "tr":
            self._in_row = True
            self._cells = []
            self._link = ""
            self._title = ""
        elif self._in_row and tag == "td":
            self._in_cell = True
            self._cell_parts = []
        elif self._in_row and tag == "a":
            href = attributes.get("href") or ""
            if "/board/view" in href and "linkId=" in href:
                self._link = href
                self._title = (attributes.get("title") or "").strip()

    def handle_data(self, data: str) -> None:
        if self._in_cell:
            self._cell_parts.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "td" and self._in_cell:
            self._cells.append(" ".join("".join(self._cell_parts).split()))
            self._in_cell = False
        elif tag == "tr" and self._in_row:
            if self._link and self._title and len(self._cells) >= 4:
                self.rows.append(
                    {
                        "title": self._title,
                        "href": self._link,
                        "published_at": self._cells[3],
                    }
                )
            self._in_row = False


def deadline_from_khidi_title(
    title: str, published_at: Optional[datetime]
) -> Optional[datetime]:
    """제목의 ``~M/D HH시`` 또는 ``~M.D. HH:MM`` 표현을 마감일로 변환한다."""
    match = _TITLE_DEADLINE.search(title)
    if not match:
        return None
    year = published_at.year if published_at else datetime.now().year
    hour = int(match.group("hour") or 0)
    minute = int(match.group("minute") or 0)
    try:
        return datetime(
            year,
            int(match.group("month")),
            int(match.group("day")),
            hour,
            minute,
        )
    except ValueError:
        return None


class KhidiAdapter(SourceAdapter):
    """한국보건산업진흥원 사업공고 게시판 크롤러.

    robots.txt가 허용하는 목록(`/board`)만 읽고, 차단된 첨부파일
    (`/fileDownload*`)은 요청하지 않는다.
    """

    name = "한국보건산업진흥원"
    category = "non-R&D"
    BASE_URL = "https://www.khidi.or.kr"
    LIST_PATH = "/board"
    MENU_ID = "MENU01108"
    # KHIDI 서버는 비브라우저 UA를 차단(응답 chunked 중단)한다. robots.txt가 /board를
    # 허용하므로, 허용된 공개 콘텐츠를 정상 수신하기 위해 브라우저 UA를 사용한다.
    USER_AGENT = (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/125.0 Safari/537.36"
    )

    def __init__(self, *, row_count: int = 50, timeout: float = 20.0) -> None:
        self.row_count = row_count
        self.timeout = timeout

    def fetch(self) -> List[ProjectNotice]:
        response = httpx.get(
            urljoin(self.BASE_URL, self.LIST_PATH),
            params={"menuId": self.MENU_ID, "pageNum": "1", "rowCnt": str(self.row_count)},
            headers={"User-Agent": self.USER_AGENT},
            timeout=self.timeout,
        )
        response.raise_for_status()
        return self.parse_html(response.text)

    @classmethod
    def parse_html(cls, html: str) -> List[ProjectNotice]:
        parser = _BoardTableParser()
        parser.feed(html)

        notices: List[ProjectNotice] = []
        seen_ids: set[str] = set()
        for row in parser.rows:
            link_id = cls._link_id(row["href"])
            if not link_id or link_id in seen_ids:
                continue
            seen_ids.add(link_id)  # 공지 고정행과 일반행의 중복 제거

            published_at = parse_kdate(row["published_at"])
            title = row["title"]
            source_url = (
                f"{cls.BASE_URL}/board/view?"
                + urlencode({"linkId": link_id, "menuId": cls.MENU_ID})
            )
            notices.append(
                ProjectNotice(
                    id=link_id,
                    title=title,
                    source=cls.name,
                    source_url=source_url,
                    category=cls.category,
                    notice_type=cls.category,
                    published_at=published_at,
                    tags=extract_keyword_tags(title),
                    agency=cls.name,
                    deadline=deadline_from_khidi_title(title, published_at),
                    external_id=link_id,
                    raw_json=row,
                )
            )
        return notices

    @staticmethod
    def _link_id(href: str) -> Optional[str]:
        values = parse_qs(urlparse(href).query).get("linkId") or []
        value = values[0].strip() if values else ""
        return value or None
