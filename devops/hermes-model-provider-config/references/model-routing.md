# Routing models by channel, subagent, or side task

Hermes has no per-turn complexity router (see SKILL.md: `smart_model_routing` is retired). These are the supported ways to put different work on different models.

## Per-channel overrides (gateway platforms)

**Where the block goes matters.** `gateway/config_loader.py::platform_section` picks, in order:

1. a TOP-LEVEL `<platform>:` block in `config.yaml` (wins);
2. `gateway.platforms.<platform>`;
3. `platforms.<platform>`.

If a top-level `discord:` block already exists, `platforms.discord:` is ignored for platform settings. Put `channel_overrides` in the block the gateway actually loads. Check first:

```bash
hermes config get discord.channel_overrides   # or inspect the top-level blocks
```

Supported keys per channel (dataclass `gateway/config.py::ChannelOverride`): `model`, `provider`, `system_prompt`, `allow_silence`, `idle_compact_after_seconds`. **No `base_url`, no `api_mode`, no `reasoning_effort`.**

```bash
hermes config set discord.channel_overrides.<channel_id>.model deepseek-v4-pro
hermes config set discord.channel_overrides.<channel_id>.provider deepseek
hermes config set discord.channel_overrides.<channel_id>.system_prompt "You are the #tech engineering specialist."
```

Rules:

- Resolution: in-session `/model` override > channel override > global config.
- Discord threads inherit the parent channel's override (exact thread id first, then parent id).
- Edits are read at gateway start: **restart the gateway** before expecting them to apply.
- A model switch on a channel is a new route for prompt caching — the first turn is cache-cold.
- To find ids, enable Discord Developer Mode and copy the channel id, or call `discord_admin` action `list_channels(guild_id=...)`.

**Transport trap:** because a channel override cannot set `api_mode`, it can only use providers whose own transport matches their resolved URL. `alibaba-token-plan-cn` declares `transport="anthropic_messages"`; if its `*_BASE_URL` points at `/compatible-mode/v1`, a channel pinned to it will send Anthropic wire format to an OpenAI path. Either keep channel overrides on a matching provider (e.g. `deepseek`), or add a custom entry:

```bash
hermes config set providers.qwen-tokenplan.api https://token-plan.maas.qianwenaiapi.com/compatible-mode/v1
hermes config set providers.qwen-tokenplan.key_env ALIBABA_TOKEN_PLAN_CN_API_KEY
hermes config set providers.qwen-tokenplan.transport chat_completions
hermes config set providers.qwen-tokenplan.default_model qwen4-max
```

Then use `provider: qwen-tokenplan` in the channel override. The entry is a `providers:` dict item (current format; the legacy `custom_providers:` list uses `base_url` + `api_mode` instead of `api` + `transport`):

```yaml
providers:
  qwen-tokenplan:
    api: https://token-plan.maas.qianwenaiapi.com/compatible-mode/v1
    key_env: ALIBABA_TOKEN_PLAN_CN_API_KEY
    transport: chat_completions
    default_model: qwen4-max
    models:
      qwen4-max: {}
      qwen3.8-flash: {}
```

Add each field with `hermes config set providers.qwen-tokenplan.<field> <value>`; a brand-new path under a section the running version does not know may need `--force`.

## Delegation (subagents)

Global pin — every child in every batch:

```bash
hermes config set delegation.model deepseek-v4-pro
hermes config set delegation.provider deepseek
```

- Empty `delegation.model` inherits the parent model.
- `delegation.base_url` + `delegation.api_key` (+ `api_mode`) targets a direct endpoint; `delegation.provider` alongside `base_url` keeps that provider's request overrides. Omitted `api_key` means the parent's key or the named provider's own key.
- `delegate_task` has no per-task model parameter: the pin is global for the batch.

Per-task choice — `advanced-delegation` plugin, `model_map` backend:

```bash
hermes plugins install advanced-delegation
hermes plugins enable advanced-delegation   # install alone leaves it disabled
hermes config set delegation.backend model_map
hermes delegation config --show             # canonical read-back of the routes
```

```yaml
delegation:
  backend: model_map
  backends:
    model_map:
      options:
        - name: fast
          description: Cheap and quick; lookups, summaries, simple edits.
          provider: deepseek
          model: deepseek-flash
        - name: deep
          description: Slow and careful; hard debugging and design work.
          provider: alibaba-token-plan-cn     # supplies ALIBABA_TOKEN_PLAN_CN_API_KEY
          base_url: https://token-plan.maas.qianwenaiapi.com/compatible-mode/v1
          api_mode: chat_completions          # the profile defaults to anthropic_messages
          model: qwen4-max
          reasoning_effort: high
      default: fast
```

Route keys the plugin accepts: `name` + `description` + `model` (required), `provider` and/or `base_url` (at least one), plus optional `api_mode`, `reasoning_effort`, `service_tier`, `fallback_providers`, `api_key`. Prefer `provider:` over `api_key:` so credentials stay in `.env`; when both `provider` and `base_url` are set, the provider supplies the key for that explicit endpoint. Write the list as a Python/JSON literal:

```bash
hermes config set delegation.backends.model_map.options '[{"name":"fast","description":"...","provider":"deepseek","model":"deepseek-flash"},{"name":"deep","description":"...","provider":"alibaba-token-plan-cn","base_url":"https://.../compatible-mode/v1","api_mode":"chat_completions","model":"qwen4-max","reasoning_effort":"high"}]'
hermes config set delegation.backends.model_map.default fast
```

The model sees only option names and descriptions, never provider/model/key. Each result carries `route` (option, provider, model, reasoning effort, fallback flag). While `model_map` or `profile_routes` is active, `delegation.model`/`delegation.provider` are inactive. `/delegation default` restores; changes apply from the next session, `/delegation <backend> --now` rebuilds the current chat's tools at the cost of a cache miss. Route names are per-task `option` values, not chat commands — there is no `/fast` or `/deep`; core's `/fast` is provider fast mode and is hidden for models that lack it.

`profile_routes` runs a child as another Hermes profile with that profile's credentials, skills and persona — only list profiles whose keys and terminal access the parent may use. Kanban boards support a per-task model override independently of both.

## Auxiliary slots

`auxiliary.<task>.provider` / `.model` routes side calls (vision, title_generation, compression, approval, triage_specifier, kanban_decomposer, profile_describer, tts_audio_tags, voice_chat). Default `auto` uses the main model. These are per task type, not per message.

## Verify the route actually took effect

- Channel override: restart the gateway, send one message in the channel, then read the session row:

```bash
sqlite3 ~/.hermes/state.db "select session_id, model, billing_provider, billing_base_url from session_model_usage order by last_seen desc limit 5;"
```

- Delegation: probe a new route's endpoint once before trusting it — `curl <base_url>/chat/completions` with the route's key env var and model, expect HTTP 200. It catches a wrong key, `base_url` or `api_mode` in seconds, where a failed child surfaces as an opaque delegation error. Then run a small `delegate_task` with explicit `option` values and prove it from the DB rather than from the parent model's summary:

```bash
sqlite3 -header -column ~/.hermes/state.db "select substr(session_id,1,42) sid, model, billing_provider, api_call_count, datetime(first_seen,'unixepoch','localtime') t from session_model_usage where first_seen > strftime('%s','now') - 900 order by first_seen desc limit 10;"
```

Expect one row per child with the route's model/provider, plus the parent session. A running chat keeps its old tool list, so a new session — or `/delegation <backend> --now` — is required before the `option` parameter exists in `delegate_task`.
- Confirm the global chain is untouched with `hermes fallback list`.
