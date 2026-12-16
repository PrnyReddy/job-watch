import json
import shutil
from pathlib import Path

import pytest
import yaml

from job_watch import sources, watch
from job_watch.sources import normalize
from job_watch.watch import compile_filters, diff, enrich, matches, run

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
                 "posted": "2026-12-10T10:00:41-05:00", "updated": "2026-12-11T09:33:23-05:00", "source": "greenhouse",
                 "experience": None}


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
    stats = run(repo, fixture_fetcher({"anthropic": new}), env={})
    assert stats["new_matches"] == 1
    latest = {m["id"]: m for m in json.loads((repo / "data/latest.json").read_text())["matches"]}
    assert latest["greenhouse:anthropic:42"]["new"] is True
    assert latest["ashby:sarvam:fcb15601-6440-41f7-aa79-b9992057a4b2"]["first_seen"] == first_seen

    # third run: the same job is no longer new
    assert run(repo, fixture_fetcher({"anthropic": new}), env={})["new_matches"] == 0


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


# SmartRecruiters and Recruitee

def test_normalize_smartrecruiters():
    j = normalize({"name": "Swiggy", "ats": "smartrecruiters", "token": "Swiggy"}, raw("smartrecruiters"))[0]
    assert j["id"] == "smartrecruiters:Swiggy:6000000001646034"
    assert j["title"] == "Engineering Manager (Data Platform)"
    assert j["location"] == "Bengaluru, KA, India"
    assert j["url"] == "https://jobs.smartrecruiters.com/Swiggy/6000000001646034"


def test_smartrecruiters_fetch_follows_pages(monkeypatch):
    content = raw("smartrecruiters")["content"]
    pages = {0: {"offset": 0, "limit": 1, "totalFound": 2, "content": content[:1]},
             1: {"offset": 1, "limit": 1, "totalFound": 2, "content": content[1:]}}
    monkeypatch.setattr(sources, "get_json", lambda url: pages[int(url.rsplit("offset=", 1)[1])])
    jobs = sources.fetch({"name": "Swiggy", "ats": "smartrecruiters", "token": "Swiggy"})
    assert len(jobs) == 2


def test_normalize_recruitee():
    jobs = normalize({"name": "Hostaway", "ats": "recruitee", "token": "hostaway"}, raw("recruitee"))
    assert jobs[1]["id"] == "recruitee:hostaway:2837171"
    assert jobs[1]["location"] == "Remote job; Manila; Philippines"
    assert jobs[1]["url"].startswith("https://careers.hostaway.com/o/")


# adding a company by its careers url

@pytest.mark.parametrize("text,board", [
    ("https://boards.greenhouse.io/cloudflare", ("greenhouse", "cloudflare")),
    ("https://job-boards.eu.greenhouse.io/binance/jobs/5002667101", ("greenhouse", "binance")),
    ('<script src="https://boards.greenhouse.io/embed/job_board/js?for=stripe">', ("greenhouse", "stripe")),
    ("https://jobs.lever.co/paytm/abc", ("lever", "paytm")),
    ("https://jobs.eu.lever.co/foo", ("lever_eu", "foo")),
    ('<a href="https://jobs.ashbyhq.com/openai">', ("ashby", "openai")),
    ("https://jobs.smartrecruiters.com/Swiggy/123", ("smartrecruiters", "Swiggy")),
    ("https://hostaway.recruitee.com/o/x", ("recruitee", "hostaway")),
    ("https://example.com/careers", None),
])
def test_find_board(text, board):
    assert sources.find_board(text) == board


def test_domain_slug():
    assert sources.domain_slug("https://careers.swiggy.com/") == "swiggy"
    assert sources.domain_slug("https://www.example.co.in/jobs") == "example"


def test_resolve_order_url_then_page_then_domain_guess():
    no_page = lambda url: "<html>no links</html>"  # noqa: E731
    assert sources.resolve({"url": "https://jobs.lever.co/paytm"}, get=None)["ats"] == "lever"
    page = lambda url: '<a href="https://jobs.ashbyhq.com/openai">Jobs</a>'  # noqa: E731
    assert sources.resolve({"url": "https://openai.com/careers"}, get=page)["token"] == "openai"
    guess = lambda c: [1] if c["ats"] == "smartrecruiters" else []  # noqa: E731
    r = sources.resolve({"url": "https://careers.swiggy.com/", "name": "Swiggy"}, get=no_page, fetcher=guess)
    assert (r["ats"], r["token"], r["name"]) == ("smartrecruiters", "swiggy", "Swiggy")
    with pytest.raises(ValueError):
        sources.resolve({"url": "https://www.flipkartcareers.com/"}, get=no_page, fetcher=lambda c: [])


