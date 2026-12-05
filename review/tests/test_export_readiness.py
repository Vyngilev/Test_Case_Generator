#!/usr/bin/env python3
"""Готовность экспорта и согласованность статусов Dashboard (2026-12-05).

Покрывает дефекты, воспроизведённые на копии данных:
  1. Открытый вопрос Requirements Review с blocks_development не останавливал экспорт и не требовал подтверждения QA.
  2. «JSON ready» показывался по export_meta.json, собранному по старым правилам, хотя текущий lint падал (legacy: ERROR 21);
     наборы кейсов cases.json / cases_compact.json не сверялись.
  3. Недоступные источники (SOURCE_UNAVAILABLE / PENDING) не влияли на статус готовности экспорта.
  + Fix with AI / Apply & Update: изоляция изменения, честный diff, подтверждённое решение; Qase: «копия устарела» на карточке фичи.

Каждый тест — на временной копии проекта (review/, scripts/, qa_config.json); AI и Qase подставные, реальные данные не меняются.

  python3 -m unittest discover -s review/tests -p 'test_export_readiness.py' -v
"""
import json, subprocess, sys, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_server as TS  # noqa: E402
import test_qa_fix_server as QF  # noqa: E402

# Не связывать TestCase-класс с именем модуля: loader запустил бы его тесты повторно.


class ReadinessCase(TS.ServerCase):
    """Фикстура полного пакета: cases_compact.json, ac.json, реестр источников, Requirements Review (как у BA Update)."""
    setUp = TS.TestBaUpdate.setUp
    extra_env = TS.TestBaUpdate.extra_env
    fail_at = None
    rev = TS.TestBaUpdate.rev
    approve_all = TS.TestBaUpdate.approve_all
    compact = TS.TestBaUpdate.compact
    draft = TS.TestBaUpdate.draft

    def disc(self):
        return self.read('work/discrepancies.json')

    def set_issue(self, iid, **fields):
        d = self.disc(); x = next(i for i in d['items'] if i['id'] == iid); x.update(fields); self.write('work/discrepancies.json', d)

    def registry(self, *sources):
        self.write('work/source_registry.json', {'story': 'BA-1', 'task_dir': 'requirements/BA-1', 'max_depth': 1, 'sources': list(sources)})

    def readiness(self):
        return self.get('/api/data')['export_readiness']

    def export(self, ack=None, ok=True):
        return self.post('/api/export_qase', {} if ack is None else {'acknowledge_warnings': ack}, ok=ok)

    def job(self, jid='legacy'):
        return next(j for j in self.get('/api/data')['jobs'] if j['id'] == jid)


def src(sid, status, blocks=None, relevance='relevant', typ='figma_design', depth=0):
    return {'id': sid, 'ref': f'https://example.test/{sid}', 'type': typ, 'status': status, 'relevance': relevance, 'note': 'test',
            'blocks': blocks, 'depth': depth, 'found_in': []}


