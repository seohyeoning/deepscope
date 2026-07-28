from datetime import datetime

import pytest

from src.deepscope.adapters.narajangteo import NarajangteoAdapter


SAMPLE_ITEMS = [
    {
        "bidNtceNo": "R26BK01533164",
        "bidNtceOrd": "001",
        "bidNtceNm": "의료 AI 데이터 플랫폼 구축 용역",
        "ntceInsttNm": "조달청",
        "dminsttNm": "한국보건산업진흥원",
        "bidNtceDt": "2026-07-27 09:20:01",
        "bidClseDt": "2026-08-03 10:00:00",
        "bidNtceDtlUrl": (
            "https://www.g2b.go.kr/link/PNPE027_01/single/"
            "?bidPbancNo=R26BK01533164&bidPbancOrd=001"
        ),
    },
    {"bidNtceNo": "NO-LINK", "bidNtceNm": "링크 없는 공고"},
]


def test_parse_items_maps_narajangteo_fields() -> None:
    notices = NarajangteoAdapter.parse_items(SAMPLE_ITEMS)
    assert len(notices) == 1

    notice = notices[0]
    assert notice.external_id == "R26BK01533164-001"
    assert notice.agency == "한국보건산업진흥원"
    assert notice.published_at == datetime(2026, 7, 27, 9, 20, 1)
    assert notice.deadline == datetime(2026, 8, 3, 10)
    assert notice.tags == ["AI", "의료"]
    assert "bidPbancNo=R26BK01533164" in notice.source_url
    assert notice.raw_json == SAMPLE_ITEMS[0]


def test_extract_items_supports_json_and_xml_shaped_payloads() -> None:
    json_payload = {
        "response": {"header": {"resultCode": "00"}, "body": {"items": SAMPLE_ITEMS}}
    }
    xml_shaped = {
        "response": {
            "header": {"resultCode": "00"},
            "body": {"items": {"item": SAMPLE_ITEMS[0]}},
        }
    }
    assert len(NarajangteoAdapter._extract_items(json_payload)) == 2
    assert NarajangteoAdapter._extract_items(xml_shaped) == [SAMPLE_ITEMS[0]]


def test_extract_items_raises_api_error() -> None:
    payload = {
        "response": {
            "header": {"resultCode": "30", "resultMsg": "SERVICE KEY IS NOT REGISTERED"},
            "body": {},
        }
    }
    with pytest.raises(RuntimeError, match="30"):
        NarajangteoAdapter._extract_items(payload)
