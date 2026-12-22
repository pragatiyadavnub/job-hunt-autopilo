"""Replay the same saved feeds through both readers without internet access."""
import datetime
import json
import sys
import time
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parent))
import hunt_all as h

def benchmark(panel, config):
    result={}
    for eid,emp in config["directory"].items():
        path=panel/(emp["board"]+".json")
        if not path.exists():
            continue
        payload=json.loads(path.read_bytes())
        old=getattr(h.ats_watch,"parse_"+emp["system"])(emp,payload,datetime.date.today())
        new=[h.verify(eid,emp,j,path.name,time.time()) for j in h.parse(emp,payload)]
        result[eid]=dict(old_rows=len(old),new_rows=len(new),
            old_descriptions=sum(bool(r["description"] and "unavailable" not in r["description"]) for r in old),
            new_descriptions=sum(bool(r["description"]) for r in new),
            verified=sum(r["status"]=="verified" for r in new),
            urls_preserved={r["url"] for r in old}=={r["original_url"] for r in new})
    return result

if __name__=="__main__":
    result=benchmark(h.OUT/"panel",json.loads((h.HERE/"hunter_panel.json").read_bytes()))
    h.save(h.OUT/"benchmark.json",result)
    print(result)
