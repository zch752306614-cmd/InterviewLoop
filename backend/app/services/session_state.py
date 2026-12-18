"""Interview session state machine.

Java 类比：等价于 Spring StateMachine / 状态枚举 + 流转表，把「哪些状态能到哪些状态」
从业务代码里抽出来集中定义，避免散落 if-else 导致非法状态流转。
"""

from typing import ClassVar

from app.core.errors import InvalidStateError
from app.schemas.session import SessionStatus


class SessionStateMachine:
    """Allowed transitions for interview sessions."""

    TRANSITIONS: ClassVar[dict[str, tuple[SessionStatus, ...]]] = {
        "created": ("in_progress", "cancelled"),
        "in_progress": ("paused", "completed", "cancelled"),
        "paused": ("in_progress", "completed", "cancelled"),
        "completed": (),
        "cancelled": (),
    }

    @classmethod
    def can_transition(cls, current: str, target: SessionStatus) -> bool:
        """Return whether the transition is allowed."""
        return target in cls.TRANSITIONS.get(current, ())

    @classmethod
    def assert_transition(cls, current: str, target: SessionStatus) -> None:
        """Raise a 422 business error when the transition is illegal."""
        if not cls.can_transition(current, target):
            raise InvalidStateError(f"当前状态 {current} 不允许流转到 {target}")

    @classmethod
    def is_open(cls, status: str) -> bool:
        """Return whether messages can still be appended."""
        return status == "in_progress"
