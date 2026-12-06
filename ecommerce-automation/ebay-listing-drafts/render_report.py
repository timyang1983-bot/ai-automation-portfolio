"""Render PNG screenshots of the real run output with headless Chrome."""
import json, glob, html, os, subprocess, base64
h = os.path.dirname(os.path.abspath(__file__)); os.makedirs(f"{h}/screenshots", exist_ok=True)
L = [json.load(open(f)) for f in sorted(glob.glob(f"{h}/output/listings/*.json"))]
runlog = [json.loads(l) for l in open(f"{h}/output/run_log.jsonl")]
def img(p, w=100, hh=75):
    return f'<img src="data:image/jpeg;base64,{base64.b64encode(open(p,"rb").read()).decode()}" style="width:{w}px;height:{hh}px;object-fit:cover;border-radius:6px">'
col = {"approved": "#188038", "needs_edit": "#d93025", "pending_approval": "#f29900", "edited": "#1a73e8"}
lab = {"approved": "APPROVED by human", "needs_edit": "NEEDS EDIT", "pending_approval": "PENDING", "edited": "EDITED"}
css = """body{margin:0;font-family:Inter,Segoe UI,Helvetica,Arial,sans-serif;background:#f6f7f9;color:#202124;width:1000px;height:750px;overflow:hidden}
.top{background:#232f3e;color:#fff;padding:16px 28px}.top h1{margin:0;font-size:23px}.top p{margin:4px 0 0;color:#cfd8e3;font-size:12.5px}
.row{display:flex;gap:14px;background:#fff;margin:9px 28px 0;padding:10px 12px;border-radius:8px;box-shadow:0 1px 3px #0002;align-items:center}
.t{font-weight:700;font-size:14.5px}.d{font-size:12px;color:#5f6368;margin:3px 0}.chip{display:inline-block;background:#eef0f4;border-radius:10px;padding:2px 8px;font-size:11px;margin:2px 3px 0 0}
.b{color:#fff;border-radius:10px;padding:3px 10px;font-size:11px;font-weight:700;white-space:nowrap}.iss{font-size:11px;color:#b3261e;margin-top:3px}
.foot{position:absolute;bottom:8px;left:28px;font-size:11px;color:#5f6368}.box{margin:12px 28px 0;background:#fff;border-radius:8px;padding:12px 16px;box-shadow:0 1px 3px #0002;font-size:12.5px}
pre{margin:6px 0 0;background:#101418;color:#c8e1ff;padding:10px;border-radius:6px;font-size:10.5px;white-space:pre-wrap;line-height:1.35}"""
rows = ""
for d in L:
    chips = "".join(f'<span class="chip"><b>{html.escape(k)}</b>: {html.escape(v)}</span>' for k, v in d["listing"]["item_specifics"].items())
    iss = f'<div class="iss">&#9873; {html.escape("; ".join(d["validation_issues"]))}</div>' if d["validation_issues"] else ""
    rows += f'<div class="row">{img(f"{h}/sample_photos/{d["source_photo"]}")}<div style="flex:1"><div class="t">{html.escape(d["listing"]["title"])}</div><div class="d">{html.escape(d["listing"]["description"][:150])}{"..." if len(d["listing"]["description"])>150 else ""}</div>{chips}{iss}</div><span class="b" style="background:{col[d["status"]]}">{lab[d["status"]]}</span></div>'
dup = [r for r in runlog if r["action"] == "skipped_duplicate_image"][0]
p1 = f"<style>{css}</style><div class='top'><h1>Photos &rarr; eBay Listing Drafts (human-approval queue)</h1><p>Local Qwen2.5-VL-3B vision model via llama.cpp &middot; AI-generated sample photos, fictional brands &middot; 6 uploads &rarr; 5 listings + 1 duplicate skipped</p></div>{rows}<div class='foot'>Real output of listing_pipeline.py + approve.py. Price, condition &amp; shipping are never invented &mdash; left for the seller. Nothing is posted to eBay.</div>"
c = next(d for d in L if d["id"] == "camera"); hp = next(r for r in runlog if r.get("photo") == "camera.jpg")
ve = c["vision_extraction"]; ex = "vision_extraction:\n" + "\n".join(f"  {k}: {json.dumps(v, ensure_ascii=False)}" for k, v in ve.items()) + "\nvalidation_issues: " + json.dumps(c["validation_issues"]) + "\nseller_must_provide: " + json.dumps(c["seller_must_provide"])
def fmt(r):
    extra = ", ".join(f"{k}={str(v)[:60]}" for k, v in r.items() if k not in ("ts", "id", "action") and v)
    return f"{r['ts'][11:]}  {r['id']:<11} {r['action']:<8} {extra}"
alog = "".join(f"<div>{html.escape(l.strip())}</div>" for l in open(f"{h}/output/approvals_log.jsonl"))
p2 = f"<style>{css}</style><div class='top'><h1>Under the hood: extraction, validation, dedupe, audit</h1><p>Structured JSON from a vision model, checked by deterministic rules before a human sees it</p></div><div class='box' style='display:flex;gap:14px'>{img(f'{h}/sample_photos/camera.jpg',200,150)}<div style='flex:1'><b>Vision extraction + validation (camera.jpg)</b><pre style='font-size:11px'>{html.escape(ex)}</pre></div></div><div class='box'><b>Duplicate detection (perceptual hash):</b> <code>{dup['photo']}</code> skipped as a re-upload of <code>{dup['duplicate_of']}</code> (Hamming distance {dup['hamming']}/64).</div><div class='box'><b>Human decisions are audit-logged (approvals_log.jsonl, demo reviewer)</b><pre style='color:#d2e3fc'>{''.join(f"<div>{html.escape(fmt(json.loads(l)))}</div>" for l in open(f'{h}/output/approvals_log.jsonl'))}</pre></div>"
for n, body in (("01-listing-queue.png", p1), ("02-validation-audit.png", p2)):
    open(f"/tmp/p2-{n}.html", "w").write(f"<html><head><meta charset=\"utf-8\"></head><body>{body}</body></html>")
    subprocess.run(["google-chrome", "--headless=new", "--no-sandbox", "--disable-gpu", "--hide-scrollbars", "--window-size=1000,750", f"--screenshot={h}/screenshots/{n}", f"file:///tmp/p2-{n}.html"], check=True, capture_output=True)
