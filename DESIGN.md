---
name: job-watch
description: A calm work app for job hunting. A sidebar of views and a dense, grouped list where the newest run's roles always lead.
colors:
  bg: "#0d0e11"
  sidebar: "#111216"
  panel: "#15161b"
  hover: "#1c1d23"
  raised: "#1f2026"
  hairline: "#24252c"
  hairline-strong: "#31323a"
  text: "#ececef"
  text-secondary: "#a4a6b0"
  text-tertiary: "#8a8c97"
  indigo: "#7b7ff6"
  indigo-bright: "#9da0ff"
  indigo-wash: "rgb(123 127 246 / .14)"
  indigo-fill: "#5b5fe6"
  indigo-fill-hover: "#4f53d8"
  on-accent: "#ffffff"
  green: "#4cb782"
  red: "#eb5757"
  orange: "#f0884a"
  grey: "#8a8c96"
  scrim: "rgb(0 0 0 / .45)"
  bg-light: "#fbfbfc"
  sidebar-light: "#f4f4f6"
  panel-light: "#ffffff"
  hover-light: "#f0f0f3"
  hairline-light: "#e8e8ec"
  hairline-strong-light: "#dcdce2"
  text-light: "#1b1c21"
  text-secondary-light: "#5d5f69"
  text-tertiary-light: "#696b76"
  indigo-light: "#5b5fe6"
  indigo-bright-light: "#4a4ed8"
  indigo-wash-light: "rgb(91 95 230 / .1)"
  indigo-fill-hover-light: "#4a4ed8"
  green-light: "#2f9e66"
  red-light: "#d64545"
  orange-light: "#d9702f"
typography:
  headline:
    fontFamily: "Inter, ui-sans-serif, system-ui, sans-serif"
    fontSize: "16.5px"
    fontWeight: 600
    letterSpacing: "-0.01em"
  brand:
    fontFamily: "Inter, ui-sans-serif, system-ui, sans-serif"
    fontSize: "14.5px"
    fontWeight: 650
    letterSpacing: "-0.01em"
  body:
    fontFamily: "Inter, ui-sans-serif, system-ui, sans-serif"
    fontSize: "13.5px"
    fontWeight: 400
    lineHeight: 1.5
    fontFeature: "\"cv11\", \"ss01\", \"tnum\""
  control:
    fontFamily: "Inter, ui-sans-serif, system-ui, sans-serif"
    fontSize: "13px"
    fontWeight: 550
  label:
    fontFamily: "Inter, ui-sans-serif, system-ui, sans-serif"
    fontSize: "12.5px"
    fontWeight: 500
  caption:
    fontFamily: "Inter, ui-sans-serif, system-ui, sans-serif"
    fontSize: "12px"
    fontWeight: 500
  micro:
    fontFamily: "Inter, ui-sans-serif, system-ui, sans-serif"
    fontSize: "11px"
    fontWeight: 650
rounded:
  xs: "4px"
  sm: "6px"
  md: "10px"
  lg: "12px"
  full: "999px"
spacing:
  tight: "6px"
  base: "8px"
  gap: "12px"
  gutter: "24px"
  gutter-phone: "14px"
  row: "42px"
  row-tracker: "46px"
