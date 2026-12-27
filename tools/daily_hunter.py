"""Daily discovery and approved profile handoff. Scoring is a separate Codex step."""
import csv
import hashlib
import json
import sys
import time
from pathlib import Path
if __name__=="__main__":
    sys.path.insert(0,str(Path(__file__).resolve().parent))
from pypdf import PdfReader
from hunt_all import HERE,OUT,run,save
from hunter import canonical
import smart_watch, workable_watch
import portal_watch
import company_directory

def profile_config():
    import os
    path=Path(os.environ.get("HUNTER_PROFILE_CONFIG", OUT.parent/"profile_config.json"))
    return json.loads(path.read_text(encoding="utf-8-sig"))

def profile():
    cfg=profile_config()
    master=Path(cfg["master"])
    if hashlib.sha256(master.read_bytes()).hexdigest()!=cfg["sha256"]:
        raise ValueError("Master changed, confirm approval before scoring")
    return "\n".join(p.extract_text() for p in PdfReader(master).pages)

def merge(groups,tracker):
    seen=set()
    ids=set()
    blocked=set()
    for r in tracker:
        if r.get("url"):
            seen.add(canonical(r["url"]))
        blocked.add((r["employer"].lower(),r["job"].lower()))
    for rows in groups:
        for j in rows:
            url=canonical(j["url"])
            key=(j["company"].lower(),str(j.get("requisition_id") or "").lower())
            identity=(j.get("namespace") or j["company"],key[1],j.get("location"))
            if url in seen or key in blocked or (key[1] and identity in ids):
                continue
            if not j.get("description") or time.time()-j["last_checked"]>=86400:
                continue
            seen.add(url)
            ids.add(identity)
            yield j

def main():
    resume=profile()
    cfg=json.loads((HERE/"hunter_panel.json").read_bytes())
    errors={}
    groups=[]
    for name,fn in [("workable",workable_watch.scan),("portal",portal_watch.scan),("smart",lambda root: smart_watch.scan(root,60)),
                    ("feed",lambda root: run(cfg,root,budget=20))]:
        try:
            result=fn(OUT)
            groups.append(json.loads((OUT/"scoring.json").read_bytes()) if name=="feed" else result)
        except Exception as e:
            errors[name]=str(e)[:180]
    try:
        company_directory.build(OUT)
    except Exception as e:
        errors["company_directory"] = str(e)[:180]
    with (HERE/"tracker_index.csv").open(encoding="utf-8-sig") as f:
        rows=list(merge(groups,csv.DictReader(f,delimiter="|")))
    previous=OUT/"daily.json"
    old=json.loads(previous.read_bytes()) if previous.exists() else {}
    prior={canonical(x["url"]) for x in old.get("candidates",[])}
    save(OUT/"delta.json",dict(previous=old.get("as_of"),added=[x["url"] for x in rows if canonical(x["url"]) not in prior],retained=sum(canonical(x["url"]) in prior for x in rows)))
    save(OUT/"daily.json",dict(as_of=time.time(),master_sha256=profile_config()["sha256"],errors=errors,candidates=rows))
    from hunter_health import summarize
    save(OUT/"health.json", summarize(OUT))
    from triage_daily import triage
    facts_path = HERE/"form_facts.json"
    facts = json.loads(facts_path.read_text(encoding="utf-8-sig")) if facts_path.exists() else {}
    save(OUT/"triage.json", triage(rows, facts.get("application_excluded_locations", [])))
    from lead_review import consolidate
    from screen_jobs import screen
    with (HERE/"tracker_index.csv").open(encoding="utf-8-sig") as f:
        save(OUT/"combined_review.json",consolidate(OUT, rows, csv.DictReader(f,delimiter="|")))
    save(OUT/"screen_daily.json",screen(rows))
    print("Approved resume read",len(resume),"characters. Candidates for scoring",len(rows),"errors",errors)

if __name__=="__main__":
    import argparse
    argparse.ArgumentParser(description=__doc__).parse_args()
    main()
