#!/usr/bin/env python3
"""Вернуть из конспекта KB только секции '## ...', где встречаются все слова запроса.

Использование: python3 scripts/kb_extract.py knowledge/manager_kyc_psp.md "Sumsub" "Object of proof" [--max-chars 6000]
Нужен, чтобы агент не читал файл KB целиком (10–25k токенов).
"""
import argparse
import re
from pathlib import Path


def extract(path, terms, max_chars=6000):
    text = Path(path).read_text(encoding='utf-8')
    sections = re.split(r'(?m)^(?=## )', text)
    hits = []
    for sec in sections:
        # Оглавление содержит все названия и совпадает с любым запросом.
        if not sec.startswith('## ') or sec.startswith('## Оглавление'):
            continue
        low = sec.lower()
        if all(t.lower() in low for t in terms):
            hits.append(sec.strip())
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
