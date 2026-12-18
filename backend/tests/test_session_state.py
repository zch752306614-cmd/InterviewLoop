"""Unit tests for the interview session state machine."""

import pytest

from app.core.errors import InvalidStateError
from app.services.session_state import SessionStateMachine


def test_legal_transitions() -> None:
    assert SessionStateMachine.can_transition("created", "in_progress")
    assert SessionStateMachine.can_transition("in_progress", "paused")
    assert SessionStateMachine.can_transition("paused", "in_progress")
    assert SessionStateMachine.can_transition("paused", "completed")


def test_illegal_transitions() -> None:
    assert not SessionStateMachine.can_transition("created", "completed")
    assert not SessionStateMachine.can_transition("completed", "in_progress")
    assert not SessionStateMachine.can_transition("cancelled", "paused")
    with pytest.raises(InvalidStateError, match="不允许流转"):
        SessionStateMachine.assert_transition("created", "paused")


def test_terminal_states_are_closed() -> None:
    assert SessionStateMachine.TRANSITIONS["completed"] == ()
    assert SessionStateMachine.TRANSITIONS["cancelled"] == ()
    assert SessionStateMachine.is_open("in_progress")
    assert not SessionStateMachine.is_open("created")
    assert not SessionStateMachine.is_open("paused")
