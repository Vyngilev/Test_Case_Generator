#!/usr/bin/env python3
"""База знаний Wiki (scripts/wiki_kb.py, scripts/kb_extract.py) без knowledge/ и после подготовки — на тестовых данных.

Сеть и Azure DevOps не используются: `az` подменён (фиксирует вызов), «результат sync» — локальный git-репозиторий
с двумя страницами и подготовленное дерево tree.json (то, что sync получает из Azure). Реальный sync не проверяется.

  python3 -m unittest discover -s review/tests -p 'test_wiki_kb.py' -v
"""
import json, os, shutil, subprocess, sys, tempfile, unittest
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[2]


class WikiKbCase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='qakb_'))
        shutil.copytree(PROJECT / 'scripts', self.tmp / 'scripts', ignore=shutil.ignore_patterns('__pycache__'))
        shutil.copy(PROJECT / 'qa_config.json', self.tmp / 'qa_config.json')
        self.bin = self.tmp / 'bin'; self.bin.mkdir()
        az = self.bin / 'az'; az.write_text('#!/bin/sh\necho called > "$(dirname "$0")/az_called"\nexit 1\n'); az.chmod(0o755)

    def tearDown(self): shutil.rmtree(self.tmp, ignore_errors=True)

    def run_kb(self, *args, script='wiki_kb.py'):
        env = dict(os.environ, PATH=f'{self.bin}{os.pathsep}{os.environ.get("PATH", "")}')
        return subprocess.run([sys.executable, f'scripts/{script}', *args], cwd=self.tmp, env=env, capture_output=True, text=True, timeout=60)

    def assertClearFailure(self, r, *needles):
        self.assertNotEqual(r.returncode, 0, r.stdout)
        self.assertNotIn('Traceback', r.stderr, r.stderr)
        for n in needles: self.assertIn(n, r.stderr)

    def git(self, *args): subprocess.run(['git', '-C', str(self.repo), *args], check=True, capture_output=True, text=True)

    def fake_synced_wiki(self):
        """Состояние после успешного sync: частичный клон Wiki + дерево страниц из REST."""
        self.repo = self.tmp / 'knowledge/_raw/wiki_repo'; (self.repo / 'Partnership').mkdir(parents=True)
        (self.repo / 'Partnership/Transfer-Requests.md').write_text('# Transfer Requests\n\nApprove and Reject are available for In Review requests only.\n\nPagination: 10 rows.\n', encoding='utf-8')
        (self.repo / 'Home.md').write_text('# Home\n\nWelcome page of the wiki with enough text.\n', encoding='utf-8')
        self.git('init', '-q'); self.git('-c', 'user.email=t@t', '-c', 'user.name=t', 'add', '.'); self.git('-c', 'user.email=t@t', '-c', 'user.name=t', 'commit', '-qm', 'wiki')
        tree = [{'path': '/', 'depth': 0, 'gitItemPath': None, 'remoteUrl': None},
                {'path': '/Home', 'depth': 1, 'gitItemPath': '/Home.md', 'remoteUrl': 'https://wiki.test/Home'},
                {'path': '/Partnership/Transfer Requests', 'depth': 2, 'gitItemPath': '/Partnership/Transfer-Requests.md', 'remoteUrl': 'https://wiki.test/TR'}]
        (self.tmp / 'knowledge/_raw/tree.json').write_text(json.dumps(tree), encoding='utf-8')


class TestWithoutKnowledge(WikiKbCase):
    def test_every_command_explains_how_to_prepare_instead_of_traceback(self):
        self.assertFalse((self.tmp / 'knowledge').exists())
        for args in (('find', 'Transfer'), ('show', '/Home'), ('pages', 'wiki'), ('index',), ('mark-module', 'wiki')):
            with self.subTest(args=args): self.assertClearFailure(self.run_kb(*args), 'wiki_kb.py init', 'wiki_kb.py sync')
        self.assertClearFailure(self.run_kb('knowledge/modules/partnership.md', 'IB', script='kb_extract.py'), 'wiki_kb.py init', 'find')

    def test_sync_without_module_map_stops_before_any_network_call(self):
        r = self.run_kb('sync'); self.assertClearFailure(r, 'wiki_kb.py init', 'Ничего не скачано')
        self.assertFalse((self.bin / 'az_called').exists(), 'токен Azure не запрашивался'); self.assertFalse((self.tmp / 'knowledge/_raw/wiki_repo').exists())

    def test_sync_after_init_without_az_login_is_explained(self):
        self.assertEqual(self.run_kb('init').returncode, 0)
        self.assertClearFailure(self.run_kb('sync'), 'az login')


