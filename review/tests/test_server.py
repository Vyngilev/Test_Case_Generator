#!/usr/bin/env python3
"""Тесты review/server.py (stdlib unittest, без внешних пакетов).

Каждый тест поднимает сервер на временной копии проекта (review/, scripts/, qa_config.json) с собственными данными,
поэтому реальные output/ и work/ не меняются.

  python3 -m unittest discover -s review/tests -v
"""
import hashlib, json, os, re, shutil, socket, subprocess, sys, tempfile, time, unittest, urllib.request, urllib.error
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

    def api_headers(self, path, body=None):
        """Заголовки, которые шлёт Dashboard: CSRF-токен (POST) и ID текущей фичи — если запрос сам не указал фичу.
        Токен читается при каждом вызове: после /api/restart или повторного start() он может смениться."""
        h = {'Content-Type': 'application/json'}
        if body is None and '/download' not in path: return h
        info = json.loads(urllib.request.urlopen(f'http://127.0.0.1:{self.port}/api/csrf', timeout=5).read())
        if body is not None: h['X-QA-CSRF'] = info['token']
        if not (isinstance(body, dict) and 'job' in body): h['X-QA-Job'] = info['active_job']
        return h

    def raw(self, path, body=None):
        req = urllib.request.Request(f'http://127.0.0.1:{self.port}{path}', data=None if body is None else json.dumps(body).encode(),
                                     method='GET' if body is None else 'POST', headers=self.api_headers(path, body))
        try:
            with urllib.request.urlopen(req, timeout=5) as r: return r.status, r.headers, r.read()
        except urllib.error.HTTPError as e: return e.code, e.headers, e.read()

    def get(self, path):
        s, _, b = self.raw(path); assert s == 200, (s, b); return json.loads(b)

    def post(self, path, body, ok=True):
        s, _, b = self.raw(path, body); j = json.loads(b)
        if ok: self.assertEqual(s, 200, j)
        return s, j


class TestRequirements(ServerCase):
    """requirements: AC из ac.json для Requirements Review, Evidence и шапки — без расчёта покрытия."""
    def test_lean_requirements_payload(self):
        d = self.get('/api/data'); self.assertNotIn('coverage', d)
        rq = d['requirements']; by = {e['id']: e for e in rq['items']}
        self.assertEqual(set(rq), {'source', 'items'}); self.assertEqual(len(rq['items']), 4)
        self.assertEqual(set(by['US2-AC-01']), {'id', 'story', 'lines', 'kind', 'quote', 'reason', 'conflict'})
        self.assertEqual(by['BA1-AC-1']['story'], 'BA-1'); self.assertEqual(by['US2-AC-01']['story'], 'US-2')
        self.assertTrue(by['US2-AC-03']['conflict']); self.assertFalse(by['US2-AC-02']['conflict'])
        self.assertIn('Вне scope', by['US2-AC-02']['reason'])

    def test_source_coverage_from_registry(self):
        self.assertEqual(self.get('/api/data')['source_coverage'], [], 'no registry → empty list')
        self.write('work/source_registry.json', {'story': 'US-2', 'sources': [
            {'id': 'S01', 'ref': 'azure_work_item:2', 'type': 'azure_work_item', 'status': 'READ', 'relevance': 'relevant', 'note': '', 'blocks': None, 'depth': 0, 'found_in': [{'file': 'x'}]},
            {'id': 'S04', 'ref': 'https://www.figma.com/design/x', 'type': 'figma_design', 'status': 'SOURCE_UNAVAILABLE', 'relevance': 'relevant', 'note': 'QA: не влияет на AC', 'blocks': ['NONE'], 'depth': 0},
            'bad row']})
        cov = self.get('/api/data')['source_coverage']
        self.assertEqual([s['id'] for s in cov], ['S01', 'S04'])
        self.assertEqual(set(cov[0]), {'id', 'type', 'ref', 'status', 'relevance', 'note', 'blocks', 'depth'}, 'found_in and other internals are not sent')
        self.assertEqual(cov[1]['blocks'], ['NONE'])
        self.write('work/source_registry.json', ['not', 'a', 'dict'])
        self.assertEqual(self.get('/api/data')['source_coverage'], [])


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


