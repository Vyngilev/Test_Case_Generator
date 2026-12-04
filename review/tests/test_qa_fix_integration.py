"""Stage 6.3 — интеграция Fix with AI (QA FIX) с BA Update, Human Approval Gate, восстановлением после ошибок и Qase JSON.
Всё на временной копии проекта с подставным Claude CLI (test_qa_fix_server.FAKE): реальных AI-вызовов и обращений к Qase нет.
Запуск: python3 -m unittest discover -s review/tests"""
import json
import re
import subprocess
import sys
import time
import unittest

import test_qa_fix_server as TQ

KEY, KEY_BA = TQ.KEY, TQ.KEY_BA  # FEAT-MGR-002 (индекс 1), QASE-101 (индекс 0, AC BA1-AC-1, вопрос REQ-001)
# Поля Dashboard-кейса, которые не меняют ни Fix with AI, ни BA Update (меняет только QA в Dashboard или Qase)
PROTECTED = ('case_key', 'id', 'severity', 'status', 'type', 'automation', 'custom_fields', 'suite_id', 'is_flaky', 'behavior', 'source_ref')
# Служебные данные QA FIX / BA Update не должны попадать в Qase JSON
SERVICE_RE = re.compile(r'"(qa_fix|run_id|ba_update|request_id|base_fingerprint|resolution|comment_hash|qa_fixes)"')


class Base(TQ.QaFixCase):
    def ba_wait(self, iid='REQ-001', timeout=40):
        end = time.time() + timeout
        while time.time() < end:
            d = self.get('/api/data'); x = next(i for i in d['discrepancies']['items'] if i['id'] == iid)
            if (x.get('test_update') or {}).get('state') != 'updating' and not d['ba_update']['running']: return x.get('test_update') or {}
            time.sleep(0.1)
        raise AssertionError('BA Update did not finish')

    def ba_case(self, key=KEY_BA, **over):
        c = json.loads(json.dumps(self.compact()[key])); c.update(over); return c

    def ba_update(self, case, decision, version=1, iid='REQ-001', key=KEY_BA):
        self.fake('gen', {'decision_version': version, 'outcome': 'changes', 'rationale': 'Решение BA.', 'created': [], 'remove_proposals': [],
                          'updated': [{'key': key, 'reason': 'Решение BA v%d' % version, 'case': case}]})
        self.rev(); self.post('/api/requirements_apply', {'id': iid, 'decision': decision}); return self.ba_wait(iid)

    def consistent(self):
        """cases.json и cases_compact.json описывают одни и те же кейсы одинаково (build_qase.py ничего не потеряет)."""
        d, c = self.draft(), self.compact()
        self.assertEqual(set(d), set(c))
        for k in d:
            self.assertEqual([[s['action'], s.get('data') or '', s['expected_result']] for s in d[k]['steps']], [list(s) for s in c[k]['steps']], k)
            for f in ('title', 'description', 'priority'): self.assertEqual(d[k][f], c[k][f], (k, f))
            self.assertEqual(d[k].get('preconditions') or '', c[k].get('preconditions') or '', k)

    def run_cli(self, *a): return subprocess.run([sys.executable, *a], cwd=self.tmp, capture_output=True, text=True)


