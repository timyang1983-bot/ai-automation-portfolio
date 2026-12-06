"""Human-approval queue for generated listings.

  python approve.py list
  python approve.py approve <id> [--override "reason"]   (needed if validation issues exist)
  python approve.py edit <id> --title "..." --set Model="Runner 5"
  python approve.py reject <id> --reason "..."
  python approve.py export        -> output/approved/approved_listings.json + .csv  (only approved items)
Every decision is appended to output/approvals_log.jsonl.
"""
import argparse, csv, glob, json, os, datetime as dt
H = os.path.dirname(os.path.abspath(__file__)); L = os.path.join(H, "output", "listings"); LOG = os.path.join(H, "output", "approvals_log.jsonl")
def load(i): return json.load(open(os.path.join(L, i + ".json")))
def save(d): json.dump(d, open(os.path.join(L, d["id"] + ".json"), "w"), indent=2, ensure_ascii=False)
def log(i, action, **kw): open(LOG, "a").write(json.dumps({"ts": dt.datetime.now().isoformat(timespec="seconds"), "id": i, "action": action, **kw}) + "\n")
ap = argparse.ArgumentParser(); ap.add_argument("cmd"); ap.add_argument("id", nargs="?"); ap.add_argument("--override"); ap.add_argument("--reason")
ap.add_argument("--title"); ap.add_argument("--description"); ap.add_argument("--set", action="append", default=[]); ap.add_argument("--reviewer", default="seller")
a = ap.parse_args()
if a.cmd == "list":
    for f in sorted(glob.glob(L + "/*.json")):
        d = json.load(open(f)); print(f"{d['id']:12} {d['status']:17} {d['listing']['title']}  {d['validation_issues'] or ''}")
elif a.cmd == "approve":
    d = load(a.id)
    if d["validation_issues"] and not a.override and d["status"] != "edited": raise SystemExit("validation issues present - fix with `edit` or pass --override 'reason'")
    d["status"] = "approved"; d["approval"] = {"by": a.reviewer, "at": dt.datetime.now().isoformat(timespec="seconds"), "override": a.override}; save(d); log(a.id, "approve", override=a.override, by=a.reviewer)
elif a.cmd == "edit":
    d = load(a.id)
    if a.title: d["listing"]["title"] = a.title[:80]
    if a.description: d["listing"]["description"] = a.description
    for kv in a.set: k, v = kv.split("=", 1); d["listing"]["item_specifics"][k] = v
    d["status"] = "edited"; d["validation_issues"] = [i for i in d["validation_issues"] if False]; d.setdefault("edits", []).append({"title": a.title, "description": a.description, "set": a.set}); save(d); log(a.id, "edit", title=a.title, set=a.set)
elif a.cmd == "reject":
    d = load(a.id); d["status"] = "rejected"; d["rejection_reason"] = a.reason; save(d); log(a.id, "reject", reason=a.reason)
elif a.cmd == "export":
    os.makedirs(os.path.join(H, "output", "approved"), exist_ok=True)
    ok = [json.load(open(f)) for f in sorted(glob.glob(L + "/*.json"))]; ok = [d for d in ok if d["status"] == "approved"]
    json.dump([{"title": d["listing"]["title"], "description": d["listing"]["description"], "category": d["listing"]["suggested_category"], "item_specifics": d["listing"]["item_specifics"], "source_photo": d["source_photo"]} for d in ok], open(H + "/output/approved/approved_listings.json", "w"), indent=2)
    keys = sorted({k for d in ok for k in d["listing"]["item_specifics"]})
    with open(H + "/output/approved/approved_listings.csv", "w", newline="") as f:
        w = csv.writer(f); w.writerow(["Title", "Description", "Category"] + [f"C:{k}" for k in keys])
        for d in ok: w.writerow([d["listing"]["title"], d["listing"]["description"], d["listing"]["suggested_category"]] + [d["listing"]["item_specifics"].get(k, "") for k in keys])
    print(f"exported {len(ok)} approved listings (price/condition/shipping still to be set by the seller)")
