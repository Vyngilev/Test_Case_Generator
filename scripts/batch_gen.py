#!/usr/bin/env python3
"""Драйвер генерации полного набора тест-кейсов порциями (docs/BATCH_GENERATION_SPEC.md).

Для пользователя: один план → одно подтверждение → один полный набор в Dashboard. Внутри — несколько вызовов модели
(`claude -p`, без инструментов); состояние, проверки и запись файлов — только здесь, детерминированно.

  python3 scripts/batch_gen.py [--job ID] plan --work-item 44378 --suite-path "44378 | Feature" --key-prefix IBT [--platform web] [--feedback "…"]
  python3 scripts/batch_gen.py [--job ID] approve --via chat|full_pipeline_request --quote "<дословно сообщение пользователя>"
  python3 scripts/batch_gen.py [--job ID] run            # порции → сборка → ревью → один раунд исправлений; продолжает после сбоя
  python3 scripts/batch_gen.py [--job ID] status [--json]
  python3 scripts/batch_gen.py [--job ID] lease status | lease recover [--force --quote "<подтверждение QA>"]
  python3 scripts/batch_gen.py [--job ID] discard --archive   # архивирует work/ и удаляет состояние генерации

Коды выхода: 0 — готово; 2 — остановлено с причиной (план/подтверждение/проверки/источники); 3 — данные заняты (аренда).
Тестовые хуки (только автотесты): QA_BATCH_TEST_HOOK=crash:after_accept:<N> | crash:assembly_before_replace.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from _common import ROOT, PATHS, CONFIG, JOB, load, save, rel, norm, order_by_suite, suite_problems
import generation as gen
from generation import GenerationError
from gen_lease import LeaseBusy  # базовый класс: и занятость, и потеря аренды во время работы
import claude_cli
from claude_cli import CliError
import qa_fix
import redundancy
import source_links

G = gen.G
MODEL = os.environ.get('QA_GEN_MODEL') or G.get('model', 'sonnet')
TIMEOUT_S = int(os.environ.get('QA_GEN_TIMEOUT_S') or G.get('timeout_s', 900))
AC_PER_CALL = int(G.get('plan_ac_per_call', 25))
PASS_SIZE = int((CONFIG.get('review') or {}).get('pass_size') or gen.BATCH_SIZE)
PAIRS_PER_CALL = int(G.get('duplicate_pairs_per_call', 8))
IMAGE_MODE = G.get('image_mode', 'read_tool')
HOOK = os.environ.get('QA_BATCH_TEST_HOOK', '')
E = CONFIG['enums']
PLATFORMS = {o.get('slug') for o in (CONFIG.get('review_fields') or {}).get('platform', [])}
LAYERS = set(E['layer_confirmed']) | set(E.get('layer_unconfirmed') or [])
STATUS_RANK = {'PASS': 0, 'NEEDS_CLARIFICATION': 1, 'NEEDS_FIX': 2}
ACCEPTED = [0]  # принятые порции в этом процессе (только для тестового хука)
FORBIDDEN_CASE_FIELDS = {'id', 'qase_id', 'case_key', 'type', 'status', 'severity', 'custom_fields', 'automation', 'is_manual'}


# ── Общие данные ───────────────────────────────────────────────────────────────────────────────
def req_text():
    return PATHS['req_numbered'].read_text(encoding='utf-8')


def ac_doc():
    return load(PATHS['ac'])


def ac_brief(doc=None):
    return [{k: a.get(k) for k in ('id', 'lines', 'quote', 'kind')} for a in (doc or ac_doc()).get('items') or []]


def rr_brief():
    doc = load(PATHS['discrepancies'], default={'items': []})
    keep = ('id', 'type', 'title', 'status', 'severity', 'question', 'decision', 'affected_requirements', 'blocks_development')
    return [{k: x.get(k) for k in keep if x.get(k) is not None} for x in doc.get('items') or [] if isinstance(x, dict)]


def sources_brief():
    reg = load(PATHS['sources'], default={'sources': []})
    return [{k: s.get(k) for k in ('id', 'type', 'status', 'blocks', 'relevance', 'ref')} for s in reg.get('sources') or []]


def plan_brief(plan):
    return [{k: it.get(k) for k in ('key', 'title', 'ac', 'suite', 'goal')} for it in plan.get('items') or []]


def case_brief(c, goal=None):
    out = {k: c.get(k) for k in ('key', 'title', 'ac', 'suite', 'level', 'layer', 'platform')}
    if goal:
        out['goal'] = goal
    return out


def import_journal():
    return PATHS['dashboard_draft'].parents[1] / 'approved' / 'qase_import.json'


def guard_not_imported():
    j = load(import_journal(), default={})
    if j.get('cases'):
        raise GenerationError('набор этой фичи уже импортирован в Qase. Новая генерация — не догрузка: изменения импортированного набора '
                              'делаются через BA Update (локально), а обновление кейсов в Qase не поддерживается')


def hook(name):
    if HOOK == name:
        os._exit(3)


def env_for_scripts():
    env = os.environ.copy()
    if JOB:
        env['QA_JOB'] = JOB
    else:
        env.pop('QA_JOB', None)
    return env


def script(*args, timeout=300):
    r = subprocess.run([sys.executable, str(ROOT / 'scripts' / args[0]), *args[1:]], cwd=ROOT, env=env_for_scripts(),
                       capture_output=True, text=True, timeout=timeout)
    return r.returncode, (r.stdout + r.stderr).strip()


def run_lint(compact_path, ac_path):
    code, out = script('lint_cases.py', '--compact', str(compact_path), '--ac', str(ac_path), '--check', '--json')
    line = next((l for l in reversed(out.splitlines()) if l.startswith('{')), None)
    if not line:
        raise GenerationError('lint_cases.py не выполнился: ' + out[-800:])
    return json.loads(line)


# ── Вызов модели ───────────────────────────────────────────────────────────────────────────────
def new_attempt(m, lease, operation):
    m['attempt_counter'] = m.get('attempt_counter', 0) + 1
    att = gen.new_id('A', m['attempt_counter'])
    gen.save_manifest(m)
    lease.update(attempt_id=att, operation=operation)
    return att


def ask(m, lease, mode, payload, operation, files=None):
    """Один вызов модели. → (attempt_id, объект ответа) или CliError. Запрос и сырой ответ сохраняются в attempts/<id>/."""
    att = new_attempt(m, lease, operation)
    adir = gen.GEN / 'attempts' / att
    system = qa_fix.toolless_prompt(mode)
    if files:
        system = system.replace('Tool-less call: you cannot read files,',
                                'Call with one tool: Read — only for the image files listed in `images` (current directory); you cannot read other files,')
    save(adir / 'request.json', {'mode': mode, 'operation': operation, 'model': MODEL, 'images': sorted(files or {}), 'started_at': gen.now_iso(),
                                 'payload': payload})

    def on_start(pid):
        lease.update(child_pid=pid, child_started_at=gen.proc_start(pid) if pid else None)

    meta = {}
    try:
        text = claude_cli.call(system, f'Input JSON for MODE {mode}:', payload, TIMEOUT_S, MODEL, files=files, on_start=on_start, meta=meta)
        (adir / 'response.txt').write_text(text, encoding='utf-8')
        out = claude_cli.json_object(text)
    except CliError as e:
        save(adir / 'result.json', {'status': 'error', 'errors': [str(e)], 'finished_at': gen.now_iso(), 'usage': meta})
        raise
    finally:
        u = m.setdefault('usage', {'calls': 0})
        u['calls'] = u.get('calls', 0) + meta.get('calls', 0)
        if meta.get('cost_usd') is not None:
            u['cost_usd'] = round((u.get('cost_usd') or 0) + meta['cost_usd'], 6)
    return att, out


def ask_valid(m, lease, mode, payload, operation, validate, files=None, tries=2):
    """Вызов с проверкой ответа; при ошибке — повтор с перечнем ошибок (payload.errors). → (ответ, None) или (None, ошибки)."""
    errors = []
    for n in range(tries):
        p = dict(payload, errors=errors) if errors else payload
        try:
            att, out = ask(m, lease, mode, p, f'{operation} (попытка {n + 1})', files)
        except CliError as e:
            errors = [str(e)]
            continue
        errors = validate(out)
        save(gen.GEN / 'attempts' / att / 'result.json', {'status': 'rejected' if errors else 'accepted', 'errors': errors, 'finished_at': gen.now_iso()})
        if not errors:
            return out, None
    return None, errors


# ── План (§6.1) ────────────────────────────────────────────────────────────────────────────────
def split_path(s):
    return [x.strip() for x in re.split(r'\s+/\s+|/', s or '') if x.strip()]


def validate_structure(out, ac_ids, given_uncovered, feature):
    errs = []
    suites = out.get('suites')
    if not isinstance(suites, list) or not suites:
        return ['suites: нужен непустой список']
    seen = set()
    for i, s in enumerate(suites, 1):
        path = s.get('suite') if isinstance(s, dict) else None
        if not isinstance(path, list) or not all(isinstance(x, str) for x in path):
            errs.append(f'suites[{i}].suite: массив названий')
            continue
        if tuple(path) in seen:
            errs.append(f'suites[{i}]: сьют {path} повторяется')
        seen.add(tuple(path))
        bad = sorted(set(s.get('ac') or []) - ac_ids)
        if bad:
            errs.append(f'suites[{i}]: неизвестные AC {", ".join(bad)}')
        if not s.get('ac'):
            errs.append(f'suites[{i}]: нет AC')
    s_errs, _ = suite_problems([{'key': f'S{i}', 'suite': s.get('suite')} for i, s in enumerate(suites, 1) if isinstance(s, dict)])
    errs += s_errs
    unc = {u.get('id') for u in out.get('uncovered') or [] if isinstance(u, dict) and str(u.get('reason') or '').strip()}
    covered = {a for s in suites if isinstance(s, dict) for a in s.get('ac') or []} | unc | given_uncovered
    miss = sorted(ac_ids - covered)
    if miss:
        errs.append(f'AC не распределены по сьютам и не в uncovered: {", ".join(miss)}')
    if not str(out.get('feature_tag') or '').strip():
        errs.append('feature_tag: нужно название фичи из источника')
    plat = feature.get('platform') or out.get('platform')
    if plat not in PLATFORMS:
        errs.append(f'platform: {plat!r} — источники должны определить платформу ({sorted(PLATFORMS)}); '
                    f'если не определяют — укажите --platform после ответа QA ({out.get("platform_question") or "вопрос не задан"})')
    if not str(out.get('suite_rationale') or '').strip():
        errs.append('suite_rationale: обоснование структуры сьютов')
    return errs


def validate_items(out, group_ac, ac_ids, prev_ids, images, uncovered):
    errs = []
    items = out.get('items')
    if not isinstance(items, list) or not items:
        return ['items: нужен непустой список']
    for i, it in enumerate(items, 1):
        if not isinstance(it, dict):
            errs.append(f'items[{i}]: объект')
            continue
        for f in ('title', 'goal', 'initial_state', 'reason'):
            if not str(it.get(f) or '').strip():
                errs.append(f'items[{i}].{f}: обязательно')
        ac = it.get('ac')
        if not isinstance(ac, list) or not ac:
            errs.append(f'items[{i}].ac: непустой список')
        else:
            bad = sorted(set(ac) - ac_ids)
            if bad:
                errs.append(f'items[{i}].ac: неизвестные {", ".join(bad)}')
        if it.get('level') not in E['level']:
            errs.append(f'items[{i}].level: {it.get("level")!r} ∉ {E["level"]}')
        if it.get('layer') not in LAYERS:
            errs.append(f'items[{i}].layer: {it.get("layer")!r} ∉ {sorted(LAYERS)}')
        if it.get('platform') not in (None, '') and it.get('platform') not in PLATFORMS:
            errs.append(f'items[{i}].platform: {it.get("platform")!r}')
        if it.get('id') not in (None, '') and it.get('id') not in prev_ids:
            errs.append(f'items[{i}].id: {it.get("id")!r} — нет в прежнем плане (новый пункт → null)')
        bad_img = [p for p in it.get('visual_refs') or [] if p not in images]
        if bad_img:
            errs.append(f'items[{i}].visual_refs: нет в требовании {bad_img}')
    covered = {a for it in items if isinstance(it, dict) for a in it.get('ac') or []} | uncovered
    miss = sorted(set(group_ac) - covered)
    if miss:
        errs.append(f'AC сьюта без пункта плана: {", ".join(miss)}')
    return errs


def plan_items_for(m, lease, ctx, suite, group_ac, planned_so_far, prev_items, feedback, extra_errors=None):
    payload = {**ctx, 'suite': suite['suite'], 'focus': suite.get('focus'), 'suite_ac': group_ac,
               'other_suites': [s for s in ctx['_suites'] if s is not suite], 'planned_so_far': planned_so_far,
               'previous_items': prev_items, 'feedback': feedback}
    payload = {k: v for k, v in payload.items() if not k.startswith('_')}
    if extra_errors:
        payload['errors'] = extra_errors
    out, errs = ask_valid(m, lease, 'PLAN_ITEMS', payload, f'plan items {" / ".join(suite["suite"]) or "(папка фичи)"}',
                          lambda o: validate_items(o, group_ac, ctx['_ac_ids'], ctx['_prev_ids'], ctx['_images'], ctx['_uncovered']))
    if errs:
        raise GenerationError(f'план для сьюта {suite["suite"]}: ответ модели не прошёл проверку: ' + '; '.join(errs[:8]))
    return out


def plan_problems(items, ac_ids, uncovered):
    errs = []
    covered = {a for it in items for a in it['ac']} | uncovered
    miss = sorted(ac_ids - covered)
    if miss:
        errs.append(('AC без пункта плана и без причины в uncovered: ' + ', '.join(miss), set()))
    titles, goals, ids = {}, {}, {}
    for it in items:
        t = norm(it['title'])
        if t in titles:
            errs.append((f'одинаковый заголовок пунктов: «{it["title"]}»', {tuple(it['suite']), tuple(titles[t]['suite'])}))
        titles.setdefault(t, it)
        g = (norm(it['goal']), tuple(sorted(it['ac'])))
        if g in goals:
            errs.append((f'дубль пункта: та же цель и AC — «{it["title"]}» и «{goals[g]["title"]}»', {tuple(it['suite']), tuple(goals[g]['suite'])}))
        goals.setdefault(g, it)
        if it.get('id'):
            if it['id'] in ids:
                errs.append((f'ID {it["id"]} использован дважды', {tuple(it['suite']), tuple(ids[it['id']]['suite'])}))
            ids.setdefault(it['id'], it)
    return errs


def validate_consolidation(out, refs, platform=None):
    """Ответ PLAN_CONSOLIDATE: ссылки существуют, каждая в одном объединении, объединяются пункты одного suite и платформы."""
    merges = out.get('merges')
    if not isinstance(merges, list):
        return ['merges: нужен список (пустой, если объединять нечего)']
    errs, used = [], set()
    for i, mg in enumerate(merges, 1):
        if not isinstance(mg, dict):
            errs.append(f'merges[{i}]: объект')
            continue
        group = [mg.get('keep')] + (mg.get('absorb') if isinstance(mg.get('absorb'), list) else [None])
        if not mg.get('absorb'):
            errs.append(f'merges[{i}].absorb: непустой список ref')
        bad = [r for r in group if r not in refs]
        if bad:
            errs.append(f'merges[{i}]: неизвестные ref {bad}')
            continue
        again = [r for r in group if r in used]
        if again or len(set(group)) != len(group):
            errs.append(f'merges[{i}]: ref уже участвует в другом объединении {again or group}')
        used.update(group)
        if len({tuple(refs[r]['suite']) for r in group}) > 1:
            errs.append(f'merges[{i}]: пункты разных сьютов не объединяются')
        if len({refs[r].get('platform') or platform for r in group}) > 1:
            errs.append(f'merges[{i}]: пункты разных платформ не объединяются')
        for f in ('title', 'goal', 'initial_state', 'reason'):
            if not str(mg.get(f) or '').strip():
                errs.append(f'merges[{i}].{f}: обязательно')
        if mg.get('level') not in E['level']:
            errs.append(f'merges[{i}].level: {mg.get("level")!r} ∉ {E["level"]}')
        if mg.get('layer') not in LAYERS:
            errs.append(f'merges[{i}].layer: {mg.get("layer")!r} ∉ {sorted(LAYERS)}')
    return errs


def consolidate(m, lease, items, ctx, feature, feedback, ac_ids, unc_ids):
    """Проверка всего плана на избыточность (QA_AGENT_RULES «Case granularity»): один вызов PLAN_CONSOLIDATE объединяет
    пункты-варианты одного правила. Не блокирует план: при сбое или нарушении покрытия план остаётся без объединений.
    → (items, заметка для «Объединения» или None)."""
    if not G.get('plan_consolidate', True) or len(items) < 2:
        return items, None
    refs = {f'T-{n:03d}': it for n, it in enumerate(items, 1)}
    entries = [{'ref': r, **{k: it.get(k) for k in ('suite', 'title', 'ac', 'goal', 'initial_state', 'level', 'layer', 'platform')}}
               for r, it in refs.items()]
    hints = [{'refs': [a, b], 'signal': s} for a, b, s in redundancy.candidates(entries, feature.get('platform'))]
    payload = {'acceptance_criteria': ctx['acceptance_criteria'], 'feature': ctx['feature'], 'items': entries, 'candidates': hints,
               'feedback': feedback}
    out, errs = ask_valid(m, lease, 'PLAN_CONSOLIDATE', payload, 'plan consolidate', lambda o: validate_consolidation(o, refs, feature.get('platform')))
    if errs:
        return items, 'Проверка плана на избыточность не выполнена (ответ модели не прошёл проверку) — план без объединений.'
    merges = out['merges']
    if not merges:
        return items, None
    gone, lines = set(), []
    merged = {r: dict(it) for r, it in refs.items()}
    for mg in merges:
        group = [mg['keep']] + mg['absorb']
        base = merged[mg['keep']]
        base.update(title=mg['title'].strip(), goal=mg['goal'].strip(), initial_state=mg['initial_state'].strip(),
                    reason=mg['reason'].strip(), level=mg['level'], layer=mg['layer'],
                    ac=list(dict.fromkeys(a for r in group for a in refs[r]['ac'])),
                    visual_refs=sorted({v for r in group for v in refs[r].get('visual_refs') or []}),
                    id=next((refs[r]['id'] for r in group if refs[r].get('id')), None))
        gone.update(mg['absorb'])
        lines.append(f'Проверка плана: «{base["title"]}» ← ' + '; '.join(f'«{refs[r]["title"]}»' for r in group) + f' — {base["reason"]}')
    result = [merged[r] for r in refs if r not in gone]
    problems = plan_problems(result, ac_ids, unc_ids)
    if problems:
        return items, 'Объединения проверки плана отклонены (' + '; '.join(p[0] for p in problems[:3]) + ') — план без них.'
    note = '\n'.join(lines)
    if str(out.get('note') or '').strip():
        note += f'\nПроверка плана: {out["note"].strip()}'
    return result, note


def assign_ids(m, items, prev_plan, retired):
    prev = {it['id']: it for it in (prev_plan or {}).get('items') or []}
    prefix = m['key_prefix']
    # ключи не повторяются: прежний план, выведенные из плана, кейсы BA Update и текущего набора
    current = {str(c.get('key')) for c in load(PATHS['compact'], default={'cases': []}).get('cases') or []}
    taken_keys = {it['key'] for it in prev.values()} | set(retired) | gen.ba_created_keys() | current
    used_ids = {it['id'] for it in items if it.get('id')}
    for it in items:
        if it.get('id') and it['id'] in prev:
            it['key'] = prev[it['id']]['key']
            continue
        while True:
            m['item_counter'] = m.get('item_counter', 0) + 1
            pid = f'P-{m["item_counter"]:03d}'
            if pid not in prev and pid not in used_ids:
                break
        it['id'] = pid
        used_ids.add(pid)
        while True:
            m['key_counter'] = m.get('key_counter', 0) + 1
            key = f'{prefix}-{m["key_counter"]:03d}'
            if key not in taken_keys:
                break
        it['key'] = key
        taken_keys.add(key)
    return items


def cell(v):
    if isinstance(v, list):
        v = ', '.join(map(str, v))
    return str(v if v not in (None, '') else '—').replace('|', '\\|').replace('\n', ' ')


def render_plan_md(plan, sha):
    f = plan['feature']
    out = [f'# Test Case Plan — {f.get("work_item")} «{f.get("feature_tag")}»', '',
           f'Сгенерирован scripts/batch_gen.py; версия плана `{sha[:12]}`; пунктов: {len(plan["items"])}. '
           'Один пункт = один будущий кейс. Подтверждение — work/generation/approval.json.', '',
           '| # | ID | Key | Planned title | AC | Suite | Level | Layer | Platform | Initial state | Why a separate case |',
           '|---|---|---|---|---|---|---|---|---|---|---|']
    for n, it in enumerate(order_by_suite(plan['items']), 1):
        out.append('| ' + ' | '.join(cell(x) for x in (n, it['id'], it['key'], it['title'], it['ac'], ' / '.join(it['suite']) or '',
                                                       it['level'], it['layer'], it.get('platform') or f.get('platform'),
                                                       it['initial_state'], it['reason'])) + ' |')
    out += ['', '## Suite Structure Rationale', '', plan.get('suite_rationale') or '—', '', '## Объединения', '', plan.get('merges') or '—', '',
            '## Удалённые дубли', '', plan.get('removed_duplicates') or '—', '', '## Не покрыто', '']
    out += [f'- {u["id"]}: {u["reason"]}' for u in plan.get('uncovered') or []] or ['—']
    out += ['', '## Возможная избыточность', '',
            'Группы пунктов, которые могут быть вариантами одного правила (один кейс с наборами данных) или фрагментами одного '
            'сценария. Это сигнал для проверки, не ошибка: если объединение нужно — передайте замечание в --feedback.', '']
    by_key = {it['key']: it for it in plan['items']}
    ordered = order_by_suite(plan['items'])
    grp = redundancy.groups(redundancy.candidates([{'ref': it['key'], **it} for it in ordered], f.get('platform')),
                            [it['key'] for it in ordered])
    titles = {k: it['title'] for k, it in by_key.items()}
    out += [f'- {redundancy.describe(refs, sigs, titles)}' for refs, sigs in grp[:redundancy.R['max_listed']]] or ['—']
    if len(grp) > redundancy.R['max_listed']:
        out.append(f'- … и ещё {len(grp) - redundancy.R["max_listed"]} групп')
    return '\n'.join(out) + '\n'


def new_manifest(key_prefix):
    stamp = gen.now_iso().replace('-', '').replace(':', '').replace('T', '-')
    return {'schema': 1, 'job': JOB or 'legacy', 'run_id': f'G-{stamp}', 'state': 'planning', 'blocked_reason': None,
            'batch_size': gen.BATCH_SIZE, 'key_prefix': key_prefix, 'item_counter': 0, 'key_counter': 0, 'retired_keys': [],
            'attempt_counter': 0, 'batch_counter': 0, 'review_counter': 0, 'items': {}, 'batches': [],
            'assembly': {'status': 'none'}, 'review': {'status': 'none'}, 'usage': {'calls': 0}}


def cmd_plan(a):
    guard_not_imported()
    reg = gen.opt(PATHS['sources'])
    if reg is None:
        raise GenerationError('нет work/source_registry.json — сначала prepare.py')
    verdict, problems, _ = source_links.gate(reg)
    if verdict == 'BLOCKED':
        raise GenerationError('реестр источников BLOCKED: ' + '; '.join(problems[:5]))
    inputs, inputs_sha = gen.current_inputs()
    doc = ac_doc()
    ac_ids = {x['id'] for x in doc.get('items') or []}
    given_unc = {u.get('id') for u in doc.get('uncovered') or []}
    text = req_text()
    images = set(gen.image_refs(text))
    with gen.acquire('batch_driver', 'plan') as lease:
        prev_plan = gen.opt(gen.PLAN)
        m = gen.load_manifest()
        if m is None:
            if not a.key_prefix or not a.work_item or not a.suite_path:
                raise GenerationError('первый план требует --work-item, --suite-path и --key-prefix')
            m = new_manifest(a.key_prefix)
        old_f = (prev_plan or {}).get('feature') or {}
        feature = {'work_item': a.work_item or old_f.get('work_item'), 'suite_path': split_path(a.suite_path) if a.suite_path else old_f.get('suite_path'),
                   'project': a.project if a.project is not None else old_f.get('project', ''), 'key_prefix': m['key_prefix'],
                   'platform': a.platform or old_f.get('platform')}
        if not re.fullmatch(r'\d+', str(feature['work_item'] or '')):
            raise GenerationError('--work-item: ID User Story/Feature, только цифры')
        if not re.fullmatch(r'[A-Z][A-Z0-9]*(-[A-Z0-9]+)*', m['key_prefix']):
            raise GenerationError('--key-prefix: латиница в верхнем регистре, цифры и дефис (например IBT или COMP-MGR)')
        m.update(state='planning', blocked_reason=None)
        gen.save_manifest(m)
        gen.event('plan_started', run_id=m['run_id'], replan=bool(prev_plan))
        ctx = {'requirement': text, 'acceptance_criteria': ac_brief(doc), 'uncovered': doc.get('uncovered') or [],
               'requirements_review': rr_brief(), 'sources': sources_brief(),
               'feature': {k: feature[k] for k in ('work_item', 'suite_path', 'platform')}}
        prev_brief = None
        if prev_plan:
            prev_brief = {'suites': sorted({tuple(it['suite']) for it in prev_plan['items']}), 'items': [
                {k: it.get(k) for k in ('id', 'title', 'ac', 'suite', 'goal')} for it in prev_plan['items']]}
        payload = {**ctx, 'previous_plan': prev_brief, 'feedback': a.feedback}
        try:
            structure, errs = ask_valid(m, lease, 'PLAN_STRUCTURE', payload, 'plan structure',
                                        lambda o: validate_structure(o, ac_ids, given_unc, feature))
            if errs:
                raise GenerationError('структура плана не прошла проверку: ' + '; '.join(errs[:8]))
            feature['platform'] = feature['platform'] or structure['platform']
            feature['feature_tag'] = structure['feature_tag'].strip()
            uncovered = [u for u in structure.get('uncovered') or [] if isinstance(u, dict) and u.get('id') in ac_ids]
            unc_ids = {u['id'] for u in uncovered} | given_unc
            suites = [s for s in structure['suites']]
            ictx = {**ctx, '_suites': [{'suite': s['suite'], 'ac': s['ac'], 'focus': s.get('focus')} for s in suites], '_ac_ids': ac_ids,
                    '_prev_ids': {it['id'] for it in (prev_plan or {}).get('items') or []}, '_images': images, '_uncovered': unc_ids}
            ictx['feature']['platform'] = feature['platform']
            prev_items = (prev_plan or {}).get('items') or []

            def build(selected, planned, extra_errors=None):
                got, notes = {}, {'merges': [], 'removed_duplicates': []}
                for s in suites:
                    if selected is not None and tuple(s['suite']) not in selected:
                        continue
                    sref = next(x for x in ictx['_suites'] if x['suite'] == s['suite'])
                    mine = [{k: it.get(k) for k in ('id', 'title', 'ac', 'goal', 'initial_state', 'reason', 'level', 'layer')}
                            for it in prev_items if it['suite'] == s['suite']]
                    acs = list(dict.fromkeys(s['ac']))
                    rows = []
                    for g in range(0, len(acs), AC_PER_CALL):
                        out = plan_items_for(m, lease, ictx, sref, acs[g:g + AC_PER_CALL],
                                             planned + [{k: r[k] for k in ('title', 'ac', 'suite')} for r in rows], mine, a.feedback, extra_errors)
                        for it in out['items']:
                            rows.append({'id': it.get('id') or None, 'title': it['title'].strip(), 'ac': list(dict.fromkeys(it['ac'])),
                                         'suite': list(s['suite']), 'level': it['level'], 'layer': it['layer'],
                                         'platform': it.get('platform') or None, 'goal': it['goal'].strip(),
                                         'initial_state': it['initial_state'].strip(), 'reason': it['reason'].strip(),
                                         'visual_refs': sorted(set(it.get('visual_refs') or []))})
                        for k in notes:
                            if str(out.get(k) or '').strip():
                                notes[k].append(f'{" / ".join(s["suite"]) or "Папка фичи"}: {out[k].strip()}')
                    got[tuple(s['suite'])] = rows
                    planned = planned + [{k: r[k] for k in ('title', 'ac', 'suite')} for r in rows]
                return got, notes

            by_suite, notes = build(None, [])
            items = [it for s in suites for it in by_suite[tuple(s['suite'])]]
            problems = plan_problems(items, ac_ids, unc_ids)
            if problems:  # один раунд исправления затронутых сьютов
                bad = set().union(*[p[1] for p in problems]) or {tuple(s['suite']) for s in suites}
                keep = [it for it in items if tuple(it['suite']) not in bad]
                fixed, notes2 = build(bad, [{k: it[k] for k in ('title', 'ac', 'suite')} for it in keep], [p[0] for p in problems])
                by_suite.update(fixed)
                for k in notes:
                    notes[k] = [n for n in notes[k] if not any(n.startswith((' / '.join(b) or 'Папка фичи') + ':') for b in bad)] + notes2[k]
                items = [it for s in suites for it in by_suite[tuple(s['suite'])]]
                problems = plan_problems(items, ac_ids, unc_ids)
                if problems:
                    raise GenerationError('план не прошёл проверку: ' + '; '.join(p[0] for p in problems[:8]))
            items, c_note = consolidate(m, lease, items, ctx, feature, a.feedback, ac_ids, unc_ids)
            if c_note:
                notes['merges'].append(c_note)
        except (GenerationError, LeaseBusy) as e:
            m.update(state='failed', blocked_reason=f'plan: {e}')
            gen.save_manifest(m)
            raise
        prev_ids = {it['id']: it for it in prev_items}
        kept = {it['id'] for it in items if it.get('id')}
        m['retired_keys'] = sorted(set(m.get('retired_keys') or []) | {it['key'] for pid, it in prev_ids.items() if pid not in kept})
        items = assign_ids(m, items, prev_plan, m['retired_keys'])
        plan = {'schema': 1, 'run_id': m['run_id'], 'inputs_sha256': inputs_sha, 'created_at': gen.now_iso(), 'feature': feature,
                'suite_rationale': structure['suite_rationale'].strip(), 'merges': '\n'.join(notes['merges']),
                'removed_duplicates': '\n'.join(notes['removed_duplicates']), 'uncovered': uncovered,
                'items': [{k: it[k] for k in ('id', 'key', 'title', 'ac', 'suite', 'level', 'layer', 'platform', 'goal', 'initial_state',
                                             'reason', 'visual_refs')} for it in items]}
        sha = gen.plan_sha(plan)
        new_items = {}
        for it in plan['items']:
            h = gen.item_sha(it)
            old = (m.get('items') or {}).get(it['id']) or {}
            done = old.get('status') == 'done' and old.get('item_sha256') == h and batch_has(old.get('batch'), it['key'], h)
            new_items[it['id']] = {'item_sha256': h, 'key': it['key'], 'status': 'done' if done else 'pending',
                                   'batch': old.get('batch') if done else None}
        m.update(items=new_items, inputs=inputs, inputs_sha256=inputs_sha, plan_sha256=sha, state='plan_ready', blocked_reason=None)
        if m['assembly'].get('status') in ('assembled', 'replaced') and m['assembly'].get('plan_sha256') != sha:
            m['assembly']['status'] = 'outdated'
        save(gen.PLAN, plan)
        PATHS['compact'].parent.joinpath('test_plan.md').write_text(render_plan_md(plan, sha), encoding='utf-8')
        gen.save_manifest(m)
        gen.event('plan_ready', plan_sha256=sha, items=len(plan['items']))
    reused = sum(1 for x in new_items.values() if x['status'] == 'done')
    print(f'План готов: {len(plan["items"])} пунктов, сьютов {len({tuple(i["suite"]) for i in plan["items"]})}, не покрыто AC с причиной '
          f'{len(plan["uncovered"]) + len(given_unc)}' + (f'; без перегенерации останутся {reused} пунктов' if reused else '') + '.')
    print(f'Файл для QA: {rel(PATHS["compact"].parent / "test_plan.md")}. Подтверждение: batch_gen.py approve --via chat --quote "<ответ QA>"')
    return 0


def batch_has(batch_id, key, h):
    if not batch_id:
        return False
    doc = gen.opt(gen.GEN / 'batches' / f'{batch_id}.json')
    if not doc:
        return False
    return any(c.get('key') == key for c in doc.get('cases') or []) and any(
        v.get('key') == key and v.get('item_sha256') == h for v in (doc.get('items') or {}).values())


def cmd_approve(a):
    m = gen.load_manifest()
    plan = gen.opt(gen.PLAN)
    if not m or not plan:
        raise GenerationError('плана нет — выполните batch_gen.py plan')
    if m.get('state') not in ('plan_ready', 'approved', 'blocked'):
        raise GenerationError(f'план нельзя подтвердить в состоянии {m.get("state")}')
    _, cur = gen.current_inputs()
    if plan.get('inputs_sha256') != cur:
        raise GenerationError('требования, AC или источники изменились после построения плана — выполните batch_gen.py plan заново')
    if not (a.quote or '').strip():
        raise GenerationError('--quote: дословное сообщение пользователя с подтверждением (или с просьбой пройти полный пайплайн)')
    with gen.acquire('batch_driver', 'approve', heartbeat=False):
        appr = {'plan_sha256': gen.plan_sha(plan), 'inputs_sha256': cur, 'run_id': m['run_id'], 'via': a.via, 'quote': a.quote.strip(),
                'approved_by': 'QA', 'approved_at': gen.now_iso()}
        save(gen.APPROVAL, appr)
        m.update(state='approved', blocked_reason=None)
        gen.save_manifest(m)
        gen.event('plan_approved', via=a.via, plan_sha256=appr['plan_sha256'])
    print(f'План подтверждён ({a.via}). Генерация: batch_gen.py run')
    return 0


# ── Порции (§6.2, §8.1) ────────────────────────────────────────────────────────────────────────
def ordered_items(plan):
    return order_by_suite(plan['items'])


def form_batches(items):
    out, cur = [], []
    for it in items:
        if cur and (it['suite'] != cur[0]['suite'] or len(cur) >= gen.BATCH_SIZE):
            out.append(cur)
            cur = []
        cur.append(it)
    if cur:
        out.append(cur)
    return out


def check_cases(out, items, feature, doc, allow_extra_ac=True):
    """Проверки ОДНОЙ порции: структура, ожидаемые ключи, suite и AC пунктов, поля одного кейса (lint только по этим ключам).
    Покрытие AC и suite-lint набора здесь не проверяются — только при сборке."""
    import lint_cases
    errs = []
    cases = out.get('cases') if isinstance(out, dict) else None
    if not isinstance(cases, list) or not all(isinstance(c, dict) for c in cases):
        return ['cases: нужен список кейсов-объектов']
    want = {it['key']: it for it in items}
    got = [c.get('key') for c in cases]
    for k in sorted(set(got) - set(want)):
        errs.append(f'{k}: ключ не из этой порции')
    for k in sorted(set(want) - set(got)):
        errs.append(f'{k}: нет кейса для пункта {want[k]["id"]}')
    for k in sorted({k for k in got if got.count(k) > 1}):
        errs.append(f'{k}: кейс повторяется')
    if errs:
        return errs
    ac_ids = {x['id'] for x in doc.get('items') or []}
    tag = norm(feature.get('feature_tag'))
    for c in cases:
        it = want[c['key']]
        bad = sorted(set(c) & FORBIDDEN_CASE_FIELDS) + sorted(set(c) - set(qa_fix.COMPACT_FIELDS) - FORBIDDEN_CASE_FIELDS)
        if bad:
            errs.append(f'{c["key"]}: недопустимые поля {bad}')
        if list(c.get('suite') or []) != list(it['suite']):
            errs.append(f'{c["key"]}: suite {c.get("suite")} ≠ пункту плана {it["suite"]}')
        miss = sorted(set(it['ac']) - set(c.get('ac') or []))
        if miss:
            errs.append(f'{c["key"]}: нет AC пункта плана {", ".join(miss)}')
        unknown = sorted(set(c.get('ac') or []) - ac_ids)
        if unknown:
            errs.append(f'{c["key"]}: неизвестные AC {", ".join(unknown)}')
        if tag and tag not in {norm(t) for t in c.get('tags') or []}:
            errs.append(f'{c["key"]}: нет тега фичи «{feature.get("feature_tag")}» (один на весь набор)')
    if errs:
        return errs
    src = doc.get('source')
    text = (ROOT / src).read_text(encoding='utf-8') if src and (ROOT / src).exists() else ''
    compact = {'work_item': feature['work_item'], 'platform': feature['platform'], 'suite_path': feature['suite_path'], 'cases': cases}
    l_errs, _, _ = lint_cases.lint(compact, doc, text or ' ', None)
    prefixes = tuple(f'{k}:' for k in want)
    return [e for e in l_errs if e.startswith(prefixes) or e.startswith('Файл:')]


def process_batch(m, plan, items, lease, doc):
    """Одна порция с повтором и делением при повторной неудаче. → 'done' | 'blocked'; иначе GenerationError."""
    feature = plan['feature']
    m['batch_counter'] = m.get('batch_counter', 0) + 1
    b = {'id': gen.new_id('B', m['batch_counter']), 'suite': items[0]['suite'], 'items': [it['id'] for it in items],
         'status': 'running', 'attempts': [], 'file': None, 'sha256': None, 'error': None, 'updated_at': gen.now_iso()}
    m['batches'].append(b)
    gen.save_manifest(m)
    files, image_list, missing = {}, [], []
    for n, p in enumerate(sorted({p for it in items for p in it.get('visual_refs') or []}), 1):
        if not (ROOT / p).exists():
            missing.append(f'{p} (файл не найден)')
            continue
        name = f'{n:02d}_{Path(p).name}'
        files[name] = ROOT / p
        image_list.append({'file': name, 'source': p})
    if files and IMAGE_MODE != 'read_tool':
        missing += [f'{x["source"]} (передача изображений отключена: generation.image_mode={IMAGE_MODE})' for x in image_list]
    if missing:
        b.update(status='blocked', error='SOURCE_NOT_PASSED: ' + '; '.join(missing))
        for it in items:
            m['items'][it['id']]['status'] = 'blocked'
        gen.save_manifest(m)
        gen.event('batch_blocked', batch=b['id'], reason=b['error'])
        return 'blocked'
    accepted = [case_brief(c) for c in accepted_cases(m, plan).values()]
    payload = {'batch': b['id'], 'requirement': req_text(), 'acceptance_criteria': ac_brief(doc), 'feature': {k: feature.get(k) for k in (
        'work_item', 'platform', 'feature_tag', 'suite_path')}, 'items': items, 'plan': plan_brief(plan), 'accepted': accepted,
        'requirements_review': rr_brief(), 'sources': sources_brief()}
    if image_list:
        payload['images'] = image_list
    start = m.get('attempt_counter', 0)
    out, errs = ask_valid(m, lease, 'BATCH', payload, f'generate {b["id"]}', lambda o: check_cases(o, items, feature, doc),
                          files=files or None)
    b['attempts'] = [gen.new_id('A', i) for i in range(start + 1, m.get('attempt_counter', 0) + 1)]
    if errs:
        if len(items) > 1:
            b.update(status='failed', error='split: ' + '; '.join(errs[:5]))
            gen.save_manifest(m)
            gen.event('batch_split', batch=b['id'], errors=errs[:10])
            half = len(items) // 2
            r1 = process_batch(m, plan, items[:half], lease, doc)
            r2 = process_batch(m, plan, items[half:], lease, doc)
            return 'blocked' if 'blocked' in (r1, r2) else 'done'
        b.update(status='failed', error='; '.join(errs[:8]))
        gen.save_manifest(m)
        raise GenerationError(f'порция {b["id"]} ({items[0]["key"]}) не прошла проверку после повтора: ' + '; '.join(errs[:6]))
    cases = {c['key']: c for c in out['cases']}
    ordered = [cases[it['key']] for it in items]
    doc_b = {'batch': b['id'], 'run_id': m['run_id'], 'attempt': b['attempts'][-1] if b['attempts'] else None,
             'plan_sha256': m['plan_sha256'], 'items': {it['id']: {'item_sha256': m['items'][it['id']]['item_sha256'], 'key': it['key']}
                                                        for it in items},
             'cases': ordered, 'accepted_at': gen.now_iso(), 'sha256': gen.sha_obj(ordered)}
    path = gen.GEN / 'batches' / f'{b["id"]}.json'
    if path.exists():
        raise GenerationError(f'{rel(path)} уже существует — принятая порция не перезаписывается')
    save(path, doc_b)
    b.update(status='done', file=f'batches/{b["id"]}.json', sha256=doc_b['sha256'], error=None, updated_at=gen.now_iso())
    for it in items:
        m['items'][it['id']].update(status='done', batch=b['id'])
    gen.save_manifest(m)
    gen.event('batch_accepted', batch=b['id'], keys=[it['key'] for it in items])
    ACCEPTED[0] += 1
    hook(f'crash:after_accept:{ACCEPTED[0]}')
    return 'done'


def accepted_cases(m, plan):
    """key → кейс из принятых порций (только пункты в статусе done с совпадающим хэшем)."""
    out, cache = {}, {}
    for it in plan['items']:
        st = m['items'].get(it['id']) or {}
        if st.get('status') != 'done' or not st.get('batch'):
            continue
        doc = cache.setdefault(st['batch'], load(gen.GEN / 'batches' / f'{st["batch"]}.json', default={}))
        if (doc.get('items') or {}).get(it['id'], {}).get('item_sha256') != st.get('item_sha256'):
            st['status'] = 'pending'
            continue
        c = next((c for c in doc.get('cases') or [] if c.get('key') == it['key']), None)
        if c is None:
            st['status'] = 'pending'
            continue
        out[it['key']] = c
    return out


def generate(m, plan, lease):
    doc = ac_doc()
    accepted_cases(m, plan)  # пункты с потерянной/изменённой порцией → pending
    pending = [it for it in ordered_items(plan) if m['items'][it['id']]['status'] != 'done']
    if pending:
        m['state'] = 'generating'
        gen.save_manifest(m)
    blocked = False
    for items in form_batches(pending):
        if process_batch(m, plan, items, lease, doc) == 'blocked':
            blocked = True
    if blocked:
        reasons = [b['error'] for b in m['batches'] if b['status'] == 'blocked' and any(m['items'][i]['status'] == 'blocked' for i in b['items'])]
        m.update(state='blocked', blocked_reason='; '.join(dict.fromkeys(reasons)))
        gen.save_manifest(m)
        raise GenerationError('не все пункты сгенерированы — недоступен источник: ' + m['blocked_reason'])
    m['state'] = 'generated'
    gen.save_manifest(m)


# ── Сборка (§8.2) ──────────────────────────────────────────────────────────────────────────────
def compact_root(plan, cases):
    f = plan['feature']
    root = {'work_item': f['work_item'], 'platform': f['platform'], 'suite_path': f['suite_path']}
    if f.get('project'):
        root['project'] = f['project']
    return {**root, 'cases': cases}


def edited_keys(m, plan):
    cur = {c.get('key'): c for c in load(PATHS['compact'], default={'cases': []}).get('cases') or []}
    base = accepted_cases(m, plan)
    snap = gen.opt(gen.GEN / 'assembled_cases.json')
    if snap:
        base = {c['key']: c for c in snap.get('cases') or []}
    return sorted(k for k in set(cur) | set(base) if gen.canon(cur.get(k)) != gen.canon(base.get(k)))


def write_compact_checked(m, plan, cases, doc_new, what):
    """Временные файлы → полный lint → os.replace. Ошибка lint — ничего не заменяется."""
    work = PATHS['compact'].parent
    tmp_c, tmp_a = work / '.cases_compact.assembling.json', work / '.ac.assembling.json'
    save(tmp_c, compact_root(plan, cases))
    save(tmp_a, doc_new)
    try:
        res = run_lint(tmp_c, tmp_a)
        if res.get('errors'):
            raise GenerationError(f'{what}: полный lint набора — ERROR {len(res["errors"])}: ' + '; '.join(res['errors'][:8]))
        hook('crash:assembly_before_replace')
        os.replace(tmp_a, PATHS['ac'])
        os.replace(tmp_c, PATHS['compact'])
    finally:
        tmp_c.unlink(missing_ok=True)
        tmp_a.unlink(missing_ok=True)
    m['assembly'].update(driver_sha256=gen.sha_file(PATHS['compact']), status='replaced', plan_sha256=m['plan_sha256'], at=gen.now_iso())
    save(gen.GEN / 'assembled_cases.json', {'cases': cases})
    gen.save_manifest(m)
    return res


def rebuild_dashboard(m):
    code, out = script('build_qase.py')
    if code:
        raise GenerationError('build_qase.py: ' + out[-800:])
    script('lint_cases.py')  # обновить work/lint.md для QA (результат уже проверен)
    m['assembly'].update(status='assembled', compact_sha256=gen.sha_file(PATHS['compact']))
    gen.save_manifest(m)


def assemble(m, plan):
    a = m['assembly']
    cpath = PATHS['compact']
    if cpath.exists():
        cur = gen.sha_file(cpath)
        if not a.get('driver_sha256'):
            raise GenerationError('в рабочей папке уже есть набор кейсов (work/cases_compact.json), созданный не этой генерацией. '
                                  'Новый набор не заменяет его молча: batch_gen.py discard --archive и prepare.py, либо изменения через BA Update / Fix with AI')
        if cur != a['driver_sha256']:
            raise GenerationError('собранный набор изменён после сборки (правки QA, BA Update или Fix with AI): ' + ', '.join(edited_keys(m, plan)[:20])
                                  + '. Пересборка заблокирована, набор и правки сохранены. Изменения — через BA Update / Fix with AI; '
                                  'новая генерация — только после batch_gen.py discard --archive')
        if a.get('plan_sha256') == m['plan_sha256'] and a.get('status') in ('assembled', 'replaced'):
            if a['status'] == 'replaced':
                rebuild_dashboard(m)
            return
    removed = gen.removed_keys()
    acc = accepted_cases(m, plan)
    missing = [it['key'] for it in plan['items'] if it['key'] not in acc and it['key'] not in removed]
    if missing:
        raise GenerationError('сборка невозможна: нет кейсов для пунктов ' + ', '.join(missing[:20]))
    cases = order_by_suite([acc[it['key']] for it in plan['items'] if it['key'] in acc and it['key'] not in removed])
    errs = gen.plan_case_problems(plan, cases, removed=removed)
    if errs:
        raise GenerationError('сборка: ' + '; '.join(errs[:8]))
    doc = ac_doc()
    have = {u.get('id') for u in doc.get('uncovered') or []}
    doc_new = {**doc, 'uncovered': (doc.get('uncovered') or []) + [u for u in plan.get('uncovered') or [] if u['id'] not in have]}
    res = write_compact_checked(m, plan, cases, doc_new, 'сборка')
    rebuild_dashboard(m)
    save(gen.REPORT, {'at': gen.now_iso(), 'run_id': m['run_id'], 'plan_sha256': m['plan_sha256'], 'cases': len(cases),
                      'batches': len([b for b in m['batches'] if b['status'] == 'done']),
                      'split_batches': [b['id'] for b in m['batches'] if str(b.get('error') or '').startswith('split')],
                      'removed_by_qa': sorted(removed & {it['key'] for it in plan['items']}),
                      'lint': {'errors': 0, 'warnings': res.get('warnings') or []}, 'compact_sha256': m['assembly']['compact_sha256']})
    gen.event('assembled', cases=len(cases))


# ── Ревью (§9) ─────────────────────────────────────────────────────────────────────────────────
def validate_pass(out, keys):
    errs = []
    f = out.get('findings') if isinstance(out, dict) else None
    if not isinstance(f, dict):
        return ['findings: объект key → оценка']
    for k, v in f.items():
        if k not in keys:
            errs.append(f'findings.{k}: кейса нет в этом проходе')
        elif not isinstance(v, dict) or v.get('status') not in STATUS_RANK:
            errs.append(f'findings.{k}.status: PASS / NEEDS_FIX / NEEDS_CLARIFICATION')
    miss = sorted(set(keys) - set(f))
    if miss:
        errs.append('нет оценки для ' + ', '.join(miss))
    return errs


def review_pass(m, plan, lease, keys, cases, lint_res, label):
    by = {c['key']: c for c in cases}
    goal = {it['key']: it['goal'] for it in plan['items']}
    payload = {'requirement': req_text(), 'acceptance_criteria': ac_brief(), 'uncovered': ac_doc().get('uncovered') or [],
               'plan': plan_brief(plan), 'requirements_review': rr_brief(), 'sources': sources_brief(),
               'lint': {'errors': lint_res.get('errors') or [], 'warnings': (lint_res.get('warnings') or [])[:80]},
               'cases': [by[k] for k in keys], 'other_cases': [case_brief(c, goal.get(c['key'])) for c in cases if c['key'] not in keys]}
    out, errs = ask_valid(m, lease, 'REVIEW_PASS', payload, label, lambda o: validate_pass(o, keys))
    if errs:  # честная отметка: оценки нет — решать человеку
        out = {'findings': {k: {'status': 'NEEDS_CLARIFICATION', 'severity': 'medium', 'comment': 'ИИ-ревьюер не вернул проверяемую оценку: '
                                + '; '.join(errs[:3]), 'evidence': ''} for k in keys}}
    return out


def merge_findings(dst, key, v):
    cur = dst.get(key)
    v = {'status': v.get('status'), 'severity': v.get('severity') or 'medium', 'comment': str(v.get('comment') or '').strip(),
         'evidence': str(v.get('evidence') or '').strip()}
    if not cur:
        dst[key] = v
        return
    if STATUS_RANK[v['status']] > STATUS_RANK[cur['status']]:
        cur['status'], cur['severity'] = v['status'], v['severity']
    for f in ('comment', 'evidence'):
        parts = [p for p in (cur[f], v[f]) if p]
        cur[f] = ' · '.join(dict.fromkeys(parts))


def confirm_pairs(m, lease, pairs, cases):
    by = {c['key']: c for c in cases}
    results = []
    for n in range(0, len(pairs), PAIRS_PER_CALL):
        chunk = pairs[n:n + PAIRS_PER_CALL]
        payload = {'requirement': req_text(), 'acceptance_criteria': ac_brief(),
                   'pairs': [{**p, 'cases': [by[k] for k in p['keys']]} for p in chunk]}

        def val(o, chunk=chunk):
            r = o.get('results') if isinstance(o, dict) else None
            if not isinstance(r, list):
                return ['results: список']
            want = {frozenset(p['keys']) for p in chunk}
            got = {frozenset(x.get('keys') or []) for x in r if isinstance(x, dict) and x.get('verdict') in ('duplicate', 'conflict', 'distinct')}
            return [] if want <= got else ['нет вердикта для части пар']
        out, errs = ask_valid(m, lease, 'DUPLICATE_CHECK', payload, f'duplicate check {n // PAIRS_PER_CALL + 1}', val)
        if errs:
            results += [{'keys': p['keys'], 'verdict': 'unconfirmed', 'comment': f'{p["reason"]} (полное сравнение не выполнено: {errs[0]})'} for p in chunk]
        else:
            results += [x for x in out['results'] if isinstance(x, dict)]
    return results


def write_review(m, findings, extras, pair_results, cases, fix_note):
    order = [c['key'] for c in cases]
    counts = {s: sum(1 for k in order if findings.get(k, {}).get('status') == s) for s in STATUS_RANK}
    confirmed = [r for r in pair_results if r.get('verdict') in ('duplicate', 'conflict')]
    lines = ['# AI Review — полный набор', '', f'Сформирован scripts/batch_gen.py ({m["run_id"]}); проходов ревью: {len(m["review"].get("passes") or [])}. '
             'Это оценка ИИ, не решение QA.', '', '## Итог', '',
             f'PASS {counts["PASS"]} / NEEDS_FIX {counts["NEEDS_FIX"]} / NEEDS_CLARIFICATION {counts["NEEDS_CLARIFICATION"]}. '
             f'Кейсов {len(order)} — число определяется покрытием утверждённого плана ({len(order)} пунктов), общего лимита нет. '
             f'Кандидаты дублей/противоречий между сьютами: {len(pair_results)}, подтверждено полным сравнением: {len(confirmed)}.', '']
    if fix_note:
        lines += [fix_note, '']
    rows = [k for k in order if findings.get(k, {}).get('status') != 'PASS']
    lines += ['## Замечания', '']
    if rows:
        lines += ['| key | verdict | severity | evidence (Lxxx/AC) | concrete correction |', '|---|---|---|---|---|']
        lines += [f'| {k} | {findings[k]["status"]} | {findings[k]["severity"]} | {cell(findings[k]["evidence"])} | {cell(findings[k]["comment"])} |'
                  for k in rows]
    else:
        lines.append('замечаний нет')
    for title, key in (('Пропущенные сценарии', 'missing_scenarios'), ('Реестр расхождений', 'registry_notes'), ('Вопросы к аналитику', 'analyst_questions')):
        items = extras.get(key) or []
        lines += ['', f'## {title}', ''] + ([f'- {x}' for x in items] or ['замечаний нет'])
    lines += ['', 'PASS: ' + (', '.join(k for k in order if findings.get(k, {}).get('status') == 'PASS') or '—'), '']
    PATHS['review'].write_text('\n'.join(lines), encoding='utf-8')
    save(PATHS['work'] / 'ai_review.json', {k: {'status': findings[k]['status'], 'comment': findings[k]['comment'], 'evidence': findings[k]['evidence']}
                                           for k in order if k in findings})
    code, out = script('reviewer_to_dashboard.py')
    if code:
        raise GenerationError('reviewer_to_dashboard.py: ' + out[-500:])


def run_passes(m, plan, lease, cases, keys_subset, lint_res):
    r = m['review']
    csha = gen.sha_file(PATHS['compact'])
    subset = [c for c in cases if c['key'] in keys_subset]
    groups = [[c['key'] for c in g] for g in form_batches([{**c, 'suite': list(c.get('suite') or [])} for c in subset])] if gen.BATCH_SIZE == PASS_SIZE \
        else [[c['key'] for c in subset[i:i + PASS_SIZE]] for i in range(0, len(subset), PASS_SIZE)]
    results = []
    for keys in groups:
        done = next((p for p in r.get('pass_files') or [] if p['keys'] == keys and p['compact_sha256'] == csha), None)
        if done and (gen.GEN / 'review' / done['file']).exists():
            results.append(load(gen.GEN / 'review' / done['file'])['result'])
            continue
        m['review_counter'] = m.get('review_counter', 0) + 1
        rid = gen.new_id('R', m['review_counter'])
        out = review_pass(m, plan, lease, keys, cases, lint_res, f'review {rid}')
        save(gen.GEN / 'review' / f'{rid}.json', {'pass': rid, 'keys': keys, 'compact_sha256': csha, 'result': out})
        r.setdefault('pass_files', []).append({'id': rid, 'keys': keys, 'compact_sha256': csha, 'file': f'{rid}.json'})
        r.setdefault('passes', []).append(rid)
        gen.save_manifest(m)
        results.append(out)
    return results


def collect(results, cases, findings, extras):
    keys = {c['key'] for c in cases}
    pairs = {}
    for out in results:
        for k, v in (out.get('findings') or {}).items():
            if k in keys and isinstance(v, dict) and v.get('status') in STATUS_RANK:
                merge_findings(findings, k, v)
        for name in ('missing_scenarios', 'registry_notes', 'analyst_questions'):
            for x in out.get(name) or []:
                if str(x).strip() and norm(x) not in {norm(y) for y in extras.setdefault(name, [])}:
                    extras[name].append(str(x).strip())
        for kind in ('duplicate', 'conflict'):
            for p in out.get(f'{kind}_candidates') or []:
                ks = [k for k in (p.get('keys') or []) if k in keys] if isinstance(p, dict) else []
                if len(set(ks)) == 2:
                    pairs.setdefault((kind, frozenset(ks)), {'keys': sorted(set(ks)), 'kind': kind, 'reason': str(p.get('reason') or '')})
    return list(pairs.values())


def apply_pairs(findings, pair_results, order):
    pos = {k: i for i, k in enumerate(order)}
    for r in pair_results:
        if r.get('verdict') not in ('duplicate', 'conflict'):
            continue
        a, b = sorted(r['keys'], key=lambda k: pos.get(k, 0))
        text = (f'дубль {a}: ' if r['verdict'] == 'duplicate' else f'противоречие с {a}: ') + str(r.get('comment') or '')
        merge_findings(findings, b, {'status': 'NEEDS_FIX', 'severity': 'high', 'comment': text, 'evidence': f'{a} ↔ {b}'})
        if r['verdict'] == 'conflict':
            merge_findings(findings, a, {'status': 'NEEDS_FIX', 'severity': 'high', 'comment': f'противоречие с {b}: ' + str(r.get('comment') or ''),
                                         'evidence': f'{a} ↔ {b}'})


def fix_round(m, plan, lease, findings):
    doc = ac_doc()
    compact = load(PATHS['compact'])
    cases = compact['cases']
    by = {c['key']: c for c in cases}
    items = {it['key']: it for it in plan['items']}
    need = [c for c in cases if findings.get(c['key'], {}).get('status') == 'NEEDS_FIX' and c['key'] in items]
    fixed, unresolved, failed = {}, [], []
    for group in form_batches([{**c, 'suite': list(c.get('suite') or [])} for c in need]):
        keys = [c['key'] for c in group]
        its = [items[k] for k in keys]
        payload = {'cases': [by[k] for k in keys], 'findings': {k: findings[k] for k in keys}, 'items': its, 'requirement': req_text(),
                   'acceptance_criteria': ac_brief(doc), 'requirements_review': rr_brief()}
        out, errs = ask_valid(m, lease, 'BATCH_FIX', payload, f'fix {keys[0]}…', lambda o: check_cases(o, its, plan['feature'], doc))
        if errs:
            failed += keys
            continue
        for c in out['cases']:
            fixed[c['key']] = c
        unresolved += [u for u in out.get('unresolved') or [] if isinstance(u, dict)]
    note = ''
    if fixed:
        new_cases = [fixed.get(c['key'], c) for c in cases]
        try:
            write_compact_checked(m, plan, new_cases, doc, 'раунд исправлений')
            rebuild_dashboard(m)
        except GenerationError as e:
            failed += list(fixed)
            fixed = {}
            note = f'Раунд исправлений не применён (набор не изменён): {e}'
    if failed:
        note = (note + ' ' if note else '') + 'Не удалось исправить автоматически: ' + ', '.join(dict.fromkeys(failed)) + ' — решение за QA.'
    return sorted(fixed), note, unresolved


def review(m, plan, lease):
    r = m['review']
    csha = gen.sha_file(PATHS['compact'])
    if r.get('status') == 'done' and r.get('compact_sha256') == csha:
        return
    r['status'] = 'running'
    m['state'] = 'reviewing'
    gen.save_manifest(m)
    cases = load(PATHS['compact'])['cases']
    lint_res = run_lint(PATHS['compact'], PATHS['ac'])
    findings, extras = {}, {}
    pairs = collect(run_passes(m, plan, lease, cases, {c['key'] for c in cases}, lint_res), cases, findings, extras)
    pair_results = confirm_pairs(m, lease, pairs, cases) if pairs else []
    apply_pairs(findings, pair_results, [c['key'] for c in cases])
    fix_note = ''
    if r.get('fix_round', 0) < int((CONFIG.get('limits') or {}).get('max_fix_rounds', 1)) and any(v['status'] == 'NEEDS_FIX' for v in findings.values()):
        m['state'] = 'fixing'
        gen.save_manifest(m)
        changed, fix_note, unresolved = fix_round(m, plan, lease, findings)
        r['fix_round'] = r.get('fix_round', 0) + 1
        gen.save_manifest(m)
        if changed:
            cases = load(PATHS['compact'])['cases']
            lint_res = run_lint(PATHS['compact'], PATHS['ac'])
            refind = {}
            collect(run_passes(m, plan, lease, cases, set(changed), lint_res), cases, refind, extras)
            for k in changed:
                v = refind.get(k) or {'status': 'NEEDS_CLARIFICATION', 'severity': 'medium', 'comment': 'повторная проверка не выполнена', 'evidence': ''}
                if v['status'] == 'NEEDS_FIX':
                    v = {**v, 'status': 'NEEDS_CLARIFICATION', 'comment': 'После раунда исправлений: ' + v['comment']}
                findings[k] = v
            fix_note = (f'Раунд исправлений: изменено {len(changed)} ({", ".join(changed)}), повторно проверены только они. ' + fix_note).strip()
        for u in unresolved:
            k = u.get('key')
            if k in findings and findings[k]['status'] != 'PASS':
                merge_findings(findings, k, {'status': 'NEEDS_CLARIFICATION', 'comment': 'не исправлено: ' + str(u.get('reason') or ''), 'evidence': ''})
    write_review(m, findings, extras, pair_results, cases, fix_note)
    r.update(status='done', compact_sha256=gen.sha_file(PATHS['compact']), counts={s: sum(1 for v in findings.values() if v['status'] == s) for s in STATUS_RANK})
    gen.save_manifest(m)
    gen.event('reviewed', counts=r['counts'])


def cmd_run(a):
    guard_not_imported()
    m = gen.load_manifest()
    if not m:
        raise GenerationError('генерации нет — сначала batch_gen.py plan')
    with gen.acquire('batch_driver', 'run', run_id=m['run_id']) as lease:
        m = gen.load_manifest()
        prob = gen.approval_problem(m)
        if prob:
            m.update(state='blocked', blocked_reason='approval_stale: ' + prob)
            gen.save_manifest(m)
            raise GenerationError(prob)
        plan = load(gen.PLAN)
        for b in m['batches']:
            if b['status'] == 'running':
                b.update(status='failed', error='прервано: предыдущий запуск не завершился')
        if m['review'].get('status') == 'running':
            m['review']['status'] = 'failed'
        m['blocked_reason'] = None
        gen.save_manifest(m)
        try:
            generate(m, plan, lease)
            assemble(m, plan)
            m['state'] = 'assembled'
            gen.save_manifest(m)
            review(m, plan, lease)
            m.update(state='ready', blocked_reason=None)
            gen.save_manifest(m)
        except (GenerationError, LeaseBusy) as e:
            if m.get('state') != 'blocked':
                m.update(state='failed', blocked_reason=str(e)[:1000])
            gen.save_manifest(m)
            raise
    rep = load(gen.REPORT, default={})
    c = m['review'].get('counts') or {}
    print(f'Готово: {rep.get("cases")} кейсов в одном наборе ({len(plan["items"])} пунктов плана), порций {rep.get("batches")}; '
          f'lint ERROR 0, WARN {len((rep.get("lint") or {}).get("warnings") or [])}; ИИ-ревью PASS {c.get("PASS", 0)} / NEEDS_FIX {c.get("NEEDS_FIX", 0)} / '
          f'NEEDS_CLARIFICATION {c.get("NEEDS_CLARIFICATION", 0)}. Вызовов модели {m["usage"].get("calls")}.')
    print('Набор в Dashboard: решение по каждому кейсу принимает QA.')
    return 0


# ── Статус, аренда, сброс ──────────────────────────────────────────────────────────────────────
def status_dict():
    m = gen.load_manifest()
    if not m:
        return {'exists': False, 'lease': gen.lease_status()}
    items = m.get('items') or {}
    cnt = {s: sum(1 for v in items.values() if v['status'] == s) for s in ('done', 'pending', 'blocked')}
    try:
        appr = gen.approval_problem(m)
    except GenerationError as e:
        appr = str(e)
    return {'exists': True, 'run_id': m['run_id'], 'state': m['state'], 'blocked_reason': m.get('blocked_reason'),
            'items': {'total': len(items), **cnt}, 'batches': {s: sum(1 for b in m['batches'] if b['status'] == s)
                                                               for s in ('done', 'running', 'failed', 'blocked')},
            'approval_problem': appr, 'approval': gen.opt(gen.APPROVAL), 'assembly': m.get('assembly'),
            'review': {k: v for k, v in (m.get('review') or {}).items() if k != 'pass_files'}, 'usage': m.get('usage'),
            'lease': gen.lease_status()}


def cmd_status(a):
    s = status_dict()
    if a.json:
        print(json.dumps(s, ensure_ascii=False, indent=1))
        return 0
    if not s['exists']:
        print('Генерации порциями в этой рабочей папке нет.')
    else:
        i, b = s['items'], s['batches']
        print(f'{s["run_id"]}: {s["state"]}' + (f' — {s["blocked_reason"]}' if s.get('blocked_reason') else ''))
        print(f'Пункты плана: {i["done"]}/{i["total"]} готовы, ожидают {i["pending"]}, заблокированы {i["blocked"]}. '
              f'Порции: готово {b["done"]}, ошибка {b["failed"]}, заблокировано {b["blocked"]}.')
        print('Подтверждение плана: ' + (s['approval_problem'] or f'действительно ({s["approval"]["via"]}, {s["approval"]["approved_at"]})'))
    ls = s['lease']
    print('Аренда: ' + (ls['description'] + ('; можно снять: lease recover' if ls['recoverable'] else '') if ls['held'] else 'свободно'))
    return 0


def cmd_lease(a):
    if a.lease_cmd == 'status':
        st = gen.lease_status()
        print(json.dumps(st, ensure_ascii=False, indent=1))
        return 0
    print(gen.recover(force=a.force, quote=a.quote))
    return 0


def cmd_discard(a):
    if not a.archive:
        raise GenerationError('discard удаляет состояние генерации только вместе с архивом: добавьте --archive')
    if not gen.exists():
        print('Состояния генерации нет.')
        return 0
    with gen.acquire('batch_driver', 'discard', heartbeat=False):
        work = PATHS['work']
        stamp = gen.now_iso().replace(':', '').replace('-', '').replace('T', '_')
        dst = work.parent / 'work_archive' / f'{stamp}_discard'
        shutil.copytree(work, dst, ignore=shutil.ignore_patterns('lease.json', 'lease.lock'))
        for p in gen.GEN.iterdir():
            if p.name in ('lease.json', 'lease.lock'):
                continue
            shutil.rmtree(p) if p.is_dir() else p.unlink()
        gen.event('discarded', archive=rel(dst))
    print(f'Состояние генерации удалено, копия work/: {rel(dst)}. Набор кейсов (если был) не тронут; новая генерация — после prepare.py.')
    return 0


def main():
    ap = argparse.ArgumentParser(description='Генерация полного набора тест-кейсов порциями')
    sub = ap.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('plan')
    p.add_argument('--work-item')
    p.add_argument('--suite-path', help='папка фичи (рабочая), уровни через " / "')
    p.add_argument('--key-prefix')
    p.add_argument('--platform', choices=sorted(PLATFORMS))
    p.add_argument('--project')
    p.add_argument('--feedback', help='замечания QA к прежней версии плана')
    p = sub.add_parser('approve')
    p.add_argument('--via', choices=['chat', 'full_pipeline_request'], required=True)
    p.add_argument('--quote', required=True)
    sub.add_parser('run')
    p = sub.add_parser('status')
    p.add_argument('--json', action='store_true')
    p = sub.add_parser('lease')
    p.add_argument('lease_cmd', choices=['status', 'recover'])
    p.add_argument('--force', action='store_true')
    p.add_argument('--quote')
    p = sub.add_parser('discard')
    p.add_argument('--archive', action='store_true')
    a = ap.parse_args()
    fn = {'plan': cmd_plan, 'approve': cmd_approve, 'run': cmd_run, 'status': cmd_status, 'lease': cmd_lease, 'discard': cmd_discard}[a.cmd]
    try:
        sys.exit(fn(a))
    except LeaseBusy as e:
        print(f'ЗАНЯТО: {e}', file=sys.stderr)
        sys.exit(3)
    except GenerationError as e:
        print(f'ОСТАНОВЛЕНО: {e}', file=sys.stderr)
        sys.exit(2)


if __name__ == '__main__':
    main()
