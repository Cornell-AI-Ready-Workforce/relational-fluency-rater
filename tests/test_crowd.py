"""Crowd raters from CloudResearch Connect (#22): the study link makes the
rater and their batch with no researcher step, the same person coming back
is the same rater, and finishing the batch shows the Connect project's code."""
from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from server import app as appmod
from server import rating, store
from test_rating import RK, answers, blind, client, make_rater, sign_in, step1  # noqa: F401 (fixtures)

BROWSER = {"user-agent": "Mozilla/5.0 (Macintosh) AppleWebKit/605 Safari/605"}
CONNECT_CODE = "C1A2B3D4"
PID = "5f3a9c2e7b1d4a6f8e0c9b2a"


@pytest.fixture(autouse=True)
def _forget_activity():
    """The registry /health counts is process-wide; a rater seen here must not
    be an active session in a later file's test (test_deploy_guard)."""
    yield
    with appmod.activity._lock:
        appmod.activity._seen.clear()


@pytest.fixture
def crowd_on(monkeypatch):
    monkeypatch.setenv("CLOUDRESEARCH_COMPLETION_CODE", CONNECT_CODE)


def raters():
    st = store.get_store()
    return [st.get(k) for k in st.list_keys("raters/")]


def arrive(client, pid=PID, **kw):
    r = client.get(f"/crowd?participantId={pid}", headers=BROWSER, **kw)
    assert r.status_code == 303 and r.headers["location"] == "/rate", r.text
    assert rating.COOKIE in r.cookies
    return r


# --- 1. the study link gives a rater account and a batch, with no researcher step ---------

def test_study_link_makes_a_rater_and_their_batch(client, crowd_on):
    arrive(client)
    [rec] = raters()
    rid = rec["rater_id"]
    assert rid == rating.crowd_rater_id(PID) and rid.startswith("CR-")
    assert rec["source"] == "cloudresearch" and rec["cloudresearch_participant_id"] == PID
    assert "token_sha256" not in rec and PID not in rid
    # the rating screen, then the batch it asks for: four recordings, blind as ever
    assert "/api/batch" in client.get("/rate").text
    b = client.post("/api/batch")
    assert b.status_code == 200, b.text
    b = b.json()
    assert len(b["stages"]) == 4 and b["more"] is False and b["completion_code"] is None
    assert blind(json.dumps(b["stages"])) and PID not in json.dumps(b)
    # the researcher sees who it is, joined to Connect
    listed = {r["rater_id"]: r for r in client.get(f"/api/raters?key={RK}").json()["raters"]}
    assert listed[rid]["source"] == "cloudresearch"
    assert listed[rid]["cloudresearch_participant_id"] == PID and listed[rid]["assigned"] == 4


@pytest.mark.parametrize("spelling", ["participantId", "pid", "participant_id"])
def test_participant_id_spellings(client, crowd_on, spelling):
    assert client.get(f"/crowd?{spelling}={PID}", headers=BROWSER).status_code == 303


@pytest.mark.parametrize("headers", [{"user-agent": ""}, {"user-agent": "Slackbot-LinkExpanding 1.0"},
                                     {**BROWSER, "sec-purpose": "prefetch"}])
def test_link_fetchers_get_continue_and_create_nobody(client, crowd_on, headers):
    r = client.get(f"/crowd?participantId={PID}", headers=headers)
    assert r.status_code == 200 and 'action="/crowd"' in r.text
    assert f'name="participantId" value="{PID}"' in r.text
    assert raters() == [] and rating.COOKIE not in r.cookies
    # the person presses Continue
    r = client.post("/crowd", data={"participantId": PID}, headers=headers)
    assert r.status_code == 303 and len(raters()) == 1


@pytest.mark.parametrize("pid", ["", "${e://Field/participantId}", "{%PARTICIPANT_ID%}", "undefined", "ab"])
def test_unusable_participant_id_creates_nobody(client, crowd_on, pid):
    r = client.get(f"/crowd?participantId={pid}", headers=BROWSER)
    assert r.status_code == 400 and "CloudResearch Connect" in r.text
    assert raters() == [] and rating.COOKIE not in r.cookies


def test_crowd_link_is_off_without_a_completion_code(client, monkeypatch):
    monkeypatch.delenv("CLOUDRESEARCH_COMPLETION_CODE", raising=False)
    assert client.get(f"/crowd?participantId={PID}", headers=BROWSER).status_code == 404
    monkeypatch.setenv("CLOUDRESEARCH_COMPLETION_CODE", "<b>bad code</b>")
    assert client.get(f"/crowd?participantId={PID}", headers=BROWSER).status_code == 404
    assert raters() == []


