"""tests/test_cli_ask_user.py — the CLI's ask_user: a person at a TTY answers; without a
TTY the unattended default stays, and approval gates must not count it as a person."""
from __future__ import annotations

import io

from agent._loop_config import can_ask_person
from agent.log_callbacks import build_cli_callbacks

_OPTIONS = [{"label": "Allow once", "description": "do it"}, {"label": "Deny"}]


class _Tty(io.StringIO):
    def isatty(self) -> bool:
        return True


def test_without_a_tty_the_cli_has_no_person_to_ask(monkeypatch):
    monkeypatch.setattr("sys.stdin", io.StringIO(""))
    assert not can_ask_person(build_cli_callbacks(False))


def test_with_a_tty_a_number_picks_that_option(monkeypatch):
    monkeypatch.setattr("sys.stdin", _Tty("2\n"))
    callbacks = build_cli_callbacks(False)
    assert can_ask_person(callbacks)
    assert callbacks.on_ask_user("Click Send?", _OPTIONS, None) == "Deny"


def test_with_a_tty_free_text_is_the_answer_and_eof_is_no_answer(monkeypatch):
    monkeypatch.setattr("sys.stdin", _Tty("allow\n"))
    assert build_cli_callbacks(False).on_ask_user("Click Send?", _OPTIONS, None) == "allow"
    monkeypatch.setattr("sys.stdin", _Tty(""))
    assert build_cli_callbacks(False).on_ask_user("Click Send?", _OPTIONS, None) == ""
