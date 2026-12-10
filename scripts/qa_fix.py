#!/usr/bin/env python3
"""QA FIX (Fix with AI, Stage 6.0): детерминированная часть исправления ОДНОГО кейса по комментарию QA. Без LLM, ничего не пишет.

Вызывается сервером Dashboard (Stage 6.1) как подпроцесс с QA_JOB, как scripts/ba_update.py; вход — JSON в stdin, выход — JSON в stdout:

  python3 scripts/qa_fix.py context   {"key", "comment", "case"?}            → вход генератора (QA_FIX) + статистика размера
  python3 scripts/qa_fix.py validate  {"out", "before", "comment", "context"?} → проверка ответа генератора (область изменений,
                                                                                 защищённые поля, enum'ы, open questions)
  python3 scripts/qa_fix.py review_input {"context", "result"}               → вход ревьюера (QA_FIX_REVIEW)
  python3 scripts/qa_fix.py review    {"review", "result"}                    → решение по ответу ревьюера (без искусственного PASS)
  python3 scripts/qa_fix.py prompt    {"agent": "test-case-generator"|"test-case-reviewer", "mode": "QA_FIX"|"QA_FIX_REVIEW"}

`case` / `before` — кейс в компактном формате (кейс Dashboard → ba_update.py to_compact). Запись кейса, транзакция, Diff и
Human Approval Gate — Stage 6.1 (server.py) на существующих механизмах; здесь только правила, которые не зависят от сервера.
"""
import json
import re
import sys
from _common import ROOT, PATHS, CONFIG, load

# Поля компактного кейса (как ba_update.COMPACT_FIELDS). Других полей в ответе AI быть не должно.
COMPACT_FIELDS = ('key', 'ac', 'title', 'description', 'preconditions', 'postconditions', 'priority', 'level', 'layer', 'tags',
                  'open_questions', 'steps', 'suite', 'platform', 'work_item')
EDITABLE = ('title', 'description', 'preconditions', 'postconditions', 'steps', 'priority', 'level', 'layer', 'platform', 'tags',
            'open_questions')
PROTECTED = ('key', 'ac', 'suite', 'work_item')  # Case ID, AC-привязки, Suite, ID work item — AI не меняет
# Поля Qase, которых нет в компактном формате: только вручную в Dashboard (Edit). Ответ AI с ними отклоняется.
QASE_ONLY = {'id': 'Qase ID', 'qase_id': 'Qase ID', 'case_key': 'Case ID', 'status': 'Status', 'severity': 'Severity', 'type': 'Type',
             'custom_fields': 'Case Kind / Platform (custom fields)', 'case_kind': 'Case Kind', 'automation': 'Automation status',
             'behavior': 'Behavior', 'milestone': 'Milestone', 'is_flaky': 'Is flaky', 'is_muted': 'Is muted', 'params': 'Params',
             'steps_type': 'Steps type', 'source_ref': 'AC links', 'review_status': 'QA Review Status', 'approved': 'QA Review Status'}