class TestE2EWorkflow(Base):
    """Генерация → Requirements Review → BA Update v1 → QA Approval → ручная правка + Fix with AI → Approval → BA Update v2 →
    повторный Fix with AI → финальное согласование → перевод → Qase JSON → готовность к импорту (без Qase API)."""

    def test_full_cycle_keeps_every_agreed_change(self):
        K = KEY_BA; d0 = self.draft()[K]; prot0 = {f: d0.get(f) for f in PROTECTED}
        # 1–2. Кейсы сгенерированы (build_qase.py в setUp), вопрос BA открыт
        lint = self.run_cli('scripts/lint_cases.py').stdout  # синтетическая задача без реестра источников: других ошибок lint быть не должно
        self.assertEqual([x for x in re.findall(r'^ - (.+)$', lint, re.M) if 'source_registry' not in x], [], lint)
        self.assertIn('REQ-001', [x['id'] for x in self.get('/api/data')['discrepancies']['items']])
        # 3–5. Решение BA v1 → BA Update → Diff
        c = self.ba_case(); c['steps'][1][2] = 'Клиент помечен после ввода MFA-кода'
        tu = self.ba_update(c, 'Пометка клиента требует MFA-кода.'); self.assertEqual(tu['state'], 'updated', tu)
        ev = self.get('/api/data')['ba_changes'][K]['events']
        self.assertEqual((ev[0]['before']['steps'][1]['expected_result'], ev[0]['after']['steps'][1]['expected_result']), ('Клиент помечен', 'Клиент помечен после ввода MFA-кода'))
        # 6. QA Approval
        self.approve(0); self.assertEqual(self.state()[K]['status'], 'approved')
        # 7–9. Ручная правка + QA Comment + Fix with AI (одним запросом)
        m = self.manual(0); c = self.ba_case(preconditions=m['preconditions']); c['steps'][2][2] = 'Статус Compromised сохраняется, в истории пометок есть запись'
        self.gen(case=c); self.rev(); _, j = self.fix(i=0, comment='Добавь проверку записи в истории пометок', case=m)
        self.assertTrue(j['saved']); r1 = self.wait(); self.assertEqual(r1['status'], 'completed', r1)
        # 10. QA FIX Diff: before = версия после ручной правки (с MFA из BA v1), after = + изменение AI
        self.assertEqual((r1['before']['preconditions'], r1['before']['steps'][1]['expected_result']), (m['preconditions'], 'Клиент помечен после ввода MFA-кода'))
        self.assertEqual(r1['after']['steps'][2]['expected_result'], 'Статус Compromised сохраняется, в истории пометок есть запись')
        self.assertEqual(self.state()[K]['status'], 'pending'); self.assertTrue(self.gate()['blocked'])
        # 11. QA Approval
        self.approve(0); self.assertFalse(any(K in x for x in self.gate()['reasons']))
        # 12–13. Решение BA изменено → BA Update v2 получает актуальную версию (ручная правка + QA FIX) и меняет только своё
        c = self.ba_case(); c['steps'][1][2] = 'Клиент помечен после ввода MFA-кода из SMS'
        n_gen = len(self.calls('gen')); tu = self.ba_update(c, 'Пометка клиента требует MFA-кода из SMS.', version=2); self.assertEqual(tu['state'], 'updated', tu)
        g_in = json.loads((self.tmp / 'calls' / self.calls('gen')[n_gen]).read_text(encoding='utf-8'))
        linked = next(x for x in g_in['linked_cases'] if x['key'] == K)
        self.assertEqual((linked['preconditions'], linked['steps'][2][2]), (m['preconditions'], 'Статус Compromised сохраняется, в истории пометок есть запись'))
        d = self.draft()[K]
        self.assertEqual((d['preconditions'], d['steps'][1]['expected_result'], d['steps'][2]['expected_result']),
                         (m['preconditions'], 'Клиент помечен после ввода MFA-кода из SMS', 'Статус Compromised сохраняется, в истории пометок есть запись'))
        # 14. Повторный Fix with AI — от версии после BA v2
        c = self.ba_case(description='Пометить клиента с MFA-кодом из SMS в карточке. Ожидаемый результат: клиент помечен, запись в истории пометок сохраняется.')
        self.gen(case=c); self.rev(); self.fix(i=0, comment='Уточни описание: MFA-код из SMS'); r2 = self.wait(); self.assertEqual(r2['status'], 'completed', r2)
        self.assertEqual(r2['before']['steps'][1]['expected_result'], 'Клиент помечен после ввода MFA-кода из SMS')
        # Истории отдельно: BA — 2 события, QA FIX — 2 запуска; ни одна не содержит записей другой
        self.assertEqual(len(self.get('/api/data')['ba_changes'][K]['events']), 2)
        self.assertEqual([x['status'] for x in self.get('/api/data')['qa_fix']['history'][K]], ['completed', 'completed'])
        self.assertFalse(any('run_id' in json.dumps(u) and 'qf-' in json.dumps(u) for u in self.read('output/ba_updates.json')['updates']))
        self.assertFalse(any('issue_id' in r for r in self.read('output/qa_fixes.json')['runs']))
        # 15. Финальное согласование
        self.approve_all(); self.assertFalse(self.gate()['blocked'], self.gate())
        final = self.draft()[K]; self.consistent()
        self.assertEqual({f: final.get(f) for f in PROTECTED}, prot0)  # Case ID, Qase ID, Severity, Status, Type, Automation, Custom fields, Source ref
        # build_qase.py и перезапуск ничего не теряют
        self.assertEqual(self.run_cli('scripts/build_qase.py').returncode, 0); self.assertEqual(self.draft()[K], final)
        self.proc.terminate(); self.proc.wait(5); self.proc.stdout.close(); self.start(); self.assertEqual(self.draft()[K], final)
        self.assertEqual(self.state()[K]['status'], 'approved')
        # 16. Перевод
        _, t = self.post('/api/translate', {}); self.assertTrue(t['ok'])
        end = time.time() + 60
        while self.get('/api/data')['translation']['state'] == 'running' and time.time() < end: time.sleep(0.2)
        self.assertEqual(self.get('/api/data')['translation']['state'], 'ready')
        # 17. Qase JSON (RU — собран при переводе; Export approved + CLI adapter)
        self.post('/api/export', {}); self.assertEqual(self.run_cli('scripts/dashboard_adapter.py', 'approved').returncode, 0)
        self.assertEqual(self.get('/api/data')['export']['state'], 'ready')
        # 18. Готовность к импорту: валидатор, структура, отсутствие служебных данных и дубликатов
        for rel in ('output/approved/qase_approved_ru.json', 'output/approved/qase_import_en.json'):
            v = self.run_cli('scripts/validate_qase_cases.py', rel); self.assertEqual(v.returncode, 0, rel + v.stdout + v.stderr)
            text = (self.tmp / rel).read_text(encoding='utf-8'); self.assertIsNone(SERVICE_RE.search(text), rel)
            cs = TQ.TS.TestQaseJsonExport.qase_cases(self, json.loads(text))
            self.assertEqual(len(cs), 3, rel); self.assertEqual(len({c['title'] for c in cs}), 3, rel)
            for c in cs:
                self.assertTrue(c['steps'] and all(s.get('action') for s in c['steps']), rel)
                self.assertTrue({'Smoke', 'Critical Path', 'Extended'} & set(c['tags']) and '46000' in c['tags'], (rel, c['tags']))
                titles = {f.get('title') for f in c.get('custom_fields') or []}; self.assertIn('Case Kind', titles, rel)
        ru = {c['title']: c for c in TQ.TS.TestQaseJsonExport.qase_cases(self, self.read('output/approved/qase_approved_ru.json'))}
        exp = [s['expected_result'] for s in ru[final['title']]['steps']]
        self.assertEqual(exp[1:3], ['Клиент помечен после ввода MFA-кода из SMS', 'Статус Compromised сохраняется, в истории пометок есть запись'])
        self.assertEqual(ru[final['title']]['preconditions'], m['preconditions'])