class TestBlockingQuestionGate(ReadinessCase):
    """Правила проекта не запрещают экспорт при открытом блокирующем вопросе (QA_AGENT_RULES «Requirements Review quality»),
    поэтому экспорт возможен только с явным подтверждением QA и не выглядит как полностью готовый."""

    def test_no_unresolved_items_exports_without_confirmation(self):
        self.approve_all()
        rd = self.readiness(); self.assertEqual((rd['warnings'], rd['problems'], rd['lint']['state']), ([], [], 'ok'))
        _, j = self.export(); self.assertTrue(j['ok']); self.assertEqual(j['export']['state'], 'ready'); self.assertNotIn('acknowledged', j['export'])

    def test_open_blocking_question_requires_explicit_confirmation_on_every_export_path(self):
        self.set_issue('REQ-001', blocks_development=True); self.approve_all()
        rd = self.readiness(); self.assertEqual([w['kind'] for w in rd['warnings']], ['blocking_question']); self.assertTrue(rd['warnings_sig'])
        self.assertIn('REQ-001', rd['warnings'][0]['text'])
        self.assertFalse(self.get('/api/data')['requirements_gate']['blocked'], 'не жёсткий гейт: решение остаётся за QA')
        # без подтверждения — ничего не собрано ни одним путём
        s, j = self.export(ok=False); self.assertEqual(s, 409); self.assertTrue(j['needs_confirmation']); self.assertEqual(j['warnings_sig'], rd['warnings_sig'])
        self.assertIsNone(self.read('output/approved/export_meta.json')); self.assertIsNone(self.read('output/approved/approved_cases.json'))
        s, j = self.post('/api/export', {}, ok=False); self.assertEqual(s, 409); self.assertTrue(j['needs_confirmation'])
        s, j = self.post('/api/translate', {}, ok=False); self.assertEqual(s, 409); self.assertTrue(j['needs_confirmation'])
        self.assertIsNone(self.read('output/approved/translate_meta.json'))
        self.assertEqual(self.raw('/api/export/download')[0], 409)
        # подтверждение другого (устаревшего / выдуманного) списка не принимается
        s, _ = self.export(ack='0000000000000000', ok=False); self.assertEqual(s, 409)
        # явное подтверждение именно этого списка
        _, j = self.export(ack=rd['warnings_sig']); self.assertTrue(j['ok'])
        ex = self.get('/api/data')['export']; self.assertEqual(ex['state'], 'ready'); self.assertEqual(ex['acknowledged']['count'], 1)
        meta = self.read('output/approved/export_meta.json')
        self.assertEqual(meta['warnings_ack'], rd['warnings_sig']); self.assertIn('REQ-001', meta['acknowledged_warnings'][0])
        self.assertEqual(self.raw('/api/export/download')[0], 200)
        self.assertEqual(self.job()['export'], 'ready')

    def test_new_blocking_question_after_confirmation_needs_new_confirmation(self):
        self.set_issue('REQ-001', blocks_development=True); self.approve_all()
        sig1 = self.readiness()['warnings_sig']; self.export(ack=sig1)
        self.set_issue('REQ-002', blocks_development=True)  # повторный прогон Requirements Review / решение QA о блокировке
        d = self.get('/api/data'); self.assertEqual(d['export']['state'], 'unconfirmed'); self.assertEqual(len(d['export_readiness']['warnings']), 2)
        self.assertEqual(self.job()['export'], 'unconfirmed')
        self.assertEqual(self.raw('/api/export/download')[0], 409)
        s, _ = self.export(ack=sig1, ok=False); self.assertEqual(s, 409)  # старое подтверждение не распространяется на новый вопрос
        _, j = self.export(ack=self.readiness()['warnings_sig']); self.assertEqual(j['export']['state'], 'ready')

    def test_closed_blocking_question_and_non_blocking_questions_need_no_confirmation(self):
        self.set_issue('REQ-001', blocks_development=True, status='accepted_risk', decision='Риск принят QA Lead')
        self.approve_all(); rd = self.readiness()
        self.assertEqual(rd['warnings'], []); self.assertEqual(rd['open_questions'], 1, 'REQ-002 открыт, но не блокирующий — только информация')
        _, j = self.export(); self.assertTrue(j['ok'])

    def test_agreed_but_not_applied_decision_is_a_hard_block_even_with_confirmation(self):
        self.set_issue('REQ-001', blocks_development=True); self.approve_all()
        sig = self.readiness()['warnings_sig']
        self.post('/api/requirements_resolution', {'id': 'REQ-001', 'decision': 'Пометка требует MFA'})  # решение есть, к кейсам не применено
        self.assertTrue(self.get('/api/data')['requirements_gate']['blocked'])
        self.assertEqual(self.readiness()['warnings'], [], 'решённый вопрос больше не предупреждение — его держит жёсткий гейт')
        s, j = self.export(ack=sig, ok=False); self.assertEqual(s, 422); self.assertTrue(j['blocked'])
        self.post('/api/requirements_test_update', {'id': 'REQ-001', 'state': 'no_changes', 'confirm': True})
        _, j = self.export(); self.assertTrue(j['ok'])


