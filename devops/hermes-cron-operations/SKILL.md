---
name: hermes-cron-operations
version: 1
author: Hermes Agent
license: MIT
description: Diagnose failing Hermes cron jobs and harden their runs.
metadata:
  hermes:
    tags: [cron, scheduler, debugging, automation]
    related_skills: [himalaya-gmail, hermes-config-hygiene]
---

# Hermes cron jobs: diagnose failures, harden runs

## When to Use

- A scheduled job reports failure, stops delivering, or delivers an empty message.
- Writing or editing a cron prompt that shells out to scripts, network calls, or a TUI.
- Any job that must stay silent when there is nothing new.

## Diagnose in this order

1. **List the jobs** — `cronjob_manage(action='list')`. Record `job_id`, `schedule`,
   `deliver`, `last_status`, `last_error`, `last_run_at`, `last_delivery_error`.
   `last_delivery_error` (e.g. a 404) means the run worked but the channel is gone —
   a different bug from a failed run.
2. **Read the execution record** — this separates `failed` from `completed` and shows
   how long the run actually took:
   ```bash
   sqlite3 ~/.hermes/cron/executions.db \
     "SELECT claimed_at, finished_at, status, error FROM executions \
      WHERE job_id='<id>' ORDER BY claimed_at DESC LIMIT 5;"
   ```
   A run that lasts **1–2 seconds** died before doing any work — go straight to
   "Pinned model and provider eligibility" below. A run lasting minutes is the
   hang / lease problem, not entitlement.
3. **Read the rendered run** — `ls -lt ~/.hermes/cron/output/<job_id>/ | head`, then
   read the newest `.md`. It carries the full prompt, the pre-run script output, and
   the terminal exception. A file titled `(FAILED)` is the scheduler's own record.
4. **Find the slow or dead tool call** — grep `~/.hermes/logs/agent.log` for the
   session id from that window for `tool ... completed (<secs>s)` and `Turn ended:`.
   `interrupted_by_system(session_turn_lease_lost)` means the turn outlived its
   lease and was killed mid-call.
5. **Reproduce by hand** — run each command in the prompt with `time` and a timeout.
   Do not guess which step hung; the log gives you the duration, the shell gives you
   the current behaviour.

## What actually breaks jobs

- **`RuntimeError: agent reported failure` with no message is not a model error.**
  It means the turn died without producing a final response. Chase the slow tool
  call, not the prompt's logic.
- **One unbounded command can consume the whole lease.** A single terminal call
  running for many minutes is enough for the scheduler to kill the turn and record a
  generic failure. Every command in a cron prompt gets `timeout <seconds>`.
- **Inline code in prompts is re-derived on every run.** Placeholders go
  unsubstituted and formats drift (e.g. an IMAP `SEARCH` built with an ISO date —
  IMAP wants `dd-Mon-yyyy` and returns `BAD [Could not parse command]`). Move logic
  into a committed script under `~/.hermes/scripts/` and call that with a timeout.
- **TUIs hang forever with no TTY.** Bare `himalaya`, editors, pagers. Always pass a
  subcommand and non-interactive flags.
- **Hand-rolled protocol code loses to the configured client.** Prefer the CLI that
already owns the credentials (`himalaya envelope list --json`) over an inline snippet
that re-implements IMAP and re-reads the password out of Keychain. Measured on the
same mailbox: 3.3 s vs 50 s, and only the CLI version was correct. A second hardcoded
lookup keychain key is a second thing that can disappear.
- **Silent jobs hide their own failure.** A job designed to send nothing when idle
  will also send nothing when it breaks; check `last_status` and the output dir rather
  than assuming quiet means healthy.
- **A checkpoint that only advances on a successful report makes the next run
  re-read the same window.** Update the checkpoint unconditionally at the end.

## Pinned model and provider eligibility

A job can pin its own `model` + `provider` (set at creation, or later with
`hermes cron edit`). A pinned job ignores the global model **and** the
`fallback_providers` chain, so a problem with that one key or plan kills every
run at the first API call — the task never starts.

Signature: `last_status: error`, every execution `failed` in **1–2 seconds**,
failure streak in the tens, an error like `HTTP 403 … AccessDenied.Unpurchased`,
and a prompt that has not changed.

1. Read the pin from `~/.hermes/cron/jobs.json` (`model`, `provider`) or the
   `cronjob_manage(action='list')` row.
2. Probe the key directly. `GET {base_url}/models` lists what the account can
   *see*, not what it can *call* — a one-token chat completion is the real test,
   and repeat it per candidate model. A whole plan can be de-provisioned, so
   every model on that provider may answer `Unpurchased` even though the key
   still authenticates.
3. Repoint the job from the CLI — `cronjob_manage` has no model/provider
   parameter:
   ```bash
   hermes cron edit <job_id> --model <model> --provider <provider>
   ```
4. Match the model's modality to the job. A run that must read screenshots needs
   an image-input model; `GET /v1/models` exposes `input_modalities`, and a
   text-only "pro" tier silently makes that visual gate unenforceable.
5. Re-check `fallback_providers` in `config.yaml` in the same pass. A dead
   fallback is invisible until the primary fails, and a chain whose entries all
   point at the same exhausted plan protects nothing.
6. A long-failing job is usually resumable in one run: maintenance prompts
   derive their window from `git log` or a state file, so fire a single
   catch-up instead of backfilling run by run.

## Hardening rules for a cron prompt

1. Self-contained: the job runs in a fresh session with no chat context. State the
   goal, the exact commands, and the output shape.
2. One bounded command per step; on timeout, report the step and continue instead of
   abandoning the run.
3. Silence contract: an exact token for nothing-to-report, with nothing else in the
   message.
4. Delivery target explicit — chat-created jobs often carry no origin. Verify with a
   test fire and read `last_delivery_error`.
5. Keep the final checkpoint-update step unconditional.

## Verify a fix

- `cronjob_manage(action='run', job_id=...)` fires in the background; the outcome
  re-enters the conversation. Do not poll for it.
- Confirm the new execution row is `completed` and the delivered text matches the
  expected shape; then let the next scheduled fire confirm it independently.

## Pitfalls

- Job IDs are opaque — always list before acting, never guess one.
- A pre-run script's stdout is injected into the prompt. If the prompt also fetches
  the same data itself, two divergent copies reach the model; keep one source.
- Cron sessions are not normal chat sessions: they cannot ask questions, and their
  final response is the only thing delivered. Put the answer in the final response,
  never in a side effect.