class TestBaQaFixCompatibility(Base):
    def test_same_step_ba_then_qa_then_ba_uses_current_version(self):
        c = self.ba_case(); c['steps'][1][2] = 'Клиент помечен после MFA'; self.ba_update(c, 'Нужен MFA.')
        c = self.ba_case(); c['steps'][1][2] = 'Клиент помечен после MFA, показано уведомление'
        self.gen(case=c); self.rev(); self.fix(i=0, comment='Добавь уведомление в шаг 2'); self.assertEqual(self.wait()['status'], 'completed')
        self.assertEqual(self.draft()[KEY_BA]['steps'][1]['expected_result'], 'Клиент помечен после MFA, показано уведомление')
        n = len(self.calls('gen')); c = self.ba_case(); c['steps'][1][2] = 'Клиент помечен после MFA из SMS, показано уведомление'
        self.ba_update(c, 'Нужен MFA из SMS.', version=2)
        sent = json.loads((self.tmp / 'calls' / self.calls('gen')[n]).read_text(encoding='utf-8'))
        self.assertEqual(next(x for x in sent['linked_cases'] if x['key'] == KEY_BA)['steps'][1][2], 'Клиент помечен после MFA, показано уведомление')  # не устаревшая версия
        self.assertEqual(self.draft()[KEY_BA]['steps'][1]['expected_result'], 'Клиент помечен после MFA из SMS, показано уведомление'); self.consistent()

    def test_open_ba_question_is_context_only_and_conflicting_comment_changes_nothing(self):
        snap = self.snapshot()
        self.gen('conflict', rationale='Комментарий противоречит открытому вопросу BA.', conflicts=[{'request': 'Убрать подтверждение', 'source': 'REQ-001', 'detail': 'Вопрос о MFA ещё не решён BA'}])
        self.fix(i=0, comment='Убери шаг подтверждения'); r = self.wait()
        self.assertEqual(r['status'], 'conflict'); self.assertIn('REQ-001', ' '.join(r['errors']))
        ctx = json.loads((self.tmp / 'calls' / self.calls('qgen')[0]).read_text(encoding='utf-8'))
        self.assertTrue(any(x.get('id') == 'REQ-001' and x.get('open') for x in ctx.get('ba_decisions') or []), ctx.get('ba_decisions'))
        after = self.snapshot()
        for f in ('output/draft/cases.json', 'work/cases_compact.json', 'output/ai_reviews.json'): self.assertEqual(after[f], snap[f], f)
        self.assertNotIn('test_update', next(x for x in self.read('work/discrepancies.json')['items'] if x['id'] == 'REQ-001'))  # QA FIX не трогает Requirements Review
        self.assertIn(f'{KEY_BA}: Fix with AI ended with conflict — click Retry or Cancel', self.gate()['reasons'])

    def test_agreed_ba_decision_reaches_qa_fix_context(self):
        c = self.ba_case(); c['steps'][1][2] = 'Клиент помечен после MFA'; self.ba_update(c, 'Пометка требует MFA.')
        self.gen(case=self.ba_case(title='Фича: пометить клиента с MFA-подтверждением')); self.rev()
        self.fix(i=0, comment='Уточни название по решению BA'); self.assertEqual(self.wait()['status'], 'completed')
        ctx = json.loads((self.tmp / 'calls' / self.calls('qgen')[0]).read_text(encoding='utf-8'))
        dec = next(x for x in ctx['ba_decisions'] if x.get('id') == 'REQ-001')
        self.assertFalse(dec.get('open')); self.assertIn('MFA', json.dumps(dec, ensure_ascii=False))

    def test_requirements_change_during_fix_is_conflict(self):
        self.gen(); self.hold('qgen'); self.fix(); self.held('qgen')
        ac = self.read('work/ac.json'); ac['items'][0]['text'] = ac['items'][0].get('text', '') + ' (обновлено)'; self.write('work/ac.json', ac)
        self.release('qgen'); r = self.wait(); self.assertEqual(r['status'], 'conflict', r)
        self.assertIn('requirements', ' '.join(r['errors'])); self.assertEqual(self.draft()[KEY]['steps'][1]['expected_result'], 'Пометка снята')

    def test_qa_decision_during_fix_is_rejected_and_not_overwritten(self):
        self.approve_all(); self.gen(); self.hold('qgen'); self.fix(); self.held('qgen')
        d = self.get('/api/data')
        for st in ('needs_fix', 'approved'):
            s, j = self.post('/api/decision', {'index': 1, 'status': st, 'comment': 'Уточни ожидаемый результат шага 2', 'key': KEY, 'fingerprint': d['fingerprints']['1']}, ok=False)
            self.assertEqual(s, 409, st); self.assertIn('Fix with AI is running', j['error'])
        s, _ = self.post('/api/decision', {'index': 2, 'status': 'needs_fix', 'comment': 'другой кейс', 'key': 'FEAT-MGR-003', 'fingerprint': d['fingerprints']['2']}, ok=False)
        self.assertEqual(s, 200)  # другие кейсы QA согласует как обычно
        self.release('qgen'); r = self.wait(); self.assertEqual(r['status'], 'completed')
        self.assertEqual((self.state()[KEY]['status'], self.state()['FEAT-MGR-003']['status']), ('pending', 'needs_fix'))
        self.approve(1); self.assertEqual(self.state()[KEY]['status'], 'approved')