def test_url_entry_is_resolved_once_and_seeded(repo):
    (repo / "companies.yaml").write_text(yaml.safe_dump({"companies": [
        GH, {"url": "https://careers.sarvam.ai/", "name": "Sarvam AI"}, {"url": "https://unknown.example/jobs"}]}))
    calls = []

    def resolver(c):
        calls.append(c["url"])
        if "sarvam" in c["url"]:
            return {**c, "ats": "ashby", "token": "sarvam"}
        raise ValueError("no supported job board")

    stats = run(repo, fixture_fetcher(), env={}, resolver=resolver)
    assert stats["boards"] == 3 and stats["boards_failed"] == 1 and stats["boards_seeded"] == 2
    latest = json.loads((repo / "data/latest.json").read_text())
    assert latest["matches"][0]["company"] == "Sarvam AI"
    assert "https://unknown.example/jobs" in latest["failed"]
    assert json.loads((repo / "state/resolved.json").read_text()) == {
        "https://careers.sarvam.ai/": {"ats": "ashby", "token": "sarvam"}}
    run(repo, fixture_fetcher(), env={}, resolver=resolver)
    assert calls.count("https://careers.sarvam.ai/") == 1  # cached
    assert calls.count("https://unknown.example/jobs") == 2  # failures are retried


# Workday

WD = {"name": "NVIDIA", "ats": "workday", "token": "nvidia.wd5/NVIDIAExternalCareerSite"}


def test_normalize_workday_marks_india_filtered_boards():
    data = raw("workday")
    j = normalize(WD, data)[1]
    assert j["id"] == "workday:nvidia.wd5/NVIDIAExternalCareerSite:JR2012342"
    assert j["location"] == "3 Locations"
    assert j["url"] == ("https://nvidia.wd5.myworkdayjobs.com/NVIDIAExternalCareerSite"
                        "/job/Israel-Yokneam/Senior-HPC-and-AI-Cluster-Administrator_JR2012342")
    assert normalize(WD, {**data, "india": True})[1]["location"] == "3 Locations; India"


def test_workday_posted_is_approximate_date():
    from datetime import date
    today = date(2026, 12, 14)
    assert sources._workday_posted("Posted Today", today) == "2026-12-14"
    assert sources._workday_posted("Posted Yesterday", today) == "2026-12-13"
    assert sources._workday_posted("Posted 30+ Days Ago", today) == "2026-11-14"


def test_india_facet_prefers_country_then_falls_back_to_cities():
    facets = raw("workday")["facets"]
    assert sources._india_facet(facets) == {"locationHierarchy1": ["2fcb99c455831013ea52b82135ba3266"]}
    cities = [{"facetParameter": "locationMainGroup", "values": [{"facetParameter": "locations", "values": [
        {"descriptor": "IND-Bangalore Electronic City - S1", "id": "a"}, {"descriptor": "Pune, India", "id": "b"},
        {"descriptor": "Indianapolis, IN", "id": "c"}]}]}]
    assert sources._india_facet(cities) == {"locations": ["a", "b"]}
    assert sources._india_facet([]) == {}


def test_workday_fetch_pages_with_india_filter(monkeypatch):
    posts = raw("workday")["jobPostings"]
    calls = []

    def fake(url, body=None, **kw):
        calls.append(body)
        if not body["appliedFacets"]:
            return raw("workday")
        page = posts[body["offset"]:body["offset"] + 1]
        return {"total": 2 if body["offset"] == 0 else 0, "jobPostings": page}

    monkeypatch.setattr(sources, "get_json", fake)
    monkeypatch.setattr(sources.time, "sleep", lambda s: None)
    monkeypatch.setattr(sources, "WORKDAY_FACETS", {})
    jobs = sources.fetch_workday(WD)
    assert calls[1]["appliedFacets"] == {"locationHierarchy1": ["2fcb99c455831013ea52b82135ba3266"]}
    assert len(jobs) == 1 and jobs[0]["location"] == "India, Bengaluru"  # page size 20, total 2: one page