class TestStatusConsistency(ReadinessCase):
    """«JSON ready» — только если текущий lint проходит и Dashboard, lint и экспорт видят один набор кейсов."""

    def test_lint_error_blocks_build_and_status_check_does_not_touch_lint_report(self):
        comp = self.read('work/cases_compact.json'); comp.pop('platform'); self.write('work/cases_compact.json', comp)  # lint ERROR: нет platform
        (self.tmp / 'work/lint.md').write_text('# Lint: old report\n', encoding='utf-8')
        self.approve_all()
        rd = self.readiness(); self.assertEqual(rd['lint']['state'], 'failed'); self.assertTrue(rd['problems'])
        self.assertEqual((self.tmp / 'work/lint.md').read_text(encoding='utf-8'), '# Lint: old report\n', 'проверка статуса не переписывает отчёт QA')
        s, j = self.export(ok=False); self.assertEqual(s, 422); self.assertIn('нет platform', ' '.join(j['errors']))
        self.assertEqual(self.get('/api/data')['export']['state'], 'failed'); self.assertEqual(self.raw('/api/export/download')[0], 409)

    def test_export_built_before_rules_changed_is_shown_invalid_not_ready(self):
        """Воспроизводит legacy «Approved 20 · JSON ready»: JSON актуален по отпечатку, но текущий lint падает."""
        self.approve_all(); _, j = self.export(); self.assertTrue(j['ok']); self.assertEqual(self.job()['export'], 'ready')
        comp = self.read('work/cases_compact.json'); comp.pop('platform'); self.write('work/cases_compact.json', comp)  # кейсы те же, правило не выполняется
        d = self.get('/api/data')
        self.assertEqual(d['export']['state'], 'invalid'); self.assertTrue(any('Lint' in e for e in d['export']['errors']))
        row = self.job(); self.assertEqual(row['export'], 'invalid'); self.assertTrue(row['export_errors'])
        self.assertEqual((row['approved'], row['cases']), (3, 3), 'решения QA не теряются — меняется только статус JSON')
        self.assertEqual(self.raw('/api/export/download')[0], 409)
        comp['platform'] = 'web'; self.write('work/cases_compact.json', comp)
        self.assertEqual(self.get('/api/data')['export']['state'], 'ready')

    def test_cli_translation_refuses_json_that_is_not_ready_now(self):
        self.approve_all(); self.export()
        run = lambda: subprocess.run([sys.executable, 'scripts/translate.py', 'extract'], cwd=self.tmp, capture_output=True, text=True)
        r = run(); self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        comp = self.read('work/cases_compact.json'); comp.pop('platform'); self.write('work/cases_compact.json', comp)
        r = run(); self.assertNotEqual(r.returncode, 0); self.assertIn('fail checks', r.stdout + r.stderr)  # стоп раньше: общий гейт CLI проверяет lint до RU JSON
        comp['platform'] = 'web'; self.write('work/cases_compact.json', comp); self.set_issue('REQ-002', blocks_development=True)
        r = run(); self.assertNotEqual(r.returncode, 0); self.assertIn('not confirmed by QA', r.stdout + r.stderr)

    def test_case_set_mismatch_between_dashboard_and_compact(self):
        self.approve_all()
        comp = self.read('work/cases_compact.json')
        comp['cases'].append(TS.compact_case('FEAT-MGR-004', ['US2-AC-01'], 'Фича: удалить пометку клиента', tail='Пометка удалена'))
        self.write('work/cases_compact.json', comp)  # build_qase.py не запускали
        rd = self.readiness(); self.assertEqual(len(rd['problems']), 1)
        self.assertIn('Dashboard (cases.json) has 3, cases_compact.json has 4', rd['problems'][0]); self.assertIn('FEAT-MGR-004', rd['problems'][0])
        s, j = self.export(ok=False); self.assertEqual(s, 422); self.assertIn('cases_compact.json has 4', ' '.join(j['errors']))

    def test_counts_match_across_dashboard_lint_and_export(self):
        self.post('/api/decision', {'index': 0, 'status': 'approved', 'comment': ''}); self.post('/api/decision', {'index': 1, 'status': 'approved', 'comment': ''})
        _, j = self.export(); d = self.get('/api/data')
        self.assertEqual((j['count'], j['total']), (2, 3)); self.assertTrue(d['export']['partial'], 'неполный экспорт — явный фильтр Approved')
        self.assertEqual(d['export_readiness']['lint']['cases'], len(d['draft']['cases']))
        exported = []
        def walk(ss):
            for s in ss: exported.extend(s['cases']); walk(s['suites'])
        walk(self.read('output/approved/qase_approved_ru.json')['suites'])
        self.assertEqual(len(exported), d['export']['count'])
        self.assertEqual(self.job()['approved'], 2)


