#!/usr/bin/env python3
"""Тесты review/server.py (stdlib unittest, без внешних пакетов).

Каждый тест поднимает сервер на временной копии проекта (review/, scripts/, qa_config.json) с собственными данными,
поэтому реальные output/ и work/ не меняются.

  python3 -m unittest discover -s review/tests -v
"""
import json, os, re, shutil, socket, subprocess, sys, tempfile, time, unittest, urllib.request, urllib.error
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[2]


def free_port():
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0)); return s.getsockname()[1]


# Теги по правилам validate_qase_cases.py: уровень, слой, ID задачи, область.
def make_case(key, ac, title=None, **over):
    c = {'title': title or f'Фича: сценарий {key}', 'description': 'Открыть страницу. Выполнить действие. Ожидаемый результат: отображается сообщение.',
         'preconditions': 'Пользователь авторизован.', 'postconditions': None, 'priority': 'high', 'severity': 'normal', 'type': 'smoke',
         'behavior': 'positive', 'automation': 'is-not-automated', 'status': 'actual', 'is_flaky': 'no', 'layer': 'functional',
         'milestone': None, 'custom_fields': [], 'steps_type': 'classic',
         'steps': [{'position': 1, 'action': 'Открыть страницу', 'expected_result': '', 'data': '', 'steps': []},
                   {'position': 2, 'action': 'Нажать кнопку', 'expected_result': 'Отображается сообщение', 'data': 'X', 'steps': []}],
         'tags': ['Smoke', 'Functional', '46000', 'Feature'], 'params': [], 'is_muted': 'no', 'case_key': key, 'source_ref': ac, 'open_questions': []}
    c.update(over); return c


AC = {'source': 'requirements/BA-1/BA-1_consolidated.md',
      'items': [{'id': 'BA1-AC-1', 'lines': 'L1-L1', 'quote': 'Rule one', 'kind': 'rule'},
                {'id': 'US2-AC-01', 'lines': 'L2-L2', 'quote': 'Rule two', 'kind': 'rule'},
                {'id': 'US2-AC-02', 'lines': 'L3-L3', 'quote': 'Rule three', 'kind': 'rule'},
                {'id': 'US2-AC-03', 'lines': 'L4-L4', 'quote': 'Rule four', 'kind': 'rule'}],
      'uncovered': [{'id': 'US2-AC-02', 'reason': 'Вне scope — решение QA'},
                    {'id': 'US2-AC-03', 'reason': 'CONFLICT C1: противоречит BA1-AC-1'}]}


