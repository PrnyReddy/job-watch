# job-watch

Watches the public job boards of about 170 companies and tells you within about an hour when a
role that matches your filters appears. The [portal](https://prnyreddy.github.io/job-watch/) lists
every open job in your locations, with filters, and has an application tracker. It runs on a
GitHub Actions cron, so it costs nothing to run and needs no server, database, paid API or LLM.

It reads the public job-board APIs that these companies' own careers pages use, with no login. It
never scrapes LinkedIn, Naukri or any other site.

| ATS | Endpoint | Docs |
| --- | --- | --- |
| Greenhouse | `boards-api.greenhouse.io/v1/boards/{token}/jobs` | [Job Board API](https://docs.greenhouse.io/job-board.html) |
| Lever | `api.lever.co/v0/postings/{company}?mode=json` | [Postings API](https://github.com/lever/postings-api) |
| Ashby | `api.ashbyhq.com/posting-api/job-board/{name}` | [Public job posting API](https://developers.ashbyhq.com/docs/public-job-posting-api) |
| SmartRecruiters | `api.smartrecruiters.com/v1/companies/{id}/postings` | [Posting API](https://developers.smartrecruiters.com/docs/posting-api) |
| Recruitee | `{company}.recruitee.com/api/offers/` | [Careers site API](https://docs.recruitee.com/reference/offers) |
| Workday | `POST {tenant}.{wdN}.myworkdayjobs.com/wday/cxs/{tenant}/{site}/jobs` | None; see below |

**Workday** has no public API docs. job-watch calls the same JSON endpoint that the company's own
myworkdayjobs.com careers site calls, which its robots.txt does not disallow. Workday returns 20
postings per request, so job-watch asks only for India postings, using the board's own India
filter, and waits 0.2 s between pages. NVIDIA's board, for example, takes 12 requests instead of
more than 100. Workday can change this endpoint without notice.

Not supported:
- **Workable.** Its only documented jobs API needs an API key.
- **In-house careers sites,** such as Flipkart's. Reading those means scraping each site.

## Live runs

| | First run | After adding SmartRecruiters, Recruitee and add-by-URL |
| --- | --- | --- |
| Run | [49213071754](https://github.com/PrnyReddy/job-watch/actions/runs/49213071754) | [49214727002](https://github.com/PrnyReddy/job-watch/actions/runs/49214727002) |
| Boards checked | 121, 0 failed | 135, 0 failed (66 Greenhouse, 48 Ashby, 12 Lever, 8 SmartRecruiters, 1 Recruitee) |
| Open jobs seen | 16,469 | 24,658 |
| Jobs matching the default filters | 149, at 52 companies | 201, at 58 companies |
| Whole job, checkout to commit | 14 s | about 30 s |

Neither run sent an alert, by design: a board's first fetch is recorded without alerting on its
backlog. Razorpay was added to `companies.yaml` only as `url: https://razorpay.com/jobs/`. The run
found its Greenhouse board from links on that page and recorded its 20 open jobs.

## The portal

[prnyreddy.github.io/job-watch](https://prnyreddy.github.io/job-watch/) is one static page. It
reads `data/jobs.json` straight from the branch, so it is current after every run.

- **Jobs.** Choose between your matches and every role in your locations. Filter by:
  - experience level
  - city: Bengaluru, Hyderabad, Pune, Remote, APAC, Worldwide and others
  - job site (Greenhouse, Workday and the rest)
  - company
  - how recently the job first appeared

  Search covers company, role and location. Each chip shows how many jobs it would leave. Your
  filters are remembered.
- **Experience level is a guess from the title.** Few boards publish experience, and none in the
  same way. "Senior", "Sr" and "III" read as Senior; "II" and "SDE 2" as Mid; "Associate" and "I"
  as Entry; "Lead", "Principal" and "Architect" as Lead+. "Software Engineer, AI" says nothing,
  so it shows as "Not stated".
- **Tracker.** Press Track on any job, then move it through Saved, Applied, Interviewing, Offer,
  Rejected or Withdrawn. Each job keeps an applied date and notes. You can add applications from
  other sites (LinkedIn, Naukri, referrals) by hand. A tracked job that drops off its board is
  marked "no longer listed".
- **Your applications stay private.** The tracker is stored only in your browser's local
  storage. It is never written to this public repo. To back it up or move it to another device,
  export JSON or CSV, then import the JSON there.

## How it works

Every hour, at minute 23, [`watch.yml`](.github/workflows/watch.yml) runs `python -m job_watch`. It:

1. Fetches every board in [`companies.yaml`](companies.yaml), 8 at a time, with gzip, a 30 s
   timeout and one retry on 429 or 5xx. The User-Agent names this repo and carries no personal
   details.
2. Normalizes each posting to one schema: `id, company, title, location, url, posted, updated, source`.
3. Diffs the ids against [`state/seen.json`](state/seen.json), which stores every open job id per
   board, not only the matches. As a result:
   - A board with no entry yet is seeded silently: the first run, a company you add later, or a
     fresh fork. You are never alerted about an existing backlog.
   - A board whose fetch fails keeps its old ids, so it does not re-alert when it comes back.
   - Widening your filters does not flood you with old postings.
4. Applies [`filters.yaml`](filters.yaml) to the jobs it has not seen before.
5. When there are new matches, it opens **one GitHub issue per run** that lists them and assigns
   it to the repo owner. GitHub then notifies you by email and on mobile. You don't need to set
   anything up.
6. Writes every open match to [`data/latest.json`](data/latest.json), with `first_seen` and a
   `new` flag, so other tools can read it. It also writes [`data/jobs.json`](data/jobs.json): every
   job in your locations, whatever the title, with a `match` flag, a guessed `level`, a `remote`
   flag and its cities. The portal reads this file.
7. Commits `state/` and `data/` back to the repo. The [portal](index.html) is a static
   page on GitHub Pages that reads `data/latest.json` straight from the branch.

The workflow also runs as soon as you push a change to `companies.yaml` or `filters.yaml`, so a
company you add shows up on the portal within a minute or two.

## Use it for your own search

1. Fork this repo.
2. Edit [`companies.yaml`](companies.yaml). The easiest way is to paste the company's careers page:
   `- {url: https://careers.example.com/}`. job-watch looks for a supported board in the URL, then
   in the page's links, then tries the domain name on each ATS's API. It caches the answer in
   `state/resolved.json`. If it can't find one, the URL is listed under "could not be read" on the
   portal. You can also name the board yourself:
   `- {name: Example, ats: greenhouse, token: example}`. The token is the board name in the job
   URL, as in `boards.greenhouse.io/<token>` or `jobs.lever.co/<token>`.
3. Edit [`filters.yaml`](filters.yaml). A title must contain an `include` word and a
   `require_any` word, and no `exclude` word. The location must contain one of the
   `location.include` words. Every entry is a case-insensitive regex matched as a whole word, so
   `india` does not match "Indiana" and `ml` does not match "HTML". A bare "Remote" location is
   usually US-only, so it is off unless you set `allow_bare_remote: true`.
4. Delete `state/` and `data/`, so your first run seeds from your own list.
5. Under **Actions**, enable workflows. GitHub disables scheduled workflows on forks until you do.
   Then run **watch** once with **Run workflow**.
6. Under **Watch** on your fork, choose at least "Participating and @mentions", so the issues
   assigned to you reach you.
7. For the portal: under **Settings > Pages**, deploy from the `main` branch, root folder.

### Optional: Telegram

Create a bot with [@BotFather](https://t.me/BotFather), send it a message, and get your chat id.
Then set two repository secrets yourself:

```bash
gh secret set TELEGRAM_BOT_TOKEN -R <you>/job-watch
```

```bash
gh secret set TELEGRAM_CHAT_ID -R <you>/job-watch
```

Each command prompts for the value, so it never lands in your shell history. With both set, each
run also sends the new matches to that chat. Without them, Telegram is skipped.

## Zero-cost design

- **Compute.** GitHub Actions is free for public repositories. A run takes well under a minute.
- **Storage.** The state is a JSON file in the repo, with one id per line, so each hourly commit
  is a small diff.
- **Alerts.** GitHub issues and their notifications are free. Telegram bots are free.
- **No LLM and no paid API.** Matching is regex on title and location.
- **Keeping the schedule alive.** GitHub disables scheduled workflows in a public repo after
  60 days with no repository activity. Each run commits `data/latest.json` (its `generated_at`
  changes every run), and those commits should keep the repo active. If GitHub disables the
  workflow anyway, re-enable it under **Actions**.
- GitHub may delay or skip scheduled runs when it is busy, so "hourly" means about hourly.

## Development

```bash
uv sync
```

```bash
uv run pytest -q
```

```bash
uv run python -m job_watch
```

The tests use trimmed, recorded responses from each ATS in [`tests/fixtures`](tests/fixtures).
They cover normalization, the filter edge cases, dedupe, first-run seeding, a newly added board,
a failed board, every source, SmartRecruiters and Workday paging, level guessing, and resolving a careers URL. CI runs them
on every push.
