"""Pilot and demo calls are never given to raters."""
from __future__ import annotations

from server import rating


def test_naming_pilot_in_rate_cohorts_does_not_hand_it_out(monkeypatch):
    monkeypatch.setenv("RATE_COHORTS", "study, pilot,Demo,internal")
    assert rating.rate_cohorts() == ("study", "internal")


def test_the_pilot_folder_is_not_listed_as_a_session(tmp_path):
    from server.source import Step1Source

    sessions = tmp_path / "sessions"
    for name in ("s_1772460300_aaaaaa", "pilot"):
        (sessions / name).mkdir(parents=True)
    assert Step1Source(local_dir=tmp_path).list_session_ids() == ["s_1772460300_aaaaaa"]