# Ревьюер не нужен, только если изменились исключительно Priority и/или обычные (area) теги. Всё остальное — с ревьюером.
NO_REVIEW_FIELDS = {'priority', 'tags'}
OUTCOMES = ('changes', 'no_changes', 'conflict')
UNAPPLIED_REASONS = ('unsupported_field', 'missing_information', 'conflicts_with_requirements', 'out_of_scope', 'ambiguous')
CLOSED_STATUSES = ('resolved', 'accepted_risk', 'rejected')  # Requirements Review: решение принято
VERDICTS = ('PASS', 'NEEDS_FIX', 'NEEDS_CLARIFICATION')
COMMENT_CHECKS = ('addressed', 'partial', 'not_addressed')
COMMENT_MAX = 2000
FRAGMENT_PAD = 2          # строк требования вокруг строк AC
FRAGMENTS_MAX = 8000      # символов фрагментов требования на один вызов
OTHER_CASES_MAX = 60
RULE_SECTIONS = ('Business rules', 'Case granularity', 'Suite structure', 'Case quality')
# Разделы QA_AGENT_RULES.md по режимам tool-less вызова: каждый режим получает только то, что применяет (меньше текста —
# меньше посторонних правил). Business rules — всем. Режим без записи здесь получает все RULE_SECTIONS.
_B, _G, _S, _Q = RULE_SECTIONS
MODE_RULES = {
    'PLAN_STRUCTURE': (_B, _S),             # сьюты, платформа, uncovered — без правил текста кейса
    'PLAN_ITEMS': (_B, _G, _Q),             # пункты: гранулярность, заголовок, level/layer; suite уже задан
    'PLAN_CONSOLIDATE': (_B, _G, _Q),
    'BATCH': (_B, _G, _Q),                  # suite берётся из пункта плана
    'BATCH_FIX': (_B, _G, _Q),
    'DUPLICATE_CHECK': (_B, _G),            # сравнение целей кейсов
    'QA_FIX': (_B, _G, _Q),                 # suite не меняется
    'QA_FIX_REVIEW': (_B, _G, _Q),
    # REVIEW_PASS, BA_UPDATE_GENERATOR, BA_UPDATE_REVIEWER — все разделы (проверяют/создают suite)
}

# Запросы на поля, которые QA FIX не меняет (их QA меняет вручную в Edit). Только названия полей Dashboard / Qase
# (с заглавной, как в интерфейсе) или явное «… кейса»: слово «статус» в тексте шага («статус заявки») запросом не считается.
UNSUPPORTED_PATTERNS = (
    ('Status', r'(?-i:\bStatus\b)|статус\w*\s+(?:кейса|тест-кейса|в\s+qase)'),
    ('Severity', r'\bseverity\b|серь[её]зност\w*\s+(?:кейса|тест-кейса)'),
    ('Type', r'(?-i:\bType\b)|(?<![а-яё])тип\s+(?:кейса|тест-кейса|в\s+qase)'),
    ('Case Kind', r'case\s*kind|вид\s+(?:кейса|тест-кейса)'),
    ('Automation status', r'automation\s+status|(?-i:\bAutomation\b)|статус\s+автоматизации'),
    ('Suite', r'(?-i:\bSuite\b)|сьют|папк\w*\s+(?:кейса|тест-кейса)'),
    ('AC links', r'(?:привяз\w*|ссылк\w*|links?)\s+(?:к\s+|на\s+)?AC\b|\bAC\b\s+(?:привяз|links?)'),
)
PLATFORM_REQUEST = re.compile(r'platform|платформ|\bweb\b|\bmobile\b|веб|мобил|all\s*\(web', re.I)
LINES_RE = re.compile(r'L(\d+)(?:\s*-\s*L?(\d+))?')
REQ_LINE_RE = re.compile(r'^L(\d+):\s?(.*)$')


def _norm(v):
    """Сравнение значений полей: None / '' / [] равнозначны (пустое поле)."""
    if v in (None, '', []):
        return None
    if isinstance(v, str):
        return v.strip() or None
    return v


def _same(a, b):
    return json.dumps(_norm(a), sort_keys=True, ensure_ascii=False) == json.dumps(_norm(b), sort_keys=True, ensure_ascii=False)


def _steps(case):
    return [[str(x or '') for x in s] if isinstance(s, list) else s for s in case.get('steps') or []]


def changed_fields(before, after):
    """Поля компактного кейса, которые реально изменились (шаги — по тексту и порядку)."""
    out = []
    for f in COMPACT_FIELDS:
        a, b = (_steps(before), _steps(after)) if f == 'steps' else (before.get(f), after.get(f))
        if f == 'ac':
            a, b = sorted(a or []), sorted(b or [])
        if not _same(a, b):
            out.append(f)
    return out


