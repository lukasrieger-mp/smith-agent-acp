"""Tests for WatchdogConfig."""
from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from smith_acp.state import WatchdogConfig


class TestWatchdogConfig:
    def test_minimal_required(self) -> None:
        config = WatchdogConfig(
            target_repo=Path("/repos/myapp"),
            jira_project_key="APP",
        )
        assert config.max_concurrent_impl_smiths == 2
        assert config.max_concurrent_fixer_smiths == 2
        assert config.max_fix_rounds == 5
        assert config.jira_story_points_field == "customfield_10026"
        assert config.polling_minutes == 30

    def test_override_caps(self) -> None:
        config = WatchdogConfig(
            target_repo=Path("/repos/myapp"),
            jira_project_key="APP",
            max_concurrent_impl_smiths=3,
            max_concurrent_fixer_smiths=4,
            max_fix_rounds=10,
        )
        assert config.max_concurrent_impl_smiths == 3

    def test_caps_out_of_range_rejected(self) -> None:
        with pytest.raises(ValidationError):
            WatchdogConfig(
                target_repo=Path("/repos/myapp"),
                jira_project_key="APP",
                max_concurrent_impl_smiths=0,
            )
        with pytest.raises(ValidationError):
            WatchdogConfig(
                target_repo=Path("/repos/myapp"),
                jira_project_key="APP",
                max_concurrent_impl_smiths=999,
            )

    def test_frozen(self) -> None:
        config = WatchdogConfig(target_repo=Path("/repos/x"), jira_project_key="X")
        with pytest.raises(ValidationError):
            config.max_concurrent_impl_smiths = 5   # type: ignore[misc]

    def test_extra_field_forbidden(self) -> None:
        with pytest.raises(ValidationError):
            WatchdogConfig.model_validate({
                "target_repo": "/repos/x",
                "jira_project_key": "X",
                "spurious": "no",
            })

    def test_round_trip_json(self) -> None:
        config = WatchdogConfig(
            target_repo=Path("/repos/myapp"),
            jira_project_key="APP",
            max_fix_rounds=7,
        )
        roundtripped = WatchdogConfig.model_validate_json(config.model_dump_json())
        assert roundtripped == config
