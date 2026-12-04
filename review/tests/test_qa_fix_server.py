#!/usr/bin/env python3
"""Stage 6.1 — Fix with AI (QA FIX), backend: POST /api/qa_fix (start / retry / cancel), GET /api/qa_fix, история
output/qa_fixes.json, транзакция, Human Approval Gate, восстановление после перезапуска. AI подставной (QA_CLAUDE_BIN),
каждый тест — на временной копии проекта; реальные work/ и output/ не меняются, платных вызовов нет.

  python3 -m unittest review.tests.test_qa_fix_server -v
"""
import json, subprocess, sys, time, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_server as TS  # noqa: E402  (классы-тесты не импортируются по имени — discover не запустит их повторно)

FAKE = r"""#!/usr/bin/env python3
import json, os, sys, time
from pathlib import Path
args = sys.argv[1:]
assert '-p' in args and args[args.index('--tools') + 1] == '' and '--strict-mcp-config' in args, args
system = args[args.index('--system-prompt') + 1]
role = ('qrev' if 'MODE: QA_FIX_REVIEW' in system else 'qgen' if 'MODE: QA_FIX.' in system else
        'gen' if 'BA_UPDATE_GENERATOR' in system else 'rev' if 'BA_UPDATE_REVIEWER' in system else 'other')
d = Path(os.environ['FAKE_BA_DIR']); (d / 'calls').mkdir(exist_ok=True); n = len(list((d / 'calls').iterdir()))
inp = sys.stdin.read(); (d / 'calls' / f'{n:02d}_{role}.json').write_text(inp, encoding='utf-8')
(d / 'calls' / f'{n:02d}_{role}.system').write_text(system, encoding='utf-8')
if role == 'other' and not (d / 'fake_other.json').exists():  # перевод (Import to Qase, шаг 1): кириллица → латиница, числа и структура сохраняются
    import re
    tr = lambda v: re.sub('[а-яёА-ЯЁ]', 'e', v) if isinstance(v, str) else [tr(x) for x in v]
    out = {k: {f: tr(v) for f, v in c.items()} for k, c in json.loads(inp).items()}
    print(json.dumps({'type': 'result', 'is_error': False, 'result': '```json\n' + json.dumps(out, ensure_ascii=False) + '\n```'})); sys.exit(0)
assert 'QA_AGENT_RULES.md' in system
if (d / f'hold_{role}').exists():  # детерминированная синхронизация: вызов AI начат → ждём, пока тест снимет hold
    (d / f'held_{role}').write_text('1'); t0 = time.time()
    while (d / f'hold_{role}').exists() and time.time() - t0 < 30: time.sleep(0.02)
if (d / f'sleep_{role}').exists(): time.sleep(float((d / f'sleep_{role}').read_text()))
if (d / f'cli_error_{role}').exists():  # ошибка CLI (exit 1, is_error)
    print(json.dumps({'type': 'result', 'is_error': True, 'result': (d / f'cli_error_{role}').read_text(encoding='utf-8')})); sys.exit(1)
text = (d / f'fake_{role}.json').read_text(encoding='utf-8')
if text == '<empty>': text = ''
if text.lstrip().startswith('['):
    seq = json.loads(text); i = len(list((d / 'calls').glob(f'*_{role}.json'))) - 1; text = json.dumps(seq[min(i, len(seq) - 1)], ensure_ascii=False)
out = {'type': 'result', 'is_error': False, 'result': '```json\n' + text + '\n```', 'total_cost_usd': 0.0125,
       'usage': {'input_tokens': 900, 'output_tokens': 300, 'cache_read_input_tokens': 7000, 'cache_creation_input_tokens': 0}}
if (d / 'model_usage').exists():  # реальный CLI: usage — основная модель, modelUsage — все модели вызова
    out['modelUsage'] = {'main': {'inputTokens': 900, 'outputTokens': 300, 'cacheReadInputTokens': 7000, 'cacheCreationInputTokens': 0},
                         'aux': {'inputTokens': 100, 'outputTokens': 20, 'cacheReadInputTokens': 0, 'cacheCreationInputTokens': 50}}
print(json.dumps(out))
"""

KEY = 'FEAT-MGR-002'   # индекс 1, AC US2-AC-01
KEY_BA = 'QASE-101'    # индекс 0, AC BA1-AC-1 (вопрос REQ-001)