def test_find_board_workday():
    assert sources.find_board("https://nvidia.wd5.myworkdayjobs.com/en-US/NVIDIAExternalCareerSite/job/x") == (
        "workday", "nvidia.wd5/NVIDIAExternalCareerSite")


# portal fields

@pytest.mark.parametrize("title,level", [
    ("Software Engineer II", "Mid"), ("SDE 2, API Platform", "Mid"), ("Senior Backend Engineer", "Senior"),
    ("Engineer III, Platform", "Senior"), ("Staff AI Engineer", "Staff"), ("Member of Technical Staff", "Not stated"),
    ("Associate Software Engineer", "Entry"), ("Software Engineer I", "Entry"), ("Lead Software Engineer", "Lead+"),
    ("Machine Learning Intern", "Intern"), ("Software Engineer, AI", "Not stated"),
])
def test_level_from_title(title, level):
    assert enrich(job(title))["level"] == level


def test_enrich_remote_and_places():
    j = enrich(job("x", "Remote - India; Gurgaon; Bangalore"))
    assert j["remote"] is True and j["places"] == ["Bengaluru", "Gurugram"]


def test_jobs_json_lists_every_job_in_locations_with_match_flag(repo):
    run(repo, fixture_fetcher({"anthropic": [job("Recruiter", "Pune, India", id="greenhouse:anthropic:7")]}), env={})
    text = (repo / "data/jobs.json").read_text()
    jobs = {j["id"]: j for j in json.loads(text)["jobs"]}
    assert jobs["greenhouse:anthropic:7"]["match"] is False
    assert jobs["ashby:sarvam:fcb15601-6440-41f7-aa79-b9992057a4b2"]["match"] is True
    assert "lever:levelai:5f299aa0-d358-43ae-a2a4-58b9ac1d426d" not in jobs  # Bay Area: outside locations
    assert len(text.splitlines()) == len(jobs) + 2  # one job per line


# adding a company from the portal's issue form

from job_watch.add import add_company, parse_form  # noqa: E402

FORM = """### Careers page or job board URL

https://razorpay.com/jobs/

### Company name (optional)

_No response_
"""


def test_parse_issue_form():
    assert parse_form(FORM) == {"Careers page or job board URL": "https://razorpay.com/jobs/", "Company name (optional)": ""}


def test_add_company_appends_resolved_board(repo):
    resolver = lambda c: {**c, "ats": "greenhouse", "token": "razorpaysoftwareprivatelimited", "name": c["name"]}  # noqa: E731
    added, msg = add_company(repo, "https://razorpay.com/jobs/", "Razorpay: India", resolver)
    assert added and "Razorpay" in msg
    companies = yaml.safe_load((repo / "companies.yaml").read_text())["companies"]
    assert companies[-1] == {"name": "Razorpay: India", "ats": "greenhouse", "token": "razorpaysoftwareprivatelimited"}
    added, msg = add_company(repo, "https://razorpay.com/careers", "", resolver)
    assert not added and "Already watching" in msg


def test_add_company_rejects_bad_input_and_unknown_boards(repo):
    before = (repo / "companies.yaml").read_text()
    assert not add_company(repo, "javascript:alert(1)")[0]
    assert not add_company(repo, "https://x.com/a b")[0]

    def nothing(c):
        raise ValueError("no supported job board")

    added, msg = add_company(repo, "https://www.flipkartcareers.com/", "", nothing)
    assert not added and "Could not find" in msg
    assert (repo / "companies.yaml").read_text() == before


def test_workday_429_skips_one_board_and_five_in_a_row_stop_the_rest(repo, monkeypatch):
    monkeypatch.setattr(watch, "WORKDAY_AFTER_429_S", 0)
    wd = [{"name": f"W{i}", "ats": "workday", "token": f"w{i}.wd1/x"} for i in range(8)]
    (repo / "companies.yaml").write_text(yaml.safe_dump({"companies": [GH, *wd]}))
    calls, ok = [], fixture_fetcher()

    def fetch(c):
        calls.append(c["token"])
        if c["ats"] != "workday":
            return ok(c)
        return ([], None) if c["token"] == "w1.wd1/x" else (None, "HTTPError: 429")

    stats = run(repo, fetch, env={})
    # w0 429, w1 answers (the count resets), then w2..w6 429: the fifth in a row stops w7
    assert [x for x in calls if x.startswith("w")] == [f"w{i}.wd1/x" for i in range(7)]
    assert stats["boards_ok"] == 2
    state = json.loads((repo / "state/workday.json").read_text())
    assert all("tried" in state[f"workday:w{i}.wd1/x"] for i in range(7)) and "ok" not in state["workday:w0.wd1/x"]


