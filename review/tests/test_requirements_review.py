"""scripts/requirements_review.py: слияние прогонов Requirements Review без потерь и дублей ID."""
import json, subprocess, sys, unittest
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT / 'scripts'))
import requirements_review as rr  # noqa: E402


def q(text, **kw):
    x = {'type': 'ambiguity', 'question': text, 'severity': 'minor', 'sources': []}
    x.update(kw)
    return x


class TestRequirementsReviewMerge(unittest.TestCase):
    def test_different_questions_without_anchors_do_not_collide(self):
        run = {'items': [q('Q1'), q('Q2')]}
        first = rr.merge({'items': []}, run)
        self.assertEqual([x['id'] for x in first['items']], ['REQ-001', 'REQ-002'])
        second = rr.merge(first, run)  # повторный прогон: те же ID, ничего не пропало
        self.assertEqual(sorted(x['id'] for x in second['items']), ['REQ-001', 'REQ-002'])
        self.assertEqual(sorted(x['question'] for x in second['items']), ['Q1', 'Q2'])

    def test_same_anchors_in_one_run_stay_separate(self):
        a = dict(affected_requirements=['AC-1'])
        out = rr.merge({'items': []}, {'items': [q('Q1', **a), q('Q2', **a)]})
        self.assertEqual(len({x['id'] for x in out['items']}), 2)
        self.assertEqual(len({x['fingerprint'] for x in out['items']}), 2)
        again = rr.merge(out, {'items': [q('Q1', **a), q('Q2', **a)]})
        self.assertEqual(sorted(x['id'] for x in again['items']), ['REQ-001', 'REQ-002'])

    def test_human_fields_kept_and_rephrased_anchor_matches(self):
        a = dict(affected_requirements=['AC-7'], sources=[{'source_id': 'wiki-1', 'type': 'wiki'}])
        base = rr.merge({'items': []}, {'items': [q('Как?', **a)]})
        base['items'][0].update(status='resolved', decision='Так', severity='blocking')
        nxt = rr.merge(base, {'items': [q('Как именно?', **a)]})
        x = nxt['items'][0]
        self.assertEqual((len(nxt['items']), x['id'], x['status'], x['decision'], x['severity'], x['question']),
                         (1, 'REQ-001', 'resolved', 'Так', 'blocking', 'Как именно?'))

    def test_agent_id_collision_gets_new_id_and_old_issue_kept(self):
        base = rr.merge({'items': []}, {'items': [q('Старый')]})
        out = rr.merge(base, {'items': [q('Новый', id='REQ-001')]})
        self.assertEqual(sorted(x['id'] for x in out['items']), ['REQ-001', 'REQ-002'])
        self.assertEqual({x['id']: x['question'] for x in out['items']}['REQ-001'], 'Старый')

    def test_invalid_job_rejected(self):
        r = subprocess.run([sys.executable, str(PROJECT / 'scripts/requirements_review.py'), '--input',
                            str(PROJECT / 'examples/discrepancies.example.json'), '--job', '../../x', '--check'],
                           capture_output=True, text=True)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn('invalid --job', r.stderr)

    def test_example_is_valid_input(self):
        doc = json.loads((PROJECT / 'examples/discrepancies.example.json').read_text(encoding='utf-8'))
        self.assertEqual(len(rr.merge({'items': []}, doc)['items']), 1)


if __name__ == '__main__':
    unittest.main()
