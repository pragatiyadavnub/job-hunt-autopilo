import json, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"tools"))
from lead_review import consolidate
from workable_watch import parse
from screen_jobs import rate
from triage_daily import triage

class Improvements(unittest.TestCase):
    def test_range(self):
        for yrs in ("5-7 years","6–8 years","5 to 9 years"):
            row=dict(description=yrs,title="Engineering Project Manager",location="India",company="x",url="https://example.com/a")
            self.assertNotIn("junior years",rate(row)[1])
            self.assertFalse(triage([row],[])[0]["notes"])

    def test_senior_range(self):
        self.assertIn("senior range - verify minimum",rate(dict(description="10-15 years"))[1])

    def test_tenant(self):
        with self.assertRaises(ValueError):
            list(parse("origin-10x",dict(name="Other",jobs=[]),0))

    def test_queue(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            x=dict(url="https://example.com/a")
            (root/"alerts.json").write_text(json.dumps([x,x,dict(url="https://example.com/b",status="closed")]))
            self.assertEqual(len(consolidate(root,[],[])),1)
            self.assertFalse(consolidate(root,[],[x]))
