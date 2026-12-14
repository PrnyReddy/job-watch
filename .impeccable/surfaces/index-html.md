---
version: 1
slug: "index-html"
primary_target: "index.html"
related_targets: []
---

# Surface: job-watch portal (index.html)

Mode: Operate. One job seeker, on a phone (glance from the GitHub alert) and a laptop (open, apply, track).
Job: see what is new since the last run within seconds, then open, track or apply. Keeps every feature:
views (new, matches, all in my cities), city/level/site menus, company, first seen, sort, hide tracked,
search, show more, failed boards, tracker with stages, applied date, notes, remove, add-from-other-site,
JSON/CSV export, JSON import, Add company dialog (Pages only).

History: a newspaper-supplement direction (rolled, then recoloured teal after "no yellow") was rejected on
2026-12-14. The user then chose the category standard path: "Modern app (Linear-like)". Linear sets the bar.

## Direction contract

THESIS: A calm work app for job hunting: a sidebar of views and a dense, grouped list where the newest run's
roles always lead. Refuses the job-board card feed and any themed costume.

OWN-WORLD: Near-black (#0d0e11) with a slightly lighter sidebar, hairline borders, cool greys, one indigo
accent (#7b7ff6) for new and selected; light version on #fbfbfc. Inter. Status icons in one family (dashed,
ring, half, check, cross). Company initials on hue-hashed tiles. Pills for filters, menus with counts.

STORY: The reader sees "New 3" in the sidebar and the "New in the HH:MM run" group at the top of the list,
opens or bookmarks a role, and narrows with City, Level and Job site menus when exploring.

FIRST VIEWPORT: Left 232px sidebar (brand, New/Matches/All in my cities with counts, Tracker with stage
sub-items, Add company, run status). Main: sticky header with view title, count and search (/), a pill
filter row, then the list grouped New / Today / Yesterday / This week / Earlier. Phone: the sidebar becomes
a top bar with pill nav.

FORM: canon (the user's standing-exit choice), seed: none (pinned) — "Modern app (Linear-like)".
Motion grammar: ease-out cubic-bezier(0.16,1,0.3,1); views cross-fade, menus pop from their pill, rows
stagger on filter change, a bookmark flies to the Tracker nav item, tracker rows slide to their new status
group (FLIP). Reduced motion keeps fades only.

FINISH: unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance
