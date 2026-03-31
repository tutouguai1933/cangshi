"""浏览器自动化抽象与默认入口。"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class BrowserProfile:
    profile_name: str
    profile_path: str
    headless: bool = False
    browser: str = 'chrome'
    source_profile_path: str = ''
    source_profile_name: str = 'Default'
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class CollectRequest:
    platform: str
    mode: str
    target_url: str = ''
    account_hint: str = ''
    limit: int = 50
    browser: str = 'chrome'
    headless: bool = False
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class CollectedArtifact:
    artifact_type: str
    path: str
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class CollectResult:
    status: str
    item_count: int = 0
    title: str = ''
    url: str = ''
    ready_state: str = ''
    artifacts: List[CollectedArtifact] = field(default_factory=list)
    logs: List[str] = field(default_factory=list)
    error: str = ''
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class BrowserRunner(ABC):
    @abstractmethod
    def ensure_profile(self, profile: BrowserProfile) -> Dict[str, Any]:
        raise NotImplementedError

    @abstractmethod
    def healthcheck(self) -> Dict[str, Any]:
        raise NotImplementedError

    @abstractmethod
    def collect(self, request: CollectRequest, profile: BrowserProfile) -> CollectResult:
        raise NotImplementedError


class NullBrowserRunner(BrowserRunner):
    """保留旧入口名，但实际委托给本地 CDP runner。"""

    def __init__(self) -> None:
        self._delegate: Optional[BrowserRunner] = None

    def _runner(self) -> BrowserRunner:
        if self._delegate is None:
            from .local_cdp_runner import LocalCdpBrowserRunner

            self._delegate = LocalCdpBrowserRunner()
        return self._delegate

    def ensure_profile(self, profile: BrowserProfile) -> Dict[str, Any]:
        return self._runner().ensure_profile(profile)

    def healthcheck(self) -> Dict[str, Any]:
        return self._runner().healthcheck()

    def collect(self, request: CollectRequest, profile: BrowserProfile) -> CollectResult:
        return self._runner().collect(request, profile)