class TestRequirementsResolution(ServerCase):
    """Requirements Review V2, Stage 2: Agreed Implementation → Resolved, версии, история, test_update, Human Approval Gate.
    Тест-кейсы на этом этапе не меняются."""
    def setUp(self):
        super().setUp()
        self.write('work/discrepancies.json', {'schema_version': 2, 'items': [
            {'id': 'REQ-001', 'type': 'discrepancy', 'title': 'Переход после сброса пароля', 'question': 'Какой экран показать после сброса пароля?',
             'severity': 'major', 'status': 'new', 'owner_roles': ['BA'], 'affected_requirements': ['US2-AC-01'], 'affected_test_cases': [],
             'sources': [{'type': 'wiki', 'title': 'Reset', 'reference': 'W2-5', 'quote': 'Main Dashboard через 5 секунд', 'values': ['5 секунд']},
                         {'type': 'figma', 'title': 'Set Password', 'reference': 'M1-14', 'visual_description': 'Sign In, таймер 00:10'}]},
            {'id': 'REQ-OLD', 'type': 'ambiguity', 'question': 'Старое решение до V2', 'severity': 'minor', 'status': 'resolved', 'decision': 'Так', 'sources': []}]})

    def issue(self, iid='REQ-001'):
        return next(x for x in self.read('work/discrepancies.json')['items'] if x['id'] == iid)

    def resolve(self, decision='После сброса — Sign In через 10 секунд', ok=True, **kw):
        return self.post('/api/requirements_resolution', dict(id='REQ-001', decision=decision, **kw), ok=ok)

    def test_save_resolution_marks_resolved_with_version_and_pending_update(self):
        before_cases = (self.tmp / 'output/draft/cases.json').read_bytes()
        self.assertFalse(self.get('/api/data')['requirements_gate']['blocked'])  # старое решение без test_update не блокирует
        _, j = self.resolve(decision='Строка 1\nСтрока 2', decision_ref='https://dev.azure.com/x#c1')
        x = self.issue()
        self.assertEqual((x['status'], x['decision'], x['decision_ref'], x['decision_version'], x['decided_by']),
                         ('resolved', 'Строка 1\nСтрока 2', 'https://dev.azure.com/x#c1', 1, 'QA'))
        self.assertEqual((x['test_update']['state'], x['test_update']['decision_version']), ('not_started', 1))
        self.assertTrue(x['decided_at']); self.assertEqual(j['issue']['id'], 'REQ-001')
        self.assertEqual(x['history'][-1]['changes']['decision'], {'from': None, 'to': 'Строка 1\nСтрока 2'})
        self.assertEqual((self.tmp / 'output/draft/cases.json').read_bytes(), before_cases)  # кейсы не меняются
        self.assertIsNone(self.read('output/review_state.json'))
        self.assertTrue(self.get('/api/data')['requirements_gate']['blocked'])

    def test_empty_or_whitespace_resolution_rejected(self):
        before = self.read('work/discrepancies.json')
        for d in ('', '   \n\t ', None):
            s, j = self.resolve(decision=d, ok=False); self.assertEqual(s, 400); self.assertIn('empty', j['error'])
        self.assertEqual(self.read('work/discrepancies.json'), before)

    def test_reference_is_optional(self):
        self.resolve()
        self.assertIsNone(self.issue()['decision_ref'])

    def test_edit_resolution_bumps_version_keeps_history(self):
        self.resolve(decision='Sign In через 10 секунд', decision_ref='chat/1')
        self.post('/api/requirements_test_update', {'id': 'REQ-001', 'state': 'no_changes', 'confirm': True})
        self.resolve(decision='Sign In через 10 секунд', decision_ref='chat/2', expected_version=1)  # только ссылка — версия та же
        x = self.issue(); self.assertEqual((x['decision_version'], x['decision_ref'], x['test_update']['state']), (1, 'chat/2', 'no_changes'))
        self.resolve(decision='Sign In через 15 секунд', expected_version=1)
        x = self.issue()
        self.assertEqual((x['decision_version'], x['test_update']['state'], x['test_update']['decision_version']), (2, 'not_started', 2))
        decs = [h['changes']['decision'] for h in x['history'] if 'decision' in h['changes']]
        self.assertEqual(decs[-1], {'from': 'Sign In через 10 секунд', 'to': 'Sign In через 15 секунд'})
        s, j = self.resolve(decision='Другое', expected_version=1, ok=False)  # устаревшая вкладка
        self.assertEqual(s, 409); self.assertEqual(self.issue()['decision'], 'Sign In через 15 секунд')

    def test_resolution_survives_server_restart(self):
        self.resolve(decision_ref='chat/1')
        self.proc.terminate(); self.proc.wait(5); self.proc.stdout.close(); self.start()
        x = next(i for i in self.get('/api/data')['discrepancies']['items'] if i['id'] == 'REQ-001')
        self.assertEqual((x['status'], x['decision_ref'], x['decision_version']), ('resolved', 'chat/1', 1))

    def test_saving_resolution_clears_needs_reconfirmation(self):
        doc = self.read('work/discrepancies.json'); doc['items'][0].update(status='resolved', decision='A', decision_version=1, needs_reconfirmation=True,
                                                                         test_update={'state': 'no_changes'})
        self.write('work/discrepancies.json', doc)
        self.resolve(decision='A', expected_version=1)  # тот же текст: переподтверждено, версия та же
        x = self.issue(); self.assertEqual((x['needs_reconfirmation'], x['decision_version']), (False, 1))

    def test_client_cannot_spoof_update_state(self):
        self.resolve()
        x = self.issue(); x['test_update'] = {'state': 'updated'}; x['decision_version'] = 99
        self.post('/api/requirements_issue', {'issue': x})
        y = self.issue(); self.assertEqual((y['test_update']['state'], y['decision_version']), ('not_started', 1))

    def test_no_changes_mark_rules(self):
        s, _ = self.post('/api/requirements_test_update', {'id': 'REQ-001', 'state': 'no_changes', 'confirm': True}, ok=False); self.assertEqual(s, 409)
        self.resolve()
        s, _ = self.post('/api/requirements_test_update', {'id': 'REQ-001', 'state': 'updated'}, ok=False); self.assertEqual(s, 400)
        self.post('/api/requirements_test_update', {'id': 'REQ-001', 'state': 'no_changes', 'confirm': True})
        x = self.issue(); self.assertEqual((x['test_update']['state'], x['test_update']['by']), ('no_changes', 'QA'))
        self.assertFalse(self.get('/api/data')['requirements_gate']['blocked'])

    def test_unknown_or_legacy_question_cannot_be_resolved_here(self):
        s, j = self.post('/api/requirements_resolution', {'id': 'C6', 'decision': 'X'}, ok=False)
        self.assertEqual(s, 404); self.assertIn('Legacy', j['error'])

    def test_human_approval_gate_blocks_every_export_path(self):
        self.post('/api/decision', {'index': 0, 'status': 'approved', 'comment': ''})
        self.post('/api/export_qase', {})  # до решения JSON собирается
        self.assertEqual(self.raw('/api/export/download')[0], 200)
        self.resolve()
        s, j = self.post('/api/export_qase', {}, ok=False); self.assertEqual(s, 422); self.assertIn('Requirements Review', ' '.join(j['errors']))
        s, j = self.post('/api/export', {}, ok=False); self.assertEqual(s, 409); self.assertIn('REQ-001', j['error'])
        self.assertEqual(self.raw('/api/export/download')[0], 409)
        self.assertEqual(self.raw('/api/translate/download')[0], 409)
        s, j = self.post('/api/translate', {}, ok=False); self.assertEqual(s, 409); self.assertIn('Requirements Review', j['error'])
        s, j = self.post('/api/qase/import', {'confirm': True, 'project': 'VALETAX', 'feature_title': '1 | F'}, ok=False)
        self.assertEqual(s, 409); self.assertIn('Requirements Review', j['error'])
        self.assertIsNone(self.read('output/approved/translate_meta.json')); self.assertIsNone(self.read('output/approved/qase_import.json'))
        self.post('/api/requirements_test_update', {'id': 'REQ-001', 'state': 'no_changes', 'confirm': True})
        _, j = self.post('/api/export_qase', {}); self.assertTrue(j['ok'])

    def test_rerun_of_analysis_keeps_resolution(self):
        self.resolve(decision_ref='chat/1')
        run = self.tmp / 'run.json'
        run.write_text(json.dumps({'items': [{'type': 'discrepancy', 'title': 'Переход после сброса пароля', 'severity': 'minor', 'status': 'new',
            'question': 'Какой экран показать клиенту после успешного сброса пароля?', 'affected_requirements': ['US2-AC-01'],
            'sources': [{'type': 'wiki', 'title': 'Reset', 'reference': 'W2-5', 'quote': '«Main Dashboard» через 5 секунд!'},
                        {'type': 'figma', 'title': 'Set Password', 'reference': 'M1-14', 'visual_description': 'Sign In,  таймер 00:10'}]}]}), encoding='utf-8')
        r = subprocess.run([sys.executable, str(self.tmp / 'scripts/requirements_review.py'), '--input', str(run)], capture_output=True, text=True, cwd=self.tmp)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        x = self.issue()  # тот же вопрос: решение, версия и test_update сохранены; правка форматирования — без переподтверждения
        self.assertEqual((x['status'], x['decision_ref'], x['decision_version'], x['test_update']['state'], x['severity'], x.get('needs_reconfirmation')),
                         ('resolved', 'chat/1', 1, 'not_started', 'major', None))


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
            def do_PATCH(self): self.handle_any('PATCH')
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
        if path.startswith('/v1/case/') and method == 'GET':  # поиск кейсов папки (защита от дублей при продолжении импорта)
            sid = int(q['suite_id']) if q.get('suite_id') else None
            hits = [{'id': c['id'], 'title': c['title'], 'description': c.get('description'), 'suite_id': c.get('suite_id'), 'steps': c.get('steps') or []}
                    for c in self.cases if sid is None or c.get('suite_id') == sid]
            off, lim = int(q.get('offset', 0)), min(int(q.get('limit', 10)), 100)
            return ok({'total': len(hits), 'filtered': len(hits), 'count': len(hits[off:off + lim]), 'entities': hits[off:off + lim]})
        if path.startswith('/v1/case/') and method == 'POST':
            im = body.get('isManual', 1); im_s = None if isinstance(im, bool) else str(im)
            if im_s not in ('0', '1'):  # как реальный Qase: JSON true/false отклоняется (422 при импорте 2026-12-08) …
                return h.send({'status': False, 'errorMessage': 'The selected field value is invalid. Allowed values: 0, 1.'}, 422)
            body = dict(body, isManual=im_s == '1')  # … а хранится boolean: 0 → false = Automated (баг до 2026-12-08)
            if self.fail_case_at is not None and len(self.cases) == self.fail_case_at:
                self.fail_case_at = None; return h.send({'status': False, 'errorMessage': 'Temporary failure'}, 500)
            self.next_id += 1; self.cases.append({'id': self.next_id, 'project': path.split('/')[3], **body}); return ok({'id': self.next_id})
        if path.startswith('/v1/case/') and method == 'PATCH':  # Update test case: PATCH /case/{code}/{id}
            cid = int(path.split('/')[4]); hit = next((c for c in self.cases if c['id'] == cid), None)
            if hit is None: return h.send({'status': False, 'errorMessage': 'Test case not found'}, 404)
            hit.update(dict(body, isManual=str(body.get('isManual', 1)) == '1')); return ok({'id': cid})
        return h.send({'status': False, 'errorMessage': 'not found'}, 404)

    def writes(self): return [r for r in self.requests if r[0] in ('POST', 'PATCH')]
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
        self.assertEqual(c['custom_field'], {'3': '2', '4': '3'}); self.assertIs(c['isManual'], True)  # Platform Mobile → 3; в Qase сохраняется Manual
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

    def edit_and_retranslate(self, i, title):
        c = self.get('/api/data')['draft']['cases'][i]; c['title'] = title
        self.post('/api/save', {'index': i, 'case': c})
        q = self.get('/api/data')['qase_import']; self.assertEqual(q['state'], 'changed'); self.assertEqual(q['changed_keys'], [c['case_key']])
        self.translated()

    def test_reimport_replaces_changed_cases_in_place(self):
        if self.token != 'test-token' or self.fail_case_at is not None: self.skipTest('base Qase setup only')
        self.translated(); self.post('/api/qase/import', self.body()); q = self.wait_import()
        ids = {x['case_key']: x['qase_id'] for x in q['cases']}; n = len(self.qase.cases)
        self.edit_and_retranslate(0, 'Изменённый заголовок кейса 1')
        s, j = self.post('/api/qase/import', self.body(project='ST'), ok=False); self.assertEqual(s, 409)  # только тот же проект и папка
        before = len(self.qase.writes())
        self.post('/api/qase/import', self.body()); q = self.wait_import(); self.assertEqual(q['state'], 'done', q)
        sent = self.qase.writes()[before:]
        self.assertEqual([(r[0], r[1]) for r in sent], [('PATCH', '/v1/case/VALETAX/' + str(ids['K-001']))])  # только изменённый кейс
        self.assertEqual(len(self.qase.cases), n)  # дубликаты не созданы
        self.assertEqual({x['case_key']: x['qase_id'] for x in q['cases']}, ids)
        self.assertEqual((q['changed_keys'], q['last_run']), ([], {'created': 0, 'updated': 1, 'replace': True}))
        self.assertIs(next(c for c in self.qase.cases if c['id'] == ids['K-001'])['isManual'], True)

    def test_reimport_without_replace_creates_new_case(self):
        if self.token != 'test-token' or self.fail_case_at is not None: self.skipTest('base Qase setup only')
        self.translated(); self.post('/api/qase/import', self.body()); q = self.wait_import()
        old = next(x['qase_id'] for x in q['cases'] if x['case_key'] == 'K-002'); n = len(self.qase.cases)
        self.edit_and_retranslate(1, 'Изменённый заголовок кейса 2')
        self.post('/api/qase/import', self.body(replace=False)); q = self.wait_import(); self.assertEqual(q['state'], 'done', q)
        self.assertEqual(len(self.qase.cases), n + 1)
        row = next(x for x in q['cases'] if x['case_key'] == 'K-002')
        self.assertNotEqual(row['qase_id'], old); self.assertEqual(row['previous_qase_ids'], [old])
        self.assertFalse(any(r[0] == 'PATCH' for r in self.qase.requests))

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
    """case_payload: Automation status — Manual по умолчанию (isManual = 1), Automated по выбору QA (0); true → 422; Platform пропускается в проекте без этого поля."""
    def test_payload(self):
        sys.path.insert(0, str(Path(__file__).resolve().parents[1])); import qase_import as QI
        maps = {'priority': {'high': 1}, 'isManual': {'manual': 0, 'automated': 1}}
        kind = {'id': 3, 'options': {'Checklist': 2}}; plat = {'id': 4, 'options': {'All (Web + Mobile)': 1, 'Web': 2, 'Mobile': 3}}
        c = {'title': 'T', 'priority': 'high', 'automation': 'is-not-automated',
             'custom_fields': [{'title': 'Case Kind', 'value': ['Checklist']}, {'title': 'Platform', 'value': ['Web']}]}
        b = QI.case_payload(c, maps, {'Case Kind': kind, 'Platform': plat}, 7)
        self.assertEqual((b['isManual'], b['custom_field'], b['suite_id']), (1, {'3': '2', '4': '2'}, 7))
        self.assertIs(type(b['isManual']), int)  # 1, не true (Qase → 422) и не 0 (Qase хранит как false → Automated)
        self.assertNotIn('isToBeAutomated', b)
        self.assertEqual(QI.case_payload(c, maps, {'Case Kind': kind, 'Platform': None}, 7)['custom_field'], {'3': '2'})
        self.assertEqual(QI.case_payload(dict(c, automation='automated'), maps, {'Case Kind': kind}, 7)['isManual'], 0)  # выбор QA: Automated
        self.assertEqual(QI.case_payload({k: v for k, v in c.items() if k != 'automation'}, maps, {'Case Kind': kind}, 7)['isManual'], 1)  # по умолчанию Manual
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
        self.assertEqual((q['status'], q['priority'], q['type'], q['layer'], q['automation']), ('deprecated', 'undefined', 'other', 'contract', 'automated'))  # выбор QA Automated доходит до Qase JSON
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