class QaFixCase(TS.ServerCase):
    fail_at = None
    setUp = TS.TestBaUpdate.setUp
    FILES = ('output/draft/cases.json', 'work/cases_compact.json', 'output/review_state.json', 'output/ai_reviews.json', 'output/qa_fixes.json')

    def extra_env(self):
        fake = self.tmp / 'fake_claude.py'; fake.write_text(FAKE, encoding='utf-8'); fake.chmod(0o755)
        env = {'QA_CLAUDE_BIN': str(fake), 'FAKE_BA_DIR': str(self.tmp)}
        if self.fail_at: env['QA_BA_TEST_FAIL_AT'] = self.fail_at
        return env

    # --- подставной AI
    def fake(self, role, obj): (self.tmp / f'fake_{role}.json').write_text(obj if isinstance(obj, str) else json.dumps(obj, ensure_ascii=False), encoding='utf-8')
    def rev(self, verdict='PASS', findings=(), check='addressed'):
        self.fake('rev', {'verdict': 'PASS', 'summary': 'ok', 'findings': []})
        self.fake('qrev', {'verdict': verdict, 'summary': 'Изменение соответствует комментарию', 'comment_check': check, 'findings': list(findings)})
    def sleep(self, role, s): (self.tmp / f'sleep_{role}').write_text(str(s))
    # hold / held / release: AI-вызов роли останавливается в известной точке (контекст собран, вызов начат) до release — без фиксированных пауз
    def hold(self, role): (self.tmp / f'held_{role}').unlink(missing_ok=True); (self.tmp / f'hold_{role}').write_text('1'); self.addCleanup(self.release, role)
    def release(self, role): (self.tmp / f'hold_{role}').unlink(missing_ok=True)
    def held(self, role, timeout=30):
        end = time.time() + timeout
        while time.time() < end:
            if (self.tmp / f'held_{role}').exists(): return
            time.sleep(0.02)
        raise AssertionError(f'AI call {role} did not start')
    def ba_idle(self, timeout=40):
        end = time.time() + timeout
        while time.time() < end:
            if not self.get('/api/data')['ba_update']['running']: return
            time.sleep(0.1)
        raise AssertionError('BA Update did not finish')
    def calls(self, role=None): return sorted(p.name for p in (self.tmp / 'calls').glob('*.json') if role is None or p.name.endswith(f'_{role}.json')) if (self.tmp / 'calls').exists() else []

    def compact(self): return {c['key']: c for c in self.read('work/cases_compact.json')['cases']}
    def draft(self): return {c['case_key']: c for c in self.read('output/draft/cases.json')['cases']}
    def state(self): return self.read('output/review_state.json', {'reviews': {}})['reviews']
    def snapshot(self): return {f: (self.tmp / f).read_bytes() if (self.tmp / f).exists() else None for f in self.FILES}

    def fixed(self, key=KEY, expected='Пометка снята, показано сообщение об успешной отмене', **over):
        c = json.loads(json.dumps(self.compact()[key])); c['steps'][1][2] = expected; c.update(over); return c

    def gen(self, outcome='changes', case=None, **over):
        g = {'outcome': outcome, 'rationale': 'Уточнён ожидаемый результат шага 2 по комментарию QA.',
             'applied': [{'request': 'Уточнить шаг 2', 'change': 'Ожидаемый результат шага 2 уточнён'}] if outcome == 'changes' else [],
             'unapplied': [], 'closed_questions': [], 'conflicts': []}
        if outcome == 'changes': g['case'] = case if case is not None else self.fixed()
        g.update(over); self.fake('qgen', g); return g

    def seen(self, i):
        d = self.get('/api/data'); return {'key': d['draft']['cases'][i]['case_key'], 'base_fingerprint': d['fingerprints'][str(i)]}

    def fix(self, i=1, comment='Уточни ожидаемый результат шага 2', case=None, ok=True, **kw):
        body = {'action': 'start', 'index': i, 'comment': comment, **self.seen(i), **kw}
        if case is not None: body['case'] = case
        return self.post('/api/qa_fix', body, ok=ok)

    def wait(self, timeout=40):
        end = time.time() + timeout
        while time.time() < end:
            q = self.get('/api/qa_fix')
            if not q['running'] and all(r['status'] != 'running' for r in q['runs']): return q['runs'][0] if q['runs'] else None
            time.sleep(0.2)
        raise AssertionError('Fix with AI did not finish')

    def approve(self, i):
        d = self.get('/api/data'); return self.post('/api/decision', {'index': i, 'status': 'approved', 'comment': d['state']['reviews'].get(str(i), {}).get('comment', ''),
                                                                     'key': d['draft']['cases'][i]['case_key'], 'fingerprint': d['fingerprints'][str(i)]})

    def approve_all(self):
        for i in range(3): self.approve(i)

    def gate(self): return self.get('/api/data')['requirements_gate']

    def manual(self, i=1):
        c = json.loads(json.dumps(self.get('/api/data')['draft']['cases'][i]))
        c['preconditions'] = 'Клиент помечен (правка QA перед Fix with AI).'; return c


