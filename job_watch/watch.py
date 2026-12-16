"""Poll every board, filter, diff against state, and write alerts.

State (state/seen.json) maps each board ("ats:token") to the sorted ids of ALL its open
jobs, not only the matches. So:
  - a board with no entry yet (first run, newly added company, a fresh fork) is seeded silently;
  - a board whose fetch failed keeps its old ids, so its backlog does not re-alert when it recovers;
  - widening filters.yaml does not flood you with old postings.
"""

import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

import yaml

from job_watch import sources
from job_watch.sources import fetch, resolve

WORKDAY_BUDGET_S = 420  # all Workday boards together, per run
WORKDAY_MAX_429 = 5  # 429s in a row that end Workday for a run
WORKDAY_PER_RUN = 15  # boards tried per run; with hourly runs, every board comes round about every 5 hours
WORKDAY_AFTER_429_S = 15  # pause after a 429 before the next board
WORKDAY_FULL_EVERY_H = 24  # read every page of a Workday board this often; in between, only its new jobs
TELEGRAM_LIMIT = 4000  # Telegram caps a message at 4,096 characters


def _rx(patterns):
    # A whole-word match that also works for terms starting or ending in a symbol, such as ".net" or "c++".
    return re.compile(r"(?<!\w)(?:" + "|".join(patterns) + r")(?!\w)", re.I) if patterns else None


def _terms(patterns):
    """(display name, regex) for each fit term. Not \\b-wrapped, so ".net" and "c++" work."""
    return [(re.sub(r"[\\?()]", "", re.sub(r"\[[^\]]*\]\??", " ", p)).replace("|", "/"),
             re.compile(rf"(?<![\w.+#])(?:{p})(?![\w+#])", re.I)) for p in patterns or []]


def compile_filters(cfg):
    fit = cfg.get("fit") or {}
    return {
        "max_years": (cfg.get("experience") or {}).get("max_years"),
        "alert_min_fit": (cfg.get("alerts") or {}).get("min_fit", 8),
        "alert_max_age_h": (cfg.get("alerts") or {}).get("max_age_hours", 24),
        "fit_title": _terms(fit.get("title")), "fit_skills": _terms(fit.get("skills")), "fit_avoid": _terms(fit.get("avoid")),
        "include": _rx(cfg["title"]["include"]),
        "require": _rx(cfg["title"].get("require_any")),
        "exclude": _rx(cfg["title"].get("exclude")),
        "locations": _rx(cfg["location"]["include"]),
        "bare_remote": cfg["location"].get("allow_bare_remote", False),
    }


def title_ok(job, f):
    title = job["title"]
    if not f["include"].search(title):
        return False
    if f["require"] and not f["require"].search(title):
        return False
    return not (f["exclude"] and f["exclude"].search(title))


def location_ok(job, f):
    loc = job["location"] or ""
    if f["locations"].search(loc):
        return True
    if job.get("source") == "telegram" and not loc:
        return True  # channel posts often name no city; the channels you follow are already about India
    # "Remote" with no region usually means US-only, so it is opt-in.
    return bool(f["bare_remote"] and re.fullmatch(r"\s*remote\s*", loc, re.I))


def min_years(job):
    """The low end of the experience a job asks for ("3-5 years" -> 3), or None if it does not say."""
    m = re.match(r"\s*(\d+)", job.get("experience") or "")
    return int(m.group(1)) if m else None


def years_ok(job, f):
    years = min_years(job)
    return f.get("max_years") is None or years is None or years <= f["max_years"]


def matches(job, f):
    return title_ok(job, f) and location_ok(job, f) and years_ok(job, f)


def fit(job, f):
    """A rough score for ranking matches, and the skills it found. No model: terms from filters.yaml and the years."""
    title, text = job["title"], job.get("desc") or job.get("text") or ""
    score = 3 * sum(1 for _, rx in f.get("fit_title", []) if rx.search(title))
    skills = [name for name, rx in f.get("fit_skills", []) if rx.search(title) or rx.search(text)]
    score += min(len(skills), 6) - 4 * sum(1 for _, rx in f.get("fit_avoid", []) if rx.search(title))
    years = min_years(job)
    if years is not None and f.get("max_years") is not None:
        score += 2 if years <= f["max_years"] else -4
    elif job.get("level") in ("Senior", "Staff", "Lead+"):
        score -= 2  # a senior title that states no years usually wants more than a few
    return score, skills


