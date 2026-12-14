import json
import shutil
from pathlib import Path

import pytest
import yaml

from job_watch.sources import normalize
from job_watch.watch import compile_filters, diff, matches, run

ROOT = Path(__file__).parent.parent
FIX = Path(__file__).parent / "fixtures"
GH = {"name": "Anthropic", "ats": "greenhouse", "token": "anthropic"}
LV = {"name": "Level AI", "ats": "lever", "token": "levelai"}
AB = {"name": "Sarvam AI", "ats": "ashby", "token": "sarvam"}


def raw(name):
    return json.loads((FIX / f"{name}.json").read_text())


@pytest.fixture(scope="module")
def filters():
    return compile_filters(yaml.safe_load((ROOT / "filters.yaml").read_text()))


def job(title, location="Bengaluru, India", id="greenhouse:x:1"):
    return {"id": id, "company": "X", "title": title, "location": location, "url": "u",
            "posted": None, "updated": None, "source": "greenhouse"}


# normalize

def test_normalize_greenhouse():
    j = normalize(GH, raw("greenhouse"))[0]
    assert j == {"id": "greenhouse:anthropic:5505190008", "company": "Anthropic",
                 "title": "Account Executive, Beneficial Deployments - India", "location": "Bangalore, India",
                 "url": "https://job-boards.greenhouse.io/anthropic/jobs/5505190008",
                 "posted": "2026-12-10T10:00:41-05:00", "updated": "2026-12-11T09:33:23-05:00", "source": "greenhouse"}


def test_normalize_lever_adds_country_and_converts_epoch_ms():
    j = normalize(LV, raw("lever"))[0]
    assert j["id"] == "lever:levelai:c55479cf-bc3e-471b-9ed7-ac213b0ee8b5"
    assert j["title"] == "AI Analyst"
    assert j["location"] == "Noida; India"
    assert j["posted"] == "2025-07-10T03:22:45+00:00"


def test_normalize_ashby_secondary_locations_country_and_unlisted():
    data = raw("ashby")
    jobs = normalize(AB, data)
    assert [j["location"] for j in jobs] == ["Remote, AMER", "Remote, AMER", "Bengaluru; Chennai; India"]
    data["jobs"][0]["isListed"] = False
    assert len(normalize(AB, data)) == 2


# filter

@pytest.mark.parametrize("title", [
    "Software Engineer, AI", "ML Engineer", "Senior Full Stack Engineer", "Fullstack Developer",
    "Full-Stack Engineer", "Backend Engineer", "Back-end Developer", "Platform Engineer, AI Infrastructure",
    "LLM Engineer", "Agentic AI Engineer", "Applied AI Engineer", "Staff Software Engineer - Backend",
    "Internal Platform Engineer",  # "intern" must not exclude "Internal"
])
def test_titles_in(filters, title):
    assert matches(job(title), filters)


@pytest.mark.parametrize("title", [
    "HTML Email Developer",              # ML inside HTML
    "Customer Support Agent",            # agent but not an engineering role
    "Platform Marketing Lead",           # platform but not an engineering role
    "Principal AI Engineer", "Senior Staff Backend Engineer", "Sr.Staff Software Engineer - Network Platform",
    "Engineering Manager, AI Platform", "Director, ML Engineering", "Head of AI Engineering",
    "Machine Learning Intern", "AI Engineering Internship", "AI Sales Engineer",
])
def test_titles_out(filters, title):
    assert not matches(job(title), filters)


def test_staff_is_kept(filters):
    assert matches(job("Staff AI Engineer"), filters)


@pytest.mark.parametrize("loc,ok", [
    ("Bangalore, India", True), ("Gurugram", True), ("Remote - India", True), ("Remote, APAC", True),
    ("Home based - Worldwide", True), ("Remote - Anywhere", True), ("Remote - Anywhere in the US", False), ("Indianapolis, IN", False), ("Indiana", False),
    ("Remote - US", False), ("Remote, AMER", False), ("Remote", False), ("", False),
])
def test_locations(filters, loc, ok):
    assert matches(job("Backend Engineer", loc), filters) is ok


def test_bare_remote_is_opt_in(filters):
    assert matches(job("Backend Engineer", "Remote"), {**filters, "bare_remote": True})


# dedupe and state