class TestEmpty(ServerCase):
    cases = []

    def test_empty_data(self):
        (self.tmp / 'work/ac.json').unlink()
        d = self.get('/api/data')
        self.assertEqual(d['draft']['cases'], []); self.assertEqual(d['requirements']['items'], [])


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


if __name__ == '__main__':
    unittest.main()


# ---------------- Requirements Review V2, Stage 3: Apply & Update Test Cases (BA Update) ----------------
# Подставной CLI: роль определяется по системному промпту (MODE: BA_UPDATE_GENERATOR / BA_UPDATE_REVIEWER); ответ — из файлов
# fake_gen.json / fake_rev.json во временном проекте (тест меняет их без перезапуска сервера); вход каждого вызова сохраняется в calls/.
FAKE_BA = r"""#!/usr/bin/env python3
import json, os, sys, time
from pathlib import Path
args = sys.argv[1:]
assert '-p' in args and args[args.index('--tools') + 1] == '' and '--strict-mcp-config' in args, args
system = args[args.index('--system-prompt') + 1]
d = Path(os.environ['FAKE_BA_DIR']); role = 'gen' if 'BA_UPDATE_GENERATOR' in system else 'rev' if 'BA_UPDATE_REVIEWER' in system else 'other'
(d / 'calls').mkdir(exist_ok=True); n = len(list((d / 'calls').iterdir()))
(d / 'calls' / f'{n:02d}_{role}.json').write_text(sys.stdin.read(), encoding='utf-8')
assert 'BA UPDATE' in system and 'QA_AGENT_RULES.md' in system, 'agent rules must be in the system prompt'
if role == 'gen' and (d / 'fake_sleep').exists(): time.sleep(float((d / 'fake_sleep').read_text()))
text = (d / f'fake_{role}.json').read_text(encoding='utf-8')
if text.lstrip().startswith('['):  # последовательность ответов: i-й вызов этой роли получает i-й ответ (последний — для остальных)
    seq = json.loads(text); i = len(list((d / 'calls').glob(f'*_{role}.json'))) - 1; text = json.dumps(seq[min(i, len(seq) - 1)], ensure_ascii=False)
print(json.dumps({'type': 'result', 'is_error': False, 'result': '```json\n' + text + '\n```'}))
"""

BA_STEPS = lambda tail: [['Открыть карточку клиента в Manager Area', '', 'Карточка клиента открыта'], ['Нажать Mark as compromised и подтвердить', '', tail],
                         ['Обновить страницу карточки', '', 'Статус Compromised сохраняется']]


def compact_case(key, ac, title, tail='Клиент помечен', **over):
    c = {'key': key, 'ac': ac, 'title': title, 'description': 'Пометить клиента в карточке. Ожидаемый результат: клиент помечен, статус сохраняется.',
         'preconditions': 'Клиент не помечен.', 'priority': 'high', 'level': 'smoke', 'layer': 'functional', 'tags': ['Фича'], 'open_questions': [],
         'steps': BA_STEPS(tail)}
    c.update(over); return c