# Level is a guess from the title: few boards publish experience, and none in the same way. First rule wins.
LEVELS = [
    ("Intern", r"\b(intern|internship|trainee|apprentice)\b"),
    ("Lead+", r"\b(principal|lead|architect|distinguished|fellow|head|director|manager|vp)\b"),
    ("Staff", r"(?<!technical )\bstaff\b"),
    ("Senior", r"\b(senior|sr)\b|\b(iii|3|iv|4)\s*(\)|$|,|-)"),
    ("Entry", r"\b(junior|jr|entry|graduate|grad|fresher|associate)\b|\b(i|1)\s*(\)|$|,|-)"),
    ("Mid", r"\b(ii|2)\s*(\)|$|,|-)|\bmid\b"),
]
LEVELS = [(name, re.compile(rx, re.I)) for name, rx in LEVELS]
REMOTE = re.compile(r"\b(remote|virtual|home based|work from home|anywhere|worldwide)\b", re.I)
PLACES = [
    ("Bengaluru", r"bengaluru|bangalore|\bblr\b"), ("Hyderabad", r"hyderabad"), ("Pune", r"pune"),
    ("Mumbai", r"mumbai"), ("Chennai", r"chennai"), ("Gurugram", r"gurugram|gurgaon"), ("Noida", r"noida"),
    ("Delhi", r"delhi|\bncr\b"), ("Kolkata", r"kolkata"), ("Ahmedabad", r"ahmedabad"), ("Kochi", r"kochi"),
    ("Coimbatore", r"coimbatore"), ("APAC", r"\bapac\b|asia"), ("Worldwide", r"worldwide|anywhere|global"),
]
PLACES = [(name, re.compile(rx, re.I)) for name, rx in PLACES]


def enrich(job, f=None):
    """Add the fields the portal filters on: level, remote, places and, with filters, fit. Drops the description."""
    title, loc = job["title"], job["location"] or ""
    level = next((name for name, rx in LEVELS if rx.search(title)), "Not stated")
    if level == "Not stated" and (m := re.match(r"\s*(\d+)", job.get("experience") or "")):
        years = int(m.group(1))  # the low end of "1-3 years", from boards that publish experience
        level = "Entry" if years < 2 else "Mid" if years < 5 else "Senior" if years < 8 else "Staff"
    places = [name for name, rx in PLACES if rx.search(loc)]
    out = {**job, "level": level, "remote": bool(REMOTE.search(loc)), "places": places}
    if f is not None:
        out["fit"], out["skills"] = fit(out, f)
    out.pop("desc", None)  # descriptions would make data/jobs.json huge
    return out


def diff(state, results):
    """Return (new_state, new_jobs, seeded_boards). results maps board key -> jobs, or None if the fetch failed."""
    new_state, new_jobs, seeded = {}, [], []
    for key, jobs in results.items():
        if jobs is None:
            if key in state:
                new_state[key] = state[key]
            continue
        if key in state:
            known = set(state[key])
            new_jobs += [j for j in jobs if j["id"] not in known]
        else:
            seeded.append(key)
        new_state[key] = sorted({j["id"] for j in jobs})
    return new_state, new_jobs, seeded


def snapshot(jobs, new_ids, prev, failed_keys, now):
    """All currently open matches, carrying first_seen across runs. Failed boards keep last run's matches."""
    prev_by_id = {m["id"]: m for m in prev}
    out = []
    for j in jobs:
        first = prev_by_id.get(j["id"], {}).get("first_seen", now)
        out.append({**j, "first_seen": first, "new": j["id"] in new_ids})
    out += [{**m, "new": False} for m in prev if m["id"].rsplit(":", 1)[0] in failed_keys]
    out.sort(key=lambda m: (m["company"].lower(), m["title"]))
    return sorted(out, key=lambda m: m["first_seen"], reverse=True)  # newest first, then company A-Z


