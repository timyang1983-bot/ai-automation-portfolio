"""AI lead sort-and-score agent (LangGraph).

Reads a leads CSV, asks an LLM (any OpenAI-compatible endpoint) to classify and score
each lead against an ICP, applies deterministic guardrails, and writes
  output/results.csv, output/results.xlsx, output/audit_log.jsonl
Read-only demo: it never writes to a CRM or sends anything.
"""
import csv, json, os, sys, time, datetime as dt
from typing import TypedDict, List, Dict, Any
import requests
from langgraph.graph import StateGraph, END

BASE_URL = os.getenv("LLM_BASE_URL", "http://localhost:8081/v1")
MODEL = os.getenv("LLM_MODEL", "qwen2.5-3b-instruct")
API_KEY = os.getenv("LLM_API_KEY", "none")
HERE = os.path.dirname(os.path.abspath(__file__))
LEADS = os.getenv("LEADS_CSV", os.path.join(HERE, "data", "sample_leads.csv"))
ICP = open(os.path.join(HERE, "data", "icp.md")).read()
OUT = os.path.join(HERE, "output"); os.makedirs(OUT, exist_ok=True)
FREE_DOMAINS = ("@gmail.", "@outlook.", "@yahoo.", "@tempmail.", "@hotmail.")
CATEGORIES = ["Hot", "Warm", "Nurture", "Reject"]

SCHEMA = {"type": "object", "additionalProperties": False,
  "properties": {
    "category": {"type": "string", "enum": CATEGORIES},
    "score": {"type": "integer", "minimum": 1, "maximum": 5},
    "rationale": {"type": "string"}},
  "required": ["category", "score", "rationale"]}

SYSTEM = f"""You qualify inbound sales leads for an AI-automation freelancer.
Use this ideal customer profile:
{ICP}
Categories: Hot (clear project + budget + near-term timeline), Warm (real need, but budget or timing unclear),
Nurture (exploring / far-future / small), Reject (spam, test, unethical, unrelated, free work).
Score 1-5: 5 = contact today, 1 = ignore. Hot is 4-5, Warm 3-4, Nurture 2-3, Reject 1.
Rules: Reject is ONLY for spam, tests, unethical requests, unrelated pitches or requests for free work. A real business with a real
need but a small budget (<$5k) or unclear timing is Warm or Nurture, never Reject. Use the computed fields (free_email_domain,
budget_at_least_5k, company_size_band) as given; do not invent facts. rationale: ONE short sentence (max 25 words) citing
concrete facts from the lead. Answer as JSON."""

SHOTS = [  # tiny few-shot examples (fictional, not in the sample file)
 ({"company": "Alder Tools Ltd", "title": "Ops Director", "industry": "Manufacturing", "source": "Referral", "message": "We re-enter supplier invoices into our ERP by hand, 400 a week. Want that automated within 2 months. Budget $12k.", "stated_budget_usd": "12000", "free_email_domain": False, "budget_max_usd": 12000, "budget_at_least_5k": True, "company_size_band": "small(10-99)"},
  {"category": "Hot", "score": 5, "rationale": "Concrete invoice-entry process (400/week), $12k budget and a 2-month timeline from an ops director."}),
 ({"company": "Maple Bakery", "title": "Owner", "industry": "Food", "source": "Website form", "message": "Want orders from my web shop to land in a Google Sheet automatically. Around $400 budget.", "stated_budget_usd": "400", "free_email_domain": False, "budget_max_usd": 400, "budget_at_least_5k": False, "company_size_band": "micro(<10)"},
  {"category": "Nurture", "score": 2, "rationale": "Real but small need (orders to Google Sheet); budget of $400 is below the $5k threshold."}),
 ({"company": "Orbit Consulting", "title": "Managing Director", "industry": "Consulting", "source": "Website form", "message": "We want to automate client onboarding paperwork into HubSpot. Budget unclear, need a quote first.", "stated_budget_usd": "0", "free_email_domain": False, "budget_max_usd": 0, "budget_at_least_5k": False, "company_size_band": "small(10-99)"},
  {"category": "Warm", "score": 3, "rationale": "Concrete onboarding-to-HubSpot automation need from a decision maker, but no stated budget or timeline."}),
 ({"company": "Kestrel Utilities", "title": "Innovation Lead", "industry": "Energy", "source": "Conference", "message": "Just curious what AI can do for us. No project defined, budget planning starts next year.", "stated_budget_usd": "0", "free_email_domain": False, "budget_max_usd": 0, "budget_at_least_5k": False, "company_size_band": "enterprise(1000+)"},
  {"category": "Nurture", "score": 2, "rationale": "Large company only exploring AI with no defined project; budget planning not until next year."}),
 ({"company": "Daisy Florists", "title": "Owner", "industry": "Retail", "source": "Website form", "message": "I want my shop's Instagram orders copied into a spreadsheet. Budget $900, can start now.", "stated_budget_usd": "900", "free_email_domain": False, "budget_max_usd": 900, "budget_at_least_5k": False, "company_size_band": "micro(<10)"},
  {"category": "Warm", "score": 3, "rationale": "Clear small automation (Instagram orders to spreadsheet) and ready to start, but $900 budget is limited."}),
 ({"company": "x", "title": "", "industry": "", "source": "Website form", "message": "buy cheap watches click here", "stated_budget_usd": "0", "free_email_domain": True, "budget_max_usd": 0, "budget_at_least_5k": False, "company_size_band": "micro(<10)"},
  {"category": "Reject", "score": 1, "rationale": "Spam message with no project, no company and a free e-mail domain."}),
]

