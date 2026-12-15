"""Fetch public job boards and normalize every posting to one schema.

Only official, unauthenticated job-board endpoints are used:
  Greenhouse  https://docs.greenhouse.io/job-board.html
  Lever       https://github.com/lever/postings-api
  Ashby       https://developers.ashbyhq.com/docs/public-job-posting-api
  SmartRecruiters  https://developers.smartrecruiters.com/docs/posting-api
  Recruitee   https://docs.recruitee.com/reference/offers
  Zoho Recruit  the job list embedded in the company's public careers page (robots.txt allows /jobs/).
  Workday     no public docs: the same JSON endpoint that the company's own myworkdayjobs.com careers
              site calls, which its robots.txt does not disallow. Fetched politely, India only.
  Keka        the public job list each company's {company}.keka.com/careers page loads.
  Workable    https://apply.workable.com/api/v1/widget/accounts/<account> (the public careers widget).
              Workable throttles callers that ask for many accounts that do not exist: add known accounts only.
  Himalayas   its free public search API, https://himalayas.app/api (no key), for remote jobs open to India.
              Its terms: apply links unchanged, and a visible link to the job on Himalayas.
  Telegram    a public channel's web preview, t.me/s/{channel}, which anyone can open without logging in.
              Each post becomes a job; its company, role, location and experience are read from the text.
"""

import gzip
import html
import json
import re
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

USER_AGENT = "job-watch/0.1 (+https://github.com/PrnyReddy/job-watch)"

URLS = {
    "greenhouse": "https://boards-api.greenhouse.io/v1/boards/{token}/jobs?content=true",
    "lever": "https://api.lever.co/v0/postings/{token}?mode=json",
    "lever_eu": "https://api.eu.lever.co/v0/postings/{token}?mode=json",
    "ashby": "https://api.ashbyhq.com/posting-api/job-board/{token}?includeCompensation=false",
    "smartrecruiters": "https://api.smartrecruiters.com/v1/companies/{token}/postings?limit=100&offset={offset}",
    "recruitee": "https://{token}.recruitee.com/api/offers/",
    "workable": "https://apply.workable.com/api/v1/widget/accounts/{token}?details=true",
}


