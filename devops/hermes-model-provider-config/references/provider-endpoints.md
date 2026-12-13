# Provider ids, credential env vars, and endpoint overlays

How a provider id in `config.yaml` maps to a key, a base URL, and a model list. Use when a model name works in the vendor console but 401s, 404s, or "unknown model" in Hermes.

## Resolution order for one provider id

| Step | Source | What it decides |
|---|---|---|
| 1 | `custom_providers:` / `providers:` in `~/.hermes/config.yaml` | name, base_url, api_key inline, `models:` list |
| 2 | `plugins/model-providers/<id>/__init__.py` (`ProviderProfile`) | `env_vars`, alias tuple, default base_url |
| 3 | `hermes_cli/providers.py` (`HermesOverlay`) | `base_url_env_var` — env override of the stock URL |
| 4 | `~/.hermes/.env` | the key and the `*_BASE_URL` that actually get used |

A provider is only "configured" when 1 or 2 supplies a key env var that is non-empty in step 4.

## Credential env vars seen on this machine

- `DASHSCOPE_API_KEY` — `alibaba` provider (Qwen + multi-vendor models); may be stale after a key rotation.
- `ALIBABA_TOKEN_PLAN_CN_API_KEY` / `ALIBABA_TOKEN_PLAN_CN_BASE_URL` — `alibaba-token-plan-cn`; the live token-plan key on this machine.
- `ALIBABA_CODING_PLAN_API_KEY` / `ALIBABA_CODING_PLAN_BASE_URL` — coding-plan provider; a `sk-sp-` key that 401s is dead rather than merely lacking a plan.
- `DEEPSEEK_API_KEY` — `deepseek`.
- `ZAI_API_KEY` / `GLM_API_KEY` — `zai` (GLM models).
- `BAILIAN_API_KEY` — the `bailian` custom provider (DashScope coding endpoint, qwen/glm/kimi/MiniMax ids).
- `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`/`ANTHROPIC_TOKEN`, `GOOGLE_API_KEY`, `KIMI_API_KEY`.

Keys with a plan-specific prefix (e.g. `sk-sp-`) belong to a subscription/token-plan endpoint, not the stock public API. Match the key to the endpoint in `*_BASE_URL` before blaming Hermes.

## Alibaba provider ids → default endpoints

| Provider id | Default base_url (before env overlay) | Key env (priority order) | Transport |
|---|---|---|---|
| `alibaba` | `https://dashscope-intl.aliyuncs.com/compatible-mode/v1` (`DASHSCOPE_BASE_URL`) | `DASHSCOPE_API_KEY` | openai_chat |
| `alibaba-cn` | `https://dashscope.aliyuncs.com/compatible-mode/v1` (`DASHSCOPE_CN_BASE_URL`) | `DASHSCOPE_API_KEY` | openai_chat |
| `alibaba-token-plan` | `https://token-plan.ap-southeast-1.maas.aliyuncs.com/compatible-mode/v1` (`ALIBABA_TOKEN_PLAN_BASE_URL`) | `ALIBABA_TOKEN_PLAN_API_KEY` | anthropic_messages |
| `alibaba-token-plan-cn` | `https://token-plan.cn-beijing.maas.aliyuncs.com/compatible-mode/v1` (`ALIBABA_TOKEN_PLAN_CN_BASE_URL`) | `ALIBABA_TOKEN_PLAN_CN_API_KEY` → `ALIBABA_TOKEN_PLAN_API_KEY` | anthropic_messages |
| `alibaba-coding-plan` | `https://coding-intl.dashscope.aliyuncs.com/v1` | `ALIBABA_CODING_PLAN_API_KEY` → `DASHSCOPE_API_KEY` | — |
| `alibaba-coding-plan-cn` | `https://coding.dashscope.aliyuncs.com/v1` | `ALIBABA_CODING_PLAN_CN_API_KEY` → `ALIBABA_CODING_PLAN_API_KEY` → `DASHSCOPE_API_KEY` | — |

