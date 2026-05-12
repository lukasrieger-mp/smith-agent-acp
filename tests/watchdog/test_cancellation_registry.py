"""Tests for CancellationRegistry + FileCancellationRegistry + FakeCancellationRegistry."""
from __future__ import annotations

from pathlib import Path

from smith_acp.watchdog.cancellation_registry import (
    CancellationRegistry,
    FakeCancellationRegistry,
    FileCancellationRegistry,
)


class TestFileCancellationRegistry:
    def test_request_then_pending(self, tmp_path: Path) -> None:
        reg = FileCancellationRegistry(tmp_path)
        assert reg.is_pending(subject="APP-1") is False
        req = reg.request(subject="APP-1", reason="operator cancel")
        assert req.subject == "APP-1"
        assert req.reason == "operator cancel"
        assert reg.is_pending(subject="APP-1") is True

    def test_list_pending_sorted(self, tmp_path: Path) -> None:
        reg = FileCancellationRegistry(tmp_path)
        reg.request(subject="APP-2")
        reg.request(subject="APP-1")
        all_pending = reg.list_pending()
        assert [r.subject for r in all_pending] == ["APP-1", "APP-2"]

    def test_clear_removes(self, tmp_path: Path) -> None:
        reg = FileCancellationRegistry(tmp_path)
        reg.request(subject="APP-1")
        assert reg.is_pending(subject="APP-1") is True
        reg.clear(subject="APP-1")
        assert reg.is_pending(subject="APP-1") is False

    def test_clear_missing_is_noop(self, tmp_path: Path) -> None:
        reg = FileCancellationRegistry(tmp_path)
        reg.clear(subject="never-existed")

    def test_safe_filename_for_slash_subject(self, tmp_path: Path) -> None:
        """PR subjects can contain '/' — must not break filename mapping."""
        reg = FileCancellationRegistry(tmp_path)
        reg.request(subject="pr/891")
        assert reg.is_pending(subject="pr/891") is True

    def test_list_pending_empty_when_no_dir(self, tmp_path: Path) -> None:
        reg = FileCancellationRegistry(tmp_path)
        assert reg.list_pending() == []

    def test_protocol_check(self, tmp_path: Path) -> None:
        r: CancellationRegistry = FileCancellationRegistry(tmp_path)
        assert r is not None


class TestFakeCancellationRegistry:
    def test_request_then_pending(self) -> None:
        reg = FakeCancellationRegistry()
        assert reg.is_pending(subject="x") is False
        reg.request(subject="x")
        assert reg.is_pending(subject="x") is True

    def test_clear(self) -> None:
        reg = FakeCancellationRegistry()
        reg.request(subject="x")
        reg.clear(subject="x")
        assert reg.is_pending(subject="x") is False

    def test_list_sorted(self) -> None:
        reg = FakeCancellationRegistry()
        reg.request(subject="b")
        reg.request(subject="a")
        assert [r.subject for r in reg.list_pending()] == ["a", "b"]

    def test_protocol_check(self) -> None:
        r: CancellationRegistry = FakeCancellationRegistry()
        assert r is not None