def needs_review(changed, closed_questions=None):
    """Ревьюер обязателен при любом изменении, кроме исключительно Priority / обычных тегов (решение QA, Stage 6)."""
    if closed_questions:
        return True
    return bool(set(changed) - NO_REVIEW_FIELDS)


def unsupported_requests(comment):
    """Поля, которые QA упомянул в комментарии, но QA FIX их не меняет (Status, Severity, Type, Case Kind …)."""
    text = str(comment or '')
    return [name for name, pat in UNSUPPORTED_PATTERNS if re.search(pat, text, re.I)]


def platform_requested(comment):
    return bool(PLATFORM_REQUEST.search(str(comment or '')))


def allowed_values():
    rf = CONFIG.get('review_fields') or {}
    en = CONFIG['enums']
    return {'priority': list(en['priority']), 'level': list(en['level']), 'layer': list(en['layer_confirmed']),
            'layer_unconfirmed': list(en.get('layer_unconfirmed') or []),
            'platform': [o['slug'] for o in rf.get('platform', []) if o.get('slug')], 'area_tags': list(CONFIG.get('area_tags') or [])}


def _system_tags(case, work_item=None):
    lv = {r['tag'].lower() for r in CONFIG['level_rules'].values() if r.get('tag')}
    ly = {v.lower() for v in CONFIG['layer_tags'].values()}
    wi = {str(x).lower() for x in (case.get('work_item'), work_item) if x}
    return lv | ly | wi


# ---------------- Контекст ----------------
def line_ranges(spec):
    """'L005-L009; L012' → [(5, 9), (12, 12)]."""
    out = []
    for m in LINES_RE.finditer(str(spec or '')):
        a = int(m.group(1)); b = int(m.group(2) or a)
        out.append((min(a, b), max(a, b)))
    return out


def requirement_fragments(req_text, specs, pad=FRAGMENT_PAD, limit=FRAGMENTS_MAX):
    """Строки требования (формат req_numbered.md «L012: текст») для строк AC ± pad; соседние диапазоны объединяются.
    Если строк Lnnn в тексте нет — пусто (контекст = цитаты AC). Возвращает (fragments, truncated)."""
    lines = {}
    for raw in str(req_text or '').splitlines():
        m = REQ_LINE_RE.match(raw)
        if m:
            lines[int(m.group(1))] = m.group(2)
    if not lines:
        return [], False
    rng = sorted((max(1, a - pad), b + pad) for s in specs for a, b in line_ranges(s))
    merged = []
    for a, b in rng:
        if merged and a <= merged[-1][1] + 1:
            merged[-1][1] = max(merged[-1][1], b)
        else:
            merged.append([a, b])
    out, used, truncated = [], 0, False
    for a, b in merged:
        text = '\n'.join(f'L{n:03d}: {lines[n]}' for n in range(a, b + 1) if n in lines and lines[n].strip())
        if not text:
            continue
        if used + len(text) > limit:
            truncated = True
            break
        out.append({'lines': f'L{a:03d}-L{b:03d}', 'text': text})
        used += len(text)
    return out, truncated


def ba_decisions(doc, key, ac_ids):
    """Вопросы Requirements Review по тем же AC / этому кейсу. open=False — решение принято (его нельзя нарушать),
    open=True — не решено (AI его не решает)."""
    out = []
    for x in (doc or {}).get('items') or []:
        if not isinstance(x, dict):
            continue
        cases = {str(k.get('key') if isinstance(k, dict) else k) for k in x.get('affected_test_cases') or []}
        if not (set(x.get('affected_requirements') or []) & set(ac_ids) or key in cases):
            continue
        closed = x.get('status') in CLOSED_STATUSES
        out.append({'id': x.get('id'), 'type': x.get('type'), 'title': x.get('title'), 'question': x.get('question'),
                    'status': x.get('status'), 'open': not closed, 'decision': x.get('decision') if closed else None,
                    'decision_version': x.get('decision_version') if closed else None})
    return out


