"""Fix with AI — Stage 6.0 (scripts/qa_fix.py): контекст, схема ответа, область изменений, защищённые поля, решение о ревьюере,
проверка ответа ревьюера. AI не вызывается: ответы генератора и ревьюера — подставные (mock AI). Реальные work/ и output/ не меняются.

  python3 -m unittest review.tests.test_qa_fix  (или discover -s review/tests)
"""
import copy, hashlib, json, os, re, shutil, subprocess, sys, tempfile, unittest
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT / 'scripts'))
import qa_fix as Q  # noqa: E402
import ba_update  # noqa: E402

REQ = '\n'.join(['# Source: requirements/X/X.md', ''] + [f'L{n:03d}: строка {n}' for n in range(1, 41)])
AC_DOC = {'source': 'requirements/X/X.md', 'items': [
    {'id': 'US1-AC-01', 'lines': 'L010-L011', 'quote': 'строка 10', 'kind': 'rule'},
    {'id': 'US1-AC-02', 'lines': 'L013-L013', 'quote': 'строка 13', 'kind': 'error'},
    {'id': 'US1-AC-03', 'lines': 'L030-L030', 'quote': 'строка 30', 'kind': 'rule'}]}
DISC = {'items': [
    {'id': 'REQ-001', 'type': 'discrepancy', 'title': 'Текст ошибки', 'question': 'Какой текст?', 'status': 'resolved',
     'decision': 'Текст ошибки: «Group already exists»', 'decision_version': 2, 'affected_requirements': ['US1-AC-02']},
    {'id': 'REQ-002', 'type': 'ambiguity', 'title': 'Лимит', 'question': 'Какой лимит?', 'status': 'new', 'decision': 'черновик',
     'affected_test_cases': ['GRP-001']},
    {'id': 'REQ-003', 'type': 'ambiguity', 'title': 'Чужое', 'status': 'resolved', 'decision': 'x', 'affected_requirements': ['US9-AC-01']}]}


def compact_case(**over):
    c = {'key': 'GRP-001', 'ac': ['US1-AC-01', 'US1-AC-02'], 'title': 'Groups: создать группу',
         'description': 'Открыть Groups и создать группу. Ожидаемый результат: группа создана.',
         'preconditions': 'Пользователь с правом Manage groups.', 'priority': 'medium', 'level': 'critical_path', 'layer': 'functional',
         'tags': ['Permissions', 'Manager Area'], 'suite': ['Manager Area', 'Groups'],
         'open_questions': ['Какой лимит длины имени группы?', 'Где виден журнал аудита?'],
         'steps': [['Открыть Groups', '', ''], ['Создать группу «QA»', 'QA', 'Группа «QA» в списке'],
                   ['Создать группу «QA» повторно', 'QA', 'Отображается ошибка']]}
    c.update(over)
    return c


COMPACT = {'work_item': '18565', 'platform': 'web', 'suite_path': ['18565 | Permissions'],
           'cases': [compact_case(), compact_case(key='GRP-002', title='Groups: удалить группу', ac=['US1-AC-03'])]}


def context(comment='Раздели шаг 3', case=None):
    return Q.build_context(case or compact_case(), comment, AC_DOC, REQ, DISC, COMPACT)[0]


# ---------------- mock AI ----------------
def gen(case=None, outcome='changes', **kw):
    out = {'outcome': outcome, 'rationale': 'Шаг 3 разделён по комментарию QA.', 'applied': [{'request': 'Раздели шаг 3', 'change': 'шаг 3 → шаги 3–4'}],
           'unapplied': [], 'closed_questions': [], 'conflicts': []}
    if case is not None:
        out['case'] = case
    out.update(kw)
    return out


def split_step(c=None):
    c = copy.deepcopy(c or compact_case())
    c['steps'][2:] = [['Ввести имя «QA» повторно и сохранить', 'QA', 'Отображается ошибка «Group already exists»'],
                      ['Открыть список групп', '', 'В списке одна группа «QA»']]
    return c


