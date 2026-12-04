#!/usr/bin/env python3
"""Реестр связанных источников User Story (без LLM): найти ссылки, учесть статус чтения, закрыть генерацию gate'ом.

  python3 scripts/source_links.py scan requirements/<TASK>/            # уровень 0: ссылки из самой User Story
  python3 scripts/source_links.py set S01 --status READ --local requirements/<TASK>/sources/S01_wiki.md
  python3 scripts/source_links.py children S01                          # уровень 1: ссылки из прочитанного документа
  python3 scripts/source_links.py set S04 --relevance irrelevant --note "релизная история, требований нет"
  python3 scripts/source_links.py set S02 --status SOURCE_UNAVAILABLE --note "401: требуется вход в Azure"
  python3 scripts/source_links.py set S02 --blocks AC-3,AC-5 --note "решение QA в чате 2026-10-22"
  python3 scripts/source_links.py add "https://…" --found-in screenshot_ac.png [--parent S01]
  python3 scripts/source_links.py check [--md requirements/<TASK>/source_report.md]   # exit 2 = BLOCKED

Реестр: `<task>/source_registry.json` (для одиночного файла — `<stem>.source_registry.json` рядом с ним).
Глубина обхода: max_depth из qa_config.json (1 = ссылки User Story + один уровень вложенности).
Скрипт не открывает документы: их читает оркестратор доступными инструментами и сохраняет копию в `<task>/sources/`.
Статус READ без локальной копии не принимается — документ без доказательства чтения не считается изученным.
"""
import argparse
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit
from _common import ROOT, CONFIG, load, save, rel

CFG = CONFIG['source_links']
MAX_DEPTH = CFG['max_depth']
STATUSES = ('PENDING', 'READ', 'SOURCE_UNAVAILABLE', 'SKIPPED_IRRELEVANT', 'SKIPPED_DEPTH_LIMIT')
TEXT_EXT = {'.md', '.txt', '.json', '.html', '.htm', '.csv', '.xml', '.yaml', '.yml'}
MANUAL_EXT = {'.pdf', '.png', '.jpg', '.jpeg', '.webp', '.gif', '.docx', '.xlsx', '.pptx'}
# Производные файлы задачи: их ссылки уже учтены из первоисточников или относятся к более глубокому уровню.
SKIP_NAMES = re.compile(r'(source_registry|source_report|requirements_analysis|consolidated)', re.I)

URL_RE = re.compile(r'https?://[^\s<>"\'`\)\]]+')
WI_RE = re.compile(r'(?:(?<![\w/.#])#(\d{4,6})(?!\d|\.\d)'
                   r'|\b(?:work\s?item|WI|Bug|User\s?Story|US|Task|Issue|Feature|Epic|PBI)[\s\-]*#?(\d{4,6})(?!\d|\.\d))',
                   re.I)
HEADING_RE = re.compile(r'^\s{0,3}#{1,6}\s+(.*)')
LABEL_RE = re.compile(r'^\s*[-*]?\s*\**(Requirements?\s*Links?|Description|Acceptance\s*Criteria|Wiki|Documentation'
                      r'|Related(?:\s*work\s*items)?|Links?|Specification|Описание|Критерии\s*приёмки|Документация'
                      r'|Связанные)\**\s*[:：]', re.I)
FIELDS = (('requirements_link', ('requirement', 'спецификац', 'specification')),
          ('acceptance_criteria', ('acceptance', 'критери')),
          ('description', ('description', 'описание')),
          ('wiki', ('wiki', 'documentation', 'документац')),
          ('related', ('related', 'связан', 'link')))
RELEVANT_FIELDS = {'requirements_link', 'acceptance_criteria', 'description', 'wiki', 'related'}