def build_context(case, comment, ac_doc, req_text, disc_doc, compact):
    """Минимальный вход генератора QA FIX: один кейс, комментарий, его AC, строки требования, решения BA, заголовки
    соседних кейсов (дубли), допустимые значения. Без документации, всех кейсов и Test Case Plan."""
    comment = str(comment or '').strip()
    if not comment:
        raise ValueError('QA comment is empty: write what to fix first')
    if len(comment) > COMMENT_MAX:
        raise ValueError(f'QA comment is longer than {COMMENT_MAX} characters')
    if not isinstance(case, dict) or not case.get('key'):
        raise ValueError('Test case (compact) with a key is required')
    key = case['key']
    items = {a.get('id'): a for a in (ac_doc or {}).get('items') or [] if isinstance(a, dict)}
    ac_ids = list(case.get('ac') or [])
    acs = [{k: items[a].get(k) for k in ('id', 'quote', 'kind', 'lines')} for a in ac_ids if a in items]
    frags, truncated = requirement_fragments(req_text, [a.get('lines') for a in acs])
    others = [{f: c.get(f) for f in ('key', 'title', 'ac', 'level', 'suite', 'platform')}
              for c in (compact or {}).get('cases') or [] if isinstance(c, dict) and c.get('key') != key][:OTHER_CASES_MAX]
    unsupported = unsupported_requests(comment)
    ctx = {'mode': 'QA_FIX', 'comment': comment, 'case': case, 'acceptance_criteria': acs, 'requirement_fragments': frags,
           'ba_decisions': ba_decisions(disc_doc, key, ac_ids), 'other_cases': others,
           'feature': {k: (compact or {}).get(k) for k in ('suite_path', 'work_item', 'platform')},
           'allowed': allowed_values(), 'unsupported_requests': unsupported,
           'platform_change_allowed': platform_requested(comment)}
    stats = {'chars': len(json.dumps(ctx, ensure_ascii=False)), 'ac': len(acs), 'missing_ac': [a for a in ac_ids if a not in items],
             'fragments': len(frags), 'fragments_truncated': truncated, 'other_cases': len(others),
             'other_cases_truncated': len((compact or {}).get('cases') or []) - 1 > OTHER_CASES_MAX}
    return ctx, stats


# Режимы tool-less вызовов: (агент, раздел инструкций агента). Один источник для BA Update (server.py) и QA FIX.
TOOLLESS_MODES = {
    'BA_UPDATE_GENERATOR': ('test-case-generator', 'BA UPDATE'),
    'BA_UPDATE_REVIEWER': ('test-case-reviewer', 'BA UPDATE REVIEW'),
    'QA_FIX': ('test-case-generator', 'QA FIX'),
    'QA_FIX_REVIEW': ('test-case-reviewer', 'QA FIX REVIEW'),
    # Генерация большого набора порциями (scripts/batch_gen.py, docs/BATCH_GENERATION_SPEC.md)
    'PLAN_STRUCTURE': ('test-case-generator', 'PLAN STRUCTURE'),
    'PLAN_ITEMS': ('test-case-generator', 'PLAN ITEMS'),
    'PLAN_CONSOLIDATE': ('test-case-generator', 'PLAN CONSOLIDATE'),
    'BATCH': ('test-case-generator', 'BATCH'),
    'BATCH_FIX': ('test-case-generator', 'BATCH FIX'),
    'REVIEW_PASS': ('test-case-reviewer', 'REVIEW PASS'),
    'DUPLICATE_CHECK': ('test-case-reviewer', 'DUPLICATE CHECK'),
}
# Режимы, которым нужен общий блок файлового режима: проход ревью проверяет кейсы по тем же критериям «Check semantically».
KEEP_BLOCKS = {'REVIEW PASS': ('Check semantically',)}
MODE_BLOCK_RE = re.compile(r'^([A-Z][A-Z ]*?) mode \(')
# Блоки/строки файлового режима (пути job, чтение work/*, запись review.md / ai_review.json, отчёт «≤10 строк о файлах»):
# в tool-less вызове они неисполнимы и противоречат ответу «один JSON». Общие правила (роль, Tags, «Never edit…») остаются.
FILE_WORKFLOW_BLOCKS = ('Check semantically', 'Write `work/review.md`', 'Also write `work/ai_review.json`')
FILE_WORKFLOW_LINES = ('Workspace:', 'Read:', 'Reply ≤10 lines:')