class TestGateCombined(Base):
    def test_several_reasons_stay_until_each_is_resolved_and_old_export_is_unavailable(self):
        self.approve_all(); self.post('/api/export_qase', {}); self.assertEqual(self.raw('/api/export/download')[0], 200)
        self.fake('qgen', 'not json'); self.fix(); rq = self.wait(); self.assertEqual(rq['status'], 'failed')
        self.fake('gen', {'decision_version': 1, 'outcome': 'changes', 'rationale': 'История не нужна.', 'updated': [], 'created': [],
                          'remove_proposals': [{'key': 'FEAT-MGR-003', 'reason': 'Решение убирает историю пометок'}]})
        self.post('/api/requirements_apply', {'id': 'REQ-001', 'decision': 'История пометок не нужна.'}); self.ba_wait()
        reasons = self.gate()['reasons']
        self.assertTrue(any('Fix with AI ended with failed' in x for x in reasons) and any('removal proposed' in x for x in reasons), reasons)
        for path in ('/api/export/download', '/api/translate/download'): self.assertEqual(self.raw(path)[0], 409, path)
        for path, code in (('/api/export', 409), ('/api/export_qase', 422), ('/api/translate', 409)): self.assertEqual(self.post(path, {}, ok=False)[0], code, path)
        for a in (('scripts/dashboard_adapter.py', 'approved'), ('scripts/translate.py', 'extract')): self.assertNotEqual(self.run_cli(*a).returncode, 0, a)
        # снимаем одну причину — остальные держат блокировку
        self.post('/api/qa_fix', {'action': 'cancel', 'run_id': rq['run_id']})
        reasons = self.gate()['reasons']; self.assertFalse(any('Fix with AI' in x for x in reasons)); self.assertTrue(self.gate()['blocked'])
        self.assertEqual(self.post('/api/export', {}, ok=False)[0], 409)
        fp = self.get('/api/data')['ba_changes']['FEAT-MGR-003']['fingerprint']
        self.post('/api/ba_removal', {'key': 'FEAT-MGR-003', 'action': 'keep', 'issue': 'REQ-001', 'decision_version': 1, 'fingerprint': fp, 'confirm': True, 'comment': 'нужен'})
        self.assertFalse(self.gate()['blocked'], self.gate())
        # AI Pass ≠ QA Approval: completed Fix with AI с PASS держит Gate до Approve
        self.gen(); self.rev(); self.fix(comment='Уточни шаг 2 снова'); self.assertEqual(self.wait()['reviewer']['verdict'], 'PASS')
        self.assertTrue(self.gate()['blocked']); self.assertEqual(self.raw('/api/export/download')[0], 409)
        self.approve(1); self.assertFalse(self.gate()['blocked'])
        self.assertEqual(self.raw('/api/export/download')[0], 409)  # старый JSON устарел после изменения кейса
        self.post('/api/export_qase', {}); self.assertEqual(self.raw('/api/export/download')[0], 200)


