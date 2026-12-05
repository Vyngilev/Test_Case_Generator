"""Состояние генерации большого набора порциями (docs/BATCH_GENERATION_SPEC.md §4–§5). Без LLM и без внешних зависимостей.

Каталог `<job>/work/generation/`: manifest.json (прогресс), plan.json, approval.json, lease.json (аренда), batches/, attempts/,
review/, assembly_report.json, events.jsonl. Пишет только scripts/batch_gen.py; остальные скрипты читают (lint, prepare) и
проверяют аренду. «Генерация есть» = есть manifest.json (сам каталог может существовать только ради lease.json).
"""
import contextlib
import datetime
import fcntl
import hashlib
import json
import os
import re
import socket
import subprocess
import threading
import time
import uuid
from pathlib import Path

from _common import CONFIG, PATHS, ROOT, load, save

GEN = PATHS['work'] / 'generation'
MANIFEST = GEN / 'manifest.json'
PLAN = GEN / 'plan.json'
APPROVAL = GEN / 'approval.json'
LEASE = GEN / 'lease.json'
LEASE_LOCK = GEN / 'lease.lock'
EVENTS = GEN / 'events.jsonl'
REPORT = GEN / 'assembly_report.json'

G = CONFIG.get('generation') or {}
LIMITS = CONFIG.get('limits') or {}
# Только размер ВНУТРЕННЕЙ порции генератора (не лимит фичи). Старое имя ключа — запасное.
BATCH_SIZE = int(LIMITS.get('batch_size') or LIMITS.get('max_cases_per_generator_call') or 15)
LEASE_TTL_S = int(G.get('lease_ttl_s', 120))
HEARTBEAT_S = float(G.get('heartbeat_s', 30))
CLOSED = set((CONFIG.get('requirements_review') or {}).get('closed_status_requires_decision') or ['resolved', 'accepted_risk', 'rejected'])
IMAGE_RE = re.compile(r'(requirements/[^\s`\'"()\[\]|<>]+?\.(?:png|jpe?g|webp|gif))', re.I)


class GenerationError(Exception):
    """Понятная пользователю причина остановки (без traceback)."""


class LeaseBusy(GenerationError):
    pass


def now_iso():
    return datetime.datetime.now().strftime('%Y-%m-%dT%H:%M:%S')


def canon(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(',', ':'))


def sha_obj(obj):
    return hashlib.sha256(canon(obj).encode('utf-8')).hexdigest()


def sha_file(path):
    p = Path(path)
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else None


def opt(path, default=None):
    """JSON-файл или default (у _common.load default=None означает «обязателен»)."""
    p = Path(path)
    return json.loads(p.read_text(encoding='utf-8')) if p.exists() else default


def exists():
    return MANIFEST.exists()


def load_manifest():
    return load(MANIFEST, default={}) or None


def save_manifest(m):
    m['updated_at'] = now_iso()
    save(MANIFEST, m)


def event(kind, **data):
    GEN.mkdir(parents=True, exist_ok=True)
    with open(EVENTS, 'a', encoding='utf-8') as f:
        f.write(json.dumps({'at': now_iso(), 'event': kind, **data}, ensure_ascii=False) + '\n')


def new_id(prefix, counter):
    return f'{prefix}-{counter:04d}'


# ── Хэши входных данных (§4.3) ────────────────────────────────────────────────────────────────
def ac_identity(ac_doc):
    """Хэш AC без `uncovered`: сборка дописывает туда причины из плана, это не меняет требования."""
    return {'source': (ac_doc or {}).get('source'), 'items': (ac_doc or {}).get('items') or []}


def image_refs(req_text):
    return sorted({m.group(1) for m in IMAGE_RE.finditer(req_text or '')})


def current_inputs():
    req = PATHS['req_numbered']
    if not req.exists():
        raise GenerationError(f'нет {req.relative_to(ROOT)} — сначала prepare.py')
    if not PATHS['ac'].exists():
        raise GenerationError(f'нет {PATHS["ac"].relative_to(ROOT)} — сначала этап анализа (ac.json)')
    text = req.read_text(encoding='utf-8')
    disc = load(PATHS['discrepancies'], default={'items': []})
    decisions = sorted(([str(x.get('id')), str(x.get('status')), canon(x.get('decision'))]
                        for x in disc.get('items') or [] if isinstance(x, dict) and x.get('decision')), key=lambda r: r[0])
    images = {p: sha_file(ROOT / p) for p in image_refs(text) if (ROOT / p).exists()}
    inputs = {
        'req_numbered': sha_file(req),
        'ac': sha_obj(ac_identity(load(PATHS['ac']))),
        'source_registry': sha_obj(load(PATHS['sources'], default={})),
        'decisions': sha_obj(decisions),
        'images': images,
    }
    return inputs, sha_obj(inputs)