def test_workday_board_that_keeps_failing_moves_to_the_back(repo, monkeypatch):
    monkeypatch.setattr(watch, "WORKDAY_MAX_429", 3)
    monkeypatch.setattr(watch, "WORKDAY_AFTER_429_S", 0)
    wd = [{"name": f"W{i}", "ats": "workday", "token": f"w{i}.wd1/x"} for i in range(5)]
    (repo / "companies.yaml").write_text(yaml.safe_dump({"companies": wd}))
    (repo / "state").mkdir(exist_ok=True)
    # w0 was read longest ago, but it 429s every time; it used to go first every run and block the rest
    (repo / "state/workday.json").write_text(json.dumps({"workday:w0.wd1/x": {"ok": "2026-12-01T00:00:00+00:00"},
        **{f"workday:w{i}.wd1/x": {"ok": f"2026-12-1{i}T00:00:00+00:00"} for i in range(1, 5)}}))
    calls = []

    def fetch(c):
        calls.append(c["token"])
        return (None, "HTTPError: 429") if c["token"] in ("w0.wd1/x", "w1.wd1/x", "w2.wd1/x") else ([], None)

    run(repo, fetch, env={})
    assert calls == ["w0.wd1/x", "w1.wd1/x", "w2.wd1/x"]  # three 429s in a row: stop
    calls.clear()
    run(repo, fetch, env={})
    assert calls[:2] == ["w3.wd1/x", "w4.wd1/x"]  # the untried boards now go first


# Zoho Recruit (fixture trimmed from AIVOX's public careers page)

def test_zoho_jobs_and_normalize():
    data = sources.zoho_jobs((FIX / "zoho.html").read_text())
    jobs = normalize({"name": "AIVOX", "ats": "zoho", "token": "aivox.zohorecruit.com"}, data)
    assert [j["location"] for j in jobs] == ["Remote", "Remote; India", "Johannesburg; Gauteng; South Africa"]
    assert jobs[0]["url"] == "https://aivox.zohorecruit.com/jobs/Careers/773269000001197056"
    assert [j["experience"] for j in jobs] == ["1-3 years", None, None]  # description text is not experience
    assert enrich(jobs[0])["level"] == "Entry"  # from "1-3 years", since the title says nothing
    assert sources.find_board("https://acme.zohorecruit.in/jobs/Careers") == ("zoho", "acme.zohorecruit.in")
    with pytest.raises(ValueError):
        sources.zoho_jobs("<html>no jobs</html>")


# Keka (fixture trimmed from Kickdrum's public careers job list)

def test_keka_jobs_and_normalize():
    calls = []
    page = '<script>fetch(\'/ats/documents/685d8736-d012-4881-b6b1-ae16b4745feb/careerportal/x.html\')</script>'
    orig = sources.get_json
    sources.get_json = lambda url: calls.append(url) or json.loads((FIX / "keka.json").read_text())
    try:
        raw = sources.keka_jobs("kickdrum", get=lambda url: page)
    finally:
        sources.get_json = orig
    assert calls == ["https://kickdrum.keka.com/careers/api/embedjobs/default/active/685d8736-d012-4881-b6b1-ae16b4745feb"]
    jobs = normalize({"name": "Kickdrum", "ats": "keka", "token": "kickdrum"}, raw)
    assert jobs[0]["url"] == "https://kickdrum.keka.com/careers/jobdetails/48089"
    assert jobs[0]["location"] == "Bengaluru; India" and jobs[0]["experience"] == "8-12 years"
    assert jobs[2]["location"] == "" and jobs[2]["experience"] is None  # no location; "Fresher" is not a range
    assert sources.find_board("https://kickdrum.keka.com/careers/jobdetails/13982") == ("keka", "kickdrum")
    assert sources.find_board("https://cdn.keka.com/careers/v/2026/") is None
    with pytest.raises(ValueError):
        sources.keka_jobs("acme", get=lambda url: "<html>nothing</html>")
    exp = [normalize({"name": "K", "ats": "keka", "token": "k"}, [{"id": 1, "experience": e}])[0]["experience"]
           for e in ("5+ Years", "4 to 5 years", "0–1 year", "12 - 16 Yrs", "Fresher")]
    assert exp == ["5+ years", "4 to 5 years", "0–1 years", "12 - 16 years", None]


