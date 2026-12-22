"""Import authorized job-alert exports. No board scraping or application actions."""
import argparse
import collections
import datetime as dt
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import alert_import
from hunt_all import save, OUT

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("files",nargs="+",type=Path,help="JSON arrays of Gmail message exports")
    ap.add_argument("--out",type=Path,default=OUT.parent/"extra_alerts_cli.json")
    args=ap.parse_args()
    messages={}
    for path in args.files:
        for m in json.loads(path.read_text(encoding="utf-8-sig")):
            if m.get("id") and (m.get("html") or m.get("body") or m.get("payload")):
                messages[m["id"]]=m
    rows=alert_import.extract_rows_from_messages(list(messages.values()))
    save(args.out,rows)
    counts=collections.Counter(r["site"] for r in rows)
    save(OUT/"board_import_report.json",dict(messages=len(messages),cards=len(rows),sources=dict(counts),
        note="Alert receipt dates are not posting dates. Verify employer descriptions before scoring."))
    print(len(messages),"messages",len(rows),"cards",dict(counts))

if __name__=="__main__":
    main()
