# job-watch

Alerts when a company you follow posts a role that matches your filters. It runs free on GitHub
Actions, with no server, paid API or LLM.

GitHub's own schedule never fired in this repo, so a free cron-job.org job starts the watch
workflow every hour through `workflow_dispatch`. The portal's **Refresh now** button starts a
run on demand.

**Portal:** [jobs.prny.tech](https://jobs.prny.tech/). It lists every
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
| [Workable](https://workable.readme.io/docs/careers-widget) | `apply.workable.com/api/v1/widget/accounts/{token}`, the public careers widget. Add known accounts only: Workable throttles lookups of accounts that do not exist. |
| Zoho Recruit | the job list embedded in `{token}/jobs/Careers`, which robots.txt allows |
| Keka | `{token}.keka.com/careers/api/embedjobs/...`, the job list its careers page loads, which robots.txt allows |
| Workday | `{tenant}.{wdN}.myworkdayjobs.com/wday/cxs/...` |
| [Himalayas](https://himalayas.app/api) | its free search API, for remote jobs open to India; apply links are kept unchanged and each job links back to Himalayas, as its terms ask |
| Telegram | a public channel's web preview, `t.me/s/{token}`; company, role, location and experience are read from each post |

Workday has no public docs. This is the endpoint its own careers site calls, and its robots.txt
allows it. Only India postings are fetched, one board at a time.

**Workday limit:** Workday usually answers GitHub's servers with HTTP 429 (too many requests),
even for a single request. Each run stops Workday at the first 429, after one request, so
the other boards are never delayed. Workday boards fill in only on runs that Workday lets through.

**Telegram channels:** posts are free-form, so company, role, location and experience are a best
effort. A post that names no city is kept. The portal's Channels view lists every post, and suggests
adding the job boards that posts link to. WhatsApp channels have no public feed and can't be read.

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

`experience.max_years` hides jobs that ask for more years than that. Years come from the board's own
field or from the description, where the board sends one (Greenhouse, Lever, Ashby, Recruitee,
Himalayas, Keka, Zoho, Telegram); jobs that state no years stay. `fit` ranks matches, best first:
+3 for each `fit.title` term in the title, +1 for each `fit.skills` term in the title or
description (up to 6), -4 for each `fit.avoid` term in the title, +2 when the years fit. Telegram
alerts list the best fits first, and the portal's "Best fit" sort shows why each job fits.

## Alerts

- **Portal (default).** New jobs carry a dot, and the Date menu filters to "New since my last visit".
- **Telegram (optional).** Pings only for new matches worth applying to right away: fit score
  `alerts.min_fit` or more, posted in the last `alerts.max_age_hours` (`filters.yaml`). Create a
  bot with [@BotFather](https://t.me/BotFather), then set two secrets. Each command prompts for
  the value:

  ```bash
  gh secret set TELEGRAM_BOT_TOKEN -R <you>/job-watch
  ```

  ```bash
  gh secret set TELEGRAM_CHAT_ID -R <you>/job-watch
  ```

  To check it, run the watch workflow by hand with "Send a test Telegram message" ticked.

The first time a board is fetched, its existing jobs are recorded without an alert. You only hear
about jobs posted after that.

## Portal and tracker

- **Filters:** matches or every role in your locations; experience level (guessed from the title);
  city or Remote; job site; company; how recently the job first appeared.
- **Details:** click a job to open its details beside the list, with other roles at the same
  company. Keys: `j`/`k` move, Enter opens, `t` tracks, `Esc` closes, `/` searches.
- **Summary:** the sidebar shows how many jobs in the list were first seen each day over 14 days,
  and a count per level; click a level to filter by it.
- **Export:** download the list on screen, with its filters, as CSV or JSON.
- **Best fit:** the default sort adds freshness to the fit score: +2 for jobs posted in the last
  3 days, -3 for jobs posted more than 30 days ago.
- **Posted badge:** jobs posted in the last 24 hours say so in the list ("Posted 3 h ago"), since
  the first hours after posting get the most callbacks.
- **Date:** filter to jobs posted in the last 3 or 7 days, or new since your last visit (jobs first
  seen after the data you last had open; a dot marks them).
- **One row per role:** the same company and title posted more than once (other cities, boards or
  teams) is one row; its pane lists the other postings.
- **Referrals:** each job's pane links to a LinkedIn people search for engineers at that company.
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