class ServerCase(unittest.TestCase):
    cases = None
    idle_min = '30'

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='qaws_'))
        shutil.copytree(PROJECT / 'review', self.tmp / 'review', ignore=shutil.ignore_patterns('__pycache__', '_backup_*', '*.bak*', 'tests'))
        shutil.copytree(PROJECT / 'scripts', self.tmp / 'scripts', ignore=shutil.ignore_patterns('__pycache__'))
        shutil.copy(PROJECT / 'qa_config.json', self.tmp / 'qa_config.json')
        (self.tmp / 'output/draft').mkdir(parents=True); (self.tmp / 'work').mkdir()
        cases = self.cases if self.cases is not None else [make_case('K-001', 'BA1-AC-1: L1; US2-AC-01: L2'), make_case('K-002', 'US2-AC-01: L2'),
                                                          make_case('K-003', 'AC-9', description='')]
        self.write('output/draft/cases.json', {'project': '', 'suite_path': ['Feature', 'Phase 1'], 'cases': cases})
        self.write('work/ac.json', AC)
        self.write('output/ai_reviews.json', {'K-001': {'status': 'PASS', 'comment': 'ok', 'evidence': 'BA1-AC-1'},
                                              'K-002': {'status': 'NEEDS_CLARIFICATION', 'comment': '?', 'evidence': ''}})
        self.start()

    def start(self):
        self.port = free_port()
        env = dict(os.environ, QA_REVIEW_PORT=str(self.port), QA_REVIEW_NO_BROWSER='1', QA_REVIEW_IDLE_MIN=self.idle_min, **self.extra_env())
        self.proc = subprocess.Popen([sys.executable, str(self.tmp / 'review/server.py')], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        self.wait_up()

    def extra_env(self): return {}

    def wait_up(self, timeout=10):
        end = time.time() + timeout
        while time.time() < end:
            try: return self.get('/api/status')
            except Exception: time.sleep(0.1)
        raise RuntimeError('server did not start: ' + (self.proc.stdout.read() if self.proc.poll() is not None else ''))

    def tearDown(self):
        if self.proc.poll() is None:
            self.proc.terminate()
            try: self.proc.wait(5)
            except subprocess.TimeoutExpired: self.proc.kill()
        if self.proc.stdout: self.proc.stdout.close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    # helpers
    def write(self, rel, obj):
        p = self.tmp / rel; p.parent.mkdir(parents=True, exist_ok=True); p.write_text(json.dumps(obj, ensure_ascii=False), encoding='utf-8')

    def read(self, rel, default=None):
        p = self.tmp / rel
        return json.loads(p.read_text(encoding='utf-8')) if p.exists() else default

    def raw(self, path, body=None):
        req = urllib.request.Request(f'http://127.0.0.1:{self.port}{path}', data=None if body is None else json.dumps(body).encode(),
                                     method='GET' if body is None else 'POST', headers={'Content-Type': 'application/json'})
        try:
            with urllib.request.urlopen(req, timeout=5) as r: return r.status, r.headers, r.read()
        except urllib.error.HTTPError as e: return e.code, e.headers, e.read()

    def get(self, path):
        s, _, b = self.raw(path); assert s == 200, (s, b); return json.loads(b)

    def post(self, path, body, ok=True):
        s, _, b = self.raw(path, body); j = json.loads(b)
        if ok: self.assertEqual(s, 200, j)
        return s, j


class TestCoverage(ServerCase):
    def test_prefixed_ids_are_linked(self):
        cv = self.get('/api/data')['coverage']
        self.assertEqual(cv['summary'], {'total': 4, 'covered': 2, 'not_covered': 1, 'conflict': 1, 'approved': 0, 'attention': 1})
        by = {e['id']: e for e in cv['items']}
        self.assertEqual([c['key'] for c in by['US2-AC-01']['cases']], ['K-001', 'K-002'])
        self.assertEqual(by['BA1-AC-1']['story'], 'BA-1'); self.assertEqual(by['US2-AC-01']['story'], 'US-2')
        self.assertEqual(by['US2-AC-03']['status'], 'conflict')
        self.assertEqual(by['US2-AC-02']['status'], 'not_covered'); self.assertIn('Вне scope', by['US2-AC-02']['reason'])
        self.assertEqual(cv['unknown_refs'], ['AC-9'])

    def test_ai_verdict_does_not_reduce_coverage(self):
        by = {e['id']: e for e in self.get('/api/data')['coverage']['items']}
        self.assertEqual(by['US2-AC-01']['status'], 'covered')
        self.assertEqual(by['US2-AC-01']['attention'], ['K-002 — AI NEEDS_CLARIFICATION'])

    def test_legacy_keys_kept(self):
        cv = self.get('/api/data')['coverage']
        self.assertEqual((len(cv['covered']), len(cv['disputed']), len(cv['uncovered'])), (2, 1, 1))
        self.assertEqual(cv['total'], 4)

    def test_approved_coverage_follows_qa_decision(self):
        self.post('/api/decision', {'index': 1, 'status': 'approved', 'comment': ''})
        cv = self.get('/api/data')['coverage']
        self.assertEqual(cv['summary']['approved'], 1)  # K-002 ссылается только на US2-AC-01; K-001 не одобрен
        by = {e['id']: e for e in cv['items']}
        self.assertTrue(by['US2-AC-01']['approved']); self.assertFalse(by['BA1-AC-1']['approved'])

    def test_v3_counts_once_and_segments_exclusive(self):
        # Coverage V3: AC с несколькими кейсами считается один раз; Approved ⊂ Generated; сегменты диаграммы не пересекаются.
        self.post('/api/decision', {'index': 0, 'status': 'approved', 'comment': ''})
        cv = self.get('/api/data')['coverage']; sm = cv['summary']; items = cv['items']
        self.assertEqual(len({e['id'] for e in items}), len(items))
        self.assertEqual(sm['covered'], 2)  # US2-AC-01 связан с K-001 и K-002, но учитывается один раз
        self.assertTrue(all(e['status'] == 'covered' for e in items if e['approved']))
        generated_only = sm['covered'] - sm['approved']
        self.assertEqual(generated_only + sm['approved'] + sm['conflict'] + sm['not_covered'], sm['total'])
        # решение QA по кейсу не меняет AI-вердикт и наоборот
        by = {e['id']: e for e in items}
        k2 = next(c for c in by['US2-AC-01']['cases'] if c['key'] == 'K-002')
        self.assertEqual((k2['ai_status'], k2['review_status']), ('NEEDS_CLARIFICATION', 'pending'))


class TestReviewContract(ServerCase):
    def test_approve_requires_valid_case(self):
        s, j = self.post('/api/decision', {'index': 2, 'status': 'approved'}, ok=False)
        self.assertEqual(s, 400); self.assertIn('validation', j['error'])
        self.assertEqual(self.read('output/review_state.json', {'reviews': {}})['reviews'], {})

    def test_edit_after_approve_invalidates_approval(self):
        self.post('/api/decision', {'index': 0, 'status': 'approved', 'comment': 'ok'})
        self.assertEqual(self.get('/api/data')['state']['reviews']['0']['status'], 'approved')
        case = self.get('/api/data')['draft']['cases'][0]; case['title'] += ' (правка)'
        _, j = self.post('/api/save', {'index': 0, 'case': case, 'comment': 'ok'})
        self.assertTrue(j['changed'])
        r = self.get('/api/data')['state']['reviews']['0']
        self.assertEqual(r['status'], 'pending'); self.assertTrue(r['edited'])

    def test_comment_only_keeps_approval(self):
        self.post('/api/decision', {'index': 0, 'status': 'approved', 'comment': ''})
        self.post('/api/comment', {'index': 0, 'comment': 'заметка'})
        r = self.get('/api/data')['state']['reviews']['0']
        self.assertEqual((r['status'], r['comment']), ('approved', 'заметка'))

    def test_unchanged_save_keeps_approval(self):
        self.post('/api/decision', {'index': 0, 'status': 'approved', 'comment': ''})
        case = self.get('/api/data')['draft']['cases'][0]
        _, j = self.post('/api/save', {'index': 0, 'case': case})
        self.assertFalse(j['changed'])
        self.assertEqual(self.get('/api/data')['state']['reviews']['0']['status'], 'approved')

    def test_steps_add_delete_reorder_persist(self):
        case = self.get('/api/data')['draft']['cases'][0]
        case['steps'] = [case['steps'][1], {'position': 9, 'action': 'Новый шаг', 'expected_result': '', 'data': '', 'steps': []}]
        for i, s in enumerate(case['steps'], 1): s['position'] = i
        self.post('/api/save', {'index': 0, 'case': case})
        saved = self.read('output/draft/cases.json')['cases'][0]['steps']
        self.assertEqual([s['action'] for s in saved], ['Нажать кнопку', 'Новый шаг']); self.assertEqual([s['position'] for s in saved], [1, 2])

    def test_autosave_writes_only_session(self):
        before_cases = (self.tmp / 'output/draft/cases.json').read_bytes()
        case = self.get('/api/data')['draft']['cases'][0]; case['title'] = 'черновик'
        self.post('/api/autosave', {'index': 0, 'case': case, 'comment': 'коммент', 'auto': True})
        self.assertEqual((self.tmp / 'output/draft/cases.json').read_bytes(), before_cases)
        self.assertFalse((self.tmp / 'output/review_state.json').exists())
        d = self.get('/api/data')['session']['drafts']['K-001']
        self.assertEqual((d['case']['title'], d['comment']), ('черновик', 'коммент'))
        self.post('/api/autosave', {'index': 0, 'clear': True, 'auto': True})
        self.assertNotIn('K-001', self.get('/api/data')['session']['drafts'])

    def test_save_drops_draft(self):
        case = self.get('/api/data')['draft']['cases'][0]; case['title'] = 'новое'
        self.post('/api/autosave', {'index': 0, 'case': case, 'comment': '', 'auto': True})
        self.post('/api/save', {'index': 0, 'case': case, 'comment': ''})
        self.assertNotIn('K-001', self.get('/api/data')['session']['drafts'])

    def test_invalid_payloads_rejected(self):
        for path, body in [('/api/save', {'index': 99, 'case': {}}), ('/api/save', {'index': 0, 'case': 'x'}),
                           ('/api/decision', {'index': 0, 'status': 'done'}), ('/api/autosave', {'index': -1})]:
            s, _ = self.post(path, body, ok=False); self.assertEqual(s, 400, path)


class TestExport(ServerCase):
    def test_export_only_approved_valid_and_adapter_compatible(self):
        s, j = self.post('/api/export', {}, ok=False); self.assertEqual(s, 400)  # нечего экспортировать
        self.post('/api/decision', {'index': 0, 'status': 'approved', 'comment': ''})
        self.post('/api/decision', {'index': 1, 'status': 'needs_fix', 'comment': 'исправить'})
        _, j = self.post('/api/export', {})
        self.assertEqual(j['count'], 1)
        doc = self.read('output/approved/approved_cases.json')
        self.assertEqual([c['case_key'] for c in doc['cases']], ['K-001']); self.assertEqual(doc['suite_path'], ['Feature', 'Phase 1'])
        r = subprocess.run([sys.executable, str(self.tmp / 'scripts/dashboard_adapter.py'), 'approved'], capture_output=True, text=True, cwd=self.tmp)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        r = subprocess.run([sys.executable, str(self.tmp / 'scripts/validate_qase_cases.py'), str(self.tmp / 'output/approved/qase_approved_ru.json')], capture_output=True, text=True, cwd=self.tmp)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


class TestRequirementsReview(ServerCase):
    def issue(self, **over):
        x = {'id': 'REQ-001', 'type': 'discrepancy', 'question': 'Какой переход использовать?', 'context': '', 'severity': 'major',
             'blocks_development': False, 'status': 'new', 'owner_roles': ['BA'], 'impact': [], 'sources': [], 'decision': None}
        x.update(over); return x

    def test_issue_decision_validation_and_history(self):
        s, j = self.post('/api/requirements_issue', {'issue': self.issue(status='resolved')}, ok=False)
        self.assertEqual(s, 400); self.assertIn('Resolved requires a decision', j['errors'])
        self.post('/api/requirements_issue', {'issue': self.issue()})
        self.post('/api/requirements_issue', {'issue': self.issue(status='resolved', decision='Redirect to Sign In', severity='blocking')})
        saved = self.read('work/discrepancies.json')['items'][0]
        self.assertEqual((saved['status'], saved['decision'], saved['severity']), ('resolved', 'Redirect to Sign In', 'blocking'))
        self.assertEqual(len(saved['history']), 2)

    def test_requirements_review_works_without_test_cases(self):
        self.write('output/draft/cases.json', {'project': 'Empty', 'cases': []})
        self.post('/api/requirements_issue', {'issue': self.issue(type='missing_requirement', question='Что происходит при таймауте?')})
        data = self.get('/api/data')
        self.assertEqual(data['draft']['cases'], []); self.assertEqual(data['discrepancies']['items'][0]['id'], 'REQ-001')

    def test_legacy_v1_record_can_be_saved(self):
        v1 = {'id': 'C1', 'kind': 'conflict', 'type': 'User Story ↔ Wiki', 'summary': 'Разные лимиты', 'severity': 'major', 'status': 'new',
              'owner': 'BA', 'requirements': ['US46000-AC-11'], 'sources': []}
        self.write('work/discrepancies.json', {'schema_version': 1, 'items': [v1]})
        self.post('/api/requirements_issue', {'issue': dict(v1, status='resolved', decision='Лимит 10')})
        saved = self.read('work/discrepancies.json')['items'][0]
        self.assertEqual((saved['type'], saved['legacy_type'], saved['question'], saved['owner_roles'], saved['status'], saved['decision']),
                         ('discrepancy', 'User Story ↔ Wiki', 'Разные лимиты', ['BA'], 'resolved', 'Лимит 10'))
        self.assertEqual(saved['affected_requirements'], ['US46000-AC-11'])


class TestQaseJsonExport(ServerCase):
    """Session 1: Export approved (N) → Qase JSON (существующие dashboard_adapter.py + validate_qase_cases.py), JSON ready / outdated."""
    cases = [make_case('K-001', 'BA1-AC-1: L1'),
             make_case('K-002', 'US2-AC-01: L2', steps=[{'position': 1, 'action': 'Открыть', 'expected_result': 'Открыто', 'data': None, 'steps': []}]),
             make_case('K-003', 'US2-AC-01: L2')]

    def qase_cases(self, doc):
        out = []
        def walk(ss):
            for x in ss: out.extend(x['cases']); walk(x['suites'])
        walk(doc['suites']); return out

    def test_status_none_and_no_approved(self):
        self.assertEqual(self.get('/api/data')['export'], {'state': 'none'})
        s, j = self.post('/api/export_qase', {}, ok=False); self.assertEqual(s, 422); self.assertFalse(j['ok'])
        s, _, _ = self.raw('/api/export/download'); self.assertEqual(s, 409)

    def test_partial_export_only_approved_and_test_data(self):
        self.post('/api/decision', {'index': 0, 'status': 'approved', 'comment': ''})
        self.post('/api/decision', {'index': 1, 'status': 'approved', 'comment': ''})
        self.post('/api/decision', {'index': 2, 'status': 'needs_fix', 'comment': 'x'})
        before = self.read('output/review_state.json')
        _, j = self.post('/api/export_qase', {})
        self.assertEqual((j['count'], j['total']), (2, 3)); self.assertEqual(j['export']['state'], 'ready'); self.assertTrue(j['export']['partial'])
        self.assertEqual(self.read('output/review_state.json'), before)  # решения QA не меняются
        s, h, b = self.raw('/api/export/download'); self.assertEqual(s, 200); self.assertIn('attachment', h['Content-Disposition'])
        cs = self.qase_cases(json.loads(b))
        self.assertEqual([c['title'] for c in cs], ['Фича: сценарий K-001', 'Фича: сценарий K-002'])  # только Approved
        steps = [st for c in cs for st in c['steps']]
        self.assertEqual([st['data'] for st in steps], ['', 'X', ''])  # заполненное — как есть, пустое/None — ''
        self.assertNotIn('—', b.decode())  # placeholder интерфейса не экспортируется

    def test_export_becomes_outdated_after_decision_or_edit(self):
        for i in range(3): self.post('/api/decision', {'index': i, 'status': 'approved', 'comment': ''})
        _, j = self.post('/api/export_qase', {}); self.assertFalse(j['export']['partial'])
        self.assertEqual(self.get('/api/data')['export']['state'], 'ready')
        self.post('/api/decision', {'index': 1, 'status': 'needs_fix', 'comment': ''})
        self.assertEqual(self.get('/api/data')['export']['state'], 'stale')
        s, _, b = self.raw('/api/export/download'); self.assertEqual(s, 409, b)  # устаревший JSON не выдаётся
        self.post('/api/decision', {'index': 1, 'status': 'approved', 'comment': ''})
        self.post('/api/export_qase', {}); self.assertEqual(self.get('/api/data')['export']['state'], 'ready')
        c = self.get('/api/data')['draft']['cases'][0]; c['title'] = 'Фича: изменённый сценарий'
        self.post('/api/save', {'index': 0, 'case': c})
        self.assertEqual(self.get('/api/data')['export']['state'], 'stale')

    def test_validation_error_keeps_data_and_no_json_ready(self):
        c = self.get('/api/data')['draft']['cases'][0]
        self.post('/api/decision', {'index': 0, 'status': 'approved', 'comment': ''})
        self.write('output/draft/cases.json', {'project': '', 'suite_path': ['Feature', 'Phase 1'],
                   'cases': [dict(c, tags=['46000'])] + self.get('/api/data')['draft']['cases'][1:]})  # нет тега уровня/слоя
        # Правка вне Dashboard сбрасывает approval (fingerprint) — одобряем заново, затем сборка падает на validate_qase_cases.py
        self.post('/api/decision', {'index': 0, 'status': 'approved', 'comment': ''})
        draft_before, state_before = self.read('output/draft/cases.json'), self.read('output/review_state.json')
        s, j = self.post('/api/export_qase', {}, ok=False)
        self.assertEqual(s, 422); self.assertFalse(j['ok']); self.assertTrue(any('level tag' in e for e in j['errors']), j['errors'])
        self.assertEqual(self.get('/api/data')['export']['state'], 'failed')
        s, _, _ = self.raw('/api/export/download'); self.assertEqual(s, 409)
        self.assertEqual(self.read('output/draft/cases.json'), draft_before); self.assertEqual(self.read('output/review_state.json'), state_before)

    def test_structural_validation_blocks_export(self):
        self.post('/api/decision', {'index': 0, 'status': 'approved', 'comment': ''})
        d = self.read('output/draft/cases.json'); d['cases'][0]['steps'][1]['expected_result'] = ''
        st = self.read('output/review_state.json')
        st['reviews']['K-001']['fingerprint'] = __import__('hashlib').sha256(json.dumps({k: v for k, v in d['cases'][0].items() if k not in ('case_key', 'ai_review', 'reviewer_notes')}, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
        self.write('output/draft/cases.json', d); self.write('output/review_state.json', st)
        s, j = self.post('/api/export_qase', {}, ok=False)
        self.assertEqual(s, 422); self.assertTrue(any('Structural validation failed' in e for e in j['errors']), j)

    def test_failed_save_does_not_change_data(self):
        state = self.read('output/review_state.json', {}); draft = self.read('output/draft/cases.json')
        s, _ = self.post('/api/save', {'index': 0, 'case': 'broken'}, ok=False); self.assertEqual(s, 400)
        s, _ = self.post('/api/save', {'index': 99, 'case': {}}, ok=False); self.assertEqual(s, 400)
        self.assertEqual(self.read('output/draft/cases.json'), draft); self.assertEqual(self.read('output/review_state.json', {}), state)
        self.assertFalse(self.get('/api/status')['standby'])  # сервер не остановлен


# Подставной Claude Code CLI: «переводит» заменой кириллицы на латиницу (числа сохраняются). FAKE_CLAUDE_MODE: ok / auth / drop_step.
FAKE_CLAUDE = r"""#!/usr/bin/env python3
import json, os, re, sys
args = sys.argv[1:]
assert '-p' in args and args[args.index('--tools') + 1] == '' and '--strict-mcp-config' in args, args
mode = os.environ.get('FAKE_CLAUDE_MODE', 'ok')
if mode == 'auth':
    print(json.dumps({'type': 'result', 'is_error': True, 'result': 'Failed to authenticate: OAuth session expired'})); sys.exit(1)
data = json.loads(sys.stdin.read())
tr = lambda v: re.sub('[а-яёА-ЯЁ]', 'e', v) if isinstance(v, str) else [tr(x) for x in v]
out = {k: {f: tr(v) for f, v in c.items()} for k, c in data.items()}
if mode == 'drop_step': next(iter(out.values()))['steps'].pop()
print(json.dumps({'type': 'result', 'is_error': False, 'result': '```json\n' + json.dumps(out, ensure_ascii=False) + '\n```'}))
"""


class TestTranslation(ServerCase):
    """Import to Qase, шаг 1: перевод всех Approved кейсов на английский через локальный CLI (здесь — подставной)."""
    mode = 'ok'
    cases = [make_case('K-001', 'BA1-AC-1: L1', custom_fields=[{'id': 4, 'internal_id': 4, 'title': 'Platform', 'type': 3, 'value': ['Mobile']}]),
             make_case('K-002', 'US2-AC-01: L2', title='Фича: открыть страницу 15 раз'), make_case('K-003', 'US2-AC-01: L2')]

    def extra_env(self):
        fake = self.tmp / 'fake_claude.py'; fake.write_text(FAKE_CLAUDE, encoding='utf-8'); fake.chmod(0o755)
        return {'QA_CLAUDE_BIN': str(fake), 'FAKE_CLAUDE_MODE': self.mode}

    def approve_all(self):
        for i in range(len(self.get('/api/data')['draft']['cases'])): self.post('/api/decision', {'index': i, 'status': 'approved', 'comment': ''})

    def wait_done(self, timeout=60):
        end = time.time() + timeout
        while time.time() < end:
            t = self.get('/api/data')['translation']
            if t['state'] != 'running': return t
            time.sleep(0.3)
        raise AssertionError('translation did not finish')

    def test_requires_all_approved(self):
        self.assertEqual(self.get('/api/data')['translation'], {'state': 'none'})
        self.post('/api/decision', {'index': 0, 'status': 'approved', 'comment': ''})
        s, j = self.post('/api/translate', {}, ok=False)
        self.assertEqual(s, 409); self.assertIn('1 of 3', j['error'])
        self.assertIsNone(self.read('output/approved/translate_meta.json'))

    def test_translates_and_becomes_outdated(self):
        self.approve_all()
        before = self.read('output/review_state.json')
        _, j = self.post('/api/translate', {})
        self.assertTrue(j['ok'])
        t = self.wait_done(); self.assertEqual(t['state'], 'ready', t); self.assertEqual(t['count'], 3)
        self.assertEqual(self.get('/api/data')['export']['state'], 'ready')  # RU JSON собран автоматически
        self.assertEqual(self.read('output/review_state.json'), before)  # решения QA не меняются
        s, h, b = self.raw('/api/translate/download'); self.assertEqual(s, 200)
        self.assertIn('qase_import_en.json', h['Content-Disposition'])
        cs = TestQaseJsonExport.qase_cases(self, json.loads(b))
        self.assertEqual(len(cs), 3); self.assertTrue(all(not re.search('[а-яА-Я]', c['title']) for c in cs))
        self.assertIn('15', cs[1]['title'])  # числа сохраняются
        self.post('/api/decision', {'index': 1, 'status': 'needs_fix', 'comment': ''})
        self.assertEqual(self.get('/api/data')['translation']['state'], 'stale')
        s, _, _ = self.raw('/api/translate/download'); self.assertEqual(s, 409)


class TestTranslationAuthError(TestTranslation):
    mode = 'auth'

    def test_translates_and_becomes_outdated(self): pass

    def test_auth_error_is_explained(self):
        self.approve_all(); self.post('/api/translate', {})
        t = self.wait_done(); self.assertEqual(t['state'], 'failed')
        self.assertIn('not signed in', t['errors'][0]); self.assertIn('/login', t['errors'][0])
        s, _, _ = self.raw('/api/translate/download'); self.assertEqual(s, 409)


class TestTranslationQualityGate(TestTranslation):
    mode = 'drop_step'

    def test_translates_and_becomes_outdated(self): pass

    def test_changed_step_count_fails(self):
        self.approve_all(); self.post('/api/translate', {})
        t = self.wait_done(); self.assertEqual(t['state'], 'failed')
        self.assertIn('steps count changed', t['errors'][0])
        self.assertFalse((self.tmp / 'output/approved/qase_import_en.json').exists())


class FakeQase:
    """Поддельный Qase API v1: проекты, system_field, custom_field, suites, cases. Записывает все запросы."""
    def __init__(self, suites=None, fail_case_at=None):
        import http.server, threading
        self.requests = []; self.suites = list(suites or []); self.cases = []; self.fail_case_at = fail_case_at; self.next_id = 5000
        fake = self
        class H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a): pass
            def send(self, obj, code=200):
                b = json.dumps(obj).encode(); self.send_response(code); self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(b))); self.end_headers(); self.wfile.write(b)
            def handle_any(self, method):
                from urllib.parse import urlparse, parse_qs
                u = urlparse(self.path); q = {k: v[0] for k, v in parse_qs(u.query).items()}
                body = json.loads(self.rfile.read(int(self.headers.get('Content-Length') or 0)) or b'null')
                fake.requests.append((method, u.path, q, body, self.headers.get('Token')))
                if self.headers.get('Token') != 'test-token': return self.send({'status': False, 'errorMessage': 'Unauthorized'}, 401)
                return fake.route(self, method, u.path, q, body)
            def do_GET(self): self.handle_any('GET')
            def do_POST(self): self.handle_any('POST')
        self.httpd = http.server.ThreadingHTTPServer(('127.0.0.1', 0), H)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.url = f'http://127.0.0.1:{self.httpd.server_address[1]}/v1'

    def route(self, h, method, path, q, body):
        ok = lambda r: h.send({'status': True, 'result': r})
        if path == '/v1/project':
            return ok({'entities': [{'code': c, 'title': t, 'counts': {'cases': 1}} for c, t in
                                    (('DEMO', 'Demo Project'), ('VALETAX', 'MA Dev Team'), ('AUTOMATION', 'Automation'), ('ST', 'Sales Team'))]})
        if path == '/v1/system_field':
            opt = lambda *pairs: [{'id': i, 'slug': sl} for i, sl in pairs]
            return ok([{'slug': 'priority', 'options': opt((0, 'undefined'), (1, 'high'), (2, 'medium'), (3, 'low'))},
                       {'slug': 'severity', 'options': opt((4, 'normal'), (3, 'major'))},
                       {'slug': 'type', 'options': opt((1, 'other'), (2, 'smoke'), (3, 'regression'))},
                       {'slug': 'behavior', 'options': opt((1, 'undefined'), (2, 'positive'), (3, 'negative'))},
                       {'slug': 'status', 'options': opt((0, 'actual'), (1, 'draft'))},
                       {'slug': 'layer', 'options': opt((1, 'e2e'), (4, 'functional'))},
                       {'slug': 'is_flaky', 'options': opt((0, 'no'), (1, 'yes'))},
                       {'slug': 'isManual', 'options': opt((0, 'manual'), (1, 'automated'))}])
        if path == '/v1/custom_field':
            return ok({'entities': [{'id': 3, 'title': 'Case Kind', 'is_enabled_for_all_projects': True,
                                     'value': json.dumps([{'id': 1, 'title': 'Test case'}, {'id': 2, 'title': 'Checklist'}])},
                                    {'id': 4, 'title': 'Platform', 'is_enabled_for_all_projects': False, 'projects_codes': ['VALETAX'],
                                     'value': json.dumps([{'id': 1, 'title': 'All (Web + Mobile)'}, {'id': 2, 'title': 'Web'}, {'id': 3, 'title': 'Mobile'}])}]})
        if path.startswith('/v1/suite/') and method == 'GET':
            hits = [x for x in self.suites if q.get('search', '').lower() in x['title'].lower()]
            return ok({'filtered': len(hits), 'entities': hits[int(q.get('offset', 0)):][:100]})
        if path.startswith('/v1/suite/') and method == 'POST':
            self.next_id += 1; self.suites.append({'id': self.next_id, 'title': body['title'], 'parent_id': body.get('parent_id'), 'description': body.get('description')})
            return ok({'id': self.next_id})
        if path.startswith('/v1/case/') and method == 'POST':
            if not isinstance(body.get('isManual', 0), int) or isinstance(body.get('isManual'), bool) or body.get('isManual', 0) not in (0, 1):
                return h.send({'status': False, 'errorMessage': 'The selected field value is invalid. Allowed values: 0, 1.'}, 422)  # как реальный Qase
            if self.fail_case_at is not None and len(self.cases) == self.fail_case_at:
                self.fail_case_at = None; return h.send({'status': False, 'errorMessage': 'Temporary failure'}, 500)
            self.next_id += 1; self.cases.append({'id': self.next_id, 'project': path.split('/')[3], **body}); return ok({'id': self.next_id})
        return h.send({'status': False, 'errorMessage': 'not found'}, 404)

    def writes(self): return [r for r in self.requests if r[0] == 'POST']
    def close(self): self.httpd.shutdown(); self.httpd.server_close()


