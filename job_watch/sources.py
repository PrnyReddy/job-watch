"""Fetch public job boards and normalize every posting to one schema.

Only official, unauthenticated job-board endpoints are used:
  Greenhouse  https://docs.greenhouse.io/job-board.html
  Lever       https://github.com/lever/postings-api
  Ashby       https://developers.ashbyhq.com/docs/public-job-posting-api
  SmartRecruiters  https://developers.smartrecruiters.com/docs/posting-api
  Recruitee   https://docs.recruitee.com/reference/offers
"""

import gzip
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

USER_AGENT = "job-watch/0.1 (+https://github.com/PrnyReddy/job-watch)"

URLS = {
    "greenhouse": "https://boards-api.greenhouse.io/v1/boards/{token}/jobs",
    "lever": "https://api.lever.co/v0/postings/{token}?mode=json",
    "lever_eu": "https://api.eu.lever.co/v0/postings/{token}?mode=json",
    "ashby": "https://api.ashbyhq.com/posting-api/job-board/{token}?includeCompensation=false",
    "smartrecruiters": "https://api.smartrecruiters.com/v1/companies/{token}/postings?limit=100&offset={offset}",
    "recruitee": "https://{token}.recruitee.com/api/offers/",
}


def get_json(url, timeout=30, retries=1):
    """GET a JSON document. One retry, with backoff, on 429 and 5xx."""
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept-Encoding": "gzip"})
    for attempt in range(retries + 1):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                body = resp.read()
                if resp.headers.get("Content-Encoding") == "gzip":
                    body = gzip.decompress(body)
                return json.loads(body)
        except urllib.error.HTTPError as e:
            if attempt < retries and (e.code == 429 or e.code >= 500):
                time.sleep(min(int(e.headers.get("Retry-After") or 5), 60))
                continue
            raise


def _iso(value):
    """Greenhouse and Ashby send ISO strings, Lever sends epoch milliseconds."""
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(value / 1000, timezone.utc).isoformat(timespec="seconds")
    return value


def _join(*parts):
    seen = []
    for p in parts:
        if p and p not in seen:
            seen.append(p)
    return "; ".join(seen)


def normalize(company, raw):
    """Turn one board's raw response into a list of jobs in the shared schema."""
    ats, token, name = company["ats"], company["token"], company["name"]

    def job(job_id, title, location, url, posted, updated):
        return {
            "id": f"{ats}:{token}:{job_id}",
            "company": name,
            "title": (title or "").strip(),
            "location": location,
            "url": url,
            "posted": _iso(posted),
            "updated": _iso(updated),
            "source": ats,
        }

    if ats == "greenhouse":
        return [
            job(j["id"], j["title"], (j.get("location") or {}).get("name", ""), j["absolute_url"],
                j.get("first_published"), j.get("updated_at"))
            for j in raw["jobs"]
        ]
    if ats in ("lever", "lever_eu"):
        out = []
        for j in raw:
            cats = j.get("categories") or {}
            country = "India" if j.get("country") == "IN" else ""
            loc = _join(cats.get("location"), *(cats.get("allLocations") or []), country)
            out.append(job(j["id"], j.get("text"), loc, j["hostedUrl"], j.get("createdAt"), None))
        return out
    if ats == "ashby":
        out = []
        for j in raw["jobs"]:
            if j.get("isListed") is False:  # Ashby: unlisted jobs are for direct links only
                continue
            country = (((j.get("address") or {}).get("postalAddress") or {}).get("addressCountry")) or ""
            secondary = [s.get("location") for s in j.get("secondaryLocations") or []]
            loc = _join(j.get("location"), *secondary, country)
            out.append(job(j["id"], j.get("title"), loc, j["jobUrl"], j.get("publishedAt"), None))
        return out
    if ats == "smartrecruiters":
        out = []
        for j in raw["content"]:
            loc = j.get("location") or {}
            full = re.sub(r"(,\s*)+", ", ", loc.get("fullLocation") or "")  # "Hyderabad, , India"
            country = "India" if loc.get("country") == "in" and "india" not in full.lower() else ""
            remote = "Remote" if loc.get("remote") else ""
            url = f"https://jobs.smartrecruiters.com/{token}/{j['id']}"
            out.append(job(j["id"], j.get("name"), _join(full, country, remote), url,
                           j.get("releasedDate"), None))
        return out
    if ats == "recruitee":
        out = []
        for j in raw["offers"]:
            others = [x for l in j.get("locations") or [] for x in (l.get("name"), l.get("country"))]
            loc = _join(j.get("location"), j.get("city"), j.get("country"), *others)
            out.append(job(j["id"], j.get("title"), loc, j.get("careers_url"), j.get("published_at"), j.get("updated_at")))
        return out
    raise ValueError(f"unknown ats {ats!r}")