def test_team_rater_ids_cannot_take_the_crowd_prefix(client):
    r = client.post(f"/api/raters?key={RK}", json={"rater_id": "CR-0123456789ABCDEF"})
    assert r.status_code == 400
    assert client.post(f"/api/raters?key={RK}", json={"rater_id": "cr-x1"}).status_code == 400


def test_a_deactivated_crowd_rater_is_not_signed_in(client, crowd_on):
    arrive(client)
    st = store.get_store()
    [rec] = raters()
    st.put(rating.rater_key(rec["rater_id"]), {**rec, "active": False})
    client.cookies.clear()
    r = client.get(f"/crowd?participantId={PID}", headers=BROWSER)
    assert r.status_code == 403 and rating.COOKIE not in r.cookies


# --- 2. coming back resumes the batch, never a second account ---------------------------

def test_coming_back_resumes_the_same_batch_and_rater(client, crowd_on):
    arrive(client)
    first = client.post("/api/batch").json()
    code = first["stages"][0]["code"]
    d = client.get(f"/api/rate/{code}").json()
    k0 = d["items"][0]["key"]
    assert client.put(f"/api/rate/{code}/draft", json={"scores": {k0: 4}}).status_code == 200
    # a new browser (no cookie), the same link
    client.cookies.clear()
    assert client.get("/api/batch").status_code == 401
    arrive(client)
    again = client.get("/api/batch").json()
    assert again["stages"] == first["stages"] and again["rater_id"] == first["rater_id"]
    assert client.post("/api/batch").json()["stages"] == first["stages"]
    assert client.get(f"/api/rate/{code}").json()["draft"]["scores"] == {k0: 4}
    assert len(raters()) == 1
    assert len(rating.list_assignments(store.get_store(), first["rater_id"])) == 4
    # also when the rater record is raced: create-only, then read back
    rec, created = rating.crowd_rater(store.get_store(), PID)
    assert created is False and rec["rater_id"] == first["rater_id"] and len(raters()) == 1


def test_different_participants_are_different_raters(client, crowd_on):
    arrive(client)
    a = client.post("/api/batch").json()["rater_id"]
    client.cookies.clear()
    arrive(client, pid="6a0b1c2d3e4f5a6b7c8d9e0f")
    b = client.post("/api/batch").json()["rater_id"]
    assert a != b and len(raters()) == 2


# --- 3. finishing the batch shows the Connect completion code ----------------------------

def test_finishing_the_batch_shows_the_connect_code_and_ends_there(client, crowd_on):
    arrive(client)
    b = client.post("/api/batch").json()
    last = None
    for s in b["stages"]:
        d = client.get(f"/api/rate/{s['code']}").json()
        last = client.post(f"/api/rate/{s['code']}/submit", json=answers(d))
        assert last.status_code == 201, last.text
    assert last.json()["batch_done"] is True and last.json()["completion_code"] == CONNECT_CODE
    done = client.get("/api/batch").json()
    assert done["done"] is True and done["completion_code"] == CONNECT_CODE and done["more"] is False
    # one batch per Connect task: no second one
    r = client.post("/api/batch")
    assert r.status_code == 409 and "completion code" in r.json()["detail"]
    assert client.get("/api/batch").json()["completion_code"] == CONNECT_CODE
    # coming back after finishing still shows the code
    client.cookies.clear()
    arrive(client)
    assert client.get("/api/batch").json()["completion_code"] == CONNECT_CODE
    # the researcher's view records the code shown
    a = client.get(f"/api/assignments?key={RK}&rater_id={b['rater_id']}").json()["assignments"]
    assert {x["completion_code"] for x in a} == {CONNECT_CODE}


def test_team_raters_keep_a_random_code_and_more_batches(client, crowd_on):
    sign_in(client, make_rater(client)["token"])
    b = client.post("/api/batch").json()
    assert b["more"] is True
    a = client.get(f"/api/assignments?key={RK}&rater_id=R-07").json()["assignments"]
    assert all(x["completion_code"].startswith("RFR-") for x in a)


def test_the_page_hides_rate_more_when_the_app_says_no_more():
    from conftest import ROOT
    text = (ROOT / "static" / "rater" / "rate.html").read_text(encoding="utf-8")
    assert "const MORE = BATCH.more !== false;" in text
    assert "(MORE ? `<div class=\"card done-card\"><p>Have time for more?" in text


def test_the_participant_id_stays_out_of_the_access_log():
    from server import logsafe
    assert PID not in logsafe.redact_query(f"/crowd?participantId={PID}")


def test_check_page_still_posts_to_start_for_participants(client):
    r = client.get("/start?pid=abc123", headers={"user-agent": ""})
    assert 'action="/start"' in r.text