class TestBaUpdate(ServerCase):
    """Apply & Update Test Cases: Generator → Python-проверки и lint → Reviewer → атомарная запись; AI подставной."""
    fail_at = None

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='qaws_ba_'))
        shutil.copytree(PROJECT / 'review', self.tmp / 'review', ignore=shutil.ignore_patterns('__pycache__', '_backup_*', '*.bak*', 'tests'))
        shutil.copytree(PROJECT / 'scripts', self.tmp / 'scripts', ignore=shutil.ignore_patterns('__pycache__'))
        shutil.copy(PROJECT / 'qa_config.json', self.tmp / 'qa_config.json'); shutil.copy(PROJECT / 'QA_AGENT_RULES.md', self.tmp / 'QA_AGENT_RULES.md')
        shutil.copytree(PROJECT / '.claude/agents', self.tmp / '.claude/agents')
        (self.tmp / 'work').mkdir(); (self.tmp / 'output/draft').mkdir(parents=True)
        self.write('work/ac.json', AC)
        # Реестр связанных источников обязателен по правилам (lint ERROR без него); экспорт теперь проверяет текущий lint.
        self.write('work/source_registry.json', {'story': 'BA-1', 'task_dir': 'requirements/BA-1', 'max_depth': 1, 'sources': []})
        self.write('work/cases_compact.json', {'work_item': '46000', 'platform': 'web', 'suite_path': ['Фича', 'Phase 1'], 'cases': [
            compact_case('QASE-101', ['BA1-AC-1'], 'Фича: пометить клиента с подтверждением'),
            compact_case('FEAT-MGR-002', ['US2-AC-01'], 'Фича: отменить пометку клиента', tail='Пометка снята'),
            compact_case('FEAT-MGR-003', ['US2-AC-01'], 'Фича: открыть историю пометок', tail='История пометок отображается', level='extended', priority='low')]})
        r = subprocess.run([sys.executable, 'scripts/build_qase.py'], cwd=self.tmp, capture_output=True, text=True); assert r.returncode == 0, r.stdout + r.stderr
        self.write('work/discrepancies.json', {'schema_version': 2, 'items': [
            {'id': 'REQ-001', 'type': 'ambiguity', 'title': 'Подтверждение пометки', 'question': 'Нужно ли подтверждение MFA при пометке клиента менеджером?',
             'severity': 'major', 'status': 'new', 'owner_roles': ['BA'], 'affected_requirements': ['BA1-AC-1'], 'affected_test_cases': [],
             'sources': [{'type': 'acceptance_criteria', 'title': 'BA-1', 'reference': 'BA1-AC-1', 'quote': 'Rule one'}]},
            {'id': 'REQ-002', 'type': 'missing_requirement', 'title': 'Язык письма', 'question': 'На каком языке отправляется письмо клиенту после пометки?',
             'severity': 'minor', 'status': 'new', 'owner_roles': ['BA'], 'affected_requirements': [], 'affected_test_cases': [],
             'sources': [{'type': 'acceptance_criteria', 'title': 'BA-1', 'reference': 'BA1-AC-1', 'quote': 'Rule one'}]}]})
        self.rev(); self.start()

    def extra_env(self):
        fake = self.tmp / 'fake_claude.py'; fake.write_text(FAKE_BA, encoding='utf-8'); fake.chmod(0o755)
        env = {'QA_CLAUDE_BIN': str(fake), 'FAKE_BA_DIR': str(self.tmp)}
        if self.fail_at: env['QA_BA_TEST_FAIL_AT'] = self.fail_at
        return env

    # --- helpers
    def gen(self, obj): (self.tmp / 'fake_gen.json').write_text(obj if isinstance(obj, str) else json.dumps(obj, ensure_ascii=False), encoding='utf-8')
    def rev(self, verdict='PASS', findings=()): (self.tmp / 'fake_rev.json').write_text(json.dumps({'verdict': verdict, 'summary': 'Проверено', 'findings': list(findings)}, ensure_ascii=False), encoding='utf-8')
    def calls(self, role=None): return sorted(p.name for p in (self.tmp / 'calls').glob('*.json') if role is None or p.name.endswith(f'_{role}.json')) if (self.tmp / 'calls').exists() else []
    def call_input(self, name): return json.loads((self.tmp / 'calls' / name).read_text(encoding='utf-8'))
    FILES = ('output/draft/cases.json', 'work/cases_compact.json', 'output/review_state.json', 'output/ba_updates.json', 'work/discrepancies.json')
    def snapshot(self, with_disc=False): return {f: (self.tmp / f).read_bytes() if (self.tmp / f).exists() else None for f in self.FILES if with_disc or f != 'work/discrepancies.json'}
    def issue(self, iid='REQ-001'): return next(x for x in self.read('work/discrepancies.json')['items'] if x['id'] == iid)
    def draft(self): return {c['case_key']: c for c in self.read('output/draft/cases.json')['cases']}
    def compact(self): return {c['key']: c for c in self.read('work/cases_compact.json')['cases']}

    def changed_case(self, key='QASE-101', tail='Клиент помечен только после ввода MFA-кода', **over):
        c = dict(self.compact()[key]); c['steps'] = BA_STEPS(tail); c.update(over); return c

    def gen_update(self, version=1, **over):
        g = {'decision_version': version, 'outcome': 'changes', 'rationale': 'Решение требует MFA при пометке.',
             'updated': [{'key': 'QASE-101', 'reason': 'Шаг пометки теперь с MFA', 'case': self.changed_case()}], 'created': [], 'remove_proposals': []}
        g.update(over); self.gen(g); return g

    def apply(self, iid='REQ-001', decision='Пометка клиента требует подтверждения MFA-кодом менеджера.', ok=True, **kw):
        body = dict(id=iid, **kw)
        if decision is not None: body['decision'] = decision
        return self.post('/api/requirements_apply', body, ok=ok)

    def wait(self, iid='REQ-001', timeout=40):
        end = time.time() + timeout
        while time.time() < end:
            d = self.get('/api/data'); x = next(i for i in d['discrepancies']['items'] if i['id'] == iid)
            if (x.get('test_update') or {}).get('state') != 'updating': return x['test_update']
            time.sleep(0.2)
        raise AssertionError('BA Update did not finish')

    def approve_all(self):
        for i in range(len(self.get('/api/data')['draft']['cases'])): self.post('/api/decision', {'index': i, 'status': 'approved', 'comment': 'ok' if i == 0 else ''})

    # --- tests
    def test_updates_linked_case_resets_only_its_approval_and_keeps_qase_id(self):
        self.approve_all(); before = self.draft(); self.gen_update()
        _, j = self.apply(decision_ref='chat/1')
        self.assertEqual(j['issue']['test_update']['state'], 'updating')
        tu = self.wait(); self.assertEqual(tu['state'], 'updated', tu)
        self.assertEqual((tu['last_run']['changed'], tu['last_run']['created'], tu['by'], tu['decision_version']), (['QASE-101'], [], 'AI', 1))
        x = self.issue(); self.assertEqual((x['status'], x['decision_version'], x['decision_ref']), ('resolved', 1, 'chat/1'))  # решение сохранено без отдельного Save
        d, c = self.draft(), self.compact()
        self.assertEqual(list(d), ['QASE-101', 'FEAT-MGR-002', 'FEAT-MGR-003'])  # Qase ID (ключ) и порядок сохранены
        self.assertEqual(d['QASE-101']['steps'][1]['expected_result'], 'Клиент помечен только после ввода MFA-кода')
        self.assertEqual(c['QASE-101']['steps'][1][2], 'Клиент помечен только после ввода MFA-кода')  # cases_compact.json синхронно
        for k in ('FEAT-MGR-002', 'FEAT-MGR-003'): self.assertEqual(d[k], before[k])
        for f in ('status', 'custom_fields', 'severity', 'automation'): self.assertEqual(d['QASE-101'][f], before['QASE-101'][f])
        rv = self.get('/api/data')['state']['reviews']
        self.assertEqual([rv[str(i)]['status'] for i in range(3)], ['pending', 'approved', 'approved'])
        st = self.read('output/review_state.json')['reviews']['QASE-101']
        self.assertEqual((st['comment'], st['ba_update']['issue'], st['ba_update']['decision_version']), ('ok', 'REQ-001', 1))
        u = self.read('output/ba_updates.json')['updates'][0]
        self.assertEqual((u['issue_id'], u['decision_version'], u['changed'][0]['key'], u['changed'][0]['before'], u['reviewer']['verdict']),
                         ('REQ-001', 1, 'QASE-101', before['QASE-101'], 'PASS'))
        g = self.call_input(self.calls('gen')[0])  # контекст генератора: только нужное
        self.assertEqual([x['key'] for x in g['linked_cases']], ['QASE-101']); self.assertEqual({x['key'] for x in g['other_cases']}, {'FEAT-MGR-002', 'FEAT-MGR-003'})
        self.assertEqual((g['decision']['version'], g['issue']['id']), (1, 'REQ-001')); self.assertNotIn('steps', g['other_cases'][0])
        r = self.call_input(self.calls('rev')[0]); self.assertEqual([x['key'] for x in r['changes']], ['QASE-101']); self.assertIn('before', r['changes'][0])
        ai = self.read('output/ai_reviews.json')  # старый AI-вердикт заменён вердиктом BA Update Reviewer только у изменённого кейса
        self.assertEqual((ai['QASE-101']['status'], ai['QASE-101']['evidence'], ai['QASE-101']['source']), ('PASS', 'REQ-001', 'ba_update'))
        self.assertEqual(set(ai), {'QASE-101'})
        g = self.get('/api/data')['requirements_gate']  # Stage 4: изменённый кейс без согласования QA блокирует экспорт (AI PASS ≠ Approve)
        self.assertEqual(g['reasons'], ['QASE-101: test case changed by BA Update (REQ-001 v1) awaits QA approval'])
        self.post('/api/decision', {'index': 0, 'status': 'approved', 'comment': ''}); self.assertFalse(self.get('/api/data')['requirements_gate']['blocked'])
        self.assertFalse(any(self.tmp.rglob('*.ba-new')) or any(self.tmp.rglob('*.ba-bak')) or (self.tmp / 'output/.ba_update_txn.json').exists())

    def test_creates_new_case_as_pending(self):
        self.approve_all()
        new = compact_case('FEAT-MGR-004', ['BA1-AC-1'], 'Фича: отклонить пометку без MFA-кода', tail='Пометка не сохранена, показана ошибка MFA', level='critical_path', priority='medium')
        self.gen({'decision_version': 1, 'outcome': 'changes', 'rationale': 'Нужен негативный сценарий без MFA.', 'updated': [], 'remove_proposals': [],
                  'created': [{'reason': 'Новое правило MFA', 'case': new}]})
        self.apply(); tu = self.wait(); self.assertEqual((tu['state'], tu['last_run']['created']), ('updated', ['FEAT-MGR-004']), tu)
        d = self.draft(); self.assertEqual(list(d)[-1], 'FEAT-MGR-004'); self.assertEqual(d['FEAT-MGR-004']['status'], 'draft')
        self.assertIn('FEAT-MGR-004', self.compact())
        rv = self.get('/api/data')['state']['reviews']
        self.assertEqual([rv.get(str(i), {}).get('status', 'pending') for i in range(4)], ['approved', 'approved', 'approved', 'pending'])

    def test_no_linked_cases_and_ai_finds_no_changes_waits_for_qa(self):
        self.gen({'decision_version': 1, 'outcome': 'no_changes', 'rationale': 'Язык письма кейсы не проверяют.', 'updated': [], 'created': [], 'remove_proposals': []})
        snap = self.snapshot()
        self.apply('REQ-002', decision='Письмо отправляется на языке интерфейса клиента.'); tu = self.wait('REQ-002')
        self.assertEqual((tu['state'], tu['last_run']['outcome'], tu['last_run']['rationale'], tu['last_run']['linked']),
                         ('not_started', 'no_changes', 'Язык письма кейсы не проверяют.', []))
        self.assertEqual(self.call_input(self.calls('gen')[0])['linked_cases'], []); self.assertEqual(self.calls('rev'), [])
        self.assertEqual(self.snapshot(), snap)
        self.assertTrue(self.get('/api/data')['requirements_gate']['blocked'])  # ждёт подтверждения QA
        s, j = self.post('/api/requirements_test_update', {'id': 'REQ-002', 'state': 'no_changes'}, ok=False); self.assertEqual(s, 400)
        self.post('/api/requirements_test_update', {'id': 'REQ-002', 'state': 'no_changes', 'confirm': True})
        x = self.issue('REQ-002'); self.assertEqual((x['test_update']['state'], x['test_update']['by']), ('no_changes', 'QA'))
        self.assertIn('QA: test cases need no changes', x['history'][-1]['note'])
        self.assertFalse(self.get('/api/data')['requirements_gate']['blocked'])

    def test_invalid_generator_answers_change_nothing(self):
        snap = self.snapshot()
        g = lambda **kw: {'decision_version': 1, 'outcome': 'changes', 'rationale': 'x', **kw}
        bad = [('not json at all', 'not JSON'),
               (g(decision_version=7, updated=[{'key': 'QASE-101', 'reason': 'r', 'case': self.changed_case()}]), 'does not match the current resolution'),
               (g(updated=[{'key': 'QASE-101', 'reason': 'r', 'case': {**self.changed_case(), 'id': 5}}]), 'not allowed'),
               (g(updated=[{'key': 'QASE-101', 'reason': 'r', 'case': {**self.changed_case(), 'key': 'QASE-999'}}]), 'must stay QASE-101'),
               (g(updated=[{'key': 'NOPE-1', 'reason': 'r', 'case': self.changed_case()}]), 'unknown test case'),
               (g(updated=[{'key': 'QASE-101', 'reason': '', 'case': self.changed_case()}]), 'reason is required'),
               (g(created=[{'reason': 'r', 'case': compact_case('QASE-555', ['BA1-AC-1'], 'Фича: x')}]), 'must not be a Qase ID')]
        for n, (obj, msg) in enumerate(bad):
            self.gen(obj)
            self.apply(decision=None if n else 'Пометка требует MFA.'); tu = self.wait()
            self.assertEqual(tu['state'], 'failed', tu); self.assertIn(msg, ' '.join(tu['errors']))
            self.assertEqual(self.snapshot(), snap)
        self.assertEqual(self.calls('rev'), [])  # невалидный ответ до ревьюера не доходит
        self.assertTrue(self.get('/api/data')['requirements_gate']['blocked'])

    def test_reviewer_rejection_and_lint_error_change_nothing_then_retry(self):
        snap = self.snapshot(); self.gen_update(); self.rev('NEEDS_FIX', [{'key': 'QASE-101', 'severity': 'high', 'comment': 'Нет шага ввода MFA'}])
        self.apply(); tu = self.wait()
        self.assertEqual((tu['state'], tu['last_run']['reviewer']['verdict']), ('failed', 'NEEDS_FIX')); self.assertIn('Нет шага ввода MFA', ' '.join(tu['errors']))
        self.assertEqual(self.snapshot(), snap)
        self.gen_update(updated=[{'key': 'QASE-101', 'reason': 'r', 'case': self.changed_case(level='urgent')}]); self.rev()
        self.apply(decision=None); tu = self.wait()
        self.assertEqual(tu['state'], 'failed'); self.assertIn('Lint', ' '.join(tu['errors'])); self.assertIn("level='urgent'", ' '.join(tu['errors']))
        self.assertEqual(self.snapshot(), snap)
        self.gen_update(); self.apply(decision=None); tu = self.wait()  # Retry Update
        self.assertEqual(tu['state'], 'updated'); self.assertEqual(len(self.read('output/ba_updates.json')['updates']), 1)

    def test_repeat_apply_is_idempotent(self):
        self.gen_update(); self.apply(); self.assertEqual(self.wait()['state'], 'updated')
        snap = self.snapshot(with_disc=True); n = len(self.calls())
        _, j = self.apply(decision='Пометка клиента требует подтверждения MFA-кодом менеджера.')
        self.assertTrue(j['already']); _, j = self.apply(decision=None); self.assertTrue(j['already'])
        self.assertEqual((self.snapshot(with_disc=True), len(self.calls())), (snap, n))

    def test_decision_changed_during_update_is_a_conflict(self):
        (self.tmp / 'fake_sleep').write_text('1.5'); self.gen_update(); snap = self.snapshot()
        self.apply(); time.sleep(0.4)
        self.post('/api/requirements_resolution', {'id': 'REQ-001', 'decision': 'MFA не требуется.', 'expected_version': 1})
        time.sleep(2.5); x = self.issue()
        self.assertEqual((x['decision_version'], x['test_update']['state'], x['test_update']['last_run']['outcome']), (2, 'not_started', 'failed'))
        self.assertIn('changed during the update', ' '.join(x['test_update']['last_run']['errors']))
        self.assertEqual(self.snapshot(), snap)

    def test_manual_edit_during_update_is_kept(self):
        (self.tmp / 'fake_sleep').write_text('1.5'); self.gen_update()
        self.apply(); time.sleep(0.4)
        c = self.get('/api/data')['draft']['cases'][0]; c['title'] = 'Фича: правка QA во время обновления'
        self.post('/api/save', {'index': 0, 'case': c})
        tu = self.wait(); self.assertEqual(tu['state'], 'failed'); self.assertIn('QASE-101 was edited in Dashboard', ' '.join(tu['errors']))
        self.assertEqual(self.draft()['QASE-101']['title'], 'Фича: правка QA во время обновления')
        self.assertEqual(self.compact()['QASE-101']['steps'], BA_STEPS('Клиент помечен'))

    def test_parallel_updates_are_rejected(self):
        (self.tmp / 'fake_sleep').write_text('1.0'); self.gen_update(); self.apply(); time.sleep(0.2)
        s, j = self.apply('REQ-002', decision='Письмо на языке интерфейса.', ok=False)
        self.assertEqual(s, 409); self.assertIn('Another test case update is running (REQ-001)', j['error'])
        s, _ = self.post('/api/job_select', {'id': 'legacy'}, ok=False); self.assertEqual(s, 409)
        s, _ = self.post('/api/export_qase', {}, ok=False); self.assertEqual(s, 422)
        self.assertEqual(self.wait()['state'], 'updated')

    def test_build_qase_keeps_ba_changes(self):
        self.gen_update(created=[{'reason': 'r', 'case': compact_case('FEAT-MGR-004', ['BA1-AC-1'], 'Фича: отклонить пометку без MFA-кода', tail='Ошибка MFA', level='critical_path', priority='medium')}])
        self.apply(); self.assertEqual(self.wait()['state'], 'updated'); after = self.draft()
        r = subprocess.run([sys.executable, 'scripts/build_qase.py'], cwd=self.tmp, capture_output=True, text=True); self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        rebuilt = self.draft()
        self.assertEqual(set(rebuilt), set(after))
        for k in ('QASE-101', 'FEAT-MGR-004'):
            for f in ('title', 'steps', 'description', 'source_ref', 'tags'): self.assertEqual(rebuilt[k][f], after[k][f], (k, f))

    def test_removal_is_only_proposed_and_blocks_every_export_path(self):
        self.approve_all(); self.post('/api/export_qase', {}); meta = self.read('output/approved/export_meta.json')
        self.gen({'decision_version': 1, 'outcome': 'changes', 'rationale': 'История пометок больше не нужна.', 'updated': [], 'created': [],
                  'remove_proposals': [{'key': 'FEAT-MGR-003', 'reason': 'Решение убирает историю пометок'}]})
        self.apply(); tu = self.wait()
        self.assertEqual((tu['state'], tu['last_run']['remove_proposals']), ('updated', [{'key': 'FEAT-MGR-003', 'reason': 'Решение убирает историю пометок'}]))
        self.assertIn('FEAT-MGR-003', self.draft()); self.assertIn('FEAT-MGR-003', self.compact())  # кейс остаётся до решения QA
        self.assertEqual(self.calls('rev'), [])
        g = self.get('/api/data')['requirements_gate']; self.assertTrue(g['blocked']); self.assertIn('FEAT-MGR-003: removal proposed', ' '.join(g['reasons']))
        s, j = self.post('/api/export_qase', {}, ok=False); self.assertEqual(s, 422); self.assertTrue(j.get('blocked'))
        self.assertEqual(self.read('output/approved/export_meta.json'), meta)  # бизнес-блокировка не портит export_meta
        self.assertEqual(self.raw('/api/export/download')[0], 409); self.assertEqual(self.raw('/api/translate/download')[0], 409)
        self.assertEqual(self.post('/api/export', {}, ok=False)[0], 409); self.assertEqual(self.post('/api/translate', {}, ok=False)[0], 409)
        self.assertEqual(self.post('/api/qase/import', {'confirm': True, 'project': 'X', 'feature_title': '1 | F'}, ok=False)[0], 409)

    def test_needs_reconfirmation_blocks_export(self):
        doc = self.read('work/discrepancies.json'); doc['items'][0].update(status='resolved', decision='A', decision_version=1, needs_reconfirmation=True,
                                                                          test_update={'state': 'no_changes', 'decision_hash': None})
        self.write('work/discrepancies.json', doc)
        g = self.get('/api/data')['requirements_gate']; self.assertIn('reconfirm', ' '.join(g['reasons']))
        s, j = self.apply(decision=None, ok=False); self.assertEqual(s, 409); self.assertIn('reconfirm', j['error'])

    def test_interrupted_update_is_failed_after_restart(self):
        doc = self.read('work/discrepancies.json'); doc['items'][0].update(status='resolved', decision='A', decision_version=1,
                                                                          test_update={'state': 'updating', 'run_id': 'old-run', 'decision_version': 1})
        self.write('work/discrepancies.json', doc)
        self.proc.terminate(); self.proc.wait(5); self.proc.stdout.close(); self.start()
        tu = self.get('/api/data') and self.issue()['test_update']
        self.assertEqual(tu['state'], 'failed'); self.assertIn('interrupted', tu['errors'][0])

    # --- Stage 3.1: сохранность ручных правок QA, D1–D3
    def edit(self, i, mutate, comment=None, ok=True):
        c = json.loads(json.dumps(self.get('/api/data')['draft']['cases'][i])); mutate(c)
        body = {'index': i, 'case': c}
        if comment is not None: body['comment'] = comment
        s, j = self.post('/api/save', body, ok=ok); return s, j, c

    @staticmethod
    def qa_edit(c):
        c['title'] = 'Фича: отменить пометку клиента вручную'; c['description'] = 'Описание от QA. Ожидаемый результат: пометка снята.'
        c['preconditions'] = 'Клиент помечен (правка QA).'; c['steps'][1]['expected_result'] = 'Пометка снята, показано сообщение (правка QA)'
        c['steps'].append({'position': 4, 'action': 'Открыть историю', 'expected_result': 'Запись о снятии есть', 'data': '', 'steps': []})
        c['priority'] = 'medium'; c['severity'] = 'major'; c['status'] = 'actual'; c['suite'] = ['Manager Area']; c['tags'] = c['tags'] + ['Manager Area']
        for f in c['custom_fields']:
            if f['title'] == 'Case Kind': f['value'] = ['Test case']
            if f['title'] == 'Platform': f['value'] = ['Mobile']

    def test_manual_edit_is_saved_in_both_files_and_survives_build_restart_and_export(self):
        self.approve_all(); _, j, saved = self.edit(1, self.qa_edit, comment='правка QA'); self.assertTrue(j['changed'])
        k = 'FEAT-MGR-002'; c = self.compact()[k]; d = self.draft()[k]
        self.assertEqual((c['title'], c['priority'], c['platform'], c['suite'], c['steps'][1][2], len(c['steps'])),
                         (saved['title'], 'medium', 'mobile', ['Manager Area'], saved['steps'][1]['expected_result'], 4))
        self.assertIn('Manager Area', c['tags']); self.assertEqual(d, saved)  # draft = то, что сохранил QA
        r = subprocess.run([sys.executable, 'scripts/build_qase.py'], cwd=self.tmp, capture_output=True, text=True); self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.draft()[k], saved)  # build_qase.py ничего не затёр: текст, шаги, priority, severity, status, Case Kind, Platform, suite, теги
        self.assertEqual(sorted(self.draft()), ['FEAT-MGR-002', 'FEAT-MGR-003', 'QASE-101'])  # Case ID / Qase ID те же (порядок — по дереву сьютов)
        self.proc.terminate(); self.proc.wait(5); self.proc.stdout.close(); self.start()  # перезапуск Dashboard
        d = self.get('/api/data'); i = [c['case_key'] for c in d['draft']['cases']].index(k); self.assertEqual(d['draft']['cases'][i], saved)
        st = {c['case_key']: d['state']['reviews'][str(n)]['status'] for n, c in enumerate(d['draft']['cases'])}
        self.assertEqual(st, {'QASE-101': 'approved', 'FEAT-MGR-002': 'pending', 'FEAT-MGR-003': 'approved'})  # approval сброшен только у правленого
        self.post('/api/decision', {'index': i, 'status': 'approved', 'comment': ''}); self.post('/api/export', {})
        exp = {c['case_key']: c for c in self.read('output/approved/approved_cases.json')['cases']}
        self.assertEqual((exp[k]['title'], exp[k]['status'], exp[k]['steps'][1]['expected_result']), (saved['title'], 'actual', saved['steps'][1]['expected_result']))

    def test_edit_that_cannot_be_stored_without_loss_is_rejected_and_nothing_is_written(self):
        snap = self.snapshot(with_disc=True)
        s, j, _ = self.edit(1, lambda c: c.update(steps_type='gherkin', title='Фича: новое название'), ok=False)
        self.assertEqual(s, 422); self.assertIn('steps_type', j['error']); self.assertIn('stay in the form', j['error'])
        self.assertEqual(self.snapshot(with_disc=True), snap)

    def test_manual_edits_survive_ba_update_of_another_case_even_during_the_run(self):
        self.approve_all(); self.edit(1, self.qa_edit)
        (self.tmp / 'fake_sleep').write_text('2'); self.gen_update(); self.apply()
        self.edit(2, lambda c: c.update(title='Фича: открыть историю пометок (правка во время обновления)'))  # другой кейс, пока идёт BA Update
        tu = self.wait(); self.assertEqual(tu['state'], 'updated', tu)
        c, d = self.compact(), self.draft()
        self.assertEqual(c['FEAT-MGR-002']['title'], 'Фича: отменить пометку клиента вручную'); self.assertEqual(c['FEAT-MGR-002']['platform'], 'mobile')
        self.assertEqual(c['FEAT-MGR-003']['title'], 'Фича: открыть историю пометок (правка во время обновления)')
        self.assertEqual(d['FEAT-MGR-003']['title'], c['FEAT-MGR-003']['title'])
        self.assertEqual(c['QASE-101']['steps'][1][2], 'Клиент помечен только после ввода MFA-кода')
        r = subprocess.run([sys.executable, 'scripts/build_qase.py'], cwd=self.tmp, capture_output=True, text=True); self.assertEqual(r.returncode, 0)
        d2 = self.draft(); self.assertEqual(d2, d)  # после build_qase.py всё на месте

    def test_no_platform_blocks_before_ai_then_new_case_after_platform_is_set(self):
        comp = self.read('work/cases_compact.json'); comp.pop('platform'); self.write('work/cases_compact.json', comp)
        subprocess.run([sys.executable, 'scripts/build_qase.py'], cwd=self.tmp, check=True, capture_output=True)
        self.assertFalse(any(f['title'] == 'Platform' for f in self.draft()['QASE-101']['custom_fields']))  # прежняя Platform из draft не подставлена
        self.approve_all(); new = compact_case('FEAT-MGR-004', ['BA1-AC-1'], 'Фича: отклонить пометку без MFA-кода', tail='Пометка не сохранена')
        self.gen({'decision_version': 1, 'outcome': 'changes', 'rationale': 'Нужен негативный сценарий.', 'updated': [], 'remove_proposals': [], 'created': [{'reason': 'MFA', 'case': new}]})
        s, j = self.apply(ok=False)
        self.assertEqual(s, 409); self.assertIn('Platform', j['error']); self.assertEqual(j['platform_missing'], ['QASE-101', 'FEAT-MGR-002', 'FEAT-MGR-003'])
        self.assertEqual(self.calls(), [])  # AI не вызывался
        x = self.issue(); self.assertEqual((x['status'], x['decision_version'], x['test_update']['state'], x['test_update']['last_run']['outcome']), ('resolved', 1, 'not_started', 'blocked'))
        self.assertTrue(self.get('/api/data')['requirements_gate']['blocked'])
        for i in range(3):  # существующий механизм: Platform в Dashboard (Edit → Platform → Save)
            self.edit(i, lambda c: c['custom_fields'].append({'id': 4, 'internal_id': 4, 'title': 'Platform', 'type': 3, 'value': ['Web']}))
        self.assertEqual({c.get('platform') for c in self.compact().values()}, {'web'}); self.assertNotIn('platform', self.read('work/cases_compact.json'))
        self.apply(decision=None); tu = self.wait(); self.assertEqual(tu['state'], 'failed')  # новый кейс без platform у фичи без Platform
        self.assertIn('platform', ' '.join(tu['errors']))
        new['platform'] = 'mobile'; self.gen({'decision_version': 1, 'outcome': 'changes', 'rationale': 'x', 'updated': [], 'remove_proposals': [], 'created': [{'reason': 'MFA', 'case': new}]})
        self.apply(decision=None); tu = self.wait(); self.assertIn('not used by any existing case', ' '.join(tu['errors']))  # не выдуманная Platform
        new['platform'] = 'web'; self.gen({'decision_version': 1, 'outcome': 'changes', 'rationale': 'x', 'updated': [], 'remove_proposals': [], 'created': [{'reason': 'MFA', 'case': new}]})
        self.apply(decision=None); tu = self.wait(); self.assertEqual((tu['state'], tu['last_run']['created']), ('updated', ['FEAT-MGR-004']), tu)
        self.assertEqual(self.compact()['FEAT-MGR-004']['platform'], 'web')
        self.assertEqual([c['value'] for c in self.draft()['FEAT-MGR-004']['custom_fields'] if c['title'] == 'Platform'], [['Web']])

    def test_reviewer_notes_outside_scope_do_not_block_but_change_findings_do(self):
        self.approve_all(); self.gen_update()
        self.rev('NEEDS_FIX', [{'key': 'QASE-101', 'severity': 'high', 'blocking': True, 'comment': 'Шаг 2 противоречит решению'},
                               {'key': 'QASE-101', 'severity': 'low', 'blocking': False, 'comment': 'Test Case Plan не обоснует >8 кейсов'}])
        snap = self.snapshot(); self.apply(); tu = self.wait(); self.assertEqual(tu['state'], 'failed')
        self.assertIn('Шаг 2 противоречит решению', ' '.join(tu['errors'])); self.assertEqual(self.snapshot(), snap)
        self.rev('PASS', [{'key': 'QASE-101', 'severity': 'high', 'blocking': True, 'comment': 'Потеряна проверка'}])  # PASS с блокирующим — тоже стоп
        self.apply(decision=None); tu = self.wait(); self.assertEqual(tu['state'], 'failed'); self.assertEqual(self.snapshot(), snap)
        self.rev('NEEDS_CLARIFICATION', [{'key': 'QASE-101', 'severity': 'low', 'blocking': False, 'comment': 'Выровнять цитату в реестре'}])
        self.apply(decision=None); tu = self.wait(); self.assertEqual(tu['state'], 'updated', tu)
        self.assertEqual([n['comment'] for n in tu['last_run']['reviewer']['notes']], ['Выровнять цитату в реестре'])
        self.assertEqual(self.read('output/ba_updates.json')['updates'][0]['reviewer']['notes'][0]['blocking'], False)

    def test_case_without_ac_link_is_found_and_sent_in_full(self):
        comp = self.read('work/cases_compact.json')
        comp['cases'][2]['description'] = 'Открыть журнал аудита пометок: дата, автор, комментарий. Ожидаемый результат: журнал аудита показывает автора.'
        self.write('work/cases_compact.json', comp); subprocess.run([sys.executable, 'scripts/build_qase.py'], cwd=self.tmp, check=True, capture_output=True)
        doc = self.read('work/discrepancies.json'); doc['items'][1].update(question='Что показывает журнал аудита: автор и комментарий обязательны?', title='Журнал аудита пометок')
        self.write('work/discrepancies.json', doc); self.approve_all()
        upd = dict(self.compact()['FEAT-MGR-003']); upd['steps'] = BA_STEPS('Журнал аудита показывает автора и комментарий')
        self.gen({'decision_version': 1, 'outcome': 'changes', 'rationale': 'Журнал аудита: автор и комментарий.', 'created': [], 'remove_proposals': [],
                  'updated': [{'key': 'FEAT-MGR-003', 'reason': 'Решение уточняет журнал аудита', 'case': upd}]})
        self.apply('REQ-002', decision='Журнал аудита показывает автора и комментарий пометки.'); tu = self.wait('REQ-002')
        self.assertEqual((tu['state'], tu['last_run']['changed'], tu['last_run']['candidates'][0]), ('updated', ['FEAT-MGR-003'], 'FEAT-MGR-003'), tu)
        g = self.call_input(self.calls('gen')[0])  # FEAT-MGR-003 — по тексту (без связи AC); QASE-101 — общий AC с источником вопроса
        self.assertEqual([x['case']['key'] for x in g['candidate_cases']], ['FEAT-MGR-003', 'QASE-101']); self.assertIn('steps', g['candidate_cases'][0]['case'])
        self.assertIn('mentions', g['candidate_cases'][0]['reason']); self.assertNotIn('FEAT-MGR-003', [x['key'] for x in g['other_cases']])
        self.assertNotIn('steps', g['other_cases'][0])  # остальные — компактно
        rv = self.get('/api/data')['state']['reviews']; self.assertEqual([rv[str(i)]['status'] for i in range(3)], ['approved', 'approved', 'pending'])

    def test_case_without_full_context_is_not_changed_blindly(self):
        self.approve_all(); snap = self.snapshot()
        other = dict(self.compact()['FEAT-MGR-002']); other['steps'] = BA_STEPS('Пометка снята только с MFA')
        blind = {'decision_version': 1, 'outcome': 'changes', 'rationale': 'MFA и для снятия пометки.', 'created': [], 'remove_proposals': [],
                 'updated': [{'key': 'FEAT-MGR-002', 'reason': 'Снятие пометки тоже с MFA', 'case': other}]}
        self.gen([blind, blind]); self.apply(); tu = self.wait()  # второй вызов уже получил FEAT-MGR-002 целиком — изменение принимается
        self.assertEqual((tu['state'], tu['last_run']['changed']), ('updated', ['FEAT-MGR-002']), tu)
        g1, g2 = (self.call_input(n) for n in self.calls('gen'))
        self.assertNotIn('FEAT-MGR-002', [x['case']['key'] for x in g1['candidate_cases']])
        self.assertEqual([(x['case']['key'], x['reason']) for x in g2['candidate_cases']], [('FEAT-MGR-002', 'requested by the AI Generator')])

    def test_still_missing_context_after_one_extra_round_fails_cleanly(self):
        self.approve_all(); snap = self.snapshot()
        ask = lambda k: {'decision_version': 1, 'outcome': 'needs_context', 'rationale': 'Нужен кейс', 'needs_context': [{'key': k, 'reason': 'снятие пометки'}]}
        self.gen([ask('FEAT-MGR-002'), ask('FEAT-MGR-003')]); self.apply(); tu = self.wait()
        self.assertEqual(tu['state'], 'failed'); self.assertIn('without having its full content', tu['errors'][0])
        self.assertEqual(len(self.calls('gen')), 2); self.assertEqual(self.calls('rev'), []); self.assertEqual(self.snapshot(), snap)


    # --- Stage 4: BA marker, история, Diff-база, удаление, gate
    def seed_proposal(self, key='FEAT-MGR-003', iid='REQ-001', version=1, reason='Решение убирает историю пометок'):
        self.write('output/ba_updates.json', {'updates': [{'run_id': 'r-seed', 'issue_id': iid, 'decision_version': version, 'applied_at': '2026-12-04T10:00:00',
            'changed': [], 'created': [], 'remove_proposals': [{'key': key, 'reason': reason, 'status': 'pending'}], 'reviewer': {'verdict': 'PASS'}}]})

    def removal(self, key='FEAT-MGR-003', action='confirm', fp=None, ok=True, **kw):
        fp = fp if fp is not None else self.get('/api/data')['ba_changes'][key]['fingerprint']
        body = {'key': key, 'action': action, 'issue': 'REQ-001', 'decision_version': 1, 'fingerprint': fp, 'confirm': True, **kw}
        return self.post('/api/ba_removal', body, ok=ok)

    def test_ba_marker_and_history_of_two_updates_before_approval(self):
        self.approve_all(); approved = self.draft()['QASE-101']; self.gen_update(); self.apply(); self.assertEqual(self.wait()['state'], 'updated')
        first = self.draft()['QASE-101']
        self.gen({'decision_version': 1, 'outcome': 'changes', 'rationale': 'Письмо на языке профиля.', 'created': [], 'remove_proposals': [],
                  'updated': [{'key': 'QASE-101', 'reason': 'Проверка языка письма', 'case': self.changed_case(tail='Письмо на языке профиля клиента')}]})
        self.apply('REQ-002', decision='Письмо отправляется на языке профиля клиента.'); self.assertEqual(self.wait('REQ-002')['state'], 'updated')
        d = self.get('/api/data'); ba = d['ba_changes']
        self.assertEqual(set(ba), {'QASE-101'})  # неизменённые кейсы без BA marker
        v = ba['QASE-101']
        self.assertEqual((v['kind'], v['latest'], v['qase_id'], len(v['events'])), ('updated', {'issue': 'REQ-002', 'decision_version': 1}, 101, 2))
        e1, e2 = v['events']
        self.assertEqual((e1['issue'], e1['before'], e1['before_approved'], e1['after'], e1['decision']), ('REQ-001', approved, True, first, 'Пометка клиента требует подтверждения MFA-кодом менеджера.'))
        self.assertEqual((e2['issue'], e2['before'], e2['before_approved']), ('REQ-002', first, False))  # история первого изменения не затёрта
        self.assertEqual((v['base']['kind'], v['base']['case'], v['base']['issue']), ('approved', approved, 'REQ-001'))  # суммарный diff — от последней согласованной версии
        self.assertNotIn('ba_update', self.draft()['QASE-101']); self.assertEqual(v['fingerprint'], hashlib.sha256(json.dumps({k: x for k, x in self.draft()['QASE-101'].items() if k != 'case_key'}, sort_keys=True, ensure_ascii=False).encode()).hexdigest())
        self.assertTrue(d['requirements_gate']['blocked'])
        self.post('/api/decision', {'index': 0, 'status': 'approved', 'comment': ''})
        d = self.get('/api/data'); self.assertFalse(d['requirements_gate']['blocked'])
        self.assertEqual((d['state']['reviews']['0']['status'], d['ba_changes']['QASE-101']['kind']), ('approved', 'updated'))  # пометка BA остаётся после Approval

    def test_new_case_needs_qa_approval_and_needs_fix_keeps_export_blocked(self):
        self.approve_all()
        self.gen({'decision_version': 1, 'outcome': 'changes', 'rationale': 'r', 'updated': [], 'remove_proposals': [],
                  'created': [{'reason': 'Новое правило MFA', 'case': compact_case('FEAT-MGR-004', ['BA1-AC-1'], 'Фича: отклонить пометку без MFA-кода', tail='Ошибка MFA', level='critical_path', priority='medium')}]})
        self.apply(); self.assertEqual(self.wait()['state'], 'updated')
        d = self.get('/api/data'); v = d['ba_changes']['FEAT-MGR-004']
        self.assertEqual((v['kind'], v['base']['kind'], v['events'][0]['after'], v['qase_id']), ('new', 'new', self.draft()['FEAT-MGR-004'], None))
        self.assertEqual(d['requirements_gate']['reasons'], ['FEAT-MGR-004: new test case by BA Update (REQ-001 v1) awaits QA approval'])
        self.assertEqual(self.post('/api/export_qase', {}, ok=False)[0], 422)
        self.post('/api/decision', {'index': 3, 'status': 'needs_fix', 'comment': 'уточнить текст ошибки'}); self.assertTrue(self.get('/api/data')['requirements_gate']['blocked'])
        self.post('/api/decision', {'index': 3, 'status': 'approved', 'comment': ''}); self.assertFalse(self.get('/api/data')['requirements_gate']['blocked'])
        self.post('/api/export_qase', {}); self.assertEqual(self.raw('/api/export/download')[0], 200)
        # правка QA после Approval: согласование сбрасывается, экспорт снова заблокирован, скачать старый JSON нельзя
        self.edit(3, lambda c: c.update(title=c['title'] + ' (правка QA)'))
        self.assertTrue(self.get('/api/data')['requirements_gate']['blocked']); self.assertEqual(self.raw('/api/export/download')[0], 409)
        self.assertIn('(правка QA)', self.compact()['FEAT-MGR-004']['title'])

    def test_confirm_removal_archives_case_and_build_does_not_restore_it(self):
        self.approve_all(); qa = self.compact()['FEAT-MGR-002']; self.edit(1, self.qa_edit); self.post('/api/decision', {'index': 1, 'status': 'approved', 'comment': ''})
        edited = self.draft()['FEAT-MGR-002']
        self.gen({'decision_version': 1, 'outcome': 'changes', 'rationale': 'MFA заменяет прежнюю пометку.', 'updated': [], 'created': [],
                  'remove_proposals': [{'key': 'QASE-101', 'reason': 'Сценарий заменён решением REQ-001'}]})
        self.apply(); self.assertEqual(self.wait()['state'], 'updated'); before = self.draft()['QASE-101']; c_before = self.compact()['QASE-101']
        self.assertEqual(self.post('/api/ba_removal', {'key': 'QASE-101', 'action': 'confirm', 'issue': 'REQ-001', 'decision_version': 1}, ok=False)[0], 400)  # без подтверждения
        s, j = self.removal('QASE-101', fp='stale', ok=False); self.assertEqual(s, 409); self.assertIn('changed since', j['error'])
        self.assertIn('QASE-101', self.draft())
        _, j = self.removal('QASE-101'); self.assertEqual(j['status'], 'confirmed')
        self.assertNotIn('QASE-101', self.draft()); self.assertNotIn('QASE-101', self.compact()); self.assertNotIn('QASE-101', self.read('output/review_state.json')['reviews'])
        arch = self.read('output/removed_cases.json')['cases'][0]
        self.assertEqual((arch['key'], arch['qase_id'], arch['reason'], arch['issue'], arch['decision_version'], arch['case'], arch['compact_case'], arch['review']['status']),
                         ('QASE-101', 101, 'Сценарий заменён решением REQ-001', 'REQ-001', 1, before, c_before, 'approved'))
        self.assertEqual(arch['ba_history'][0]['kind'], 'remove_proposal')
        self.assertEqual(self.read('output/ba_updates.json')['updates'][0]['remove_proposals'][0]['status'], 'confirmed')
        self.assertIn('confirmed removal of QASE-101', self.issue()['history'][-1]['note'])
        self.assertEqual(self.removal('QASE-101', fp='x', ok=False)[0], 409)  # повторное решение невозможно
        d = self.get('/api/data'); self.assertFalse(d['requirements_gate']['blocked']); self.assertEqual(d['removed_cases'][0]['key'], 'QASE-101')
        # Удалён единственный кейс BA1-AC-1: по правилам AC должен быть покрыт или указан в uncovered с причиной (lint ERROR) —
        # экспорт не собирается, пока QA не зафиксирует причину (правило обновления ac.json при удалении не определено — не додумываем).
        s, j = self.post('/api/export_qase', {}, ok=False); self.assertEqual(s, 422); self.assertIn('BA1-AC-1: не покрыт', ' '.join(j['errors']))
        self.assertEqual(self.get('/api/data')['export']['state'], 'failed')
        ac = self.read('work/ac.json'); ac['uncovered'].append({'id': 'BA1-AC-1', 'reason': 'Сценарий QASE-101 удалён по решению REQ-001 v1'}); self.write('work/ac.json', ac)
        self.post('/api/export_qase', {}); exported = json.dumps(self.read('output/approved/qase_approved_ru.json'), ensure_ascii=False)
        self.assertNotIn(before['title'], exported); self.assertIn('(правка QA)', exported)
        comp = self.read('work/cases_compact.json'); comp['cases'].insert(0, c_before); self.write('work/cases_compact.json', comp)  # генератор вернул кейс
        r = subprocess.run([sys.executable, 'scripts/build_qase.py'], cwd=self.tmp, capture_output=True, text=True); self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn('QASE-101', r.stdout); self.assertNotIn('QASE-101', self.draft())
        self.assertEqual(self.draft()['FEAT-MGR-002'], edited)  # ручные правки QA другого кейса сохранились
        self.assertNotEqual(self.compact()['FEAT-MGR-002'], qa)

    def test_removal_archive_keeps_qase_id_of_a_case_imported_from_dashboard(self):
        """Stage 5: Qase ID кейса, импортированного через Dashboard, берётся из output/approved/qase_import.json (в самом кейсе его нет)."""
        self.approve_all(); self.write('output/approved/qase_import.json', {'state': 'done', 'project': 'DEMO', 'cases': {
            'FEAT-MGR-003': {'qase_id': 11467, 'title': 'x', 'url': 'https://app.qase.io/case/DEMO-11467'}}})
        self.seed_proposal(); self.assertEqual(self.get('/api/data')['ba_changes']['FEAT-MGR-003']['qase_id'], 11467)
        _, j = self.removal('FEAT-MGR-003'); self.assertEqual(j['status'], 'confirmed')
        self.assertEqual(self.read('output/removed_cases.json')['cases'][0]['qase_id'], 11467)
        self.assertEqual(self.get('/api/data')['removed_cases'][0]['qase_id'], 11467)

    def test_cli_export_and_translation_respect_gate_and_freshness(self):
        """Stage 5: ручной путь dashboard_adapter.py approved / translate.py не обходит Human Approval Gate и не выпускает
        approved_cases.json, собранный до Confirm removal (удалённый кейс не возвращается в Qase JSON)."""
        run = lambda *a: subprocess.run([sys.executable, *a], cwd=self.tmp, capture_output=True, text=True)
        self.approve_all(); self.post('/api/export', {}); old = self.read('output/approved/approved_cases.json')
        self.assertEqual(run('scripts/dashboard_adapter.py', 'approved').returncode, 0)
        self.seed_proposal(); r = run('scripts/dashboard_adapter.py', 'approved')
        self.assertNotEqual(r.returncode, 0); self.assertIn('Requirements Review', r.stdout + r.stderr)  # предложение удаления не решено
        r = run('scripts/translate.py', 'extract'); self.assertNotEqual(r.returncode, 0); self.assertIn('Requirements Review', r.stdout + r.stderr)
        self.removal('FEAT-MGR-003'); self.write('output/approved/approved_cases.json', old)  # старый экспорт ещё содержит удалённый кейс
        r = run('scripts/dashboard_adapter.py', 'approved'); self.assertNotEqual(r.returncode, 0); self.assertIn('outdated', r.stdout + r.stderr)
        self.post('/api/export', {}); self.assertEqual(run('scripts/dashboard_adapter.py', 'approved').returncode, 0)
        self.assertNotIn('FEAT-MGR-003', json.dumps(self.read('output/approved/approved_cases.json'), ensure_ascii=False))

    def test_keep_closes_proposal_and_keeps_case_and_approval(self):
        self.approve_all(); self.seed_proposal(); before = self.snapshot()
        g = self.get('/api/data')['requirements_gate']; self.assertEqual(g['reasons'], ['FEAT-MGR-003: removal proposed by BA Update (REQ-001 v1) awaits a QA decision'])
        self.assertEqual(self.get('/api/data')['ba_changes']['FEAT-MGR-003']['kind'], 'removal')
        _, j = self.removal(action='keep', comment='Сценарий всё ещё нужен'); self.assertEqual(j['status'], 'kept')
        after = self.snapshot()
        for f in ('output/draft/cases.json', 'work/cases_compact.json', 'output/review_state.json'): self.assertEqual(after[f], before[f], f)
        p = self.read('output/ba_updates.json')['updates'][0]['remove_proposals'][0]
        self.assertEqual((p['status'], p['decided_by'], p['comment']), ('kept', 'QA', 'Сценарий всё ещё нужен'))
        self.assertIn('kept FEAT-MGR-003', self.issue()['history'][-1]['note'])
        d = self.get('/api/data'); self.assertFalse(d['requirements_gate']['blocked']); self.assertEqual(d['state']['reviews']['2']['status'], 'approved')
        self.assertFalse((self.tmp / 'output/removed_cases.json').exists())

    def test_removal_with_unsaved_edits_is_rejected(self):
        self.seed_proposal(); c = self.get('/api/data')['draft']['cases'][2]; c['title'] += ' черновик'
        self.post('/api/autosave', {'index': 2, 'case': c, 'comment': ''})
        s, j = self.removal(ok=False); self.assertEqual(s, 409); self.assertIn('unsaved', j['error']); self.assertIn('FEAT-MGR-003', self.draft())

    def test_legacy_ba_update_records_are_read_without_new_fields(self):
        self.approve_all(); d0 = self.draft()
        doc = self.read('work/discrepancies.json'); doc['items'][0].update(status='resolved', decision='Старое решение', decision_version=1,
            test_update={'state': 'updated', 'decision_hash': hashlib.sha256('Старое решение'.encode()).hexdigest()}); self.write('work/discrepancies.json', doc)
        self.write('output/ba_updates.json', {'updates': [{'run_id': 'old', 'issue_id': 'REQ-001', 'decision_version': 1, 'applied_at': '2026-12-01T10:00:00',
            'changed': [{'key': 'FEAT-MGR-002', 'reason': 'r', 'before': {**d0['FEAT-MGR-002'], 'title': 'Старый заголовок'}, 'before_fingerprint': 'x', 'after_fingerprint': 'y'}],
            'created': [{'key': 'FEAT-MGR-003', 'reason': 'n', 'after_fingerprint': 'z'}], 'remove_proposals': [], 'reviewer': {'verdict': 'PASS', 'summary': 's'}}]})
        d = self.get('/api/data'); v = d['ba_changes']['FEAT-MGR-002']
        self.assertEqual((v['base']['kind'], v['events'][0]['after'], v['events'][0]['decision']), ('unknown', None, 'Старое решение'))
        self.assertEqual((d['ba_changes']['FEAT-MGR-003']['kind'], d['ba_changes']['FEAT-MGR-003']['events'][0]['after']), ('new', None))
        self.assertEqual(d['state']['reviews']['1']['status'], 'approved'); self.assertFalse(d['requirements_gate']['blocked'])

    def test_archived_key_cannot_be_created_again_by_ba_update(self):
        self.seed_proposal(); self.removal()
        self.gen({'decision_version': 1, 'outcome': 'changes', 'rationale': 'r', 'updated': [], 'remove_proposals': [],
                  'created': [{'reason': 'x', 'case': compact_case('FEAT-MGR-003', ['BA1-AC-1'], 'Фича: снова история', tail='История', level='extended', priority='low')}]})
        self.apply(); tu = self.wait(); self.assertEqual(tu['state'], 'failed'); self.assertIn('was removed earlier', ' '.join(tu['errors']))
        self.assertNotIn('FEAT-MGR-003', self.draft())


    # --- Stage 5: устаревшая вкладка
    def seen(self, i):
        d = self.get('/api/data'); return {'key': d['draft']['cases'][i]['case_key'], 'fingerprint': d['fingerprints'][str(i)], 'seen_status': d['state']['reviews'].get(str(i), {}).get('status', 'pending')}

    def test_approve_current_version_and_reject_stale_versions(self):
        tab = self.seen(1); _, j = self.post('/api/decision', {'index': 1, 'status': 'approved', 'comment': '', **tab}); self.assertTrue(j['ok'])
        self.assertEqual(self.read('output/review_state.json')['reviews']['FEAT-MGR-002']['status'], 'approved')
        old = self.seen(2)                                   # вкладка A открыла кейс
        self.edit(2, lambda c: c.update(title=c['title'] + ' (вкладка B)'))  # вкладка B сохранила правку
        st = self.read('output/review_state.json'); snap = self.snapshot()
        for status in ('approved', 'needs_fix'):
            s, j = self.post('/api/decision', {'index': 2, 'status': status, 'comment': 'x', **old}, ok=False)
            self.assertEqual((s, j.get('stale')), (409, True)); self.assertIn('changed after you opened it', j['error'])
        self.assertEqual(self.read('output/review_state.json'), st); self.assertEqual(self.snapshot(), snap)
        s, j = self.post('/api/save', {'index': 2, 'key': old['key'], 'base_fingerprint': old['fingerprint'], 'case': self.get('/api/data')['draft']['cases'][2] | {'title': 'вкладка A'}}, ok=False)
        self.assertEqual(s, 409); self.assertIn('(вкладка B)', self.draft()['FEAT-MGR-003']['title'])  # правка вкладки B не затёрта
        self.post('/api/decision', {'index': 2, 'status': 'approved', 'comment': '', **self.seen(2)})  # после обновления карточки — успешно

    def test_ba_update_between_opening_and_approve_is_rejected_and_gate_stays(self):
        self.approve_all(); tab = self.seen(0); self.gen_update(); self.apply(); self.assertEqual(self.wait()['state'], 'updated')
        s, j = self.post('/api/decision', {'index': 0, 'status': 'approved', 'comment': '', **tab}, ok=False); self.assertEqual(s, 409)
        self.assertEqual(self.read('output/review_state.json')['reviews']['QASE-101']['status'], 'pending')
        g = self.get('/api/data')['requirements_gate']; self.assertIn('QASE-101: test case changed by BA Update', ' '.join(g['reasons']))
        self.assertEqual(self.post('/api/export_qase', {}, ok=False)[0], 422)
        self.post('/api/decision', {'index': 0, 'status': 'approved', 'comment': '', **self.seen(0)}); self.assertFalse(self.get('/api/data')['requirements_gate']['blocked'])

    def test_concurrent_review_status_change_and_removed_case_are_rejected(self):
        a = self.seen(1); self.post('/api/decision', {'index': 1, 'status': 'needs_fix', 'comment': 'вкладка B', **self.seen(1)})
        s, j = self.post('/api/decision', {'index': 1, 'status': 'approved', 'comment': '', **a}, ok=False)
        self.assertEqual(s, 409); self.assertIn('changed in another tab (now needs_fix)', j['error'])
        self.assertEqual(self.read('output/review_state.json')['reviews']['FEAT-MGR-002']['status'], 'needs_fix')
        last = self.seen(2); self.seed_proposal('FEAT-MGR-002'); self.removal('FEAT-MGR-002')  # другой кейс удалён — индексы сдвинулись
        s, j = self.post('/api/decision', {'index': 1, 'status': 'approved', 'comment': '', **last, 'key': 'FEAT-MGR-002'}, ok=False)
        self.assertEqual(s, 409); self.assertIn('list of test cases changed', j['error'])
        self.assertNotEqual(self.read('output/review_state.json')['reviews'].get('FEAT-MGR-003', {}).get('status'), 'approved')