class TestQaseImport(TestTranslation):
    """Import to Qase, шаг 2: окно → проект → перевод → подтверждение → импорт (здесь — поддельные CLI и Qase)."""
    qase_suites = [{'id': 2463, 'title': 'Feature Testing — In Progress', 'parent_id': None}]
    fail_case_at = None
    token = 'test-token'

    def extra_env(self):
        self.qase = FakeQase(self.qase_suites, self.fail_case_at)
        env = super().extra_env(); env.update(QASE_API_URL=self.qase.url, QASE_API_TOKEN=self.token)
        return env

    def tearDown(self):
        super().tearDown(); self.qase.close()

    def test_translates_and_becomes_outdated(self): pass

    def translated(self):
        self.approve_all(); self.post('/api/translate', {}); self.assertEqual(self.wait_done()['state'], 'ready')

    def wait_import(self, timeout=30):
        end = time.time() + timeout
        while time.time() < end:
            q = self.get('/api/data')['qase_import']
            if q['state'] != 'running': return q
            time.sleep(0.2)
        raise AssertionError('import did not finish')

    def body(self, **over):
        b = {'confirm': True, 'project': 'VALETAX', 'project_title': 'MA Dev Team', 'feature_title': '45957 | Compromised accounts',
             'groups': {'K-001': 'Manager Area — Mark as compromised', 'K-002': 'Manager Area — Mark as compromised', 'K-003': ''}}
        b.update(over); return b

    def test_projects_hide_demo_and_automation(self):
        r = self.get('/api/qase/projects')
        self.assertEqual([p['code'] for p in r['projects']], ['VALETAX', 'ST'])
        self.assertEqual(self.qase.requests[0][4], 'test-token')  # токен уходит только в заголовке Token

    def test_requires_translation_and_confirmation(self):
        self.approve_all()
        s, j = self.post('/api/qase/import', self.body(), ok=False); self.assertEqual(s, 409); self.assertIn('Translate', j['error'])
        self.translated()
        s, j = self.post('/api/qase/import', self.body(confirm=False), ok=False); self.assertEqual(s, 400)
        s, j = self.post('/api/qase/import', self.body(project='DEMO'), ok=False); self.assertEqual(s, 409)
        s, j = self.post('/api/qase/import', self.body(feature_title='  '), ok=False); self.assertEqual(s, 409)
        self.assertEqual(self.qase.writes(), [])

    def test_full_import_structure_fields_and_no_duplicates(self):
        self.translated(); before = self.read('output/review_state.json')
        _, j = self.post('/api/qase/import', self.body()); self.assertTrue(j['ok'])
        q = self.wait_import(); self.assertEqual(q['state'], 'done', q)
        su = {x['title']: x for x in self.qase.suites}
        feat = su['45957 | Compromised accounts']; sub = su['Manager Area — Mark as compromised']
        self.assertEqual(feat['parent_id'], 2463)  # существующая корневая папка переиспользована
        self.assertIn('_workitems/edit/45957', feat['description'])
        self.assertEqual(sub['parent_id'], feat['id'])
        self.assertLess(sub['id'], feat['id'] + 2)  # подпапки создаются в порядке кейсов, а не по алфавиту
        self.assertEqual(len([x for x in self.qase.suites if x['title'] == 'Feature Testing — In Progress']), 1)
        self.assertEqual([c['suite_id'] for c in self.qase.cases], [sub['id'], sub['id'], feat['id']])
        c = self.qase.cases[0]
        self.assertEqual((c['priority'], c['severity'], c['type'], c['layer'], c['status'], c['is_flaky']), (1, 4, 2, 4, 0, 0))  # status actual → 0
        self.assertEqual(c['custom_field'], {'3': '2', '4': '3'}); self.assertEqual(c['isManual'], 0)  # Platform Mobile → 3; 0 = Manual (int, не boolean)
        self.assertEqual(self.qase.cases[1]['custom_field'], {'3': '2'})  # без Platform — поле не передаётся
        self.assertNotRegex(c['title'], '[а-яА-Я]'); self.assertIn('46000', c['tags'])
        self.assertEqual(c['steps'][1]['data'], 'X')
        self.assertEqual([x['case_key'] for x in q['cases']], ['K-001', 'K-002', 'K-003'])
        self.assertTrue(q['cases'][0]['url'].endswith('/case/VALETAX-' + str(q['cases'][0]['qase_id'])))
        self.assertEqual(self.read('output/review_state.json'), before)  # решения QA не меняются
        row = next(j for j in self.get('/api/data')['jobs'] if j['id'] == 'legacy')  # ссылка на папку фичи на странице Features
        self.assertEqual((row['qase']['url'], row['qase']['count']), ('https://app.qase.io/project/VALETAX?suite=' + str(feat['id']), 3))
        n = len(self.qase.writes())
        s, j = self.post('/api/qase/import', self.body(), ok=False); self.assertEqual(s, 409); self.assertIn('already in Qase', j['error'])
        self.post('/api/decision', {'index': 0, 'status': 'needs_fix', 'comment': ''})
        self.assertEqual(self.get('/api/data')['qase_import']['state'], 'changed')
        self.assertEqual(len(self.qase.writes()), n)  # повторно ничего не отправлено

    def test_unknown_value_blocks_before_any_write(self):
        c = self.get('/api/data')['draft']['cases'][2]; c['severity'] = 'blocker'
        self.post('/api/save', {'index': 2, 'case': c}); self.translated()
        self.post('/api/qase/import', self.body())
        q = self.wait_import(); self.assertEqual(q['state'], 'failed'); self.assertIn('severity value "blocker"', q['errors'][0])
        self.assertEqual(self.qase.writes(), [])


