from datetime import datetime

from src.deepscope.adapters.institutional import (
    CompaAdapter,
    KetepAdapter,
    MfdsAdapter,
    SmtechAdapter,
    TipaAdapter,
)
from src.deepscope.adapters.kstartup import KstartupAdapter


def test_smtech_parser_extracts_period_and_stable_url() -> None:
    html = """
    <table><tr><td>1</td><td>SMTECH</td><td>AI 사업</td><td>
    <a href="/front/ifg/no/notice02_detail.do;jsessionid=secret?ancmId=S123&amp;x=1">
    의료 AI 기술개발 공고</a></td><td>2026. 07. 01 ~ 2026. 08. 14</td>
    <td>2026-07-01</td><td>접수중</td></tr></table>
    """
    notice = SmtechAdapter.parse_html(html)[0]
    assert notice.external_id == "S123"
    assert notice.deadline == datetime(2026, 8, 14)
    assert ";jsessionid" not in notice.source_url
    assert notice.tags == ["AI", "의료"]


def test_tipa_parser() -> None:
    html = """
    <tr><td>12</td><td></td><td><a href="/s040101/view/id/17570"
    title="제조AI 솔루션 공모전">공모전</a></td><td>관리자</td><td>3</td>
    <td>2026.07.20</td></tr>
    """
    notice = TipaAdapter.parse_html(html)[0]
    assert notice.external_id == "17570"
    assert notice.title == "제조AI 솔루션 공모전"
    assert notice.published_at == datetime(2026, 7, 20)


def test_compa_parser_builds_real_detail_link() -> None:
    html = """
    <tr><td>700</td><td><a href="#" onclick="fn_go_view(4026); return false;">
    기술사업화 R&amp;D 공고</a></td><td>2026. 06. 17</td><td>1</td></tr>
    """
    notice = CompaAdapter.parse_html(html)[0]
    assert notice.external_id == "4026"
    assert "nttId=4026" in notice.source_url
    assert notice.published_at == datetime(2026, 6, 17)


def test_ketep_parser() -> None:
    html = """
    <tr><td>496</td><td><a href="/businessAcment/view?menuId=M&amp;uni_ancm_id=D202610537">
    에너지 AI 신규과제 공고</a></td><td>진행</td><td>2026-07-24</td><td>과제</td></tr>
    """
    notice = KetepAdapter.parse_html(html)[0]
    assert notice.external_id == "D202610537"
    assert notice.published_at == datetime(2026, 7, 24)


def test_mfds_parser() -> None:
    html = """
    <ul><li><div class="num">3638</div><div class="center_column">
    <a href="./view.do?seq=16285&amp;page=1" class="title">
    출연연구개발사업 신규지원 대상과제 공고</a></div>
    <div class="right_column">2026-04-30</div></li></ul>
    """
    notice = MfdsAdapter.parse_html(html)[0]
    assert notice.external_id == "16285"
    assert notice.agency == "식품의약품안전처"
    assert notice.published_at == datetime(2026, 4, 30)


def test_kstartup_parser_handles_official_field_names() -> None:
    items = [{
        "biz_pbanc_sn": "A12",
        "biz_pbanc_nm": "의료 AI 창업기업 모집",
        "detl_pg_url": "https://www.k-startup.go.kr/a/12",
        "biz_pbanc_reg_dt": "2026-07-01",
        "biz_pbanc_rcpt_bgng_dt": "2026-07-02",
        "biz_pbanc_rcpt_end_dt": "2026-08-03",
        "sprv_inst": "창업진흥원",
    }]
    notice = KstartupAdapter.parse_items(items)[0]
    assert notice.external_id == "A12"
    assert notice.deadline == datetime(2026, 8, 3)
    assert notice.ministry == "중소벤처기업부"
