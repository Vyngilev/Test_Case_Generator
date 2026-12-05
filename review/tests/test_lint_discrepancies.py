"""lint_cases.lint_discrepancies: реестр Requirements Review (схема v2) — структура, решения, дословность цитат User Story."""
import json, sys, unittest
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT / 'scripts'))
import lint_cases  # noqa: E402

REQ = 'AC-11: Пользователь сбрасывает пароль по ссылке из письма. Ссылка действует 24 часа.'
AC = {'items': [{'id': 'AC-11', 'quote': 'Ссылка действует 24 часа.'}], 'uncovered': []}


def item(**kw):
    d = {'id': 'REQ-001', 'type': 'discrepancy', 'title': 'Срок действия ссылки сброса пароля',
         'question': 'В AC ссылка действует 24 часа, в Wiki — 1 час. Какой срок действия ссылки необходимо реализовать?', 'severity': 'major', 'status': 'new',
         'owner_roles': ['BA'], 'affected_requirements': ['AC-11'], 'affected_test_cases': ['TC-1'],
         'sources': [{'type': 'acceptance_criteria', 'title': 'US AC-11', 'reference': 'AC-11', 'quote': 'Ссылка действует 24 часа.'},
                     {'type': 'wiki', 'title': 'Reset Password', 'reference': '/Wiki/Reset', 'quote': 'Ссылка действует 1 час'}]}
    d.update(kw)
    return d


def run(items):
    return lint_cases.lint_discrepancies({'schema_version': 2, 'items': items}, AC, REQ, {'TC-1'})


class TestReviewRunWarning(unittest.TestCase):
    def test_warns_only_when_cases_exist_without_a_run(self):
        w = lint_cases.review_run_warnings({'items': []}, {'TC-1'})
        self.assertEqual(len(w), 1); self.assertIn('не выполнялся', w[0])
        self.assertEqual(lint_cases.review_run_warnings({'analysis': {'analyzed_at': '2026-12-05'}, 'items': []}, {'TC-1'}), [], 'a run with zero findings is fine')
        self.assertEqual(lint_cases.review_run_warnings({'items': []}, set()), [], 'no cases yet → no warning')
        self.assertEqual(lint_cases.review_run_warnings(None, {'TC-1'}), [], 'missing file is reported by lint_discrepancies')
        self.assertEqual(len(lint_cases.review_run_warnings({'analysis': {}, 'items': []}, {'TC-1'})), 1)


class TestLintDiscrepancies(unittest.TestCase):
    def test_valid_registry_and_shipped_example(self):
        self.assertEqual(run([item()]), ([], []))
        self.assertEqual(run([]), ([], []))
        ex = json.loads((PROJECT / 'examples/discrepancies.example.json').read_text(encoding='utf-8'))
        errs, _ = lint_cases.lint_discrepancies(ex, AC, '', set())  # без текста требования цитаты не сверяются
        self.assertEqual(errs, [])

    def test_figma_visual_description_counts_as_evidence(self):
        srcs = item()['sources']; srcs[1] = {'type': 'figma', 'title': 'Set Password', 'reference': 'M1-14', 'quote': None, 'visual_description': 'Экран Sign In'}
        self.assertEqual(run([item(sources=srcs)])[0], [])

    def test_missing_file_is_warning(self):
        errs, warns = lint_cases.lint_discrepancies(None, AC, REQ, set())
        self.assertEqual(errs, []); self.assertEqual(len(warns), 1)

    def test_discrepancy_needs_two_evidenced_sides(self):
        errs, _ = run([item(sources=[item()['sources'][0]])])
        self.assertTrue(any('≥2 источников' in e for e in errs))
        self.assertEqual(run([item(type='missing_requirement', sources=[])])[0], [])

    def test_invented_story_quote_is_error(self):
        srcs = item()['sources']; srcs[0] = dict(srcs[0], quote='Ссылка действует 48 часов.')
        errs, _ = run([item(sources=srcs)])
        self.assertTrue(any('не найдена дословно' in e for e in errs))

    def test_closed_status_requires_decision(self):
        errs, _ = run([item(status='resolved')])
        self.assertTrue(any('без decision' in e for e in errs))
        self.assertEqual(run([item(status='accepted_risk', decision='Риск принят PO')])[0], [])

    def test_enums_ids_and_unknown_links(self):
        errs, warns = run([item(type='bug', severity='huge', status='odd', owner_roles=['CEO']),
                           item(affected_requirements=['AC-99'], affected_test_cases=['TC-9'])])
        for frag in ('type=', 'severity=', 'status=', 'owner_roles=', 'дублирующийся id'):
            self.assertTrue(any(frag in e for e in errs), frag)
        self.assertTrue(any('AC-99' in w for w in warns))
        self.assertTrue(any('TC-9' in w for w in warns))

    def test_v1_record_is_warning_only(self):
        errs, warns = run([{'id': 'C1', 'kind': 'conflict', 'summary': 'x', 'severity': 'major', 'sources': []}])
        self.assertEqual(errs, [])
        self.assertTrue(any('схемы v1' in w for w in warns))

    def test_bad_shape(self):
        errs, _ = lint_cases.lint_discrepancies({'items': 'x'}, AC, REQ, set())
        self.assertEqual(len(errs), 1)


    def test_quality_of_old_open_records_is_a_warning(self):
        errs, warns = run([item(title='', question='Как получить тестовые данные для проверки ссылки сброса пароля?')])
        self.assertEqual(errs, [])
        self.assertTrue(any('title is required' in w for w in warns))
        self.assertTrue(any('not a requirements question' in w for w in warns))

    def test_closed_records_are_not_nagged(self):
        errs, warns = run([item(title='', status='resolved', decision='24 часа')])
        self.assertEqual((errs, warns), ([], []))


if __name__ == '__main__':
    unittest.main()
