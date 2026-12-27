"""Resumable public feed discovery. No application, tracker, or profile writes."""
import argparse
import datetime as dt
import email.utils
import hashlib
import html
import json
import re
import sys
import time
from pathlib import Path
from urllib.parse import urlsplit

import requests

HERE = Path(__file__).resolve().parent
if __name__ == "__main__":
    sys.path.insert(0, str(HERE))
from hunter_runner import Stage, main as run_pipeline
import ats_watch
import hunter
from posting_guard import guard

OUT = HERE.parent / "discovery" / "hunter"
DONE = {"complete", "empty_confirmed"}
HOSTS = {"greenhouse": "job-boards.greenhouse.io", "lever": "jobs.lever.co",
         "ashby": "jobs.ashbyhq.com"}


def save(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf8")
    tmp.replace(path)


def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True).encode()).hexdigest()


def endpoint(emp, offset, size):
    board = emp["board"]
    if not re.fullmatch(r"[a-zA-Z0-9_-]+", board):
        raise ValueError("invalid board")
    system = emp["system"]
    if emp.get("careers") != f"https://{HOSTS[system]}/{board}":
        raise ValueError("unconfirmed portal")
    return {
        "greenhouse": f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs?content=true",
        "ashby": f"https://api.ashbyhq.com/posting-api/job-board/{board}",
        "lever": f"https://api.lever.co/v0/postings/{board}?mode=json&skip={offset}&limit={size}"
    }[system]


def delay(value):
    if not value:
        return 0
    try:
        return max(0, int(value))
    except ValueError:
        try:
            return max(0, email.utils.parsedate_to_datetime(value).timestamp() - time.time())
        except (ValueError, TypeError):
            return 0


def parse(emp, payload):
    system = emp["system"]
    items = payload if system == "lever" else payload["jobs"]
    if not isinstance(items, list) or not all(isinstance(j, dict) for j in items):
        raise ValueError("unknown listing layout")
    return items


def verify(eid, emp, j, ref, checked):
    system, board = emp["system"], emp["board"]
    today = dt.date.fromtimestamp(checked)
    data = [j] if system == "lever" else {"jobs": [j]}
    base = getattr(ats_watch, "parse_" + system)(emp, data, today)[0]
    loc = [base["location"]] + (j.get("categories") or {}).get("allLocations", [])
    loc += [v.get("location") for v in j.get("secondaryLocations", [])]
    loc = sorted(set(x.strip() for x in loc if x and x.strip()))
    if system == "greenhouse":
        body = html.unescape(j.get("content") or "")
    elif system == "lever":
        body = (j.get("description") or j.get("descriptionPlain") or "")
        body += "".join("<h3>"+v["text"]+"</h3>"+v["content"] for v in j.get("lists", []))
        body += j.get("additional") or ""
    else:
        body = j.get("descriptionHtml") or j.get("descriptionPlain") or ""
    text, flags = guard(body, "auto")
    raw_url = base["url"]
    namespace = system + "/" + board
    sid = str(j.get("id") or "")
    req = str(j.get("requisition_id") or "") or None
    closing = j.get("application_deadline")
    reason = None
    status = "verified"
    url = None
    try:
        url = hunter.canonical(raw_url)
    except ValueError:
        pass
    apply = j.get("applyUrl") or url
    def allowed(link):
        p = urlsplit(link or "")
        return (p.scheme == "https" and p.netloc == HOSTS[system]
                and p.path.startswith("/"+board+"/") and sid in p.path.split("/"))
    if j.get("isListed") is False or (closing and dt.date.fromisoformat(closing[:10]) < today):
        status, reason = "closed", "unlisted or expired"
    elif not sid or not allowed(url) or not allowed(apply):
        status, reason = "review", "check board, job ID or destination"
    elif j.get("company_name") and j["company_name"] not in [emp["name"], *emp.get("aliases", [])]:
        status, reason = "review", "employer mismatch"
    elif base["posted"] and base["posted"] > today.isoformat():
        status, reason = "review", "future posting date"
    elif not text.strip() or not loc or not base["title"].strip():
        status, reason = "incomplete", "missing title, location or description"
    elif not flags["verdict"].startswith("posting_guard: clean"):
        status, reason = "review", "posting guard"
    elif not re.search(r'qualifications|responsibilities|requirements|you will|you.ll|experience|what you|about the role',text,re.I):
        status, reason = "review", "check for generic content"
    return dict(employer_id=eid, company=emp["name"], title=base["title"], locations=loc or None,
                location="; ".join(loc), source=system, site=base["site"], source_job_id=sid or None,
                requisition_id=req, namespace=namespace, url=url, original_url=raw_url,
                official_apply_url=apply if allowed(apply) else None, description=text or None,
                provenance=ref, posted=base["posted"] or None, closing=closing or None,
                first_seen=checked, last_checked=checked, method="published feed", status=status,
                reason=reason or "matched employer board and posting ID with guarded description")