def review(verdict='PASS', check='addressed', findings=None, summary='ok'):
    return {'verdict': verdict, 'summary': summary, 'comment_check': check, 'findings': findings or []}


class TestContext(unittest.TestCase):
    def test_minimal_context(self):
        ctx, st = Q.build_context(compact_case(), '  Раздели шаг 3  ', AC_DOC, REQ, DISC, COMPACT)
        self.assertEqual(ctx['mode'], 'QA_FIX'); self.assertEqual(ctx['comment'], 'Раздели шаг 3')
        self.assertEqual([a['id'] for a in ctx['acceptance_criteria']], ['US1-AC-01', 'US1-AC-02'])  # только AC кейса
        self.assertEqual([f['lines'] for f in ctx['requirement_fragments']], ['L008-L015'])  # ±2 строки, диапазоны объединены
        self.assertNotIn('строка 30', json.dumps(ctx, ensure_ascii=False))  # AC другого кейса не передаётся
        self.assertEqual([o['key'] for o in ctx['other_cases']], ['GRP-002'])
        self.assertEqual(set(ctx['other_cases'][0]), {'key', 'title', 'ac', 'level', 'suite', 'platform'})  # без шагов и текстов
        self.assertEqual(ctx['feature'], {'suite_path': ['18565 | Permissions'], 'work_item': '18565', 'platform': 'web'})
        self.assertEqual(st['missing_ac'], []); self.assertFalse(st['fragments_truncated'])
        self.assertLess(st['chars'], 8000)

    def test_ba_decisions_open_and_agreed(self):
        d = {x['id']: x for x in context()['ba_decisions']}
        self.assertEqual(set(d), {'REQ-001', 'REQ-002'})  # по AC и по кейсу; REQ-003 — чужой AC
        self.assertFalse(d['REQ-001']['open']); self.assertIn('Group already exists', d['REQ-001']['decision'])
        self.assertTrue(d['REQ-002']['open']); self.assertIsNone(d['REQ-002']['decision'])  # черновик решения не передаётся

    def test_comment_required_and_limited(self):
        for bad in ('', '   ', None):
            with self.assertRaises(ValueError): Q.build_context(compact_case(), bad, AC_DOC, REQ, DISC, COMPACT)
        with self.assertRaises(ValueError): Q.build_context(compact_case(), 'x' * 2001, AC_DOC, REQ, DISC, COMPACT)
        with self.assertRaises(ValueError): Q.build_context({'title': 'no key'}, 'x', AC_DOC, REQ, DISC, COMPACT)

    def test_fragments_limit_and_plain_text(self):
        frags, trunc = Q.requirement_fragments(REQ, ['L001-L040'], limit=100)
        self.assertTrue(trunc); self.assertEqual(frags, [])
        self.assertEqual(Q.requirement_fragments('без нумерации строк', ['L001-L002']), ([], False))
        self.assertEqual(Q.line_ranges('L005-L009; L012, L020-21'), [(5, 9), (12, 12), (20, 21)])

    def test_missing_ac_reported(self):
        _, st = Q.build_context(compact_case(ac=['US1-AC-01', 'US7-AC-99']), 'x', AC_DOC, REQ, DISC, COMPACT)
        self.assertEqual(st['missing_ac'], ['US7-AC-99'])

    def test_unsupported_requests(self):
        U = Q.unsupported_requests
        self.assertEqual(U('Измени Priority на High. Раздели шаги.'), [])
        self.assertEqual(U('Проверь статус заявки и тип данных поля'), [])  # текст кейса, а не поля Qase
        self.assertEqual(U('Поменяй Status на Actual, Severity на major, Type на Smoke и Case Kind'), ['Status', 'Severity', 'Type', 'Case Kind'])
        self.assertEqual(U('Перенеси кейс в другой сьют и убери привязку к AC-02'), ['Suite', 'AC links'])
        self.assertTrue(Q.platform_requested('Platform — только Web')); self.assertFalse(Q.platform_requested('Раздели шаг 3'))

    def test_prompts_use_existing_agents(self):
        g = Q.build_prompt('test-case-generator', 'QA_FIX'); r = Q.build_prompt('test-case-reviewer', 'QA_FIX_REVIEW')
        self.assertIn('Follow the «QA FIX» section', g); self.assertIn('QA FIX mode (Dashboard → Fix with AI', g)
        self.assertIn('Follow the «QA FIX REVIEW» section', r); self.assertIn('QA FIX REVIEW mode', r)
        for p in (g, r):
            self.assertIn('# QA_AGENT_RULES.md (excerpt)', p); self.assertIn('## Case quality', p); self.assertNotIn('## Token discipline', p)
        # 6.1: в промпт попадает только раздел своего режима; агенты (файлы) не изменены и содержат все режимы
        self.assertNotIn('BA UPDATE mode (', g); self.assertNotIn('BA UPDATE REVIEW mode (', r)
        agents = {a: (PROJECT / f'.claude/agents/{a}.md').read_text(encoding='utf-8') for a in ('test-case-generator', 'test-case-reviewer')}
        self.assertIn('BA UPDATE mode (', agents['test-case-generator']); self.assertIn('BA UPDATE REVIEW mode (', agents['test-case-reviewer'])