# Telegram (fixture trimmed from the public web preview of t.me/s/offcampus_phodenge)

TG = {"name": "Off Campus Phodenge", "ats": "telegram", "token": "offcampus_phodenge"}


def test_telegram_posts_and_normalize():
    posts = sources.telegram_posts((FIX / "telegram.html").read_text())
    assert [p["id"] for p in posts] == [4215, 4233, 4235, 4236]
    jobs = {j["id"]: j for j in normalize(TG, posts)}
    sf = jobs["telegram:offcampus_phodenge:4233"]
    assert (sf["company"], sf["title"]) == ("Salesforce", "Software Engineer Intern")
    assert sf["url"].startswith("https://salesforce.wd12.myworkdayjobs.com/")  # the job board, not the WhatsApp promo
    assert sf["board"] == "workday:salesforce.wd12/External_Career_Site"
    assert sf["post"] == "https://t.me/offcampus_phodenge/4233" and sf["source"] == "telegram"
    pl = jobs["telegram:offcampus_phodenge:4236"]
    assert (pl["company"], pl["title"], pl["experience"]) == ("Pluang", "SDE 1", "0-1 years")
    assert "telegram:offcampus_phodenge:4235" not in jobs  # its only link is a bit.ly short link
    assert "telegram:offcampus_phodenge:4215" not in jobs  # a promotion with no job link


@pytest.mark.parametrize("links, apply", [
    (["https://superprofile.bio/vig/x", "https://www.instagram.com/acme"], None),
    (["https://jobsnet.in/acme-hiring", "https://lnkd.in/abc"], None),
    (["https://www.linkedin.com/company/acme", "https://docs.google.com/forms/d/e/abc/viewform"],
     "https://docs.google.com/forms/d/e/abc/viewform"),
    (["https://www.linkedin.com/safety/go/?url=https%3A%2F%2Facme.com%2Fcareers%2F42&trk=x"], "https://acme.com/careers/42"),
    (["https://www.linkedin.com/jobs/view/123/"], "https://www.linkedin.com/jobs/view/123/"),
])
def test_telegram_apply_link_skips_social_promo_and_blog_links(links, apply):
    assert sources.telegram_fields("Hiring: ML Engineer", links)["apply"] == apply


def test_telegram_text_plain_letters():
    page = ('<div class="tgme_widget_message_wrap"><div data-post="c/7"><div class="tgme_widget_message_text js-x" dir="auto">'
            '𝐖𝐞 𝐚𝐫𝐞 𝐡𝐢𝐫𝐢𝐧𝐠: AI Engineer</div><time datetime="2026-12-14T10:00:00+00:00"></time></div></div>')
    assert sources.telegram_posts(page)[0]["text"] == "We are hiring: AI Engineer"


@pytest.mark.parametrize("text, company, role, exp", [
    ("We're Hiring | Software Engineer Freshers | Capgemini\nmore", "Capgemini", "Software Engineer Freshers", None),
    ("Microsoft Hiring Applied Science Intern\nLocation: Bengaluru", "Microsoft", "Applied Science Intern", None),
    ("Hiring: Python Developer\nExperience: 6 months Internship", None, "Python Developer", None),
    ("🏢 Company: Acme\n💻 Role: ML Engineer\n💼 Experience: 2–4 Years", "Acme", "ML Engineer", "2–4 years"),
    ("WE'RE HIRING | AI ENGINEERS\nwith 6-8 Years of experience", None, "AI ENGINEERS", "6-8 years"),
])
def test_telegram_fields(text, company, role, exp):
    f = sources.telegram_fields(text, [])
    assert (f["company"], f["role"], f["experience"]) == (company, role, exp)


