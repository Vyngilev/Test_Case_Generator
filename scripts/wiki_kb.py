#!/usr/bin/env python3
"""Локальная база знаний по Azure DevOps Wiki (Valetax.wiki). Только чтение Azure DevOps.

Команды:
  init                      создать knowledge/ (папки и стартовую карту модулей module_map.json, если её нет);
                            ничего не скачивает и существующие файлы не перезаписывает
  sync                      git fetch вики (read-only) + дерево страниц через REST, затем index;
                            печатает изменённые страницы и модули, чьи конспекты устарели.
  index                     пересобрать knowledge/wiki-index.md и knowledge/sync-manifest.json
  find TERM... [--module M] найти страницы, где есть все термины; вернуть фрагменты с источником
  show "/Wiki/Path"         показать текст страницы с заголовком-источником
  pages MODULE              список страниц модуля (wiki path, локальный файл, размер, дата)
  mark-module MODULE        отметить конспект модуля актуальным на текущий коммит вики
  merge-crosscut            собрать business-flows / dependencies / web-mobile-differences / open-questions

Исходные тексты страниц: knowledge/_raw/wiki_repo (частичный клон, только *.md).
Авторизация: существующая сессия `az login` (токен не печатается и не сохраняется).

Подготовка с нуля: `python3 scripts/wiki_kb.py init` → (при необходимости разбить Wiki на модули в knowledge/module_map.json)
→ `python3 scripts/wiki_kb.py sync`. Конспекты модулей knowledge/modules/<module>.md пишутся отдельно; без них
используйте `find` / `show` (сырые страницы Wiki с путём, ссылкой и датой).
"""
import argparse
import datetime as dt
import json
import re
import subprocess
import sys
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'scripts'))
from shared_data import ensure as _ensure_shared, to_rel as _to_rel  # noqa: E402  (одно место данных для worktree)
_ensure_shared(ROOT)
KB = ROOT / 'knowledge'
RAW = KB / '_raw'
REPO = RAW / 'wiki_repo'
TREE = RAW / 'tree.json'
MANIFEST = KB / 'sync-manifest.json'
MODULE_MAP = KB / 'module_map.json'
ORG, PROJECT, WIKI = 'valetax', 'Valetax', 'Valetax.wiki'
REPO_URL = f'https://dev.azure.com/{ORG}/{PROJECT}/_git/{WIKI}'
ADO_RESOURCE = '499b84ac-1321-427f-aa17-267ca6975798'
# Стартовая карта: вся Wiki — один модуль (служебные .idea игнорируются). Разбиение на модули — решение QA, не скрипта.
STARTER_MAP = {'modules': {'wiki': 'Вся Wiki (стартовая карта — разбейте на модули по разделам в knowledge/module_map.json)'},
               'rules': [[r'(^|/)\.idea(/|$)', '_ignored'], ['.*', 'wiki']]}
KB_HELP = ('База знаний Wiki не подготовлена: нет {what}.\n'
           'Подготовка: python3 scripts/wiki_kb.py init && python3 scripts/wiki_kb.py sync '
           '(нужен `az login`; Azure DevOps только читается). Без базы знаний сравнение Story ↔ Wiki не выполняется — '
           'сообщите об этом в отчёте, не пропускайте молча.')


def _require(*paths):
    """Понятная остановка вместо FileNotFoundError, если knowledge/ ещё не подготовлена."""
    missing = [p for p in paths if not p.exists()]
    if missing:
        sys.exit(KB_HELP.format(what=', '.join(str(p.relative_to(ROOT)) for p in missing)))


def _token():
    r = subprocess.run(['az', 'account', 'get-access-token', '--resource', ADO_RESOURCE,
                        '--query', 'accessToken', '-o', 'tsv'], capture_output=True, text=True)
    if r.returncode != 0 or not r.stdout.strip():
        sys.exit('Нет токена Azure DevOps: выполните `az login` (токен в файлы не пишется).')
    return r.stdout.strip()


def _git(*args, token=None, check=True):
    cmd = ['git', '-C', str(REPO)]
    if token:
        cmd += ['-c', f'http.extraHeader=Authorization: Bearer {token}']
    r = subprocess.run(cmd + list(args), capture_output=True, text=True)
    if check and r.returncode != 0:
        sys.exit(f'git {args[0]} failed: {r.stderr.strip()[:300]}')
    return r.stdout


