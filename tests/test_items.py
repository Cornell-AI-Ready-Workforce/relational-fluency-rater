"""The 21 ESCI items: one table, keyed as step 1's scenario bank keys them."""
from __future__ import annotations

import re

import pytest

from conftest import OLD_REPO
from server import items


def test_shape():
    rows = items.all_items()
    assert len(rows) == 21
    assert set(items.ITEMS) == {"conflict_management", "influence", "inspirational_leadership", "teamwork"}
    keys = [r["key"] for r in rows]
    assert len(keys) == len(set(keys))
    assert all(re.fullmatch(r"[a-z_]+", k) for k in keys)
    # Reverse-keyed items are the *_r ones and their labels do not say so.
    for r in rows:
        assert r["reverse_keyed"] == r["key"].endswith("_r"), r
        assert "(R)" not in r["label"]
    assert [v for v, _ in items.SCALE] == [1, 2, 3, 4, 5]


# A step 1 scenario with no esci_items is not scored against the instrument:
# CS1 (customer_service, relational-fluency#311) is a practice scenario, "not a
# Study 1 encounter", which no participant is served by the study's assignment.
# Such a scenario is not rated here, so its construct has no items in this app
# and its encounters are never given out (construct_for_scenario is None).

def _step1_specs(yaml):
    specs = sorted((OLD_REPO / "scenarios" / "v3").glob("*.yaml"))
    if not specs:
        pytest.skip(f"step 1 scenarios not at {OLD_REPO}")
    return [(p, yaml.safe_load(p.read_text(encoding="utf-8"))) for p in specs]


def test_keys_and_labels_match_step1_scenarios():
    yaml = pytest.importorskip("yaml")
    theirs = {}
    for _, d in _step1_specs(yaml):
        if d.get("esci_items"):
            theirs.setdefault(d["construct"], {}).update(d["esci_items"])
    ours = {c: {k: label for k, label, _ in rows} for c, rows in items.ITEMS.items()}
    assert set(ours) == set(theirs)
    for c in ours:
        assert set(ours[c]) == set(theirs[c]), c
        for k, label in ours[c].items():
            assert label == theirs[c][k].replace(" (R)", ""), (c, k)


def test_scenario_construct():
    assert items.construct_for_scenario("S1A") == "conflict_management"
    assert items.construct_for_scenario("S4B") == "teamwork"
    for bad in (None, "", "S5A", "missed_deadlines", "S1"):
        assert items.construct_for_scenario(bad) is None
    assert [r["key"] for r in items.construct_items("influence")] == [k for k, _, _ in items.ITEMS["influence"]]


def test_scenario_construct_matches_step1_scenarios():
    yaml = pytest.importorskip("yaml")
    for p, d in _step1_specs(yaml):
        rated = d["construct"] if d.get("esci_items") else None
        assert items.construct_for_scenario(d["id"]) == rated, p.name
