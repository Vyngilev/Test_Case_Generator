#!/usr/bin/env python3
"""Одно место для данных QA во всех рабочих копиях репозитория.

Фичи Dashboard (jobs/), legacy output/, база знаний Wiki (knowledge/), архивы work_archive/ и папки задач
requirements/<TASK>/ не хранятся в git. В git worktree (.claude/worktrees/...) они раньше создавались заново,
и кейсы «терялись»: Dashboard из основной папки их не видел, а Dashboard из worktree не видел прежние фичи.

`ensure(root)` в linked worktree заменяет эти папки символическими ссылками на папки основного checkout:
- папки, которых в worktree нет, — просто ссылка;
- реальная папка с данными сначала переносится в основную папку (файл, которого там нет, переносится;
  одинаковый — удаляется; отличающийся — в основной папке остаётся её версия, а версия worktree
  сохраняется в _backups/worktree-merge-<время>/), затем заменяется ссылкой;
- папки задач requirements/<TASK>/ с файлами в git не трогаются.
В основном checkout (или без git) ничего не делает. QA_SHARED_DATA=0 отключает механизм.

CLI: python3 scripts/shared_data.py [--check]
"""
import filecmp
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

SHARED_DIRS = ('jobs', 'output', 'knowledge', 'work_archive')
REQUIREMENTS = 'requirements'


def main_checkout(root):
    """Путь основного checkout, если root — linked git worktree; иначе None."""
    root = Path(root)
    if os.environ.get('QA_SHARED_DATA', '').strip() == '0':
        return None
    override = os.environ.get('QA_SHARED_ROOT', '').strip()
    if override:
        p = Path(override).expanduser()
        return p if p.is_dir() and p.resolve() != root.resolve() else None
    git = root / '.git'
    if not git.is_file():
        return None
    try:
        line = git.read_text(encoding='utf-8').strip()
    except OSError:
        return None
    if not line.startswith('gitdir:'):
        return None
    gitdir = Path(line.split(':', 1)[1].strip())
    if not gitdir.is_absolute():
        gitdir = (root / gitdir).resolve()
    # <main>/.git/worktrees/<name> → <main>
    if gitdir.parent.name != 'worktrees':
        return None
    main = gitdir.parent.parent.parent
    if not (main / '.git').is_dir() or main.resolve() == root.resolve():
        return None
    return main


def _tracked(root, rel):
    try:
        r = subprocess.run(['git', '-C', str(root), 'ls-files', '--', rel], capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return True  # не можем проверить — не трогаем
    return r.returncode != 0 or bool(r.stdout.strip())


def _merge_into(src, dst, backup, log):
    """Перенести содержимое src в dst без потери данных. Возвращает True, если src можно удалить."""
    dst.mkdir(parents=True, exist_ok=True)
    for child in list(src.iterdir()):
        target = dst / child.name
        if child.is_symlink():
            if not target.exists():
                os.replace(child, target)
            else:
                child.unlink()
            continue
        if child.is_dir():
            if target.is_dir():
                _merge_into(child, target, backup / child.name, log)
                child.rmdir()
            elif not target.exists():
                shutil.move(str(child), str(target))
            else:
                backup.mkdir(parents=True, exist_ok=True)
                shutil.move(str(child), str(backup / child.name))
                log.append(f'конфликт: {target} — версия worktree сохранена в {backup / child.name}')
            continue
        if not target.exists():
            shutil.move(str(child), str(target))
        elif target.is_file() and filecmp.cmp(child, target, shallow=False):
            child.unlink()
        else:
            backup.mkdir(parents=True, exist_ok=True)
            shutil.move(str(child), str(backup / child.name))
            log.append(f'конфликт: {target} — версия worktree сохранена в {backup / child.name}')
    return True


def _link(local, target, main, stamp, log):
    if local.is_symlink():
        if local.resolve() != target.resolve():
            log.append(f'ВНИМАНИЕ: {local} ссылается на {os.readlink(local)}, а не на {target} — не изменено')
        return
    target.mkdir(parents=True, exist_ok=True)
    if local.exists():
        if not local.is_dir():
            log.append(f'ВНИМАНИЕ: {local} — файл, а не папка; не изменено')
            return
        rel = local.name if local.parent.name != REQUIREMENTS else f'{REQUIREMENTS}/{local.name}'
        _merge_into(local, target, main / '_backups' / f'worktree-merge-{stamp}' / rel, log)
        local.rmdir()
        log.append(f'перенесено в основную папку: {rel}/')
    local.parent.mkdir(parents=True, exist_ok=True)
    local.symlink_to(target, target_is_directory=True)


def ensure(root, verbose=False):
    """Связать папки данных worktree с основным checkout. Возвращает список сообщений."""
    root = Path(root)
    main = main_checkout(root)
    if not main:
        return []
    log, stamp = [], time.strftime('%Y%m%d_%H%M%S')
    try:
        for name in SHARED_DIRS:
            _link(root / name, main / name, main, stamp, log)
        req, main_req = root / REQUIREMENTS, main / REQUIREMENTS
        names = set()
        for base in (req, main_req):
            if base.is_dir():
                names |= {p.name for p in base.iterdir() if p.is_dir() and not p.name.startswith('.')}
        for name in sorted(names):
            if _tracked(root, f'{REQUIREMENTS}/{name}'):
                continue  # папка задачи под git — остаётся в ветке
            _link(req / name, main_req / name, main, stamp, log)
    except OSError as e:
        log.append(f'ОШИБКА общих данных: {e}')
    if verbose or any(m.startswith(('конфликт', 'ВНИМАНИЕ', 'ОШИБКА', 'перенесено')) for m in log):
        for m in log:
            print(f'[shared-data] {m}', file=sys.stderr)
    return log


def to_rel(path, root):
    """Путь относительно root, в том числе для файлов, открытых через ссылку на основной checkout."""
    p, root = Path(path), Path(root)
    for base in (root, root.resolve()):
        try:
            return str(p.relative_to(base))
        except ValueError:
            pass
    main = main_checkout(root)
    if main:
        for base in (main, main.resolve()):
            try:
                return str(p.relative_to(base))
            except ValueError:
                pass
    return str(path)


if __name__ == '__main__':
    here = Path(__file__).resolve().parents[1]
    m = main_checkout(here)
    if not m:
        print('Основной checkout: данные уже здесь, связывать нечего.')
        sys.exit(0)
    if '--check' in sys.argv:
        bad = [n for n in SHARED_DIRS if not (here / n).is_symlink()]
        print('OK: данные общие с ' + str(m) if not bad else 'Не связаны: ' + ', '.join(bad))
        sys.exit(1 if bad else 0)
    msgs = ensure(here, verbose=True)
    print(f'Данные QA общие с основной папкой: {m}' + ('' if msgs else ' (без изменений)'))
