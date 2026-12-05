#!/usr/bin/env python3
"""Шаг 2 (без LLM): компактные кейсы → Qase-конверт + вход Dashboard.

  python3 scripts/build_qase.py

Пишет:
  output/review_pending/qase_candidates.json — формат реального экспорта Qase (suites→cases),
      служебные поля из qa_config.json; без выдуманных Qase id;
  output/draft/cases.json — плоский формат для review/server.py (с case_key и source_ref);
"""
from _common import CONFIG, PATHS, load, save, rel, with_required_custom_fields, with_platform, case_suite, order_by_suite
from pathlib import Path
import json
import sys

D = CONFIG['qase_defaults']
ORDER = CONFIG['qase_case_field_order']


LEVELS = CONFIG['level_rules']


def system_tags(c, work_item=None):
    """Обязательные теги: уровень (Smoke / Critical Path / Extended), слой (Functional / E2E / API), ID work item."""
    rule = LEVELS.get(c.get('level')) or {}
    layer = c.get('layer') or D['layer']
    wi = c.get('work_item') or work_item  # кейс другой стори той же фичи (например Mobile) может указать свой work_item
    return [t for t in (rule.get('tag'), CONFIG['layer_tags'].get(layer), str(wi or '').strip()) if t]


def case_tags(c, work_item=None):
    """Системные теги первыми, затем теги фичи/области от генератора — без дублей (без учёта регистра)."""
    out, seen = [], set()
    for t in system_tags(c, work_item) + list(c.get('tags') or []):
        if str(t).lower() not in seen:
            seen.add(str(t).lower())
            out.append(t)
    return out


def to_qase_case(c, work_item=None, platform=None):
    rule = LEVELS.get(c.get('level')) or {}
    steps = [{'position': i, 'action': s[0], 'expected_result': s[2], 'data': s[1], 'steps': []}
             for i, s in enumerate(c['steps'], 1)]
    full = dict(D)
    full.update({
        'title': c['title'], 'description': c.get('description') or '', 'preconditions': c.get('preconditions') or '',
        'postconditions': c.get('postconditions') or D['postconditions'],
        'priority': c['priority'], 'type': rule.get('type') or c.get('type'), 'layer': c.get('layer') or D['layer'],
        'steps': steps, 'tags': case_tags(c, work_item),
        # Case Kind: Checklist по умолчанию; Platform: у кейса или у фичи (корень компактного файла)
        'custom_fields': with_platform(with_required_custom_fields(c.get('custom_fields')), c.get('platform') or platform),
    })
    return {k: full[k] for k in ORDER}


def _suite_node(title):
    return {'title': title, 'description': '', 'preconditions': '', 'suites': [], 'cases': []}


def envelope(suite_path, cases, suites=None):
    """Qase-конверт: suite_path — папка фичи (и её родители); suites[i] — путь сьюта i-го кейса внутри неё
    ([] — прямо в папке фичи). Кейсы должны идти в порядке order_by_suite: тогда обход дерева = порядок списка."""
    leaf = _suite_node(suite_path[-1])
    for c, path in zip(cases, suites or [[] for _ in cases]):
        node = leaf
        for seg in path:
            nxt = next((s for s in node['suites'] if s['title'] == seg), None)
            if nxt is None:
                nxt = _suite_node(seg)
                node['suites'].append(nxt)
            node = nxt
        node['cases'].append(c)
    node = leaf
    for title in reversed(suite_path[:-1]):
        node = {**_suite_node(title), 'suites': [node]}
    return {'suites': [node]}


def source_ref(c, ac_items):
    refs = [f'{a}: {ac_items[a]["lines"]}' if a in ac_items and ac_items[a].get('lines') else a for a in c.get('ac', [])]
    return '; '.join(refs)


def main():
    compact = load(PATHS['compact'])
    ac_doc = load(PATHS['ac'], default={'items': []})
    ac_items = {a['id']: a for a in ac_doc.get('items', [])}
    # Stage 4: кейсы, удаление которых подтвердил QA (output/removed_cases.json), не восстанавливаются — даже если генератор вернул их в compact
    removed_path = Path(PATHS['dashboard_draft']).parents[1] / 'removed_cases.json'
    gone = {str(x.get('key')) for x in load(removed_path, default={'cases': []}).get('cases', []) if isinstance(x, dict) and x.get('key')}
    skipped = [c['key'] for c in compact['cases'] if c.get('key') in gone]
    if skipped:
        print('WARN: удалены QA (output/removed_cases.json), не восстанавливаются: ' + ', '.join(skipped))
    cases = order_by_suite([c for c in compact['cases'] if c.get('key') not in gone])  # дерево сьютов: Area в порядке тестирования, затем порядок плана
    wi = compact.get('work_item')  # ID User Story / Feature → обязательный тег
    plat = compact.get('platform')  # Platform фичи (all-web-mobile / web / mobile); кейс может указать свою
    qdoc = envelope(compact['suite_path'], [to_qase_case(c, wi, plat) for c in cases], [case_suite(c) for c in cases])
    from qase_format import format_problems
    problems = format_problems(qdoc)  # структура должна совпадать с экспортом Qase
    if problems:
        raise SystemExit('Формат Qase нарушен:\n - ' + '\n - '.join(problems))
    save(PATHS['qase_candidates'], qdoc)
    # Кейсы Dashboard: содержание — из compact (туда же Dashboard сохраняет правки QA), поля, которых в compact нет
    # (Status, Severity, Case Kind …), — из прежнего draft по case_key (ba_update.to_draft: те же правила, что у BA Update).
    from ba_update import to_draft
    old = {c.get('case_key'): c for c in load(PATHS['dashboard_draft'], default={'cases': []}).get('cases', []) if isinstance(c, dict)}
    flat = [to_draft(c, compact, ac_items, old.get(c['key']), keep_ref=False) for c in cases]
    # Existing review decisions remain on disk, but are invalidated by content fingerprints in server.py.
    save(PATHS['dashboard_draft'], {'project': compact.get('project', ''), 'suite_path': compact['suite_path'], 'cases': flat})
    print(f'OK: {len(cases)} кейсов → {rel(PATHS["qase_candidates"])}, {rel(PATHS["dashboard_draft"])}')


if __name__ == '__main__':
    import generation  # аренда данных фичи (docs/BATCH_GENERATION_SPEC.md §5): не писать одновременно с драйвером генерации / Dashboard
    try:
        lease = generation.cli_lease('build_qase.py')
    except generation.LeaseBusy as e:
        print(f'ЗАНЯТО: {e}', file=sys.stderr)
        sys.exit(3)
    with lease:
        main()
