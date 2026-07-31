from __future__ import annotations

import re
from datetime import datetime
from html import unescape
from html.parser import HTMLParser
from typing import Dict, List, Optional
from urllib.parse import parse_qs, urlencode, urljoin, urlparse

import httpx

from ..models import ProjectNotice
from ..normalize import deadline_from_period, extract_keyword_tags, parse_kdate
from .base import SourceAdapter

_JSESSION = re.compile(r";jsessionid=[^?\"'&\s]+", re.IGNORECASE)
_SPACE = re.compile(r"\s+")


def _clean(value: str) -> str:
    return _SPACE.sub(" ", unescape(value)).strip()


class _RowsParser(HTMLParser):
    """기관 게시판 표에서 행·셀·링크를 보존하는 작은 범용 파서."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.rows: List[Dict[str, object]] = []
        self._row: Optional[Dict[str, object]] = None
        self._cell: Optional[Dict[str, object]] = None

    def handle_starttag(self, tag: str, attrs) -> None:
        attributes = dict(attrs)
        if tag == "tr":
            self._row = {"cells": []}
        elif self._row is not None and tag in {"td", "th"}:
            self._cell = {"text": [], "links": [], "attrs": attributes}
        elif self._cell is not None and tag == "a":
            self._cell["links"].append(
                {
                    "href": attributes.get("href") or "",
                    "onclick": attributes.get("onclick") or "",
                    "title": attributes.get("title") or "",
                    "text": [],
                }
            )

    def handle_data(self, data: str) -> None:
        if self._cell is None:
            return
        self._cell["text"].append(data)
        links = self._cell["links"]
        if links:
            links[-1]["text"].append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag in {"td", "th"} and self._row is not None and self._cell is not None:
            self._cell["text"] = _clean("".join(self._cell["text"]))
            for link in self._cell["links"]:
                link["text"] = _clean("".join(link["text"]))
            self._row["cells"].append(self._cell)
            self._cell = None
        elif tag == "tr" and self._row is not None:
            if self._row["cells"]:
                self.rows.append(self._row)
            self._row = None
            self._cell = None


class _InstitutionAdapter(SourceAdapter):
    BASE_URL = ""
    LIST_URL = ""
    ministry: Optional[str] = None
    USER_AGENT = "DeepScope/0.1 (+public notice aggregator)"

    def __init__(self, *, timeout: float = 20.0) -> None:
        self.timeout = timeout

    def fetch(self) -> List[ProjectNotice]:
        response = httpx.get(
            self.LIST_URL,
            headers={"User-Agent": self.USER_AGENT},
            timeout=self.timeout,
            follow_redirects=True,
        )
        response.raise_for_status()
        return self.parse_html(response.text)

    @classmethod
    def _notice(
        cls,
        *,
        external_id: str,
        title: str,
        href: str,
        published_at: Optional[datetime],
        deadline: Optional[datetime] = None,
        summary: Optional[str] = None,
        raw: Optional[Dict[str, object]] = None,
    ) -> ProjectNotice:
        clean_href = _JSESSION.sub("", href)
        return ProjectNotice(
            id=external_id,
            title=title,
            source=cls.name,
            source_url=urljoin(cls.BASE_URL, clean_href),
            category=cls.category,
            notice_type=cls.category,
            published_at=published_at,
            tags=extract_keyword_tags(title),
            summary=summary,
            agency=cls.name,
            ministry=cls.ministry,
            deadline=deadline,
            external_id=external_id,
            raw_json=raw,
        )


def _rows(html: str) -> List[Dict[str, object]]:
    parser = _RowsParser()
    parser.feed(html)
    return parser.rows


class SmtechAdapter(_InstitutionAdapter):
    name = "SMTECH"
    category = "R&D"
    ministry = "중소벤처기업부"
    BASE_URL = "https://www.smtech.go.kr"
    LIST_URL = BASE_URL + "/front/ifg/no/notice02_list.do"

    @classmethod
    def parse_html(cls, html: str) -> List[ProjectNotice]:
        notices: List[ProjectNotice] = []
        seen: set[str] = set()
        for row in _rows(html):
            cells = row["cells"]
            link = next(
                (
                    link
                    for cell in cells
                    for link in cell["links"]
                    if "notice02_detail.do" in link["href"]
                ),
                None,
            )
            if not link:
                continue
            query = parse_qs(urlparse(_JSESSION.sub("", link["href"])).query)
            external_id = (query.get("ancmId") or [""])[0]
            if not external_id or external_id in seen:
                continue
            seen.add(external_id)
            values = [cell["text"] for cell in cells]
            period = values[4] if len(values) > 4 else ""
            published = parse_kdate(values[5] if len(values) > 5 else "")
            notices.append(
                cls._notice(
                    external_id=external_id,
                    title=link["text"] or link["title"],
                    href=link["href"],
                    published_at=published,
                    deadline=deadline_from_period(period),
                    summary=values[2] if len(values) > 2 else None,
                    raw={"period": period, "business": values[2] if len(values) > 2 else ""},
                )
            )
        return notices


class TipaAdapter(_InstitutionAdapter):
    name = "중소기업기술정보진흥원"
    category = "non-R&D"
    ministry = "중소벤처기업부"
    BASE_URL = "https://www.tipa.or.kr"
    LIST_URL = BASE_URL + "/s040101"

    @classmethod
    def parse_html(cls, html: str) -> List[ProjectNotice]:
        notices: List[ProjectNotice] = []
        for row in _rows(html):
            cells = row["cells"]
            link = next(
                (
                    link
                    for cell in cells
                    for link in cell["links"]
                    if "/s040101/view/id/" in link["href"]
                ),
                None,
            )
            if not link:
                continue
            match = re.search(r"/id/(\d+)", link["href"])
            if not match:
                continue
            values = [cell["text"] for cell in cells]
            notices.append(
                cls._notice(
                    external_id=match.group(1),
                    title=link["title"] or link["text"],
                    href=link["href"],
                    published_at=parse_kdate(values[-1] if values else ""),
                    raw={"row": values},
                )
            )
        return notices


class CompaAdapter(_InstitutionAdapter):
    name = "과학기술사업화진흥원"
    category = "R&D"
    ministry = "과학기술정보통신부"
    BASE_URL = "https://www.compa.re.kr"
    BBS_ID = "BBSMSTR_DDDDDDDDDDDD"
    MENU_ID = "1232100"
    LIST_URL = (
        BASE_URL + "/cop/bbs/rnw/selectBoardList.do?"
        + urlencode({"bbsId": BBS_ID, "goMenuNo": MENU_ID})
    )

    @classmethod
    def parse_html(cls, html: str) -> List[ProjectNotice]:
        notices: List[ProjectNotice] = []
        for row in _rows(html):
            cells = row["cells"]
            link = next(
                (
                    link
                    for cell in cells
                    for link in cell["links"]
                    if "fn_go_view" in link["onclick"]
                ),
                None,
            )
            if not link:
                continue
            match = re.search(r"fn_go_view\((\d+)\)", link["onclick"])
            if not match:
                continue
            values = [cell["text"] for cell in cells]
            href = "/cop/bbs/rnw/selectBoardArticle.do?" + urlencode(
                {"bbsId": cls.BBS_ID, "goMenuNo": cls.MENU_ID, "nttId": match.group(1)}
            )
            notices.append(
                cls._notice(
                    external_id=match.group(1),
                    title=link["text"],
                    href=href,
                    published_at=parse_kdate(values[-2] if len(values) >= 2 else ""),
                    raw={"row": values},
                )
            )
        return notices


class KetepAdapter(_InstitutionAdapter):
    name = "한국에너지기술평가원"
    category = "R&D"
    ministry = "산업통상자원부"
    BASE_URL = "https://www.ketep.re.kr"
    MENU_ID = "MENU002080200000000"
    LIST_URL = BASE_URL + "/businessAcment?" + urlencode({"menuId": MENU_ID})

    @classmethod
    def parse_html(cls, html: str) -> List[ProjectNotice]:
        notices: List[ProjectNotice] = []
        for row in _rows(html):
            cells = row["cells"]
            link = next(
                (
                    link
                    for cell in cells
                    for link in cell["links"]
                    if "/businessAcment/view" in link["href"]
                ),
                None,
            )
            if not link:
                continue
            query = parse_qs(urlparse(unescape(link["href"])).query)
            external_id = (query.get("uni_ancm_id") or [""])[0]
            if not external_id:
                continue
            values = [cell["text"] for cell in cells]
            published = next(
                (parse_kdate(value) for value in values if parse_kdate(value)),
                None,
            )
            notices.append(
                cls._notice(
                    external_id=external_id,
                    title=link["text"],
                    href=link["href"],
                    published_at=published,
                    raw={"row": values},
                )
            )
        return notices


class MfdsAdapter(_InstitutionAdapter):
    name = "식품의약품안전처"
    category = "R&D"
    ministry = "식품의약품안전처"
    BASE_URL = "https://www.mfds.go.kr"
    LIST_URL = BASE_URL + "/brd/m_76/list.do"

    @classmethod
    def parse_html(cls, html: str) -> List[ProjectNotice]:
        notices: List[ProjectNotice] = []
        # MFDS는 다른 기관과 달리 표가 아니라 <ul><li> 카드 목록이다.
        for block in re.split(r"<li\b[^>]*>", html, flags=re.IGNORECASE)[1:]:
            match = re.search(
                r'<a\b[^>]*href=["\'](?P<href>(?:\./|/brd/m_76/)view\.do\?[^"\']*'
                r'\bseq=(?P<id>\d+)[^"\']*)["\'][^>]*>(?P<title>.*?)</a>',
                block,
                flags=re.IGNORECASE | re.DOTALL,
            )
            if not match:
                continue
            external_id = match.group("id")
            title = _clean(re.sub(r"<[^>]+>", " ", match.group("title")))
            if not title:
                continue
            date_match = re.search(
                r'<div\b[^>]*class=["\'][^"\']*right_column[^"\']*["\'][^>]*>'
                r'\s*(\d{4}-\d{2}-\d{2})',
                block,
                flags=re.IGNORECASE,
            )
            href = "/brd/m_76/view.do?" + urlparse(unescape(match.group("href"))).query
            notices.append(
                cls._notice(
                    external_id=external_id,
                    title=title,
                    href=href,
                    published_at=parse_kdate(date_match.group(1) if date_match else ""),
                    raw={"seq": external_id},
                )
            )
        return notices