def alert_worthy(job, f, now):
    """A new match good and fresh enough to ping about: fit at least alerts.min_fit, posted within alerts.max_age_hours."""
    if job.get("fit", 0) < f["alert_min_fit"] or not job.get("posted"):
        return False
    posted = datetime.fromisoformat(job["posted"] if "T" in job["posted"] else job["posted"] + "T00:00:00+00:00")
    if posted.tzinfo is None:
        posted = posted.replace(tzinfo=timezone.utc)
    return now - posted <= timedelta(hours=f["alert_max_age_h"])


def _alert_line(j, now):
    posted = j.get("posted") or ""
    hours = (now - datetime.fromisoformat(posted if "T" in posted else posted + "T00:00:00+00:00")).total_seconds() / 3600 if posted else None
    when = "posted today" if posted and "T" not in posted else f"posted {max(round(hours), 1)} h ago" if hours is not None else ""
    skills = ", ".join(j.get("skills") or [])[:80]
    meta = " · ".join(x for x in (j.get("location") or "", j.get("experience") or "", when, skills and f"fit: {skills}") if x)
    return f"{j['company']}: {j['title']}\n{meta}\n{j['url']}"


def send_telegram(new_matches, token, chat_id, header=None, now=None):
    now = now or datetime.now(timezone.utc)
    lines = [_alert_line(j, now) for j in new_matches]
    chunks, cur = [], header or f"{len(new_matches)} new job(s) worth applying to now"
    for line in lines:
        if len(cur) + len(line) + 2 > TELEGRAM_LIMIT:
            chunks.append(cur)
            cur = ""
        cur += "\n\n" + line
    chunks.append(cur)
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    for text in chunks:
        data = urllib.parse.urlencode({"chat_id": chat_id, "text": text[:4096], "disable_web_page_preview": "true"})
        try:
            urllib.request.urlopen(url, data=data.encode(), timeout=30).read()
        except Exception as e:  # never print the URL: it contains the token
            print(f"telegram send failed: {type(e).__name__} {getattr(e, 'code', '')}", file=sys.stderr)
            return


def _call(fn, arg):
    try:
        return fn(arg), None
    except Exception as e:
        return None, f"{type(e).__name__}: {getattr(e, 'code', '') or e}"


def _fetch_one(company):
    return _call(fetch, company)


def resolve_boards(companies, cache, resolver=resolve):
    """Turn url-only entries into boards, resolving each url once and caching it. Returns (boards, cache, errors)."""
    todo = [c for c in companies if not c.get("ats") and c["url"] not in cache]
    with ThreadPoolExecutor(max_workers=8) as pool:
        resolved = list(pool.map(lambda c: _call(resolver, c), todo))
    errors = {}
    for c, (r, err) in zip(todo, resolved):
        if r:
            cache[c["url"]] = {"ats": r["ats"], "token": r["token"]}
        else:
            errors[c["url"]] = err
    urls = {c["url"] for c in companies if not c.get("ats")}
    cache = {u: v for u, v in cache.items() if u in urls}
    boards = [c if c.get("ats") else {"name": cache[c["url"]]["token"], **c, **cache[c["url"]]}
              for c in companies if c.get("ats") or c["url"] in cache]
    return boards, cache, errors


