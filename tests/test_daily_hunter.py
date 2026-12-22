import sys
import unittest
import time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
import portal_watch as p
import smart_watch as s
from daily_hunter import merge

class DailyTests(unittest.TestCase):
    def test_sections(self):
        html='<h1>Planning Engineer</h1>Bangalore, India<div class="jobdescription">Intro</div><div class="jobdescription">Requirements: MS Project</div>'
        row=p.extract("Demo","successfactors","https://example.org/jobs/1",html)
        self.assertIn("MS Project",row["description"])
        self.assertIn("Bangalore",row["location"])

    def test_preview(self):
        with self.assertRaisesRegex(ValueError,"Oracle preview"):
            p.extract("Demo","oracle","https://example.org/1",'<meta property="og:title" content="PM"><meta property="og:description" content="intro">')

    def test_closed(self):
        with self.assertRaisesRegex(ValueError,"closed"):
            p.extract("Demo","phenom","https://example.org/1","This job has expired")

    def test_smart_identity(self):
        item=dict(id="100",name="PM")
        data=dict(item,active=True,company=dict(identifier="Demo",name="Demo"),location=dict(country="in",fullLocation="Pune"),
            postingUrl="https://jobs.smartrecruiters.com/Demo/100-manager",
            jobAd=dict(sections=dict(jobDescription=dict(text="Review project milestones."))))
        self.assertEqual(s.read_detail("Demo",item,data,time.time())["location"],"Pune")
        for change in [dict(active=False),dict(postingUrl="https://unknown.example/Demo/100"),dict(name="New")]:
            with self.assertRaises(ValueError):
                s.read_detail("Demo",item,data|change,time.time())

    def test_history(self):
        job=dict(company="Demo",url="https://example.org/1",description="JD",last_checked=time.time(),requisition_id="R1")
        self.assertEqual(len(list(merge([[job,job]],[]))),1)
        self.assertFalse(list(merge([[job]],[dict(employer="Demo",job="r1")])))
        self.assertFalse(list(merge([[job|dict(last_checked=0)]],[])))