def _fetch_tree(token):
    url = (f'https://dev.azure.com/{ORG}/{PROJECT}/_apis/wiki/wikis/{urllib.parse.quote(WIKI)}'
           '/pages?path=/&recursionLevel=full&api-version=7.1')
    req = urllib.request.Request(url, headers={'Authorization': f'Bearer {token}'})
    with urllib.request.urlopen(req, timeout=120) as resp:
        root = json.load(resp)
    pages = []

    def walk(n, d):
        pages.append({'path': n['path'], 'depth': d, 'gitItemPath': n.get('gitItemPath'),
                      'isParent': n.get('isParentPage', False), 'order': n.get('order'),
                      'remoteUrl': n.get('remoteUrl')})
        for c in n.get('subPages', []):
            walk(c, d + 1)
    walk(root, 0)
    return pages


def _load_map():
    m = json.loads(MODULE_MAP.read_text(encoding='utf-8'))
    return m['modules'], [(re.compile(rx, re.I), mod) for rx, mod in m['rules']]


def _module_of(path, rules):
    for rx, mod in rules:
        if rx.search(path):
            return mod
    return 'delivery-process-qa'


def _last_dates():
    out = _git('log', '--no-renames', '--format=@@%cI', '--name-only')
    last, d = {}, None
    for line in out.splitlines():
        if line.startswith('@@'):
            d = line[2:]
        elif line.strip():
            last.setdefault('/' + line.strip(), d)
    return last


def _web_url(remote_url):
    # remoteUrl из API указывает на GUID проекта; оставляем как есть — ссылка открывается в браузере.
    return remote_url


FRONT_WIKI = re.compile(r'^wiki:\s*\S+\s*@\s*([0-9a-f]{7,40})\b', re.M)


def _summary_baseline(mod, st):
    """Дата коммита Wiki, на котором написан конспект модуля.

    Источник — summary_built_at (ставит mark-module). Если его нет, берём коммит из front matter
    конспекта (`wiki: Valetax.wiki @ <hash> (...)`) и его дату из клона. Без базы модуль раньше
    молча считался актуальным: changed_since_summary был пуст при любых изменениях в Wiki.
    """
    if st.get('summary_built_at'):
        return st['summary_built_at']
    doc = KB / 'modules' / f'{mod}.md'
    if not doc.exists():
        return None
    m = FRONT_WIKI.search(doc.read_text(encoding='utf-8')[:2000])
    if not m:
        return None
    date = _git('log', '-1', '--format=%cI', m.group(1), check=False).strip()
    if not date:
        return None
    st['summary_built_at'] = date
    st['summary_wiki_commit'] = _git('rev-parse', m.group(1), check=False).strip() or m.group(1)
    return date


def build_index():
    _require(MODULE_MAP, TREE, REPO)
    pages = json.loads(TREE.read_text(encoding='utf-8'))
    modules, rules = _load_map()
    last = _last_dates()
    head = _git('rev-parse', 'HEAD').strip()
    old = json.loads(MANIFEST.read_text(encoding='utf-8')) if MANIFEST.exists() else {}
    stats = {'tree_entries': 0, 'content_pages': 0, 'empty_pages': 0, 'no_file': 0, 'ignored': 0}
    by_mod = {}
    for p in pages:
        if p['path'] == '/':
            continue
        stats['tree_entries'] += 1
        mod = _module_of(p['path'], rules)
        p['module'] = mod
        g = p.get('gitItemPath')
        f = REPO / g.lstrip('/') if g else None
        if mod == '_ignored':
            p['status'] = 'IGNORED'
            stats['ignored'] += 1
            continue
        if not f or not f.is_file():
            # Папки .attachments без .md: в дереве есть, текста нет.
            p['status'] = 'NO_FILE'
            stats['no_file'] += 1
            continue
        p['bytes'] = f.stat().st_size
        p['local'] = str(f.relative_to(ROOT))
        p['lastModified'] = last.get(g) or _git('log', '-1', '--no-renames', '--format=%cI', '--', g.lstrip('/')).strip() or None
        if p['bytes'] < 30:
            p['status'] = 'EMPTY'
            stats['empty_pages'] += 1
        else:
            p['status'] = 'READ'
            stats['content_pages'] += 1
        by_mod.setdefault(mod, []).append(p)
    TREE.write_text(json.dumps(pages, ensure_ascii=False, indent=1), encoding='utf-8')

    mod_state = old.get('modules', {})
    for mod in modules:
        st = mod_state.setdefault(mod, {})
        st['title'] = modules[mod]
        st['pages'] = len(by_mod.get(mod, []))
        st['bytes'] = sum(p.get('bytes', 0) for p in by_mod.get(mod, []))
        st['doc'] = f'knowledge/modules/{mod}.md'
        built = _summary_baseline(mod, st)
        st['summary_baseline_unknown'] = built is None and (KB / 'modules' / f'{mod}.md').exists()
        st['changed_since_summary'] = sorted(
            p['path'] for p in by_mod.get(mod, []) if built and (p.get('lastModified') or '') > built)
    manifest = {
        'source': {'organization': ORG, 'project': PROJECT, 'wiki': WIKI, 'repo': REPO_URL,
                   'wikiId': '4858ec75-9734-4380-a514-41a701bb107d'},
        'wiki_commit': head,
        'wiki_commit_date': _git('log', '-1', '--format=%cI').strip(),
        'last_successful_sync': old.get('last_successful_sync'),
        'indexed_at': dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds'),
        'stats': stats,
        'modules': mod_state,
        'last_sync_changes': old.get('last_sync_changes', []),
    }
    MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding='utf-8')
    _write_index_md(pages, modules, manifest)
    return manifest