class TestQaFixOutcomes(QaFixCase):
    def test_tokens_count_every_model_of_the_cli_call(self):
        (self.tmp / 'model_usage').write_text('1'); self.gen(); self.rev(); self.fix(); r = self.wait()
        self.assertEqual(r['status'], 'completed', r)
        self.assertEqual(r['usage'], {'input_tokens': 2000, 'output_tokens': 640, 'cache_read_input_tokens': 14000, 'cache_creation_input_tokens': 100})
        self.assertEqual(r['cost_usd'], 0.025)

    def test_success_saves_manual_edit_first_then_ai_change_with_history_and_gate(self):
        self.approve_all(); before = self.draft()[KEY]; qase_before = {k: c.get('id') for k, c in self.draft().items()}
        manual = self.manual(); self.gen(case=self.fixed(preconditions='Клиент помечен (правка QA перед Fix with AI).'))
        _, j = self.fix(case=manual)
        self.assertTrue(j['saved']); self.assertEqual(j['run']['status'], 'running')
        r = self.wait(); self.assertEqual(r['status'], 'completed', r)
        # история
        for f in ('run_id', 'key', 'comment', 'before', 'after', 'base_fingerprint', 'after_fingerprint', 'applied', 'unapplied', 'generator', 'reviewer',
                  'started_at', 'finished_at', 'duration_s', 'ai_calls', 'usage', 'cost_usd', 'changed_fields', 'attempt'):
            self.assertIn(f, r)
        self.assertEqual((r['key'], r['ai_calls'], r['cost_usd'], r['usage']['input_tokens'], r['reviewer']['verdict'], r['attempt']), (KEY, 2, 0.025, 1800, 'PASS', 1))
        self.assertEqual(r['changed_fields'], ['steps']); self.assertTrue(r['manual_edits_saved'])
        self.assertEqual(r['before']['preconditions'], 'Клиент помечен (правка QA перед Fix with AI).')  # AI получил сохранённую версию с правкой QA
        # данные: правка QA и изменение AI в обоих файлах, защищённые поля и Qase ID на месте
        d = self.draft()[KEY]; c = self.compact()[KEY]
        self.assertEqual(d['steps'][1]['expected_result'], 'Пометка снята, показано сообщение об успешной отмене')
        self.assertEqual(d['preconditions'], 'Клиент помечен (правка QA перед Fix with AI).'); self.assertEqual(c['steps'][1][2], d['steps'][1]['expected_result'])
        for f in ('case_key', 'source_ref', 'severity', 'status', 'custom_fields', 'automation'): self.assertEqual(d.get(f), before.get(f), f)
        self.assertEqual(c['ac'], ['US2-AC-01']); self.assertEqual({k: x.get('id') for k, x in self.draft().items()}, qase_before)
        # Approval: сброшен только у этого кейса, пометка qa_fix, комментарий QA сохранён
        st = self.state(); self.assertEqual((st[KEY]['status'], st[KEY]['comment'], st[KEY]['qa_fix']['run_id']), ('pending', 'Уточни ожидаемый результат шага 2', r['run_id']))
        self.assertEqual(st[KEY_BA]['status'], 'approved'); self.assertEqual(self.read('output/ai_reviews.json')[KEY]['source'], 'qa_fix')
        # AI получил только свой режим и минимальный контекст
        sysq = (self.tmp / 'calls' / self.calls('qgen')[0].replace('.json', '.system')).read_text(encoding='utf-8')
        self.assertIn('QA FIX mode (', sysq); self.assertNotIn('BA UPDATE mode (', sysq); self.assertNotIn('GENERATE mode (inputs', sysq)
        ctx = json.loads((self.tmp / 'calls' / self.calls('qgen')[0]).read_text(encoding='utf-8'))
        self.assertEqual((ctx['mode'], ctx['case']['key'], [a['id'] for a in ctx['acceptance_criteria']]), ('QA_FIX', KEY, ['US2-AC-01']))
        self.assertNotIn(KEY, [o['key'] for o in ctx['other_cases']])
        # Gate до Approve, в т.ч. Needs Fix; после Approve — свободно
        self.assertIn(f'{KEY}: test case changed by Fix with AI awaits QA approval', self.gate()['reasons'])
        self.assertEqual(self.post('/api/export', {}, ok=False)[0], 409)
        dd = self.get('/api/data'); self.post('/api/decision', {'index': 1, 'status': 'needs_fix', 'comment': 'ещё', 'key': KEY, 'fingerprint': dd['fingerprints']['1']})
        self.assertIn(f'{KEY}: test case changed by Fix with AI awaits QA approval (Needs Fix)', self.gate()['reasons'])
        self.approve(1); self.assertFalse(self.gate()['blocked']); self.assertNotIn('qa_fix', self.state()[KEY])
        # build_qase.py не теряет изменение
        b = subprocess.run([sys.executable, 'scripts/build_qase.py'], cwd=self.tmp, capture_output=True, text=True); self.assertEqual(b.returncode, 0, b.stdout + b.stderr)
        self.assertEqual(self.draft()[KEY]['steps'][1]['expected_result'], 'Пометка снята, показано сообщение об успешной отмене')
        self.assertEqual(self.draft()[KEY]['preconditions'], 'Клиент помечен (правка QA перед Fix with AI).')

    def test_partial_saves_valid_change_and_keeps_unapplied(self):
        self.approve_all()
        self.gen(unapplied=[{'request': 'Добавить точный текст ошибки', 'reason': 'missing_information', 'detail': 'Текста нет в источниках'}])
        self.rev(check='partial'); self.fix(comment='Уточни шаг 2 и добавь точный текст ошибки')
        r = self.wait(); self.assertEqual(r['status'], 'partial', r)
        self.assertEqual([u['reason'] for u in r['unapplied']], ['missing_information'])
        self.assertEqual(self.state()[KEY]['status'], 'pending'); self.assertTrue(self.gate()['blocked'])

    def test_unsupported_field_request_goes_to_unapplied(self):
        self.gen(); self.fix(comment='Уточни шаг 2 и поставь Severity critical')
        r = self.wait(); self.assertEqual(r['status'], 'partial', r)
        self.assertEqual(r['unapplied'][0]['reason'], 'unsupported_field'); self.assertEqual(self.draft()[KEY]['severity'], 'normal')

    def test_no_changes_keeps_approval_and_writes_no_diff(self):
        self.approve_all(); d0 = self.snapshot()
        self.gen('no_changes', rationale='Шаг 2 уже содержит требуемое.'); self.fix(comment='Проверь шаг 2')
        r = self.wait(); self.assertEqual(r['status'], 'no_changes', r)
        self.assertIsNone(r.get('after')); self.assertEqual(self.calls('qrev'), [])
        d1 = self.snapshot()
        for f in ('output/draft/cases.json', 'work/cases_compact.json', 'output/ai_reviews.json'): self.assertEqual(d1[f], d0[f], f)
        self.assertEqual(self.state()[KEY]['status'], 'approved')  # только комментарий сохранён, Approval не сброшен
        self.assertEqual(self.get('/api/data')['state']['reviews']['1']['status'], 'approved'); self.assertFalse(self.gate()['blocked'])

    def test_identical_case_from_ai_is_no_changes(self):
        self.approve_all(); self.gen(case=self.compact()[KEY]); self.fix()
        r = self.wait(); self.assertEqual(r['status'], 'no_changes'); self.assertEqual(self.state()[KEY]['status'], 'approved')

    def test_conflict_writes_nothing_blocks_and_cancel_keeps_manual_edit_without_restoring_approval(self):
        self.approve_all()
        self.gen('conflict', rationale='Комментарий противоречит AC.', conflicts=[{'request': 'Убрать подтверждение', 'source': 'US2-AC-01', 'detail': 'AC требует подтверждение'}])
        self.fix(case=self.manual(), comment='Убери подтверждение'); saved = self.snapshot()
        r = self.wait(); self.assertEqual(r['status'], 'conflict', r); self.assertIn('US2-AC-01', r['errors'][0])
        for f in ('output/draft/cases.json', 'work/cases_compact.json', 'output/review_state.json'): self.assertEqual(self.snapshot()[f], saved[f], f)
        self.assertEqual(self.draft()[KEY]['preconditions'], 'Клиент помечен (правка QA перед Fix with AI).')
        self.assertIn(f'{KEY}: Fix with AI ended with conflict — click Retry or Cancel', self.gate()['reasons'])
        s, j = self.fix(ok=False); self.assertEqual(s, 409); self.assertIn('Retry or Cancel', j['error'])
        _, j = self.post('/api/qa_fix', {'action': 'cancel', 'run_id': r['run_id']}); self.assertEqual(j['run']['status'], 'cancelled')
        self.assertFalse(self.gate()['blocked']); self.assertEqual(self.state()[KEY]['status'], 'pending')  # Approval не возвращается
        self.assertEqual(self.draft()[KEY]['preconditions'], 'Клиент помечен (правка QA перед Fix with AI).')
        self.assertEqual(self.post('/api/qa_fix', {'action': 'cancel', 'run_id': r['run_id']}, ok=False)[0], 409)


