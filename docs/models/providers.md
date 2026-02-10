# Model Providers Reference

This document lists the model providers we may call from the pipeline and gives quick-call templates, recommended parameters and notes. **Do not store API keys here** — keys are referenced via vault URI (e.g. `vault://workspace/openclawd/kie_api_key`).

## 1) Kie.ai
Docs: https://docs.kie.ai/
Market: https://kie.ai/market

Notes
- Kie.ai tasks are asynchronous: API returns a `task_id`. Use polling or webhook to obtain final result.
- Required headers: `Authorization: Bearer <API_KEY>`, `Content-Type: application/json`.
- Rate limits: default up to 20 new generation requests per 10s (per account). Exceeding returns HTTP 429.
- Retention: generated media files kept 14 days; logs kept 2 months.

Typical T2V flow (Kie.ai)
- Create task (POST /v1/tasks or provider-specific endpoint)
- Response: {"task_id":"..."}
- Poll: GET /v1/tasks/{task_id} until `status` is `finished` or `failed`.

Example (curl)

```
curl -X POST https://api.kie.ai/v1/tasks \
  -H "Authorization: Bearer <API_KEY>" \
  -H "Content-Type: application/json" \
  -d '{ "model": "sora-2pro", "input": {"prompt": "..."}, "callback_url": "https://your-callback" }'

# then poll
curl -H "Authorization: Bearer <API_KEY>" https://api.kie.ai/v1/tasks/<task_id>
```

Recommended parameters
- model: sora-2pro (T2V)
- timeout: use polling with exponential backoff; set per-call token/cost budget in Orchestrator policies
- retries: 2 with exponential backoff, then fall back to mock

Operational hints
- Use webhook callback to avoid busy polling.
- Monitor `credit_consumption` reported on task logs to estimate cost.

## 2) OpenRouter
Docs: https://openrouter.ai/

Notes
- OpenRouter provides API access to various LLMs (gpt-5.2 etc.). Authentication is via API key in an Authorization header.
- Prefer OpenRouter for synchronous LLM calls (script generation). For T2V you will likely use Kie.ai or other providers.

Example (curl)
```
curl -X POST https://api.openrouter.ai/v1/chat/completions \
  -H "Authorization: Bearer <OPENROUTER_API_KEY>" \
  -H "Content-Type: application/json" \
  -d '{"model":"gpt-5.2","messages":[{"role":"user","content":"Write a 30s UGC script..."}]}'
```

Recommended parameters
- model: gpt-5.2 for script generation
- max_tokens: limit to control cost (e.g. 1000)
- temperature: 0.7 for creative UGC scripts

## Provider selection guidance
- Use OpenRouter (gpt-5.2) for script / variation generation (fast text). Use Kie.ai (sora-2pro) for T2V heavy media generation. Always implement async task handling and a mock fallback.
- Keep provider calls behind Orchestrator policy controls: daily_budget_usd, per_call_max, rate limits.

## Quick integration checklist
- Ensure API key is stored in vault and not in repo.
- Implement task retry and fallback (mock) logic in Orchestrator.
- Log every task_id, request, response status and cost to audit log.
- Implement webhook handling and polling as required by provider.

## Further reading
- Kie.ai docs: https://docs.kie.ai/
- OpenRouter docs: https://openrouter.ai/

