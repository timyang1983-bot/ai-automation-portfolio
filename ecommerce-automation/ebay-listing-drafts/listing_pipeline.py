"""Product photos -> eBay-style listing JSON (vision LLM, dedupe, validation, human approval queue).

Any OpenAI-compatible vision endpoint works (set LLM_BASE_URL / LLM_MODEL / LLM_API_KEY).
Nothing is posted to eBay: output is `output/listings/*.json` with status "pending_approval".
Price, condition, quantity and shipping are NEVER invented - they are left for the seller.
"""
import base64, glob, json, os, re, sys, time, datetime as dt
import requests
from PIL import Image

BASE_URL = os.getenv("LLM_BASE_URL", "http://localhost:8082/v1")
MODEL = os.getenv("LLM_MODEL", "qwen2.5-vl-3b-instruct")
API_KEY = os.getenv("LLM_API_KEY", "none")
HERE = os.path.dirname(os.path.abspath(__file__))
PHOTOS = os.getenv("PHOTOS_DIR", os.path.join(HERE, "sample_photos"))
OUT = os.path.join(HERE, "output"); LISTINGS = os.path.join(OUT, "listings")
os.makedirs(LISTINGS, exist_ok=True)

EXTRACT_SCHEMA = {"type": "object", "additionalProperties": False, "properties": {
    "product_type": {"type": "string"}, "brand": {"type": "string"}, "model": {"type": "string"},
    "color": {"type": "string"}, "material": {"type": "string"},
    "visible_text": {"type": "array", "items": {"type": "string"}},
    "notable_features": {"type": "array", "items": {"type": "string"}},
    "confidence": {"type": "string", "enum": ["high", "medium", "low"]}},
  "required": ["product_type", "brand", "model", "color", "material", "visible_text", "notable_features", "confidence"]}
LISTING_SCHEMA = {"type": "object", "additionalProperties": False, "properties": {
    "title": {"type": "string"}, "description": {"type": "string"},
    "suggested_category": {"type": "string"},
    "item_specifics": {"type": "object", "additionalProperties": {"type": "string"}}},
  "required": ["title", "description", "suggested_category", "item_specifics"]}

def chat(messages, schema, name, max_tokens=500, attempts=3):
    last = None
    for i in range(attempts):  # constrained decoding can occasionally emit malformed JSON on small models -> retry
        try:
            return _chat(messages, schema, name, max_tokens, 0.0 + 0.3 * i)
        except (json.JSONDecodeError, requests.RequestException) as e:
            last = e; print(f"  retry {i+1} ({type(e).__name__})", flush=True)
    raise last

def _chat(messages, schema, name, max_tokens, temp):
    body = {"model": MODEL, "temperature": temp, "seed": 7, "max_tokens": max_tokens, "messages": messages,
            "response_format": {"type": "json_schema", "json_schema": {"name": name, "schema": schema, "strict": True}}}
    t = time.time()
    r = requests.post(f"{BASE_URL}/chat/completions", json=body, headers={"Authorization": f"Bearer {API_KEY}"}, timeout=900)
    r.raise_for_status()
    raw = r.json()["choices"][0]["message"]["content"]
    return json.loads(raw), raw, round(time.time() - t, 1)

def dhash(path, size=8):  # perceptual hash: survives resize / recompression / small crops
    im = Image.open(path).convert("L").resize((size + 1, size)); px = list(im.get_flattened_data() if hasattr(im, 'get_flattened_data') else im.getdata()); bits = 0
    for y in range(size):
        for x in range(size):
            bits = (bits << 1) | (px[y * (size + 1) + x] > px[y * (size + 1) + x + 1])
    return bits

def ham(a, b): return bin(a ^ b).count("1")

def data_url(path):
    im = Image.open(path).convert("RGB"); im.thumbnail((768, 768))
    import io; buf = io.BytesIO(); im.save(buf, "JPEG", quality=88)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()

def norm(s): return re.sub(r"[^a-z0-9]", "", s.lower())

UNVERIFIABLE = ["noise cancel", "noise-cancel", "wireless", "bluetooth", "waterproof", "water-resistant", "genuine", "authentic", "vintage", "rare", "cushion", "breathable", "elastic", "lightweight", "comfortable", "long-lasting", "leather", "cordless", "digital"]
SPEC_KEYS = ["Brand", "Model", "Type", "Color", "Material"]

def build_specifics(ex):  # deterministic: only whitelisted eBay-style keys, only from the vision facts
    vals = {"Brand": ex["brand"], "Model": ex["model"], "Type": ex["product_type"], "Color": ex["color"], "Material": ex["material"]}
    return {k: v.strip() for k, v in vals.items() if v and v.strip() and v.strip().lower() not in ("not specified", "unknown", "n/a", "none")}