class TestQaFixValidation(QaFixCase):
    def test_save_error_means_no_ai_call(self):
        seen = self.seen(1); m = self.manual(); self.post('/api/save', {'index': 1, 'case': m, **seen})  # другая вкладка сохранила раньше
        self.gen(); s, j = self.post('/api/qa_fix', {'action': 'start', 'index': 1, 'comment': 'x', 'case': m, **seen}, ok=False)
        self.assertEqual(s, 409); self.assertTrue(j['stale']); self.assertFalse(j['ai_called']); self.assertEqual(self.calls(), [])
        s, j = self.fix(comment='   ', ok=False); self.assertEqual(s, 400); self.assertEqual(self.calls(), [])
        s, j = self.fix(case='x', ok=False); self.assertEqual(s, 400); self.assertEqual(self.calls(), [])

    def test_ai_error_keeps_manual_edits(self):
        self.approve_all(); self.fake('qgen', 'Извините, не могу ответить JSON'); self.fix(case=self.manual())
        r = self.wait(); self.assertEqual(r['status'], 'failed'); self.assertIn('not JSON', r['errors'][0])
        self.assertEqual(self.draft()[KEY]['preconditions'], 'Клиент помечен (правка QA перед Fix with AI).')
        self.assertEqual(self.compact()[KEY]['preconditions'], 'Клиент помечен (правка QA перед Fix with AI).')
        self.assertEqual(self.state()[KEY]['status'], 'pending'); self.assertNotIn('qa_fix', self.state()[KEY])
        self.assertIn(f'{KEY}: Fix with AI ended with failed — click Retry or Cancel', self.gate()['reasons'])

    def test_protected_fields_are_rejected(self):
        for over in ({'ac': ['BA1-AC-1']}, {'suite': ['Other']}, {'key': 'NEW-1'}, {'status': 'actual'}):
            with self.subTest(over=over):
                for r in self.get('/api/qa_fix')['runs']:
                    if r['status'] == 'failed': self.post('/api/qa_fix', {'action': 'cancel', 'run_id': r['run_id']})
                c = self.fixed(); c.update(over); self.gen(case=c); self.fix(); r = self.wait()
                self.assertEqual(r['status'], 'failed'); self.assertIn('Generator answer rejected', r['errors'][0])
                self.assertEqual(self.draft()[KEY]['steps'][1]['expected_result'], 'Пометка снята')

    def test_lint_failure_blocks_only_new_errors(self):
        c = self.fixed(description='Open the client card and cancel the mark. Expected result: the mark is removed and a message is shown.')
        self.gen(case=c); self.fix(); r = self.wait()
        self.assertEqual(r['status'], 'failed', r); self.assertIn('Lint', r['errors'][0]); self.assertEqual(self.calls('qrev'), [])
        self.assertEqual(self.draft()[KEY]['steps'][1]['expected_result'], 'Пометка снята')

    def test_reviewer_skipped_for_priority_only(self):
        self.gen(case=self.fixed(expected='Пометка снята', priority='medium')); self.fix(comment='Поставь приоритет medium')
        r = self.wait(); self.assertEqual(r['status'], 'completed', r); self.assertTrue(r['reviewer']['skipped']); self.assertEqual(self.calls('qrev'), [])
        self.assertEqual(r['ai_calls'], 1); self.assertEqual(self.draft()[KEY]['priority'], 'medium')

    def test_blocking_reviewer_rejects_change(self):
        self.approve_all(); snap = self.snapshot()
        self.gen(); self.rev('NEEDS_FIX', [{'field': 'steps', 'severity': 'high', 'blocking': True, 'comment': 'Сообщение не из источников'}])
        self.fix(); r = self.wait()
        self.assertEqual(r['status'], 'failed'); self.assertEqual(r['error_phase'], 'reviewing'); self.assertEqual(r['reviewer']['verdict'], 'NEEDS_FIX')
        self.assertIn('Сообщение не из источников', ' '.join(r['errors']))
        for f in ('output/draft/cases.json', 'work/cases_compact.json', 'output/ai_reviews.json'): self.assertEqual(self.snapshot()[f], snap[f], f)

    def test_reviewer_pass_with_blocking_finding_is_not_accepted(self):
        self.gen(); self.rev('PASS', [{'field': 'steps', 'severity': 'high', 'blocking': True, 'comment': 'Потеряна проверка'}])
        self.fix(); r = self.wait(); self.assertEqual(r['status'], 'failed'); self.assertIn('PASS with blocking', ' '.join(r['errors']))


