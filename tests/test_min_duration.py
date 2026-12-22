"""The minimum encounter length (RATE_MIN_SECONDS): only conversations at least
this long, measured from the manifest's started_at to ended_at, are given out."""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

import step1_fixture
from server import rating, source, store

ROOT = Path(__file__).resolve().parent.parent
TF = ROOT / "infra" / "terraform"
START = 1_727_000_000.0


def _row(**kw):
    m = step1_fixture.manifest("s_1727000000_abcdef")
    m["started_at"], m["ended_at"] = START, START + 300.0
    m.update(kw)
    return m


@pytest.fixture(autouse=True)
def _unset(monkeypatch):
    monkeypatch.delenv("RATE_MIN_SECONDS", raising=False)


@pytest.mark.parametrize("length,ok", [(45.0, False), (299.9, False), (300.0, True), (458.0, True)])
def test_default_minimum_is_300_seconds(length, ok):
    assert rating.eligible(_row(ended_at=START + length), ("study",)) is ok


@pytest.mark.parametrize("field", ["started_at", "ended_at"])
@pytest.mark.parametrize("value", [None, "", "1727000300.0", True, float("nan"), float("inf")])
def test_a_missing_or_unusable_time_is_not_eligible(field, value):
    assert rating.eligible(_row(**{field: value}), ("study",)) is False


@pytest.mark.parametrize("field", ["started_at", "ended_at"])
def test_an_absent_time_is_not_eligible_even_with_no_minimum(field, monkeypatch):
    monkeypatch.setenv("RATE_MIN_SECONDS", "0")
    row = _row()
    del row[field]
    assert rating.eligible(row, ("study",)) is False


def test_the_minimum_is_a_setting(monkeypatch):
    monkeypatch.setenv("RATE_MIN_SECONDS", "60")
    assert rating.eligible(_row(ended_at=START + 60), ("study",)) is True
    assert rating.eligible(_row(ended_at=START + 59), ("study",)) is False


@pytest.mark.parametrize("raw", ["", "  ", "abc", "-1", "nan", "inf"])
def test_an_unusable_setting_falls_back_to_300(raw, monkeypatch):
    monkeypatch.setenv("RATE_MIN_SECONDS", raw)
    assert rating.min_seconds() == 300.0


def test_a_short_encounter_is_never_given_out(tmp_path):
    root = tmp_path / "step1"
    for sid, pk, length in (("s_1727000000_aaaaaa", "person1", 45.0),
                            ("s_1727000001_bbbbbb", "person2", 301.0)):
        d = root / "sessions" / sid
        d.mkdir(parents=True)
        m = step1_fixture.manifest(sid, pk=pk)
        m["started_at"], m["ended_at"] = START, START + length
        rec = step1_fixture.record()
        rec["audio"] = {"conversation": "conversation_audio.wav"}
        (d / "manifest.json").write_text(json.dumps(m))
        (d / "record.json").write_text(json.dumps(rec))
        (d / "conversation_audio.wav").write_bytes(b"RIFF0000")
    records = store.RecordStore(local_dir=tmp_path / "records")
    given = rating.allocate_batch(records, source.Step1Source(local_dir=root), "R-01")
    assert [a["step1"]["session_ids"] for a in given] == [["s_1727000001_bbbbbb"]]


def test_terraform_passes_the_setting_with_a_default_of_300():
    variables = (TF / "variables.tf").read_text(encoding="utf-8")
    assert re.search(r'variable "rate_min_seconds" \{[^}]*default\s*=\s*300\b', variables)
    assert ('{ name = "RATE_MIN_SECONDS", value = tostring(var.rate_min_seconds) }'
            in (TF / "ecs.tf").read_text(encoding="utf-8"))
