#!/usr/bin/env python3
"""Общие данные QA для git worktree (scripts/shared_data.py) — на временном git-репозитории.

  python3 -m unittest discover -s review/tests -p 'test_shared_data.py' -v
"""
import json, os, shutil, subprocess, sys, tempfile, unittest
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT / 'scripts'))
import shared_data as SD  # noqa: E402


def git(cwd, *args):
    subprocess.run(['git', '-C', str(cwd), *args], check=True, capture_output=True, text=True)


class SharedDataCase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='qashared_')).resolve()
        self.main = self.tmp / 'main'
        (self.main / 'requirements' / 'TRACKED-1').mkdir(parents=True)
        (self.main / 'requirements' / 'TRACKED-1' / 'a.md').write_text('tracked')
        (self.main / 'requirements' / '.gitkeep').write_text('')
        (self.main / '.gitignore').write_text((PROJECT / '.gitignore').read_text(encoding='utf-8'))
        git(self.main, 'init', '-q')
        git(self.main, '-c', 'user.email=t@t', '-c', 'user.name=t', 'add', '-f', '.')
        git(self.main, '-c', 'user.email=t@t', '-c', 'user.name=t', 'commit', '-qm', 'init')
        # Данные основной папки: существующая фича и папка задачи (не в git)
        (self.main / 'jobs' / 'OLD-1' / 'output' / 'draft').mkdir(parents=True)
        (self.main / 'jobs' / 'OLD-1' / 'output' / 'draft' / 'cases.json').write_text('{"cases":[1]}')
        (self.main / 'requirements' / 'OLD-1').mkdir()
        (self.main / 'requirements' / 'OLD-1' / 'story.md').write_text('old')
        self.wt = self.tmp / 'wt'
        git(self.main, 'worktree', 'add', '-q', str(self.wt))
        self.env = {k: os.environ.pop(k) for k in ('QA_SHARED_DATA', 'QA_SHARED_ROOT') if k in os.environ}

    def tearDown(self):
        os.environ.update(self.env)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_main_checkout_detection(self):
        self.assertEqual(SD.main_checkout(self.wt).resolve(), self.main)
        self.assertIsNone(SD.main_checkout(self.main))
        os.environ['QA_SHARED_DATA'] = '0'
        try:
            self.assertIsNone(SD.main_checkout(self.wt))
        finally:
            del os.environ['QA_SHARED_DATA']

    def test_links_and_migration_without_data_loss(self):
        # Фича, созданная в worktree до связывания, и конфликтующий файл
        (self.wt / 'jobs' / 'NEW-1' / 'work').mkdir(parents=True)
        (self.wt / 'jobs' / 'NEW-1' / 'work' / 'cases_compact.json').write_text('{"new":1}')
        (self.wt / 'jobs' / 'OLD-1' / 'output' / 'draft').mkdir(parents=True)
        (self.wt / 'jobs' / 'OLD-1' / 'output' / 'draft' / 'cases.json').write_text('{"cases":["worktree"]}')
        (self.wt / 'requirements' / 'NEW-1').mkdir(parents=True)
        (self.wt / 'requirements' / 'NEW-1' / 'story.md').write_text('new')
        log = SD.ensure(self.wt)
        for name in SD.SHARED_DIRS:
            self.assertTrue((self.wt / name).is_symlink(), name)
        # Все фичи видны из обеих папок
        self.assertEqual(sorted(p.name for p in (self.wt / 'jobs').iterdir()), ['NEW-1', 'OLD-1'])
        self.assertEqual((self.main / 'jobs' / 'NEW-1' / 'work' / 'cases_compact.json').read_text(), '{"new":1}')
        # Конфликт: версия основной папки остаётся, версия worktree — в _backups
        self.assertEqual((self.main / 'jobs' / 'OLD-1' / 'output' / 'draft' / 'cases.json').read_text(), '{"cases":[1]}')
        backups = list((self.main / '_backups').rglob('cases.json'))
        self.assertEqual([b.read_text() for b in backups], ['{"cases":["worktree"]}'])
        self.assertTrue(any(m.startswith('конфликт') for m in log))
        # Папки задач: не отслеживаемые — ссылки, отслеживаемые git — без изменений
        self.assertTrue((self.wt / 'requirements' / 'NEW-1').is_symlink())
        self.assertTrue((self.wt / 'requirements' / 'OLD-1').is_symlink())
        self.assertEqual((self.main / 'requirements' / 'NEW-1' / 'story.md').read_text(), 'new')
        self.assertFalse((self.wt / 'requirements' / 'TRACKED-1').is_symlink())
        # Ссылки не попадают в git
        st = subprocess.run(['git', '-C', str(self.wt), 'status', '--porcelain'], capture_output=True, text=True).stdout
        self.assertEqual(st.strip(), '', st)
        # Повторный вызов ничего не меняет
        self.assertEqual(SD.ensure(self.wt), [])

    def test_new_job_in_worktree_lands_in_main(self):
        SD.ensure(self.wt)
        (self.wt / 'jobs' / 'NEXT-1' / 'work').mkdir(parents=True)
        (self.wt / 'jobs' / 'NEXT-1' / 'work' / 'ac.json').write_text(json.dumps({'items': []}))
        self.assertTrue((self.main / 'jobs' / 'NEXT-1' / 'work' / 'ac.json').is_file())
        # rel() для пути, открытого через ссылку
        p = (self.wt / 'jobs' / 'NEXT-1' / 'work' / 'ac.json').resolve()
        self.assertEqual(SD.to_rel(p, self.wt), 'jobs/NEXT-1/work/ac.json')

    def test_main_checkout_is_untouched(self):
        self.assertEqual(SD.ensure(self.main), [])
        self.assertFalse((self.main / 'jobs').is_symlink())


if __name__ == '__main__':
    unittest.main()
