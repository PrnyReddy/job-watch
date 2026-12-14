"""Fetch public job boards and normalize every posting to one schema.

Only official, unauthenticated job-board endpoints are used:
  Greenhouse  https://docs.greenhouse.io/job-board.html
  Lever       https://github.com/lever/postings-api
  Ashby       https://developers.ashbyhq.com/docs/public-job-posting-api
"""

import gzip
import json
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

USER_AGENT = "job-watch/0.1 (+https://github.com/PrnyReddy/job-watch)"

URLS = {
    "greenhouse": "https://boards-api.greenhouse.io/v1/boards/{token}/jobs",
    "lever": "https://api.lever.co/v0/postings/{token}?mode=json",
    "lever_eu": "https://api.eu.lever.co/v0/postings/{token}?mode=json",
    "ashby": "https://api.ashbyhq.com/posting-api/job-board/{token}?includeCompensation=false",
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
    raise ValueError(f"unknown ats {ats!r}")


def fetch(company):
    return normalize(company, get_json(URLS[company["ats"]].format(token=company["token"])))
