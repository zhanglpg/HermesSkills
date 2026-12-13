---
name: morning-briefing
description: Use when editing the 07:40 Morning Briefing cron.
version: 1.0.0
author: Hermes Agent
license: MIT
platforms: [macos]
metadata:
  hermes:
    tags: [cron, briefing, github, discord]
    category: productivity
---

# Morning Briefing (07:40 cron)

## When to Use

Adding, removing, or debugging a section of the 07:40 "Morning Briefing" —
e.g. "add tracking of <repo> to the morning brief".

## The chain

- Cron job **Morning Briefing** — `job_id c0495632bdfa`, schedule `40 7 * * *`,
  delivered to Discord channel `1491305178748424234`.
- The job's `script` is `~/.hermes/scripts/morning-briefing.py`, a thin wrapper
  that runs `~/.hermes/scripts/morning-briefing.sh` with `timeout=300` and
  prints its stdout. The cron prompt says "deliver as-is", so **all content
  lives in the bash script** — never edit the prompt to change a section.

## Sections, in order

1. Greeting + Beijing time.
2. Today's Schedule — `remindctl show today --plain`, guarded by a 20 s timeout.
3. Gmail — `~/.hermes/scripts/email-summary.py`, guarded by 60 s.
4. Your Projects Update — GitHub table, see below.
5. Hacker News top 10 via the Firebase API (Jina fallback).
6. Weather — `wttr.in` for Hangzhou and San Jose, falling back to
   `~/.hermes/scripts/wx-openmeteo.py LAT LON IANA_TZ` (Open-Meteo) when wttr
   returns empty or its literal `weather data source not available` string.
   `get_weather` in the script does the wttr→Open-Meteo handoff.

## GitHub project table

- The watchlist is the `REPOS` list inside the heredoc in
  `morning-briefing.sh` (~line 69). Add a `"owner/name"` line; nothing else
  changes and the cron job needs no edit.
- State lives in `~/.hermes/cron/github-state.json`, keyed by repo *basename*
  (`open-guardrail`), merged rather than overwritten so a failed fetch keeps
  the previous baseline.
- First run after adding a repo shows no `(+N)` delta — expected, not a bug.
- Columns: stars, open issues, open PRs, latest commit subject truncated to 32
  chars. Table is fixed-width (`W_REPO=22`); a longer repo name breaks alignment.

## Pitfalls

- **The script deliberately has no `set -e`.** Every section degrades on its
  own so one network hiccup cannot kill the brief. Keep that pattern: any new
  section needs its own inner `timeout` and an empty-output fallback.
- **The wrapper's 300 s is the hard ceiling.** A section that hangs without its
  own timeout takes the whole briefing down; the existing fixes are the 20 s
  `remindctl` guard and the 60 s email guard.
- **wttr.in outages are silent:** it exits 0 while printing `weather data source
  not available`, so an `|| echo N/A` guard never fires — the junk string lands in
  the brief. Match the body, not the exit code. Open-Meteo is the working fallback;
  `python3 ~/.hermes/scripts/wx-openmeteo.py 30.2741 120.1551 Asia/Shanghai` is the
  quick check.
- **`open_issues_count` includes pull requests.** The script subtracts the PR
  count it fetched — but see the known bug.
- **GitHub API auth:** the table authenticates with `GITHUB_TOKEN`/`GH_TOKEN`, else `gh auth token` (5000 req/h), falling back to anonymous (60 req/h). The anonymous quota is shared per IP, so repeated test runs exhaust it and the **last repos in the list** render as `ERR / API error` rows — not a repo problem. Don't rerun the script repeatedly to "fix" a row; check `curl -s https://api.github.com/rate_limit` first.
- **Repo names are case-sensitive in the API path:** `open-agent-infra/RSInfer`, not `resinfer` — a wrong case returns 404 and is easy to mistake for a missing repo.

## Known bug (unfixed)

`gh_get(".../pulls?state=open&per_page=1")` returns at most one item, so the
`PRs` column is effectively a boolean (0 or 1) and `real_issues = open_issues − 1`
overstates the issue count by `(actual open PRs − 1)`. Fix by reading the
`Link: <...&page=N>; rel="last"` header, or by using the search API
(`/search/issues?q=repo:OWNER/NAME+is:pr+is:open`) and taking `total_count`.

## Verify

```bash
timeout 300 bash ~/.hermes/scripts/morning-briefing.sh | sed -n '/Your Projects Update/,/Hacker News/p'
```

Check the new row appears and `github-state.json` gained its key. Do not fire
the cron job just to test — that posts the entire briefing to the channel.