class TestQaFixConcurrency(QaFixCase):
    def test_redelivered_request_and_repeat_do_not_call_ai_again(self):
        self.gen(); _, j1 = self.fix(request_id='req-1'); r = self.wait()
        _, j2 = self.post('/api/qa_fix', {'action': 'start', 'index': 1, 'comment': 'Уточни ожидаемый результат шага 2', 'request_id': 'req-1', 'key': KEY, 'base_fingerprint': 'old'})
        self.assertTrue(j2['already']); self.assertEqual(j2['run']['run_id'], j1['run']['run_id'])
        _, j3 = self.fix(); self.assertTrue(j3['already']); self.assertFalse(j3['ai_called'])  # тот же кейс и комментарий уже обработаны
        self.assertEqual(len(self.calls('qgen')), 1); self.assertEqual(len(self.get('/api/qa_fix')['runs']), 1)

    def test_force_is_a_conscious_new_run_but_request_id_still_dedups(self):
        self.gen(); self.fix(); r1 = self.wait()
        _, j = self.fix(); self.assertEqual((j['already'], j['reason']), (True, 'same_comment'))
        self.gen(case=self.fixed(expected='Пометка снята, показано сообщение и запись в истории'))
        _, j = self.fix(force=True, request_id='again-1'); self.assertFalse(j.get('already')); self.assertTrue(j['run']['forced'])
        r2 = self.wait(); self.assertEqual(r2['status'], 'completed'); self.assertNotEqual(r2['run_id'], r1['run_id'])
        _, j = self.post('/api/qa_fix', {'action': 'start', 'index': 1, 'comment': 'x', 'force': True, 'request_id': 'again-1', 'key': KEY, 'base_fingerprint': 'old'})
        self.assertEqual((j['already'], j['reason']), (True, 'request_id')); self.assertEqual(len(self.calls('qgen')), 2)
        h = self.get('/api/data')['qa_fix']['history'][KEY]
        self.assertEqual([x['status'] for x in h], ['completed', 'completed']); self.assertTrue(h[-1]['has_diff']); self.assertNotIn('before', h[-1])
        self.assertEqual(h[-1]['reviewer']['verdict'], 'PASS')

    def test_retry_is_new_attempt_with_current_version(self):
        self.fake('qgen', ['not json', None]); self.fix(); r1 = self.wait(); self.assertEqual(r1['status'], 'failed')
        self.gen(); _, j = self.post('/api/qa_fix', {'action': 'retry', 'index': 1, 'run_id': r1['run_id'], **self.seen(1)})
        self.assertEqual((j['run']['attempt'], j['run']['retry_of']), (2, r1['run_id']))
        r2 = self.wait(); self.assertEqual(r2['status'], 'completed', r2)
        runs = {r['run_id']: r for r in self.get('/api/qa_fix')['runs']}
        self.assertEqual(runs[r1['run_id']]['resolution']['action'], 'retried'); self.assertFalse(any('Retry' in x for x in self.gate()['reasons']))
        s, _ = self.post('/api/qa_fix', {'action': 'retry', 'index': 1, 'run_id': r1['run_id'], **self.seen(1)}, ok=False); self.assertEqual(s, 409)

    def test_cancel_not_available_while_running_or_after_success(self):
        self.gen(); self.hold('qgen'); _, j = self.fix(); self.held('qgen')
        self.assertEqual(self.post('/api/qa_fix', {'action': 'cancel', 'run_id': j['run']['run_id']}, ok=False)[0], 409)
        self.assertIn(f'{KEY}: Fix with AI is running', self.gate()['reasons'])
        self.release('qgen'); r = self.wait(); self.assertEqual(self.post('/api/qa_fix', {'action': 'cancel', 'run_id': r['run_id']}, ok=False)[0], 409)

    def test_shared_lock_with_ba_update(self):
        self.gen(); self.hold('qgen'); self.fix(); self.held('qgen')
        s, j = self.post('/api/qa_fix', {'action': 'start', 'index': 2, 'comment': 'x', **self.seen(2)}, ok=False); self.assertEqual(s, 409); self.assertIn('Fix with AI', j['error'])
        s, j = self.post('/api/requirements_apply', {'id': 'REQ-001', 'decision': 'Пометка требует MFA.'}, ok=False); self.assertEqual(s, 409)
        self.assertIn('QA FIX', j['error']); self.assertIsNone(self.get('/api/data')['ba_update']['running'])
        s, _ = self.post('/api/job_select', {'id': 'legacy'}, ok=False); self.assertEqual(s, 409)
        self.release('qgen'); self.wait()
        # и наоборот: во время BA Update Fix with AI не стартует
        self.fake('gen', {'decision_version': 1, 'outcome': 'no_changes', 'rationale': 'нет', 'updated': [], 'created': [], 'remove_proposals': []}); self.hold('gen')
        self.post('/api/requirements_apply', {'id': 'REQ-001', 'decision': 'Пометка требует MFA.'}); self.held('gen')
        s, j = self.fix(i=2, comment='x', ok=False); self.assertEqual(s, 409); self.assertIn('BA Update', j['error']); self.assertFalse(j['ai_called'])
        self.release('gen'); self.ba_idle(); self.assertEqual(len(self.calls('qgen')), 1)  # AI для QA FIX не вызывался

    def test_change_in_another_tab_is_conflict_and_keeps_that_save(self):
        self.gen(); self.hold('qgen'); self.fix(); self.held('qgen')
        c = self.manual(); c['title'] = 'Фича: отменить пометку (другая вкладка)'; self.post('/api/save', {'index': 1, 'case': c, **self.seen(1)})
        self.release('qgen'); r = self.wait(); self.assertEqual(r['status'], 'conflict', r); self.assertIn('changed during Fix with AI', ' '.join(r['errors']))
        self.assertEqual(self.draft()[KEY]['title'], 'Фича: отменить пометку (другая вкладка)'); self.assertEqual(self.draft()[KEY]['steps'][1]['expected_result'], 'Пометка снята')

    def test_comment_changed_during_run_is_conflict(self):
        self.gen(); self.hold('qgen'); self.fix(); self.held('qgen')
        self.post('/api/comment', {'index': 1, 'key': KEY, 'comment': 'Другой комментарий'})
        self.release('qgen'); r = self.wait(); self.assertEqual(r['status'], 'conflict'); self.assertIn('QA comment was changed', ' '.join(r['errors']))

    def test_changed_ba_decision_is_conflict(self):
        c = self.fixed(KEY_BA, expected='Клиент помечен, показано подтверждение'); self.gen(case=c); self.hold('qgen')
        self.fix(i=0, comment='Уточни шаг 2'); self.held('qgen')  # контекст и подпись решений BA уже сняты, генератор работает
        self.post('/api/requirements_resolution', {'id': 'REQ-001', 'status': 'resolved', 'decision': 'MFA не требуется.', 'confirm': True})
        self.release('qgen'); r = self.wait(); self.assertEqual(r['status'], 'conflict', r); self.assertIn('Requirements Review decision changed', ' '.join(r['errors']))
        self.assertEqual(self.draft()[KEY_BA]['steps'][1]['expected_result'], 'Клиент помечен')


