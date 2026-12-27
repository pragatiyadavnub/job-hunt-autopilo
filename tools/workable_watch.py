"""Public Workable account feeds. Keep incomplete records for review."""
import json,re,time,requests
from hunt_all import save,guard
BOARDS={'origin-10x':'Origin','maxwellenergy':'Maxwell Energy System Pvt Ltd'}

def parse(board,data,now):
    if data['name']!=BOARDS[board]:
        raise ValueError('Employer mismatch')
    for j in data['jobs']:
        title=j['title']
        if j.get('country')!='India' or re.search('internal job',title,re.I) or not re.search('project|program|sourcing|supply chain|buyer|procurement|NPI|NPD|supplier development',title,re.I):
            continue
        code=j['shortcode']
        if not re.fullmatch('[A-Za-z0-9]+',code) or j['url'].rstrip('/')!='https://apply.workable.com/j/'+code:
            raise ValueError('Posting URL mismatch')
        body,flags=guard(j.get('description') or '', 'html')
        yield dict(company=data['name'],source='workable',title=title,location=(j.get('city') or '')+', India',url=j['url'],source_job_id=code,requisition_id=code,posted=(j.get('published_on') or '')[:10],description=body if flags['verdict'].startswith('posting_guard: clean') and len(body)>400 else '',last_checked=now,provenance='https://www.workable.com/api/accounts/'+board)

def scan(root):
    path=root/'workable.json'
    state=json.loads(path.read_bytes()) if path.exists() else {}
    for board in BOARDS:
        if state.get(board,{}).get('due',0)>time.time(): continue
        try:
            r=requests.get('https://www.workable.com/api/accounts/'+board+'?details=true',timeout=18)
            r.raise_for_status()
            data=r.json()
            state[board]=dict(rows=list(parse(board,data,time.time())),total=len(data['jobs']),due=time.time()+21600)
        except (requests.RequestException,KeyError,TypeError,ValueError) as e:
            state[board]=dict(error=str(e)[:140],rows=[],due=time.time()+21600)
            save(path,state)
            if getattr(getattr(e,"response",None),"status_code",None) in (403,429): break
        save(path,state)
        time.sleep(2)
    print('Workable',[(b,v.get('total'),len(v['rows']),v.get('error')) for b,v in state.items()])
    return [x for b in BOARDS for x in state.get(b,{}).get('rows',[]) if x['description']]