def validate(listing, ex):
    """Deterministic checks on the model output. Returns (issues, fixed listing)."""
    issues = []; notes = []; t = listing["title"].strip()
    if len(t) > 80:
        cut = t[:80].rsplit(" ", 1)[0]; issues.append(f"title truncated {len(t)}->{len(cut)} chars (eBay max 80)"); t = cut
    if ex["brand"] and norm(ex["brand"]) not in norm(t): issues.append("brand missing from title")
    if re.search(r"[A-Z]{6,}.*[A-Z]{6,}.*[A-Z]{6,}", t) or "!!" in t: issues.append("title looks like shouting")
    if re.search(r"[$€£]\s?\d|\bfree shipping\b|\bbrand new\b|\bmint\b|\bwarranty\b", listing["description"], re.I):
        issues.append("description makes price/condition/shipping/warranty claims the photo cannot support")
    seen_text = " ".join(ex["visible_text"]).lower()
    claims = sorted({w for w in UNVERIFIABLE if w in (listing["title"] + " " + listing["description"]).lower() + " " + " ".join(ex["notable_features"]).lower() and w not in seen_text})
    if claims: issues.append("unverifiable feature claims (not visible in photo): " + ", ".join(claims))
    if len(ex["model"].split()) > 3: issues.append(f"model field looks like a description: '{ex['model']}'"); ex["model"] = ""
    if not ex["model"]: notes.append("model number not detected - seller may add it")
    if not re.search(r"confirm\w*[^.]*seller|seller[^.]*confirm", listing["description"], re.I):
        listing["description"] = listing["description"].rstrip() + " Condition, size and shipping to be confirmed by seller."
    listing["item_specifics"] = build_specifics(ex)
    if ex["confidence"] == "low": issues.append("vision confidence low")
    if not ex["brand"] or ex["brand"].lower() in ("unknown", "n/a", "none", ""): issues.append("brand not detected")
    listing["title"] = t
    return issues, notes, listing

def run():
    photos = sorted(glob.glob(os.path.join(PHOTOS, "*.jpg")) + glob.glob(os.path.join(PHOTOS, "*.png")))
    log = open(os.path.join(OUT, "run_log.jsonl"), "w"); seen = []; keys = {}; summary = []
    for p in photos:
        name = os.path.basename(p); h = dhash(p)
        dup = next((n for n, hh in seen if ham(h, hh) <= 10), None)
        if dup:
            rec = {"photo": name, "action": "skipped_duplicate_image", "duplicate_of": dup, "hamming": ham(h, dict(seen)[dup])}
            log.write(json.dumps(rec) + "\n"); summary.append(rec); print("DUP ", name, "==", dup, flush=True); continue
        seen.append((name, h))
        ex, raw1, s1 = chat([{"role": "system", "content": "You are a careful e-commerce cataloguer. Only report what is visible in the photo. Copy brand/model text exactly as printed; use an empty string if you cannot read it. A model is a short alphanumeric code (e.g. AX-200), never a description. notable_features: only things you can literally see (shapes, colours, parts) - do NOT infer functions such as wireless, noise cancelling, waterproof, cushioning or materials you cannot be sure of."},
                             {"role": "user", "content": [{"type": "image_url", "image_url": {"url": data_url(p)}}, {"type": "text", "text": "Identify this product for a marketplace listing. Fill every field."}]}], EXTRACT_SCHEMA, "extract")
        lst, raw2, s2 = chat([{"role": "system", "content": "You write accurate eBay listings for a seller. Use ONLY the facts provided. Never state price, condition, shipping, warranty or size you were not given. Title: max 80 chars, Brand + Model + product type + 1-2 key attributes, no shouting. Description: 2-3 plain sentences + 'Condition, size and shipping to be confirmed by seller.' Leave item_specifics as an empty object {} (they are filled by code)."},
                              {"role": "user", "content": "Facts from the photo:\n" + json.dumps(ex)}], LISTING_SCHEMA, "listing", 600)
        issues, notes, lst = validate(lst, ex)
        key = norm(ex["brand"]) + "|" + norm(ex["model"])
        if key != "|" and key in keys:
            issues.append(f"duplicate listing key (same brand+model as {keys[key]})")
        keys[key] = name
        status = "pending_approval" if not issues else "needs_edit"
        out = {"id": os.path.splitext(name)[0], "source_photo": name, "status": status, "validation_issues": issues, "notes": notes,
               "vision_extraction": ex, "listing": lst,
               "seller_must_provide": {"price": None, "condition": None, "quantity": None, "shipping_profile": None},
               "meta": {"model": MODEL, "seconds": {"vision": s1, "listing": s2}, "created": dt.datetime.now().isoformat(timespec="seconds")}}
        json.dump(out, open(os.path.join(LISTINGS, out["id"] + ".json"), "w"), indent=2, ensure_ascii=False)
        log.write(json.dumps({"photo": name, "action": "listing_created", "status": status, "raw_extract": raw1, "raw_listing": raw2, "issues": issues}) + "\n")
        summary.append({"photo": name, "action": "listing_created", "status": status}); print("OK  ", name, status, issues, f"({s1}s+{s2}s)", flush=True)
    log.close(); return summary

if __name__ == "__main__":
    run()
