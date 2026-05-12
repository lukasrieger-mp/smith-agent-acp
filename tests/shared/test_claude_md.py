"""Tests for the CLAUDE.md hierarchy walker."""
from __future__ import annotations

from pathlib import Path

import pytest

from smith_acp.shared import load_claude_md_hierarchy


class TestLoadClaudeMdHierarchy:
    def test_empty_when_no_files(self, tmp_path: Path) -> None:
        ctx = load_claude_md_hierarchy(worktree=tmp_path, target_repo=tmp_path)
        assert ctx.sources == []
        assert ctx.rendered == ""

    def test_loads_target_root_only(self, tmp_path: Path) -> None:
        (tmp_path / "CLAUDE.md").write_text("# Target conventions\nUse Kotlin.\n")
        ctx = load_claude_md_hierarchy(worktree=tmp_path, target_repo=tmp_path)
        assert len(ctx.sources) == 1
        assert ctx.sources[0].path == tmp_path / "CLAUDE.md"
        assert ctx.sources[0].is_local is False
        assert "Use Kotlin" in ctx.rendered

    def test_loads_local_and_non_local_in_order(self, tmp_path: Path) -> None:
        (tmp_path / "CLAUDE.md").write_text("BASE")
        (tmp_path / "CLAUDE.local.md").write_text("LOCAL_OVERRIDE")
        ctx = load_claude_md_hierarchy(worktree=tmp_path, target_repo=tmp_path)
        assert len(ctx.sources) == 2
        assert ctx.sources[0].is_local is False
        assert ctx.sources[1].is_local is True
        assert ctx.rendered.index("BASE") < ctx.rendered.index("LOCAL_OVERRIDE")

    def test_walks_from_target_down_to_worktree(self, tmp_path: Path) -> None:
        target = tmp_path
        worktree = target / "subdir" / "nested" / "worktree"
        worktree.mkdir(parents=True)
        (target / "CLAUDE.md").write_text("TARGET_ROOT")
        (target / "subdir" / "CLAUDE.md").write_text("SUBDIR_LEVEL")
        (worktree / "CLAUDE.md").write_text("WORKTREE_LEVEL")
        ctx = load_claude_md_hierarchy(worktree=worktree, target_repo=target)
        paths = [s.path.relative_to(target) for s in ctx.sources]
        assert paths == [
            Path("CLAUDE.md"),
            Path("subdir/CLAUDE.md"),
            Path("subdir/nested/worktree/CLAUDE.md"),
        ]
        assert ctx.rendered.index("TARGET_ROOT") < ctx.rendered.index("SUBDIR_LEVEL")
        assert ctx.rendered.index("SUBDIR_LEVEL") < ctx.rendered.index("WORKTREE_LEVEL")

    def test_does_not_ascend_above_target(self, tmp_path: Path) -> None:
        outside = tmp_path / "outside"
        target = outside / "target"
        worktree = target / "wt"
        worktree.mkdir(parents=True)
        (outside / "CLAUDE.md").write_text("OUTSIDE_PARENT")
        (target / "CLAUDE.md").write_text("INSIDE_TARGET")
        ctx = load_claude_md_hierarchy(worktree=worktree, target_repo=target)
        assert "OUTSIDE_PARENT" not in ctx.rendered
        assert "INSIDE_TARGET" in ctx.rendered

    def test_skips_missing_files_silently(self, tmp_path: Path) -> None:
        target = tmp_path
        worktree = target / "wt"
        worktree.mkdir()
        (worktree / "CLAUDE.md").write_text("ONLY_WORKTREE")
        ctx = load_claude_md_hierarchy(worktree=worktree, target_repo=target)
        assert len(ctx.sources) == 1
        assert "ONLY_WORKTREE" in ctx.rendered

    def test_worktree_must_be_under_target(self, tmp_path: Path) -> None:
        unrelated = tmp_path / "elsewhere"
        target = tmp_path / "target"
        unrelated.mkdir()
        target.mkdir()
        with pytest.raises(ValueError, match="not a descendant"):
            load_claude_md_hierarchy(worktree=unrelated, target_repo=target)
