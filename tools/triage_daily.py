"""Order daily descriptions for review. Priority is not a fit score."""
import argparse
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGET = re.compile(r"project manag|program(?:me)? manag|project control|project launch|\bpmo\b|\bnpd\b|\bnpi\b|industrial[is]ation", re.I)
DOMAIN = re.compile(r"manufactur|electronics|product development|\bnpd\b|\bnpi\b|engineering|industrial|procurement", re.I)
SPECIALIST = re.compile(r"civil|structural|construction|ports & marine|semiconductor facility|software|sap s4", re.I)
YEARS = re.compile(r"\b(\d{1,2})\s*(?:\+|(?:[-–]|to)\s*\d{1,2})?\s*(?:years|yrs)\b", re.I)


def triage(rows, excluded):
    output = []
    for row in rows:
        title = row.get("title") or ""
        body = row.get("description") or ""
        location = row.get("location") or ""
        notes = []
        excluded_match = any(city.casefold() in location.casefold() for city in excluded if city)
        if excluded_match:
            notes.append("Location exclusion mentioned; check alternative locations")
        if not body.strip():
            notes.append("Full description missing")
        if SPECIALIST.search(title):
            notes.append("Specialist domain in title; verify requirements")
        if any(int(m[1]) >= 8 for m in YEARS.finditer(body)):
            notes.append("Eight or more years mentioned; verify whether mandatory")
        if re.search(r"(?:scrum|SAFe framework|scaled agile)", body, re.I):
            notes.append("Verify software agile requirement against declared No")
        target = bool(TARGET.search(title))
        domain = bool(DOMAIN.search(title + " " + body))
        if excluded_match:
            group = "location_review"
        elif not body.strip():
            group = "description_needed"
        elif target and domain and not notes:
            group = "review_first"
        elif target:
            group = "needs_check"
        else:
            group = "other"
        output.append({"priority": group, "title": title, "company": row.get("company"),
                       "location": location, "url": row.get("url"), "notes": notes})
    order = {"review_first": 0, "needs_check": 1, "description_needed": 2, "location_review": 3, "other": 4}
    return sorted(output, key=lambda r: order[r["priority"]])


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input", type=Path, default=ROOT / "discovery/hunter/daily.json")
    p.add_argument("--output", type=Path)
    a = p.parse_args()
    facts = json.loads((ROOT / "tools/form_facts.json").read_text(encoding="utf-8-sig"))
    rows = triage(json.loads(a.input.read_text(encoding="utf-8-sig"))["candidates"],
                  facts.get("application_excluded_locations", []))
    result = json.dumps(rows, indent=2, ensure_ascii=False) + "\n"
    if a.output:
        a.output.write_text(result, encoding="utf-8")
    else:
        print(result)

if __name__ == "__main__":
    main()
