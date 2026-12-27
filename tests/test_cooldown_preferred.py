import datetime as dt
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import discover
import hunter_fallback
import screen_jobs


class RegressionTests(unittest.TestCase):
    def test_preferred_minimum_requires_review(self):
        job = dict(title='Planning Engineer', location='United Arab Emirates',
                   description='4+ years of working experience is preferred.')
        self.assertEqual(screen_jobs.level(job)[0], 'check')
        job['description'] = '4+ years of experience required.'
        self.assertEqual(screen_jobs.level(job)[0], 'junior')

    def test_board_cooldown_keeps_task_pending(self):
        today = dt.date(2026, 12, 27)
        task = dict(company='Example', board='indeed', status='pending', attempts=0,
                    next_due=str(today), last_gap_seen=str(today))
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'queue.json'
            path.write_text(json.dumps({'tasks': {'a': task}}), encoding='utf8')
            scrape = Mock()
            with patch.object(discover, 'cooldown_gate', return_value=([], ['cooldown'])), \
                 patch.object(discover, 'record_cooldown') as record:
                result = hunter_fallback.collect(path, today, scrape=scrape, pause=Mock())
            self.assertEqual(result['tasks_attempted'], 0)
            self.assertEqual(json.loads(path.read_text(encoding='utf8'))['tasks']['a'], task)
            scrape.assert_not_called()
            record.assert_not_called()