class TestQaFixExportGate(QaFixCase):
    def test_every_export_and_cli_path_is_blocked(self):
        run = lambda *a: subprocess.run([sys.executable, *a], cwd=self.tmp, capture_output=True, text=True)
        self.approve_all(); self.post('/api/export', {}); self.assertEqual(run('scripts/dashboard_adapter.py', 'approved').returncode, 0)
        self.gen(); self.fix(); self.wait()
        self.assertEqual(self.post('/api/export', {}, ok=False)[0], 409)
        self.assertEqual(self.post('/api/export_qase', {}, ok=False)[0], 422)
        self.assertEqual(self.raw('/api/export/download')[0], 409)
        self.assertEqual(self.post('/api/translate', {}, ok=False)[0], 409)
        self.assertEqual(self.raw('/api/translate/download')[0], 409)
        self.assertEqual(self.post('/api/qase/import', {'confirm': True, 'project': 'X'}, ok=False)[0], 409)
        for a in (('scripts/dashboard_adapter.py', 'approved'), ('scripts/translate.py', 'extract')):
            r = run(*a); self.assertNotEqual(r.returncode, 0, a); self.assertIn('Fix with AI', r.stdout + r.stderr)
        self.approve(1); self.assertFalse(self.gate()['blocked'])
        r = run('scripts/dashboard_adapter.py', 'approved'); self.assertNotEqual(r.returncode, 0); self.assertIn('outdated', r.stdout + r.stderr)  # старый экспорт
        self.post('/api/export', {}); self.assertEqual(run('scripts/dashboard_adapter.py', 'approved').returncode, 0)
        self.assertIn('показано сообщение об успешной отмене', json.dumps(self.read('output/approved/approved_cases.json'), ensure_ascii=False))

    def test_cli_gate_sees_running_fix(self):
        self.gen(); self.hold('qgen'); self.fix(); self.held('qgen')
        r = subprocess.run([sys.executable, 'scripts/dashboard_adapter.py', 'approved'], cwd=self.tmp, capture_output=True, text=True)
        self.assertNotEqual(r.returncode, 0); self.assertIn('Fix with AI is running', r.stdout + r.stderr); self.release('qgen'); self.wait()

    def test_manual_save_after_ai_keeps_gate_until_approve(self):
        self.gen(); self.fix(); self.wait()
        c = self.get('/api/data')['draft']['cases'][1]; c['title'] = 'Фича: отменить пометку клиента (правка QA)'; self.post('/api/save', {'index': 1, 'case': c, **self.seen(1)})
        self.assertIn('qa_fix', self.state()[KEY]); self.assertTrue(self.gate()['blocked'])
        self.approve(1); self.assertFalse(self.gate()['blocked'])


