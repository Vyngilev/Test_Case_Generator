"""Этап 3 генерации порциями: аренда данных фичи в Dashboard, блок generation в /api/data, готовность экспорта
(docs/BATCH_GENERATION_SPEC.md §5, §10.1–10.2, приёмка P-16…P-19).

Временная копия проекта, настоящий драйвер scripts/batch_gen.py с подставным Claude CLI (batch_mock_claude.py), подставной
Claude для BA Update и FakeQase. Реальный Qase и платные вызовы модели не используются. Проверяется механика, не качество генерации.
"""
import json, os, shutil, signal, subprocess, sys, time, unittest
from pathlib import Path

import test_server as TS
from test_batch_gen import Project, ok, JOB, MOCK, PROJECT

FILES = ('output/draft/cases.json', 'work/cases_compact.json', 'output/review_state.json')


class GenServerCase(TS.ServerCase):
    """Сервер на фиче T1, набор которой собран драйвером (8 пунктов, порции по 4, 2 сьюта)."""
    scenario = {'suites': 2}

    def setUp(self):
        self.p = Project(n_ac=8, batch_size=4, scenario=self.scenario, ttl=2)
        self.tmp = self.p.tmp
        shutil.copytree(PROJECT / 'review', self.tmp / 'review', ignore=shutil.ignore_patterns('__pycache__', '_backup_*', '*.bak*', 'tests'))
        ok(self, self.p.plan())
        ok(self, self.p.approve())
        ok(self, self.p.bg('run'))
        self.start()

    def extra_env(self):
        return {'QA_JOB': JOB, 'QA_CLAUDE_BIN': str(MOCK), 'QA_MOCK_SCENARIO': str(self.p.scenario), 'QA_MOCK_STATE': str(self.p.state)}

    def job_file(self, rel):
        return self.tmp / 'jobs' / JOB / rel

    def snapshot(self):
        return {f: self.job_file(f).read_bytes() if self.job_file(f).exists() else None for f in FILES}

    def gen(self):
        return self.get('/api/data')['generation']

    def wait_lease(self, pred, timeout=30):
        end = time.time() + timeout
        while time.time() < end:
            lease = self.p.read('work/generation/lease.json')
            if lease and pred(lease):
                return lease
            time.sleep(0.1)
        raise AssertionError('аренда не появилась')

    def save_title(self, i, title, ok_=True):
        c = self.get('/api/data')['draft']['cases'][i]
        c['title'] = title
        return self.post('/api/save', {'index': i, 'case': c}, ok=ok_)


class TestGenerationData(GenServerCase):
    def test_ready_set_dashboard_edit_and_outside_edit(self):
        d = self.get('/api/data')
        g = d['generation']
        self.assertEqual((g['state'], g['approval']['valid'], g['approval']['via'], g['compact']['state'], g['unavailable']),
                         ('ready', True, 'chat', 'driver', []))
        self.assertEqual(g['items'], {'total': 8, 'done': 8, 'pending': 0, 'blocked': 0})
        self.assertIsNone(g['lease'])
        self.assertEqual(len(d['draft']['cases']), 8)
        row = next(j for j in d['jobs'] if j['id'] == JOB)  # P-21: карточка фичи различает рабочую папку, suite_path и генерацию
        self.assertEqual((row['title_source'], row['suite_path'], row['generation']['state'], row['generation']['done'], row['generation']['total']),
                         ('suite_path', ['12345 | Тестовая фича'], 'ready', 8, 8))
        self.assertIsNone(row['qase'])  # до импорта папки в Qase нет — Dashboard показывает планируемую
        self.assertFalse([x for x in d['export_readiness']['problems'] if 'generat' in x.lower()])
        # Правка через Dashboard: отмечена в журнале той же транзакцией, набор остаётся пригодным к экспорту
        self.save_title(0, 'Тестовая фича: правка QA в Dashboard')
        edits = self.p.read('work/generation/compact_edits.json')['edits']
        self.assertEqual(len(edits), 1)
        self.assertEqual(edits[0]['via'], 'save')
        g = self.gen()
        self.assertEqual((g['compact']['state'], g['unavailable']), ('dashboard', []))
        self.assertFalse(self.p.read('work/generation/lease.json'))  # аренда запроса снята
        # Изменение cases_compact.json вне драйвера и Dashboard: экспорт недоступен с причиной
        cp = self.p.read('work/cases_compact.json')
        cp['cases'][1]['title'] = 'Тестовая фича: правка вручную в файле'
        self.p.write('work/cases_compact.json', cp)
        g = self.gen()
        self.assertEqual(g['compact']['state'], 'outside')
        self.assertTrue(any('changed outside' in x for x in g['unavailable']))
        rd = self.get('/api/data')['export_readiness']
        self.assertTrue(any('changed outside' in x for x in rd['problems']))
        s, j = self.post('/api/export_qase', {}, ok=False)
        self.assertNotEqual(s, 200)
        self.assertIn('changed outside', json.dumps(j))

    def test_stale_approval_blocks_export(self):
        req = self.job_file('work/req_numbered.md')
        req.write_text(req.read_text(encoding='utf-8') + 'L999: новая строка требования\n', encoding='utf-8')
        g = self.gen()
        self.assertFalse(g['approval']['valid'])
        self.assertTrue(any('approval of the generation plan' in x for x in g['unavailable']))
        s, j = self.post('/api/translate', {}, ok=False)
        self.assertEqual(s, 409)
        self.assertIn('test case generation', j['error'])


