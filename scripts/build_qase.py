#!/usr/bin/env python3
"""Шаг 2 (без LLM): компактные кейсы → Qase-конверт + вход Dashboard + трассировка.

  python3 scripts/build_qase.py

Пишет:
  output/review_pending/qase_candidates.json — формат реального экспорта Qase (suites→cases),
      служебные поля из qa_config.json; без выдуманных Qase id;
  output/draft/cases.json — плоский формат для review/server.py (с case_key и source_ref);
  work/trace.json — case_key → AC, строки источника, open questions (в Qase не попадает).
"""
from _common import CONFIG, PATHS, load, save, rel
from pathlib import Path
import json

D = CONFIG['qase_defaults']
ORDER = CONFIG['qase_case_field_order']


def to_qase_case(c):
    steps = [{'position': i, 'action': s[0], 'expected_result': s[2], 'data': s[1], 'steps': []}
             for i, s in enumerate(c['steps'], 1)]
    full = dict(D)
    full.update({
        'title': c['title'], 'description': c['description'], 'preconditions': c.get('preconditions') or '',
        'postconditions': c.get('postconditions') or D['postconditions'],
        'priority': c['priority'], 'type': c['type'], 'layer': c.get('layer') or D['layer'],
        'steps': steps, 'tags': c['tags'],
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
    save(PATHS['qase_candidates'], envelope(compact['suite_path'], [to_qase_case(c) for c in cases]))
    flat = []
    for c in cases:
        q = to_qase_case(c)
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