class TestQaFixWriteFailure(QaFixCase):
    fail_at = 'replace:3'  # Save QA пишет ≤ 3 файлов (индексы 0–2): сбой только в транзакции Fix with AI
    def test_write_failure_rolls_back_ai_change_but_keeps_manual_save(self):
        self.approve_all(); self.gen(); self.fix(case=self.manual()); saved = None
        r = self.wait(); self.assertEqual(r['status'], 'failed', r); self.assertIn('rolled back', r['errors'][0])
        self.assertEqual(self.draft()[KEY]['preconditions'], 'Клиент помечен (правка QA перед Fix with AI).')
        self.assertEqual(self.draft()[KEY]['steps'][1]['expected_result'], 'Пометка снята'); self.assertEqual(self.compact()[KEY]['steps'][1][2], 'Пометка снята')
        self.assertNotIn('qa_fix', self.state()[KEY]); self.assertFalse(any(self.tmp.rglob('*.ba-new')) or any(self.tmp.rglob('*.ba-bak')))
        self.assertFalse((self.tmp / 'output/.ba_update_txn.json').exists()); del saved


class TestQaFixSaveWriteFailure(QaFixCase):
    fail_at = 'replace:1'  # сбой записи самого Save (cases_compact.json)
    def test_save_failure_means_no_ai_call_and_nothing_written(self):
        snap = self.snapshot(); self.gen()
        s, j = self.fix(case=self.manual(), ok=False)
        self.assertEqual(s, 500); self.assertFalse(j['saved']); self.assertFalse(j['ai_called']); self.assertIn('Not saved', j['error'])
        self.assertEqual(self.calls(), []); self.assertEqual(self.snapshot(), snap); self.assertEqual(self.get('/api/qa_fix')['runs'], [])