class TestErrorRecovery(Base):
    def check_failed(self, r, needle):
        self.assertEqual(r['status'], 'failed', r); msg = ' '.join(r['errors'])
        self.assertIn(needle, msg); self.assertNotIn('Traceback', msg); self.assertNotIn('--system-prompt', msg)
        self.assertEqual(self.draft()[KEY]['preconditions'], 'Клиент помечен (правка QA перед Fix with AI).')  # ручная правка сохранена
        self.assertEqual(self.draft()[KEY]['steps'][1]['expected_result'], 'Пометка снята')  # AI-изменений нет
        self.assertIn(f'{KEY}: Fix with AI ended with failed — click Retry or Cancel', self.gate()['reasons'])
        n = len(self.calls()); self.get('/api/data'); self.assertEqual(len(self.calls()), n)  # AI сам не перезапускается
        self.post('/api/qa_fix', {'action': 'cancel', 'run_id': r['run_id']}); self.consistent()

    def test_invalid_empty_cli_error_reviewer_error_and_needs_fix(self):
        cases = [('qgen', 'not json at all', None, 'not JSON'), ('qgen', '<empty>', None, 'not JSON'),
                 ('qgen', None, 'Internal server error from API', 'Claude Code CLI error'),
                 ('qrev', None, 'Overloaded', 'Claude Code CLI error'),
                 ('qrev', {'verdict': 'NEEDS_FIX', 'summary': 'Шаг 2 противоречит AC', 'comment_check': 'not_addressed',
                           'findings': [{'severity': 'blocking', 'field': 'steps', 'comment': 'Противоречит US2-AC-01'}]}, None, 'Reviewer')]
        for n, (role, answer, cli_err, needle) in enumerate(cases):
            with self.subTest(n=n, role=role):
                for p in self.tmp.glob('cli_error_*'): p.unlink()
                self.gen(); self.rev()
                if answer is not None: self.fake(role, answer)
                if cli_err: (self.tmp / f'cli_error_{role}').write_text(cli_err, encoding='utf-8')
                self.fix(case=self.manual(), comment=f'Уточни ожидаемый результат шага 2 ({n})'); self.check_failed(self.wait(), needle)

    def test_protected_field_and_lint_failure(self):
        bad = self.fixed(); bad['key'] = 'OTHER-1'
        self.gen(case=bad); self.fix(case=self.manual(), comment='Уточни шаг 2 (key)'); self.check_failed(self.wait(), 'rejected')
        bad = self.fixed(); bad['ac'] = ['US9-AC-99']
        self.gen(case=bad); self.fix(case=self.manual(), comment='Уточни шаг 2 (ac)'); self.check_failed(self.wait(), 'rejected')


