"""Генерация полного набора порциями (scripts/batch_gen.py, docs/BATCH_GENERATION_SPEC.md §12, P-01…P-13 + аренда CLI).

Каждый тест — временная копия проекта, подставной Claude CLI (review/tests/batch_mock_claude.py), реальный Qase и платные
вызовы не используются. Проверяется механика драйвера, а не качество реальной генерации.
"""
import json, os, shutil, signal, subprocess, sys, tempfile, time, unittest
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[2]
MOCK = PROJECT / 'review/tests/batch_mock_claude.py'
JOB = 'T1'


class Project:
    def __init__(self, n_ac=60, batch_size=15, scenario=None, image_mode='read_tool', ttl=2):
        self.tmp = Path(tempfile.mkdtemp(prefix='qa_batch_'))
        for d in ('scripts', '.claude/agents'):
            shutil.copytree(PROJECT / d, self.tmp / d, ignore=shutil.ignore_patterns('__pycache__'))
        shutil.copy2(PROJECT / 'QA_AGENT_RULES.md', self.tmp / 'QA_AGENT_RULES.md')
        cfg = json.loads((PROJECT / 'qa_config.json').read_text(encoding='utf-8'))
        cfg['limits']['batch_size'] = batch_size
        cfg['review'] = {'pass_size': batch_size}  # проходы ревью меньше набора: P-13 проверяет дубли МЕЖДУ проходами
        cfg['generation'] = {'lease_ttl_s': ttl, 'heartbeat_s': 0.3, 'image_mode': image_mode, 'timeout_s': 120}
        (self.tmp / 'qa_config.json').write_text(json.dumps(cfg, ensure_ascii=False), encoding='utf-8')
        req = self.tmp / 'requirements/TEST-1'
        req.mkdir(parents=True)
        lines = ['# Тестовая фича', ''] + [f'AC-{i:02d}: Система применяет правило номер {i} для запросов фичи.' for i in range(1, n_ac + 1)]
        lines += ['', 'Скриншот таблицы: requirements/TEST-1/img.png']
        (req / 'req.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
        (req / 'img.png').write_bytes(b'\x89PNG fake image')
        (req / 'source_registry.json').write_text(json.dumps({'sources': []}), encoding='utf-8')
        self.work = self.tmp / 'jobs' / JOB / 'work'
        self.out = self.tmp / 'jobs' / JOB / 'output'
        self.work.mkdir(parents=True)
        (self.out / 'draft').mkdir(parents=True)
        numbered = '\n'.join(f'L{i:03d}: {l}' for i, l in enumerate(lines, 1))
        (self.work / 'req_numbered.md').write_text(f'# Source: requirements/TEST-1/req.md\n\n{numbered}\n', encoding='utf-8')
        items = [{'id': f'AC-{i:02d}', 'lines': f'L{i + 2:03d}', 'quote': f'Система применяет правило номер {i} для запросов фичи', 'kind': 'rule'}
                 for i in range(1, n_ac + 1)]
        self.write('work/ac.json', {'source': 'requirements/TEST-1/req.md', 'items': items, 'uncovered': []})
        self.write('work/source_registry.json', {'sources': []})
        self.write('work/discrepancies.json', {'items': [], 'analysis': {'run_at': '2026-12-06T10:00:00'}})
        self.scenario = self.tmp / 'scenario.json'
        self.state = self.tmp / 'mock_state.json'
        self.set_scenario(scenario or {})

    def set_scenario(self, sc):
        self.scenario.write_text(json.dumps(sc), encoding='utf-8')

    def write(self, rel, obj):
        p = self.tmp / 'jobs' / JOB / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(obj, ensure_ascii=False), encoding='utf-8')

    def read(self, rel, default=None):
        p = self.tmp / 'jobs' / JOB / rel
        return json.loads(p.read_text(encoding='utf-8')) if p.exists() else default

    def env(self, **extra):
        e = os.environ.copy()
        e.update(QA_JOB=JOB, QA_CLAUDE_BIN=str(MOCK), QA_MOCK_SCENARIO=str(self.scenario), QA_MOCK_STATE=str(self.state), **extra)
        e.pop('QA_BATCH_TEST_HOOK', None)
        e.update({k: v for k, v in extra.items()})
        return e

    def bg(self, *args, **extra):
        return subprocess.run([sys.executable, 'scripts/batch_gen.py', *args], cwd=self.tmp, env=self.env(**extra), capture_output=True,
                              text=True, timeout=300)

    def popen(self, *args, **extra):
        return subprocess.Popen([sys.executable, 'scripts/batch_gen.py', *args], cwd=self.tmp, env=self.env(**extra),
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

    def script(self, name, *args):
        return subprocess.run([sys.executable, f'scripts/{name}', *args], cwd=self.tmp, env=self.env(), capture_output=True, text=True, timeout=300)

    def plan(self, *extra):
        return self.bg('plan', '--work-item', '12345', '--suite-path', '12345 | Тестовая фича', '--key-prefix', 'TST', *extra)

    def approve(self):
        return self.bg('approve', '--via', 'chat', '--quote', 'План подтверждаю')

    def manifest(self):
        return self.read('work/generation/manifest.json')

    def calls(self, mode=None):
        st = json.loads(self.state.read_text()) if self.state.exists() else {'calls': []}
        return [c for c in st['calls'] if mode is None or c['mode'] == mode]

    def batch_sha(self):
        d = self.work / 'generation/batches'
        return {p.name: p.read_bytes() for p in sorted(d.glob('*.json'))} if d.exists() else {}

    def wait_lease_free(self, timeout=15):
        t = time.time()
        while time.time() - t < timeout:
            r = self.bg('lease', 'recover')
            if r.returncode == 0:
                return r
            time.sleep(0.5)
        raise AssertionError('lease не освободилась: ' + r.stderr)

    def cleanup(self):
        shutil.rmtree(self.tmp, ignore_errors=True)


def ok(test, r):
    test.assertEqual(r.returncode, 0, r.stdout + r.stderr)


class BatchTest(unittest.TestCase):
    def mk(self, **kw):
        p = Project(**kw)
        self.addCleanup(p.cleanup)
        return p

    def full(self, p):
        ok(self, p.plan())
        ok(self, p.approve())
        r = p.bg('run')
        ok(self, r)
        return r


class TestFlow(BatchTest):
    def test_p01_one_plan_one_approval_one_full_set(self):
        p = self.mk(n_ac=60, batch_size=15, scenario={'suites': 4})
        r = self.full(p)
        compact = p.read('work/cases_compact.json')
        keys = [c['key'] for c in compact['cases']]
        self.assertEqual(len(keys), 60)
        self.assertEqual(len(set(keys)), 60)
        self.assertEqual(len(p.read('output/draft/cases.json')['cases']), 60)
        m = p.manifest()
        self.assertEqual(m['state'], 'ready')
        self.assertEqual([b['status'] for b in m['batches']], ['done'] * 4)
        self.assertEqual(len(p.calls('BATCH')), 4)
        self.assertIn('60 кейсов', r.stdout)
        self.assertTrue((p.work / 'review.md').exists())
        self.assertEqual(len(p.read('work/ai_review.json')), 60)
        self.assertTrue((p.out / 'ai_reviews.json').exists())
        plan_md = (p.work / 'test_plan.md').read_text(encoding='utf-8')
        self.assertIn('## Suite Structure Rationale', plan_md)
        lint = p.script('lint_cases.py', '--check', '--json')
        self.assertEqual(json.loads(lint.stdout.strip().splitlines()[-1])['errors'], [])

    def test_p02_batch_size_does_not_change_the_set(self):
        sets = []
        for size in (5, 30):
            p = self.mk(n_ac=30, batch_size=size, scenario={'suites': 3})
            self.full(p)
            sets.append(sorted((c['key'], tuple(c['suite']), tuple(c['ac'])) for c in p.read('work/cases_compact.json')['cases']))
            self.assertEqual(len(p.calls('BATCH')), 6 if size == 5 else 3)
        self.assertEqual(sets[0], sets[1])
        self.assertEqual(len(sets[0]), 30)

    def test_small_feature_single_batch(self):
        p = self.mk(n_ac=4, batch_size=15, scenario={'suites': 1})
        self.full(p)
        self.assertEqual(len(p.calls('BATCH')), 1)
        self.assertEqual([c['suite'] for c in p.read('work/cases_compact.json')['cases']], [[]] * 4)


class TestApproval(BatchTest):
    def test_p03_no_or_stale_approval_blocks_before_model(self):
        p = self.mk(n_ac=6, batch_size=5)
        ok(self, p.plan())
        r = p.bg('run')
        self.assertEqual(r.returncode, 2)
        self.assertIn('не подтверждён', r.stderr)
        ok(self, p.approve())
        req = p.work / 'req_numbered.md'
        orig = req.read_text(encoding='utf-8')
        req.write_text(orig + 'L999: новое требование\n', encoding='utf-8')
        r = p.bg('run')
        self.assertEqual(r.returncode, 2)
        self.assertIn('изменились после подтверждения', r.stderr)
        self.assertEqual(p.manifest()['state'], 'blocked')
        req.write_text(orig, encoding='utf-8')
        (p.tmp / 'requirements/TEST-1/img.png').write_bytes(b'\x89PNG changed')
        self.assertEqual(p.bg('run').returncode, 2)
        (p.tmp / 'requirements/TEST-1/img.png').write_bytes(b'\x89PNG fake image')
        plan = p.read('work/generation/plan.json')
        plan['items'][0]['title'] += ' (правка)'
        p.write('work/generation/plan.json', plan)
        r = p.bg('run')
        self.assertEqual(r.returncode, 2)
        self.assertIn('план изменён после подтверждения', r.stderr)
        self.assertEqual(p.calls('BATCH'), [])


class TestRecovery(BatchTest):
    def test_p04_crash_after_each_batch_resumes_without_regeneration(self):
        for k in (1, 2, 3, 4):
            with self.subTest(k=k):
                p = self.mk(n_ac=20, batch_size=5, scenario={'suites': 2})
                ok(self, p.plan())
                ok(self, p.approve())
                r = p.bg('run', QA_BATCH_TEST_HOOK=f'crash:after_accept:{k}')
                self.assertEqual(r.returncode, 3, r.stderr)
                before = p.batch_sha()
                self.assertEqual(len(before), k)  # промежуточная порция принята без полного покрытия AC (P-08)
                self.assertFalse((p.work / 'cases_compact.json').exists())
                self.assertFalse((p.out / 'draft/cases.json').exists())
                first_keys = {k2 for c in p.calls('BATCH') for k2 in c['keys']}
                self.assertEqual(p.bg('run').returncode, 3)  # аренда «мёртвого» драйвера не снимается сама
                p.wait_lease_free()
                n_before = len(p.calls('BATCH'))
                ok(self, p.bg('run'))
                after = p.batch_sha()
                for name, data in before.items():
                    self.assertEqual(after[name], data)
                again = {k2 for c in p.calls('BATCH')[n_before:] for k2 in c['keys']}
                self.assertFalse(again & first_keys)
                self.assertEqual(len(p.read('work/cases_compact.json')['cases']), 20)

    def test_p05_crash_during_model_call(self):
        p = self.mk(n_ac=10, batch_size=5, scenario={'suites': 1, 'sleep': {'B-0002': 60}})
        ok(self, p.plan())
        ok(self, p.approve())
        proc = p.popen('run')
        lease = None
        for _ in range(100):
            lease = p.read('work/generation/lease.json')
            if lease and lease.get('child_pid') and 'B-0002' in (lease.get('operation') or ''):
                break
            time.sleep(0.2)
        self.assertIn('B-0002', lease['operation'])
        child = lease['child_pid']
        proc.kill()
        proc.communicate()
        time.sleep(3)
        r = p.bg('lease', 'recover')
        self.assertEqual(r.returncode, 2)
        self.assertIn('вызов модели', r.stderr)
        os.kill(child, signal.SIGKILL)
        time.sleep(0.5)
        p.wait_lease_free()
        att = lease['attempt_id']
        self.assertEqual(p.read(f'work/generation/attempts/{att}/result.json')['status'], 'abandoned')
        self.assertEqual(next(b for b in p.manifest()['batches'] if b['id'] == 'B-0002')['status'], 'failed')
        b1 = p.batch_sha()['B-0001.json']
        p.set_scenario({'suites': 1})
        ok(self, p.bg('run'))
        self.assertEqual(p.batch_sha()['B-0001.json'], b1)
        self.assertEqual(len(p.read('work/cases_compact.json')['cases']), 10)

    def test_p06_truncated_twice_splits_batch(self):
        p = self.mk(n_ac=10, batch_size=5, scenario={'suites': 1, 'truncate': {'B-0002': 2}})
        self.full(p)
        rep = p.read('work/generation/assembly_report.json')
        self.assertEqual(rep['split_batches'], ['B-0002'])
        self.assertEqual(rep['cases'], 10)
        self.assertFalse((p.work / 'generation/batches/B-0002.json').exists())

    def test_p07_wrong_keys_rejected(self):
        p = self.mk(n_ac=6, batch_size=3, scenario={'suites': 1, 'wrong_key': {'B-0001': 1}})
        self.full(p)
        atts = sorted((p.work / 'generation/attempts').iterdir())
        rejected = [json.loads((a / 'result.json').read_text()) for a in atts if json.loads((a / 'result.json').read_text())['status'] == 'rejected']
        self.assertTrue(any('ключ не из этой порции' in e for r in rejected for e in r['errors']))
        self.assertNotIn('ZZZ-999', {c['key'] for c in p.read('work/cases_compact.json')['cases']})

    def test_p09_blocked_source_and_full_lint_error_stop_assembly(self):
        p = self.mk(n_ac=6, batch_size=3, image_mode='none', scenario={'suites': 1, 'visual': {'AC-02': 'requirements/TEST-1/img.png'}})
        ok(self, p.plan())
        ok(self, p.approve())
        r = p.bg('run')
        self.assertEqual(r.returncode, 2)
        self.assertIn('SOURCE_NOT_PASSED', r.stderr)
        self.assertEqual(p.manifest()['state'], 'blocked')
        self.assertFalse((p.work / 'cases_compact.json').exists())
        q = self.mk(n_ac=6, batch_size=3, scenario={'suites': 1})
        ok(self, q.plan())
        ok(self, q.approve())
        src = q.tmp / 'requirements/TEST-1/req.md'
        src.write_text(src.read_text(encoding='utf-8').replace('правило номер 3 ', 'правило 3 '), encoding='utf-8')
        r = q.bg('run')
        self.assertEqual(r.returncode, 2)
        self.assertIn('полный lint', r.stderr)
        self.assertFalse((q.work / 'cases_compact.json').exists())
        self.assertFalse((q.out / 'draft/cases.json').exists())

    def test_images_passed_with_read_tool_only(self):
        p = self.mk(n_ac=4, batch_size=4, scenario={'suites': 1, 'visual': {'AC-02': 'requirements/TEST-1/img.png'}})
        self.full(p)
        call = p.calls('BATCH')[0]
        self.assertTrue(call['tools'])
        self.assertEqual(call['files'], ['01_img.png'])
        self.assertEqual(call['images'][0]['source'], 'requirements/TEST-1/img.png')

    def test_p10_crash_before_replace_keeps_previous_state(self):
        p = self.mk(n_ac=6, batch_size=3, scenario={'suites': 1})
        ok(self, p.plan())
        ok(self, p.approve())
        r = p.bg('run', QA_BATCH_TEST_HOOK='crash:assembly_before_replace')
        self.assertEqual(r.returncode, 3)
        self.assertFalse((p.work / 'cases_compact.json').exists())
        self.assertEqual(p.manifest()['assembly']['status'], 'none')
        p.wait_lease_free()
        ok(self, p.bg('run'))
        self.assertEqual(len(p.read('work/cases_compact.json')['cases']), 6)


class TestProtection(BatchTest):
    def test_p11_prepare_does_not_delete_generation(self):
        p = self.mk(n_ac=4, batch_size=4, scenario={'suites': 1})
        ok(self, p.plan())
        r = p.script('prepare.py', 'requirements/TEST-1/req.md')
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertTrue((p.work / 'generation/manifest.json').exists())
        self.assertEqual(p.bg('discard').returncode, 2)
        ok(self, p.bg('discard', '--archive'))
        arch = list((p.tmp / 'jobs' / JOB / 'work_archive').glob('*_discard'))
        self.assertEqual(len(arch), 1)
        self.assertTrue((arch[0] / 'generation/manifest.json').exists())
        ok(self, p.script('prepare.py', 'requirements/TEST-1/req.md'))

    def test_p12_replan_after_qa_edits_blocks_reassembly(self):
        p = self.mk(n_ac=6, batch_size=3, scenario={'suites': 2, 'rename_on_feedback': 'AC-05'})
        self.full(p)
        compact = p.read('work/cases_compact.json')
        compact['cases'][0]['title'] += ' (правка QA)'
        p.write('work/cases_compact.json', compact)
        edited = (p.work / 'cases_compact.json').read_bytes()
        ok(self, p.plan('--feedback', 'уточнить AC-05'))
        ok(self, p.approve())
        r = p.bg('run')
        self.assertEqual(r.returncode, 2)
        self.assertIn('Пересборка заблокирована', r.stderr)
        self.assertIn(compact['cases'][0]['key'], r.stderr)
        self.assertEqual((p.work / 'cases_compact.json').read_bytes(), edited)

    def test_replan_without_edits_regenerates_only_changed_item(self):
        p = self.mk(n_ac=6, batch_size=3, scenario={'suites': 2, 'rename_on_feedback': 'AC-05'})
        self.full(p)
        n = len(p.calls('BATCH'))
        lint = json.loads(p.script('lint_cases.py', '--check', '--json').stdout.strip().splitlines()[-1])
        self.assertEqual(lint['errors'], [])
        ok(self, p.plan('--feedback', 'уточнить AC-05'))
        lint = json.loads(p.script('lint_cases.py', '--check', '--json').stdout.strip().splitlines()[-1])
        self.assertTrue(any('прежней версии плана' in e for e in lint['errors']))  # устаревший набор не экспортируется
        ok(self, p.approve())
        ok(self, p.bg('run'))
        new = p.calls('BATCH')[n:]
        self.assertEqual(len(new), 1)
        self.assertEqual(len(new[0]['keys']), 1)
        titles = {c['title'] for c in p.read('work/cases_compact.json')['cases']}
        self.assertIn('Тестовая фича: проверить уточнённое правило AC-05', titles)

    def test_concurrent_run_refused_by_lease(self):
        p = self.mk(n_ac=6, batch_size=3, scenario={'suites': 1, 'sleep': {'B-0001': 4}})
        ok(self, p.plan())
        ok(self, p.approve())
        proc = p.popen('run')
        for _ in range(50):
            if (p.work / 'generation/lease.json').exists():
                break
            time.sleep(0.1)
        r = p.bg('run')
        self.assertEqual(r.returncode, 3)
        self.assertIn('ЗАНЯТО', r.stderr)
        r2 = p.script('prepare.py', '--keep', 'requirements/TEST-1/req.md')
        self.assertNotEqual(r2.returncode, 0)
        _, err = proc.communicate(timeout=120)
        self.assertEqual(proc.returncode, 0, err)

    def test_p23_imported_set_refuses_new_generation(self):
        p = self.mk(n_ac=4, batch_size=4)
        p.write('output/approved/qase_import.json', {'cases': {'TST-001': {'qase_id': 1}}})
        r = p.plan()
        self.assertEqual(r.returncode, 2)
        self.assertIn('BA Update', r.stderr)

    def test_plan_duplicate_item_repaired_once(self):
        p = self.mk(n_ac=4, batch_size=4, scenario={'suites': 1, 'plan_dup_once': True})
        ok(self, p.plan())
        self.assertEqual(len(p.read('work/generation/plan.json')['items']), 4)


    def test_plan_consolidation_merges_variants_and_keeps_ac(self):
        p = self.mk(n_ac=6, batch_size=6, scenario={'suites': 2, 'consolidate': 'same_suite'})
        ok(self, p.plan())
        plan = p.read('work/generation/plan.json')
        self.assertEqual(len(plan['items']), 5)
        self.assertEqual(plan['items'][0]['ac'], ['AC-01', 'AC-02'])
        self.assertEqual({a for it in plan['items'] for a in it['ac']}, {f'AC-{i:02d}' for i in range(1, 7)})
        self.assertIn('Проверка плана:', plan['merges'])
        self.assertEqual(len(p.calls('PLAN_CONSOLIDATE')), 1)
        self.assertIn('## Возможная избыточность', (p.work / 'test_plan.md').read_text(encoding='utf-8'))

    def test_plan_consolidation_rejects_cross_suite_merge(self):
        p = self.mk(n_ac=4, batch_size=4, scenario={'suites': 2, 'consolidate': 'cross_suite'})
        ok(self, p.plan())
        plan = p.read('work/generation/plan.json')
        self.assertEqual(len(plan['items']), 4)
        self.assertIn('не выполнена', plan['merges'])
        self.assertEqual(len(p.calls('PLAN_CONSOLIDATE')), 2)


class TestReview(BatchTest):
    def test_p13_cross_suite_duplicate_found_confirmed_fixed_single_review(self):
        p = self.mk(n_ac=8, batch_size=4, scenario={'suites': 2, 'dup_pair': ['TST-001', 'TST-005']})
        self.full(p)
        md = (p.work / 'review.md').read_text(encoding='utf-8')
        self.assertIn('подтверждено полным сравнением: 1', md)
        self.assertIn('Раунд исправлений: изменено 1 (TST-005)', md)
        self.assertEqual(len(p.calls('DUPLICATE_CHECK')), 1)
        self.assertEqual(p.calls('BATCH_FIX')[0]['keys'], ['TST-005'])
        ai = p.read('work/ai_review.json')
        self.assertEqual(set(ai), {f'TST-{i:03d}' for i in range(1, 9)})
        self.assertEqual(ai['TST-005']['status'], 'PASS')
        self.assertEqual(len(p.read('work/cases_compact.json')['cases'][4]['steps']), 4)
        self.assertEqual(p.manifest()['review']['fix_round'], 1)


if __name__ == '__main__':
    unittest.main()
