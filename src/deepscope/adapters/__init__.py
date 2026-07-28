"""공고 수집 어댑터.

각 소스(API/RSS/HTML)를 SourceAdapter로 감싸 소스 추가를 쉽게 한다.
"""
from .base import SourceAdapter
from .bizinfo import BizinfoAdapter
from .iris import IrisAdapter
from .khidi import KhidiAdapter
from .narajangteo import NarajangteoAdapter

__all__ = ["BizinfoAdapter", "IrisAdapter", "KhidiAdapter", "NarajangteoAdapter", "SourceAdapter"]
