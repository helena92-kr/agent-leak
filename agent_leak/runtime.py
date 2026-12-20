"""한 번의 실행(run) 동안만 유지하는 상태 — 도구와 룰 레이어가 함께 본다.

- now / cursor : 지금 판정 중인 이벤트의 시각과 파일 위치(그 이후 이벤트는 아직 안 들어온 것)
- notify_history : 이 실행에서 이미 notify 로 판정된 기록(에스컬레이션 판단용)
"""
from __future__ import annotations

from datetime import datetime

from .models import Event


class Runtime:
    def __init__(self) -> None:
        self.events: list[Event] = []
        self.index: int = 0
        self.now: datetime | None = None
        self.notify_history: list[dict] = []

    def reset(self, events: list[Event]) -> None:
        self.events = list(events)
        self.index = 0
        self.now = None
        self.notify_history = []

    def focus(self, index: int) -> None:
        self.index = index
        self.now = self.events[index].received_dt if index < len(self.events) else None

    def add_notify(self, record: dict) -> None:
        self.notify_history.append(dict(record))


RUNTIME = Runtime()
