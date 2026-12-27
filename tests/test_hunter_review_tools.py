import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import hunter_health
import score_review
import import_firecrawl_review
import triage_daily


class ReviewToolsTests(unittest.TestCase):
    def test_triage_keeps_excluded_and_flags_specialists(self):
        rows = [dict(title="Project Manager", location="Chennai", description="Manufacturing"),
                dict(title="Project Manager", location="Pune", description="Electronics projects"),
                dict(title="Civil Project Manager", location="Pune", description="Construction")]
        result = triage_daily.triage(rows, ["Chennai"])
        self.assertEqual(len(result), 3)
        self.assertEqual(result[0]["priority"], "review_first")
        self.assertEqual(result[1]["priority"], "needs_check")
        self.assertEqual(result[2]["priority"], "location_review")

    def test_score_caps_unconfirmed_requirements(self):
        row = dict(url="https://example.org/job/1", checked="2026-12-23", evidence="Reviewed",
                   parts=dict(score_review.LIMITS), unconfirmed_required=["Required tool"])
        self.assertEqual(score_review.score(row), 45)
        row["unconfirmed_required"] = []
        self.assertEqual(score_review.score(row), 100)
        row["parts"]["role"] = 31
        with self.assertRaises(ValueError):
            score_review.score(row)

    def test_firecrawl_is_review_only_and_deduplicated(self):
        row = dict(status="open", url="https://example.org/job/1", title="PM")
        q = import_firecrawl_review.merge_results({}, {"results": [row, row, row | {"status": "closed"}]})
        self.assertEqual(len(q), 1)
        self.assertIn("review_reason", next(iter(q.values())))

    def test_health_missing_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = hunter_health.summarize(Path(tmp), now=100)
        self.assertEqual(result["candidate_records"], 0)
        self.assertIsNone(result["daily_age_seconds"])

if __name__ == "__main__":
    unittest.main()
