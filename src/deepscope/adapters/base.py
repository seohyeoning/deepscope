from __future__ import annotations

from abc import ABC, abstractmethod
from typing import List

from ..models import ProjectNotice


class SourceAdapter(ABC):
    """공고 소스 어댑터의 공통 인터페이스.

    구현체는 소스에서 공고를 가져와 **정규화된 ProjectNotice 목록**을 반환한다.
    네트워크 호출과 파싱을 분리해(예: `parse_items`) 파싱은 오프라인 테스트가 가능하도록 한다.
    """

    #: 사람이 읽는 소스 이름 (예: "기업마당")
    name: str = "unknown"
    #: "R&D" | "non-R&D"
    category: str = "non-R&D"

    @abstractmethod
    def fetch(self) -> List[ProjectNotice]:
        """소스에서 공고를 수집해 ProjectNotice 목록으로 반환한다.

        실패 시 예외를 던진다(오케스트레이터가 소스별로 격리해 처리).
        """
        raise NotImplementedError
