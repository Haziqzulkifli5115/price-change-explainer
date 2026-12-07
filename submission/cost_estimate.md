# Cost estimate (Scenario 1)

- **Model:** gpt-6-luna (OpenAI), prompt `explain_v1`, runs on 2026-12-06/07; **34 calls** in
  [../logs/ai-calls.jsonl](../logs/ai-calls.jsonl) (14 answered questions; the rest a wrong-key test, the no-credit
  period, the verifier bugs fixed during evaluation, and the gpt-6-sol access errors). Summary: `python -m pcx.costreport`.
- **Price:** USD **0.10** per 1M input tokens and USD **0.50** per 1M output tokens,
  https://developers.openai.com/api/docs/pricing, read 2026-12-06 (gpt-5.6-luna: 0.20 / 1.20, read 2026-12-07).

## Tokens and cost per question (from the log)

| Basis | Tokens in | Tokens out | Cost per question |
| --- | ---: | ---: | ---: |
| Evaluation, gpt-6-luna, 5 unseen products (`eval-results-gpt-6-luna.json`) | 7,311 | 2,650 | USD 0.0021 |
| All gpt-6-luna answered questions in the log (9) | 10,374 | 3,797 | USD 0.0029 |

Check: 7,311 × 0.10 / 1M + 2,650 × 0.50 / 1M = 0.00073 + 0.00133 = **USD 0.0021**. The log's average (USD 0.0029)
is higher because it includes answers from before the verifier fixes that needed a second call; that is the
safer figure for budgeting, a 38 % gap explained by those retries.

Input is small because the tool sends only what the AI needs (ids, items, supplier names, directions, the
remark words and their quality, the warnings): no prices, no file paths. A repeated question is answered from
the cache at no cost.

## Per month

12 products; questions come mainly after the year-end and mid-year price rounds; assume about **200
explanations a month** at peak (each product asked about 10–15 times, plus re-checks).

200 × USD 0.0029 = **USD 0.58 per month** (USD 0.42 at the evaluation rate). The daily cap
(`AI_DAILY_COST_CAP_USD=1.00`) bounds a bad day at USD 1. The program runs on the user's own PC: no hosting cost.
