"""India search on documented SmartRecruiters public postings. No candidate endpoints."""
import time
import re
import json
from urllib.parse import urlsplit
import requests
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from hunt_all import save, guard, delay

TENANTS = ["BoschGroup", "AveryDennison", "Ramboll3", "ASSYSTEM", "AECOM2", "TurnerTownsend", "WesternDigital", "VeoliaEnvironnementSA", "SEGULATechnologies"]
BASE = "https://api.smartrecruiters.com/v1/companies/"
TARGET = re.compile(r"project|program(me)? manager|pmo|npi|npd|industriali[sz]ation|planning engineer",re.I)
LEAD = re.compile(r"project manager|program manager|project management|project planning|pmo|npd|npi",re.I)


def read_detail(tenant, item, d, now):
    if not d.get("active") or str(d.get("id")) != str(item["id"]):
        raise ValueError("inactive or different job")
    if d["company"]["identifier"] != tenant or d["location"]["country"].lower() != "in":
        raise ValueError("tenant or location mismatch")
    if d["name"].strip() != item["name"].strip():
        raise ValueError("changed title")
    p = urlsplit(d["postingUrl"])
    if p.scheme!="https" or p.netloc!="jobs.smartrecruiters.com" or not re.fullmatch(
            "/"+re.escape(tenant)+"/"+re.escape(str(d["id"]))+"(?:-.*)?", p.path,re.I):
        raise ValueError("unconfirmed posting URL")
    sections=d["jobAd"]["sections"]
    body=sections["jobDescription"]["text"]
    if not body.strip():
        raise ValueError("empty job description")
    text, flags=guard("\n".join([body]+[sections.get(k,{}).get("text") or "" for k in
                        ("qualifications","additionalInformation")]),"html")
    if not text or not flags["verdict"].startswith("posting_guard: clean"):
        raise ValueError("content review")
    return dict(company=d["company"]["name"],title=d["name"],location=d["location"]["fullLocation"],
                url=d["postingUrl"],posted=d.get("releasedDate","")[:10],requisition_id=d.get("refNumber"),
                source_job_id=d["id"],namespace="SmartRecruiters/"+tenant,source="SmartRecruiters",
                description=text,provenance=BASE+tenant+"/postings/"+str(d["id"]),last_checked=now)


def scan(root, budget=24, get=requests.get, pause=1.5):
    db=root/"smart.json"
    state=json.loads(db.read_bytes()) if db.exists() else {"tasks":{},"rows":{}}
    tasks=state["tasks"]
    now=time.time()
    for name in TENANTS:
        tasks.setdefault(name,dict(offset=0,checked=0,due=0,pending=[],pages=[],status="new"))
    attempts=0
    stopped=state.get("pause_until",0)>now
    while not stopped and attempts<budget:
        ready=[k for k in TENANTS if tasks[k]["due"]<=time.time()]
        if not ready:
            break
        name=min(ready,key=lambda k:tasks[k]["checked"])
        t=tasks[name]
        base=BASE+name+"/postings"
        # Finish listing pages before spending requests on individual details.
        detail=bool(t["pending"]) and t.get("offset",0)>=t.get("total",float("inf"))
        if detail:
            item=t["pending"][0]
            url=base+"/"+str(item["id"])
        else:
            url=base+"?country=in&limit=100&offset="+str(t["offset"])
        attempts+=1
        if attempts>1:
            time.sleep(pause)
        t.update(checked=time.time(),status="partial",error=None)
        try:
            r=get(url,timeout=15,allow_redirects=False)
            if r.status_code in (401,403,429) or r.status_code>=500:
                state["pause_until"]=time.time()+max(3600,delay(r.headers.get("Retry-After")))
                stopped=True
                raise ValueError("stopped HTTP "+str(r.status_code))
            if r.status_code!=200:
                raise ValueError("HTTP "+str(r.status_code))
            data=r.json()
            if detail:
                row=read_detail(name,item,data,time.time())
                state["rows"][name+"/"+str(item["id"])]=row
                t["pending"].pop(0)
            else:
                items=data["content"]
                if int(data["offset"])!=t["offset"] or not isinstance(items,list):
                    raise ValueError("unexpected listing")
                ids=[str(x["id"]) for x in items]
                if ids and (ids in t["pages"] or not all(i.isdigit() for i in ids)):
                    raise ValueError("invalid or repeated page")
                if not ids and t["offset"]<data["totalFound"]:
                    raise ValueError("early empty")
                save(root/"lists"/(name+"-"+str(t["offset"])+".json"),items)
                t["pages"].append(ids)
                t["total"]=data["totalFound"]
                t["offset"]+=len(items)
                known={str(x["id"]) for x in t["pending"]}
                t["pending"].extend(dict(id=x["id"],name=x["name"]) for x in items
                    if TARGET.search(x["name"]) and str(x["id"]) not in known)
                t["pending"].sort(key=lambda x:not LEAD.search(x["name"]))
            if not t["pending"] and t["offset"]>=t["total"]:
                t.update(status="complete",due=time.time()+82800,offset=0,pages=[])
        except (requests.RequestException,KeyError,ValueError,TypeError,AttributeError) as e:
            t["error"]=str(e)[:180]
            if detail and not stopped and not isinstance(e,requests.RequestException):
                state.setdefault("review",[]).append(dict(tenant=name,job=t["pending"].pop(0),reason=t["error"]))
                if not t["pending"] and t["offset"]>=t["total"]:
                    t.update(status="review",due=time.time()+82800,offset=0,pages=[])
            else:
                t["due"]=time.time()+3600
        save(db,state)
    fresh=[x for x in state["rows"].values() if time.time()-x["last_checked"]<86400]
    save(root/"smart_candidates.json",fresh)
    print("SmartRecruiters",attempts,"requests",len(fresh),"fresh details")
    return fresh

if __name__=="__main__":
    from hunt_all import OUT
    scan(OUT,36)