def test_telegram_run_keeps_posts_without_a_city_and_suggests_boards(repo):
    (repo / "companies.yaml").write_text(yaml.safe_dump({"companies": [GH, TG]}))
    posts = sources.telegram_posts((FIX / "telegram.html").read_text())
    ok = fixture_fetcher()
    run(repo, lambda c: (normalize(c, posts), None) if c["ats"] == "telegram" else ok(c), env={})
    data = json.loads((repo / "data/jobs.json").read_text())
    ids = {j["id"] for j in data["jobs"]}
    assert "telegram:offcampus_phodenge:4236" in ids  # Pluang names no city, still listed
    assert data["suggest"] == [{"board": "workday:salesforce.wd12/External_Career_Site",
                                "url": next(j["url"] for j in data["jobs"] if j["company"] == "Salesforce"),
                                "company": "Salesforce", "channel": "offcampus_phodenge"}]


def test_resolve_telegram_channel_only_from_its_own_url():
    assert sources.resolve({"url": "https://t.me/AiIndiaJobs"})["ats"] == "telegram"
    assert sources.resolve({"url": "https://t.me/s/AiIndiaJobs"})["token"] == "AiIndiaJobs"
    page = '<a href="https://t.me/acme_news">our channel</a> <a href="https://boards.greenhouse.io/acme">jobs</a>'
    assert sources.resolve({"url": "https://acme.com/careers"}, get=lambda u: page)["ats"] == "greenhouse"



def test_workday_partial_read_uses_saved_filter_and_stops_at_a_known_job(monkeypatch):
    posts = raw("workday")["jobPostings"] * 30  # three full pages
    calls = []

    def fake(url, body=None, **kw):
        calls.append(body)
        return {"total": len(posts), "jobPostings": posts[body["offset"]:body["offset"] + 20]}

    monkeypatch.setattr(sources, "get_json", fake)
    monkeypatch.setattr(sources.time, "sleep", lambda s: None)
    monkeypatch.setattr(sources, "WORKDAY_FACETS", {WD["token"]: {"locations": ["x"]}})
    known = {f"workday:{WD['token']}:JR2012342"}
    sources.fetch_workday({**WD, "known": known})
    assert len(calls) == 1 and calls[0]["appliedFacets"] == {"locations": ["x"]}  # no filter lookup, one page


def test_run_reads_workday_partially_between_full_reads(repo, monkeypatch):
    from datetime import datetime, timezone
    W = {"name": "W", "ats": "workday", "token": "w.wd1/x"}
    (repo / "companies.yaml").write_text(yaml.safe_dump({"companies": [W]}))
    old = {"id": "workday:w.wd1/x:1", "company": "W", "title": "ML Engineer", "location": "Bengaluru, India",
           "url": "https://w/1", "posted": None, "updated": None, "source": "workday", "experience": None}
    seen = []

    def fetch(c):
        seen.append(c.get("known"))
        return ([old] if len(seen) == 1 else [{**old, "id": "workday:w.wd1/x:2", "url": "https://w/2"}]), None

    run(repo, fetch, env={})  # first run: a full read
    state = json.loads((repo / "state/workday.json").read_text())["workday:w.wd1/x"]
    assert state["full"] <= datetime.now(timezone.utc).isoformat()
    stats = run(repo, fetch, env={})  # second run: partial, only the new job comes back
    assert seen == [None, {"workday:w.wd1/x:1"}]
    ids = {j["id"] for j in json.loads((repo / "data/jobs.json").read_text())["jobs"]}
    assert ids == {"workday:w.wd1/x:1", "workday:w.wd1/x:2"} and stats["new_matches"] == 1
    assert json.loads((repo / "state/seen.json").read_text())["workday:w.wd1/x"] == ["workday:w.wd1/x:1", "workday:w.wd1/x:2"]


# Himalayas (fixture trimmed from its public search API)

def test_himalayas_jobs_and_normalize():
    data = raw("himalayas")
    urls = []

    def get(url):
        urls.append(url)
        return data if "page=1" in url and "q=AI" in url else {"jobs": data["jobs"][:1]}

    got = sources.himalayas_jobs("AI engineer, LLM", get=get)
    assert len(got) == 3 and urls[0].startswith("https://himalayas.app/jobs/api/search?country=IN&sort=recent&page=1&q=AI%20engineer")
    jobs = normalize({"name": "Himalayas", "ats": "himalayas", "token": "AI engineer"}, got)
    assert jobs[0]["location"] == "Remote; Worldwide" and jobs[0]["url"] == data["jobs"][0]["applicationLink"]
    assert jobs[0]["via"] == data["jobs"][0]["guid"] and jobs[0]["company"] == data["jobs"][0]["companyName"]
    assert jobs[2]["location"] == "Remote; India and 3 other countries"
    assert jobs[0]["posted"].startswith("20")


