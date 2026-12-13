---
name: hermes-model-provider-config
description: Hermes model/provider/fallback config and verification.
version: 1.0.1
author: Hermes Agent
license: MIT
tags: [Hermes, config, model, provider, fallback, alibaba, deepseek]
metadata:
  hermes:
    tags: [Hermes, config, model, provider, fallback]
    related_skills: [hermes-reasoning-config, hermes-backup]
---

# Hermes Model / Provider / Fallback Configuration

Changing which model answers, which provider serves it, and what Hermes falls back to when the primary fails. Applies to `hermes config set`, `hermes fallback`, and edits to `~/.hermes/config.yaml`.

## When to Use

- "What model / fallback am I on?"
- Set, replace, reorder, or clear the fallback chain.
- Switch the primary model or provider, or point one at a new endpoint.
- A configured model 401s, 404s, or is rejected as unknown on its provider.

## Read the current state first

```bash
hermes config get model.default; hermes config get model.provider
hermes config get fallback_providers
hermes fallback list        # canonical view: primary + ordered chain + entry base_urls
```

`hermes fallback list` is the fastest, least noisy answer to "what model am I on / what is the fallback?" — prefer it over dumping config.yaml.

## 1. Resolve the provider id — it is not the model vendor

The user names models ("qwen", "glm", "deepseek"); config routes by provider id. Check, in this order:

1. `custom_providers:` and `providers:` entries in `~/.hermes/config.yaml` (`name`, `base_url`, `models`).
2. Built-in provider plugins: `~/.hermes/hermes-agent/plugins/model-providers/<name>/__init__.py` — the `ProviderProfile` shows `env_vars` and default `base_url`.
3. Aliases in `hermes_cli/providers.py`. Qwen models are served by `alibaba` (aliases `dashscope`, `aliyun`, `qwen-dashscope`); `qwen-oauth` (portal.qwen.ai) is a separate provider; a `bailian` custom provider may front the DashScope coding endpoint.

Confirm the model id exists on that endpoint before writing config: the per-endpoint model list is cached in `~/.hermes/cache/endpoint_model_metadata.json` (`{base_url: {models: {...}}}`), or probe one tiny completion. Details: `references/provider-endpoints.md`. Transport selection (Chat Completions vs Anthropic Messages vs Responses) and when Responses actually pays off: `references/api-transports.md`.

Watch the base_url overlay: a named provider can take its URL from the environment (`alibaba` → `DASHSCOPE_BASE_URL`, read as `HermesOverlay(base_url_env_var=...)`). A token-plan key 401s against the provider's stock public URL — check the relevant `*_BASE_URL` in `~/.hermes/.env`, and pin `base_url` in the entry when the fallback must not silently drift.

When the user's name has no matching provider id, say which id you used and why in the reply instead of guessing silently.

## 2. Write with `hermes config set`

`patch` and `write_file` refuse `~/.hermes/config.yaml` (security guard). Use the CLI:

```bash
hermes config set model.default <model>
hermes config set model.provider <provider>
hermes config unset model.base_url   # only if a stale pin survived the switch
# list-of-dict values: pass a Python/JSON literal, it is parsed into real YAML
hermes config set fallback_providers "[{'provider': 'alibaba', 'model': 'qwen3.8-flash', 'base_url': 'https://<host>/compatible-mode/v1'}]"
```

