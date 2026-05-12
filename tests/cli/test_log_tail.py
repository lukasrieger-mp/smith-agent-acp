"""Tests for tail_log."""
from __future__ import annotations

from pathlib import Path

import pytest

from smith_acp.cli.log_tail import tail_log


class TestTailLog:
    def test_emits_existing_lines(self, tmp_path: Path) -> None:
        log = tmp_path / "test.log"
        log.write_text("a\nb\nc\n")
        stop_after_drain = {"called": 0}

        def stop_check() -> bool:
            stop_after_drain["called"] += 1
            return stop_after_drain["called"] > 0   # stop immediately after drain

        lines = list(tail_log(
            log,
            stop_check=stop_check,
            poll_interval_seconds=0.001,
        ))
        assert lines == ["a", "b", "c"]

    def test_picks_up_appended_lines(self, tmp_path: Path) -> None:
        log = tmp_path / "test.log"
        log.write_text("a\n")

        consumed: list[str] = []
        stop_counter = {"n": 0}

        def stop_check() -> bool:
            stop_counter["n"] += 1
            if stop_counter["n"] == 1:
                # First poll after drain: append a new line
                with log.open("a") as f:
                    f.write("b\n")
                return False
            return stop_counter["n"] > 5

        for line in tail_log(log, stop_check=stop_check, poll_interval_seconds=0.001):
            consumed.append(line)
            if consumed == ["a", "b"]:
                break
        assert consumed == ["a", "b"]

    def test_missing_file_raises(self, tmp_path: Path) -> None:
        with pytest.raises(FileNotFoundError):
            list(tail_log(tmp_path / "nope.log", stop_check=lambda: True))
