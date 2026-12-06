# n8n workflow: AI lead triage via webhook (demo)

An **importable n8n workflow** (`workflow/lead-triage.n8n.json`) that receives a lead by webhook, scores it with an LLM,
applies guardrails and routes it. It uses the same prompt, few-shot examples and guardrail rules as [`../../ai-agents/lead-scoring-agent`](../../ai-agents/lead-scoring-agent).

> **Demo disclaimer.** Test leads are the fictional samples from [`../../ai-agents/lead-scoring-agent/data/sample_leads.csv`](../../ai-agents/lead-scoring-agent/data/sample_leads.csv).
> The two end nodes ("Alert sales rep", "Add to nurture / reject queue") are **placeholder No-Op nodes** - in a real project they
> become Slack / e-mail / Google Sheets / HubSpot nodes. No external system is connected in this demo.

![n8n lead-triage workflow canvas](screenshots/01-n8n-workflow-canvas.png)

![n8n execution list for the 20 demo webhook calls](screenshots/02-n8n-executions.png)

## What was actually run
* **n8n 2.50.7** (self-hosted, `n8n start` on localhost) with the workflow published; 20 real webhook calls, 20 successful executions
  (visible in `screenshots/02-n8n-executions.png`).
* LLM: **Qwen2.5-3B-Instruct (Q4_K_M)** via local **llama.cpp `llama-server`** OpenAI-compatible endpoint (`http://127.0.0.1:8081/v1`), CPU only.
  To use OpenAI or another provider, change the URL / model in the HTTP Request node and the `model` string in the "Compute features" node, and add credentials.
* Result: ~2.5-3 s per lead; 15/20 exact category matches vs. the author's hand labels (same as the Python agent). Raw results: `output/n8n_run_results.{json,csv}`.

## Flow
`Webhook (POST /lead-score) -> Compute features (Code) -> LLM: classify + score (HTTP Request, JSON-schema output) -> Guardrails (Code) -> Hot lead? (IF) -> placeholder branch -> Respond to Webhook`

## Try it
1. Start an OpenAI-compatible LLM server on port 8081 (e.g. llama.cpp) or edit the HTTP node.
2. n8n -> *Import from file* -> `workflow/lead-triage.n8n.json` -> publish.
3. `curl -X POST http://localhost:5678/webhook/lead-score -H 'content-type: application/json' -d '{"lead_id":"T1","company":"Test Co","title":"COO","email":"coo@testco.example","employees":120,"industry":"Insurance","source":"LinkedIn","message":"We process 800 quote emails weekly and want an LLM agent to triage them. Pilot in 6 weeks, budget $30k.","stated_budget_usd":"30000"}'`

`build_workflow.py` regenerates the workflow JSON (it imports the lead-scoring agent from `../../ai-agents/lead-scoring-agent`).
