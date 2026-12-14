# job-watch

Watches the public job boards of about 120 companies and tells you within about an hour when a
role that matches your filters appears. It runs on a GitHub Actions cron, so it costs nothing to
run and needs no server, database, paid API or LLM.

It reads only the official, unauthenticated job-board APIs that these companies publish for their
own careers pages. It never scrapes LinkedIn, Naukri or any other site.

| ATS | Endpoint | Docs |
| --- | --- | --- |
| Greenhouse | `boards-api.greenhouse.io/v1/boards/{token}/jobs` | [Job Board API](https://docs.greenhouse.io/job-board.html) |
| Lever | `api.lever.co/v0/postings/{company}?mode=json` | [Postings API](https://github.com/lever/postings-api) |
| Ashby | `api.ashbyhq.com/posting-api/job-board/{name}` | [Public job posting API](https://developers.ashbyhq.com/docs/public-job-posting-api) |

## A live run

The first [`workflow_dispatch` run](https://github.com/PrnyReddy/job-watch/actions/runs/49213071754),
on 2026-12-14, seeded the state:

| | |
| --- | --- |
| Boards checked | 121 (61 Greenhouse, 12 Lever, 48 Ashby), 0 failed |
| Open jobs seen | 16,469 |
| Jobs matching the default filters | 149, at 52 companies |
| Alerts on that run | 0, by design: the first run seeds and does not alert on the backlog |
| Whole job, checkout to commit | 14 s |

The [second run](https://github.com/PrnyReddy/job-watch/actions/runs/49213131712) seeded 0 boards and
found 0 new matches, so it opened no issue.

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
   `new` flag, so other tools can read it.
7. Commits `state/seen.json` and `data/latest.json` back to the repo.

## Use it for your own search

1. Fork this repo.
2. Edit [`companies.yaml`](companies.yaml). The token is the board name in the company's job URL:
   `boards.greenhouse.io/<token>`, `jobs.lever.co/<token>` or `jobs.ashbyhq.com/<token>`. Use
   `lever_eu` for boards on `jobs.eu.lever.co`. To check a token:
   `curl -s https://boards-api.greenhouse.io/v1/boards/<token>/jobs | head -c 200`
3. Edit [`filters.yaml`](filters.yaml). A title must contain an `include` word and a
   `require_any` word, and no `exclude` word. The location must contain one of the
   `location.include` words. Every entry is a case-insensitive regex matched as a whole word, so
   `india` does not match "Indiana" and `ml` does not match "HTML". A bare "Remote" location is
   usually US-only, so it is off unless you set `allow_bare_remote: true`.
4. Delete `state/seen.json` and `data/latest.json`, so your first run seeds from your own list.
5. Under **Actions**, enable workflows. GitHub disables scheduled workflows on forks until you do.
   Then run **watch** once with **Run workflow**.
6. Under **Watch** on your fork, choose at least "Participating and @mentions", so the issues
   assigned to you reach you.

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
and a failed board. CI runs them on every push.
