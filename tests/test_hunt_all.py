import json
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import Mock

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
import hunt_all as h

def job(n):
    return dict(id=str(n),text="Project Manager",hostedUrl=f"https://jobs.lever.co/demo/{n}",
                categories={"location":"Pune","allLocations":["Pune","Mumbai"]},
                descriptionPlain="Responsibilities include managing project risk.")

def response(data,code=200):
    return Mock(status_code=code,headers={"Retry-After":"1200"},json=lambda:data)

class HunterTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.emp=dict(system="lever",name="Demo",board="demo",careers="https://jobs.lever.co/demo")
        self.cfg=dict(directory={"demo":self.emp},active=["demo"],roles="project",locations="pune")

    def read(self,name):
        return json.loads((self.root/(name+".json")).read_bytes())

    def scan(self,*responses,budget=4):
        self.get=Mock(side_effect=responses)
        return h.run(self.cfg,self.root,budget,2,self.get,0)

    def test_resume(self):
        self.assertEqual(self.scan(response([job(1),job(2)]),budget=1)["new"],2)
        self.assertEqual(self.scan(response([job(3)]))["new"],1)
        self.assertIn("skip=2",self.get.call_args.args[0])
        self.assertEqual(self.scan()["requests"],0)
        self.assertEqual(len(self.read("verified")),3)
        self.assertEqual(self.read("verified")[0]["locations"],["Mumbai","Pune"])
        self.assertIsNone(self.read("verified")[0]["posted"])

    def test_repeat(self):
        page=response([job(1),job(2)])
        r=self.scan(page,page)
        self.assertEqual(r["outcomes"]["demo"],"partial")
        self.assertEqual(r["raw"],2)

    def test_throttle(self):
        r=self.scan(response([job(1),job(2)]),response({},429))
        self.assertEqual(r["outcomes"]["demo"],"rate_limited")
        self.assertGreater(self.read("state")["tasks"]["demo"]["next_due"],time.time()+1150)
        self.assertEqual(self.scan()["requests"],0)

    def test_invalid_layout(self):
        self.assertEqual(self.scan(response({}))["outcomes"]["demo"],"parse_error")

    def test_redirect(self):
        self.assertEqual(self.scan(response({},302))["verified"],0)
        self.assertFalse(self.get.call_args.kwargs["allow_redirects"])

    def test_duplicate(self):
        self.assertEqual(self.scan(response([job(1),job(1)]),response([]))["duplicates"],1)

    def test_dates_and_hosts(self):
        for change,expected in [({"createdAt":"2099-01-01"},"review"),({"application_deadline":"2000-01-01"},"closed"),
                                ({"applyUrl":"https://unknown.example/1"},"review"),({"descriptionPlain":""},"incomplete")]:
            self.assertEqual(h.verify("demo",self.emp,job(1)|change,"x",time.time())["status"],expected)

    def test_other_boards(self):
        for system,data in [("ashby",dict(location="Pune",descriptionPlain="Responsibilities include design.",jobUrl="https://jobs.ashbyhq.com/demo/1")),
                            ("greenhouse",dict(location={"name":"Pune"},content="Responsibilities include design.",absolute_url="https://job-boards.greenhouse.io/demo/jobs/1"))]:
            j=dict(id="1",title="Engineer",**data)
            self.assertEqual(h.verify("demo",self.emp|dict(system=system),j,"x",time.time())["status"],"verified")

    def test_empty(self):
        self.assertEqual(self.scan(response([]))["outcomes"]["demo"],"empty_confirmed")
    def test_alert_not_verified_by_receipt(self):
        folder=self.root/"alerts-test"
        folder.mkdir()
        h.save(folder/"extra_alerts_today.json",[dict(url="https://example.org/posting",alert_received="2026-12-22")])
        alerts=h.reconcile(folder/"hunter",[])
        self.assertIsNone(alerts[0]["posted"])
        self.assertEqual(alerts[0]["status"],"review")

    def test_renamed_employer(self):
        changed=self.emp|dict(aliases=["Former Demo"])
        self.assertEqual(h.verify("demo",changed,job(1)|dict(company_name="Former Demo"),"x",time.time())["status"],"verified")
        self.assertEqual(h.verify("demo",changed,job(1)|dict(company_name="Demo West"),"x",time.time())["status"],"review")

    def test_distinct_locations(self):
        second=job(1)|dict(categories={"location":"Delhi"})
        self.assertEqual(self.scan(response([job(1),second]),response([]))["verified"],2)

    def test_same_title_different_requisitions(self):
        self.assertEqual(self.scan(response([job(1)|dict(requisition_id="P1"),job(2)|dict(requisition_id="P2")]),response([]))["verified"],2)
