#!/usr/bin/env python3
"""Conservative translation QA: structural parity and protected tokens, not a substitute for semantic human/AI review."""
import re
from _common import PATHS, load

src=load(PATHS['translate_in']); out=load(PATHS['translate_out']); issues=[]
if set(src)!=set(out): issues.append('Case IDs differ between source and translation')
for key, original in src.items():
    translated=out.get(key,{})
    if not isinstance(translated,dict): issues.append(f'{key}: missing case'); continue
    for field in ('title','description'):
        if not str(translated.get(field,'')).strip(): issues.append(f'{key}: empty {field}')
    for field in ('preconditions','postconditions'):  # необязательные: пусто ↔ пусто
        if bool(str(original.get(field) or '').strip())!=bool(str(translated.get(field) or '').strip()): issues.append(f'{key}: {field} added or removed')
    a=original.get('steps',[]);b=translated.get('steps',[])
    if len(a)!=len(b): issues.append(f'{key}: steps count changed');continue
    for i,(s,t) in enumerate(zip(a,b),1):
        if len(t)!=3: issues.append(f'{key} step {i}: expected 3 fields');continue
        if not str(t[0]).strip(): issues.append(f'{key} step {i}: empty action')
        if bool(str(s[2]).strip())!=bool(str(t[2]).strip()): issues.append(f'{key} step {i}: expected result was added or removed')
    def flatten(c): return '\n'.join([str(c.get(f,'')) for f in ('title','description','preconditions','postconditions')]+[str(x) for step in c.get('steps',[]) for x in step])
    # Numbers and technical identifiers should remain unchanged; inspect differences before merge.
    nums=lambda t:sorted(re.findall(r'(?<![\w])\d+(?:[.,]\d+)?(?![\w])',t))
    if nums(flatten(original))!=nums(flatten(translated)): issues.append(f'{key}: numeric values differ — verify manually')
print('Translation quality:', 'PASS (structural/number checks only)' if not issues else '\n'.join(issues))
raise SystemExit(bool(issues))