def get_json(url, timeout=30, retries=1, body=None):
    """GET (or POST, with a JSON body) a JSON document. One retry, with backoff, on 429 and 5xx."""
    headers = {"User-Agent": USER_AGENT, "Accept-Encoding": "gzip", "Accept": "application/json"}
    data = None
    if body is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(body).encode()
    req = urllib.request.Request(url, data=data, headers=headers)
    for attempt in range(retries + 1):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                body = resp.read()
                if resp.headers.get("Content-Encoding") == "gzip":
                    body = gzip.decompress(body)
                return json.loads(body)
        except urllib.error.HTTPError as e:
            if attempt < retries and (e.code == 429 or e.code >= 500):
                time.sleep(min(int(e.headers.get("Retry-After") or 5 * 2 ** attempt), 60))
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

    def job(job_id, title, location, url, posted, updated, experience=None, desc=None):
        desc = _plain(desc)
        return {
            "id": f"{ats}:{token}:{job_id}",
            "company": name,
            "title": (title or "").strip(),
            "location": location,
            "url": url,
            "posted": _iso(posted),
            "updated": _iso(updated),
            "source": ats,
            "experience": experience or years_in(desc),
            **({"desc": desc[:8000]} if desc else {}),  # for the run's fit score only; watch drops it before saving
        }

    if ats == "greenhouse":
        return [
            job(j["id"], j["title"], (j.get("location") or {}).get("name", ""), j["absolute_url"],
                j.get("first_published"), j.get("updated_at"), None, html.unescape(j.get("content") or ""))
            for j in raw["jobs"]
        ]
    if ats in ("lever", "lever_eu"):
        out = []
        for j in raw:
            cats = j.get("categories") or {}
            country = "India" if j.get("country") == "IN" else ""
            loc = _join(cats.get("location"), *(cats.get("allLocations") or []), country)
            lists = " ".join(f"{l.get('text', '')} {l.get('content', '')}" for l in j.get("lists") or [])
            out.append(job(j["id"], j.get("text"), loc, j["hostedUrl"], j.get("createdAt"), None, None,
                           f"{j.get('descriptionPlain') or ''} {lists} {j.get('additionalPlain') or ''}"))
        return out
    if ats == "ashby":
        out = []
        for j in raw["jobs"]:
            if j.get("isListed") is False:  # Ashby: unlisted jobs are for direct links only
                continue
            country = (((j.get("address") or {}).get("postalAddress") or {}).get("addressCountry")) or ""
            secondary = [s.get("location") for s in j.get("secondaryLocations") or []]
            loc = _join(j.get("location"), *secondary, country)
            out.append(job(j["id"], j.get("title"), loc, j["jobUrl"], j.get("publishedAt"), None, None, j.get("descriptionPlain")))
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
            out.append(job(j["id"], j.get("title"), loc, j.get("careers_url"), j.get("published_at"), j.get("updated_at"), None,
                           f"{j.get('description') or ''} {j.get('requirements') or ''}"))
        return out
    if ats == "zoho":
        out = []
        for j in raw:
            title = j.get("Posting_Title") or ""
            loc = _join(j.get("City"), j.get("State"), j.get("Country"), "Remote" if j.get("Remote_Job") else "")
            if re.search(r"\bindia\b", title, re.I) and "india" not in loc.lower():
                loc = _join(loc, "India")  # Zoho remote jobs often name the country only in the title
            out.append(job(j["id"], title, loc, f"https://{token}/jobs/Careers/{j['id']}", j.get("Date_Opened"), None,
                           exp if (exp := (j.get("Work_Experience") or "").strip()) and re.fullmatch(r"[\d\s+\-–to]+(years?|yrs?)?", exp, re.I) else None))
        return out
    if ats == "keka":
        out = []
        for j in raw:
            loc = _join(*[x for l in j.get("jobLocations") or [] for x in (l.get("city"), l.get("countryName"))])
            # "4-6", "5+ Years", "4 to 5 years", "0–1 year"; anything else ("Fresher") is left out
            m = re.fullmatch(r"(\d+\s*(?:[-–]|to)\s*\d+|\d+\+?)\s*(?:years?|yrs?)?", (j.get("experience") or "").strip(), re.I)
            out.append(job(j["id"], j.get("title"), loc, f"https://{token}.keka.com/careers/jobdetails/{j['id']}",
                           j.get("publishedOn"), None, f"{m.group(1)} years" if m else None))
        return out
    if ats == "telegram":
        out = []
        for p in raw:
            f = telegram_fields(p["text"], p["links"])
            if not f["apply"]:
                continue  # chatter, promotions, or a job only reachable through a blog or a paywalled link page
            url = f["apply"]
            out.append({**job(p["id"], f["role"], f["location"], url, p["date"], None, f["experience"]),
                        "company": f["company"] or name, "channel": token, "text": p["text"][:1500],
                        "post": f"https://t.me/{token}/{p['id']}", "board": f["board"]})
        return out
    if ats == "workable":
        out = []
        for j in raw["jobs"]:
            places = [_join(l.get("city"), l.get("region"), l.get("country")) for l in j.get("locations") or []]
            loc = _join(*(places or [_join(j.get("city"), j.get("state"), j.get("country"))]),
                        "Remote" if str(j.get("telecommuting")).lower() == "true" else "")
            out.append(job(j["shortcode"], j.get("title"), loc, j.get("url") or j.get("shortlink"),
                           j.get("published_on") or j.get("created_at"), None, None, j.get("description")))
        return out
    if ats == "himalayas":
        out = []
        for j in raw:
            places = j.get("locationRestrictions") or []
            # A job open to 80 countries lists them all; India is what matters here.
            where = ("India and %d other countries" % (len(places) - 1) if len(places) > 3 and "India" in places
                     else "; ".join(places) or "Worldwide")
            posted = datetime.fromtimestamp(int(j["pubDate"]), timezone.utc).isoformat(timespec="seconds") if j.get("pubDate") else None
            out.append({**job(j["guid"].split("/companies/")[-1], j.get("title"), f"Remote; {where}", j["applicationLink"],
                              posted, None, None, j.get("description")), "company": j.get("companyName") or name, "via": j["guid"]})
        return out
    if ats == "workday":
        host, site = _workday(token)
        today = datetime.now(timezone.utc).date()
        # Workday writes "3 Locations" for multi-site jobs; a board fetched with its India filter is all India.
        def loc(text):
            return _join(text, "India") if raw.get("india") and "india" not in (text or "").lower() else text or ""
        return [job(j["externalPath"].rsplit("_", 1)[-1] if "_" in j["externalPath"] else j["externalPath"],
                    j.get("title"), loc(j.get("locationsText")), f"https://{host}/{site}{j['externalPath']}",
                    _workday_posted(j.get("postedOn"), today), None)
                for j in raw["jobPostings"] if j.get("externalPath")]
    raise ValueError(f"unknown ats {ats!r}")


