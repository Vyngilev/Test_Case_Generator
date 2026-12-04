#!/usr/bin/env python3
"""Перевод только ПОСЛЕ human approval. LLM переводит лишь текстовые поля; метаданные переносит Python.

  python3 scripts/translate.py extract   → work/translate_in.json (только title/description/preconditions/postconditions/steps)
  (LLM пишет work/translate_out.json той же структуры на английском)
  python3 scripts/translate.py merge     → output/approved/qase_import_en.json + проверка структуры
"""
import sys
from _common import PATHS, load, save, rel, iter_qase_cases, english_lines


def extract():
    from _gate_check import require_current_export
    require_current_export('translate.py extract', need_ru_json=True)  # Stage 5: не переводить устаревший / заблокированный JSON
    doc = load(PATHS['qase_approved_ru'])
    out = {}
    for n, (_, c) in enumerate(iter_qase_cases(doc), 1):
        out[str(n)] = {'title': c['title'], 'description': c.get('description') or '', 'preconditions': c.get('preconditions') or '',
                       'postconditions': c.get('postconditions') or '',
                       'steps': [[s['action'], s.get('data', ''), s.get('expected_result', '')] for s in c['steps']]}
    save(PATHS['translate_in'], out, compact=True)
    print(f'OK: {len(out)} кейсов → {rel(PATHS["translate_in"])}')


def merge():
    from _gate_check import require_current_export
    require_current_export('translate.py merge', need_ru_json=True)
    import subprocess
    subprocess.run([sys.executable, str(__import__('pathlib').Path(__file__).with_name('translation_quality.py'))], check=True)
    doc = load(PATHS['qase_approved_ru'])
    tr = load(PATHS['translate_out'])
    src = load(PATHS['translate_in'])
    problems = []
    for n, (_, c) in enumerate(iter_qase_cases(doc), 1):
        t = tr.get(str(n))
        if not t:
            problems.append(f'case {n}: нет перевода')
            continue
        if len(t['steps']) != len(src[str(n)]['steps']):
            problems.append(f'case {n}: число шагов изменилось при переводе')
            continue
        for f in ('title', 'description', 'preconditions'):
            c[f] = t.get(f) or ''
        if (t.get('postconditions') or '').strip():
            c['postconditions'] = t['postconditions']
        for s, (a, d, e) in zip(c['steps'], t['steps']):
            s['action'], s['data'], s['expected_result'] = a, d, e
        for f in ('title', 'description', 'preconditions', 'postconditions'):
            if any(ch in (c[f] or '') for ch in 'абвгдеёжзийклмнопрстуфхцчшщъыьэюя'):
                problems.append(f'case {n}: {f} содержит кириллицу после перевода')
    if problems:
        print('\n'.join(problems))
        sys.exit(1)
    save(PATHS['qase_import_en'], doc)
    print(f'OK: {rel(PATHS["qase_import_en"])} — затем python3 scripts/validate_qase_cases.py {rel(PATHS["qase_import_en"])}')


if __name__ == '__main__':
    {'extract': extract, 'merge': merge}.get(sys.argv[1] if len(sys.argv) > 1 else '', lambda: sys.exit(__doc__))()