class TestBaUpdateWriteFailure(TestBaUpdate):
    fail_at = 'replace:2'
    def test_write_failure_rolls_back_every_file(self):
        self.approve_all(); snap = self.snapshot(); self.gen_update(); self.apply(); tu = self.wait()
        self.assertEqual(tu['state'], 'failed'); self.assertIn('Simulated write failure', ' '.join(tu['errors']))
        self.assertEqual(self.snapshot(), snap)
        self.assertFalse(any(self.tmp.rglob('*.ba-new')) or any(self.tmp.rglob('*.ba-bak')) or (self.tmp / 'output/.ba_update_txn.json').exists())
    # остальные тесты родителя здесь не повторяются
    for _n in [n for n in dir(TestBaUpdate) if n.startswith('test_')]: locals()[_n] = None


class TestSaveWriteFailure(TestBaUpdate):
    fail_at = 'replace:1'
    def test_manual_save_write_failure_rolls_back_both_files(self):
        snap = self.snapshot(with_disc=True); s, j, _ = self.edit(1, self.qa_edit, ok=False)
        self.assertEqual(s, 500); self.assertEqual(self.snapshot(with_disc=True), snap)
        self.assertFalse(any(self.tmp.rglob('*.ba-new')) or any(self.tmp.rglob('*.ba-bak')) or (self.tmp / 'output/.ba_update_txn.json').exists())
    def test_removal_write_failure_rolls_back_every_file(self):
        self.seed_proposal(); snap = self.snapshot(with_disc=True); s, j = self.removal(ok=False)
        self.assertEqual(s, 500); self.assertEqual(self.snapshot(with_disc=True), snap); self.assertFalse((self.tmp / 'output/removed_cases.json').exists())
        self.assertFalse(any(self.tmp.rglob('*.ba-new')) or any(self.tmp.rglob('*.ba-bak')) or (self.tmp / 'output/.ba_update_txn.json').exists())
    for _n in [n for n in dir(TestBaUpdate) if n.startswith('test_')]: locals()[_n] = None


class TestBaUpdateCrash(TestBaUpdate):
    fail_at = 'crash:2'
    def test_crash_during_write_is_rolled_back_on_restart(self):
        self.approve_all(); snap = self.snapshot(); self.gen_update(); self.apply()
        self.proc.wait(30); self.assertEqual(self.proc.returncode, 3)  # процесс упал посреди записи
        self.assertTrue((self.tmp / 'output/.ba_update_txn.json').exists())
        self.proc.stdout.close(); self.fail_at = None; self.start()
        tu = self.get('/api/data') and self.issue()['test_update']
        self.assertEqual(tu['state'], 'failed'); self.assertIn('interrupted', tu['errors'][0])
        self.assertEqual(self.snapshot(), snap)
        self.assertFalse(any(self.tmp.rglob('*.ba-new')) or any(self.tmp.rglob('*.ba-bak')) or (self.tmp / 'output/.ba_update_txn.json').exists())
    for _n in [n for n in dir(TestBaUpdate) if n.startswith('test_')]: locals()[_n] = None
