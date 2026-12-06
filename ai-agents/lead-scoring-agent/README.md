# AI Lead Sort & Score Agent (demo)

A small **LangGraph** agent that reads inbound leads from a CSV, classifies each one (Hot / Warm / Nurture / Reject),
gives a 1-5 priority score and a one-line rationale, and writes a ranked sheet plus a full audit log.

> **Demo disclaimer.** All 20 leads in `data/sample_leads.csv` are **fictional sample data** (companies end in "(SAMPLE)"
> or are obvious spam). No real client, no real CRM. The agent is read-only: it never writes to a CRM or sends e-mail.

![Scored sample leads: category, score, and rationale](screenshots/01-results.png)

![Pipeline, guardrail hits, and one audit-log entry](screenshots/02-pipeline-audit.png)

## What was actually run
* Model: **Qwen2.5-3B-Instruct (Q4_K_M GGUF)** running locally with **llama.cpp `llama-server` (b13028)** on 8 CPU cores, no GPU.
  It is a small model on purpose, so the demo is free and private; the code talks to any OpenAI-compatible endpoint
  (`LLM_BASE_URL`, `LLM_MODEL`, `LLM_API_KEY`), so swapping in GPT/Claude/etc. is a config change - **not tested here**.
* Run time: 20 leads in ~55 s (~2-3 s per lead).
* Result on my own hand labels (`data/expected_labels.csv`, written by the author after the first runs, so indicative only):
  **15/20 exact category matches; every miss is one level off** (`python evaluate.py`).

## How it works (graph)
`load CSV -> compute features (free e-mail?, budget parse, company size) -> LLM (JSON-schema constrained) -> guardrails -> write outputs`
(the score node loops over all leads inside the LangGraph state machine).

Guardrails (deterministic, in `lead_scorer.py`):
* score/category consistency (Hot = 4-5, Warm = 3-4, ...), free-e-mail cap, Hot needs a stated budget >= $5k;
* rationale fact-check (rationale claims "free e-mail" or "no budget" that contradict the data, or invents a timeline) -> flagged;
* anything flagged or scored 3 gets `needs_human_review = yes`; LLM failure -> one retry, then flagged.

## Files
| path | what |
|---|---|
| `lead_scorer.py` | the agent |
| `data/sample_leads.csv`, `data/icp.md` | fictional leads + ideal-customer-profile prompt |
| `output/results.xlsx`, `output/results.csv` | ranked, scored leads (real run) |
| `output/audit_log.jsonl` | per-lead: features, raw model output, timing, final decision |
| `evaluate.py`, `data/expected_labels.csv` | tiny self-check |
| `render_report.py`, `screenshots/*.png` | screenshots generated from the real output |

## Run it
```bash
pip install langgraph pandas openpyxl requests
# start any OpenAI-compatible server, e.g. llama.cpp:  llama-server -m qwen2.5-3b-instruct-q4_k_m.gguf --port 8081 --alias qwen2.5-3b-instruct
python lead_scorer.py && python evaluate.py
```

## Known limitations (honest)
A 3B model sometimes over-scores (e.g. a $12k legal lead as Hot) and occasionally words a rationale loosely; that is why the
guardrails and the human-review flag exist. A larger hosted model would score better; the pipeline is the same.
