#!/usr/bin/env python3
"""Import structured AI review JSON to Dashboard; do not confuse AI verdict with human approval.
Input: work/ai_review.json: {"CASE-KEY":{"status":"PASS|NEEDS_FIX|NEEDS_CLARIFICATION","comment":"...","evidence":"..."}}
"""
from _common import PATHS,load,save
src=PATHS['work']/'ai_review.json';data=load(src)
if not isinstance(data,dict): raise SystemExit('AI review must be object keyed by case_key')
allowed={'PASS','NEEDS_FIX','NEEDS_CLARIFICATION'}
for key,entry in data.items():
    if not isinstance(entry,dict) or entry.get('status') not in allowed:raise SystemExit(f'Invalid AI review: {key}')
save(PATHS['work'].parent/'output/ai_reviews.json',data)
print(f'Imported {len(data)} AI review records; no human decisions modified')
