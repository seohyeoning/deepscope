from datetime import datetime

from src.deepscope.adapters.khidi import KhidiAdapter, deadline_from_khidi_title


HTML = """
<table>
  <tr>
    <td class="num">공지</td>
    <td><a href="/board/view?pageNum=1&amp;linkId=48947856&amp;menuId=MENU01108"
      title="제약·바이오 지원 사업 공고(~8/14 16시까지)">공고</a></td>
    <td>관리자</td><td>2026-07-24</td><td>461</td><td></td>
  </tr>
  <tr>
    <td class="num">966</td>
    <td><a href="/board/view?linkId=48947856&amp;menuId=MENU01108"
      title="제약·바이오 지원 사업 공고(~8/14 16시까지)">공고</a></td>
    <td>관리자</td><td>2026-07-24</td><td>461</td><td></td>
  </tr>
  <tr>
    <td class="num">965</td>
    <td><a href="/board/view;jsessionid=SECRET?linkId=48947470&amp;menuId=MENU01108"
      title="2026 세계폐암학회 지원 사업 (~7/30(목) 16:00)">공고</a></td>
    <td>관리자</td><td>2026-07-14</td><td>100</td><td></td>
  </tr>
</table>
"""


def test_parse_html_maps_rows_and_removes_pinned_duplicate() -> None:
    notices = KhidiAdapter.parse_html(HTML)
    assert len(notices) == 2

    notice = notices[0]
    assert notice.external_id == "48947856"
    assert notice.agency == "한국보건산업진흥원"
    assert notice.published_at == datetime(2026, 7, 24)
    assert notice.deadline == datetime(2026, 8, 14, 16)
    assert notice.tags == ["의료"]
    assert notice.source_url == (
        "https://www.khidi.or.kr/board/view?linkId=48947856&menuId=MENU01108"
    )
    assert "jsessionid" not in notices[1].source_url


def test_deadline_from_title_supports_variants() -> None:
    published = datetime(2026, 7, 1)
    assert deadline_from_khidi_title("접수(~7.31.)", published) == datetime(2026, 7, 31)
    assert deadline_from_khidi_title("접수 (~8/5(수)까지)", published) == datetime(2026, 8, 5)
    assert deadline_from_khidi_title("마감일 미표기", published) is None
    assert deadline_from_khidi_title("접수(~13/40)", published) is None
