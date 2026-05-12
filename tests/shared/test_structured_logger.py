"""Tests for structured_logger — JSONL output."""
from __future__ import annotations

import json
from pathlib import Path

from smith_acp.shared import configure_logger, get_logger


class TestStructuredLogger:
    def test_logs_to_jsonl_file(self, tmp_path: Path) -> None:
        log_path = tmp_path / "test.log"
        configure_logger(log_path)
        log = get_logger("test")
        log.info("hello", subject="APP-1234")

        lines = log_path.read_text().splitlines()
        assert len(lines) == 1
        record = json.loads(lines[0])
        assert record["event"] == "hello"
        assert record["subject"] == "APP-1234"
        assert "timestamp" in record
        assert record["level"] == "info"

    def test_multiple_loggers_share_sink(self, tmp_path: Path) -> None:
        log_path = tmp_path / "test.log"
        configure_logger(log_path)
        get_logger("a").info("from_a")
        get_logger("b").info("from_b")
        lines = log_path.read_text().splitlines()
        assert len(lines) == 2
        assert json.loads(lines[0])["event"] == "from_a"
        assert json.loads(lines[1])["event"] == "from_b"

    def test_levels(self, tmp_path: Path) -> None:
        log_path = tmp_path / "test.log"
        configure_logger(log_path)
        log = get_logger("test")
        log.info("i")
        log.warning("w")
        log.error("e")
        records = [json.loads(line) for line in log_path.read_text().splitlines()]
        assert [r["level"] for r in records] == ["info", "warning", "error"]