def test_diff_seeds_new_board_silently_and_reports_only_unseen_ids():
    a1, a2 = job("x", id="greenhouse:a:1"), job("x", id="greenhouse:a:2")
    b1 = job("x", id="lever:b:1")
    state = {"greenhouse:a": ["greenhouse:a:1"]}
    new_state, new_jobs, seeded = diff(state, {"greenhouse:a": [a1, a2], "lever:b": [b1]})
    assert new_jobs == [a2]
    assert seeded == ["lever:b"]
    assert new_state == {"greenhouse:a": ["greenhouse:a:1", "greenhouse:a:2"], "lever:b": ["lever:b:1"]}


def test_diff_failed_board_keeps_state_and_closed_jobs_are_pruned():
    state = {"greenhouse:a": ["greenhouse:a:1", "greenhouse:a:2"], "lever:b": ["lever:b:9"]}
    new_state, new_jobs, _ = diff(state, {"greenhouse:a": [job("x", id="greenhouse:a:2")], "lever:b": None})
    assert new_jobs == []
    assert new_state == {"greenhouse:a": ["greenhouse:a:2"], "lever:b": ["lever:b:9"]}


# end to end, with recorded fixtures instead of the network

@pytest.fixture
def repo(tmp_path):
    for f in ("filters.yaml",):
        shutil.copy(ROOT / f, tmp_path / f)
    (tmp_path / "companies.yaml").write_text(yaml.safe_dump({"companies": [GH, LV, AB]}))
    return tmp_path


def fixture_fetcher(extra=None):
    def fetch(c):
        jobs = normalize(c, raw(c["ats"]))
        return jobs + (extra or {}).get(c["token"], []), None
    return fetch


def test_first_run_seeds_without_alerting(repo):
    stats = run(repo, fixture_fetcher(), env={})
    assert stats["boards_seeded"] == 3 and stats["new_matches"] == 0
    assert not (repo / "out/issue.md").exists()
    state = json.loads((repo / "state/seen.json").read_text())
    assert set(state) == {"greenhouse:anthropic", "lever:levelai", "ashby:sarvam"}
    latest = json.loads((repo / "data/latest.json").read_text())
    assert [m["title"] for m in latest["matches"]] == ["Platform Engineer, AI Infrastructure"]
    assert latest["matches"][0]["new"] is False


def test_second_run_alerts_only_on_new_matching_job(repo):
    run(repo, fixture_fetcher(), env={})
    first_seen = json.loads((repo / "data/latest.json").read_text())["matches"][0]["first_seen"]
    new = [job("AI Engineer", "Bengaluru, India", id="greenhouse:anthropic:42"),
           job("Recruiter", "Bengaluru, India", id="greenhouse:anthropic:43")]
    stats = run(repo, fixture_fetcher({"anthropic": new}), env={"GITHUB_REPOSITORY": "o/r"})
    assert stats["new_matches"] == 1
    body = (repo / "out/issue.md").read_text()
    assert "AI Engineer" in body and "Recruiter" not in body
    assert "https://github.com/o/r/blob/main/data/latest.json" in body
    latest = {m["id"]: m for m in json.loads((repo / "data/latest.json").read_text())["matches"]}
    assert latest["greenhouse:anthropic:42"]["new"] is True
    assert latest["ashby:sarvam:fcb15601-6440-41f7-aa79-b9992057a4b2"]["first_seen"] == first_seen

    # third run, nothing new: the issue file from the last run is cleared
    run(repo, fixture_fetcher({"anthropic": new}), env={})
    assert not (repo / "out/issue.md").exists()


def test_failed_board_keeps_its_matches_and_does_not_realert(repo):
    run(repo, fixture_fetcher(), env={})
    ok = fixture_fetcher()

    def flaky(c):
        return (None, "HTTPError: 503") if c["ats"] == "ashby" else ok(c)

    stats = run(repo, flaky, env={})
    assert stats["boards_failed"] == 1
    assert len(json.loads((repo / "data/latest.json").read_text())["matches"]) == 1
    stats = run(repo, ok, env={})
    assert stats["new_matches"] == 0


def test_board_that_returns_empty_keeps_state_and_does_not_realert(repo):
    run(repo, fixture_fetcher(), env={})
    ok = fixture_fetcher()

    def empty(c):
        return ([], None) if c["ats"] == "ashby" else ok(c)

    stats = run(repo, empty, env={})
    assert stats["boards_failed"] == 1
    assert json.loads((repo / "state/seen.json").read_text())["ashby:sarvam"]
    assert run(repo, ok, env={})["new_matches"] == 0