TYPES = (  # (type, url regex, как читать)
    ('azure_work_item', r'dev\.azure\.com/.+/_workitems/edit/\d+|visualstudio\.com/.+/_workitems/edit/\d+',
     'azure-devops MCP: wit_work_item (поля, комментарии, связи); картинки — scripts/ado_images.py wi <ID>'),
    ('azure_wiki', r'dev\.azure\.com/.+/_wiki/|visualstudio\.com/.+/_wiki/',
     'azure-devops MCP: wiki (страница по URL/пути) или search_wiki; картинки — scripts/ado_images.py wiki <page.md>'),
    ('azure_repo_file', r'dev\.azure\.com/.+/_git/', 'azure-devops MCP: repo_file'),
    ('confluence_page', r'atlassian\.net/wiki|/confluence/', 'WebFetch/браузер; без доступа — запросить экспорт'),
    ('jira_issue', r'atlassian\.net/browse/|/jira/', 'WebFetch/браузер; без доступа — запросить экспорт'),
    ('figma_design', r'figma\.com/', 'Figma MCP (нужна авторизация через /mcp); иначе — скриншоты/экспорт'),
    ('google_doc', r'docs\.google\.com/document', 'WebFetch (если файл публичный); иначе — экспорт PDF/DOCX'),
    ('google_sheet', r'docs\.google\.com/spreadsheets', 'WebFetch (если публичный); иначе — экспорт CSV/XLSX'),
    ('google_slides', r'docs\.google\.com/presentation', 'запросить экспорт PDF'),
    ('google_drive_file', r'drive\.google\.com/', 'запросить файл'),
    ('sharepoint_file', r'sharepoint\.com/|onedrive\.live\.com/|1drv\.ms/', 'запросить файл'),
    ('api_spec', r'swagger|openapi|redoc|postman\.com', 'WebFetch/браузер; иначе — экспорт спецификации'),
    ('pdf', r'\.pdf(?:$|[?#])', 'скачать только с разрешения пользователя → Read; иначе — запросить файл'),
    ('image', r'\.(?:png|jpe?g|gif|webp|svg)(?:$|[?#])', 'Read после сохранения; иначе — запросить файл'),
    ('web_page', r'.', 'WebFetch / встроенный браузер'),
)


def classify(ref):
    if ref.startswith('azure_work_item:'):
        return TYPES[0][0], TYPES[0][2]
    for t, rx, how in TYPES:
        if re.search(rx, ref, re.I):
            return t, how
    return 'web_page', TYPES[-1][2]


def normalize(url):
    url = url.rstrip('.,;:!?*_')
    m = re.search(r'/_workitems/edit/(\d+)', url)
    if m:
        return f'azure_work_item:{m.group(1)}'
    p = urlsplit(url)
    return urlunsplit((p.scheme.lower(), p.netloc.lower(), p.path.rstrip('/'), p.query, ''))


def field_of(label):
    low = (label or '').lower()
    for name, keys in FIELDS:
        if any(k in low for k in keys):
            return name
    return 'other'


def extract(path, self_ids=()):
    """[(ref, line_no, section, field)] из текстового файла."""
    out, section, field = [], '', 'other'
    for n, line in enumerate(Path(path).read_text(encoding='utf-8', errors='replace').splitlines(), 1):
        h = HEADING_RE.match(line)
        if h:
            section, field = h.group(1).strip()[:80], field_of(h.group(1))
        lab = LABEL_RE.match(line)
        line_field = field_of(lab.group(1)) if lab else field
        if lab and not h:
            section = lab.group(1).strip('* ')
        for u in URL_RE.findall(line):
            out.append((normalize(u), n, section, line_field))
        ids = [m.group(1) or m.group(2) for m in WI_RE.finditer(line)]
        row = re.match(r'^\s*\|\s*((?:#?\d{4,6}\s*,?\s*)+)\|', line)  # таблица связанных work items: «| 32600, 32601 |»
        if row and line_field == 'related':
            ids += re.findall(r'\d{4,6}', row.group(1))
        for wid in dict.fromkeys(ids):
            if wid not in self_ids:
                out.append((f'azure_work_item:{wid}', n, section, line_field))
    return out