class TestLegacyWithoutCompact(TS.ServerCase):
    """Кейсы без cases_compact.json (загружены из Qase / старый пакет): lint не применим — экспорт работает как раньше, без ложных ошибок."""
    def test_lint_skipped_and_export_ready(self):
        for i in (0, 1): self.post('/api/decision', {'index': i, 'status': 'approved', 'comment': ''})  # K-003 без description — не одобряется
        rd = self.get('/api/data')['export_readiness']; self.assertEqual((rd['lint']['state'], rd['problems'], rd['warnings']), ('skipped', [], []))
        _, j = self.post('/api/export_qase', {}); self.assertEqual(j['export']['state'], 'ready')


class TestSourceCoverage(ReadinessCase):
    """Недоступный источник: связанные AC не могут быть покрыты кейсами; неполнота видна и требует подтверждения QA."""

    def test_read_and_skipped_sources_are_not_warnings(self):
        self.registry(src('S01', 'SKIPPED_IRRELEVANT', relevance='irrelevant'), src('S02', 'SKIPPED_DEPTH_LIMIT', relevance='unknown', depth=2))
        self.approve_all(); rd = self.readiness(); self.assertEqual((rd['warnings'], rd['problems']), ([], []))
        _, j = self.export(); self.assertTrue(j['ok']); self.assertNotIn('acknowledged', j['export'])

    def test_unavailable_source_without_dependent_ac_is_disclosed_and_confirmed(self):
        self.registry(src('S04', 'SOURCE_UNAVAILABLE', blocks=['NONE']))
        self.approve_all(); rd = self.readiness()
        self.assertEqual([(w['kind'], w['id']) for w in rd['warnings']], [('source_unavailable', 'S04')]); self.assertIn('not verified', rd['warnings'][0]['text'])
        self.assertEqual(self.export(ok=False)[0], 409)
        _, j = self.export(ack=rd['warnings_sig']); self.assertEqual(j['export']['acknowledged']['count'], 1)

    def test_unavailable_source_lists_ac_left_without_cases(self):
        ac = self.read('work/ac.json'); ac['uncovered'][0]['reason'] = 'SOURCE_UNAVAILABLE:S04 — Figma недоступна'; self.write('work/ac.json', ac)
        self.registry(src('S04', 'SOURCE_UNAVAILABLE', blocks=['US2-AC-02']))
        self.approve_all(); rd = self.readiness()
        self.assertEqual(rd['problems'], []); self.assertEqual(rd['warnings'][0]['ac'], ['US2-AC-02']); self.assertIn('AC left without test cases: US2-AC-02', rd['warnings'][0]['text'])

    def test_ac_of_unavailable_source_cannot_be_counted_as_covered(self):
        ac = self.read('work/ac.json'); ac['uncovered'].append({'id': 'US2-AC-01', 'reason': 'SOURCE_UNAVAILABLE:S04 — Figma недоступна'}); self.write('work/ac.json', ac)
        self.registry(src('S04', 'SOURCE_UNAVAILABLE', blocks=['US2-AC-01']))  # но кейсы FEAT-MGR-002/003 ссылаются на US2-AC-01
        self.approve_all(); rd = self.readiness()
        self.assertEqual(rd['lint']['state'], 'failed'); self.assertIn('US2-AC-01: зависит от недоступного источника', ' '.join(rd['lint']['errors']))
        s, j = self.export(ack=rd['warnings_sig'], ok=False); self.assertEqual(s, 422, 'подтверждение QA не заменяет правило покрытия')

    def test_unread_source_is_a_problem_and_a_warning(self):
        self.registry(src('S05', 'PENDING', relevance='unknown'))
        self.approve_all(); rd = self.readiness()
        self.assertEqual([w['kind'] for w in rd['warnings']], ['source_unread']); self.assertIn('не изучен', ' '.join(rd['lint']['errors']))
        self.assertEqual(self.export(ack=rd['warnings_sig'], ok=False)[0], 422)


