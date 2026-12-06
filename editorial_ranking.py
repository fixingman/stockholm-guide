"""Validate recorded human/AI editorial judgments, never invent event merit."""
WEIGHTS = (25, 20, 15, 10, 10, 20)
DIMENSIONS = ("unusual", "culture", "timeliness", "discovery", "access", "seasonal")
SECTIONS = ("top3", "new_discoveries", "worth_reconsidering", "calendar_only_events")

def score(values):
    if (not isinstance(values, list) or len(values) != len(WEIGHTS)
        or any(type(v) is not int or v < 0 or v > 5 for v in values)):
        raise ValueError("Six integer judgments 0–5 required in policy order")
    return sum(v*w for v,w in zip(values, WEIGHTS))/5

def audit(issue):
    selected = {e["url"]: section for section in SECTIONS
                for e in issue.get(section, []) if e.get("url")}
    ledger = issue.get("editorial_ranking", {})
    rows = ledger.get("rows", {}) if isinstance(ledger, dict) else {}
    if not isinstance(rows, dict):
        rows = {}
    errors, missing, totals = [], [], {}
    for url, section in selected.items():
        row = rows.get(url)
        if not isinstance(row, dict):
            missing.append(url)
            continue
        if row.get("excluded"):
            if section != "calendar_only_events" or not row.get("reason"):
                errors.append("Invalid ranked exclusion: " + url)
            continue
        try:
            totals[url] = score(row.get("scores"))
        except ValueError:
            errors.append("Invalid score: " + url)
        if section != "calendar_only_events" and not row.get("reason"):
            errors.append("Newsletter selection needs editorial reason: " + url)
    extras = sorted(set(rows) - set(selected))
    if extras:
        errors.append("Ranked URLs no longer in eligible pool; reconcile removed rows")
    if missing:
        errors.append(f"{len(missing)} event judgments still missing")
    return {"ok": not errors, "errors": errors, "missing_urls": missing, "extra_urls": extras,
            "ranked_count": len(selected)-len(missing), "pool_count": len(selected),
            "totals": totals, "dimensions": list(DIMENSIONS),
            "note": "Recorded subjective judgments, not proof of factual verification or ranking quality."}