def registry_path(target):
    p = Path(target)
    if not p.is_absolute():
        p = (Path.cwd() / p).resolve()
    if p.is_dir():
        return p / CFG['registry_name']
    if p.name == CFG['registry_name'] or p.name.endswith('.' + CFG['registry_name']):
        return p
    return p.with_name(f'{p.stem}.{CFG["registry_name"]}')


def find_registry(requirement):
    """Реестр для файла требования: в папке задачи или рядом с одиночным файлом."""
    p = Path(requirement).resolve()
    for cand in (p.parent / CFG['registry_name'], p.with_name(f'{p.stem}.{CFG["registry_name"]}')):
        if cand.exists():
            return cand
    return None


def story_ids(name):
    return set(re.findall(r'(\d{4,6})', name))


def new_entry(reg, ref, depth, parent):
    t, how = classify(ref)
    if depth > reg['max_depth']:
        status, relevance = 'SKIPPED_DEPTH_LIMIT', 'unknown'
    else:
        status, relevance = 'PENDING', 'unknown'
    e = {'id': f'S{len(reg["sources"]) + 1:02d}', 'ref': ref, 'type': t, 'how_to_read': how, 'depth': depth,
         'parent': parent, 'found_in': [], 'relevance': relevance, 'status': status,
         'local_copy': None, 'note': '', 'blocks': None}
    reg['sources'].append(e)
    return e


def merge(reg, found, depth, parent):
    by_ref = {s['ref']: s for s in reg['sources']}
    added = 0
    for ref, line, section, field, src in found:
        e = by_ref.get(ref)
        if e is None:
            e = by_ref[ref] = new_entry(reg, ref, depth, parent)
            added += 1
            if depth == 0 and field in RELEVANT_FIELDS:
                e['relevance'] = 'relevant'
        loc = {'file': src, 'line': line, 'section': section, 'field': field}
        if loc not in e['found_in']:
            e['found_in'].append(loc)
    return added


def get(reg, sid):
    for s in reg['sources']:
        if s['id'] == sid:
            return s
    raise SystemExit(f'Нет источника {sid}')


def gate(reg):
    """→ (verdict, problems, partial): OK | PARTIAL | BLOCKED."""
    problems, partial = [], []
    for s in reg['sources']:
        sid, st, relv = s['id'], s['status'], s['relevance']
        if st == 'SKIPPED_DEPTH_LIMIT' or st == 'SKIPPED_IRRELEVANT':
            continue
        if st == 'PENDING':
            problems.append(f'{sid}: не изучен ({s["ref"]}) — прочитать или пометить нерелевантным с причиной')
        elif st == 'READ':
            lc = s.get('local_copy')
            if not lc or not (ROOT / lc).exists():
                problems.append(f'{sid}: READ без локальной копии ({lc}) — не считается изученным')
            elif relv == 'unknown':
                problems.append(f'{sid}: прочитан, но релевантность не определена')
        elif st == 'SOURCE_UNAVAILABLE':
            b = s.get('blocks')
            if not b:
                problems.append(f'{sid}: SOURCE_UNAVAILABLE ({s["ref"]}) — нужен файл/текст документа '
                                f'или решение QA Engineer, какие AC от него зависят (--blocks)')
            elif b == ['ALL']:
                problems.append(f'{sid}: SOURCE_UNAVAILABLE блокирует всю историю ({s["ref"]})')
            elif b != ['NONE']:
                partial.append(s)
        else:
            problems.append(f'{sid}: неизвестный статус {st}')
    verdict = 'BLOCKED' if problems else ('PARTIAL' if partial else 'OK')
    return verdict, problems, partial


