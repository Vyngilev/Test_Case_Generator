"""scripts/requirements_review.py: слияние прогонов Requirements Review без потерь и дублей ID."""
import json, subprocess, sys, unittest
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT / 'scripts'))
import requirements_review as rr  # noqa: E402


def q(text, **kw):
    """Valid v2 agent item: concrete title, plain-language question, one referenced source."""
    x = {'type': 'ambiguity', 'title': text, 'question': text + ': какое поведение необходимо реализовать в этом случае?',
         'severity': 'minor', 'sources': [{'type': 'wiki', 'title': 'Wiki page', 'reference': 'Wiki: ' + text}]}
    x.update(kw)
    return x


class TestRequirementsReviewMerge(unittest.TestCase):
    def test_different_questions_without_anchors_do_not_collide(self):
        run = {'items': [q('Q1'), q('Q2')]}
        first = rr.merge({'items': []}, run)
        self.assertEqual([x['id'] for x in first['items']], ['REQ-001', 'REQ-002'])
        second = rr.merge(first, run)  # повторный прогон: те же ID, ничего не пропало
        self.assertEqual(sorted(x['id'] for x in second['items']), ['REQ-001', 'REQ-002'])
        self.assertEqual(sorted(x['title'] for x in second['items']), ['Q1', 'Q2'])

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
        self.assertEqual((len(nxt['items']), x['id'], x['status'], x['decision'], x['severity'], x['title']),
                         (1, 'REQ-001', 'resolved', 'Так', 'blocking', 'Как именно?'))

    def test_agent_id_collision_gets_new_id_and_old_issue_kept(self):
        base = rr.merge({'items': []}, {'items': [q('Старый')]})
        out = rr.merge(base, {'items': [q('Новый', id='REQ-001')]})
        self.assertEqual(sorted(x['id'] for x in out['items']), ['REQ-001', 'REQ-002'])
        self.assertEqual({x['id']: x['title'] for x in out['items']}['REQ-001'], 'Старый')

    def test_invalid_job_rejected(self):
        r = subprocess.run([sys.executable, str(PROJECT / 'scripts/requirements_review.py'), '--input',
                            str(PROJECT / 'examples/discrepancies.example.json'), '--job', '../../x', '--check'],
                           capture_output=True, text=True)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn('invalid --job', r.stderr)

    def test_example_is_valid_input(self):
        doc = json.loads((PROJECT / 'examples/discrepancies.example.json').read_text(encoding='utf-8'))
        self.assertEqual(len(rr.merge({'items': []}, doc)['items']), 1)



def disc(**kw):
    """Valid discrepancy: two sources with verbatim quote / labeled design description and conflicting values."""
    x = {'type': 'discrepancy', 'title': 'Переход после успешного сброса пароля', 'severity': 'major',
         'question': 'В Wiki после сброса пароля клиент переходит на Main Dashboard через 5 секунд, в Figma — Sign In с таймером 00:10. '
                     'Какое поведение необходимо реализовать?',
         'context': 'Разные экраны перехода и разное время.', 'affected_requirements': ['US1-AC-6'],
         'sources': [{'source_id': 'wiki', 'type': 'wiki', 'title': 'Reset Password', 'reference': 'W2-5',
                      'quote': 'клиент перенаправляется на Main Dashboard через 5 секунд', 'values': ['Main Dashboard', '5 секунд']},
                     {'source_id': 'figma', 'type': 'figma', 'title': 'Set Password', 'reference': 'M1-14',
                      'visual_description': 'Password changed, кнопка Sign In и таймер 00:10', 'values': ['Sign In', '00:10']}]}
    x.update(kw)
    return x


