"""Tests for compute_next_interval."""
from __future__ import annotations

from smith_acp.watchdog.pollers.cadence import compute_next_interval


class TestCadence:
    def test_kick_forces_immediate(self) -> None:
        r = compute_next_interval(kick_present=True, just_emitted=False, quiet_cycles=5)
        assert r.next_interval_seconds == 0
        assert r.next_quiet_cycles == 0

    def test_just_emitted_resets_to_fast(self) -> None:
        r = compute_next_interval(kick_present=False, just_emitted=True, quiet_cycles=20)
        assert r.next_interval_seconds == 60
        assert r.next_quiet_cycles == 0

    def test_first_quiet_cycle_stays_fast(self) -> None:
        r = compute_next_interval(kick_present=False, just_emitted=False, quiet_cycles=0)
        assert r.next_interval_seconds == 60
        assert r.next_quiet_cycles == 1

    def test_third_quiet_cycle_still_fast(self) -> None:
        r = compute_next_interval(kick_present=False, just_emitted=False, quiet_cycles=2)
        assert r.next_interval_seconds == 60
        assert r.next_quiet_cycles == 3

    def test_fourth_quiet_cycle_medium(self) -> None:
        r = compute_next_interval(kick_present=False, just_emitted=False, quiet_cycles=3)
        assert r.next_interval_seconds == 300
        assert r.next_quiet_cycles == 4

    def test_ninth_quiet_cycle_still_medium(self) -> None:
        r = compute_next_interval(kick_present=False, just_emitted=False, quiet_cycles=8)
        assert r.next_interval_seconds == 300
        assert r.next_quiet_cycles == 9

    def test_tenth_quiet_cycle_slow(self) -> None:
        r = compute_next_interval(kick_present=False, just_emitted=False, quiet_cycles=9)
        assert r.next_interval_seconds == 1800
        assert r.next_quiet_cycles == 10

    def test_kick_takes_priority_over_just_emitted(self) -> None:
        r = compute_next_interval(kick_present=True, just_emitted=True, quiet_cycles=5)
        assert r.next_interval_seconds == 0
        assert r.next_quiet_cycles == 0