def report(reg, reg_file):
    verdict, problems, partial = gate(reg)
    out = [f'# Связанные источники {reg.get("story", "")}: {verdict}', '',
           f'Реестр: `{rel(reg_file)}`, глубина обхода ≤ {reg["max_depth"]}.', '',
           '| ID | Ур. | Тип | Найдено в | Релевантность | Статус | Копия / причина |', '|---|---|---|---|---|---|---|']
    for s in reg['sources']:
        where = '; '.join(f'{Path(f["file"]).name}:L{f["line"]} ({f["field"]})' for f in s['found_in'][:3])
        tail = s.get('local_copy') or s.get('note') or ''
        if s.get('blocks'):
            tail += f' · blocks: {",".join(s["blocks"])}'
        out.append(f'| {s["id"]} | {s["depth"]} | {s["type"]} | {where} | {s["relevance"]} | {s["status"]} | {tail} |')
    unavailable = [s for s in reg['sources'] if s['status'] == 'SOURCE_UNAVAILABLE']
    if unavailable:
        out += ['', '## Запрос к QA Engineer: документы недоступны', '']
        for s in unavailable:
            if s.get('blocks') == ['NONE']:
                out.append(f'- **{s["id"]}** {s["ref"]} — {s.get("note") or "нет доступа"}. Решение QA Engineer: на AC не влияет.')
                continue
            out.append(f'- **{s["id"]}** {s["ref"]} — {s.get("note") or "нет доступа"}. '
                       f'Пришлите файл (PDF/DOCX/MD) или текст документа в `{reg.get("task_dir", "")}/sources/`. '
                       f'Пока его нет, требования, зависящие от него, не используются для окончательных кейсов.')
    if problems:
        out += ['', '## Блокирует генерацию'] + [f'- {p}' for p in problems]
    if partial:
        out += ['', '## Частичная генерация (решение QA Engineer)',
                'Эти AC вносятся в `ac.json.uncovered` с причиной `SOURCE_UNAVAILABLE:<ID>` и не покрываются кейсами:']
        out += [f'- {s["id"]}: {", ".join(s["blocks"])}' for s in partial]
    return '\n'.join(out) + '\n', verdict