def fetch(company):
    url = URLS[company["ats"]]
    if company["ats"] != "smartrecruiters":
        return normalize(company, get_json(url.format(token=company["token"])))
    content, offset = [], 0
    while True:  # SmartRecruiters pages at 100 postings
        page = get_json(url.format(token=company["token"], offset=offset))
        content += page["content"]
        offset += page["limit"]
        if not page["content"] or offset >= page["totalFound"]:
            return normalize(company, {"content": content})


# A careers URL, or the HTML of a careers page that embeds or links its job board, names the board.
BOARD_PATTERNS = [
    (r"greenhouse\.io/embed/job_board(?:/js)?\?for=([\w-]+)", "greenhouse"),
    (r"boards-api\.greenhouse\.io/v1/boards/([\w-]+)", "greenhouse"),
    (r"(?:job-)?boards(?:\.eu)?\.greenhouse\.io/(?!embed\b)([\w-]+)", "greenhouse"),
    (r"jobs\.eu\.lever\.co/([\w-]+)", "lever_eu"),
    (r"jobs\.lever\.co/([\w-]+)", "lever"),
    (r"jobs\.ashbyhq\.com/([\w.%-]+)", "ashby"),
    (r"(?:jobs|careers)\.smartrecruiters\.com/([\w-]+)", "smartrecruiters"),
    (r"//(?!www\.|app\.|api\.)([\w-]+)\.recruitee\.com", "recruitee"),
]


def find_board(text):
    """First supported job board named in a URL or page. None if there is none."""
    for pattern, ats in BOARD_PATTERNS:
        if m := re.search(pattern, text):
            return ats, m.group(1)
    return None


def get_text(url, timeout=30):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept-Encoding": "gzip"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        body = resp.read()
        if resp.headers.get("Content-Encoding") == "gzip":
            body = gzip.decompress(body)
        return body.decode("utf-8", "replace")


def domain_slug(url):
    """careers.swiggy.com -> swiggy, www.example.co.in -> example."""
    labels = urllib.parse.urlsplit(url).hostname.split(".")
    if len(labels) > 2 and labels[-2] in ("co", "com", "org", "net", "ac"):
        labels = labels[:-1]
    return labels[-2] if len(labels) > 1 else labels[0]


def resolve(entry, get=get_text, fetcher=None):
    """Fill in ats and token for an entry that gives only a careers page url.

    Tries, in order: the url itself, the job-board links in the page's HTML, then the domain name
    as a board name on each supported ATS's official API (the first one with open jobs wins).
    """
    if entry.get("ats"):
        return entry
    url = entry["url"]
    found = find_board(url)
    if not found:
        try:
            found = find_board(get(url))
        except Exception:
            found = None  # bot walls and JS-only pages are common; fall through to the domain guess
    if not found:
        slug = domain_slug(url)
        for ats in ("greenhouse", "lever", "ashby", "smartrecruiters", "recruitee"):
            try:
                if (fetcher or fetch)({"ats": ats, "token": slug, "name": slug}):
                    found = ats, slug
                    break
            except Exception:
                continue
    if not found:
        raise ValueError("no supported job board (Greenhouse, Lever, Ashby, SmartRecruiters, Recruitee) found")
    ats, token = found
    return {**entry, "ats": ats, "token": token, "name": entry.get("name") or token}
