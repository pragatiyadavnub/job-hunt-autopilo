import argparse
import tempfile
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock
import json
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
import smart_watch

class ListingBreadthTests(unittest.TestCase):
    def test_listing_pages_precede_details(self):
        def response(data):
            return Mock(status_code=200,json=lambda:data,headers={})
        def get(url,**kwargs):
            if "offset=0" in url:
                return response(dict(offset=0,totalFound=2,content=[dict(id="1",name="Project Manager")]))
            if "offset=1" in url:
                return response(dict(offset=1,totalFound=2,content=[dict(id="2",name="Program Manager")]))
            raise AssertionError("Unexpected detail request")
        with tempfile.TemporaryDirectory() as tmp:
            from unittest.mock import patch
            with patch.object(smart_watch,"TENANTS",["Demo"]):
                smart_watch.scan(Path(tmp),budget=2,get=get,pause=0)
            state=json.loads((Path(tmp)/"smart.json").read_bytes())
            task=state["tasks"]["Demo"]
            self.assertEqual(task["offset"],2)
            self.assertEqual(len(task["pending"]),2)