class TestQaseImportSuites(TestQaseImport):
    """Дерево сьютов фичи (case.suite): вложенные папки в порядке тестирования, а не в порядке черновика."""
    cases = [make_case('K-001', 'BA1-AC-1: L1', suite=['Member Area', 'Verification']),
             make_case('K-002', 'US2-AC-01: L2', title='Фича: открыть страницу 15 раз', suite=['Manager Area', 'Integration Settings']),
             make_case('K-003', 'US2-AC-01: L2')]

    test_projects_hide_demo_and_automation = test_requires_translation_and_confirmation = None
    test_full_import_structure_fields_and_no_duplicates = test_unknown_value_blocks_before_any_write = None

    def test_nested_suites_in_testing_order(self):
        self.translated()
        titles = self.get('/api/data')['translation']['titles']
        self.assertEqual([(x['case_key'], x['suite']) for x in titles],
                         [('K-003', ''), ('K-002', 'Manager Area / Integration Settings'), ('K-001', 'Member Area / Verification')])
        self.post('/api/qase/import', self.body(groups={}))
        q = self.wait_import(); self.assertEqual(q['state'], 'done', q)
        su = {x['title']: x for x in self.qase.suites}
        feat = su['45957 | Compromised accounts']
        self.assertEqual(su['Manager Area']['parent_id'], feat['id']); self.assertEqual(su['Member Area']['parent_id'], feat['id'])
        self.assertEqual(su['Integration Settings']['parent_id'], su['Manager Area']['id'])
        self.assertEqual(su['Verification']['parent_id'], su['Member Area']['id'])
        self.assertLess(su['Manager Area']['id'], su['Member Area']['id'])  # Manager Area создаётся раньше Member Area
        by_key = {x['case_key']: x for x in q['cases']}
        case = {c['id']: c for c in self.qase.cases}
        self.assertEqual(case[by_key['K-002']['qase_id']]['suite_id'], su['Integration Settings']['id'])
        self.assertIn('15', case[by_key['K-002']['qase_id']]['title'])  # ключ и кейс не перепутаны при переупорядочивании
        self.assertEqual(case[by_key['K-001']['qase_id']]['suite_id'], su['Verification']['id'])
        self.assertEqual(case[by_key['K-003']['qase_id']]['suite_id'], feat['id'])
        self.assertEqual(by_key['K-001']['suite'], 'Member Area / Verification')