class TestQaFixIsolation(QF.QaFixCase):
    """Fix with AI: меняется только выбранный кейс, история хранит фактические before/after, сбой AI ничего не портит."""

    def test_success_changes_only_this_case_and_history_is_the_actual_diff(self):
        self.approve_all(); d0 = self.read('output/draft/cases.json'); c0 = self.read('work/cases_compact.json')
        self.gen(); self.fix()
        r = self.wait(); self.assertEqual(r['status'], 'completed', r)
        d1 = self.read('output/draft/cases.json'); c1 = self.read('work/cases_compact.json')
        for i, k in enumerate(c['case_key'] for c in d0['cases']):
            if k != QF.KEY: self.assertEqual(d1['cases'][i], d0['cases'][i], k); self.assertEqual(c1['cases'][i], c0['cases'][i], k)
        self.assertEqual(r['before'], d0['cases'][1]); self.assertEqual(r['after'], d1['cases'][1])  # diff = реальное изменение (формат Dashboard)
        self.assertEqual([f for f in r['before'] if r['before'][f] != r['after'].get(f)], r['changed_fields'])
        st = self.state(); self.assertEqual(st[QF.KEY]['status'], 'pending', 'AI не одобряет кейс')
        self.assertEqual(self.get('/api/data')['state']['reviews']['1']['status'], 'pending')

    def test_cli_error_or_empty_answer_leaves_every_file_unchanged(self):
        for setup in ('cli_error', 'empty'):
            with self.subTest(setup=setup):
                for r in self.get('/api/qa_fix')['runs']:
                    if r['status'] == 'failed': self.post('/api/qa_fix', {'action': 'cancel', 'run_id': r['run_id']})
                for p in self.tmp.glob('cli_error_*'): p.unlink()
                self.approve_all(); snap = {f: v for f, v in self.snapshot().items() if f != 'output/qa_fixes.json'}
                if setup == 'cli_error': (self.tmp / 'cli_error_qgen').write_text('API Error: overloaded', encoding='utf-8'); self.gen()
                else: self.fake('qgen', '<empty>')
                self.fix(comment=f'Уточни шаг 2 ({setup})')
                r = self.wait(); self.assertEqual(r['status'], 'failed', r)
                now = self.snapshot()
                for f in ('output/draft/cases.json', 'work/cases_compact.json', 'output/ai_reviews.json'): self.assertEqual(now[f], snap[f], f)
                self.assertEqual(self.state()[QF.KEY]['status'], 'approved', 'без правки QA одобрение исходной версии сохраняется')


