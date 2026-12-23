---
name: trail-races-dashboard
version: 1
author: Hermes Agent
license: MIT
description: Maintain the 20–35 km trail races dashboard.
metadata:
  hermes:
    tags: [trail-running, dashboard, github-pages, cron]
---

# Trail Races 20–35 km dashboard

## When to Use

Load this when the user asks to add/update a race, change the dashboard, debug
the daily update, or adjust reminder timing for the 20–35 km trail race board.

## What and where

- Site: `https://zhanglpg.github.io/trail-races/`
- Repo dir: `~/claudews/zhanglpg.github.io/trail-races/`
- Files: `index.html` (single-file React), `races.json` (source of truth),
  `data.js` (generated), `update.py` (updater), `README.md`.
- Hermes cron: job `ceba0ab6ea26`, daily 08:10, `no_agent`, deliver this
  Discord channel, script `~/.hermes/scripts/trail-races-update.py`
  (thin `runpy` wrapper; the scheduler rejects symlinks escaping scripts/).

## Visual system

Light "trail field guide" theme: paper `#f3eee2`, ink `#18231c`, forest
`#1f4d3a`, sunrise `#d9552b`; system serif display + mono data, **no Google
Fonts**. Hero has inline `Topo` contour SVG and a `NextUp` panel driven by
`nextMilestones()` (next lottery/close/my race date).

Cards: coloured date spine (region colour, `TBA`/`TBD` for TBA dates), rotated
status stamp, metrics, climb-density bar (`climb/distance` m/km), countdown
strip, logbook rows, why quote, tags, actions. The date spine and card date
labels include the weekday (`周日`…`周六`); multi-day estimated dates keep
their `date_text` range. Personal entries add `is-mine` + `.my-bib`. Ledger = 5 stats; on mobile the last item spans both
columns and tabs wrap (don't use horizontal scroll). Ledger counts must
partition the board: `upcoming` includes `lottery`, so open + upcoming +
ended = total; `我的报名` is an overlapping personal slice.

**Default view is 全部** (`useState("all")`), not 可报名 — the user wants the
full list on load. Keep 可报名 as a filter tab. After changing a default,
verify the active tab and card count on the live page.

Pitfalls:
- Don't use `.sub` as a generic class: `.hero .sub` is the subtitle; a global
  `.sub` recolours `.next-item.sub` to dark text on the dark-green panel.
- `fmtCutoff()` already returns `7h` / `6h10`; don't append another `h`.
- Keep `nextMilestones` limited to actionables: lottery (my/lottery),
  registration close (open), and race date (my entry only).

## Daily update contract

`update.py` writes `races.json` + `data.js`, commits/pushes, and prints ONLY
milestone text. Empty stdout means the cron sends nothing. Milestones:
registration opens; closes at T-14/T-3/T-1/day; lottery result; race at
T-30/T-7/T-1/day; and status flips open→sold_out/closed or back.

```bash
cd ~/claudews/zhanglpg.github.io/trail-races
python3 update.py --dry-run    # statuses + today's due reminders
python3 update.py --no-push    # local data only
python3 update.py              # publish
```

## UTMB status parsing pitfall

Do NOT scrape visible labels such as `Registrations open` / `Registrations
closed` from UTMB pages: both strings exist in the Next.js i18n dictionary on
every page, so a page-wide marker check always matches the wrong one. Instead
fetch one UTMB event page, brace-parse each `{"continent":...}` event object,
and read `status.status` (`registration_open` / `registration_closed` /
`registration_sold_out`) plus `dateBegin`; match by `utmb_tenant` AND year.
Only confirmed-date races get auto status; TBA races stay curated.

## Checking a race's registration status

For a race outside the board, or a manual status check, follow
`references/registration-status-checks.md`: official vs partner channels,
sold-out signals, and qualification-deadline caveats.

## Personal entry status

`my_status` (`registered` / `confirmed`), `my_note`, `my_updated` drive the
"我的报名" tab and the card badge. A curated `registration.status` of
`lottery` / `closed` / `sold_out` must NOT be overwritten by UTMB's generic
`registration_open`; `update.py` preserves those curated states.

## Adding a race

Append to `races.json` with `id`, names, `region` (中国内地/香港/台湾/日本/韩国),
`date` or `date_text` + `date_status` (confirmed/estimated/tba), `distance_km`
(20–35 only), `climb_m`, `cutoff_h`, `category`, `series`, `stones`,
`registration{status,opens,closes,lottery,url,entry_url,note}`, `why`,
`source_url`, `verified_at`. UTMB races also need `utmb_tenant`. Run
`update.py --no-push`, inspect, then commit.

## Verification

- `curl -s -o /dev/null -w '%{http_code}' https://zhanglpg.github.io/trail-races/` → 200
- `curl -s https://zhanglpg.github.io/trail-races/data.js | head -c 120`
- `gh api /repos/zhanglpg/zhanglpg.github.io/pages/builds/latest --jq '.status'` → built
- `sqlite3 ~/.hermes/cron/executions.db "SELECT status FROM executions WHERE job_id='ceba0ab6ea26' ORDER BY claimed_at DESC LIMIT 1;"`

GitHub Pages caches HTML/data for ~10 min; verify with `?cb=$RANDOM` before
re-deploying.