class TestQaseCasePayload(unittest.TestCase):
    """case_payload: Automation status всегда Manual (isManual 0); Platform пропускается в проекте без этого поля."""
    def test_payload(self):
        sys.path.insert(0, str(Path(__file__).resolve().parents[1])); import qase_import as QI
        maps = {'priority': {'high': 1}, 'isManual': {'manual': 0, 'automated': 1}}
        kind = {'id': 3, 'options': {'Checklist': 2}}; plat = {'id': 4, 'options': {'All (Web + Mobile)': 1, 'Web': 2, 'Mobile': 3}}
        c = {'title': 'T', 'priority': 'high', 'automation': 'is-not-automated',
             'custom_fields': [{'title': 'Case Kind', 'value': ['Checklist']}, {'title': 'Platform', 'value': ['Web']}]}
        b = QI.case_payload(c, maps, {'Case Kind': kind, 'Platform': plat}, 7)
        self.assertEqual((b['isManual'], b['custom_field'], b['suite_id']), (0, {'3': '2', '4': '2'}, 7))
        self.assertEqual(QI.case_payload(c, maps, {'Case Kind': kind, 'Platform': None}, 7)['custom_field'], {'3': '2'})
        self.assertEqual(QI.case_payload(dict(c, automation='automated'), maps, {'Case Kind': kind}, 7)['isManual'], 0)  # всегда Manual
        with self.assertRaises(QI.QaseError): QI.case_payload(c, maps, {'Case Kind': None, 'Platform': plat}, 7)
        bad = dict(c, custom_fields=[{'title': 'Case Kind', 'value': ['Checklist']}, {'title': 'Platform', 'value': ['iOS']}])
        with self.assertRaises(QI.QaseError): QI.case_payload(bad, maps, {'Case Kind': kind, 'Platform': plat}, 7)