class State(TypedDict):
    leads: List[Dict[str, str]]
    i: int
    results: List[Dict[str, Any]]

def load(state: State) -> State:
    with open(LEADS, newline="") as f:
        leads = list(csv.DictReader(f))
    return {"leads": leads, "i": 0, "results": []}

def features(lead):  # deterministic pre-processing
    free = any(d in lead["email"].lower() for d in FREE_DOMAINS)
    nums = [int(x) for x in lead["stated_budget_usd"].replace(",", "").split("-") if x.strip().isdigit()]
    return {"free_email_domain": free, "budget_max_usd": max(nums) if nums else 0,
            "budget_at_least_5k": bool(nums) and min(nums) >= 5000, "company_size_band":
            "micro(<10)" if int(lead["employees"] or 0) < 10 else "small(10-99)" if int(lead["employees"]) < 100
            else "mid(100-999)" if int(lead["employees"]) < 1000 else "enterprise(1000+)"}

def call_llm(lead, feats):
    user = json.dumps({**{k: lead[k] for k in ("company","title","industry","source","message","stated_budget_usd")}, **feats}, ensure_ascii=False)
    body = {"model": MODEL, "temperature": 0.1, "max_tokens": 200,
            "messages": [{"role": "system", "content": SYSTEM}] + [m for u, a in SHOTS for m in ({"role": "user", "content": json.dumps(u)}, {"role": "assistant", "content": json.dumps(a)})] + [{"role": "user", "content": user}],
            "response_format": {"type": "json_schema", "json_schema": {"name": "lead", "schema": SCHEMA, "strict": True}}}
    t = time.time()
    r = requests.post(f"{BASE_URL}/chat/completions", json=body, headers={"Authorization": f"Bearer {API_KEY}"}, timeout=300)
    r.raise_for_status()
    raw = r.json()["choices"][0]["message"]["content"]
    return json.loads(raw), raw, round(time.time() - t, 1)

