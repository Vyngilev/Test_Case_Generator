"""Сьюты внутри папки фичи: порядок дерева (order_by_suite), Qase-конверт (build_qase.envelope), Suite lint (suite_problems)."""
import sys, unittest
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT / 'scripts'))
from _common import order_by_suite, suite_problems, iter_qase_cases  # noqa: E402
from build_qase import envelope  # noqa: E402

PLAN = '## Suite Structure Rationale\nФича затрагивает Manager и Member Area.'


def c(key, suite=None, **kw):
    d = {'key': key}
    if suite is not None:
        d['suite'] = suite
    d.update(kw)
    return d


def keys(items): return [x['key'] for x in items]


class TestOrder(unittest.TestCase):
    def test_areas_in_testing_order_blocks_in_plan_order(self):
        cs = [c('E2E', ['End-to-End']), c('MEM1', ['Member Area', 'Login']), c('ROOT', []), c('MGR', ['Manager Area', 'Settings']),
              c('MOB', ['Mobile']), c('MEM2', ['Member Area', 'Deposit']), c('MEM3', ['Member Area', 'Login'])]
        self.assertEqual(keys(order_by_suite(cs)), ['ROOT', 'MGR', 'MEM1', 'MEM3', 'MEM2', 'MOB', 'E2E'])

    def test_single_area_feature_blocks_before_e2e(self):
        cs = [c('A', ['End-to-End']), c('B', ['Setup']), c('C', ['Login'])]
        self.assertEqual(keys(order_by_suite(cs)), ['B', 'C', 'A'])

    def test_flat_feature_unchanged(self):
        cs = [c('1'), c('2'), c('3')]
        self.assertEqual(keys(order_by_suite(cs)), ['1', '2', '3'])

    def test_envelope_traversal_equals_list_order(self):
        cs = order_by_suite([c('MEM', ['Member Area', 'Login']), c('ROOT', []), c('MGR', ['Manager Area'])])
        doc = envelope(['45957 | Feature'], [{'title': x['key']} for x in cs], [x.get('suite', []) for x in cs])
        walked = [(p, x['title']) for p, x in iter_qase_cases(doc)]
        self.assertEqual(walked, [(['45957 | Feature'], 'ROOT'), (['45957 | Feature', 'Manager Area'], 'MGR'),
                                  (['45957 | Feature', 'Member Area', 'Login'], 'MEM')])
        self.assertEqual([s['title'] for s in doc['suites'][0]['suites']], ['Manager Area', 'Member Area'])
        legacy = envelope(['A', 'B'], [{'title': 'x'}])  # без suites — как раньше: все кейсы в последней папке пути
        self.assertEqual(list(iter_qase_cases(legacy)), [(['A', 'B'], {'title': 'x'})])


class TestSuiteLint(unittest.TestCase):
    def big(self, extra):
        return [c(f'K{i}', ['Manager Area', 'Settings']) for i in range(5)] + [c(f'M{i}', ['Member Area', 'Login']) for i in range(5)] + extra

    def test_clean_structure(self):
        self.assertEqual(suite_problems(self.big([]), 'all-web-mobile', PLAN), ([], []))
        self.assertEqual(suite_problems([c('1'), c('2')], 'web', PLAN), ([], []))  # маленькая фича без разбиения

    def test_errors(self):
        errs, _ = suite_problems(self.big([
            c('D', ['Member Area', 'Login', 'A', 'B']), c('E', ['Member Area', '']), c('R', ['Member Area', 'Вход']),
            c('N', ['Member Area', 'Negative']), c('S', 'Member Area'), c('W', ['45957 | Feature']), c('U', ['Member area', 'Login'])]),
            'web', PLAN)
        text = '\n'.join(errs)
        for k, what in (('D', 'уровня'), ('E', 'пустой сегмент'), ('R', 'английском'), ('N', 'Positive/Negative'),
                        ('S', 'массивом'), ('W', 'нумерации'), ('U', 'дублирует')):
            self.assertIn(f'{k}: ', text, what); self.assertIn(what, text)
        self.assertIn('Suite Structure Rationale', '\n'.join(suite_problems(self.big([]), 'web', 'план без раздела')[0]))

    def test_warnings(self):
        _, w = suite_problems([c('1', ['Member Area', 'Login']), c('2', ['Member Area', 'Login'])], 'web', PLAN)
        self.assertFalse(any('≤ 8' in x or 'разбита на сьюты' in x for x in w))  # порога по числу кейсов нет (flat_max_cases удалён)
        self.assertTrue(any('Лишний уровень Area' in x for x in w))
        _, w = suite_problems(self.big([c('ONE', ['Support Area'])]), 'web', PLAN)
        self.assertTrue(any('Support Area' in x and 'один кейс' in x for x in w))
        _, w = suite_problems([c('M', ['Member Area', 'X'])] * 5 + [c('G', ['Manager Area', 'Y'])] * 5, 'web', PLAN)
        self.assertTrue(any('Порядок сьютов' in x for x in w))
        _, w = suite_problems(self.big([c('MOB', ['Mobile'], platform='web'), c('MOB2', ['Mobile'], platform='mobile'),
                                        c('MP', ['Member Area', 'Login'], platform='mobile')]), 'all-web-mobile', PLAN)
        self.assertTrue(any(x.startswith('MOB:') for x in w)); self.assertTrue(any(x.startswith('MP:') for x in w))
        self.assertFalse(any(x.startswith('MOB2:') for x in w))


if __name__ == '__main__':
    unittest.main()
