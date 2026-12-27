"""Render evidence-based reviewer judgments using the project's scoring rubric.

This tool validates and totals reviewed scores. It never infers qualifications
from titles and never submits applications.
"""
import argparse
import json
from pathlib import Path
from urllib.parse import urlsplit

LIMITS = {"role": 30, "seniority": 20, "evidence": 20, "location": 15,
          "domain": 10, "freshness": 5}


def score(row):
    url = urlsplit(row["url"])
    if url.scheme != "https" or not url.hostname:
        raise ValueError("An HTTPS posting URL is required")
    if not row.get("evidence") or not row.get("checked"):
        raise ValueError("Review evidence and check date are required")
    parts = row["parts"]
    if set(parts) != set(LIMITS) or any(type(parts[k]) is not int or not 0 <= parts[k] <= v
                                       for k, v in LIMITS.items()):
        raise ValueError("Invalid score components")
    raw = sum(parts.values())
    return min(raw, 45) if row.get("blockers") or row.get("unconfirmed_required") else raw


def render(rows):
    ranked = sorted(((score(r), r) for r in rows), key=lambda pair: -pair[0])
    lines = ["# Reviewed job scores", "", "Review only. Scores use reviewer-supplied evidence.", ""]
    for value, row in ranked:
        hold = bool(row.get("blockers") or row.get("unconfirmed_required"))
        lines.extend([f"## {value}/100 - {row['company']} - {row['title']}",
                      f"{row['location']} | {'Hold' if hold else row.get('status', 'Review')} | Checked {row['checked']}",
                      row["url"], "", "Components: " + ", ".join(f"{k} {row['parts'][k]}/{v}" for k,v in LIMITS.items()),
                      "Evidence: " + row["evidence"]])
        for key in ("blockers", "unconfirmed_required", "gaps"):
            if row.get(key):
                lines.append(key.replace("_", " ").capitalize() + ": " + "; ".join(row[key]))
        lines.append("")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="JSON array of reviewed postings")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = render(json.loads(args.input.read_text(encoding="utf-8-sig")))
    if args.output:
        args.output.write_text(result + "\n", encoding="utf-8")
    else:
        print(result)

if __name__ == "__main__":
    main()