def test_add_company_goes_into_companies_not_into_not_suggested(repo):
    (repo / "companies.yaml").write_text("not_suggested:\n  - greenhouse:x  # 404\n\ncompanies:\n  - {name: A, ats: lever, token: a}\n")
    add_company(repo, "https://t.me/AiIndiaJobs", "AI Jobs")
    cfg = yaml.safe_load((repo / "companies.yaml").read_text())
    assert cfg["not_suggested"] == ["greenhouse:x"] and cfg["companies"][-1]["token"] == "AiIndiaJobs"


# Experience and fit

@pytest.mark.parametrize("text,years", [
    ("We need 3+ years of Python experience.", "3+ years"), ("Experience: 2-4 years", "2-4 years"),
    ("Minimum 4 to 6 years of relevant work experience", "4-6 years"), ("5 years’ experience in backend", "5 years"),
    ("<li>7+ years of hands-on software engineering experience</li>", "7+ years"),
    ("Founded 10 years ago, we build tools.", None), ("", None),
])
def test_years_in_description(text, years):
    assert sources.years_in(sources._plain(text)) == years


def test_description_gives_experience_and_is_dropped_before_saving(filters):
    raw = {"jobs": [{"id": 1, "title": "Backend Engineer", "location": {"name": "Bengaluru, India"}, "absolute_url": "u",
                     "content": "&lt;p&gt;3+ years of experience with Python, FastAPI and Kafka&lt;/p&gt;"}]}
    j = normalize({"name": "X", "ats": "greenhouse", "token": "x"}, raw)[0]
    assert j["experience"] == "3+ years" and "FastAPI" in j["desc"]
    e = enrich(j, filters)
    assert "desc" not in e and {"python", "fastapi", "kafka"} <= set(e["skills"]) and e["fit"] > 0


def test_years_cap_hides_senior_postings_but_keeps_unstated(filters):
    assert filters["max_years"] == 4
    ok = {**job("AI Engineer"), "experience": "2-4 years"}
    too_many = {**job("AI Engineer"), "experience": "5+ years"}
    assert matches(ok, filters) and not matches(too_many, filters) and matches(job("AI Engineer"), filters)


def test_fit_ranks_stack_and_years_above_avoided_stacks(filters):
    good = enrich({**job("GenAI Backend Engineer"), "experience": "3 years", "desc": "Python, LangChain, RAG, AWS"}, filters)
    java = enrich({**job("Java Backend Engineer"), "desc": "Java, Spring"}, filters)
    senior = enrich(job("Senior Backend Engineer"), filters)
    assert good["fit"] > senior["fit"] > java["fit"]
    assert good["skills"] == ["python", "langchain", "rag", "aws"]


@pytest.mark.parametrize("title,ok", [
    ("Software Engineer", True), ("SDE-2", True), ("Python Developer", True), ("Full Stack Developer", True),
    (".NET Developer", False), ("C++ Developer", True), ("Software Development Engineer - II, iOS", False),
    ("Junior Software Engineer – System QA", False), ("Sr Java Microservices Developer", False),
])
def test_plain_software_titles_in_off_profile_stacks_out(filters, title, ok):
    assert title_ok_(title, filters) is ok


def title_ok_(title, f):
    from job_watch.watch import title_ok
    return title_ok({"title": title}, f)


# Telegram alerts: only top, fresh new matches

def test_alert_worthy_needs_fit_and_freshness(filters):
    from datetime import datetime, timezone
    from job_watch.watch import alert_worthy
    now = datetime(2026, 12, 15, 12, tzinfo=timezone.utc)
    good = {"fit": 10, "posted": "2026-12-15T06:00:00+00:00"}
    assert alert_worthy(good, filters, now)
    assert not alert_worthy({**good, "fit": 4}, filters, now)
    assert not alert_worthy({**good, "posted": "2026-12-13T06:00:00+00:00"}, filters, now)
    assert alert_worthy({**good, "posted": "2026-12-15"}, filters, now)  # Workday gives only a date
    assert not alert_worthy({"fit": 10}, filters, now)