def score_lead(state: State) -> State:
    lead = state["leads"][state["i"]]; feats = features(lead)
    audit = {"ts": dt.datetime.now().isoformat(timespec="seconds"), "lead_id": lead["lead_id"], "model": MODEL, "features": feats}
    try:
        out, raw, secs = call_llm(lead, feats); audit.update(raw_output=raw, seconds=secs)
    except Exception as e:  # retry once, then flag for a human
        try:
            out, raw, secs = call_llm(lead, feats); audit.update(raw_output=raw, seconds=secs, retried=True)
        except Exception as e2:
            out = {"category": "Nurture", "score": 2, "rationale": f"LLM failed: {e2}"}; audit["error"] = str(e2)
    flags = []
    cat, score = out["category"], int(out["score"])
    # --- guardrails (deterministic) ---
    if feats["free_email_domain"] and score > 3:
        score, flags = 3, flags + ["capped: free e-mail domain"]
    band = {"Hot": (4, 5), "Warm": (3, 4), "Nurture": (2, 3), "Reject": (1, 1)}[cat]
    if not band[0] <= score <= band[1]:
        new = min(max(score, band[0]), band[1]); flags.append(f"score {score}->{new} to match category {cat}"); score = new
    if cat == "Hot" and not feats["budget_at_least_5k"]:
        cat, score = "Warm", 4; flags.append("downgraded Hot->Warm: stated budget below $5k")
    import re
    if "timeline" in out["rationale"].lower() and not re.search(r"month|week|q[1-4]|urgent|now|day|asap|start|quarter", lead["message"].lower()):
        flags.append("rationale mentions a timeline that is not in the message")
    # fact-check the rationale against computed fields (small models sometimes invent facts)
    rl = out["rationale"].lower()
    if ("free e" in rl or "free email" in rl) and not feats["free_email_domain"]:
        flags.append("rationale claims free e-mail domain but domain is a company domain")
    if ("no budget" in rl or "no stated budget" in rl or "budget unclear" in rl or "budget is unclear" in rl) and feats["budget_max_usd"] > 0:
        flags.append("rationale says no budget but a budget was stated")
    band = {"Hot": (4, 5), "Warm": (3, 4), "Nurture": (2, 3), "Reject": (1, 1)}[cat]; score = min(max(score, band[0]), band[1])
    needs_review = score == 3 or "LLM failed" in out["rationale"] or bool(flags)
    row = {**lead, "category": cat, "score": score, "rationale": out["rationale"].strip(),
           "guardrail_flags": "; ".join(flags), "needs_human_review": "yes" if needs_review else "no"}
    audit.update(final={k: row[k] for k in ("category", "score", "guardrail_flags", "needs_human_review")})
    with open(os.path.join(OUT, "audit_log.jsonl"), "a") as f:
        f.write(json.dumps(audit, ensure_ascii=False) + "\n")
    print(f"[{state['i']+1}/{len(state['leads'])}] {lead['lead_id']} {cat} {score} ({audit.get('seconds')}s)", flush=True)
    return {"results": state["results"] + [row], "i": state["i"] + 1}

def more(state: State) -> str:
    return "score" if state["i"] < len(state["leads"]) else "write"

def write(state: State) -> State:
    import pandas as pd
    df = pd.DataFrame(state["results"])
    df["_o"] = df["category"].map({c: n for n, c in enumerate(CATEGORIES)})
    df = df.sort_values(["score", "_o"], ascending=[False, True]).drop(columns="_o")
    cols = ["lead_id","company","contact","title","employees","stated_budget_usd","category","score","rationale","needs_human_review","guardrail_flags","email","source","message"]
    df = df[cols]; df.to_csv(os.path.join(OUT, "results.csv"), index=False)
    p = os.path.join(OUT, "results.xlsx")
    with pd.ExcelWriter(p, engine="openpyxl") as w:
        df.to_excel(w, index=False, sheet_name="Scored leads")
        ws = w.sheets["Scored leads"]
        for col, width in zip("ABCDEFGHIJKLMN", [8,30,16,22,10,12,10,7,70,10,28,32,16,60]): ws.column_dimensions[col].width = width
    print(df["category"].value_counts().to_dict())
    return state

g = StateGraph(State)
g.add_node("load", load); g.add_node("score", score_lead); g.add_node("write", write)
g.set_entry_point("load"); g.add_edge("load", "score")
g.add_conditional_edges("score", more, {"score": "score", "write": "write"})
g.add_edge("write", END)
app = g.compile()

if __name__ == "__main__":
    open(os.path.join(OUT, "audit_log.jsonl"), "w").close()
    app.invoke({"leads": [], "i": 0, "results": []}, {"recursion_limit": 500})