class TestQaseImportRootMissing(TestQaseImport):
    qase_suites = []

    test_projects_hide_demo_and_automation = test_requires_translation_and_confirmation = None
    test_full_import_structure_fields_and_no_duplicates = test_unknown_value_blocks_before_any_write = None

    def test_root_folder_is_created(self):
        self.translated(); self.post('/api/qase/import', self.body(project='ST', groups={}))
        self.assertEqual(self.wait_import()['state'], 'done')
        root = [x for x in self.qase.suites if x['title'] == 'Feature Testing — In Progress']
        self.assertEqual(len(root), 1); self.assertIsNone(root[0]['parent_id'])
        self.assertEqual({c['project'] for c in self.qase.cases}, {'ST'})


class TestQaseImportResume(TestQaseImport):
    fail_case_at = 1

    test_projects_hide_demo_and_automation = test_requires_translation_and_confirmation = None
    test_full_import_structure_fields_and_no_duplicates = test_unknown_value_blocks_before_any_write = None

    def test_failed_import_resumes_without_duplicates(self):
        self.translated(); self.post('/api/qase/import', self.body())
        q = self.wait_import(); self.assertEqual(q['state'], 'failed'); self.assertEqual(len(q['cases']), 1)
        s, j = self.post('/api/qase/import', self.body(project='ST'), ok=False); self.assertEqual(s, 409)
        self.post('/api/qase/import', self.body())
        q = self.wait_import(); self.assertEqual(q['state'], 'done'); self.assertEqual(len(self.qase.cases), 3)
        self.assertEqual(len([x for x in self.qase.suites if x['title'] == '45957 | Compromised accounts']), 1)


