"""Summarize discovery coverage without making network requests."""
import argparse
import collections
import json
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "discovery" / "hunter"


def read(root, name, default):
    path = root / name
    return json.loads(path.read_text(encoding="utf-8-sig")) if path.exists() else default


def summarize(root=ROOT, now=None):
    now = time.time() if now is None else now
    daily = read(root, "daily.json", {})
    rows = daily.get("candidates", [])
    sources = {}
    for row in rows:
        source = row.get("source") or "unknown"
        stats = sources.setdefault(source, {"records": 0, "checked_last_hour": 0})
        stats["records"] += 1
        checked = row.get("last_checked")
        if isinstance(checked, (float, int)) and 0 <= now - checked < 3600:
            stats["checked_last_hour"] += 1
    smart = read(root, "smart.json", {}).get("tasks", {})
    feeds = read(root, "state.json", {}).get("tasks", {})
    review = read(root, "portal_review.json", [])
    as_of = daily.get("as_of")
    return {
        "as_of": now,
        "daily_age_seconds": round(now - as_of) if isinstance(as_of, (int, float)) else None,
        "candidate_records": len(rows),
        "sources": sources,
        "errors": daily.get("errors", {}),
        "portal_review": [{"company": x.get("company"), "reason": x.get("reason")} for x in review],
        "workable_tasks": {k: {"total": v.get("total"), "matched": len(v.get("rows", [])),
                                "error": v.get("error")} for k,v in read(root,"workable.json",{}).items()},
        "smart_tasks": {k: {"status": v.get("status"), "pending": len(v.get("pending", [])),
                              "last_checked": v.get("checked"), "error": v.get("error")}
                        for k, v in smart.items()},
        "feed_tasks": {k: {"status": v.get("status"), "last_success": v.get("last_success"),
                           "error": v.get("error")} for k, v in feeds.items()},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = json.dumps(summarize(args.root), indent=2, ensure_ascii=False)
    if args.output:
        args.output.write_text(result + "\n", encoding="utf-8")
    else:
        print(result)


if __name__ == "__main__":
    main()