def _workday(token):
    """'nvidia.wd5/NVIDIAExternalCareerSite' -> ('nvidia.wd5.myworkdayjobs.com', 'NVIDIAExternalCareerSite')."""
    tenant_dc, site = token.split("/", 1)
    return f"{tenant_dc}.myworkdayjobs.com", site


def _workday_posted(text, today):
    """Workday only says "Posted Today", "Posted 3 Days Ago" or "Posted 30+ Days Ago"."""
    if not text:
        return None
    t = text.lower()
    days = 0 if "today" in t else 1 if "yesterday" in t else int(m.group(1)) if (m := re.search(r"(\d+)", t)) else None
    return None if days is None else (today - timedelta(days=days)).isoformat()


INDIA = re.compile(r"\b(india|ind|bangalore|bengaluru|hyderabad|pune|mumbai|chennai|gurgaon|gurugram|noida|delhi|"
                   r"karnataka|kolkata|ahmedabad|kochi)\b", re.I)


def _facet_values(facets, parent=None):
    """Flatten Workday's nested facets to (parameter, value) pairs."""
    for f in facets or []:
        for v in f.get("values") or []:
            if "facetParameter" in v:
                yield from _facet_values([v])
            else:
                yield f["facetParameter"], v


def _india_facet(facets):
    """The filter that limits a Workday board to India: its country value if it has one, else every
    location value in India. Returns {parameter: [ids]}, or {} if the board has neither."""
    values = list(_facet_values(facets))
    for param, v in values:
        if v.get("descriptor") == "India":
            return {param: [v["id"]]}
    by_param = {}
    for param, v in values:
        if "location" in param.lower() and INDIA.search(v.get("descriptor") or ""):
            by_param.setdefault(param, []).append(v["id"])
    if not by_param:
        return {}
    param = max(by_param, key=lambda p: len(by_param[p]))
    return {param: by_param[param]}


# Each board's India filter, by token. run() loads and saves it with its state, so the request that discovers
# a board's filters is made once, not every run.
WORKDAY_FACETS = {}


# Workday lists newest first. A read stops after this many pages (the newest 200 India jobs): older postings matter
# least, and a big board's full read (Amgen: 34 pages) used to hit a 429 partway and lose everything.
WORKDAY_MAX_PAGES = 10