class TestRequirementsReviewQuality(unittest.TestCase):
    """QA_AGENT_RULES.md → «Requirements Review quality»: проверяемая часть правил для новых вопросов агента."""

    def errors(self, *items):
        with self.assertRaises(ValueError) as cm:
            rr.merge({'items': []}, {'items': list(items)})
        return str(cm.exception)

    def test_valid_discrepancy_with_values_is_accepted(self):
        out = rr.merge({'items': []}, {'items': [disc()]})['items'][0]
        self.assertEqual((out['id'], out['sources'][1]['values']), ('REQ-001', ['Sign In', '00:10']))

    def test_test_organization_questions_are_rejected(self):
        for text in ('Как одновременно отправить два запроса для проверки race condition?',
                     'Какие тестовые данные использовать для проверки лимита вывода средств клиента?',
                     'Как получить доступ к стенду для проверки Insider Flag в нашем окружении?',
                     'C6: W2-5 vs M1-14. В кейсе используется существующее подтверждение, оставить ли так?',
                     'Проверка на сервере: точное одновременное отправление двух запросов согласовать с DEV перед прогоном.',
                     'Проверка возможна только с доступом к логам и БД; кто выдаст доступ для этой проверки?'):
            with self.subTest(text=text):
                self.assertIn('not a requirements question', self.errors(q('Вопрос', question=text)))

    def test_product_questions_about_concurrency_are_kept(self):
        ok = q('Повторный запрос на вывод', question='Что должна сделать система, если клиент одновременно отправит два запроса на вывод средств?')
        self.assertEqual(len(rr.merge({'items': []}, {'items': [ok]})['items']), 1)

    def test_question_must_be_plain_language_not_ids(self):
        self.assertIn('plain-language sentence', self.errors(q('Переход', question='C6: W2-5 vs M1-14?')))

    def test_title_required_and_not_the_question(self):
        self.assertIn('title is required', self.errors(q('X', title='')))
        long_q = 'Какой экран нужно показать клиенту после успешного сброса пароля?'
        self.assertIn('short problem name', self.errors(q('X', title=long_q, question=long_q)))

    def test_legacy_types_rejected_for_new_issues(self):
        for t in ('missing_scenario', 'scope_clarification', 'dependency', 'risk'):
            with self.subTest(t=t):
                self.assertIn('kept only for old records', self.errors(q('Вопрос', type=t)))

    def test_discrepancy_needs_two_evidenced_sources(self):
        one = disc(); one['sources'] = one['sources'][:1]
        self.assertIn('≥2 sources', self.errors(one))

    def test_quote_and_visual_description_are_exclusive(self):
        both = disc(); both['sources'][1]['quote'] = 'Sign In 00:10'
        self.assertIn('not both', self.errors(both))

    def test_values_must_come_from_the_evidence(self):
        bad = disc(); bad['sources'][0]['values'] = ['Main Dashboard', '10 секунд']
        self.assertIn('"10 секунд" is not in its quote', self.errors(bad))

    def test_single_source_gap_needs_a_reference(self):
        ok = q('Empty State в Rewards', type='missing_requirement',
               question='В Figma и Wiki не описано, что показывать в Rewards, когда у клиента нет доступных наград. Какое Empty State необходимо отображать?')
        self.assertEqual(len(rr.merge({'items': []}, {'items': [ok]})['items']), 1)
        self.assertIn('at least one source', self.errors(dict(ok, sources=[{'type': 'wiki'}])))

    def test_all_rejected_items_reported_at_once(self):
        msg = self.errors(q('A', title=''), q('B', type='risk'))
        self.assertIn('title is required', msg); self.assertIn('kept only for old records', msg)

    def test_agent_cannot_record_a_decision(self):
        out = rr.merge({'items': []}, {'items': [disc(decision='Sign In', decided_by='AI', decision_ref='x', test_update={'state': 'updated'})]})['items'][0]
        for f in ('decision', 'decided_by', 'decision_ref', 'test_update'):
            self.assertNotIn(f, out)

    def test_resolved_issue_not_recreated_and_flagged_when_sources_change(self):
        base = rr.merge({'items': []}, {'items': [disc()]})
        base['items'][0].update(status='resolved', decision='Sign In через 10 секунд', decision_ref='chat/1', decision_version=1)
        same = rr.merge(base, {'items': [disc(question=disc()['question'] + ' Уточните, пожалуйста.')]})['items']
        self.assertEqual((len(same), same[0]['status'], same[0].get('needs_reconfirmation')), (1, 'resolved', None))
        changed = disc(); changed['sources'][0]['quote'] = 'клиент перенаправляется на Main Dashboard через 3 секунды'
        changed['sources'][0]['values'] = ['Main Dashboard', '3 секунды']
        x = rr.merge(base, {'items': [changed]})['items']
        self.assertEqual(len(x), 1)
        x = x[0]
        self.assertEqual((x['status'], x['decision'], x['decision_ref'], x['needs_reconfirmation']),
                         ('resolved', 'Sign In через 10 секунд', 'chat/1', True))
        self.assertIn('reconfirm', x['history'][-1]['note'])

    def test_formatting_only_source_change_does_not_require_reconfirmation(self):
        base = rr.merge({'items': []}, {'items': [disc()]})
        base['items'][0].update(status='resolved', decision='Sign In', decision_ref='chat/1', decision_version=2,
                                test_update={'state': 'no_changes', 'decision_version': 2})
        fmt = disc(); fmt['sources'][0]['quote'] = '  «Клиент перенаправляется на MAIN DASHBOARD через 5   секунд.»  '
        fmt['sources'][1]['visual_description'] = 'Password changed; кнопка «Sign In» и таймер 00:10!'
        x = rr.merge(base, {'items': [fmt]})['items'][0]
        self.assertEqual((x.get('needs_reconfirmation'), x['decision_ref'], x['decision_version'], x['test_update']['state']),
                         (None, 'chat/1', 2, 'no_changes'))

    def test_open_issue_with_changed_sources_is_just_updated(self):
        base = rr.merge({'items': []}, {'items': [disc()]})
        changed = disc(); changed['sources'][0]['quote'] = 'клиент перенаправляется на Main Dashboard через 3 секунды'
        changed['sources'][0]['values'] = ['3 секунды']
        x = rr.merge(base, {'items': [changed]})['items'][0]
        self.assertNotIn('needs_reconfirmation', x); self.assertEqual(x['sources'][0]['values'], ['3 секунды'])

    def test_cli_reports_rejection_without_writing(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp) / 'run.json'
            run.write_text(json.dumps({'items': [q('Вопрос', question='Какие тестовые данные нужны для проверки этого сценария клиента?')]}), encoding='utf-8')
            r = subprocess.run([sys.executable, str(PROJECT / 'scripts/requirements_review.py'), '--input', str(run), '--check'],
                               capture_output=True, text=True)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn('not a requirements question', r.stderr)
        self.assertNotIn('Traceback', r.stderr)


if __name__ == '__main__':
    unittest.main()
