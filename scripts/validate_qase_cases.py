#!/usr/bin/env python3
"""Validate Valetax Qase JSON metadata (not a substitute for a Qase API schema check).

v2: не падает на null-полях; значения enum берутся из qa_config.json; правило 2–5 предложений и
неподтверждённый layer — предупреждения (финальный арбитр — человек).
Exit code 1 только при ERROR.
"""
import re
import sys
from pathlib import Path
from _common import CONFIG, load, sentences, iter_qase_cases, custom_field_problems, approved_qase_ids, review_options
from qase_format import format_problems

E = CONFIG['enums']
L = CONFIG['limits']


def validate(path):
    doc = load(Path(path))
    errors, warns, count = list(format_problems(doc, allowed_case_ids=approved_qase_ids())), [], 0  # структура = как в экспорте Qase
    for _, case in iter_qase_cases(doc):
        count += 1
        label = f"case {case.get('id', count)}"
        for field in ('title', 'description', 'tags', 'steps'):  # preconditions/postconditions необязательны
            if not case.get(field):
                errors.append(f'{label}: missing {field}')
        n = len(sentences(case.get('description')))
        if case.get('description') and not L['description_sentences_min'] <= n <= L['description_sentences_max']:
            warns.append(f'{label}: description should contain {L["description_sentences_min"]}-{L["description_sentences_max"]} sentences (detected {n})')
        # priority / type / status / automation / layer — значения из review_fields (QA может менять их в Dashboard).
        # По умолчанию агент ставит draft / Manual (qase_defaults); slug, не подтверждённый экспортом Qase, — WARN.
        for field in ('priority', 'type', 'status', 'automation'):
            opt = review_options(field).get(case.get(field))
            if opt is None:
                errors.append(f'{label}: invalid {field}={case.get(field)!r}')
            elif not opt.get('verified'):
                warns.append(f'{label}: {field}={case.get(field)!r} не подтверждён экспортом Qase — сверить перед импортом')
        layer = case.get('layer')
        layer_opt = review_options('layer').get(layer)
        if not layer:
            errors.append(f'{label}: missing layer')
        elif layer_opt is None:
            errors.append(f'{label}: unknown layer={layer!r}')
        else:
            if layer in E['layer_forbidden']:
                warns.append(f'{label}: layer={layer!r} — слой DEV, выбран при ревью; агент его не генерирует')
            if not layer_opt.get('verified'):
                warns.append(f'{label}: layer={layer!r} не подтверждён экспортом Qase — сверить перед импортом')
        tags = [str(t) for t in case.get('tags') or []]
        lv_tags = [r['tag'] for r in CONFIG['level_rules'].values()]
        got = [t for t in tags if t in lv_tags]
        if len(got) != 1:
            errors.append(f'{label}: needs exactly one level tag of {lv_tags}, got {got}')
        ly_tags = list(CONFIG['layer_tags'].values())
        want_layer = CONFIG['layer_tags'].get(layer)
        got_layer = [t for t in tags if t in ly_tags]
        if got_layer != ([want_layer] if want_layer else got_layer) or not got_layer:
            errors.append(f'{label}: layer tag must be {want_layer!r} for layer={layer!r}, got {got_layer}')
        if not any(re.fullmatch(r'\d+', t) for t in tags):
            errors.append(f'{label}: missing work item ID tag (e.g. 46075)')
        if not [t for t in tags if t not in lv_tags + ly_tags and not re.fullmatch(r'\d+', t)]:
            warns.append(f'{label}: no feature/area tag')
        for p in custom_field_problems(case, warns):  # Case Kind обязателен (Checklist по умолчанию, Test case — выбор QA)
            errors.append(f'{label}: {p}')
        if case.get('milestone') is not None:
            errors.append(f'{label}: milestone must be null')
        if case.get('steps_type') != 'classic':
            errors.append(f'{label}: steps_type must be classic')
        steps = case.get('steps') or []
        if not any(str(s.get('expected_result') or '').strip() for s in steps):
            errors.append(f'{label}: at least one expected result is required')
        for i, s in enumerate(steps, 1):
            if not s.get('action'):
                errors.append(f'{label}: step {i} missing action')
            if s.get('position') != i:
                errors.append(f'{label}: step {i} incorrect position')
    if not count:
        errors.append('No test cases found')
    print(f'Checked {count} test cases: {len(errors)} error(s), {len(warns)} warning(s)')
    for e in errors:
        print(' - ERROR', e)
    for w in warns:
        print(' - WARN ', w)
    return bool(errors)


if __name__ == '__main__':
    if len(sys.argv) != 2:
        sys.exit('Usage: python3 scripts/validate_qase_cases.py path/to/file.json')
    sys.exit(validate(sys.argv[1]))