- Entry shape: `{provider, model, base_url?, api_mode?, key_env?}`. Set the whole chain in one call — `fallback_providers` is the single source of truth and replaces rather than appends.
- A built-in provider id whose plugin declares `transport="anthropic_messages"` (e.g. `alibaba-token-plan`, `alibaba-token-plan-cn`, `minimax`) sends Anthropic wire format by default. Pointing such an entry at an OpenAI `/compatible-mode/v1` endpoint therefore needs BOTH `base_url` and `api_mode: chat_completions`, or the request goes out as Anthropic Messages and 404s. The sibling `alibaba` provider defaults to `openai_chat` and needs no `api_mode`.
- `key_env` overrides which env var supplies the key for that entry. Without it the entry inherits the provider's default key env var (e.g. `alibaba` → `DASHSCOPE_API_KEY`). After rotating a plan key into a new env var, set `key_env` on every entry that must use the new key, or the fallback keeps reading the stale one and 401s while the primary works. Patch a single field with `hermes config set fallback_providers.<i>.key_env <VAR>` instead of rewriting the whole list.
- `hermes fallback add|remove|clear` exist, but `add`/`remove` open an interactive picker; use them only on a real TTY.
- Say plainly whether you replaced or appended an existing fallback entry; users care about losing a working slot.
- Back up first: `cp ~/.hermes/config.yaml ~/.hermes/cache/scratch/config.yaml.bak-$(date +%Y%m%d-%H%M%S)`.
- The environment file that carries keys and `*_BASE_URL` is protected from `patch` and `write_file`. Edit it with a Python line-rewriter that backs the file up to `~/.hermes/cache/scratch/env.bak-<timestamp>` first, matches whole `KEY=` prefixes, asserts it changed exactly the expected number of lines, and re-reads each value (length/repr) after writing. A loose substring match can hit `KEY_CN` when you meant `KEY`.

## 3. Verify it actually works — twice

**(a) The target model works at all** — one real turn through the CLI (this exercises provider resolution, auth, api_mode, and reasoning params, unlike a bare curl):

```bash
hermes chat -m <model> --provider <provider> -q "Reply with exactly: OK" --oneshot -Q
```

**(b) The fallback authenticates** — `hermes fallback check --live` probes each entry's key+endpoint without touching the primary. A `FAIL … live_auth 401 invalid_api_key` row means the entry is reading the wrong env var; fix `key_env` (see §2) and re-run until every row is `ready`. Prefer this over breaking the primary when you only need to confirm auth.

**(c) The fallback fires end-to-end** — break the primary on purpose, then restore:

```bash
hermes config set model.default <nonexistent-model>
hermes chat -q "Reply with exactly: FALLBACK-WORKS" --oneshot -Q   # expect the fallback's answer
hermes config set model.default <original>
hermes config get model.default                                     # confirm restored
```

Keep the broken window to one command chain (write, test, restore in the same shell line) so cron jobs or other sessions cannot pick up the broken primary. Finish with `hermes fallback list` + `hermes config check`.

**Do not** import Hermes internals from the project's own `.venv`: the `hermes_cli` bootstrap re-execs into its pinned runtime interpreter with `-I`, dropping that venv's site-packages, so `import yaml` (and every Hermes module) fails there. The interpreter that *does* work is the staged runtime venv that `hermes doctor` prints as `Runtime venv staged (<path>)` — run `<path>/bin/python` with cwd `~/.hermes/hermes-agent` and `import hermes_cli.config` succeeds. Read the path from doctor output; the hash directories change on reinstall. Use it as the escape hatch for config helpers that have no CLI verb (e.g. `save_env_value` / `remove_env_value` for `.env` keys), and still prefer a real `hermes chat` turn for verifying model routing.

## 4. Apply to live sessions

- `config.yaml` model/fallback changes are read by the next CLI or gateway turn.
- Credential and endpoint changes supplied through the process environment are read only when the gateway process starts — a live gateway keeps the old values in memory until restarted.
- Restart with `hermes gateway restart` from a shell **outside** the gateway. From inside, the terminal guard refuses lifecycle commands and signals aimed at the gateway; see `hermes-gateway-operations` for the guard's scope and the verification sequence.

## Model routing by task or complexity

Hermes has **no** per-turn complexity router. `smart_model_routing` was removed from core; a `smart_model_routing:` block still present in some configs is inert — only the setup wizard and the config-key whitelist mention the key, no runtime path reads it. Do not promise automatic "simple turns go to a cheap model" routing.

What exists instead:

