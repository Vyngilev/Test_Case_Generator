"""Один вызов локального Claude Code CLI (`claude -p`) для драйвера генерации. Поведение — как review/server.py `_claude_call`
(без MCP, без сохранения сессии, cwd — временный каталог без CLAUDE.md проекта), плюс:
  * `on_start(pid)` — драйвер записывает PID дочернего процесса в аренду (защита интервала вызова модели);
  * `files` — копии файлов (изображения) во временном каталоге; тогда модели доступен ТОЛЬКО инструмент Read в режиме
    --restricted (файловые инструменты ограничены этим каталогом). Чтение изображения в этой конфигурации проверено одним
    реальным вызовом 2026-12-06 на простом тестовом изображении (docs/BATCH_GENERATION_SPEC.md §14, P-14).
Тот же модуль использует review/server.py (перевод, BA Update, Fix with AI) — одна реализация вызова и учёта расхода.
"""
import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path


class CliError(RuntimeError):
    pass


def claude_bin():
    env = os.environ.get('QA_CLAUDE_BIN')
    if env:
        return env
    found = shutil.which('claude')
    if found:
        return found
    home = Path.home() / '.local/bin/claude'
    return str(home) if home.exists() else None


def call(system, instruction, payload, timeout, model, files=None, on_start=None, meta=None):
    exe = claude_bin()
    if not exe:
        raise CliError('Claude Code CLI (claude) not found. Install Claude Code or set QA_CLAUDE_BIN.')
    with tempfile.TemporaryDirectory(prefix='qa-gen-') as tmp:
        args = [exe, '-p', '--model', model, '--strict-mcp-config', '--no-session-persistence', '--output-format', 'json']
        if files:
            for rel_name, src in files.items():
                dst = Path(tmp) / rel_name
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dst)
            args += ['--restricted', '--tools', 'Read']
        else:
            args += ['--tools', '']
        args += ['--system-prompt', system, instruction]
        proc = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, cwd=tmp)
        if on_start:
            on_start(proc.pid)
        try:
            out, err = proc.communicate(json.dumps(payload, ensure_ascii=False), timeout=timeout)
        except subprocess.TimeoutExpired:  # без командной строки (в ней системный промпт) — понятная причина для QA
            proc.kill()
            proc.communicate()
            raise CliError(f'Claude Code CLI did not answer within {timeout} s (timeout). Nothing was changed by this call; try again later.') from None
        finally:
            if on_start:
                on_start(None)
    try:
        res = json.loads(out)
    except json.JSONDecodeError:
        raise CliError('Claude Code CLI failed: ' + ((err or out).strip()[-500:] or f'exit code {proc.returncode}')) from None
    if meta is not None:
        add_usage(meta, res)
    text = str(res.get('result') or '')
    if res.get('is_error') or proc.returncode:
        if re.search(r'authenticat|log ?in|oauth|api key', text, re.I):
            raise CliError('Claude Code CLI is not signed in (' + text[:200] + '). Open Terminal, run claude and sign in with /login, then try again.')
        raise CliError('Claude Code CLI error: ' + text[:500])
    return text


def add_usage(meta, res):
    """Число вызовов, токены и стоимость — только если CLI их вернул. usage — основная модель; modelUsage — все модели вызова
    (CLI добавляет вспомогательную), как и total_cost_usd: при наличии modelUsage считаем по нему."""
    meta['calls'] = meta.get('calls', 0) + 1
    u = res.get('usage') if isinstance(res.get('usage'), dict) else {}
    mu = [v for v in res['modelUsage'].values() if isinstance(v, dict)] if isinstance(res.get('modelUsage'), dict) else []
    if mu:
        pairs = (('input_tokens', 'inputTokens'), ('output_tokens', 'outputTokens'),
                 ('cache_read_input_tokens', 'cacheReadInputTokens'), ('cache_creation_input_tokens', 'cacheCreationInputTokens'))
        u = {k: sum(v[c] for v in mu if isinstance(v.get(c), (int, float))) for k, c in pairs
             if any(isinstance(v.get(c), (int, float)) for v in mu)}
    for k in ('input_tokens', 'output_tokens', 'cache_read_input_tokens', 'cache_creation_input_tokens'):
        if isinstance(u.get(k), (int, float)):
            meta.setdefault('usage', {})[k] = meta.get('usage', {}).get(k, 0) + u[k]
    if isinstance(res.get('total_cost_usd'), (int, float)):
        meta['cost_usd'] = round((meta.get('cost_usd') or 0) + res['total_cost_usd'], 6)


def json_object(text):
    """Первый JSON-объект ответа (допускается обёртка ```json). Невалидный/обрезанный — CliError (повод для повтора)."""
    m = re.search(r'\{.*\}', text or '', re.S)
    if not m:
        raise CliError('ответ модели не содержит JSON (возможно, обрезан): ' + (text or '')[:200])
    try:
        return json.loads(m.group(0))
    except json.JSONDecodeError as e:
        raise CliError(f'ответ модели — невалидный JSON ({e.msg}, возможно, обрезан)') from None