class TestModePrompts(unittest.TestCase):
    """Stage 6.1: сборка промпта по режиму — общие правила + раздел выбранного режима + выдержка QA_AGENT_RULES.md."""
    SECTIONS = {'GENERATE': 'GENERATE mode (inputs', 'FIX': '\nFIX mode (', 'BA_UPDATE_GENERATOR': 'BA UPDATE mode (',
                'BA_UPDATE_REVIEWER': 'BA UPDATE REVIEW mode (', 'QA_FIX': 'QA FIX mode (', 'QA_FIX_REVIEW': 'QA FIX REVIEW mode (',
                # генерация порциями (scripts/batch_gen.py)
                'PLAN_STRUCTURE': 'PLAN STRUCTURE mode (', 'PLAN_ITEMS': 'PLAN ITEMS mode (', 'PLAN_CONSOLIDATE': 'PLAN CONSOLIDATE mode (', 'BATCH': '\nBATCH mode (',
                'BATCH_FIX': 'BATCH FIX mode (', 'REVIEW_PASS': 'REVIEW PASS mode (', 'DUPLICATE_CHECK': 'DUPLICATE CHECK mode ('}

    def test_each_mode_gets_only_its_section(self):
        for mode in Q.TOOLLESS_MODES:
            p = Q.toolless_prompt(mode)
            with self.subTest(mode=mode):
                self.assertTrue(p.startswith(f'MODE: {mode}.'))
                self.assertEqual(p.count(self.SECTIONS[mode]), 1)
                for other, marker in self.SECTIONS.items():
                    if other != mode:
                        self.assertNotIn(marker, p)

    def test_common_rules_kept_file_workflow_dropped(self):
        for mode, (agent, _) in Q.TOOLLESS_MODES.items():
            p = Q.toolless_prompt(mode)
            with self.subTest(mode=mode):
                for must in ('# QA_AGENT_RULES.md (excerpt)', '## Business rules', 'reply with exactly one JSON object', 'Tool-less call'):
                    self.assertIn(must, p)
                wanted = Q.MODE_RULES.get(mode, Q.RULE_SECTIONS)  # только разделы правил своего режима
                for sec in Q.RULE_SECTIONS:
                    (self.assertIn if sec in wanted else self.assertNotIn)('## ' + sec, p)
                if agent == 'test-case-generator':
                    self.assertIn('You are a Valetax Senior Manual QA engineer', p); self.assertIn('Tags: write one feature tag', p)
                    self.assertIn('Never invent behavior, messages, limits or IDs', p)
                else:
                    self.assertIn('You are an independent Senior Manual QA Reviewer', p); self.assertIn('Do not assume the Generator is correct', p)
                    self.assertIn('Never edit cases, approve, change human approval status', p)
                for gone in ('Workspace:', '\nRead: `work/', 'Reply ≤10 lines:', 'Write `work/review.md`', '## Token discipline', '## Workflow'):
                    self.assertNotIn(gone, p)

    def test_server_ba_prompt_is_mode_scoped(self):
        sys.path.insert(0, str(PROJECT / 'review'))
        import server
        g = server.ba_agent_prompt('test-case-generator', 'BA_UPDATE_GENERATOR'); r = server.ba_agent_prompt('test-case-reviewer', 'BA_UPDATE_REVIEWER')
        self.assertIn('Follow the «BA UPDATE» section', g); self.assertIn('Follow the «BA UPDATE REVIEW» section', r)
        for p in (g, r):
            self.assertNotIn('QA FIX', p); self.assertIn('QA_AGENT_RULES.md', p)
        self.assertLess(len(g), 21000); self.assertLess(len(r), 21000)

    def test_mode_agent_mismatch_and_missing_section(self):
        with self.assertRaises(ValueError):
            Q.build_prompt('test-case-reviewer', 'QA_FIX')
        with self.assertRaises(ValueError):
            Q.toolless_prompt('GENERATE')
        with self.assertRaises(ValueError):
            Q.agent_mode_body('test-case-generator', 'NO SUCH')

    def test_sizes_smaller_than_full_agent(self):
        for mode, (agent, _) in Q.TOOLLESS_MODES.items():
            full = re.sub(r'\A---.*?---\s*', '', (PROJECT / f'.claude/agents/{agent}.md').read_text(encoding='utf-8'), flags=re.S)
            with self.subTest(mode=mode):
                self.assertLess(len(Q.agent_mode_body(agent, Q.TOOLLESS_MODES[mode][1])), len(full) * 0.6)


