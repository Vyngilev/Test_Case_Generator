#!/usr/bin/env python3
"""Шаг 2 (без LLM): компактные кейсы → Qase-конверт + вход Dashboard + трассировка.

  python3 scripts/build_qase.py

Пишет:
  output/review_pending/qase_candidates.json — формат реального экспорта Qase (suites→cases),
      служебные поля из qa_config.json; без выдуманных Qase id;
  output/draft/cases.json — плоский формат для review/server.py (с case_key и source_ref);
  work/trace.json — case_key → AC, строки источника, open questions (в Qase не попадает).
"""
from _common import CONFIG, PATHS, load, save, rel, with_required_custom_fields, with_platform
from pathlib import Path
import json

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


def envelope(suite_path, cases):
    node = {'title': suite_path[-1], 'description': '', 'preconditions': '', 'suites': [], 'cases': cases}
    for title in reversed(suite_path[:-1]):
        node = {'title': title, 'description': '', 'preconditions': '', 'suites': [node], 'cases': []}
    return {'suites': [node]}


def source_ref(c, ac_items):
    refs = [f'{a}: {ac_items[a]["lines"]}' if a in ac_items and ac_items[a].get('lines') else a for a in c.get('ac', [])]
    return '; '.join(refs)


if __name__ == '__main__':
    compact = load(PATHS['compact'])
    ac_doc = load(PATHS['ac'], default={'items': []})
    ac_items = {a['id']: a for a in ac_doc.get('items', [])}
    cases = compact['cases']
    wi = compact.get('work_item')  # ID User Story / Feature → обязательный тег
    plat = compact.get('platform')  # Platform фичи (all-web-mobile / web / mobile); кейс может указать свою
    qdoc = envelope(compact['suite_path'], [to_qase_case(c, wi, plat) for c in cases])
    from qase_format import format_problems
    problems = format_problems(qdoc)  # структура должна совпадать с экспортом Qase
    if problems:
        raise SystemExit('Формат Qase нарушен:\n - ' + '\n - '.join(problems))
    save(PATHS['qase_candidates'], qdoc)
    flat = []
    for c in cases:
        q = to_qase_case(c, wi, plat)
        q['case_key'] = c['key']
        q['source_ref'] = source_ref(c, ac_items)
        q['open_questions'] = c.get('open_questions', [])  # только для Dashboard, в Qase не попадает
        flat.append(q)
    old = load(PATHS['dashboard_draft'], default={'cases': []})
    # Existing review decisions remain on disk, but are invalidated by content fingerprints in server.py.
    save(PATHS['dashboard_draft'], {'project': compact.get('project', ''), 'suite_path': compact['suite_path'], 'cases': flat})
    save(PATHS['trace'], {c['key']: {'title': c['title'], 'ac': c.get('ac', []), 'source_ref': source_ref(c, ac_items),
                                     'open_questions': c.get('open_questions', [])} for c in cases})
    print(f'OK: {len(cases)} кейсов → {rel(PATHS["qase_candidates"])}, {rel(PATHS["dashboard_draft"])}, {rel(PATHS["trace"])}')