def plan_sha(plan):
    return sha_obj({'items': plan.get('items') or [], 'suite_rationale': plan.get('suite_rationale') or '',
                    'uncovered': plan.get('uncovered') or [], 'feature': plan.get('feature') or {}})


def item_sha(item):
    return sha_obj({k: v for k, v in item.items() if k not in ('id', 'key')})


def approval_problem(manifest=None):
    """None — подтверждение действительно; иначе причина (§4.3)."""
    m = manifest or load_manifest()
    plan = opt(PLAN)
    if not m or not plan:
        return 'плана нет — выполните batch_gen.py plan'
    appr = opt(APPROVAL)
    if not appr:
        return 'план не подтверждён QA (batch_gen.py approve)'
    if appr.get('plan_sha256') != plan_sha(plan):
        return 'план изменён после подтверждения — нужно новое подтверждение'
    _, cur = current_inputs()
    if appr.get('inputs_sha256') != cur:
        return 'требования, AC, реестр источников, решения Requirements Review или изображения изменились после подтверждения — нужен новый план и подтверждение'
    return None


# ── План ↔ кейсы (lint и сборка, §8.2–§8.3) ──────────────────────────────────────────────────
def ba_created_keys():
    doc = load(PATHS['dashboard_draft'].parents[1] / 'ba_updates.json', default={'updates': []})
    return {str(c.get('key')) for u in doc.get('updates') or [] for c in u.get('created') or [] if c.get('key')}


def removed_keys():
    doc = load(PATHS['dashboard_draft'].parents[1] / 'removed_cases.json', default={'cases': []})
    return {str(x.get('key')) for x in doc.get('cases') or [] if isinstance(x, dict) and x.get('key')}


def plan_case_problems(plan, cases, extra_ok=frozenset(), removed=frozenset()):
    """ERROR-список: каждый пункт плана ↔ ровно один кейс (ключ, suite, AC ⊇ пункта); нет кейсов вне плана."""
    errs = []
    by_key = {}
    for c in cases:
        by_key.setdefault(str(c.get('key')), []).append(c)
    planned = set()
    for it in plan.get('items') or []:
        k = it['key']
        planned.add(k)
        got = by_key.get(k) or []
        if not got:
            if k not in removed:
                errs.append(f'{it["id"]} ({k}): пункт плана без кейса')
            continue
        if len(got) > 1:
            errs.append(f'{k}: {len(got)} кейса с одним ключом')
        c = got[0]
        if list(c.get('suite') or []) != list(it.get('suite') or []):
            errs.append(f'{k}: suite {c.get("suite") or []} ≠ плану {it.get("suite") or []}')
        miss = sorted(set(it.get('ac') or []) - set(c.get('ac') or []))
        if miss:
            errs.append(f'{k}: нет AC пункта плана {", ".join(miss)}')
    for k in sorted(set(by_key) - planned - set(extra_ok)):
        errs.append(f'{k}: кейс вне утверждённого плана')
    return errs


# ── Аренда (§5) ──────────────────────────────────────────────────────────────────────────────
def proc_start(pid):
    """Время запуска процесса (строка ps) или None, если процесса нет. Отличает живой процесс от переиспользованного PID."""
    if not pid:
        return None
    try:
        os.kill(int(pid), 0)
    except ProcessLookupError:
        return None
    except PermissionError:
        pass
    try:
        out = subprocess.run(['ps', '-o', 'lstart=', '-p', str(int(pid))], capture_output=True, text=True, timeout=10).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return 'unknown'
    return out or None


def _me():
    return {'pid': os.getpid(), 'host': socket.gethostname(), 'process_started_at': proc_start(os.getpid())}


@contextlib.contextmanager
def _mutex():
    """Короткая блокировка только на чтение-запись lease.json (атомарность захвата). Интервал работы защищает сам файл."""
    GEN.mkdir(parents=True, exist_ok=True)
    with open(LEASE_LOCK, 'a+') as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)


def lease_info():
    return opt(LEASE)


def describe(lease):
    o = lease.get('owner') or {}
    return f'{o.get("kind")}: {lease.get("operation")} (pid {o.get("pid")}, с {lease.get("acquired_at")}, heartbeat {lease.get("heartbeat_at")})'


def owner_is_self_or_parent(lease):
    o = (lease or {}).get('owner') or {}
    return o.get('host') == socket.gethostname() and o.get('pid') in (os.getpid(), os.getppid())