class TestValidateGeneration(unittest.TestCase):
    def ok(self, out, comment='Раздели шаг 3', before=None, ctx=True):
        b = before or compact_case()
        res, errs = Q.validate_generation(out, b, comment, context(comment, b) if ctx else None)
        self.assertEqual(errs, []); return res

    def bad(self, out, comment='Раздели шаг 3', before=None, needle=''):
        b = before or compact_case()
        res, errs = Q.validate_generation(out, b, comment, context(comment, b))
        self.assertIsNone(res); self.assertTrue(errs)
        if needle: self.assertTrue(any(needle in e for e in errs), errs)
        return errs

    def test_changes_steps_need_review(self):
        res = self.ok(gen(split_step()))
        self.assertEqual(res['status'], 'changes'); self.assertEqual(res['changed_fields'], ['steps']); self.assertTrue(res['needs_review'])
        self.assertEqual(len(res['case']['steps']), 4)

    def test_reviewer_skipped_only_for_priority_and_tags(self):
        c = compact_case(priority='high')
        self.assertFalse(self.ok(gen(c), 'Измени Priority на High')['needs_review'])
        c = compact_case(tags=['Permissions', 'Manager Area', 'Member Area'])
        self.assertFalse(self.ok(gen(c), 'Добавь тег Member Area')['needs_review'])
        for over, cm in (({'level': 'extended'}, 'Level extended'), ({'layer': 'e2e'}, 'Layer e2e'), ({'platform': 'mobile'}, 'Platform Mobile'),
                         ({'title': 'Groups: создать группу с уникальным именем'}, 'title'), ({'description': 'Создать группу. Ожидаемый результат: группа в списке.'}, 'd'),
                         ({'preconditions': 'Роль Admin.'}, 'p'), ({'postconditions': 'Удалить группу «QA».'}, 'p'),
                         ({'open_questions': ['Какой лимит длины имени группы?', 'Где виден журнал аудита?', 'Новый вопрос?']}, 'вопрос'),
                         ({'priority': 'high', 'title': 'Groups: создать группу «QA»'}, 'Priority')):
            res = self.ok(gen(compact_case(**over)), cm)
            self.assertTrue(res['needs_review'], over)
        self.assertTrue(Q.needs_review(['priority'], [{'question': 'q', 'basis': 'b'}]))  # закрытый вопрос — всегда ревьюер

    def test_qase_only_fields_rejected(self):
        for f, v in (('status', 'actual'), ('severity', 'major'), ('type', 'smoke'), ('custom_fields', []), ('id', 77), ('case_key', 'X'), ('source_ref', 'AC-1')):
            c = {**split_step(), f: v}
            self.bad(gen(c), needle=f'case.{f}')
        errs = self.bad(gen({**split_step(), 'status': 'actual'}))
        self.assertIn('manually in Edit', errs[0])

    def test_protected_fields(self):
        for f, v in (('key', 'GRP-099'), ('ac', ['US1-AC-01']), ('suite', ['Member Area']), ('work_item', '99999')):
            self.bad(gen({**split_step(), f: v}), needle=f'case.{f} is protected')
        res = self.ok(gen({**split_step(), 'ac': ['US1-AC-02', 'US1-AC-01']}))  # порядок AC не важен
        self.assertEqual(res['changed_fields'], ['steps'])
        c = split_step(); del c['suite']
        self.assertEqual(self.ok(gen(c))['case']['suite'], ['Manager Area', 'Groups'])  # пропущенное защищённое поле сохраняется

    def test_enums(self):
        self.bad(gen(compact_case(priority='urgent')), 'Priority urgent', needle='case.priority')
        self.bad(gen(compact_case(level='regression')), needle='case.level')
        self.bad(gen(compact_case(layer='unit')), needle='case.layer')
        self.bad(gen(compact_case(layer='api')), needle='case.layer')  # не подтверждённый в Qase — только вручную
        self.ok(gen(split_step(compact_case(layer='api'))), before=compact_case(layer='api'))  # уже стоящий api не мешает

    def test_platform_only_on_request(self):
        self.bad(gen({**split_step(), 'platform': 'mobile'}), needle='does not ask')
        self.ok(gen(compact_case(platform='mobile')), 'Platform — только Mobile')
        self.bad(gen(compact_case(platform='ios')), 'Platform iOS', needle='must be one of')

    def test_tags(self):
        self.bad(gen(compact_case(tags=['Manager Area'])), 'тег', needle='feature tag')
        self.bad(gen(compact_case(tags=['Permissions', 'Manager Area', 'groups-crud'])), 'тег', needle='only area tags')
        self.bad(gen(compact_case(tags=['Permissions', 'Manager Area', 'Smoke'])), 'тег')
        self.bad(gen(compact_case(tags=['Permissions', 'Manager Area', 'Manager Area'])), 'тег', needle='duplicate')
        self.ok(gen(compact_case(tags=['Permissions'])), 'Убери тег Manager Area')

    def test_steps_structure(self):
        for steps in ([], [['a', 'b']], [['a', '', '']], [['', '', 'x']], 'text', [['a', 1, 'x']]):
            self.bad(gen(compact_case(steps=steps)), needle='step')

    def test_same_case_is_no_changes(self):
        res = self.ok(gen(compact_case()))
        self.assertEqual(res['status'], 'no_changes'); self.assertIsNone(res['case']); self.assertEqual(res['changed_fields'], [])
        res = self.ok(gen(compact_case(description=compact_case()['description'] + '  ')))  # пробелы — не изменение
        self.assertEqual(res['status'], 'no_changes')

    def test_no_changes_and_conflict(self):
        self.assertEqual(self.ok(gen(outcome='no_changes'))['status'], 'no_changes')
        self.bad(gen(split_step(), outcome='no_changes'), needle='use changes')
        conf = [{'request': 'Убери проверку ошибки', 'source': 'US1-AC-02', 'detail': 'AC-02 требует ошибку при дубле'}]
        res = self.ok(gen(outcome='conflict', conflicts=conf), 'Убери проверку ошибки')
        self.assertEqual(res['status'], 'conflict'); self.assertIsNone(res['case'])
        self.bad(gen(outcome='conflict'), needle='conflicts must explain')
        self.bad(gen(split_step(), outcome='conflict', conflicts=conf), needle='must not be changed')

    def test_partial_and_unsupported(self):
        un = [{'request': 'Укажи точное сообщение об ошибке', 'reason': 'missing_information', 'detail': 'Текста нет в AC'}]
        res = self.ok(gen(split_step(), unapplied=un))
        self.assertEqual(res['status'], 'partial')  # частично выполненный комментарий не выдаётся за полный
        res = self.ok(gen(split_step()), 'Раздели шаг 3 и поменяй Status на Actual')
        self.assertEqual(res['status'], 'partial')
        self.assertEqual([(u['request'], u['reason'], u.get('source')) for u in res['unapplied']], [('Status', 'unsupported_field', 'python')])
        res = self.ok(gen(outcome='no_changes', unapplied=[{'request': 'Status', 'reason': 'unsupported_field', 'detail': 'вручную'}]), 'Поменяй Status')
        self.assertEqual(len(res['unapplied']), 1)  # уже перечисленное AI не дублируется

    def test_open_questions(self):
        oq = ['Где виден журнал аудита?']
        self.bad(gen(compact_case(open_questions=oq)), 'Закрой вопрос', needle='without basis')
        cq = [{'question': 'Какой лимит длины имени группы?', 'basis': 'REQ-002: лимит 50'}]
        self.bad(gen(compact_case(open_questions=oq), closed_questions=cq), 'Закрой вопрос', needle='open Requirements Review item')
        cq = [{'question': 'Какой лимит длины имени группы?', 'basis': 'по ощущениям'}]
        self.bad(gen(compact_case(open_questions=oq), closed_questions=cq), 'Закрой вопрос', needle='no AC / agreed decision')
        cq = [{'question': 'Какой лимит длины имени группы?', 'basis': 'REQ-001 v2 и US1-AC-02: «Group already exists»'}]
        res = self.ok(gen(compact_case(open_questions=oq), closed_questions=cq), 'Закрой вопрос')
        self.assertTrue(res['needs_review']); self.assertEqual(res['changed_fields'], ['open_questions'])

    def test_malformed_answers(self):
        for out, needle in (('text', 'not a JSON object'), ([], 'not a JSON object'), ({'outcome': 'done', 'rationale': 'x'}, 'outcome'),
                            (gen(split_step(), rationale=''), 'rationale'), (gen(split_step(), unapplied='x'), 'unapplied'),
                            (gen(split_step(), unapplied=[{'request': 'a', 'reason': 'lazy'}]), 'reason must be'),
                            (gen(split_step(), applied=[{'request': 'a'}]), 'change is required'), (gen(None), 'case must be an object')):
            res, errs = Q.validate_generation(out, compact_case(), 'Раздели шаг 3', context())
            self.assertIsNone(res); self.assertTrue(any(needle in e for e in errs), (needle, errs))

    def test_without_context(self):
        res, errs = Q.validate_generation(gen(split_step()), compact_case(), 'Раздели шаг 3')
        self.assertEqual(errs, []); self.assertEqual(res['status'], 'changes')