Coding Plan and Token Plan are separate products; a coding-plan URL is not interchangeable with a token-plan URL even when both serve Qwen ids. The env overlay always beats the built-in default, so read the `*_BASE_URL` in `.env` before concluding which host a provider is calling.

## Alibaba token-plan endpoints (this machine)

**One host**: `https://token-plan.maas.qianwenaiapi.com` serves every Alibaba token-plan surface; the key env var is `ALIBABA_TOKEN_PLAN_CN_API_KEY`. Both `DASHSCOPE_BASE_URL` and `ALIBABA_TOKEN_PLAN_CN_BASE_URL` in `.env`, plus the fallback entry's `base_url`, point at the compatible-mode path.

| Protocol | Path | Tested |
|---|---|---|
| OpenAI Chat Completions | `/compatible-mode/v1/chat/completions` | 200 |
| Responses API | `/compatible-mode/v1/responses` | 200 (`object: response`) |
| Anthropic Messages | `/apps/anthropic` + `/v1/messages` | 200 (with `thinking`) |

- `/v1/chat/completions` (without the `compatible-mode` prefix) 404s; the working OpenAI prefix is `/compatible-mode/v1`.
- **Transport is auto-selected from the URL suffix**: a `base_url` ending in `/anthropic` makes Hermes use `anthropic_messages` (rule in `hermes_cli/providers.py`). **`alibaba-token-plan-cn`'s built-in profile declares `transport="anthropic_messages"`**, so a compatible-mode `base_url` on that provider needs an explicit `api_mode: chat_completions` on the entry — otherwise Hermes sends Anthropic wire format to an OpenAI path and the request 404s. The same rule applies to `codex_responses` on `/compatible-mode/v1`.
- Responses API on this gateway was verified end-to-end through Hermes: a temporary route (`model.api_mode: codex_responses`, `provider: alibaba-token-plan-cn`, compatible-mode `base_url`) answered a real `hermes chat` turn.
- `auto` is a routing alias, not a weights model: `/models` reports `owned_by: system`, a completion echoes `model: "auto"`, and the response headers expose no backend. It answers as Qwen with `reasoning_content`, and carries no context/modality/pricing metadata — pin `context_length` explicitly if it is used in a config.
- `GET {base_url}/models` on the compatible path lists the plan's full catalogue (~22 ids: `qwen4-max`, `qwen3.8-max`, `qwen3.8-flash`, `glm-5.3`, `deepseek-v4-pro`, …). An `AccessDenied.Unpurchased` on a model that appears in this list is a **key/entitlement** problem, not a delisted model — re-probe with the current key before concluding the model is gone.
- The old `DASHSCOPE_API_KEY` can go stale while `ALIBABA_TOKEN_PLAN_CN_API_KEY` stays valid. Fallback entries default to the provider's key env var, so after rotating into the token-plan var, set `key_env: ALIBABA_TOKEN_PLAN_CN_API_KEY` on each fallback entry (see SKILL.md §2).

## Verifying a model id without spending a session

1. `~/.hermes/cache/endpoint_model_metadata.json` — `{base_url: {at, models: {<id>: {name}}}}`, written when Hermes lists an endpoint's models. Fastest check that `qwen3.8-flash`-style ids exist.
2. `GET {base_url}/models` with `Authorization: Bearer $KEY` — the authoritative live list, but plan keys often restrict it.
3. One minimal `POST {base_url}/chat/completions` with `max_tokens` ~16 — proves key + model + endpoint together.

A model can exist on the plan endpoint while `GET /models` 401s (plan keys may be scoped to inference only) — a 401 there does not mean the model is missing.

## Provider aliases worth knowing

`alibaba` = `dashscope`, `aliyun`, `qwen-dashscope` (Qwen models live here). `qwen-oauth` = portal.qwen.ai OAuth path, a different provider. `opencode-zen` is the pre-rename id of `opencode`; `zen` is a short alias. Fallback entries are normalized to the canonical id, so an alias and the canonical name for the same backend count as one slot.