def scan(target, out_file):
    p = Path(target).resolve()
    reg_file = registry_path(out_file or target)
    reg = load(reg_file, default={'story': '', 'task_dir': '', 'max_depth': MAX_DEPTH, 'sources': []})
    reg['story'] = reg.get('story') or (p.name if p.is_dir() else p.stem)
    reg['task_dir'] = rel(p if p.is_dir() else p.parent)
    files = sorted(f for f in p.rglob('*') if f.is_file()) if p.is_dir() else [p]
    found, manual = [], []
    for f in files:
        if 'sources' in f.relative_to(p.parent if p.is_file() else p).parts or SKIP_NAMES.search(f.name):
            continue
        ext = f.suffix.lower()
        if ext in TEXT_EXT:
            found += [(*x, rel(f)) for x in extract(f, story_ids(reg['story']))]
        elif ext in MANUAL_EXT:
            manual.append(rel(f))
    added = merge(reg, found, 0, None)
    save(reg_file, reg)
    print(f'{rel(reg_file)}: +{added} новых, всего {len(reg["sources"])}')
    if manual:
        print('Проверь вручную (ссылки в изображениях/PDF/Office не извлекаются; найденные добавь через `add`):')
        print(''.join(f'  - {m}\n' for m in manual), end='')


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest='cmd', required=True)
    a_scan = sub.add_parser('scan')
    a_scan.add_argument('target')
    a_scan.add_argument('--registry')
    a_ch = sub.add_parser('children')
    a_ch.add_argument('id')
    a_add = sub.add_parser('add')
    a_add.add_argument('ref')
    a_add.add_argument('--found-in', required=True)
    a_add.add_argument('--parent')
    a_add.add_argument('--field', default='other')
    a_set = sub.add_parser('set')
    a_set.add_argument('id')
    a_set.add_argument('--status', choices=STATUSES)
    a_set.add_argument('--relevance', choices=('relevant', 'irrelevant', 'unknown'))
    a_set.add_argument('--local')
    a_set.add_argument('--note')
    a_set.add_argument('--blocks', help='AC-1,AC-2 | ALL | NONE — решение QA Engineer по недоступному документу')
    a_chk = sub.add_parser('check')
    a_chk.add_argument('--md')
    a_ls = sub.add_parser('list')
    for sp in (a_ch, a_add, a_set, a_chk, a_ls):
        sp.add_argument('--registry', required=True, help='папка задачи или файл реестра')
    a = ap.parse_args()

    if a.cmd == 'scan':
        scan(a.target, a.registry)
        sys.exit(0)
    reg_file = registry_path(a.registry)
    reg = load(reg_file)

    if a.cmd == 'children':
        par = get(reg, a.id)
        if par['status'] != 'READ' or not par.get('local_copy'):
            raise SystemExit(f'{a.id}: сначала прочитать документ и сохранить копию (status READ --local …)')
        if par['relevance'] == 'irrelevant':
            raise SystemExit(f'{a.id}: нерелевантный источник — его ссылки не обходим')
        found = [(*x, par['local_copy']) for x in extract(ROOT / par['local_copy'], story_ids(reg['story']))
                 if x[0] != par['ref']]  # заголовок копии ссылается на сам документ
        added = merge(reg, found, par['depth'] + 1, a.id)
        print(f'{a.id}: +{added} ссылок уровня {par["depth"] + 1}'
              + (' (за пределом глубины → SKIPPED_DEPTH_LIMIT)' if par['depth'] + 1 > reg['max_depth'] else ''))
    elif a.cmd == 'add':
        depth = get(reg, a.parent)['depth'] + 1 if a.parent else 0
        added = merge(reg, [(normalize(a.ref) if '://' in a.ref else a.ref, 0, 'manual', a.field, a.found_in)],
                      depth, a.parent)
        print(f'+{added}: {a.ref}')
    elif a.cmd == 'set':
        s = get(reg, a.id)
        if a.local:
            lp = Path(a.local).resolve()
            if not lp.exists():
                raise SystemExit(f'Нет файла {a.local}')
            s['local_copy'] = rel(lp)
        if a.note is not None:
            s['note'] = a.note
        if a.relevance:
            s['relevance'] = a.relevance
            if a.relevance == 'irrelevant':
                if not s['note']:
                    raise SystemExit('Для irrelevant нужна причина: --note')
                s['status'] = 'SKIPPED_IRRELEVANT'
        if a.status:
            if a.status == 'READ' and not s.get('local_copy'):
                raise SystemExit('READ требует --local <копия документа>: без неё документ не считается изученным')
            if a.status == 'SOURCE_UNAVAILABLE' and not s['note']:
                raise SystemExit('SOURCE_UNAVAILABLE требует --note (причина: 401/403/нет доступа/ошибка)')
            if a.status == 'SKIPPED_DEPTH_LIMIT' and s['depth'] <= reg['max_depth']:
                raise SystemExit(f'{a.id}: уровень {s["depth"]} в пределах глубины — прочитать или пометить irrelevant')
            s['status'] = a.status
            if a.status != 'SOURCE_UNAVAILABLE':
                s['blocks'] = None  # документ получен — прежнее решение об исключении AC больше не действует
            if a.status == 'READ' and s['relevance'] == 'unknown':
                s['relevance'] = 'relevant'
        if a.blocks:
            if s['status'] != 'SOURCE_UNAVAILABLE':
                raise SystemExit('--blocks применим только к SOURCE_UNAVAILABLE')
            s['blocks'] = [x.strip() for x in a.blocks.split(',') if x.strip()]
        print(f'{a.id}: {s["status"]} / {s["relevance"]}')
    if a.cmd in ('children', 'add', 'set'):
        save(reg_file, reg)
    elif a.cmd in ('check', 'list'):
        text, verdict = report(reg, reg_file)
        if getattr(a, 'md', None):
            Path(a.md).write_text(text, encoding='utf-8')
        print(text if a.cmd == 'list' else f'{verdict}\n' + '\n'.join(l for l in text.splitlines() if l.startswith('- ')))
        sys.exit(2 if verdict == 'BLOCKED' else 0)