class TestReview(unittest.TestCase):
    RES = {'status': 'changes', 'unapplied': []}
    PART = {'status': 'partial', 'unapplied': [{'request': 'x', 'reason': 'missing_information'}]}
    BLK = {'field': 'steps', 'severity': 'high', 'blocking': True, 'comment': 'Текст ошибки выдуман'}
    NOTE = {'field': 'title', 'severity': 'low', 'blocking': False, 'comment': 'стиль'}

    def test_pass(self):
        ok, reasons, n = Q.validate_review(review(findings=[self.NOTE]), self.RES)
        self.assertTrue(ok); self.assertEqual(reasons, []); self.assertEqual(len(n['notes']), 1)

    def test_no_artificial_pass(self):
        ok, reasons, _ = Q.validate_review(review(findings=[self.BLK]), self.RES)
        self.assertFalse(ok); self.assertTrue(any('PASS with blocking' in r for r in reasons))
        ok, _, _ = Q.validate_review(review(findings=[{**self.BLK, 'blocking': None}]), self.RES)  # не указано = блокирующее
        self.assertFalse(ok)
        ok, reasons, _ = Q.validate_review(review(check='not_addressed'), self.RES)
        self.assertFalse(ok); self.assertTrue(any('does not do what' in r for r in reasons))
        ok, reasons, _ = Q.validate_review(review(check='partial'), self.RES)
        self.assertFalse(ok); self.assertTrue(any('partly' in r for r in reasons))
        self.assertTrue(Q.validate_review(review(check='partial'), self.PART)[0])

    def test_non_pass(self):
        self.assertFalse(Q.validate_review(review('NEEDS_FIX'), self.RES)[0])  # без замечаний — не принимается
        self.assertFalse(Q.validate_review(review('NEEDS_CLARIFICATION', findings=[self.BLK]), self.RES)[0])
        self.assertTrue(Q.validate_review(review('NEEDS_FIX', findings=[self.NOTE]), self.RES)[0])  # только заметки вне scope (как D2 у BA)

    def test_malformed(self):
        for rev in ('x', {}, {'verdict': 'OK', 'comment_check': 'addressed'}, {'verdict': 'PASS'}, {'verdict': 'PASS', 'comment_check': 'yes'}):
            ok, reasons, n = Q.validate_review(rev, self.RES)
            self.assertFalse(ok); self.assertIsNone(n); self.assertTrue(reasons)

    def test_review_input(self):
        ctx = context(); res = self.__class__.RES | {'case': split_step(), 'applied': [{'request': 'a', 'change': 'b'}]}
        ri = Q.review_input(ctx, res)
        self.assertEqual(ri['mode'], 'QA_FIX_REVIEW'); self.assertEqual(ri['before'], compact_case()); self.assertEqual(ri['after'], split_step())
        self.assertEqual(ri['comment'], ctx['comment']); self.assertEqual(ri['ba_decisions'], ctx['ba_decisions'])


