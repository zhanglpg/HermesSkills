# API transports: Chat Completions vs Anthropic Messages vs Responses

Hermes stores messages and tool definitions in OpenAI shape; the transport converts them at the wire. Pick a transport for the provider's native surface, not for a vague "modern API" preference.

## The three transports

| `api_mode` / `transport` | Wire | Typical users |
|---|---|---|
| `chat_completions` (default) | OpenAI Chat Completions | OpenAI-compatible vendors: DeepSeek, Qwen/DashScope, GLM, most proxies |
| `anthropic_messages` | Anthropic Messages | `anthropic`, MiniMax, the Alibaba token-plan profiles, Anthropic-compatible gateways |
| `codex_responses` | OpenAI Responses API | `openai-codex`, `xai`, `meta-ai`, `router`, Perplexity Agent API, Codex proxies |

## How the transport is selected

1. The provider profile or custom entry declares `transport` / `api_mode`.
2. Otherwise an URL rule: a `base_url` ending in `/anthropic` (or the official Anthropic host) selects `anthropic_messages`.
3. A model or fallback entry can override with `api_mode:` in `config.yaml`.

A provider whose profile declares `anthropic_messages` does NOT auto-switch to OpenAI just because the URL contains `compatible-mode`. Set `api_mode: chat_completions` explicitly on that entry, otherwise Anthropic wire format hits an OpenAI path and 404s.

## What the Responses API actually buys

- **Subscription auth instead of token billing** — `openai-codex` uses ChatGPT device-code OAuth against `chatgpt.com/backend-api/codex`; xAI supports SuperGrok / X Premium+ OAuth. This is the largest practical gain and has nothing to do with the protocol itself.
- **Encrypted reasoning replay** — Responses returns `reasoning.encrypted_content`; Hermes persists it as `codex_reasoning_items` and replays it on later turns. OpenAI gpt-5.4/5.5/5.6/6 families also accept `reasoning.context: "all_turns"` across sibling variants. Chat Completions has no equivalent, so multi-step tool loops lose reasoning state there.
- **Native server-side tools** — OpenAI/xAI Responses expose built-in `web_search`; Perplexity exposes `people_search` / `finance_search`. Hermes swaps its client-side tool for the server-side one when the search backend opts in.
- **Prompt-cache affinity** — `prompt_cache_key` plus `x-client-request-id` / `x-grok-conv-id` keep cache hits across compression rotation. Meta's API is the extreme case: cache-cold on chat/completions, 93–99% hits on `/responses` with retention.

## What it does NOT buy

- **No server-side conversation state.** Hermes always sends `store: false` and never uses `previous_response_id`; the full history goes every turn, so input tokens are not saved.
- **Third-party gateways often emulate `/responses`.** A 200 with an `object: response` body does not prove fidelity — Qwen's native reasoning is the `reasoning_content` chat field, so translation can be lossy.
- **Codex-specific assumptions follow the transport.** A `codex_responses` proxy gets the Codex OAuth context-window table (272K for most slugs), so compression may fire early on non-Codex models unless `context_length` is overridden.
- **More failure surface.** Reserved tool-name collisions (xAI `web_search`, Perplexity `people_search`, OpenCode `web_search`/`search_files`), bidirectional tool-name aliasing, and far more provider-specific branches than the near-identity chat path.

## Practical rule

Keep `chat_completions` for OpenAI-compatible vendors (DeepSeek, Qwen, GLM) and for fallbacks where predictability matters. Choose `codex_responses` only when the vendor's Responses surface is native (OpenAI Codex, xAI, Perplexity) or when a ChatGPT/SuperGrok subscription is the billing route.

## Verifying a Responses route

Prove the endpoint first with a minimal request:

```bash
curl -s -o /tmp/r.json -w '%{http_code}\n' "$BASE/responses" \
  -H "Authorization: Bearer $KEY" -H 'Content-Type: application/json' \
  -d '{"model":"<model>","input":"reply OK"}'
python3 -c 'import json;d=json.load(open("/tmp/r.json"));print(d.get("object"),d.get("model"))'
```

Then prove Hermes end-to-end without disturbing the saved config for long: set `model.default`, `model.provider`, `model.base_url`, `model.api_mode: codex_responses`; run `hermes chat -q "Reply with exactly: RESP-OK" --oneshot -Q`; restore the previous four values in the same command chain and confirm with `hermes fallback list`.