def fetch_workday(company, max_pages=None):
    max_pages = max_pages or WORKDAY_MAX_PAGES
    """Workday pages at 20 postings, newest first. Ask for India only when the tenant has an India filter.

    With company["known"] (the job ids seen before), stop at the first page that holds a known job: the rest
    were seen already. A board then costs one request a run instead of one per 20 jobs.

    shortcut: India is hardcoded and pages are capped at 100 (2,000 postings); make the country a
    per-company option if you watch Workday boards elsewhere.
    """
    host, site = _workday(company["token"])
    tenant, token, known = host.split(".")[0], company["token"], company.get("known")
    url = f"https://{host}/wday/cxs/{tenant}/{site}/jobs"
    if token not in WORKDAY_FACETS:
        first = get_json(url, retries=1, body={"appliedFacets": {}, "limit": 20, "offset": 0, "searchText": ""})
        WORKDAY_FACETS[token] = _india_facet(first.get("facets"))
        time.sleep(1)
    facets = WORKDAY_FACETS[token]
    jobs, total, offset = [], None, 0
    for _ in range(max_pages):
        if offset:
            time.sleep(1)
        page = get_json(url, retries=1, body={"appliedFacets": facets, "limit": 20, "offset": offset, "searchText": ""})
        total = total or page.get("total") or 0  # later pages may report total 0
        got = normalize(company, {"jobPostings": page.get("jobPostings") or [], "india": bool(facets)})
        jobs += got
        offset += 20
        if not got or offset >= total or (known and any(j["id"] in known for j in got)):
            break
    return jobs


def zoho_jobs(page):
    """Zoho Recruit careers pages carry their job list as JSON in <input type="hidden" id="jobs" value="...">."""
    tag = re.search(r'<input\b[^>]*\bid="jobs"[^>]*>', page)
    value = tag and re.search(r'\bvalue="([^"]*)"', tag.group(0))
    if not value:
        raise ValueError("no job list on this Zoho Recruit page")
    return json.loads(html.unescape(value.group(1)))


def keka_jobs(subdomain, get=None):
    """Keka careers pages load their jobs from a public JSON list keyed by the company id in the page."""
    page = (get or get_text)(f"https://{subdomain}.keka.com/careers/")
    m = re.search(r"/ats/documents/([0-9a-f-]{36})/", page)
    if not m:
        raise ValueError("no Keka careers portal on this page")
    # shortcut: only the "default" portal is read; a company with a named portal would show 0 jobs. Read
    # khConfig.portalName from the page if one turns up.
    return get_json(f"https://{subdomain}.keka.com/careers/api/embedjobs/default/active/{m.group(1)}")


TELEGRAM_POST = re.compile(r'data-post="[\w]+/(\d+)"')


def telegram_posts(page):
    """The posts on a t.me/s/{channel} page: [{id, date, text, links}], oldest first."""
    posts = []
    for chunk in page.split('class="tgme_widget_message_wrap')[1:]:
        m, date = TELEGRAM_POST.search(chunk), re.search(r'<time datetime="([^"]+)"', chunk)
        body = re.search(r'<div class="tgme_widget_message_text[^"]*"[^>]*>(.*?)</div>', chunk, re.S)
        if not (m and date and body):
            continue  # a photo or a poll with no text
        links = [html.unescape(u) for u in re.findall(r'href="(https?://[^"]+)"', body.group(1))]
        text = re.sub(r"<br\s*/?>", "\n", body.group(1))
        # NFKC turns the "𝐁𝐨𝐥𝐝" letters channels like into plain ones, so filters and search can read them.
        text = unicodedata.normalize("NFKC", html.unescape(re.sub(r"<[^>]+>", "", text))).strip()
        posts.append({"id": int(m.group(1)), "date": date.group(1), "text": text, "links": links})
    return posts


def _field(text, names):
    """The value after "Role:" or "📌 Role -" on a line of its own."""
    m = re.search(rf"^\W*(?:{names})\s*(?:name|required)?\s*[:\-–]\s*(.+)$", text, re.I | re.M)
    return m and m.group(1).strip(" *_")


# Links that never lead to a job: social sites, channel promos, link-in-bio pages, link shorteners that hide
# where they go, and ad-heavy job blogs that sit between you and the company's own page.
NOT_JOB_LINKS = re.compile(
    r"//([\w-]+\.)?(t\.me|telegram\.(me|org)|whatsapp\.com|chat\.whatsapp\.com|instagram\.com|youtube\.com|youtu\.be|"
    r"twitter\.com|x\.com|facebook\.com|fb\.me|threads\.net|discord\.(gg|com)|superprofile\.bio|linktr\.ee|"
    r"topmate\.io|bit\.ly|rebrand\.ly|tinyurl\.com|cutt\.ly|shorturl\.at|lnkd\.in|artha\.link|jobsnet\.in|"
    r"foundthejob\.com|freshershunt\.in|frontlinesmedia\.in|telegram\.dog|wa\.me|zoom\.us|meet\.google\.com|"
    r"teams\.microsoft\.com|docs\.google\.com/(?!forms))(/|$)"
    r"|linkedin\.com/(?!jobs/)", re.I)