class TestBaUpdateDecision(TS.ServerCase):
    """Apply & Update: генератор получает ровно подтверждённое решение; без QA Approve изменённый кейс блокирует экспорт."""
    setUp = TS.TestBaUpdate.setUp; extra_env = TS.TestBaUpdate.extra_env; fail_at = None
    gen = TS.TestBaUpdate.gen; rev = TS.TestBaUpdate.rev; calls = TS.TestBaUpdate.calls; call_input = TS.TestBaUpdate.call_input; apply = TS.TestBaUpdate.apply; wait = TS.TestBaUpdate.wait; issue = TS.TestBaUpdate.issue
    approve_all = TS.TestBaUpdate.approve_all; draft = TS.TestBaUpdate.draft; compact = TS.TestBaUpdate.compact; changed_case = TS.TestBaUpdate.changed_case; gen_update = TS.TestBaUpdate.gen_update

    def test_generator_gets_exactly_the_confirmed_decision_and_change_needs_reapproval(self):
        text = 'Пометка клиента требует подтверждения MFA-кодом менеджера (решение BA 05.12).'
        self.approve_all(); self.gen_update(); self.apply(decision=text)
        self.assertEqual(self.wait()['state'], 'updated')
        g = self.call_input(self.calls('gen')[0])
        self.assertEqual((g['decision']['text'], g['decision']['version']), (text, 1)); self.assertEqual(self.issue()['decision'], text)
        rv = self.get('/api/data')['state']['reviews']; self.assertEqual(rv['0']['status'], 'pending')
        s, j = self.post('/api/export_qase', {}, ok=False); self.assertEqual(s, 422); self.assertTrue(j['blocked'])


class TestQaseCopyOutdatedOnFeatureCard(TS.TestQaseImport):
    """После импорта локальное изменение кейса не выдаётся за синхронизированное: и кнопка, и карточка фичи показывают «устарело»."""
    test_projects_hide_demo_and_automation = test_requires_translation_and_confirmation = None
    test_full_import_structure_fields_and_no_duplicates = test_unknown_value_blocks_before_any_write = None
    test_requires_all_approved = None  # унаследованные тесты уже запускаются в test_server

    def test_feature_card_marks_qase_copy_outdated(self):
        self.translated(); self.post('/api/qase/import', self.body()); self.assertEqual(self.wait_import()['state'], 'done')
        row = next(j for j in self.get('/api/data')['jobs'] if j['id'] == 'legacy'); self.assertFalse(row['qase']['outdated'])
        n = len(self.qase.writes())
        c = self.get('/api/data')['draft']['cases'][0]; c['title'] = 'Фича: изменённый после импорта сценарий'; self.post('/api/save', {'index': 0, 'case': c})
        d = self.get('/api/data'); row = next(j for j in d['jobs'] if j['id'] == 'legacy')
        self.assertTrue(row['qase']['outdated']); self.assertEqual(d['qase_import']['state'], 'changed')
        self.post('/api/decision', {'index': 0, 'status': 'approved', 'comment': ''})
        s, j = self.post('/api/qase/import', self.body(), ok=False); self.assertEqual(s, 409)
        self.assertEqual(len(self.qase.writes()), n, 'обновление в Qase не поддерживается — ничего не отправлено')


class TestConfirmationAudit(ReadinessCase):
    """Подтверждение QA сохраняется: какой список пунктов, когда, каким действием и для какого набора кейсов; журнал не стирается
    следующей сборкой, а импорт в Qase хранит, что было подтверждено."""

    def log(self):
        return (self.read('output/approved/export_confirmations.json') or {}).get('confirmations', [])

    def test_confirmation_is_logged_with_its_items_and_survives_rebuild(self):
        self.set_issue('REQ-001', blocks_development=True); self.registry(src('S04', 'SOURCE_UNAVAILABLE', ['NONE'])); self.approve_all()
        rd = self.readiness(); self.export(ok=False)
        self.assertEqual(self.log(), [], 'отказ без подтверждения не записывается как подтверждение')
        self.export(ack=rd['warnings_sig'])
        [e] = self.log()
        self.assertEqual((e['via'], e['warnings_sig'], e['approved_count']), ('export_qase', rd['warnings_sig'], 3))
        self.assertEqual(sorted((i['kind'], i['id']) for i in e['items']), [('blocking_question', 'REQ-001'), ('source_unavailable', 'S04')])
        self.assertTrue(e['at'] and e['export_fingerprint'])
        meta = self.read('output/approved/export_meta.json'); self.assertEqual(meta['acknowledged_items'], e['items'])
        # новый вопрос → новое подтверждение; первая запись остаётся
        self.set_issue('REQ-002', blocks_development=True); self.export(ack=self.readiness()['warnings_sig'])
        log = self.log(); self.assertEqual(len(log), 2); self.assertEqual(log[0], e); self.assertEqual(len(log[1]['items']), 3)
        # сборка без предупреждений не стирает журнал
        self.set_issue('REQ-001', status='accepted_risk', decision='Риск принят QA Lead'); self.set_issue('REQ-002', status='accepted_risk', decision='Риск принят QA Lead'); self.registry()
        _, j = self.export(); self.assertTrue(j['ok']); self.assertEqual(len(self.log()), 2)

    def test_dashboard_export_for_cli_path_logs_confirmation(self):
        self.set_issue('REQ-001', blocks_development=True); self.approve_all(); rd = self.readiness()
        s, _ = self.post('/api/export', {}, ok=False); self.assertEqual(s, 409); self.assertEqual(self.log(), [])
        self.post('/api/export', {'acknowledge_warnings': rd['warnings_sig']})
        [e] = self.log(); self.assertEqual(e['via'], 'export (approved_cases.json)'); self.assertEqual(e['items'][0]['id'], 'REQ-001')


