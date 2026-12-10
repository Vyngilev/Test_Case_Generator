#!/usr/bin/env python3
"""Вернуть из конспекта KB только секции '## ...', где встречаются все слова запроса.

Использование: python3 scripts/kb_extract.py knowledge/manager_kyc_psp.md "Sumsub" "Object of proof" [--max-chars 6000]
Нужен, чтобы агент не читал файл KB целиком (10–25k токенов).
"""
import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from shared_data import ensure as _ensure_shared  # noqa: E402  (knowledge/ общая для worktree)
_ensure_shared(Path(__file__).resolve().parents[1])


# Раздел «Изменения Wiki …», который добавляется в конспект при его обновлении.
UPDATE_HEAD = re.compile(r'## \d+\. Изменения Wiki')


def extract(path, terms, max_chars=6000):
    if not Path(path).is_file():
        kb = Path(__file__).resolve().parent.parent / 'knowledge'
        mods = sorted(x.stem for x in (kb / 'modules').glob('*.md')) if (kb / 'modules').is_dir() else []
        raise SystemExit(f'Нет файла конспекта {path}. ' + (f'Есть конспекты: {", ".join(mods)}.' if mods else
                         'Конспектов модулей нет: knowledge/ не подготовлена или конспекты не написаны. Подготовка: '
                         'python3 scripts/wiki_kb.py init && python3 scripts/wiki_kb.py sync; без конспектов ищите по сырым '
                         'страницам: python3 scripts/wiki_kb.py find <термины>. Не пропускайте сравнение с Wiki молча — '
                         'укажите в отчёте, что оно не выполнено.'))
    text = Path(path).read_text(encoding='utf-8')
    sections = re.split(r'(?m)^(?=## )', text)
    hits, updates = [], []
    match = lambda s: all(t.lower() in s.lower() for t in terms)
    for sec in sections:
        # Оглавление содержит все названия и совпадает с любым запросом.
        if not sec.startswith('## ') or sec.startswith('## Оглавление'):
            continue
        if UPDATE_HEAD.match(sec):
            # Раздел изменений Wiki важнее старых разделов: идёт первым и только с подходящими подразделами,
            # иначе при лимите --max-chars он, стоя в конце файла, не попадал в ответ.
            head, *subs = re.split(r'(?m)^(?=### )', sec)
            subs = [s.strip() for s in subs if match(s)]
            if subs:
                updates.append('\n\n'.join([head.strip()] + subs))
            continue
        if match(sec):
            hits.append(sec.strip())
    hits = updates + hits
    out, total = [], 0
    for h in hits:
        if total + len(h) > max_chars:
            if not out:
                # Секция больше лимита: вернуть её начало, а не пустой ответ.
                out.append(h[:max_chars] + '\n… секция обрезана по --max-chars.')
            out.append(f'… обрезано: ещё {len(hits) - len(out)} секц. Уточни запрос.')
            break
        out.append(h)
        total += len(h)
    return '\n\n'.join(out) if out else 'Совпадений нет.'


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('file')
    ap.add_argument('terms', nargs='+')
    ap.add_argument('--max-chars', type=int, default=6000)
    a = ap.parse_args()
    print(extract(a.file, a.terms, a.max_chars))
