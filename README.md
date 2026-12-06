# AI Automation Portfolio

Demo projects from an AI automation engineer working with n8n, LLM agents, vision AI, and API integrations. Each pipeline asks a model for structured output, checks that output with deterministic rules, and keeps a human review step plus an audit log.

All data in this repository is fictional demo data. The recorded runs used local open-source models — **Qwen2.5-3B-Instruct** and **Qwen2.5-VL-3B** — through llama.cpp. Any OpenAI-compatible endpoint can be used instead by setting `LLM_BASE_URL`, `LLM_MODEL`, and `LLM_API_KEY`.

## Projects

| Category | Project | Description | Tech stack | Screenshot |
| --- | --- | --- | --- | --- |
| [AI agents](ai-agents/) | [Lead scoring agent](ai-agents/lead-scoring-agent/) | Sorts a leads CSV into Hot, Warm, Nurture, or Reject, scores each lead 1–5, and writes a ranked sheet plus an audit log. | Python, LangGraph | <a href="ai-agents/lead-scoring-agent/"><img src="ai-agents/lead-scoring-agent/screenshots/01-results.png" alt="Scored sample leads with category, score, and rationale" width="240"></a> |
| [E-commerce automation](ecommerce-automation/) | [eBay listing drafts](ecommerce-automation/ebay-listing-drafts/) | Turns product photos into eBay-style listing drafts, skips duplicate uploads, and queues every draft for human approval. | Python, Pillow, vision LLM | <a href="ecommerce-automation/ebay-listing-drafts/"><img src="ecommerce-automation/ebay-listing-drafts/screenshots/01-listing-queue.png" alt="Human-approval queue of listing drafts from sample product photos" width="240"></a> |
| [n8n workflows](n8n-workflows/) | [Lead triage](n8n-workflows/lead-triage/) | Receives a lead by webhook, scores it with an LLM plus guardrails, and routes Hot leads to an alert branch. | n8n 2.50.7 | <a href="n8n-workflows/lead-triage/"><img src="n8n-workflows/lead-triage/screenshots/01-n8n-workflow-canvas.png" alt="n8n canvas for the lead-triage workflow" width="240"></a> |

## Run locally

The recorded demos called llama.cpp `llama-server` (build b13028) on CPU. Text scoring used **Qwen2.5-3B-Instruct** Q4_K_M. Photo listings used **Qwen2.5-VL-3B-Instruct** Q4_K_M plus the **mmproj** Q8_0 file. Model weights and the llama.cpp binary stay out of this repository (see `.gitignore`: `*.gguf`, `models/`).

### Download the GGUF files

These are the same quantizations named in the project READMEs. Put them in a gitignored `models/` directory:

```bash
pip install -U "huggingface_hub[cli]"
mkdir -p models

huggingface-cli download bartowski/Qwen2.5-3B-Instruct-GGUF \
  --include "Qwen2.5-3B-Instruct-Q4_K_M.gguf" --local-dir models

huggingface-cli download ggml-org/Qwen2.5-VL-3B-Instruct-GGUF \
  --include "Qwen2.5-VL-3B-Instruct-Q4_K_M.gguf" \
  --include "mmproj-Qwen2.5-VL-3B-Instruct-Q8_0.gguf" \
  --local-dir models
```

Source model cards: [Qwen/Qwen2.5-3B-Instruct](https://huggingface.co/Qwen/Qwen2.5-3B-Instruct) and [Qwen/Qwen2.5-VL-3B-Instruct](https://huggingface.co/Qwen/Qwen2.5-VL-3B-Instruct). The GGUF files above are community quantizations on Hugging Face: [bartowski/Qwen2.5-3B-Instruct-GGUF](https://huggingface.co/bartowski/Qwen2.5-3B-Instruct-GGUF) and [ggml-org/Qwen2.5-VL-3B-Instruct-GGUF](https://huggingface.co/ggml-org/Qwen2.5-VL-3B-Instruct-GGUF).

### Start llama.cpp

Build or download [`llama-server`](https://github.com/ggml-org/llama.cpp) yourself. The demos were recorded with build b13028.

```bash
# Text model for the lead-scoring agent and the n8n workflow
llama-server -m models/Qwen2.5-3B-Instruct-Q4_K_M.gguf \
  --port 8081 --alias qwen2.5-3b-instruct

# Vision model for listing drafts
llama-server -m models/Qwen2.5-VL-3B-Instruct-Q4_K_M.gguf \
  --mmproj models/mmproj-Qwen2.5-VL-3B-Instruct-Q8_0.gguf \
  --port 8082 --alias qwen2.5-vl-3b-instruct
```

The `--alias` values match each project's default `LLM_MODEL`. To point the Python projects at another server:

```bash
export LLM_BASE_URL=http://localhost:8081/v1
export LLM_MODEL=qwen2.5-3b-instruct
export LLM_API_KEY=none
```

Install steps and run commands for each demo are in that project's README.