class TestNoExportBypass(ReadinessCase):
    """Гейт не обходится CLI-скриптом или подменённым готовым JSON-файлом."""

    def adapter(self):
        return subprocess.run([sys.executable, 'scripts/dashboard_adapter.py', 'approved'], cwd=self.tmp, capture_output=True, text=True)

    def test_cli_adapter_refuses_failing_lint(self):
        self.approve_all(); self.post('/api/export', {})
        r = self.adapter(); self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        comp = self.read('work/cases_compact.json'); comp.pop('platform'); self.write('work/cases_compact.json', comp)
        before = (self.tmp / 'output/approved/qase_approved_ru.json').read_bytes()
        r = self.adapter(); self.assertNotEqual(r.returncode, 0); self.assertIn('fail checks', r.stdout + r.stderr)
        self.assertEqual((self.tmp / 'output/approved/qase_approved_ru.json').read_bytes(), before, 'JSON не пересобран')

    def test_cli_adapter_refuses_unconfirmed_items_and_accepts_confirmed(self):
        self.approve_all(); self.post('/api/export', {})
        self.set_issue('REQ-001', blocks_development=True)  # появился после экспорта из Dashboard
        r = self.adapter(); self.assertNotEqual(r.returncode, 0); self.assertIn('not confirmed by QA', r.stdout + r.stderr); self.assertIn('REQ-001', r.stdout + r.stderr)
        self.post('/api/export', {'acknowledge_warnings': self.readiness()['warnings_sig']})
        r = self.adapter(); self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        # подтверждение было для другого набора решений QA — не переносится
        self.post('/api/decision', {'index': 0, 'status': 'needs_fix', 'comment': 'x'}); self.post('/api/decision', {'index': 0, 'status': 'approved', 'comment': ''})
        self.post('/api/export', {'acknowledge_warnings': self.readiness()['warnings_sig']}); r = self.adapter(); self.assertEqual(r.returncode, 0)

    def test_hand_edited_ru_json_is_not_ready_downloadable_or_translatable(self):
        self.approve_all(); self.export(); self.assertEqual(self.get('/api/data')['export']['state'], 'ready')
        f = self.tmp / 'output/approved/qase_approved_ru.json'; doc = json.loads(f.read_text(encoding='utf-8'))
        f.write_text(json.dumps(doc, ensure_ascii=False).replace('Фича', 'ПОДМЕНА', 1), encoding='utf-8')
        ex = self.get('/api/data')['export']; self.assertEqual(ex['state'], 'stale'); self.assertIn('changed after', ex['errors'][0])
        self.assertEqual(self.raw('/api/export/download')[0], 409)
        r = subprocess.run([sys.executable, 'scripts/translate.py', 'extract'], cwd=self.tmp, capture_output=True, text=True)
        self.assertNotEqual(r.returncode, 0)
        _, j = self.export(); self.assertEqual(j['export']['state'], 'ready', 'пересборка из Dashboard восстанавливает файл')
        self.assertNotIn('ПОДМЕНА', f.read_text(encoding='utf-8'))

    def test_legitimate_cli_rerun_keeps_dashboard_export_ready(self):
        self.approve_all(); self.export(); r = self.adapter(); self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.get('/api/data')['export']['state'], 'ready', 'тот же вход → тот же файл, контрольная сумма совпадает')

    def test_export_meta_without_checksum_is_not_trusted(self):
        self.approve_all(); self.export()
        meta = self.read('output/approved/export_meta.json'); meta.pop('sha256'); self.write('output/approved/export_meta.json', meta)
        self.assertEqual(self.get('/api/data')['export']['state'], 'stale')