class TestDriverLease(GenServerCase):
    """P-16, P-17: пока драйвер держит аренду (включая вызов модели), Dashboard ничего не пишет; после — работает."""
    scenario = {'suites': 2, 'rename_on_feedback': 'AC-01', 'sleep': {'B-0003': 5}}

    def test_p16_p17_dashboard_refused_during_run(self):
        ok(self, self.p.plan('--feedback', 'уточнить AC-01'))
        g = self.gen()
        self.assertEqual(g['state'], 'plan_ready')
        self.assertTrue(any('being generated' in x for x in g['unavailable']))  # набор от прежнего плана не экспортируется
        ok(self, self.p.approve())
        proc = self.p.popen('run')
        try:
            self.wait_lease(lambda l: 'B-0003' in (l.get('operation') or '') and l.get('child_pid'))
            snap = self.snapshot()
            s, j = self.save_title(2, 'Тестовая фича: правка во время генерации', ok_=False)
            self.assertEqual((s, j.get('lease_busy')), (409, True))
            self.assertIn('batch test case generation', j['error'])
            self.assertIn('Nothing was changed', j['error'])
            for path, body in (('/api/decision', {'index': 0, 'status': 'approved', 'comment': ''}),
                               ('/api/comment', {'index': 0, 'comment': 'x'}),
                               ('/api/requirements_apply', {'id': 'REQ-001'}),
                               ('/api/qa_fix', {'index': 0, 'comment': 'исправь'}),
                               ('/api/export_qase', {}), ('/api/translate', {})):
                s, j = self.post(path, body, ok=False)
                self.assertEqual((path, s, j.get('lease_busy')), (path, 409, True), j)
            s, j = self.post('/api/job_delete', {'id': JOB}, ok=False)
            self.assertEqual(s, 409)
            self.assertTrue(self.job_file('work').exists())
            g = self.gen()
            self.assertEqual(g['lease']['kind'], 'batch_driver')
            row = next(j for j in self.get('/api/data')['jobs'] if j['id'] == JOB)  # P-20: прогресс виден и на карточке фичи
            self.assertEqual((row['generation']['lease'], row['generation']['state']), ('batch_driver', 'generating'))
            self.assertEqual(len(self.get('/api/data')['draft']['cases']), 8)  # кейсы нового набора не попадают в Dashboard до сборки
            self.assertTrue(any('Batch generation is running' in x for x in g['unavailable']))
            self.assertEqual(self.snapshot(), snap)
        finally:
            _, err = proc.communicate(timeout=120)
        self.assertEqual(proc.returncode, 0, err)
        self.assertEqual(self.gen()['state'], 'ready')
        self.save_title(2, 'Тестовая фича: правка после генерации')  # аренда свободна — сохранение проходит