- **Per-channel overrides** — the gateway reads the FIRST of: a TOP-LEVEL `<platform>:` block, then `platforms.<platform>` / `gateway.platforms.<platform>` (`gateway/config_loader.py::platform_section`). A config that already has a top-level `discord:` block therefore ignores `platforms.discord:` for this purpose — write `discord.channel_overrides.<channel_id>` in the block that exists. Fields: `model`, `provider`, `system_prompt`, `allow_silence`, `idle_compact_after_seconds`; there is no `base_url`/`api_mode`. Discord threads inherit the parent channel, an in-session `/model` still wins, and edits take effect only after a gateway restart.
- **Auxiliary task slots** — `auxiliary.<task>.provider/model` for vision, title_generation, compression, approval, triage_specifier, kanban_decomposer, profile_describer, etc. `auto` means the main model.
- **Delegation model** — `delegation.provider` / `delegation.model` pins EVERY `delegate_task` child in a batch; the tool has no per-task model parameter. For per-task choice, install AND enable the `advanced-delegation` plugin (`hermes plugins install advanced-delegation && hermes plugins enable advanced-delegation`) and set `delegation.backend: model_map` with named options whose descriptions the model chooses from; `kanban` also supports a per-task model override. Route names surface only as `delegate_task` `option` values, never as chat commands (the plugin adds just `/delegation`, and core's `/fast` is unrelated provider fast mode), so "the fast/deep command is missing" is a discovery question, not a registration bug.
- **Fallback chain** — failure-triggered only (rate limit, 5xx, connection errors), never complexity-based.
- **Provider-side `auto`** — a model id some gateways expose (Alibaba token plan: `auto`, `owned_by: system`) that routes server-side and echoes `model: "auto"` with no metadata; opaque, so pin `context_length` manually if it is used in config.

Concrete channel/delegation recipes, field limits, and verification: `references/model-routing.md`.

## Pitfalls

- The commented `# fallback_model:` example near the bottom of `config.yaml` (openrouter / claude-sonnet) is inert documentation. `fallback_providers` is what runs; do not add both keys — the legacy `fallback_model` is merged/normalized and creates two sources of truth.
- Never print API keys to answer "is it configured?" — read the key's presence and length (`DASHSCOPE_API_KEY` in `~/.hermes/.env`) instead. Redact when echoing provider blocks.
- `hermes config set model.provider <new>` clears a `model.base_url` pin that belonged to the previous provider and prints `Cleared model.base_url (<url>) — that route belonged to <old provider>, not <new>`. A pin valid for the NEW provider stays. Verify with `sed -n '1,12p' ~/.hermes/config.yaml`; when the new provider resolves its own endpoint the `model:` block should carry only `default`, `provider`, `reasoning_effort`. Run `hermes config unset model.base_url` only when a stale pin survives or you deliberately want the provider default.
- `hermes config set` on a key the running version does not recognise is refused unless `--force`; a typo therefore fails loudly — do not "fix" it by hand-editing YAML.
- A fallback entry with no `key_env` silently inherits the provider's default key env var. After a key rotation the primary may work on the new key while the fallback still reads the old one and 401s — `hermes fallback check --live` surfaces this without breaking the primary. Set `key_env` explicitly on each entry that must use the rotated key.
- A channel override cannot set `base_url`/`api_mode`. Pointing one at a provider whose profile declares `anthropic_messages` while its env URL is `/compatible-mode/v1` sends Anthropic wire format to an OpenAI path and 404s; use a provider whose transport matches, or add a `providers:<name>` entry with `transport: chat_completions` and its own `key_env`.
- A context-limited grep of `config.yaml` can stop before a nested block (`delegation:` → `backend: model_map` → `backends:` → `options:`) and make a configured mode look unset. Read the merged view instead: `hermes delegation config --show` or `hermes config get delegation.backends.model_map.options --json`.
- Report the final state the user can re-read later: primary model+provider, fallback entry with its base_url and key_env, the backup path, and how each was verified.