def rules_excerpt(sections=RULE_SECTIONS):
    rules = (ROOT / 'QA_AGENT_RULES.md').read_text(encoding='utf-8')
    return '\n\n'.join(p.strip() for p in re.split(r'(?m)^(?=## )', rules) if any(p.startswith('## ' + h) for h in sections))


def agent_mode_body(agent, section):
    """Тело агента только для одного режима: общие блоки + раздел «<section> mode (…)». Другие режимы
    (GENERATE, FIX, BA UPDATE, BA UPDATE REVIEW, QA FIX, QA FIX REVIEW) не передаются. Агент не копируется — режется при сборке."""
    body = re.sub(r'\A---.*?---\s*', '', (ROOT / f'.claude/agents/{agent}.md').read_text(encoding='utf-8'), flags=re.S)
    out, found = [], False
    for block in re.split(r'\n[ \t]*\n', body.strip()):
        m = MODE_BLOCK_RE.match(block)
        if m:
            if m.group(1) == section:
                out.append(block); found = True
            continue
        if block.startswith(FILE_WORKFLOW_BLOCKS) and not block.startswith(KEEP_BLOCKS.get(section, ())):
            continue
        block = '\n'.join(l for l in block.split('\n') if not l.startswith(FILE_WORKFLOW_LINES)).strip()
        if block:
            out.append(block)
    if not found:
        raise ValueError(f'section «{section} mode» not found in .claude/agents/{agent}.md')
    return '\n\n'.join(out)


def toolless_prompt(mode):
    """Системный промпт tool-less вызова = общие правила агента + раздел выбранного режима + выдержка QA_AGENT_RULES.md."""
    if mode not in TOOLLESS_MODES:
        raise ValueError(f'unknown mode {mode}')
    agent, section = TOOLLESS_MODES[mode]
    return (f'MODE: {mode}. Tool-less call: you cannot read files, run scripts or contact any service (Qase included); everything you need '
            f'is in the input JSON. Follow the «{section}» section of the instructions below and reply with exactly one JSON object, no prose.\n\n'
            + agent_mode_body(agent, section) + '\n\n# QA_AGENT_RULES.md (excerpt)\n\n' + rules_excerpt(MODE_RULES.get(mode, RULE_SECTIONS)))


def build_prompt(agent, mode):
    """Совместимость с CLI 6.0: агент задаётся режимом; несовпадение агента и режима — ошибка."""
    if TOOLLESS_MODES.get(mode, (None,))[0] != agent:
        raise ValueError(f'mode {mode} does not belong to {agent}')
    return toolless_prompt(mode)


# ---------------- Проверка ответа генератора ----------------
def _items(out, name, req, errs):
    v = out.get(name)
    if v is None:
        return []
    if not isinstance(v, list) or not all(isinstance(x, dict) for x in v):
        errs.append(f'{name} must be a list of objects')
        return []
    for n, x in enumerate(v, 1):
        for f in req:
            if not str(x.get(f) or '').strip():
                errs.append(f'{name}[{n}]: {f} is required')
    return v