def run(cfg, root=OUT, budget=12, size=100, get=requests.get, pause=5):
    start = time.time()
    db = root / "state.json"
    state = json.loads(db.read_bytes()) if db.exists() else {"tasks": {}, "seen": {}, "cooldowns": {}}
    tasks = state["tasks"]
    stopped = set()
    report = dict(requests=0, pages=0, new=0, attempted=[], outcomes={}, cost=None, tokens=None)
    active = cfg["active"]
    for eid in active:
        emp = cfg["directory"][eid]
        key = digest([emp["system"],emp.get("board"),emp["name"]])
        if tasks.get(eid, {}).get("key") != key:
            tasks[eid] = dict(key=key, offset=0, pages=[], status="not_attempted", next_due=0,
                              retries=0, last_attempt=0, last_success=None, total=None)
    for eid in sorted(active, key=lambda k: tasks[k]["last_attempt"]):
        t, emp = tasks[eid], cfg["directory"][eid]
        if t["next_due"] > time.time() or budget <= 0:
            report["outcomes"][eid] = "not_attempted"
            continue
        if emp["system"] not in HOSTS or not emp.get("board"):
            t.update(status="missing_portal", next_due=time.time()+86400)
            report["outcomes"][eid] = t["status"]
            continue
        while budget > 0:
            wait = 0
            try:
                url = endpoint(emp,t["offset"],size)
                host = urlsplit(url).hostname
                if host in stopped or state["cooldowns"].get(host,0)>time.time():
                    break
                if t["status"] in DONE:
                    t.update(pages=[], offset=0, total=None)
                    url = endpoint(emp,0,size)
                if report["requests"]:
                    time.sleep(pause)
                budget -= 1
                report["requests"] += 1
                if eid not in report["attempted"]:
                    report["attempted"].append(eid)
                t.update(last_attempt=time.time(), status="partial", error=None, next_due=0)
                res = get(url, timeout=18, allow_redirects=False, headers={"User-Agent":ats_watch.UA})
                if res.status_code != 200:
                    t["status"] = {401:"authentication_required",403:"blocked",429:"rate_limited",
                                   404:"missing_portal"}.get(res.status_code,"partial")
                    wait = delay(res.headers.get("Retry-After"))
                    raise RuntimeError("HTTP "+str(res.status_code))
                if "text/html" in res.headers.get("Content-Type",""):
                    t["status"]="blocked"
                    raise RuntimeError("unexpected HTML")
                data = res.json()
                items = parse(emp,data)
                fp = digest([j.get("id") for j in items])
                if any(page["fingerprint"]==fp for page in t["pages"]):
                    raise RuntimeError("repeated page; inspect cursor")
                ref = "evidence/"+digest(data)+".json"
                save(root/ref,data)
                t["pages"].append(dict(ref=ref, fingerprint=fp, url=url, checked=time.time(), count=len(items)))
                t["offset"] += len(items)
                report["pages"] += 1
                if isinstance(data,dict):
                    t["total"] = (data.get("meta") or {}).get("total")
                if emp["system"]!="lever" or len(items)<size:
                    if t["total"] is not None and t["offset"]!=t["total"]:
                        t["status"]="empty_unconfirmed" if not t["offset"] else "partial"
                        t["pages"],t["offset"]=[],0
                        raise RuntimeError("source count mismatch; restart scan")
                    t.update(status="complete" if t["offset"] else "empty_confirmed",
                             retries=0,last_success=time.time(),next_due=time.time()+82800)
                save(db,state)
                if t["status"] in DONE:
                    break
            except (ValueError,KeyError,TypeError,AttributeError,requests.RequestException,RuntimeError) as exc:
                if not isinstance(exc,(RuntimeError,requests.RequestException)):
                    t["status"]="parse_error"
                t["retries"]+=1
                wait=max(wait,min(86400,300*2**min(9,t["retries"])))
                t.update(error=str(exc)[:180],next_due=time.time()+wait)
                if t["status"] in ("blocked","authentication_required","missing_portal"):
                    t["next_due"]=max(t["next_due"],time.time()+86400)
                if isinstance(exc,(RuntimeError,requests.RequestException)):
                    stopped.add(host)
                    state["cooldowns"][host]=t["next_due"]
                save(db,state)
                break
        report["outcomes"][eid]=t["status"] if eid in report["attempted"] else "not_attempted"
    publish(cfg,root,state,report,start)
    save(db,state)
    return report


