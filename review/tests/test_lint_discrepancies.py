"""lint_cases.lint_discrepancies: структура реестра расхождений и дословность цитат User Story."""
import json, sys, unittest
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT / 'scripts'))
import lint_cases  # noqa: E402

REQ = 'AC-11: Пользователь сбрасывает пароль по ссылке из письма. Ссылка действует 24 часа.'
AC = {'items': [{'id': 'AC-11', 'quote': 'Ссылка действует 24 часа.'}], 'uncovered': []}


def item(**kw):
    d = {'id': 'C1', 'kind': 'conflict', 'summary': 'Разный срок ссылки', 'severity': 'major', 'status': 'new',
         'requirements': ['AC-11'], 'cases': ['TC-1'],
         'sources': [{'kind': 'story', 'label': 'US AC-11', 'ref': 'req#AC-11', 'quote': 'Ссылка действует 24 часа.'},
                     {'kind': 'wiki', 'label': 'Reset Password', 'ref': '/Wiki/Reset', 'quote': 'Ссылка действует 1 час'}]}
    d.update(kw)
    return d


def run(items):
    return lint_cases.lint_discrepancies({'items': items}, AC, REQ, {'TC-1'})


class TestLintDiscrepancies(unittest.TestCase):
    def test_valid_registry_and_shipped_example(self):
        self.assertEqual(run([item()]), ([], []))
        self.assertEqual(run([]), ([], []))
        ex = json.loads((PROJECT / 'examples/discrepancies.example.json').read_text(encoding='utf-8'))
        errs, _ = lint_cases.lint_discrepancies(ex, AC, '', set())  # без текста требования цитаты не сверяются
        self.assertEqual(errs, [])

    def test_missing_file_is_warning(self):
        errs, warns = lint_cases.lint_discrepancies(None, AC, REQ, set())
        self.assertEqual(errs, []); self.assertEqual(len(warns), 1)

    def test_conflict_needs_two_quoted_sides(self):
        errs, _ = run([item(sources=[item()['sources'][0]])])
        self.assertTrue(any('≥2 источников' in e for e in errs))

    def test_invented_story_quote_is_error(self):
        srcs = item()['sources']; srcs[0] = dict(srcs[0], quote='Ссылка действует 48 часов.')
        errs, _ = run([item(sources=srcs)])
        self.assertTrue(any('не найдена дословно' in e for e in errs))

    def test_enums_ids_and_unknown_links(self):
        errs, warns = run([item(kind='bug', severity='huge', status='odd'), item(requirements=['AC-99'], cases=['TC-9'])])
        self.assertTrue(any('kind=' in e for e in errs))
        self.assertTrue(any('severity=' in e for e in errs))
        self.assertTrue(any('дублирующийся id' in e for e in errs))
        self.assertTrue(any('status=' in w for w in warns))
        self.assertTrue(any('AC-99' in w for w in warns))
        self.assertTrue(any('TC-9' in w for w in warns))

    def test_bad_shape(self):
        errs, _ = lint_cases.lint_discrepancies({'items': 'x'}, AC, REQ, set())
        self.assertEqual(len(errs), 1)


if __name__ == '__main__':
    unittest.main()