def _check_case(after, before, comment, allowed, errs):
    """Область изменений одного кейса: только разрешённые поля, защищённые поля не меняются, значения из enum'ов."""
    if not isinstance(after, dict):
        errs.append('case must be an object (full compact test case)')
        return
    for f in sorted(set(after) - set(COMPACT_FIELDS)):
        errs.append(f'case.{f}: ' + (f'{QASE_ONLY[f]} cannot be changed by Fix with AI — change it manually in Edit'
                                     if f in QASE_ONLY else 'field is not allowed in a compact test case'))
    for f in PROTECTED:
        a, b = before.get(f), after.get(f, before.get(f))
        if f == 'ac':
            a, b = sorted(a or []), sorted(b or [])
        if not _same(a, b):
            errs.append(f'case.{f} is protected: {"AC links" if f == "ac" else f} must stay {json.dumps(before.get(f), ensure_ascii=False)}')
    for f in ('title', 'description', 'priority', 'level', 'layer'):
        if not isinstance(after.get(f), str) or not after[f].strip():
            errs.append(f'case.{f} is required')
    steps = after.get('steps')
    if not isinstance(steps, list) or not steps or not all(isinstance(s, list) and len(s) == 3 and all(isinstance(x, str) for x in s) for s in steps):
        errs.append('case.steps must be a non-empty list of [action, data, expected_result] strings')
    else:
        for n, s in enumerate(steps, 1):
            if not s[0].strip():
                errs.append(f'step {n}: action is empty')
        if not any(s[2].strip() for s in steps):
            errs.append('case.steps: at least one expected result is required')
    if after.get('priority') not in allowed['priority']:
        errs.append(f'case.priority {after.get("priority")!r} must be one of {", ".join(allowed["priority"])}')
    if after.get('level') not in allowed['level']:
        errs.append(f'case.level {after.get("level")!r} must be one of {", ".join(allowed["level"])}')
    lay = after.get('layer')
    if lay != before.get('layer') and lay not in allowed['layer']:
        errs.append(f'case.layer {lay!r} must be one of {", ".join(allowed["layer"])} (other Qase layers only manually)')
    if not _same(after.get('platform'), before.get('platform')):
        if not platform_requested(comment):
            errs.append('case.platform changed although the QA comment does not ask for it')
        elif after.get('platform') not in (None, '') and after.get('platform') not in allowed['platform']:
            errs.append(f'case.platform {after.get("platform")!r} must be one of {", ".join(allowed["platform"])}')
    tags = after.get('tags')
    if not isinstance(tags, list) or not all(isinstance(t, str) and t.strip() for t in tags):
        errs.append('case.tags must be a list of strings')
        return
    area = {t.lower() for t in allowed['area_tags']}
    feat_b = {t for t in before.get('tags') or [] if t.lower() not in area}
    feat_a = {t for t in tags if t.lower() not in area}
    if feat_a != feat_b:
        errs.append('case.tags: only area tags (' + ', '.join(allowed['area_tags']) + ') may be added or removed; the feature tag stays '
                    + json.dumps(sorted(feat_b), ensure_ascii=False))
    sys_t = _system_tags(before)
    if any(t.lower() in sys_t for t in tags if t not in (before.get('tags') or [])):
        errs.append('case.tags: level / layer / work item tags are added by Python, not by the AI')
    if len({t.lower() for t in tags}) != len(tags):
        errs.append('case.tags: duplicate tags')


