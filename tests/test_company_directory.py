import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from company_directory import parse_directory, research_queue


class CompanyDirectoryTests(unittest.TestCase):
    def test_only_directory_and_https(self):
        guide = """## How to find leads
| [Board](https://example.org) | Alert |
## Company directory
### Gujarat targets
| Employer | Reference city | Sector |
|---|---|---|
| [Demo](https://example.org/careers) | Surat | Industrials |
| [Unsafe](http://example.org) | Surat | Industrials |
## Verify and apply
| [Other](https://example.org) | Ignore |
"""
        rows = parse_directory(guide)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["reference_city"], "Surat")
        self.assertEqual(rows[0]["category"], "Gujarat targets")

    def test_dedup_and_existing_sources(self):
        rows = [dict(name=n, category=c) for n, c in [
            ("Demo Ltd", "Gujarat targets"), ("Demo Ltd", "Gujarat targets"),
            ("Other", "Other India targets"), ("Portal", "Gujarat targets")]]
        result = research_queue(rows, ["Demo Ltd"], ["Portal"])
        self.assertEqual([r["name"] for r in result], ["Other", "Demo Ltd", "Portal"])
        self.assertEqual(result[1]["status"], "feed configured")
        self.assertEqual(result[2]["status"], "portal configured")

    def test_regions_have_equal_priority(self):
        rows = [dict(name="Zeta", category="Gujarat targets"),
                dict(name="Alpha", category="Other India targets")]
        self.assertEqual([r["name"] for r in research_queue(rows)], ["Alpha", "Zeta"])
