"""Аренда (lease) данных рабочей папки — docs/BATCH_GENERATION_SPEC.md §5. Без зависимостей от _common: каталог генерации
передаётся явно, поэтому модуль используют и драйвер (scripts/generation.py), и Dashboard (review/server.py, несколько фич).

`<job>/work/generation/lease.json` — кто сейчас пишет файлы фичи. `lease.lock` + fcntl — только атомарность чтения-записи
lease.json; сам интервал работы защищает файл. Зависшая аренда автоматически не снимается (см. status / recover в generation.py).
"""
import contextlib
import datetime
import fcntl
import json
import os
import socket
import subprocess
import threading
import uuid
from pathlib import Path

DEFAULT_TTL_S = 120
DEFAULT_HEARTBEAT_S = 30.0


class LeaseBusy(Exception):
    """Данные фичи заняты другой операцией (текст — для пользователя)."""


def now_iso():
    return datetime.datetime.now().strftime('%Y-%m-%dT%H:%M:%S')


def _read(path):
    p = Path(path)
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None


def _write(path, value):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + '.tmp')
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')
    os.replace(tmp, p)


def lease_path(gen):
    return Path(gen) / 'lease.json'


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
    except (TypeError, ValueError, OverflowError):
        return None
    try:
        out = subprocess.run(['ps', '-o', 'lstart=', '-p', str(int(pid))], capture_output=True, text=True, timeout=10).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return 'unknown'
    return out or None


_ME = {}


def me():
    if 'start' not in _ME or _ME.get('pid') != os.getpid():
        _ME.update(pid=os.getpid(), start=proc_start(os.getpid()))
    return {'pid': os.getpid(), 'host': socket.gethostname(), 'process_started_at': _ME['start']}


@contextlib.contextmanager
def mutex(gen):
    Path(gen).mkdir(parents=True, exist_ok=True)
    with open(Path(gen) / 'lease.lock', 'a+') as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)


def info(gen):
    return _read(lease_path(gen))


def describe(lease):
    o = lease.get('owner') or {}
    return f'{o.get("kind")}: {lease.get("operation")} (pid {o.get("pid")}, с {lease.get("acquired_at")}, heartbeat {lease.get("heartbeat_at")})'


def owner_is_self_or_parent(lease):
    o = (lease or {}).get('owner') or {}
    return o.get('host') == socket.gethostname() and o.get('pid') in (os.getpid(), os.getppid())


def check_free(gen, action):
    """Для скриптов, пишущих файлы фичи: свободно, или аренду держит этот процесс / его родитель (драйвер или Dashboard
    запустили скрипт)."""
    cur = info(gen)
    if cur and not owner_is_self_or_parent(cur):
        raise LeaseBusy(f'{action}: данные фичи заняты — {describe(cur)}. Дождитесь окончания или см. batch_gen.py lease status')


def _age_s(ts):
    try:
        return (datetime.datetime.now() - datetime.datetime.strptime(ts, '%Y-%m-%dT%H:%M:%S')).total_seconds()
    except (TypeError, ValueError):
        return float('inf')


def status(gen, ttl_default=DEFAULT_TTL_S):
    cur = info(gen)
    if not cur:
        return {'held': False}
    o = cur.get('owner') or {}
    same_host = o.get('host') == socket.gethostname()
    owner_alive = same_host and o.get('process_started_at') is not None and proc_start(o.get('pid')) == o.get('process_started_at')
    child = cur.get('child_pid')
    child_alive = bool(child) and same_host and proc_start(child) is not None and proc_start(child) == cur.get('child_started_at')
    stale = _age_s(cur.get('heartbeat_at')) > float(cur.get('ttl_s') or ttl_default)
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


class Lease:
    def __init__(self, gen, data, heartbeat_s=DEFAULT_HEARTBEAT_S):
        self.gen = Path(gen)
        self.data = data
        self.id = data['lease_id']
        self.heartbeat_s = heartbeat_s
        self._stop = threading.Event()
        self._thread = None

    def update(self, **fields):
        with mutex(self.gen):
            cur = info(self.gen)
            if not cur or cur.get('lease_id') != self.id:
                raise LeaseBusy('аренда потеряна (снята через recover?) — операция остановлена')
            cur.update(fields)
            cur['heartbeat_at'] = now_iso()
            _write(lease_path(self.gen), cur)
            self.data = cur

    def start_heartbeat(self):
        def loop():
            while not self._stop.wait(self.heartbeat_s):
                try:
                    self.update()
                except Exception:
                    return
        self._thread = threading.Thread(target=loop, daemon=True)
        self._thread.start()

    def release(self):
        self._stop.set()
        with mutex(self.gen):
            cur = info(self.gen)
            if cur and cur.get('lease_id') == self.id:
                lease_path(self.gen).unlink(missing_ok=True)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.release()


def acquire(gen, kind, operation, run_id=None, heartbeat=True, ttl_s=DEFAULT_TTL_S, heartbeat_s=DEFAULT_HEARTBEAT_S, take_over=None):
    """Захват аренды. Занято → LeaseBusy с описанием владельца. take_over(lease_status) → True разрешает заменить чужую
    аренду (используется только Dashboard для СВОЕЙ аренды от прошлого процесса сервера, по тем же условиям, что recover)."""
    with mutex(gen):
        cur = info(gen)
        if cur:
            st = status(gen, ttl_s)
            if not (take_over and take_over(st)):
                raise LeaseBusy(f'операция уже выполняется — {describe(cur)}')
        data = {'lease_id': 'L-' + uuid.uuid4().hex[:12], 'owner': {'kind': kind, **me()}, 'operation': operation, 'run_id': run_id,
                'attempt_id': None, 'child_pid': None, 'child_started_at': None, 'acquired_at': now_iso(), 'heartbeat_at': now_iso(),
                'ttl_s': ttl_s}
        _write(lease_path(gen), data)
    lease = Lease(gen, data, heartbeat_s)
    if heartbeat:
        lease.start_heartbeat()
    return lease


def cli_hold(gen, action):
    """Аренда на время записи CLI-скрипта (build_qase.py, requirements_review.py, prepare.py) → контекстный менеджер.
    Захват — сразу (занято → LeaseBusy здесь, до записи). Если аренду держит родитель (драйвер генерации или Dashboard запустили
    скрипт) — скрипт работает под ней; иначе берётся своя аренда (kind cli)."""
    cur = info(gen)
    if cur and owner_is_self_or_parent(cur):
        return contextlib.nullcontext()
    return acquire(gen, 'cli', action)
