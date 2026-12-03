"""lint_cases: пропущенный AC и AC недоступного источника ловятся без отчёта о покрытии."""
import sys, unittest
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT / 'scripts'))
import lint_cases  # noqa: E402

REQ = 'AC-1: Кнопка сохраняет форму. AC-2: Ошибка при пустом поле.'
AC = {'items': [{'id': 'AC-1', 'quote': 'Кнопка сохраняет форму.'}, {'id': 'AC-2', 'quote': 'Ошибка при пустом поле.'}], 'uncovered': []}
CASE = {'key': 'K-1', 'ac': ['AC-1'], 'title': 'Форма: сохранить данные', 'description': 'Открыть форму. Сохранить. Ожидаемый результат: данные сохранены.',
        'priority': 'medium', 'level': 'critical_path', 'layer': 'functional', 'tags': ['Форма'], 'steps': [['Открыть', '', ''], ['Сохранить', '', 'Сохранено']]}


class TestLintAc(unittest.TestCase):
    def test_missed_ac_is_error(self):
        errs, _, _ = lint_cases.lint({'work_item': '1', 'suite_path': ['1 | F'], 'cases': [CASE]}, AC, REQ)
        self.assertTrue(any(e.startswith('AC-2: не покрыт') for e in errs), errs)
        ok = dict(AC, uncovered=[{'id': 'AC-2', 'reason': 'Вне scope'}])
        errs, _, _ = lint_cases.lint({'work_item': '1', 'suite_path': ['1 | F'], 'cases': [CASE]}, ok, REQ)
        self.assertFalse(any('не покрыт' in e for e in errs), errs)

    def test_unavailable_source_ac_must_not_be_covered(self):
        reg = {'sources': [{'id': 'S1', 'status': 'SOURCE_UNAVAILABLE', 'relevance': 'relevant', 'ref': 'https://wiki/doc', 'blocks': ['AC-1']}]}
        ac = dict(AC, uncovered=[{'id': 'AC-1', 'reason': 'SOURCE_UNAVAILABLE:S1 — doc'}])
        errs = lint_cases.lint_sources(reg, ac, {'AC-1': ['K-1'], 'AC-2': []})
        self.assertTrue(any('зависит от недоступного источника' in e for e in errs), errs)

    def test_report_has_no_coverage_table(self):
        self.assertNotIn('Покрытие', lint_cases.report(['e'], ['w'], 1))


if __name__ == '__main__':
    unittest.main()