components:
  button:
    backgroundColor: "{colors.panel}"
    textColor: "{colors.text}"
    typography: "{typography.control}"
    rounded: "{rounded.sm}"
    padding: "5px 10px"
  button-hover:
    backgroundColor: "{colors.hover}"
  button-primary:
    backgroundColor: "{colors.indigo-fill}"
    textColor: "{colors.on-accent}"
    typography: "{typography.control}"
    rounded: "{rounded.sm}"
    padding: "5px 10px"
  button-primary-hover:
    backgroundColor: "{colors.indigo-fill-hover}"
  button-quiet:
    textColor: "{colors.text-secondary}"
    typography: "{typography.control}"
    rounded: "{rounded.sm}"
    padding: "5px 10px"
  filter-pill:
    textColor: "{colors.text-secondary}"
    typography: "{typography.label}"
    rounded: "{rounded.full}"
    padding: "0 10px"
    height: "28px"
  filter-pill-on:
    backgroundColor: "{colors.indigo-wash}"
    textColor: "{colors.text}"
  input:
    backgroundColor: "{colors.panel}"
    textColor: "{colors.text}"
    rounded: "{rounded.sm}"
    padding: "5px 9px"
  popover:
    backgroundColor: "{colors.raised}"
    rounded: "{rounded.md}"
    padding: "5px"
  nav-item:
    textColor: "{colors.text-secondary}"
    rounded: "{rounded.sm}"
    padding: "6px 8px"
  nav-item-current:
    backgroundColor: "{colors.hover}"
    textColor: "{colors.text}"
  job-row:
    height: "{spacing.row}"
    padding: "0 16px 0 24px"
  tag:
    textColor: "{colors.text-secondary}"
    rounded: "{rounded.full}"
    padding: "0 7px"
  dialog:
    backgroundColor: "{colors.raised}"
    textColor: "{colors.text}"
    rounded: "{rounded.lg}"
    padding: "20px"
---

# Design System: job-watch

## Overview

**Creative North Star: "The Quiet Work Queue"**

job-watch is a work app, not a job board. It looks like a well-kept issue tracker: a sidebar of views on the left, a dense list on the right, and the newest run's roles at the top of that list. The page answers "what appeared since I last looked?" before anything else. The calm comes from near-black surfaces separated by hairlines rather than shadows, cool greys for everything secondary, and one indigo that marks what needs attention.

Density is a feature. A job is one 42px row with company tile, company, title, location, site, first-seen time and a bookmark. Rows group by recency: New in the latest run, then Today, Yesterday, This week and Earlier. Filters are small pills that open menus with counts. Motion is quick and functional. Views cross-fade, menus pop from their pill, rows settle in with a short stagger, and a bookmark flies to the Tracker nav item. Nothing animates for decoration.

The system rejects the job-board card feed, any themed costume (the newspaper-supplement direction was tried and rejected), and yellow anywhere. Dark is the default; the light version follows the device setting and keeps every role.

**Key Characteristics:**
- Near-black tonal layers (bg, sidebar, panel, hover, raised) divided by 1px hairlines.
- One indigo accent for new markers, active filters, checked boxes, the primary action and the Applied stage.
- Inter at small, crisp sizes (12 to 16.5px), tabular numerals throughout.
- Dense grouped rows, recency first.
- Status shown by one family of circular stage icons, never by text badges alone.

## Colors

Cool, low-chroma greys with a single indigo accent and three muted status hues. Dark values are canonical; light values are listed below and switch with `prefers-color-scheme: light`.