def fingerprint(c):  # = server.case_fingerprint
    return hashlib.sha256(ba_update.fingerprint_content(c).encode()).hexdigest()


class TestDashboardRoundTrip(unittest.TestCase):
    """Кейс Dashboard с ручными правками QA (Status, Case Kind, Severity, Platform) → compact → mock AI → validate → draft:
    поля, которые QA FIX не меняет, сохраняются (как у BA Update и build_qase.py, Stage 3.1)."""

    def test_manual_fields_survive(self):
        ac_items = {a['id']: a for a in AC_DOC['items']}
        root = copy.deepcopy(COMPACT)
        draft = ba_update.to_draft(compact_case(), root, ac_items)
        draft.update(status='actual', severity='major')
        kind = next(f for f in draft['custom_fields'] if f.get('title') == 'Case Kind'); kind['value'] = ['Test case']
        before = ba_update.to_compact(draft, compact_case(), root)
        self.assertEqual(ba_update.lossy_fields(draft, compact_case(), root, ac_items), [])
        res, errs = Q.validate_generation(gen({**split_step(before), 'priority': 'high'}), before, 'Раздели шаг 3, Priority High',
                                          Q.build_context(before, 'Раздели шаг 3, Priority High', AC_DOC, REQ, DISC, root)[0])
        self.assertEqual(errs, []); self.assertEqual(res['changed_fields'], ['priority', 'steps'])
        after = ba_update.to_draft(res['case'], root, ac_items, draft)
        self.assertEqual((after['status'], after['severity']), ('actual', 'major'))
        self.assertEqual(next(f for f in after['custom_fields'] if f.get('title') == 'Case Kind')['value'], ['Test case'])
        self.assertEqual(after['custom_fields'], draft['custom_fields'])  # Platform и Case Kind не тронуты
        self.assertEqual((after['priority'], len(after['steps'])), ('high', 4))
        self.assertEqual(after['case_key'], 'GRP-001'); self.assertEqual(after['source_ref'], draft['source_ref'])
        self.assertNotEqual(fingerprint(after), fingerprint(draft))  # содержимое изменилось → Approval снимется
        self.assertEqual(ba_update.to_compact(after, res['case'], root), res['case'])  # compact ↔ draft без потерь (build_qase.py)

    def test_no_changes_keeps_fingerprint(self):
        ac_items = {a['id']: a for a in AC_DOC['items']}
        draft = ba_update.to_draft(compact_case(), COMPACT, ac_items)
        before = ba_update.to_compact(draft, compact_case(), COMPACT)
        res, _ = Q.validate_generation(gen(before), before, 'Раздели шаг 3')
        self.assertEqual(res['status'], 'no_changes')
        self.assertEqual(fingerprint(ba_update.to_draft(before, COMPACT, ac_items, draft)), fingerprint(draft))


