# job-watch

Hourly alerts when a company you follow posts a role that matches your filters. It runs free on
GitHub Actions, with no server, paid API or LLM.

**Portal:** [prnyreddy.github.io/job-watch](https://prnyreddy.github.io/job-watch/). It lists every
open job in your locations, with filters and an application tracker.

## Sources

It reads the public job APIs that companies' own careers pages use. It never scrapes LinkedIn or
Naukri.

| ATS | Endpoint |
| --- | --- |
| [Greenhouse](https://docs.greenhouse.io/job-board.html) | `boards-api.greenhouse.io/v1/boards/{token}/jobs` |
| [Lever](https://github.com/lever/postings-api) | `api.lever.co/v0/postings/{token}` |
| [Ashby](https://developers.ashbyhq.com/docs/public-job-posting-api) | `api.ashbyhq.com/posting-api/job-board/{token}` |
| [SmartRecruiters](https://developers.smartrecruiters.com/docs/posting-api) | `api.smartrecruiters.com/v1/companies/{token}/postings` |
| [Recruitee](https://docs.recruitee.com/reference/offers) | `{token}.recruitee.com/api/offers/` |
| Zoho Recruit | the job list embedded in `{token}/jobs/Careers`, which robots.txt allows |
| Workday | `{tenant}.{wdN}.myworkdayjobs.com/wday/cxs/...` |

Workday has no public docs. This is the endpoint its own careers site calls, and its robots.txt
allows it. Only India postings are fetched, one board at a time.

**Workday limit:** Workday usually answers GitHub's servers with HTTP 429 (too many requests),
even for a single request, while it answers a home connection normally. So Workday is fetched from
a Mac instead: `scripts/install-workday-mac.sh` makes a separate clone and a launchd job that runs
every hour while the Mac is awake. The job fetches the Workday boards and pushes
`state/workday_cache.json`, which starts a watch run. Runs use those jobs while they are under 6 hours
old. Without them, a run tries Workday itself: it pauses once on a 429, then stops, so other boards
are never delayed.

```bash
scripts/install-workday-mac.sh          # set up; log in ~/Library/Logs/job-watch-workday.log
launchctl bootout gui/$(id -u)/job-watch.workday   # stop it
```

Workable (its jobs API needs a key) and in-house careers sites such as Flipkart's are not supported.

## Add a company

On the portal, press **+ Add company** and paste the careers page. It opens a prefilled GitHub
issue; submit it. A workflow finds the job board, adds the company, starts a run and replies on
the issue. It acts only on issues the repo owner opens.

Or add a line to [`companies.yaml`](companies.yaml) yourself. Either paste the careers page:

```yaml
  - {url: https://razorpay.com/jobs/}
```

or name the board yourself:

```yaml
  - {name: Stripe, ats: greenhouse, token: stripe}
```

job-watch finds the board behind a URL and caches it in `state/resolved.json`. Pushing the change
starts a run right away. If no board is found, the URL is listed under "could not be read" on the
portal.

## Filters

Edit [`filters.yaml`](filters.yaml). A title must contain an `include` word and a `require_any`
word, and no `exclude` word. The location must contain a `location.include` word. Each entry is a
case-insensitive regex matched as a whole word, so `india` does not match "Indiana".

## Alerts

- **GitHub issue (default).** Each run with new matches opens one issue, assigned to you, so
  GitHub notifies you by email and on mobile.
- **Telegram (optional).** Create a bot with [@BotFather](https://t.me/BotFather), then set two
  secrets. Each command prompts for the value:

  ```bash
  gh secret set TELEGRAM_BOT_TOKEN -R <you>/job-watch
  ```

  ```bash
  gh secret set TELEGRAM_CHAT_ID -R <you>/job-watch
  ```

The first time a board is fetched, its existing jobs are recorded without an alert. You only hear
about jobs posted after that.

## Portal and tracker

- **Filters:** matches or every role in your locations; experience level (guessed from the title);
  city or Remote; job site; company; how recently the job first appeared.
- **Tracker:** press Track on a job, or add one from LinkedIn, Naukri or a referral. Move it through
  Saved, Applied, Interviewing, Offer, Rejected or Withdrawn, with an applied date and notes.
- **Privacy:** the tracker lives only in your browser's local storage, never in this public repo.
  Export JSON or CSV to back it up, and import the JSON on another device.

## Use it yourself

1. Fork the repo, then delete `state/` and `data/`.
2. Edit `companies.yaml` and `filters.yaml`.
3. Under **Actions**, enable workflows. Then run **watch** once.
4. For the portal: under **Settings > Pages**, deploy from `main`, root folder.

GitHub disables scheduled workflows after 60 days without repo activity. Each run commits its
results, which should keep the repo active. If the schedule stops, re-enable it under **Actions**.

## Output

- `data/latest.json`: open matches, each with `first_seen` and a `new` flag.
- `data/jobs.json`: every job in your locations, with `match`, `level`, `remote` and city fields.
- `state/seen.json`: every job id seen, per board. Alerts are based on this file.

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