class TestQaseImportNoToken(TestQaseImport):
    token = ''

    test_projects_hide_demo_and_automation = test_requires_translation_and_confirmation = None
    test_full_import_structure_fields_and_no_duplicates = test_unknown_value_blocks_before_any_write = None

    def test_missing_token_is_explained(self):
        s, _, b = self.raw('/api/qase/projects'); self.assertEqual(s, 502); self.assertIn('QASE_API_TOKEN', b.decode())
        self.translated()
        s, j = self.post('/api/qase/import', self.body(), ok=False); self.assertEqual(s, 409); self.assertIn('QASE_API_TOKEN', j['error'])
        self.assertEqual(self.qase.requests, [])


class TestQaseFieldsEditing(ServerCase):
    """Поля Qase (Status / Priority / Type / Layer / Case Kind; Automation всегда Manual) и теги меняются QA при ревью и доходят до Qase JSON."""
    cases = [make_case('K-001', 'BA1-AC-1: L1'), make_case('K-002', 'US2-AC-01: L2')]

    def qase_cases(self, doc):
        out = []
        def walk(ss):
            for x in ss: out.extend(x['cases']); walk(x['suites'])
        walk(doc['suites']); return out

    def test_fields_reference_in_data(self):
        f = self.get('/api/data')['fields']
        self.assertEqual([o['label'] for o in f['options']['status']], ['Actual', 'Draft', 'Deprecated', 'AI reviewed'])
        self.assertEqual([o['label'] for o in f['options']['layer']], ['Not set', 'E2E', 'Functional', 'API Integration', 'API', 'Contract', 'Unit'])
        self.assertEqual([o['label'] for o in f['options']['case_kind']], ['Test case', 'Checklist'])
        self.assertEqual(f['case_kind']['id'], 3); self.assertEqual(f['layer_tags']['contract'], 'Contract')

    def test_edited_fields_and_tags_reach_qase_json(self):
        c = self.get('/api/data')['draft']['cases'][0]
        c.update(status='deprecated', priority='undefined', type='other', layer='contract', automation='automated',
                 custom_fields=[{'id': 3, 'internal_id': 3, 'title': 'Case Kind', 'type': 3, 'value': ['Test case']}],
                 tags=['Extended', 'Contract', '46000', 'Feature', 'Mobile'])
        self.post('/api/save', {'index': 0, 'case': c})
        self.post('/api/decision', {'index': 0, 'status': 'approved', 'comment': ''})
        _, j = self.post('/api/export_qase', {})
        self.assertTrue(j['ok'], j)
        self.assertTrue(any('не подтверждён' in w for w in j['warnings']), j['warnings'])  # непроверенные slug — WARN, не ошибка
        s, _, b = self.raw('/api/export/download'); self.assertEqual(s, 200)
        q = self.qase_cases(json.loads(b))[0]
        self.assertEqual((q['status'], q['priority'], q['type'], q['layer'], q['automation']), ('deprecated', 'undefined', 'other', 'contract', 'is-not-automated'))  # Automation всегда Manual
        self.assertEqual([f['value'] for f in q['custom_fields'] if f['id'] == 3], [['Test case']])  # выбор QA не перезаписан на Checklist
        self.assertEqual(q['tags'], ['Extended', 'Contract', '46000', 'Feature', 'Mobile'])

    def test_value_outside_list_blocks_export(self):
        c = self.get('/api/data')['draft']['cases'][0]; c['status'] = 'ready'
        self.post('/api/save', {'index': 0, 'case': c}); self.post('/api/decision', {'index': 0, 'status': 'approved', 'comment': ''})
        s, j = self.post('/api/export_qase', {}, ok=False)
        self.assertEqual(s, 422); self.assertTrue(any("invalid status='ready'" in e for e in j['errors']), j['errors'])