class TestInitAndIndex(WikiKbCase):
    def test_init_creates_structure_and_keeps_existing_map(self):
        r = self.run_kb('init'); self.assertEqual(r.returncode, 0, r.stderr)
        for d in ('knowledge', 'knowledge/_raw', 'knowledge/modules'): self.assertTrue((self.tmp / d).is_dir(), d)
        m = json.loads((self.tmp / 'knowledge/module_map.json').read_text(encoding='utf-8')); self.assertIn('wiki', m['modules'])
        custom = {'modules': {'partnership': 'Partnership Area'}, 'rules': [['Partnership', 'partnership']]}
        (self.tmp / 'knowledge/module_map.json').write_text(json.dumps(custom), encoding='utf-8')
        r = self.run_kb('init'); self.assertIn('не изменён', r.stdout)
        self.assertEqual(json.loads((self.tmp / 'knowledge/module_map.json').read_text(encoding='utf-8')), custom)

    def test_after_sync_index_find_show_return_sourced_fragments(self):
        self.assertEqual(self.run_kb('init').returncode, 0)
        self.fake_synced_wiki()
        r = self.run_kb('index'); self.assertEqual(r.returncode, 0, r.stderr)
        manifest = json.loads((self.tmp / 'knowledge/sync-manifest.json').read_text(encoding='utf-8'))
        self.assertEqual(manifest['stats']['content_pages'], 2); self.assertTrue(manifest['wiki_commit'])
        self.assertIsNone(manifest['last_successful_sync'], 'index не выдаёт себя за sync')
        self.assertTrue((self.tmp / 'knowledge/wiki-index.md').exists())
        r = self.run_kb('find', 'approve', 'in review'); self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn('/Partnership/Transfer Requests', r.stdout); self.assertIn('https://wiki.test/TR', r.stdout); self.assertIn('In Review', r.stdout)
        self.assertIn('последний sync не выполнялся', r.stdout, 'актуальность снимка видна в каждом ответе')
        r = self.run_kb('show', '/Partnership/Transfer Requests'); self.assertEqual(r.returncode, 0, r.stderr); self.assertIn('Pagination: 10 rows', r.stdout)
        self.assertIn('Совпадений нет', self.run_kb('find', 'nonexistentterm').stdout)
        r = self.run_kb('knowledge/modules/wiki.md', 'IB', script='kb_extract.py')
        self.assertClearFailure(r, 'Конспектов модулей нет', 'find')

    def test_extract_puts_wiki_updates_first(self):
        """Раздел «Изменения Wiki» в конце конспекта попадает в ответ первым и только подходящими подразделами."""
        doc = self.tmp / 'm.md'
        old = '\n'.join(f'## {i}. Old {i}\n' + 'Entry Fee non-refundable. ' * 40 for i in range(1, 6))
        doc.write_text(old + '\n## 11. Изменения Wiki a → b\n> note\n\n### 11.1 Fee\n- Entry Fee refunded on cancel\n\n'
                       '### 11.2 Other\n- unrelated\n', encoding='utf-8')
        r = self.run_kb(str(doc), 'Entry Fee', '--max-chars', '2500', script='kb_extract.py')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(r.stdout.startswith('## 11. Изменения Wiki'), r.stdout[:200])
        self.assertIn('refunded on cancel', r.stdout)
        self.assertNotIn('11.2 Other', r.stdout)
        self.assertIn('обрезано', r.stdout)


if __name__ == '__main__':
    unittest.main()