def validate_generation(out, before, comment, context=None):
    """Ответ генератора QA FIX → результат или ошибки. result.status: changes | partial | no_changes | conflict.
    Ошибки → ничего не записывается (Stage 6.1: failed, Retry / Cancel)."""
    errs = []
    if not isinstance(out, dict):
        return None, ['Generator answer is not a JSON object']
    if not isinstance(before, dict) or not before.get('key'):
        return None, ['before: compact test case with a key is required']
    allowed = (context or {}).get('allowed') or allowed_values()
    outcome = out.get('outcome')
    rationale = str(out.get('rationale') or '').strip()
    if outcome not in OUTCOMES:
        errs.append('outcome must be changes, no_changes or conflict')
    if not rationale:
        errs.append('rationale is required')
    applied = _items(out, 'applied', ('request', 'change'), errs)
    unapplied = _items(out, 'unapplied', ('request', 'reason'), errs)
    for n, u in enumerate(unapplied, 1):
        if u.get('reason') not in UNAPPLIED_REASONS:
            errs.append(f'unapplied[{n}].reason must be one of {", ".join(UNAPPLIED_REASONS)}')
    closed = _items(out, 'closed_questions', ('question', 'basis'), errs)
    conflicts = _items(out, 'conflicts', ('request', 'detail'), errs)
    after = out.get('case')
    # Поля, которые QA просил, но QA FIX не меняет: детерминированно, даже если AI их не перечислил
    listed = ' '.join(str(u.get('request', '')) + ' ' + str(u.get('detail', '')) for u in unapplied).lower()
    for name in unsupported_requests(comment):
        if name.lower() not in listed:
            unapplied = unapplied + [{'request': name, 'reason': 'unsupported_field',
                                      'detail': f'{name} не меняется через Fix with AI — измените вручную в Edit.', 'source': 'python'}]
    res = {'status': outcome, 'rationale': rationale, 'applied': applied, 'unapplied': unapplied, 'closed_questions': closed,
           'conflicts': conflicts, 'case': None, 'changed_fields': [], 'needs_review': False}
    if outcome == 'conflict':
        if not conflicts:
            errs.append('conflict: conflicts must explain what contradicts which source')
        if after is not None and changed_fields(before, after):
            errs.append('conflict: the case must not be changed')
        return (None if errs else res), errs
    if outcome == 'no_changes':
        if after is not None and isinstance(after, dict) and changed_fields(before, after):
            errs.append('no_changes: the returned case differs from the current one — use changes')
        return (None if errs else res), errs
    if outcome != 'changes':
        return None, errs
    _check_case(after, before, comment, allowed, errs)
    if errs:
        return None, errs
    after = {**{f: before[f] for f in PROTECTED if f in before}, **after}
    changed = changed_fields(before, after)
    # open_questions: удалить / переформулировать можно только с основанием (closed_questions.basis)
    gone = [q for q in before.get('open_questions') or [] if q not in (after.get('open_questions') or [])]
    named = {str(c.get('question') or '').strip() for c in closed}
    for q in gone:
        if q.strip() not in named:
            errs.append(f'open question removed without basis (closed_questions): {q[:120]}')
    ids = {a.get('id') for a in (context or {}).get('acceptance_criteria') or []}
    decided = {d.get('id') for d in (context or {}).get('ba_decisions') or [] if not d.get('open')}
    undecided = {d.get('id') for d in (context or {}).get('ba_decisions') or [] if d.get('open')}
    for c in closed:
        basis = str(c.get('basis') or '')
        refs = {i for i in ids | decided | undecided if i and re.search(r'(?<![\w-])' + re.escape(str(i)) + r'(?![\w-])', basis)}
        if context is not None and not refs & (ids | decided):
            errs.append(f'closed question has no AC / agreed decision in its basis: {str(c.get("question"))[:120]}')
        if refs & undecided and not refs & (ids | decided):
            errs.append(f'closed question relies on an open Requirements Review item: {str(c.get("question"))[:120]}')
    if errs:
        return None, errs
    if not changed:  # AI вернул тот же кейс — не создаём фиктивный Diff и не сбрасываем Approval
        res['status'] = 'no_changes'
        return res, []
    res.update(case=after, changed_fields=changed, needs_review=needs_review(changed, closed),
               status='partial' if unapplied else 'changes')
    return res, []


# ---------------- Ревьюер ----------------
def review_input(context, result):
    return {'mode': 'QA_FIX_REVIEW', 'comment': context['comment'], 'before': context['case'], 'after': result['case'],
            'applied': result.get('applied') or [], 'unapplied': result.get('unapplied') or [],
            'closed_questions': result.get('closed_questions') or [], 'acceptance_criteria': context.get('acceptance_criteria') or [],
            'requirement_fragments': context.get('requirement_fragments') or [], 'ba_decisions': context.get('ba_decisions') or [],
            'other_cases': context.get('other_cases') or []}