class TestDeadLeases(GenServerCase):
    """P-18: аренда убитого процесса сама не снимается; сервер забирает только СВОЮ (dashboard) аренду от мёртвого процесса."""

    def dead_lease(self, kind):
        code = ("import sys,time;sys.path.insert(0,'scripts');import gen_lease;"
                f"gen_lease.acquire('jobs/{JOB}/work/generation','{kind}','generate_batch B-0009',ttl_s=2,heartbeat_s=0.3);time.sleep(60)")
        proc = subprocess.Popen([sys.executable, '-c', code], cwd=self.tmp)
        self.wait_lease(lambda l: (l.get('owner') or {}).get('pid') == proc.pid)
        proc.send_signal(signal.SIGKILL)
        proc.wait()
        return proc.pid

    def test_p18_dead_driver_lease_needs_explicit_recover(self):
        self.dead_lease('batch_driver')
        s, j = self.save_title(0, 'Тестовая фича: правка', ok_=False)
        self.assertEqual(s, 409)
        self.assertFalse(self.gen()['lease']['owner_alive'])
        time.sleep(3)  # ttl истёк — аренда всё равно не снимается сама
        s, j = self.save_title(0, 'Тестовая фича: правка', ok_=False)
        self.assertEqual(s, 409)
        self.assertIn('batch_gen.py status', j['error'])
        ok(self, self.p.bg('lease', 'recover'))
        self.save_title(0, 'Тестовая фича: правка после recover')
        ev = [json.loads(x) for x in self.job_file('work/generation/events.jsonl').read_text(encoding='utf-8').splitlines()]
        self.assertTrue(any(e.get('kind') == 'lease_recovered' or e.get('event') == 'lease_recovered' for e in ev), ev[-3:])

    def test_own_dashboard_lease_of_dead_server_is_taken_over(self):
        self.dead_lease('dashboard')
        self.save_title(0, 'Тестовая фича: правка после падения прежнего сервера')
        self.assertFalse(self.p.read('work/generation/lease.json'))


class TestCliDuringBaUpdate(TS.TestBaUpdate):
    """P-17 (обратное направление): пока идёт BA Update, драйвер и пишущие CLI-скрипты получают отказ; BA Update завершается."""

    def test_p17_driver_and_cli_refused_during_ba_update(self):
        (self.tmp / 'fake_sleep').write_text('3')
        self.gen_update()
        self.apply()
        time.sleep(0.5)
        lease = self.read('work/generation/lease.json')
        self.assertEqual((lease['owner']['kind'], lease['operation']), ('dashboard', 'requirements_apply'))
        man = self.tmp / 'work/generation/manifest.json'
        man.write_text(json.dumps({'run_id': 'G-T', 'state': 'approved', 'items': {}, 'batches': []}), encoding='utf-8')
        try:
            run = lambda *a: subprocess.run([sys.executable, *a], cwd=self.tmp, capture_output=True, text=True, timeout=60)
            r = run('scripts/batch_gen.py', 'run')
            self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
            self.assertIn('ЗАНЯТО', r.stderr)
            r = run('scripts/build_qase.py')
            self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
            inp = self.tmp / 'rr.json'
            inp.write_text(json.dumps({'schema_version': 2, 'items': []}), encoding='utf-8')
            r = run('scripts/requirements_review.py', '--input', str(inp))
            self.assertNotEqual(r.returncode, 0)
            self.assertIn('BUSY', r.stderr)
        finally:
            man.unlink()
        tu = self.wait()
        self.assertEqual(tu['state'], 'updated', tu)
        self.assertFalse(self.read('work/generation/lease.json'))


class TestImportResume80(TS.TestQaseImport):
    """P-19: импорт 80 кейсов на FakeQase прерван на 40-м; повтор догружает остальные без дублей."""
    cases = [TS.make_case(f'K-{i:03d}', 'BA1-AC-1: L1') for i in range(1, 81)]
    fail_case_at = 40

    def test_p19_interrupted_import_resumes_without_duplicates(self):
        self.translated()
        self.post('/api/qase/import', self.body(groups={}))
        q = self.wait_import(120)
        self.assertEqual((q['state'], len(q['cases'])), ('failed', 40))
        self.post('/api/qase/import', self.body(groups={}))
        q = self.wait_import(120)
        self.assertEqual(q['state'], 'done', q)
        self.assertEqual(len(self.qase.cases), 80)
        self.assertEqual(len({c['title'] for c in self.qase.cases}), 80)
        self.assertEqual(len({x['qase_id'] for x in q['cases']}), 80)


for _n in [n for n in dir(TestImportResume80) if n.startswith('test_') and n != 'test_p19_interrupted_import_resumes_without_duplicates']:
    setattr(TestImportResume80, _n, None)
for _n in [n for n in dir(TestCliDuringBaUpdate) if n.startswith('test_') and n != 'test_p17_driver_and_cli_refused_during_ba_update']:
    setattr(TestCliDuringBaUpdate, _n, None)

if __name__ == '__main__':
    unittest.main()