class TestTimeout(Base):
    def extra_env(self): return {**super().extra_env(), 'QA_BA_TIMEOUT_S': '2'}

    def test_timeout_is_failed_with_clear_message(self):
        self.gen(); self.sleep('qgen', 4); self.fix(case=self.manual()); r = self.wait()
        TestErrorRecovery.check_failed(self, r, 'did not answer within 2 s')


class TestRestartUiRecovery(Base):
    """Перезапуск во время Generator / Reviewer / записи: не висит running, Retry / Cancel доступны, Gate актуален, ручные правки на месте."""
    def test_restart_then_retry_and_cancel(self):
        self.gen(); self.rev(); self.hold('qrev'); _, j = self.fix(case=self.manual()); self.held('qrev')
        self.proc.terminate(); self.proc.wait(5); self.proc.stdout.close(); self.release('qrev'); n = len(self.calls()); self.start()
        d = self.get('/api/data'); q = d['qa_fix']
        self.assertIsNone(q['running']); h = q['history'][KEY][-1]
        self.assertEqual((h['status'], h['error_phase'], h.get('resolution')), ('failed', 'reviewing', None))
        self.assertIn(f'{KEY}: Fix with AI ended with failed — click Retry or Cancel', d['requirements_gate']['reasons'])
        self.assertEqual(self.draft()[KEY]['preconditions'], 'Клиент помечен (правка QA перед Fix with AI).')
        self.assertEqual(len(self.calls()), n)
        _, r = self.post('/api/qa_fix', {'action': 'retry', 'index': 1, 'run_id': j['run']['run_id'], **self.seen(1)})
        self.assertEqual(self.wait()['status'], 'completed'); self.consistent()


if __name__ == '__main__':
    unittest.main()