### Primary
- **Indigo** (#7b7ff6; light #5b5fe6): new-item dots, the "New in the HH:MM run" group marker, focus rings, the caret, and the Applied stage.
- **Indigo Fill** (#5b5fe6 in both modes): every indigo surface under white text: the primary button, the logo tile, checked menu boxes and the flying bookmark.
- **Bright Indigo** (#9da0ff; light #4a4ed8): selected values inside filter pills, and the New group heading text.
- **Indigo Wash** (rgb(123 127 246 / .14); light rgb(91 95 230 / .1)): background of active filter pills, the current nav pill on phone, text selection, the input focus halo, and the flash on a row that just moved.

### Neutral
- **Ground** (#0d0e11; light #fbfbfc): page background.
- **Sidebar** (#111216; light #f4f4f6): the sidebar, one step lighter than the ground.
- **Panel** (#15161b; light #ffffff): inputs, default buttons.
- **Hover** (#1c1d23; light #f0f0f3): row and item hover, the current desktop nav item, skeleton bars.
- **Raised** (#1f2026; light #ffffff): popovers and dialogs.
- **Hairline** (#24252c; light #e8e8ec): row dividers, sidebar and header borders.
- **Strong Hairline** (#31323a; light #dcdce2): control borders, tag outlines, the shadow's 1px ring.
- **Text** (#ececef; light #1b1c21), **Secondary Text** (#a4a6b0; light #5d5f69), **Tertiary Text** (#8a8c97; light #696b76): three text levels; tertiary is for counts, timestamps and placeholders.

### Status
- **Green** (#4cb782; light #2f9e66): data is fresh (status dot), Offer stage.
- **Orange** (#f0884a; light #d9702f): data is stale, Interviewing stage.
- **Red** (#eb5757; light #d64545): failed boards link, closed postings, Rejected stage.
- **Grey** (#8a8c96, both modes): Saved and Withdrawn stages.

### Named Rules
**The One Indigo Rule.** Indigo is the only hue that is not a status. If something is coloured and it is not a stage or a freshness signal, it is indigo, and it means new, selected or primary.

**The No Yellow Rule.** No yellow or mustard anywhere in the palette, in either mode. Orange (#f0884a) is the warmest hue allowed.

## Typography

**Font:** Inter (self-hosted variable woff2, weights 100 to 900), falling back to `ui-sans-serif, system-ui, sans-serif`. Character variants `cv11` and `ss01` are on, and all numerals are tabular so counts and times line up. One family does every job; hierarchy comes from weight (500 to 650) and small size steps, not from a display face.

### Hierarchy
- **Headline** (600, 16.5px, -0.01em): view titles in the sticky header and dialog titles. The count beside it is 13px/500 in tertiary text.
- **Brand** (650, 14.5px, -0.01em): the "job-watch" wordmark only.
- **Body** (400, 13.5px, line-height 1.5): job titles, row content, everything by default.
- **Control** (550, 13px): buttons and menu items.
- **Label** (500, 12.5px): filter pills, group headings (600), field labels, secondary metadata, footnotes.
- **Caption** (500, 12px): nav counts, the sidebar section heading "Applications" (550), run status.

Tags are 11.5px/500 and company initials 11px/650; both are fixed to their components.

## Layout

- **Shell:** a two-column grid, `232px` sidebar plus fluid main. The sidebar is sticky at full height; the main header is sticky with a translucent ground (88% mix) and a 10px backdrop blur.
- **Gutters:** 24px horizontal on desktop, 14px on phone. Header row is 52px minimum with 12px padding.
- **Rows:** job rows are 42px minimum on a seven-column grid (tile 22px, company 120 to 170px, title fluid, location up to 190px, site 108px, first seen 78px, bookmark 34px) with 12px gaps. Tracker rows are 46px.
- **Rhythm:** 6px between pills and inside controls, 8px for icon-to-text and small groups, 12px between columns and form fields, 18px above a group heading.
- **Breakpoints:** at 1100px the site column drops. At 860px the sidebar becomes a sticky top bar with horizontally scrolling pill navigation, the search moves to its own full-width line, and rows collapse to tile, title with a metadata subline, and bookmark.

## Elevation & Depth

Flat by default. Depth comes from tonal layering (ground, sidebar, panel, hover, raised) and 1px hairlines. Only things that float above the page cast a shadow.

**Shadow Vocabulary:**
- **Float** (`0 12px 32px -12px rgb(0 0 0 / .6), 0 0 0 1px #31323a`; light `0 12px 32px -14px rgb(20 20 40 / .22), 0 0 0 1px #dcdce2`): popovers and dialogs. The 1px ring replaces a border.
- **Flyer** (`0 8px 20px -6px rgb(0 0 0 / .5)`): only the bookmark tile in flight to the Tracker.
- **Status halo** (`0 0 0 3px` of the dot colour at 15%): the run status dot.

**The Hairline Rule.** Rows, the sidebar and the header separate with a 1px line, never a shadow. A shadow means the element floats.

## Shapes

Small, consistent radii. 6px is the default for buttons, inputs, nav items, avatar tiles, the logo and the focus ring. 4px for checkboxes and the `/` key hint. 10px for popovers, 12px for dialogs. Pills and tags are fully rounded (999px). Dots are 6 to 7px circles. Borders are always 1px. A dashed border means "not set" or "not yet": inactive filter pills, tags for roles outside the user's places, and the Saved stage icon.

## Components

### Buttons
Quiet and compact. 13px/550, 5px 10px padding, 6px radius, 1px strong-hairline border on panel. Hover moves to the hover tone; active scales to .97.
- **Primary:** Indigo Fill (#5b5fe6, darker than the accent so white text keeps 4.5:1) and border, white text; hover deepens to #4f53d8 (light #4a4ed8). One per view (Add application, dialog submit).
- **Quiet:** no border or fill, secondary text; hover gains the hover tone. Used for export and import in the tracker header.
- **Icon:** 5px padding, a single 16px stroke icon.

### Filter pills and menus
The filter row's signature. 28px tall, fully rounded, 12.5px/500. Off: dashed strong-hairline border, secondary text. On: solid, transparent border, Indigo Wash fill, value in Bright Indigo. Native selects reuse the pill with `field-sizing: content`. A pill opens a popover (raised, 10px radius, Float shadow, 5px padding, min 220px, max 340px tall) of 6px 8px items, each with a 15px checkbox (indigo when checked) and a right-aligned count; zero-count items fade to 45%.

### Inputs
Panel fill, 1px strong-hairline border, 6px radius, 5px 9px padding. Hover border goes to tertiary text; focus sets an indigo border and a 3px Indigo Wash halo. Search carries a 15px icon on the left and a `/` key hint on the right. Tracker notes are borderless until hovered.

### Navigation
Sidebar items are 6px 8px, 6px radius, secondary text with a 16px stroke icon and a right-aligned count. Hover and current both use the hover tone with full text colour. Tracker stages appear as indented sub-items with their stage icon. A 7px indigo dot marks New when there is something new. On phone the items become bordered pills and the current one takes Indigo Wash.

### Job row (signature)
Company initials on a 22px hue-hashed tile (`hsl(h 42% 34%)`, the hash skipping 40-80° so no tile is yellow or olive; white 11px/650), company in 550, title as the link, location and site in secondary text, first-seen right-aligned in tertiary 12.5px, then a 28px bookmark button. New rows add a 6px indigo dot before the title. Tags (11.5px, 18px tall, fully rounded) sit after the title: dashed for outside the user's places, red-tinted for closed postings. Hover fills the row with the hover tone.

### Stage icons
One 15px circular family, coloured by stage: Saved dashed ring (grey), Applied ring with dot (indigo), Interviewing half-filled (orange), Offer filled with check (green), Rejected filled with cross (red), Withdrawn ring with bar (grey). In tracker rows the icon is also the status control: an invisible select sits over it.

### Dialogs
Raised, 12px radius, 20px padding, max 460px, Float shadow over a 45% black backdrop. Open with a .22s pop (6px rise, .98 scale); close with a .14s ease-in. Fields are 12.5px/500 labels above inputs, 12px apart; actions align right.

## Do's and Don'ts

### Do:
- **Do** keep indigo (#7b7ff6) for new, selected and primary only; every other colour is a stage or freshness signal.
- **Do** separate rows and regions with 1px hairlines (#24252c) and reserve the Float shadow for popovers and dialogs.
- **Do** lead every list with the newest run's group, marked by the indigo dot.
- **Do** use the dashed border to mean "not set" or "not yet", as on inactive pills, outside-place tags and the Saved stage.
- **Do** show stage with the circular stage icon family.
- **Do** use 16px stroke icons (1.7 stroke, round caps) from the inline SVG sprite.
- **Do** keep numerals tabular and sizes between 11 and 16.5px.
- **Do** ease UI motion with `cubic-bezier(0.16, 1, 0.3, 1)` and keep UI transitions at or under 240ms.
- **Do** define every surface and text colour for both dark and light.

### Don't:
- **Don't** use yellow or mustard anywhere, in either mode.
- **Don't** turn jobs into cards, tiles or a feed; a job is one row.
- **Don't** add a display face, a second family, gradients or a themed costume.
- **Don't** add a second accent hue.
- **Don't** put shadows on rows, the sidebar, the header or buttons.
- **Don't** use text glyphs or emoji as icons.