def reconcile(root, verified):
    """Board alerts are leads only. Never promote their descriptions or timestamps."""
    by_url = {r["url"]: r for r in verified}
    seen = set()
    results = []
    for path in sorted(root.parent.glob("extra_alerts_*.json")):
        if time.time() - path.stat().st_mtime > 8 * 86400:
            continue
        for i, lead in enumerate(json.loads(path.read_bytes())):
            try:
                url = hunter.canonical(lead.get("url") or "")
            except ValueError:
                url = None
            match = by_url.get(url)
            ref = f"{path.name}#{i}"
            status = "duplicate" if match or url in seen else "review"
            if url:
                seen.add(url)
            results.append(dict(source=lead.get("site"),original_url=lead.get("url"),url=url,
                title=lead.get("title"),company=lead.get("company"),location=lead.get("location"),
                alert_received=lead.get("alert_received"),posted=None,status=status,provenance=ref,
                official_match=match["provenance"] if match else None,
                action="verify employer, requisition and location" if status=="review" else None))
    save(root/"alerts.json",results)
    return results


def publish(cfg,root,state,report,start):
    output={k:[] for k in ("raw","verified","review","excluded","duplicates","scoring","fallback")}
    current=set()
    for eid in cfg["active"]:
        emp=cfg["directory"][eid]
        task=state["tasks"][eid]
        if task["status"] not in DONE:
            output["fallback"].append(dict(employer=eid, reason=task["status"], error=task.get("error"),
                next_due=task["next_due"], action="check approved career page or subscribed alert", url=emp.get("careers")))
        for page in task["pages"]:
            items=parse(emp,json.loads((root/page["ref"]).read_bytes()))
            for i,j in enumerate(items):
                ref=page["ref"]+"#"+str(i)
                try:
                    row=verify(eid,emp,j,ref,page["checked"])
                except (ValueError,TypeError,KeyError,AttributeError,OverflowError,OSError) as err:
                    row=dict(status="incomplete",reason=str(err),provenance=ref,employer_id=eid)
                if time.time()-page["checked"]>86400 and row["status"]=="verified":
                    row.update(status="review",reason="expired evidence")
                output["raw"].append(row)
                if row["status"]=="closed":
                    output["excluded"].append(row)
                    continue
                if row["status"]!="verified":
                    output["review"].append(row)
                    output["fallback"].append(dict(provenance=ref,reason=row["reason"],action="verify on employer site",
                        url=row.get("url"),next_due=task["next_due"]))
                    continue
                identity=digest([eid,row["namespace"],row["requisition_id"] or row["url"],row["locations"]])
                if identity in current:
                    output["duplicates"].append(dict(row,status="duplicate",reason="same requisition or URL and location"))
                    continue
                current.add(identity)
                if identity not in state["seen"]:
                    report["new"]+=1
                    state["seen"][identity]=row["first_seen"]
                row["first_seen"]=state["seen"][identity]
                output["verified"].append(row)
                if not re.search(cfg["locations"],row["location"],re.I):
                    output["excluded"].append(dict(row,reason="location outside search"))
                elif not re.search(cfg["roles"],row["title"],re.I):
                    output["excluded"].append(dict(row,reason="title outside target; description retained"))
                else:
                    output["scoring"].append(row)
    alerts=reconcile(root,output["verified"])
    report["alert_cards"]=len(alerts)
    report["alerts_pending"]=sum(a["status"]=="review" for a in alerts)
    report["source_detail"]={eid:{k:t.get(k) for k in ("status","offset","total","next_due","last_attempt","last_success","error","retries")} for eid,t in state["tasks"].items() if eid in cfg["active"]}
    report.update({k:len(v) for k,v in output.items()})
    report.update(elapsed_seconds=round(time.time()-start,2),
                  descriptions=sum(bool(r.get("description")) for r in output["raw"]),
                  completed=sum(s in DONE for s in report["outcomes"].values()))
    for k,v in output.items():
        save(root/(k+".json"),v)
    save(root/"coverage.json",report)
    save(root/"history"/(str(time.time_ns())+".json"),report)


if __name__=="__main__":
    if not any(arg.split("=")[0] in ("--config","--budget","--size") for arg in sys.argv[1:]):
        sys.exit(run_pipeline())
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config",type=Path,default=HERE/"hunter_panel.json")
    parser.add_argument("--budget",type=int,default=12)
    parser.add_argument("--size",type=int,default=100)
    options=parser.parse_args()
    if options.size<1 or options.budget<1:
        parser.error("positive limits required")
    print(json.dumps(run(json.loads(options.config.read_bytes()),budget=options.budget,size=options.size)))