def run(root, fetcher=_fetch_one, env=os.environ, resolver=resolve):
    root = Path(root)
    config = yaml.safe_load((root / "companies.yaml").read_text())
    entries = config["companies"]
    cache_path = root / "state/resolved.json"
    cache = json.loads(cache_path.read_text()) if cache_path.exists() else {}
    companies, cache, unresolved = resolve_boards(entries, cache, resolver)
    filters = compile_filters(yaml.safe_load((root / "filters.yaml").read_text()))
    state_path, latest_path = root / "state/seen.json", root / "data/latest.json"
    state = json.loads(state_path.read_text()) if state_path.exists() else {}
    prev = json.loads(latest_path.read_text())["matches"] if latest_path.exists() else []
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")

    keys = [f"{c['ats']}:{c['token']}" for c in companies]
    # Workday rate-limits GitHub's runners, often per company: one board can 429 every run while the next one
    # answers. So its boards go one at a time within a time budget, a 429 skips only that board, and only
    # WORKDAY_MAX_429 in a row end Workday for the run. Boards tried longest ago go first, so a board that keeps
    # failing moves to the back instead of blocking the rest. A skipped board keeps its state.
    # Workday lists newest first, so between full reads a board is read only up to its first known job, and its
    # India filter is remembered: one request a board instead of one per 20 jobs plus one to find the filter.
    wd_path = root / "state/workday.json"
    wd = {k: v if isinstance(v, dict) else {"ok": v} for k, v in
          (json.loads(wd_path.read_text()) if wd_path.exists() else {}).items()}
    sources.WORKDAY_FACETS.update({c["token"]: wd[k]["facets"] for c, k in zip(companies, keys) if "facets" in wd.get(k, {})})
    full_after = (datetime.now(timezone.utc) - timedelta(hours=WORKDAY_FULL_EVERY_H)).isoformat(timespec="seconds")
    partial = {k for c, k in zip(companies, keys)
               if c["ats"] == "workday" and state.get(k) and wd.get(k, {}).get("full", "") > full_after}
    companies = [{**c, "known": set(state[k])} if k in partial else c for c, k in zip(companies, keys)]
    jobs_path = root / "data/jobs.json"
    prev_jobs = json.loads(jobs_path.read_text())["jobs"] if jobs_path.exists() else []
    deadline, in_a_row, tries = time.monotonic() + WORKDAY_BUDGET_S, [0], [0]

    def workday_fetch(c):
        # A few boards a run: trying all of them every hour drew 429s from the first request on.
        if tries[0] >= WORKDAY_PER_RUN:
            return None, "skipped: Workday's turn comes in a later run"
        if in_a_row[0] >= WORKDAY_MAX_429 or time.monotonic() > deadline:
            return None, "skipped: Workday rate limit or time budget reached this run"
        tries[0] += 1
        jobs, err = fetcher(c)
        in_a_row[0] = in_a_row[0] + 1 if err and "429" in err else 0
        if in_a_row[0]:
            time.sleep(WORKDAY_AFTER_429_S)
        return jobs, err

    # Longest-untried first (never-tried boards lead), cheap partial reads before full ones only as a tie-break:
    # putting all partial reads first let their 429s end the run before new boards were ever tried.
    order = sorted(range(len(companies)), key=lambda i: (companies[i]["ats"] == "workday",
                                                         wd.get(keys[i], {}).get("tried") or wd.get(keys[i], {}).get("ok", ""),
                                                         keys[i] not in partial))
    with ThreadPoolExecutor(max_workers=8) as pool, ThreadPoolExecutor(max_workers=1) as workday:
        futures = {i: workday.submit(workday_fetch, companies[i]) if companies[i]["ats"] == "workday"
                   else pool.submit(fetcher, companies[i]) for i in order}
        fetched = [futures[i].result() for i in range(len(companies))]
    for i, (c, k) in enumerate(zip(companies, keys)):
        jobs, err = fetched[i]
        if c["ats"] != "workday" or (err or "").startswith("skipped"):
            continue
        entry = wd.setdefault(k, {})
        entry["tried"] = now
        if jobs is None:
            continue
        entry["ok"] = now
        if k in partial:  # a partial read: the board's other jobs are last run's
            got = {j["id"] for j in jobs}
            fetched[i] = (jobs + [{x: v for x, v in p.items() if x not in ("match", "new", "first_seen")} for p in prev_jobs
                                  if p["id"].rsplit(":", 1)[0] == k and p["id"] not in got], err)
        else:
            entry["full"] = now
        if c["token"] in sources.WORKDAY_FACETS:
            entry["facets"] = sources.WORKDAY_FACETS[c["token"]]
    # A known board that suddenly returns no jobs is treated as failed, so its backlog does not re-alert later.
    fetched = [(None, "empty response") if jobs == [] and state.get(k) else (jobs, err)
               for k, (jobs, err) in zip(keys, fetched)]
    results = {k: jobs for k, (jobs, _) in zip(keys, fetched)}
    failed = {k: err for k, (jobs, err) in zip(keys, fetched) if jobs is None}
    failed.update(unresolved)

    new_state, new_jobs, seeded = diff(state, results)
    for k in partial & set(new_state):  # a partial read does not see closed jobs: keep known ids until a full read
        new_state[k] = sorted(set(new_state[k]) | set(state[k]))
    all_jobs = [j for jobs in results.values() if jobs for j in jobs]
    located = [enrich(j, filters) for j in all_jobs if location_ok(j, filters)]
    matched = [j for j in located if title_ok(j, filters) and years_ok(j, filters)]
    new_ids = {j["id"] for j in new_jobs}
    new_matches = sorted((j for j in matched if j["id"] in new_ids), key=lambda j: -j.get("fit", 0))  # best fit first
    latest = snapshot(matched, new_ids, prev, set(failed), now)
    for j in latest:  # matches kept from a failed board's last run may predate fit scores
        if "fit" not in j:
            j["fit"], j["skills"] = fit(j, filters)
    match_ids = {m["id"] for m in latest}
    in_locations = [{**j, "match": j["id"] in match_ids, **({} if "fit" in j else dict(zip(("fit", "skills"), fit(j, filters))))}
                    for j in snapshot(located, new_ids, prev_jobs, set(failed), now)]
    # Job boards that channel posts link to and that are not watched yet: one click away from being added.
    suggest, channel_names = {}, {c["name"] for c in companies if c["ats"] == "telegram"}
    for j in all_jobs:
        if j.get("board") and j["board"] not in keys and j["board"] not in suggest and j["board"] not in (config.get("not_suggested") or []):
            # A post that named no company carries its channel's name: use the board's own name instead.
            name = j["company"] if j["company"] not in channel_names else re.split(r"[./]", j["board"].split(":", 1)[1])[0]
            suggest[j["board"]] = {"board": j["board"], "url": j["url"], "company": name, "channel": j["channel"]}

    stats = {"boards": len(entries), "boards_ok": len(entries) - len(failed), "boards_failed": len(failed),
             "boards_seeded": len(seeded), "jobs_seen": len(all_jobs), "matches": len(latest),
             "new_matches": len(new_matches), "jobs_in_locations": len(in_locations)}
    state_path.parent.mkdir(exist_ok=True)
    latest_path.parent.mkdir(exist_ok=True)
    cache_path.write_text(json.dumps(cache, indent=1, sort_keys=True) + "\n")
    wd_path.write_text(json.dumps(wd, indent=1, sort_keys=True) + "\n")
    state_path.write_text(json.dumps(new_state, indent=1, sort_keys=True) + "\n")
    latest_path.write_text(json.dumps({"generated_at": now, "stats": stats, "failed": failed, "matches": latest},
                                      indent=1) + "\n")
    # Every job in your locations, any title, for the portal. One job per line keeps the hourly diff small.
    jobs_path.write_text('{"generated_at": %s, "stats": %s, "failed": %s, "suggest": %s, "jobs": [\n%s\n]}\n' % (
        json.dumps(now), json.dumps(stats), json.dumps(failed), json.dumps(list(suggest.values()), ensure_ascii=False),
        ",\n".join(json.dumps(j, ensure_ascii=False) for j in in_locations)))

    if env.get("TELEGRAM_BOT_TOKEN") and env.get("TELEGRAM_CHAT_ID"):
        token, chat = env["TELEGRAM_BOT_TOKEN"], env["TELEGRAM_CHAT_ID"]
        clock = datetime.fromisoformat(now)
        top = [j for j in new_matches if alert_worthy(j, filters, clock)]
        if env.get("ALERT_TEST") == "true":
            send_telegram(top[:3], token, chat, header=f"job-watch alerts work. You'll get new matches with fit "
                          f"{filters['alert_min_fit']}+ posted in the last {filters['alert_max_age_h']} h.", now=clock)
        elif top:
            send_telegram(top, token, chat, now=clock)

    summary = ", ".join(f"{k} {v}" for k, v in stats.items())
    print(summary)
    for k, err in failed.items():
        print(f"failed {k}: {err}")
    if env.get("GITHUB_STEP_SUMMARY"):
        with open(env["GITHUB_STEP_SUMMARY"], "a") as fh:
            fh.write(f"**{summary}**\n\n" + "".join(f"- failed `{k}`: {e}\n" for k, e in failed.items()))
    return stats


def main():
    run(sys.argv[1] if len(sys.argv) > 1 else ".")