def validate_review(rev, result):
    """Ответ ревьюера → (accepted, reasons, normalized). Без искусственного PASS: PASS с блокирующим замечанием, «не выполнено»
    или «частично», когда генератор заявил полное выполнение, — отклоняются."""
    if not isinstance(rev, dict) or rev.get('verdict') not in VERDICTS:
        return False, ['Reviewer answer has no valid verdict (PASS / NEEDS_FIX / NEEDS_CLARIFICATION)'], None
    check = rev.get('comment_check')
    if check not in COMMENT_CHECKS:
        return False, ['Reviewer answer has no valid comment_check (addressed / partial / not_addressed)'], None
    fs = [x for x in rev.get('findings') or [] if isinstance(x, dict)]
    blocking = [x for x in fs if x.get('blocking') is not False]
    notes = [x for x in fs if x.get('blocking') is False]
    reasons = []
    if rev['verdict'] != 'PASS' and (blocking or not fs):
        reasons.append(f"Reviewer verdict {rev['verdict']}: {rev.get('summary') or ''}".strip())
    if rev['verdict'] == 'PASS' and blocking:
        reasons.append('Reviewer gave PASS with blocking findings — not accepted')
    if check == 'not_addressed':
        reasons.append('Reviewer: the change does not do what the QA comment asks')
    if check == 'partial' and not (result or {}).get('unapplied'):
        reasons.append('Reviewer: the comment is only partly done, but the generator reported it as fully applied')
    reasons += [f"{x.get('field') or 'case'}: {x.get('comment') or ''}".strip(': ') for x in blocking]
    norm = {'verdict': rev['verdict'], 'summary': str(rev.get('summary') or ''), 'comment_check': check,
            'findings': fs[:30], 'blocking': blocking[:30], 'notes': notes[:30]}
    return not reasons, reasons, norm


# ---------------- CLI (для server.py, как ba_update.py) ----------------
def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else ''
    data = json.loads(sys.stdin.read() or '{}')
    if cmd == 'context':
        compact = load(PATHS['compact'], default={'cases': []})
        case = data.get('case') or next((c for c in compact.get('cases') or [] if isinstance(c, dict) and c.get('key') == data.get('key')), None)
        if case is None:
            raise SystemExit(f'{data.get("key")}: not in work/cases_compact.json')
        ac_doc = load(PATHS['ac'], default={'items': []})
        src = ac_doc.get('source')
        req_path = PATHS['compact'].parent / 'req_numbered.md'
        req = req_path.read_text(encoding='utf-8') if req_path.exists() else ((ROOT / src).read_text(encoding='utf-8') if src and (ROOT / src).exists() else '')
        disc = load(PATHS['compact'].parent / 'discrepancies.json', default={'items': []})
        try:
            ctx, stats = build_context(case, data.get('comment'), ac_doc, req, disc, compact)
        except ValueError as e:
            raise SystemExit(str(e))
        print(json.dumps({'context': ctx, 'stats': stats}, ensure_ascii=False))
    elif cmd == 'validate':
        res, errs = validate_generation(data.get('out'), data.get('before'), data.get('comment'), data.get('context'))
        print(json.dumps({'result': res, 'errors': errs}, ensure_ascii=False))
    elif cmd == 'review_input':
        print(json.dumps(review_input(data['context'], data['result']), ensure_ascii=False))
    elif cmd == 'review':
        ok, reasons, norm = validate_review(data.get('review'), data.get('result'))
        print(json.dumps({'accepted': ok, 'reasons': reasons, 'review': norm}, ensure_ascii=False))
    elif cmd == 'prompt':
        print(json.dumps({'system': build_prompt(data.get('agent', 'test-case-generator'), data.get('mode', 'QA_FIX'))}, ensure_ascii=False))
    else:
        raise SystemExit('usage: qa_fix.py context|validate|review_input|review|prompt < input.json')


if __name__ == '__main__':
    main()