def check_free(action):
    """Для скриптов, пишущих файлы job: свободно, или аренду держит этот процесс / его родитель (драйвер запустил скрипт)."""
    cur = lease_info()
    if cur and not owner_is_self_or_parent(cur):
        raise LeaseBusy(f'{action}: данные фичи заняты — {describe(cur)}. Дождитесь окончания или см. batch_gen.py lease status')


class Lease:
    def __init__(self, data):
        self.data = data
        self.id = data['lease_id']
        self._stop = threading.Event()
        self._thread = None

    def update(self, **fields):
        with _mutex():
            cur = lease_info()
            if not cur or cur.get('lease_id') != self.id:
                raise LeaseBusy('аренда потеряна (снята через recover?) — операция остановлена')
            cur.update(fields)
            cur['heartbeat_at'] = now_iso()
            save(LEASE, cur)
            self.data = cur

    def start_heartbeat(self):
        def loop():
            while not self._stop.wait(HEARTBEAT_S):
                try:
                    self.update()
                except Exception:
                    return
        self._thread = threading.Thread(target=loop, daemon=True)
        self._thread.start()

    def release(self):
        self._stop.set()
        with _mutex():
            cur = lease_info()
            if cur and cur.get('lease_id') == self.id:
                LEASE.unlink(missing_ok=True)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.release()


def acquire(kind, operation, run_id=None, heartbeat=True):
    with _mutex():
        cur = lease_info()
        if cur:
            raise LeaseBusy(f'операция уже выполняется — {describe(cur)}')
        data = {'lease_id': 'L-' + uuid.uuid4().hex[:12], 'owner': {'kind': kind, **_me()}, 'operation': operation, 'run_id': run_id,
                'attempt_id': None, 'child_pid': None, 'child_started_at': None, 'acquired_at': now_iso(), 'heartbeat_at': now_iso(),
                'ttl_s': LEASE_TTL_S}
        save(LEASE, data)
    lease = Lease(data)
    if heartbeat:
        lease.start_heartbeat()
    return lease


def _age_s(ts):
    try:
        return (datetime.datetime.now() - datetime.datetime.strptime(ts, '%Y-%m-%dT%H:%M:%S')).total_seconds()
    except (TypeError, ValueError):
        return float('inf')


def lease_status():
    cur = lease_info()
    if not cur:
        return {'held': False}
    o = cur.get('owner') or {}
    same_host = o.get('host') == socket.gethostname()
    owner_alive = same_host and proc_start(o.get('pid')) == o.get('process_started_at') and o.get('process_started_at') is not None
    child = cur.get('child_pid')
    child_alive = bool(child) and same_host and proc_start(child) is not None and proc_start(child) == cur.get('child_started_at')
    stale = _age_s(cur.get('heartbeat_at')) > float(cur.get('ttl_s') or LEASE_TTL_S)
    blockers = []
    if not same_host:
        blockers.append(f'аренда взята на другом компьютере ({o.get("host")})')
    if owner_alive:
        blockers.append(f'процесс владельца (pid {o.get("pid")}) работает')
    if child_alive:
        blockers.append(f'вызов модели (pid {child}) ещё выполняется')
    if not stale:
        blockers.append(f'heartbeat свежий ({cur.get("heartbeat_at")}, ttl {cur.get("ttl_s")} с)')
    return {'held': True, 'lease': cur, 'description': describe(cur), 'owner_alive': owner_alive, 'child_alive': child_alive,
            'heartbeat_stale': stale, 'recoverable': not blockers, 'blockers': blockers}


def recover(force=False, quote=None):
    """Явное снятие зависшей аренды. Без --force — только если владелец и дочерний вызов модели не работают и heartbeat устарел."""
    with _mutex():
        st = lease_status()
        if not st['held']:
            return 'аренды нет'
        if not st['recoverable']:
            if not force:
                raise GenerationError('аренду снять нельзя: ' + '; '.join(st['blockers']))
            if not (quote or '').strip():
                raise GenerationError('--force требует --quote с подтверждением QA')
        cur = st['lease']
        att = cur.get('attempt_id')
        if att:
            res = GEN / 'attempts' / att / 'result.json'
            if not res.exists():
                save(res, {'status': 'abandoned', 'errors': ['аренда снята через recover'], 'finished_at': now_iso()})
        m = load_manifest()
        if m:
            for b in m.get('batches') or []:
                if b.get('status') == 'running':
                    b['status'] = 'failed'
                    b['error'] = 'прервано: аренда снята через recover'
            if m.get('review', {}).get('status') == 'running':
                m['review']['status'] = 'failed'
            save_manifest(m)
        event('lease_recovered', lease=cur, forced=bool(force and not st['recoverable']), quote=quote)
        LEASE.unlink(missing_ok=True)
        return 'аренда снята: ' + describe(cur)