def _unwrap(url):
    """LinkedIn's "safety/go" redirect carries the real link in its url parameter."""
    if "linkedin.com/safety/go" in url:
        return urllib.parse.parse_qs(urllib.parse.urlsplit(url).query).get("url", [url])[0]
    return url


YEARS = re.compile(r"\b(\d{1,2}\s*(?:[-–]|to)\s*\d{1,2}|\d{1,2}\+?)\s*(?:years?|yrs?)\b", re.I)
# In a job description, a year count only counts when it is about experience: "3+ years of Python experience",
# "Experience: 2-4 years". "Founded 10 years ago" is not.
_N = r"(\d{1,2}\s*\+?\s*(?:(?:[-–]|to)\s*\d{1,2}\s*\+?)?)\s*(?:years?|yrs?)"
EXPERIENCE = re.compile(rf"\b{_N}(?:['’]s?)?\s+(?:of\s+)?(?:[\w/.+#,-]+\s+){{0,5}}?(?:experience|exp\b)"
                        rf"|\bexperience\s*(?:of|:|-|–|required:?)?\s*(?:minimum\s+|at least\s+)?{_N}\b", re.I)


def _plain(text):
    """HTML or plain text -> one line of plain text."""
    if not text:
        return ""
    text = unicodedata.normalize("NFKC", html.unescape(re.sub(r"<[^>]+>", " ", text)))  # "𝟯+ 𝘆𝗲𝗮𝗿𝘀" -> "3+ years"
    return re.sub(r"\s+", " ", text).strip()


def years_in(text):
    """The years of experience a description asks for, as "3+ years" or "2-4 years", or None.
    shortcut: the first mention wins, so "3+ years required, 5+ preferred" reads as 3+; good enough for a filter."""
    m = EXPERIENCE.search(text or "")
    if not m:
        return None
    n = re.sub(r"\s+", "", m.group(1) or m.group(2)).replace("to", "-").replace("–", "-")
    return f"{n} years" if int(re.match(r"\d+", n).group()) <= 20 else None


def telegram_fields(text, links):
    """Read company, role, location, experience and the apply link from a free-form channel post."""
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    first = lines[0] if lines else ""
    company = _field(text, "company|organi[sz]ation|employer")
    role = _field(text, "role|job role|position|designation|job title|title|profile|post")
    # "We're hiring | Role | Company", "Hiring: Role", "Acme is hiring for an SDE 1 role"
    if m := re.search(r"^\W*(?:(?:we['’]?re|we are|now|urgent(?:ly)?)\s+)?hiring\b\W*(.+)$", first, re.I):
        parts = [x.strip(" |–-") for x in re.split(r"\s[|–]\s|\|", m.group(1)) if x.strip(" |–-")]
        role = role or (parts[0] if parts else None)
        company = company or (parts[1] if len(parts) > 1 else None)
    elif m := re.search(r"^\W*(.+?)\s+(?:(?:is|are)\s+)?hiring\b(?:\s+for\b)?(?:\s+an?\b)?\s*(.*?)(?:\s+roles?)?\W*$", first, re.I):
        company, role = company or m.group(1), role or m.group(2)
    role = re.sub(r"\s+", " ", re.sub(r"^\W+|\W+$", "", role or first))
    location = _field(text, "location|job location|work location|city|locations")
    if not location:  # a city named anywhere in the post
        found = [m.group(0).title() for m in INDIA.finditer(text)]
        location = _join(*found, "Remote" if re.search(r"\b(remote|work from home|wfh)\b", text, re.I) else "")
    exp = _field(text, "experience|exp|yoe|work experience|experience required") or ""
    m = YEARS.search(exp) or (None if exp else YEARS.search(text))  # "6 months" or "Freshers" is no year count
    jobs = [u for l in links if not NOT_JOB_LINKS.search(u := _unwrap(l)) and re.match(r"https?://[\w-]+\.[\w.-]+", u)]
    boards = [(l, b) for l in jobs if (b := find_board(l))]
    return {"company": company and re.sub(r"^\W+|\W+$", "", company)[:80] or None, "role": role[:160],
            "location": location or "", "experience": f"{m.group(1)} years" if m else None,
            "apply": boards[0][0] if boards else jobs[0] if jobs else None,
            "board": f"{boards[0][1][0]}:{boards[0][1][1]}" if boards else None}


