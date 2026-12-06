"""Render PNG screenshots of the real run output (results table + pipeline/audit view) with headless Chrome."""
import pandas as pd, json, html, subprocess, os
h = os.path.dirname(os.path.abspath(__file__)); os.makedirs(f"{h}/screenshots", exist_ok=True)
d = pd.read_csv(f"{h}/output/results.csv").fillna("")
audit = [json.loads(l) for l in open(f"{h}/output/audit_log.jsonl")]
col = {"Hot": "#d93025", "Warm": "#f29900", "Nurture": "#1a73e8", "Reject": "#80868b"}
css = """body{margin:0;font-family:Inter,Segoe UI,Helvetica,Arial,sans-serif;background:#f6f7f9;color:#202124;width:1000px;height:750px;overflow:hidden}
.top{background:#14213d;color:#fff;padding:18px 28px}.top h1{margin:0;font-size:24px}.top p{margin:4px 0 0;color:#c9d1e3;font-size:13px}
.chips{display:flex;gap:10px;padding:14px 28px}.chip{background:#fff;border-radius:8px;padding:8px 14px;font-size:13px;box-shadow:0 1px 2px #0002}.chip b{font-size:20px;display:block}
table{border-collapse:collapse;margin:0 28px;width:944px;background:#fff;box-shadow:0 1px 3px #0002;border-radius:8px;overflow:hidden;font-size:12.5px}
th{background:#eef0f4;text-align:left;padding:7px 8px;font-size:11px;text-transform:uppercase;color:#5f6368}td{padding:6px 8px;border-top:1px solid #eee;vertical-align:top}
.b{color:#fff;border-radius:10px;padding:2px 9px;font-size:11px;font-weight:600}.s{font-weight:700;font-size:14px}.rv{color:#b06000;font-size:11px}
.foot{position:absolute;bottom:8px;left:28px;font-size:11px;color:#5f6368}
.box{margin:0 28px 14px;background:#fff;border-radius:8px;padding:14px 18px;box-shadow:0 1px 3px #0002}
.flow{display:flex;align-items:center;gap:8px;font-size:13px}.n{background:#e8f0fe;border:1px solid #1a73e8;border-radius:6px;padding:8px 10px;text-align:center}.a{color:#5f6368}
pre{margin:0;background:#101418;color:#c8e1ff;padding:12px;border-radius:6px;font-size:11px;white-space:pre-wrap;line-height:1.4}"""
cnt = d.category.value_counts().to_dict()
chips = "".join(f'<div class="chip"><b style="color:{col[c]}">{cnt.get(c,0)}</b>{c}</div>' for c in col) + f'<div class="chip"><b>{(d.needs_human_review=="yes").sum()}</b>flagged for human review</div><div class="chip"><b>{len(d)}</b>leads scored (SAMPLE data)</div>'
rows = ""
for _, r in d.head(11).iterrows():
    rows += f'<tr><td>{r.lead_id}</td><td>{html.escape(r.company.replace(" (SAMPLE)",""))}</td><td><span class="b" style="background:{col[r.category]}">{r.category}</span></td><td class="s">{r.score}</td><td>{html.escape(r.rationale)}{" <span class=rv>&#9873; review</span>" if r.needs_human_review=="yes" else ""}</td></tr>'
p1 = f"<style>{css}</style><div class='top'><h1>AI Lead Sort &amp; Score Agent</h1><p>LangGraph pipeline &middot; local Qwen2.5-3B-Instruct (Q4_K_M) via llama.cpp &middot; fictional sample leads &middot; top 11 of {len(d)} shown</p></div><div class='chips'>{chips}</div><table><tr><th>ID</th><th>Company (sample)</th><th>Category</th><th>Score</th><th>Rationale</th></tr>{rows}</table><div class='foot'>Real output of lead_scorer.py &mdash; full results in results.xlsx and audit_log.jsonl</div>"
a = audit[5]; ex = json.dumps({k: a[k] for k in ("lead_id","model","features","raw_output","seconds","final")}, indent=1)
fl = d[d.guardrail_flags != ""][["lead_id","guardrail_flags"]]
fltxt = "<br>".join(f"<b>{r.lead_id}</b>: {html.escape(r.guardrail_flags)}" for _, r in fl.iterrows()) or "none"
ev = open(f"{h}/output/evaluation.txt").read().splitlines()[0]
p2 = f"<style>{css}</style><div class='top'><h1>Pipeline, guardrails &amp; audit log</h1><p>Every decision is logged with the raw model output; deterministic rules check the model</p></div><div style='height:14px'></div><div class='box'><div class='flow'><div class='n'>load CSV</div><span class='a'>&rarr;</span><div class='n'>compute features<br><small>free e-mail, budget, size</small></div><span class='a'>&rarr;</span><div class='n'>LLM: category + score<br><small>JSON-schema constrained</small></div><span class='a'>&rarr;</span><div class='n'>guardrails<br><small>caps, fact-check, review flag</small></div><span class='a'>&rarr;</span><div class='n'>write CSV / XLSX / JSONL</div></div></div><div class='box'><b>Guardrail hits in this run</b><br><span style='font-size:12.5px'>{fltxt}</span></div><div class='box'><b>One audit-log entry (real)</b><pre>{html.escape(ex)}</pre></div><div class='box' style='font-size:12.5px'><b>Self-check vs author's hand labels (indicative):</b> {html.escape(ev)} &mdash; every miss is one level off.</div>"
for n, body in (("01-results.png", p1), ("02-pipeline-audit.png", p2)):
    open(f"/tmp/{n}.html", "w").write(f"<html><head><meta charset=\"utf-8\"></head><body>{body}</body></html>")
    subprocess.run(["google-chrome", "--headless=new", "--no-sandbox", "--disable-gpu", "--hide-scrollbars", "--window-size=1000,750", f"--screenshot={h}/screenshots/{n}", f"file:///tmp/{n}.html"], check=True, capture_output=True)
