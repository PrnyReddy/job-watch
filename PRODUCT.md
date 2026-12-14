# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

One job seeker at a time: an AI, full-stack or platform engineer in India looking for roles in Indian cities
or remote (India, APAC or worldwide). They fork the repo and point it at the companies they care about. They
use the portal on both a phone (a quick glance, often from the GitHub alert) and a laptop (open roles, apply,
update the tracker).

## Product Purpose

job-watch replaces paid job-alert services. Every hour it reads the public job boards of the companies the user
chose, and when a matching role appears it alerts them (a GitHub issue, optionally Telegram). The portal is where
they look at what is open. Success: the user opens it and sees what is new since last time within seconds, then
acts on it (open, track, apply).

## Positioning

It watches the companies' own job boards directly (Greenhouse, Lever, Ashby, SmartRecruiters, Recruitee, Zoho
Recruit, Workday), not aggregators or LinkedIn and Naukri, so a role shows up within about an hour of being
posted. It costs nothing to run and needs no server, account or LLM.

## Operating Context

- Static page on GitHub Pages, reading `data/jobs.json` from the repo after each hourly run.
- Arrival is often from a GitHub issue titled "N new matching job(s)".
- Companies are added by pasting a careers URL (a prefilled GitHub issue that a workflow acts on).
- The application tracker lives in the browser's local storage only, with JSON/CSV export and import.

## Capabilities and Constraints

- Data per job: company, title, location, url, posted, first seen, new flag, source site, guessed level, published
  experience (some boards), remote flag, cities, match flag.
- Filters: matches vs every role in the user's locations, job site, company, first seen, sort, level, city,
  new only, hide tracked, search.
- Tracker stages: Saved, Applied, Interviewing, Offer, Rejected, Withdrawn; applied date and notes; manual entries
  from other sites.
- Single static HTML file, vanilla JS, no build step, no external requests except the data file.
- Workday boards are often unavailable (rate-limited from GitHub's servers); boards that fail are listed.

## Brand Commitments

- Look: a calm, modern app in the vein of Linear (soft greys, one accent colour, crisp type, subtle motion).
  Chosen on 2026-12-14 after a newspaper-style direction was rejected; Linear sets the craft bar.
- No yellow anywhere in the palette.
- Dark by default, with a light version that follows the device setting.

## Evidence on Hand

Real data only: `data/jobs.json` (about 3,000 jobs in the user's locations, about 215 matches at the time of
writing). No testimonials, users or metrics beyond these counts exist; do not invent any.

## Product Principles

- What is new comes first. The page answers "what appeared since I last looked?" before anything else.
- Every job is one click from its real posting.
- The user's application data never leaves their browser.
- Honest about gaps: failed boards and guessed fields are labelled as such.

## Accessibility & Inclusion

Usable on phone and laptop, by keyboard, with reduced-motion respected. No specific standard was set beyond that.