def _write_index_md(pages, modules, manifest):
    s = manifest['stats']
    L = ['# Каталог Azure DevOps Wiki — Valetax.wiki', '',
         f"Сгенерировано `scripts/wiki_kb.py index` · коммит вики `{manifest['wiki_commit'][:10]}` "
         f"от {manifest['wiki_commit_date']} · индекс {manifest['indexed_at']}", '',
         f"Записей в дереве: {s['tree_entries']} · страниц с текстом: {s['content_pages']} · "
         f"пустых (папки-индексы): {s['empty_pages']} · без .md (`.attachments`): {s['no_file']} · "
         f"служебных `.idea`: {s['ignored']}", '',
         'Статусы: `READ` — текст в локальной копии; `EMPTY` — страница без текста; '
         '`NO_FILE` — узел дерева без Markdown (вложения не загружались); `IGNORED` — служебный.', '',
         '## Модули', '', '| Модуль | Описание | Страниц | Конспект |', '|---|---|---|---|']
    for mod, title in modules.items():
        st = manifest['modules'][mod]
        L.append(f"| `{mod}` | {title} | {st['pages']} | [{mod}.md](modules/{mod}.md) |")
    L += ['', '## Страницы (в порядке дерева)', '',
          '| Путь в Wiki | Модуль | Статус | Изменено | KB |', '|---|---|---|---|---|']
    for p in pages:
        if p['path'] == '/' or p.get('status') == 'IGNORED':
            continue
        indent = '· ' * (p['depth'] - 1)
        name = p['path'].rsplit('/', 1)[-1].replace('|', '\\|')
        link = f"[{indent}{name}]({p['remoteUrl']})" if p.get('remoteUrl') else indent + name
        date = (p.get('lastModified') or '')[:10]
        kb = f"{p.get('bytes', 0) // 1024}" if p.get('bytes') else ''
        L.append(f"| {link} | {p.get('module', '')} | {p.get('status', '')} | {date} | {kb} |")
    (KB / 'wiki-index.md').write_text('\n'.join(L) + '\n', encoding='utf-8')