class TestServerManagement(ServerCase):
    def test_static_whitelist(self):
        for name in ('app.js', 'app.css', 'logic.js'):
            s, h, b = self.raw('/static/' + name); self.assertEqual(s, 200, name); self.assertTrue(b)
            self.assertEqual(h.get('X-Content-Type-Options'), 'nosniff')
        for bad in ('/static/../server.py', '/static/%2e%2e/server.py', '/static/index.html', '/static/'):
            self.assertEqual(self.raw(bad)[0], 404, bad)
        s, _, b = self.raw('/'); self.assertEqual(s, 200); self.assertIn(b'/static/app.js', b)

    def test_pause_keeps_decisions_and_shutdown_stops(self):
        self.post('/api/decision', {'index': 0, 'status': 'approved', 'comment': ''})
        before = self.read('output/review_state.json')
        _, j = self.post('/api/pause', {'index': 1})
        self.assertEqual(j['session']['status'], 'paused'); self.assertEqual(j['session']['last_case_key'], 'K-002')
        self.assertEqual(j['session']['counts'], {'approved': 1, 'needs_fix': 0, 'pending': 2})
        self.assertEqual(self.read('output/review_state.json'), before)
        self.post('/api/shutdown', {})
        self.proc.wait(5); self.assertIsNotNone(self.proc.poll())

    def test_stop_standby_then_start_keeps_data(self):
        self.post('/api/decision', {'index': 0, 'status': 'approved', 'comment': 'ok'})
        self.post('/api/comment', {'index': 1, 'comment': 'до остановки'})
        before = self.read('output/review_state.json')
        _, j = self.post('/api/stop', {})
        self.assertTrue(j['standby']); self.assertIn('python3 review/server.py', j['start_cmd'])
        self.assertTrue(self.get('/api/status')['standby'])
        s, _, _ = self.raw('/api/data'); self.assertEqual(s, 503)                 # данные недоступны в ожидании
        s, _ = self.post('/api/comment', {'index': 1, 'comment': 'x'}, ok=False); self.assertEqual(s, 503)
        self.assertEqual(self.raw('/')[0], 200); self.assertEqual(self.raw('/static/app.js')[0], 200)  # страница с кнопкой Start грузится
        self.assertIsNone(self.proc.poll())                                         # процесс жив
        self.assertEqual(self.read('output/review_state.json'), before)             # ничего не изменилось
        self.post('/api/start', {})
        self.assertFalse(self.get('/api/status')['standby'])
        d = self.get('/api/data')['state']['reviews']
        self.assertEqual((d['0']['status'], d['1']['comment']), ('approved', 'до остановки'))

    def test_restart_comes_back(self):
        t0 = self.get('/api/status')['started_at']
        time.sleep(1.1)
        self.post('/api/restart', {})
        time.sleep(0.5); st = self.wait_up()
        self.assertGreater(st['started_at'], t0)
        self.assertIsNone(self.proc.poll())

    def test_status_ping_is_not_activity(self):
        st = self.get('/api/status'); self.assertEqual(st['idle_timeout_s'], 1800)
        self.post('/api/ping', {'active': False})
        self.assertLessEqual(self.get('/api/status')['remaining_s'], st['remaining_s'])


class TestIdleShutdown(ServerCase):
    idle_min = '0.05'  # 3 с

    def test_standby_exits_after_idle_timeout(self):
        self.post('/api/stop', {})
        self.post('/api/ping', {'active': True})  # действия в ожидании не продлевают работу
        self.proc.wait(10); self.assertIsNotNone(self.proc.poll())

    def test_idle_warning_and_stop(self):
        st = self.get('/api/status'); self.assertTrue(st['warning'])  # timeout < 5 мин → сразу предупреждение
        self.proc.wait(10); self.assertIsNotNone(self.proc.poll())
        self.assertIn('бездействия', self.proc.stdout.read())


class TestLargeAndEmpty(ServerCase):
    cases = [make_case(f'BIG-{i:03d}', f'US2-AC-01: L{i}', title=('Очень длинное название кейса / very long English title ' * 4) + str(i)) for i in range(150)]

    def test_many_cases(self):
        t = time.time(); d = self.get('/api/data'); dt = time.time() - t
        self.assertEqual(len(d['draft']['cases']), 150); self.assertLess(dt, 3)
        self.assertEqual(len(next(e for e in d['coverage']['items'] if e['id'] == 'US2-AC-01')['cases']), 150)


class TestEmpty(ServerCase):
    cases = []

    def test_empty_data(self):
        (self.tmp / 'work/ac.json').unlink()
        d = self.get('/api/data')
        self.assertEqual(d['draft']['cases'], []); self.assertEqual(d['coverage']['total'], 0); self.assertEqual(d['coverage']['items'], [])


class TestFeatureWorkspaces(ServerCase):
    def test_create_switch_and_keep_legacy_data_isolated(self):
        legacy = self.get('/api/data')
        self.assertEqual(legacy['active_job'], 'legacy')
        self.assertEqual(len(legacy['draft']['cases']), 3)
        legacy_row = next(j for j in legacy['jobs'] if j['id'] == 'legacy')
        self.assertEqual((legacy_row['approved'], legacy_row['needs_fix'], legacy_row['pending']), (0, 0, 3))

        _, created = self.post('/api/job_create', {'id': 'PAYMENTS-482', 'title': 'Payments retry'})
        self.assertEqual(created['active_job'], 'PAYMENTS-482')
        feature = self.get('/api/data')
        self.assertEqual(feature['draft']['project'], 'Payments retry')
        self.assertEqual(feature['draft']['cases'], [])
        self.assertTrue((self.tmp / 'jobs/PAYMENTS-482/work/discrepancies.json').exists())

        self.post('/api/job_select', {'id': 'legacy'})
        restored = self.get('/api/data')
        self.assertEqual(restored['active_job'], 'legacy')
        self.assertEqual(len(restored['draft']['cases']), 3)
        self.assertIn('PAYMENTS-482', {j['id'] for j in restored['jobs']})

    def test_jobs_listed_newest_first_legacy_last(self):
        for jid in ('OLD-1', 'NEW-1'): self.post('/api/job_create', {'id': jid, 'title': jid})
        idx = self.read('jobs/index.json'); idx['jobs']['OLD-1']['created_at'] = '2020-01-01T00:00:00'
        (self.tmp / 'jobs/index.json').write_text(json.dumps(idx), encoding='utf-8')
        ids = [j['id'] for j in self.get('/api/data')['jobs']]
        self.assertEqual(ids, ['NEW-1', 'OLD-1', 'legacy'])

    def test_delete_moves_feature_to_trash_and_keeps_legacy(self):
        self.post('/api/job_create', {'id': 'DEL-1', 'title': 'To delete'})  # активная фича
        _, r = self.post('/api/job_delete', {'id': 'DEL-1'})
        self.assertEqual(r['active_job'], 'legacy')
        self.assertNotIn('DEL-1', {j['id'] for j in r['jobs']})
        self.assertFalse((self.tmp / 'jobs/DEL-1').exists())
        trash = self.tmp / r['trash']
        self.assertTrue((trash / 'output/draft/cases.json').exists())  # ничего не стёрто
        self.assertNotIn('DEL-1', self.read('jobs/index.json')['jobs'])
        self.assertEqual(len(self.get('/api/data')['draft']['cases']), 3)  # legacy-данные на месте
        for bad in ('legacy', '../x', 'NOPE-1'):
            s, j = self.post('/api/job_delete', {'id': bad}, ok=False)
            self.assertEqual(s, 400, (bad, j))


class TestRealDataRegression(unittest.TestCase):
    """Регрессия расследования 0/38: на реальных данных проекта (если есть) покрытие считается по полным ID."""
    def test_real_project_coverage(self):
        if not (PROJECT / 'work/ac.json').exists() or not (PROJECT / 'output/draft/cases.json').exists():
            self.skipTest('нет реальных данных')
        sys.path.insert(0, str(PROJECT / 'review'))
        import server
        draft = server.load(server.DRAFT, {}); ac = server.load(PROJECT / 'work/ac.json', {})
        cv = server.coverage(draft, {}, {})
        refs = {a for c in draft.get('cases', []) for a in server.ac_refs(c.get('source_ref'))}
        known = {i['id'] for i in ac.get('items', [])}
        self.assertEqual(cv['summary']['covered'], len(refs & known))
        if refs & known: self.assertGreater(cv['summary']['covered'], 0)


if __name__ == '__main__':
    unittest.main()