def test_run_sends_only_alert_worthy_matches(repo, monkeypatch):
    sent = []
    monkeypatch.setattr(watch, "send_telegram", lambda jobs, *a, **k: sent.append((jobs, k.get("header"))))
    env = {"TELEGRAM_BOT_TOKEN": "t", "TELEGRAM_CHAT_ID": "c"}
    run(repo, fixture_fetcher(), env=env)
    now = watch.datetime.now(watch.timezone.utc).isoformat()
    fresh = {**job("GenAI Backend Engineer, Python", "Bengaluru, India", id="greenhouse:anthropic:50"), "posted": now,
             "desc": "Python, LangChain, RAG, FastAPI"}
    stale = {**fresh, "id": "greenhouse:anthropic:51", "title": "AI Engineer", "posted": "2020-01-01T00:00:00+00:00"}
    run(repo, fixture_fetcher({"anthropic": [fresh, stale]}), env=env)
    assert [[j["id"] for j in jobs] for jobs, _ in sent] == [["greenhouse:anthropic:50"]]
    sent.clear()
    run(repo, fixture_fetcher({"anthropic": [fresh, stale]}), env={**env, "ALERT_TEST": "true"})
    assert len(sent) == 1 and sent[0][1].startswith("job-watch alerts work")


# Workable (shape of its public careers widget API)

def test_workable_normalize_and_board_link():
    raw = {"jobs": [{"shortcode": "AB12", "title": "Backend Engineer", "url": "https://apply.workable.com/j/AB12",
                     "published_on": "2026-12-04", "telecommuting": "False",
                     "locations": [{"city": "Bengaluru", "region": "Karnataka", "country": "India"}],
                     "description": "<p>𝟯+ 𝘆𝗲𝗮𝗿𝘀 of experience with Python</p>"}]}
    j = normalize({"name": "W", "ats": "workable", "token": "w-1"}, raw)[0]
    assert j["id"] == "workable:w-1:AB12" and j["location"] == "Bengaluru; Karnataka; India"
    assert j["experience"] == "3+ years" and j["posted"].startswith("2026-12-04")
    assert sources.find_board("https://apply.workable.com/weekday-1/") == ("workable", "weekday-1")
    assert sources.find_board("https://apply.workable.com/j/AB12") is None


def test_never_tried_workday_board_goes_before_partial_reads(repo, monkeypatch):
    monkeypatch.setattr(watch, "WORKDAY_AFTER_429_S", 0)
    wd = [{"name": f"W{i}", "ats": "workday", "token": f"w{i}.wd1/x"} for i in range(3)]
    (repo / "companies.yaml").write_text(yaml.safe_dump({"companies": wd}))
    (repo / "state").mkdir(exist_ok=True)
    recent = watch.datetime.now(watch.timezone.utc).isoformat(timespec="seconds")
    # w0 and w1 were read fully today (cheap partial reads); w2 is new
    (repo / "state/workday.json").write_text(json.dumps({f"workday:w{i}.wd1/x": {"ok": recent, "full": recent, "tried": recent}
                                                         for i in range(2)}))
    (repo / "state/seen.json").write_text(json.dumps({f"workday:w{i}.wd1/x": ["x"] for i in range(2)}))
    calls = []
    run(repo, lambda c: (calls.append(c["token"]), ([], None))[1], env={})
    assert calls[0] == "w2.wd1/x"


def test_workday_tries_only_a_few_boards_a_run(repo, monkeypatch):
    monkeypatch.setattr(watch, "WORKDAY_PER_RUN", 2)
    wd = [{"name": f"W{i}", "ats": "workday", "token": f"w{i}.wd1/x"} for i in range(4)]
    (repo / "companies.yaml").write_text(yaml.safe_dump({"companies": wd}))
    calls = []
    fetch = lambda c: (calls.append(c["token"]), ([], None))[1]
    run(repo, fetch, env={})
    first = list(calls)
    calls.clear()
    run(repo, fetch, env={})
    assert len(first) == 2 and len(calls) == 2 and not set(first) & set(calls)  # the next run takes the others