def cmd_init(_):
    for d in (KB, RAW, KB / 'modules'):
        d.mkdir(parents=True, exist_ok=True)
    if MODULE_MAP.exists():
        print(f'{MODULE_MAP.relative_to(ROOT)} уже есть — не изменён.')
    else:
        MODULE_MAP.write_text(json.dumps(STARTER_MAP, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
        print(f'Создан {MODULE_MAP.relative_to(ROOT)} (один модуль «wiki»). Разбейте Wiki на модули при необходимости.')
    print('Дальше: python3 scripts/wiki_kb.py sync (нужен `az login`, Azure DevOps только читается).')


def cmd_sync(_):
    # Проверка до сети: раньше sync клонировал Wiki и только потом падал на отсутствующей карте модулей.
    if not MODULE_MAP.exists():
        sys.exit(f'Нет {MODULE_MAP.relative_to(ROOT)}: сначала выполните python3 scripts/wiki_kb.py init '
                 '(создаст структуру knowledge/ и стартовую карту модулей). Ничего не скачано.')
    token = _token()
    if not REPO.exists():
        RAW.mkdir(parents=True, exist_ok=True)
        r = subprocess.run(['git', '-c', f'http.extraHeader=Authorization: Bearer {token}', 'clone',
                            '--quiet', '--filter=blob:none', '--no-checkout', REPO_URL, str(REPO)],
                           capture_output=True, text=True)
        if r.returncode:
            sys.exit('clone failed: ' + r.stderr[:300])
        _git('sparse-checkout', 'set', '--no-cone', '*.md', '*.order')
        before = None
    else:
        before = _git('rev-parse', 'HEAD').strip()
        _git('fetch', '--quiet', 'origin', token=token)
    _git('checkout', '--quiet', '-B', 'wikiMaster', 'origin/wikiMaster', token=token)
    after = _git('rev-parse', 'HEAD').strip()
    changed = []
    if before and before != after:
        changed = [l for l in _git('diff', '--no-renames', '--name-status', before, after).splitlines() if l.endswith('.md')]
    TREE.write_text(json.dumps(_fetch_tree(token), ensure_ascii=False, indent=1), encoding='utf-8')
    m = json.loads(MANIFEST.read_text(encoding='utf-8')) if MANIFEST.exists() else {}
    m['last_successful_sync'] = dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds')
    m['last_sync_changes'] = changed
    MANIFEST.write_text(json.dumps(m, ensure_ascii=False, indent=1), encoding='utf-8')
    manifest = build_index()
    print(f"Вики: {before[:10] if before else '—'} → {after[:10]}; изменённых .md: {len(changed)}")
    for c in changed[:50]:
        print('  ', c)
    stale = {k: v['changed_since_summary'] for k, v in manifest['modules'].items() if v.get('changed_since_summary')}
    if stale:
        print('Конспекты устарели (перечитать эти страницы и обновить modules/<m>.md, затем mark-module):')
        for k, v in stale.items():
            print(f'  {k}: {len(v)} стр.')
    unknown = [k for k, v in manifest['modules'].items() if v.get('summary_baseline_unknown')]
    if unknown:
        print('Актуальность конспектов не определена (нет mark-module и коммита в front matter): ' + ', '.join(unknown))
    print('Индекс:', manifest['stats'])


def _pages():
    _require(TREE, MANIFEST)
    return [p for p in json.loads(TREE.read_text(encoding='utf-8')) if p.get('status') == 'READ']


def _stale_note(p):
    m = json.loads(MANIFEST.read_text(encoding='utf-8'))
    return (f"снимок вики {m['wiki_commit'][:10]} ({m['wiki_commit_date'][:10]}), "
            f"последний sync {m.get('last_successful_sync') or 'не выполнялся'}")


def cmd_find(a):
    terms = [t.lower() for t in a.terms]
    out, total = [], 0
    for p in _pages():
        if a.module and p['module'] != a.module:
            continue
        text = (ROOT / p['local']).read_text(encoding='utf-8', errors='replace')
        hay = (p['path'] + '\n' + text).lower()
        if not all(t in hay for t in terms):
            continue
        paras = [b for b in re.split(r'\n\s*\n', text) if any(t in b.lower() for t in terms)]
        snippet = '\n\n'.join(x.strip()[:600] for x in paras[:a.snippets])
        block = (f"### {p['path']}\nmodule: {p['module']} · изменено: {(p.get('lastModified') or '')[:10]} · "
                 f"file: {p['local']}\nurl: {p['remoteUrl']}\n\n{snippet}")
        if total + len(block) > a.max_chars:
            out.append(f'… есть ещё совпадения; уточните запрос или --module.')
            break
        out.append(block)
        total += len(block)
    print(f'Источник: {_stale_note(None)}\n')
    print('\n\n'.join(out) if out else 'Совпадений нет.')


def cmd_show(a):
    _require(TREE, MANIFEST)
    for p in json.loads(TREE.read_text(encoding='utf-8')):
        if p['path'] == a.path:
            if p.get('status') != 'READ':
                sys.exit(f"Страница {a.path}: статус {p.get('status')}, текста нет.")
            text = (ROOT / p['local']).read_text(encoding='utf-8', errors='replace')
            print(f"# {p['path']}\nurl: {p['remoteUrl']}\nизменено: {p.get('lastModified')}\n"
                  f"источник: {_stale_note(p)}\n\n{text[:a.max_chars]}")
            if len(text) > a.max_chars:
                print(f'\n… обрезано ({len(text)} симв.), увеличьте --max-chars.')
            return
    sys.exit('Страница не найдена в индексе: ' + a.path)


def cmd_pages(a):
    _require(TREE)
    for p in json.loads(TREE.read_text(encoding='utf-8')):
        if p.get('module') == a.module and p.get('status') in ('READ', 'EMPTY'):
            print(f"{p['status']}\t{p.get('bytes', 0)}\t{(p.get('lastModified') or '')[:10]}\t{p['path']}\t{p.get('local', '')}")


def cmd_mark(a):
    _require(MANIFEST)
    m = json.loads(MANIFEST.read_text(encoding='utf-8'))
    if a.module not in m['modules']:
        sys.exit('Неизвестный модуль: ' + a.module)
    m['modules'][a.module]['summary_built_at'] = m['wiki_commit_date']
    m['modules'][a.module]['summary_wiki_commit'] = m['wiki_commit']
    m['modules'][a.module]['changed_since_summary'] = []
    MANIFEST.write_text(json.dumps(m, ensure_ascii=False, indent=1), encoding='utf-8')
    print(f"{a.module}: конспект актуален на {m['wiki_commit'][:10]}")


CROSSCUT = {
    'Бизнес-процессы': ('business-flows.md', 'Основные бизнес-процессы'),
    'Зависимости': ('dependencies.md', 'Зависимости между модулями'),
    'Web / Mobile': ('web-mobile-differences.md', 'Различия Web / Mobile (только подтверждённые Wiki)'),
    'Открытые вопросы': ('open-questions.md', 'Противоречия, пробелы и вопросы к аналитикам'),
}


def cmd_merge(_):
    """Собрать knowledge/_work/<module>.crosscut.md в четыре сквозных файла (по модулям)."""
    modules, _rules = _load_map()
    m = json.loads(MANIFEST.read_text(encoding='utf-8'))
    parts = {k: [] for k in CROSSCUT}
    for mod in modules:
        f = KB / '_work' / f'{mod}.crosscut.md'
        if not f.exists():
            continue
        cur = None
        for line in f.read_text(encoding='utf-8').splitlines():
            h = re.match(r'^##\s+(.+?)\s*$', line)
            if h:
                cur = h.group(1) if h.group(1) in CROSSCUT else None
                if cur:
                    parts[cur].append(f'\n## {mod} — {modules[mod]}\n')
                continue
            if cur and line.strip():
                parts[cur].append(line)
    for key, (fname, title) in CROSSCUT.items():
        head = [f'# {title}', '',
                f"Собрано `scripts/wiki_kb.py merge-crosscut` из `knowledge/_work/*.crosscut.md` · вики "
                f"`{m['wiki_commit'][:10]}` ({m['wiki_commit_date'][:10]}). Каждый пункт ссылается на страницу "
                '`[W: /path]`; перед использованием как доказательства сверить с текстом страницы '
                '(`wiki_kb.py show`).', '']
        if key == 'Открытые вопросы':
            head.append('Типы: `CONFLICT` — страницы противоречат друг другу; `GAP` — нет данных; '
                        '`OUTDATED` — вероятно устарело; `AMBIGUOUS` — неоднозначно.\n')
        (KB / fname).write_text('\n'.join(head + parts[key]) + '\n', encoding='utf-8')
        print(fname, sum(1 for l in parts[key] if l.lstrip().startswith('-')), 'пунктов')


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest='cmd', required=True)
    sp.add_parser('init').set_defaults(fn=cmd_init)
    sp.add_parser('sync').set_defaults(fn=cmd_sync)
    sp.add_parser('index').set_defaults(fn=lambda a: print(build_index()['stats']))
    f = sp.add_parser('find')
    f.add_argument('terms', nargs='+')
    f.add_argument('--module')
    f.add_argument('--snippets', type=int, default=3)
    f.add_argument('--max-chars', type=int, default=8000)
    f.set_defaults(fn=cmd_find)
    s = sp.add_parser('show')
    s.add_argument('path')
    s.add_argument('--max-chars', type=int, default=20000)
    s.set_defaults(fn=cmd_show)
    pg = sp.add_parser('pages')
    pg.add_argument('module')
    pg.set_defaults(fn=cmd_pages)
    mk = sp.add_parser('mark-module')
    mk.add_argument('module')
    mk.set_defaults(fn=cmd_mark)
    sp.add_parser('merge-crosscut').set_defaults(fn=cmd_merge)
    a = ap.parse_args()
    a.fn(a)
