---
name: hermes-gateway-operations
description: Use when restarting or checking the Hermes gateway.
version: 1.0.0
author: Hermes Agent
license: MIT
tags: [Hermes, gateway, launchd, restart]
metadata:
  hermes:
    tags: [Hermes, gateway, launchd, restart, operations]
    related_skills: [hermes-model-provider-config, hermes-cron-operations]
---

# Hermes Gateway Operations

Status checks, restarts, and config-reload semantics for the Hermes messaging gateway (Discord, Telegram, WhatsApp, and other platforms).

## When to Use

- "Restart the gateway", "is the gateway running?", "why did the bot stop responding?"
- After rotating provider credentials or changing an endpoint, when the change must reach live traffic.
- Checking which profile's gateway is running.

## Read the state first

```bash
hermes gateway status   # plist path, supervision kind, live PID
hermes gateway list     # every profile and its gateway state
```

On macOS the gateway is a launchd agent (`~/Library/LaunchAgents/ai.hermes.gateway.plist`) with KeepAlive; operational logs live in `~/.hermes/logs/gateway.log` and `gateway.error.log`.

`hermes gateway status` prints the launchd-supervised PID, which on macOS is the `osascript` wrapper — not the gateway process itself. The live process is the `pid` in `~/.hermes/gateway.pid` (JSON, carries `start_time` as well). After a restart, prove the process actually turned over by comparing `ps -o lstart= -p <pid>`, not just the status PID.

## Restarting

Run it from a shell **outside** the gateway — Terminal.app, iTerm, or SSH:

```bash
hermes gateway restart
```

The CLI is drain-aware: the gateway refuses new turns, waits for in-flight runs, exits, and launchd relaunches it. Expect roughly 5–15 seconds of downtime; the chat session is persisted and resumes.

### The self-restart guard

Hermes' terminal tool refuses every gateway-lifecycle command issued from inside the gateway process: `hermes gateway restart|stop|uninstall`, `launchctl kickstart`/`bootstrap`, and signals sent to the gateway process (including `SIGUSR1`, the drain-aware restart signal). It matches on the command string, so even `--help` on a lifecycle verb is refused. The reason is mechanical: the gateway's shutdown signal reaches the command's own process tree, so the restart can never finish and a retry can loop.

Do not reword the command, switch launchctl verbs, or schedule a detached signal to evade the guard. Give the user the one-line command and tell them the session survives the bounce.

## Config reload semantics

- `config.yaml` model/provider/fallback changes: the next CLI or gateway turn reads them.
- Credential and endpoint changes supplied through the process environment: read at process start only; a running gateway keeps the old values until restarted.
- After the bounce, verify `hermes gateway status` shows a new PID and `hermes fallback check --live` reports `ready`.

## Pitfalls

- `kickstart -k` or SIGTERM drops in-flight turns; the CLI's drain-aware restart is the supported path.
- A wedged event loop cannot handle SIGUSR1; the CLI already falls back to a bounded SIGTERM→SIGKILL and lets launchd relaunch — do not hand-roll that sequence.
- Restarting to pick up a change that only touches `config.yaml` is usually unnecessary; reserve restarts for credential rotation and service trouble.