class TestQaFixCrash(QaFixCase):
    fail_at = 'crash:3'
    def test_crash_during_write_rolls_back_and_does_not_recall_ai(self):
        self.approve_all(); self.gen(); self.fix(case=self.manual())
        self.proc.wait(30); self.assertEqual(self.proc.returncode, 3); self.assertTrue((self.tmp / 'output/.ba_update_txn.json').exists())
        n = len(self.calls()); self.proc.stdout.close(); self.fail_at = None; self.start()
        q = self.get('/api/qa_fix'); r = q['runs'][0]
        self.assertEqual(r['status'], 'failed'); self.assertTrue(r['interrupted']); self.assertIn('rolled back', r['errors'][0]); self.assertIn('Retry', r['errors'][0])
        self.assertEqual(len(self.calls()), n)  # платный AI не вызывается автоматически
        self.assertEqual(self.draft()[KEY]['preconditions'], 'Клиент помечен (правка QA перед Fix with AI).')
        self.assertEqual(self.draft()[KEY]['steps'][1]['expected_result'], 'Пометка снята')
        self.assertFalse(any(self.tmp.rglob('*.ba-new')) or any(self.tmp.rglob('*.ba-bak')) or (self.tmp / 'output/.ba_update_txn.json').exists())
        self.gen(); self.post('/api/qa_fix', {'action': 'retry', 'index': 1, 'run_id': r['run_id'], **self.seen(1)})
        self.assertEqual(self.wait()['status'], 'completed')


class TestQaFixRestart(QaFixCase):
    def test_restart_during_generator_or_reviewer_marks_failed(self):
        for role in ('qgen', 'qrev'):
            with self.subTest(role=role):
                for r in self.get('/api/qa_fix')['runs']:
                    if r['status'] == 'failed' and not r.get('resolution'): self.post('/api/qa_fix', {'action': 'cancel', 'run_id': r['run_id']})
                self.gen(); self.rev(); self.hold(role); _, j = self.fix(comment=f'Уточни шаг 2 ({role})'); self.held(role)
                n = len(self.calls()); self.proc.terminate(); self.proc.wait(5); self.proc.stdout.close(); self.release(role); self.start()
                r = next(x for x in self.get('/api/qa_fix')['runs'] if x['run_id'] == j['run']['run_id'])
                self.assertEqual(r['status'], 'failed'); self.assertEqual(r['error_phase'], 'generating' if role == 'qgen' else 'reviewing')
                self.assertIn('interrupted', r['errors'][0]); time.sleep(0.5); self.assertEqual(len(self.calls()), n)
                self.assertEqual(self.draft()[KEY]['steps'][1]['expected_result'], 'Пометка снята')


if __name__ == '__main__':
    unittest.main()
