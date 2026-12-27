"""Read public, employer-specific job pages and retain unresolved ones for web review."""
import datetime as dt
import json
import time
import re
from urllib.parse import urlsplit
from bs4 import BeautifulSoup
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from hunt_all import HERE, OUT, save, digest, guard
from hunter import read_page, canonical

def objects(soup):
    for script in soup.select('script[type="application/ld+json"]'):
        try:
            data=json.loads(script.get_text())
        except ValueError:
            continue
        queue=data if isinstance(data,list) else [data]
        for obj in queue:
            if not isinstance(obj,dict):
                continue
            if isinstance(obj.get("@graph"),list):
                queue.extend(obj["@graph"])
            if obj.get("@type")=="JobPosting":
                yield obj

def extract(company,system,url,markup):
    soup=BeautifulSoup(markup,"html.parser")
    visible=soup.get_text(" ",strip=True)
    if re.search(r"this (job|position) (is no longer available|has been filled|has expired)|no longer accepting applications|job you are looking for has expired",visible,re.I):
        raise ValueError("closed")
    jobs=list(objects(soup))
    if len(jobs)>1:
        raise ValueError("ambiguous job data")
    obj=jobs[0] if jobs else {}
    title=obj.get("title")
    body=obj.get("description")
    if not body:
        sections=soup.select('[itemprop="description"],.jobdescription,.job-description,[data-automation-id="jobPostingDescription"],[data-ph-id="jobdescription-text"],.job-details__description')
        heading=soup.select_one('[itemprop="title"],h1')
        if sections and heading:
            title=heading.get_text(" ",strip=True)
            body=" ".join(str(section) for section in sections if not any(
                parent in sections for parent in section.parents))
    if system=="oracle" and not body:
        meta=soup.select_one('meta[property="og:title"]')
        preview=soup.select_one('meta[property="og:description"]')
        if meta and preview:
            raise ValueError("Oracle preview only, verify full JD: "+meta.get("content","")[:85])
    if not title or not body:
        raise ValueError("requires rendered employer description")
    text,flags=guard(body,"html")
    if not flags["verdict"].startswith("posting_guard: clean") or not re.search("experience|responsibilities|qualifications|requirements|your background|your role|project objectives",text,re.I):
        raise ValueError("review incomplete or flagged content")
    if obj.get("url") and urlsplit(obj["url"]).hostname not in (None,urlsplit(url).hostname):
        raise ValueError("different canonical host")
    locations=obj.get("jobLocation") or []
    if isinstance(locations,dict):
        locations=[locations]
    places=[]
    for loc in locations:
        address=loc.get("address") or {}
        if isinstance(address,dict):
            places.append(", ".join(str(address[k]) for k in ("addressLocality","addressRegion","addressCountry") if address.get(k)))
    if not any(places):
        element=soup.select_one('[itemprop="jobLocation"],.jobGeoLocation')
        if element:
            places=[element.get_text(" ",strip=True)]
    if not any(places) and system=="successfactors":
        city=re.search(r"\b(Bangalore|Bengaluru|Pune|Mumbai|Chennai|Hyderabad|Noida|Gurugram)\b",visible,re.I)
        if city and re.search(r"\b(India|IN)\b",visible):
            places=[city.group(0)+", India"]
    if not any(places):
        raise ValueError("confirm location")
    closing=(obj.get("validThrough") or "")[:10]
    posted=(obj.get("datePosted") or "")[:10]
    if not posted and system=="successfactors":
        date=re.search(r"(?:Date|Posting Date):?\s+([A-Za-z]{3,9} \d{1,2}, \d{4}|\d{1,2} [A-Za-z]{3,9} \d{4})",visible)
        if date:
            for fmt in ("%b %d, %Y","%B %d, %Y","%d %b %Y","%d %B %Y"):
                try:
                    posted=dt.datetime.strptime(date[1],fmt).date().isoformat()
                    break
                except ValueError:
                    continue
    if closing and dt.date.fromisoformat(closing)<dt.date.today():
        raise ValueError("closed")
    if posted and dt.date.fromisoformat(posted)>dt.date.today():
        raise ValueError("future date")
    identifier=obj.get("identifier") or {}
    return dict(company=company,source=system,url=url,title=title,location="; ".join(places),
                description=text,posted=posted or None,closing=closing or None,
                requisition_id=identifier.get("value") if isinstance(identifier,dict) else identifier,
                provenance=url,method="JSON-LD" if obj.get("description") else "semantic HTML",
                last_checked=time.time())

def scan(root=OUT,reader=read_page):
    panel=json.loads((HERE/"portal_panel.json").read_bytes())
    extra=root/"portal_leads.json"
    if extra.exists():
        for name,links in json.loads(extra.read_bytes()).items():
            if name not in panel:
                continue
            host=urlsplit(panel[name][1]).netloc
            for link in links:
                p=urlsplit(link)
                if p.scheme=="https" and p.netloc==host and link not in panel[name]:
                    panel[name].append(link)
    rows=[]
    review=[]
    stopped=set()
    cache=root/"portal_cache.json"
    state=json.loads(cache.read_bytes()) if cache.exists() else {}
    for company,(system,*urls) in panel.items():
        for url in urls:
            host=urlsplit(url).hostname
            key=digest(canonical(url))
            if state.get(key,{}).get("until",0)>time.time():
                rec=state[key]
            elif host in stopped:
                review.append(dict(company=company,url=url,reason="host paused"))
                continue
            else:
                try:
                    page=reader(url)
                    rec=dict(row=extract(company,system,url,page),until=time.time()+21600)
                except Exception as exc:
                    if not isinstance(exc,(ValueError,KeyError,TypeError,AttributeError)):
                        stopped.add(host)
                    rec=dict(error=str(exc)[:140],until=time.time()+(7200 if "timeout" in str(exc).lower() else 82800))
                state[key]=rec
                save(cache,state)
                time.sleep(1)
            if "row" in rec:
                rows.append(rec["row"])
            else:
                review.append(dict(company=company,url=url,reason=rec["error"]))
    save(root/"portal_review.json",review)
    save(root/"portal_candidates.json",rows)
    print("Portal pages",len(rows),"read,",len(review),"for review")
    return rows

if __name__=="__main__":
    scan()
