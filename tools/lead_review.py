"""Merge recent exported alerts and Firecrawl leads without promoting them to verified."""
import json
import time
from datetime import datetime
from hunter import canonical

def consolidate(root, rows, tracker):
    def key(row):
        if row.get("url"):
            try:
                return canonical(row["url"])
            except ValueError:
                pass
        return tuple((row.get(k) or "").strip().casefold() for k in ("company","title","location"))
    def read(name, default):
        path=root/name
        if path.exists() and time.time()-path.stat().st_mtime<8*86400:
            return json.loads(path.read_bytes())
        return default
    seen={key(x) for x in rows}
    seen.update(key(x) for x in tracker if x.get("url"))
    result=[]
    for x in [*read("firecrawl_review_queue.json",{}).values(), *read("alerts.json",[])]:
        stamp=x.get("checked_at") or x.get("alert_received")
        if stamp:
            try:
                if time.time()-datetime.fromisoformat(stamp.replace("Z","+00:00")).timestamp()>8*86400:
                    continue
            except (TypeError,ValueError,AttributeError):
                continue
        if x.get("status") in ("duplicate","expired","closed") or key(x) in seen:
            continue
        seen.add(key(x))
        result.append(dict(x,action="Check live posting and requirements before scoring"))
    return result
