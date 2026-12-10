#!/usr/bin/env python3
"""Fix all with AI (пакетный QA FIX, 2026-12-09): POST /api/qa_fix action=batch_start / batch_stop / batch_dismiss,
qa_fix.batch в /api/data. AI подставной (QA_CLAUDE_BIN), каждый тест — на временной копии проекта.

  python3 -m unittest discover -s review/tests -p 'test_qa_fix_batch.py' -v
"""
import json, sys, time, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_qa_fix_server as QF  # noqa: E402

KEY, KEY_BA, KEY3 = QF.KEY, QF.KEY_BA, 'FEAT-MGR-003'   # индексы 1, 0, 2


class BatchCase(QF.QaFixCase):
    def decide(self, i, status, comment=''):
        d = self.get('/api/data')
        return self.post('/api/decision', {'index': i, 'status': status, 'comment': comment, 'key': d['draft']['cases'][i]['case_key'], 'fingerprint': d['fingerprints'][str(i)]})

    def batch(self): return self.get('/api/data')['qa_fix']['batch']

    def start_batch(self, ok=True, keys=None):
        body = {'action': 'batch_start'}
        if keys is not None: body['keys'] = keys
        return self.post('/api/qa_fix', body, ok=ok)

    def wait_batch(self, timeout=60):
        end = time.time() + timeout
        while time.time() < end:
            b = self.batch()
            if b and b['state'] != 'running': return b
            time.sleep(0.2)
        raise AssertionError('Fix all with AI did not finish')

    def gen_seq(self, *cases):
        self.fake('qgen', json.dumps([{'outcome': 'changes', 'rationale': 'Уточнено по комментарию QA.', 'applied': [{'request': 'Уточнить', 'change': 'Уточнено'}],
                                       'unapplied': [], 'closed_questions': [], 'conflicts': [], 'case': c} for c in cases], ensure_ascii=False))


class TestBatchPreconditions(BatchCase):
    def test_needs_all_reviewed_comments_and_current_list(self):
        s, j = self.start_batch(ok=False); self.assertEqual(s, 409); self.assertIn('No test cases in Needs Fix', j['error'])
        self.decide(1, 'needs_fix', 'Уточни шаг 2')
        s, j = self.start_batch(ok=False); self.assertEqual((s, j['pending']), (409, 2)); self.assertIn('Review all test cases first', j['error'])
        self.decide(0, 'approved'); self.decide(2, 'needs_fix', '')
        s, j = self.start_batch(ok=False); self.assertEqual(s, 400); self.assertEqual(j['missing_comment'], [KEY3])
        self.decide(2, 'approved')
        s, j = self.start_batch(ok=False, keys=[KEY, KEY3]); self.assertEqual(s, 409); self.assertTrue(j['stale'])
        self.assertEqual(self.calls(), [])   # AI не вызывался
        self.assertIsNone(self.batch())


class TestBatchRun(BatchCase):
    def test_fixes_every_needs_fix_case_in_order_and_returns_them_to_pending(self):
        self.decide(0, 'approved'); self.decide(1, 'needs_fix', 'Уточни шаг 2'); self.decide(2, 'needs_fix', 'Уточни историю')
        self.gen_seq(self.fixed(KEY), self.fixed(KEY3, expected='История открыта, записи отсортированы'))
        _, j = self.start_batch(keys=[KEY, KEY3]); self.assertEqual((j['batch']['state'], j['batch']['keys']), ('running', [KEY, KEY3]))
        b = self.wait_batch()
        self.assertEqual(b['state'], 'done')
        self.assertEqual({k: v['status'] for k, v in b['results'].items()}, {KEY: 'completed', KEY3: 'completed'})
        st = self.state()
        self.assertEqual((st[KEY]['status'], st[KEY3]['status'], st[KEY_BA]['status']), ('pending', 'pending', 'approved'))
        self.assertEqual(st[KEY3]['comment'], 'Уточни историю')
        self.assertEqual(self.draft()[KEY3]['steps'][1]['expected_result'], 'История открыта, записи отсортированы')
        runs = self.get('/api/qa_fix')['runs']; self.assertEqual(sorted(r['key'] for r in runs), [KEY, KEY3])
        self.assertTrue(all(r['request_id'].startswith(b['batch_id'] + ':') for r in runs))
        # Gate держит экспорт до Approve; итог пакета скрывается по dismiss
        self.assertTrue(self.gate()['blocked'])
        self.post('/api/qa_fix', {'action': 'batch_dismiss'}); self.assertIsNone(self.batch())

    def test_failed_case_does_not_stop_the_rest(self):
        self.decide(0, 'approved'); self.decide(1, 'needs_fix', 'Уточни шаг 2'); self.decide(2, 'needs_fix', 'Уточни историю')
        bad = self.fixed(KEY); bad['key'] = KEY_BA   # первый ответ — чужой key → отклонён
        self.gen_seq(bad, self.fixed(KEY3, expected='История открыта'))
        self.start_batch(); b = self.wait_batch()
        self.assertEqual(b['results'][KEY]['status'], 'failed'); self.assertTrue(b['results'][KEY]['error'])
        self.assertEqual(b['results'][KEY3]['status'], 'completed')
        st = self.state(); self.assertEqual((st[KEY]['status'], st[KEY3]['status']), ('needs_fix', 'pending'))

    def test_running_batch_blocks_other_operations_and_stops_after_current(self):
        self.decide(0, 'approved'); self.decide(1, 'needs_fix', 'Уточни шаг 2'); self.decide(2, 'needs_fix', 'Уточни историю')
        self.gen_seq(self.fixed(KEY), self.fixed(KEY3)); self.hold('qgen')
        self.start_batch(); self.held('qgen')
        b = self.batch(); self.assertEqual((b['state'], b['current']), ('running', KEY))
        self.assertEqual(self.start_batch(ok=False)[0], 409)
        self.assertEqual(self.post('/api/qa_fix', {'action': 'start', 'index': 2, 'comment': 'x', **self.seen(2)}, ok=False)[0], 409)
        self.assertEqual(self.post('/api/job_select', {'job': 'legacy'}, ok=False)[0], 409)
        self.assertIn('Fix all with AI is running', self.gate()['reasons'])
        self.post('/api/qa_fix', {'action': 'batch_stop', 'batch_id': b['batch_id']}); self.assertTrue(self.batch()['stop'])
        self.release('qgen'); b = self.wait_batch()
        self.assertEqual(b['state'], 'stopped'); self.assertEqual(list(b['results']), [KEY])
        self.assertEqual(self.state()[KEY3]['status'], 'needs_fix')   # второй кейс не тронут
        self.assertEqual(len(self.calls('qgen')), 1)


if __name__ == '__main__':
    unittest.main()
