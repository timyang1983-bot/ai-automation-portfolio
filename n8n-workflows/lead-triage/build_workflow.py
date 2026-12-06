"""Generates workflow/lead-triage.n8n.json (importable into n8n)."""
import json, os, uuid
import sys
sys.path.insert(0, os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "ai-agents", "lead-scoring-agent")))
import lead_scorer as LS   # reuse the exact same prompt + few-shot examples as the Python agent
SYSTEM = LS.SYSTEM
_OLD = ("You qualify inbound sales leads for an AI-automation freelancer ($2k-$40k projects: n8n, LLM agents, API integrations). "
 "Categories: Hot (clear project + stated budget >= $5k + near-term timeline), Warm (real need but budget/timing unclear or small), "
 "Nurture (just exploring / far-future), Reject (spam, test, unethical, unrelated, free work). Score 1-5 (Hot 4-5, Warm 3-4, Nurture 2-3, Reject 1). "
 "Use the computed fields as given; do not invent facts. rationale: ONE short sentence citing facts from the lead. Answer as JSON.")
SCHEMA_JS = json.dumps(LS.SCHEMA)
SHOTS_JS = json.dumps([m for u, a in LS.SHOTS for m in ({"role": "user", "content": json.dumps(u)}, {"role": "assistant", "content": json.dumps(a)})])
features_js_tpl = r"""
const b = $json.body || $json;
const nums = String(b.stated_budget_usd || '0').replace(/,/g,'').split('-').map(x => parseInt(x,10)).filter(n => !isNaN(n));
const free = /@(gmail|outlook|yahoo|hotmail|tempmail)\./i.test(b.email || '');
const emp = parseInt(b.employees || 0, 10);
const SYSTEM = __SYSTEM__;
const SHOTS = __SHOTS__;
const SCHEMA = __SCHEMA__;
const features = {
    free_email_domain: free,
    budget_max_usd: nums.length ? Math.max(...nums) : 0,
    budget_at_least_5k: nums.length > 0 && Math.min(...nums) >= 5000,
    company_size_band: emp < 10 ? 'micro(<10)' : emp < 100 ? 'small(10-99)' : emp < 1000 ? 'mid(100-999)' : 'enterprise(1000+)'
  };
const userMsg = JSON.stringify({ company: b.company, title: b.title, industry: b.industry, source: b.source, message: b.message, stated_budget_usd: b.stated_budget_usd, ...features });
const request = { model: 'qwen2.5-3b-instruct', temperature: 0.1, max_tokens: 200,
  messages: [{ role: 'system', content: SYSTEM }, ...SHOTS, { role: 'user', content: userMsg }],
  response_format: { type: 'json_schema', json_schema: { name: 'lead', strict: true, schema: SCHEMA } } };
return [{ json: { lead: b, features, request } }];
""".strip()
features_js = features_js_tpl.replace("__SYSTEM__", json.dumps(SYSTEM)).replace("__SHOTS__", SHOTS_JS).replace("__SCHEMA__", SCHEMA_JS)
guard_js = r"""
const prev = $('Compute features').first().json;
const feats = prev.features, lead = prev.lead;
const raw = $json.choices[0].message.content;
let out; const flags = [];
try { out = JSON.parse(raw); } catch (e) { out = { category: 'Nurture', score: 2, rationale: 'LLM output not parseable' }; flags.push('unparseable LLM output'); }
let { category, score, rationale } = out; score = parseInt(score, 10);
if (feats.free_email_domain && score > 3) { score = 3; flags.push('capped: free e-mail domain'); }
if (category === 'Hot' && !feats.budget_at_least_5k) { category = 'Warm'; score = 4; flags.push('downgraded Hot->Warm: stated budget below $5k'); }
const band = { Hot: [4,5], Warm: [3,4], Nurture: [2,3], Reject: [1,1] }[category] || [1,5];
score = Math.min(Math.max(score, band[0]), band[1]);
const rl = (rationale || '').toLowerCase();
if (rl.includes('free e') && !feats.free_email_domain) flags.push('rationale claims free e-mail domain but domain is a company domain');
if ((rl.includes('no budget') || rl.includes('no stated budget')) && feats.budget_max_usd > 0) flags.push('rationale says no budget but a budget was stated');
const needs_human_review = flags.length > 0 || score === 3;
return [{ json: { lead_id: lead.lead_id, company: lead.company, category, score, rationale, needs_human_review, guardrail_flags: flags, model: $json.model, raw_llm_output: raw } }];
""".strip()
body_expr = "={{ JSON.stringify($json.request) }}"
def n(name, typ, ver, pos, params, **kw): return {"parameters": params, "id": str(uuid.uuid5(uuid.NAMESPACE_DNS, name)), "name": name, "type": typ, "typeVersion": ver, "position": pos, **kw}
nodes = [
 n("Webhook: new lead", "n8n-nodes-base.webhook", 2, [0, 200], {"httpMethod": "POST", "path": "lead-score", "responseMode": "responseNode", "options": {}}, webhookId="lead-score-demo"),
 n("Compute features", "n8n-nodes-base.code", 2, [240, 200], {"jsCode": features_js}),
 n("LLM: classify + score", "n8n-nodes-base.httpRequest", 4.2, [480, 200], {"method": "POST", "url": "http://127.0.0.1:8081/v1/chat/completions", "sendBody": True, "specifyBody": "json", "jsonBody": body_expr, "options": {"timeout": 120000}}),
 n("Guardrails", "n8n-nodes-base.code", 2, [720, 200], {"jsCode": guard_js}),
 n("Hot lead?", "n8n-nodes-base.if", 2.2, [960, 200], {"conditions": {"options": {"caseSensitive": True, "leftValue": "", "typeValidation": "strict", "version": 2}, "conditions": [{"id": "c1", "leftValue": "={{ $json.category }}", "rightValue": "Hot", "operator": {"type": "string", "operation": "equals"}}], "combinator": "and"}, "options": {}}),
 n("Alert sales rep (placeholder: Slack / e-mail node)", "n8n-nodes-base.noOp", 1, [1200, 100], {}),
 n("Add to nurture / reject queue (placeholder: Sheets / CRM node)", "n8n-nodes-base.noOp", 1, [1200, 300], {}),
 n("Respond with result", "n8n-nodes-base.respondToWebhook", 1.1, [1500, 200], {"respondWith": "json", "responseBody": "={{ $('Guardrails').first().json }}", "options": {}}),
]
c = lambda a, b, i=0: {a: {"main": [[{"node": b, "type": "main", "index": 0}]]}}
conn = {
 "Webhook: new lead": {"main": [[{"node": "Compute features", "type": "main", "index": 0}]]},
 "Compute features": {"main": [[{"node": "LLM: classify + score", "type": "main", "index": 0}]]},
 "LLM: classify + score": {"main": [[{"node": "Guardrails", "type": "main", "index": 0}]]},
 "Guardrails": {"main": [[{"node": "Hot lead?", "type": "main", "index": 0}]]},
 "Hot lead?": {"main": [[{"node": "Alert sales rep (placeholder: Slack / e-mail node)", "type": "main", "index": 0}], [{"node": "Add to nurture / reject queue (placeholder: Sheets / CRM node)", "type": "main", "index": 0}]]},
 "Alert sales rep (placeholder: Slack / e-mail node)": {"main": [[{"node": "Respond with result", "type": "main", "index": 0}]]},
 "Add to nurture / reject queue (placeholder: Sheets / CRM node)": {"main": [[{"node": "Respond with result", "type": "main", "index": 0}]]},
}
wf = {"name": "AI lead triage (demo)", "nodes": nodes, "connections": conn, "active": False, "settings": {"executionOrder": "v1"}, "id": "leadTriageDemo01", "versionId": str(uuid.uuid4())}
import os; os.makedirs("workflow", exist_ok=True)
json.dump(wf, open("workflow/lead-triage.n8n.json", "w"), indent=2)
json.dump([wf], open("workflow/_import.json", "w"))
print("ok")