def telegram_channel(name, get=None, pages=2):
    """The latest posts of a public channel: its web preview shows about 20 a page, newest last."""
    get = get or get_text
    posts, before = [], ""
    for _ in range(pages):
        page = get(f"https://t.me/s/{name}{before}")
        got = telegram_posts(page)
        if not got and not posts:
            if "tgme_channel_info" not in page:
                raise ValueError("not a public Telegram channel with a web preview")
            return []
        posts = got + posts
        if len(got) < 10:
            break
        before = f"?before={got[0]['id']}"
    return posts


def himalayas_jobs(queries, pages=2, get=None):
    """Remote jobs open to India for each comma-separated search, newest first, without repeats."""
    get = get or get_json
    seen, out = set(), []
    for q in [q.strip() for q in queries.split(",") if q.strip()]:
        for page in range(1, pages + 1):
            got = get(f"https://himalayas.app/jobs/api/search?country=IN&sort=recent&page={page}&q={urllib.parse.quote(q)}")
            out += [j for j in got.get("jobs") or [] if j["guid"] not in seen and not seen.add(j["guid"])]
            if len(got.get("jobs") or []) < 20:
                break
    return out


def fetch(company):
    if company["ats"] == "workday":
        return fetch_workday(company)
    if company["ats"] == "zoho":
        return normalize(company, zoho_jobs(get_text(f"https://{company['token']}/jobs/Careers")))
    if company["ats"] == "keka":
        return normalize(company, keka_jobs(company["token"]))
    if company["ats"] == "telegram":
        return normalize(company, telegram_channel(company["token"]))
    if company["ats"] == "himalayas":
        return normalize(company, himalayas_jobs(company["token"]))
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
    (r"([\w-]+\.zohorecruit\.(?:com|in|eu|com\.au|jp))", "zoho"),
    (r"//(?!www\.|app\.|cdn\.)([\w-]+)\.keka\.com/careers", "keka"),
    (r"apply\.workable\.com/(?!j/|api/)([\w-]+)", "workable"),
    (r"([\w-]+\.wd\d+)\.myworkdayjobs\.com/(?:[a-z]{2}-[A-Z]{2}/)?(?!wday\b)([\w-]+)", "workday"),
]


def find_board(text):
    """First supported job board named in a URL or page. None if there is none."""
    for pattern, ats in BOARD_PATTERNS:
        if m := re.search(pattern, text):
            return ats, "/".join(m.groups())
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
    # A Telegram channel only counts when it is the URL itself: a careers page linking its channel is no job board.
    tg = re.search(r"//(?:t\.me|telegram\.me)/(?:s/)?([A-Za-z]\w{4,31})/?(?:$|\?)", url)
    found = ("telegram", tg.group(1)) if tg else find_board(url)
    if not found:
        try:
            found = find_board(get(url))
        except Exception:
            found = None  # bot walls and JS-only pages are common; fall through to the domain guess
    if not found:
        slug = domain_slug(url)
        for ats in ("greenhouse", "lever", "ashby", "smartrecruiters", "recruitee", "keka"):
            try:
                if (fetcher or fetch)({"ats": ats, "token": slug, "name": slug}):
                    found = ats, slug
                    break
            except Exception:
                continue
    if not found:
        raise ValueError("no supported job board found")
    ats, token = found
    return {**entry, "ats": ats, "token": token, "name": entry.get("name") or token}
