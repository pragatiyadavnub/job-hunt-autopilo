"""Import Firecrawl jobs_search results into a review-only queue.

The connector can return shortened descriptions. Imported rows are never
treated as verified applications or added to the scored Hunter candidates.
"""
import argparse
import json
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit


def merge_results(existing, payload):
    rows = payload.get("results")
    if not isinstance(rows, list):
        raise ValueError("Expected a Firecrawl jobs_search results array")
    queue = dict(existing)
    for row in rows:
        if row.get("status") not in ("open", "unverified"):
            continue
        url = urlsplit(row.get("url") or "")
        if url.scheme != "https" or not url.hostname or url.username or url.password:
            continue
        key = urlunsplit((url.scheme, url.netloc.lower(), url.path.rstrip("/"), url.query, ""))
        queue[key] = {k: row.get(k) for k in ("title", "company", "location", "url", "apply_url",
                     "posted_at", "checked_at", "source", "source_type", "status")}
        queue[key]["review_reason"] = "Verify full employer description, application status and requirements"
    return queue


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("input", type=Path)
    p.add_argument("--queue", type=Path, required=True)
    a = p.parse_args()
    payload = json.loads(a.input.read_text(encoding="utf-8-sig"))
    existing = json.loads(a.queue.read_text(encoding="utf-8-sig")) if a.queue.exists() else {}
    queue = merge_results(existing, payload)
    a.queue.parent.mkdir(parents=True, exist_ok=True)
    tmp = a.queue.with_suffix(".tmp")
    tmp.write_text(json.dumps(queue, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(a.queue)
    print(f"Review queue contains {len(queue)} URLs")

if __name__ == "__main__":
    main()
