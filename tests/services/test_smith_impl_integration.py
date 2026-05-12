"""Smoke test — all three worker entries are exported from smith_acp.services."""
from __future__ import annotations


class TestServicesPackageExportsAllWorkers:
    def test_anderson_run_importable(self) -> None:
        from smith_acp.services import anderson_run
        assert callable(anderson_run)

    def test_smith_fixer_run_importable(self) -> None:
        from smith_acp.services import smith_fixer_run
        assert callable(smith_fixer_run)

    def test_smith_impl_run_importable(self) -> None:
        from smith_acp.services import smith_impl_run
        assert callable(smith_impl_run)

    def test_all_three_are_distinct(self) -> None:
        from smith_acp.services import anderson_run, smith_fixer_run, smith_impl_run
        assert anderson_run is not smith_fixer_run
        assert anderson_run is not smith_impl_run
        assert smith_fixer_run is not smith_impl_run