class TestCli(unittest.TestCase):
    """CLI для server.py (как ba_update.py): временная копия проекта, legacy и job-каталог."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='qafix_'))
        shutil.copytree(PROJECT / 'scripts', self.tmp / 'scripts', ignore=shutil.ignore_patterns('__pycache__'))
        shutil.copytree(PROJECT / '.claude/agents', self.tmp / '.claude/agents')
        for f in ('qa_config.json', 'QA_AGENT_RULES.md'): shutil.copy(PROJECT / f, self.tmp / f)
        for base in (self.tmp, self.tmp / 'jobs/F-1'):
            (base / 'work').mkdir(parents=True)
            for name, v in (('cases_compact.json', COMPACT), ('ac.json', AC_DOC), ('discrepancies.json', DISC)):
                (base / 'work' / name).write_text(json.dumps(v, ensure_ascii=False), encoding='utf-8')
            (base / 'work/req_numbered.md').write_text(REQ, encoding='utf-8')

    def tearDown(self): shutil.rmtree(self.tmp, ignore_errors=True)

    def run_cli(self, cmd, data, job=None, ok=True):
        env = {k: v for k, v in os.environ.items() if k != 'QA_JOB'}
        if job: env['QA_JOB'] = job
        r = subprocess.run([sys.executable, 'scripts/qa_fix.py', cmd], input=json.dumps(data, ensure_ascii=False), cwd=self.tmp, env=env,
                           capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode == 0, ok, r.stderr)
        return json.loads(r.stdout) if ok else r.stderr

    def test_context_legacy_and_job(self):
        d = self.run_cli('context', {'key': 'GRP-001', 'comment': 'Раздели шаг 3'})
        self.assertEqual(d['context']['case']['key'], 'GRP-001'); self.assertEqual(d['stats']['fragments'], 1)
        (self.tmp / 'jobs/F-1/work/cases_compact.json').write_text(json.dumps({**COMPACT, 'platform': 'mobile'}), encoding='utf-8')
        d = self.run_cli('context', {'key': 'GRP-001', 'comment': 'x'}, job='F-1')
        self.assertEqual(d['context']['feature']['platform'], 'mobile')  # данные своей фичи
        self.assertIn('QA comment is empty', self.run_cli('context', {'key': 'GRP-001', 'comment': ''}, ok=False))
        self.assertIn('not in work/cases_compact.json', self.run_cli('context', {'key': 'NOPE', 'comment': 'x'}, ok=False))

    def test_validate_review_prompt(self):
        ctx = self.run_cli('context', {'key': 'GRP-001', 'comment': 'Раздели шаг 3'})['context']
        v = self.run_cli('validate', {'out': gen(split_step()), 'before': ctx['case'], 'comment': ctx['comment'], 'context': ctx})
        self.assertEqual(v['errors'], []); self.assertEqual(v['result']['status'], 'changes')
        ri = self.run_cli('review_input', {'context': ctx, 'result': v['result']})
        self.assertEqual(ri['after'], split_step())
        r = self.run_cli('review', {'review': review(), 'result': v['result']})
        self.assertTrue(r['accepted'])
        v = self.run_cli('validate', {'out': gen({**split_step(), 'status': 'actual'}), 'before': ctx['case'], 'comment': 'x'})
        self.assertIsNone(v['result']); self.assertTrue(v['errors'])
        p = self.run_cli('prompt', {'agent': 'test-case-reviewer', 'mode': 'QA_FIX_REVIEW'})
        self.assertIn('QA FIX REVIEW mode', p['system'])
        self.assertFalse(any((self.tmp / 'work').glob('*.tmp')))  # CLI ничего не пишет


if __name__ == '__main__':
    unittest.main()