class TestEnglishJsonIntegrity(TS.TestQaseImport):
    """Подменённый после перевода EN JSON не импортируется в Qase; статусы импорта на карточке фичи совпадают с фактом."""
    test_projects_hide_demo_and_automation = test_requires_translation_and_confirmation = None
    test_full_import_structure_fields_and_no_duplicates = test_unknown_value_blocks_before_any_write = None
    test_requires_all_approved = None

    def test_hand_edited_english_json_blocks_import(self):
        self.translated(); en = self.tmp / 'output/approved/qase_import_en.json'
        en.write_text(en.read_text(encoding='utf-8').replace('"title": "', '"title": "EDITED ', 1), encoding='utf-8')
        tr = self.get('/api/data')['translation']; self.assertEqual(tr['state'], 'stale')
        s, _ = self.post('/api/qase/import', self.body(), ok=False); self.assertEqual(s, 409); self.assertEqual(self.qase.writes(), [])
        self.assertEqual(self.raw('/api/translate/download')[0], 409)

    def test_import_record_keeps_confirmation_and_card_follows_sync(self):
        self.write('work/discrepancies.json', {'schema_version': 2, 'items': []})
        self.translated(); self.post('/api/qase/import', self.body()); self.assertEqual(self.wait_import()['state'], 'done')
        row = next(j for j in self.get('/api/data')['jobs'] if j['id'] == 'legacy')
        self.assertEqual((row['qase']['state'], row['qase']['outdated'], row['qase']['count']), ('done', False, 3))
        self.assertIn('confirmed_warnings', self.read('output/approved/qase_import.json'))
        c = self.get('/api/data')['draft']['cases'][0]; c['title'] = 'Фича: изменено'; self.post('/api/save', {'index': 0, 'case': c})
        row = next(j for j in self.get('/api/data')['jobs'] if j['id'] == 'legacy')
        self.assertEqual((row['qase']['state'], row['qase']['outdated']), ('changed', True))


class TestPartialImportOnFeatureCard(TS.TestQaseImport):
    """Импорт, прерванный ошибкой Qase, не выглядит синхронизированным: карточка показывает «incomplete» с числом созданных кейсов."""
    fail_case_at = 1
    test_projects_hide_demo_and_automation = test_requires_translation_and_confirmation = None
    test_full_import_structure_fields_and_no_duplicates = test_unknown_value_blocks_before_any_write = None
    test_requires_all_approved = None

    def test_failed_import_is_incomplete_then_done_after_resume(self):
        self.translated(); self.post('/api/qase/import', self.body()); self.assertEqual(self.wait_import()['state'], 'failed')
        row = next(j for j in self.get('/api/data')['jobs'] if j['id'] == 'legacy')
        self.assertEqual((row['qase']['state'], row['qase']['count']), ('failed', 1))
        self.post('/api/qase/import', self.body()); self.assertEqual(self.wait_import()['state'], 'done')
        row = next(j for j in self.get('/api/data')['jobs'] if j['id'] == 'legacy')
        self.assertEqual((row['qase']['state'], row['qase']['count'], row['qase']['outdated']), ('done', 3, False))


if __name__ == '__main__':
    unittest.main()
