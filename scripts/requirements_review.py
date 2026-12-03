#!/usr/bin/env python3
"""Validate and merge a Requirements Review run without generating test cases."""
from __future__ import annotations
import argparse, hashlib, json, os, re
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
JOB_ID_RE=re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]{0,79}')
TYPES={'discrepancy','missing_requirement','ambiguity','untestable_requirement','missing_scenario','scope_clarification','dependency','risk'}
SEVERITIES={'blocking','major','minor'}
AI_STATUSES={'new','reopened'}
HUMAN_FIELDS=('status','severity','blocks_development','decision','decided_by','decided_at','owner_roles')

def _norm_text(v):
    return re.sub(r'\s+',' ',str(v or '').lower()).strip()

def stable_fingerprint(x):
    """Semantic key of an issue. Anchored by sources/AC when the agent gives them; otherwise by the question text.
    Type/category alone are never enough: two different questions must not share a key (that merged them and lost one)."""
    supplied=str(x.get('fingerprint') or '').strip()
    if supplied:return supplied
    source_ids=sorted(str(s.get('source_id') or s.get('reference') or s.get('title') or '') for s in x.get('sources',[]) if isinstance(s,dict))
    reqs=sorted(map(str,x.get('affected_requirements') or []))
    anchors=[i for i in source_ids+reqs if i.strip()]
    basis='|'.join([str(x.get('type','')),str(x.get('category','')),','.join(source_ids),','.join(reqs)])
    if not anchors: basis+='|'+_norm_text(x.get('title') or x.get('question'))
    return hashlib.sha256(basis.encode()).hexdigest()[:24]

def validate(x):
    e=[]
    if x.get('type') not in TYPES:e.append('invalid type')
    if not str(x.get('question','')).strip():e.append('question is required')
    if x.get('severity') not in SEVERITIES:e.append('invalid severity')
    if x.get('status','new') not in AI_STATUSES:e.append('agent may set only new/reopened')
    if not isinstance(x.get('sources',[]),list):e.append('sources must be a list')
    return e

def merge(old_doc,new_doc):
    """Merge one agent run into the registry. Each old issue is matched at most once; unmatched old issues are kept
    (never auto-deleted); IDs stay unique; human fields of matched issues are preserved."""
    old_items=[x for x in old_doc.get('items',[]) if isinstance(x,dict)]
    by_fp={}
    for x in old_items: by_fp.setdefault(stable_fingerprint(x),[]).append(x)
    used_ids={str(x.get('id')) for x in old_items}; out=[]; matched=set(); run_fps=set(); out_ids=set()
    next_id=max([int(m.group(1)) for x in old_items if (m:=re.fullmatch(r'REQ-(\d+)',str(x.get('id',''))))] or [0])+1
    def new_id():
        nonlocal next_id
        while f'REQ-{next_id:03d}' in used_ids|out_ids:next_id+=1
        return f'REQ-{next_id:03d}'
    for raw in new_doc.get('items',[]):
        x=dict(raw);err=validate(x)
        if err:raise ValueError(f"{x.get('id') or x.get('question')}: {', '.join(err)}")
        fp=stable_fingerprint(x)
        if fp in run_fps:  # same anchors in one run, different question → separate issue
            fp=hashlib.sha256((fp+'|'+_norm_text(x.get('question'))).encode()).hexdigest()[:24]
            if fp in run_fps:raise ValueError(f"duplicate issue in one run: {x.get('question')}")
        run_fps.add(fp)
        prev=next((o for o in by_fp.get(fp,[]) if id(o) not in matched),None)
        if prev is not None:
            matched.add(id(prev))
            x={**prev,**x,'fingerprint':fp,'id':prev.get('id')}
            for f in HUMAN_FIELDS:
                if f in prev:x[f]=prev[f]
            x['history']=list(prev.get('history') or [])
        else:
            own=str(x.get('id') or '').strip()
            x['id']=own if own and own not in used_ids and own not in out_ids else new_id()
            x['fingerprint']=fp;x.setdefault('history',[])
        out_ids.add(str(x['id']));out.append(x)
    out.extend(x for x in old_items if id(x) not in matched)  # never auto-delete old issues
    return {'schema_version':2,'analysis':new_doc.get('analysis',old_doc.get('analysis',{})),'items':out}

def main():
    p=argparse.ArgumentParser(description='Merge Requirements Review results without test-case generation')
    p.add_argument('--input',required=True,type=Path,help='agent-produced JSON document')
    p.add_argument('--job',default=os.environ.get('QA_JOB') or None,help='feature workspace ID (or QA_JOB); omit for legacy work/')
    p.add_argument('--check',action='store_true',help='validate only; do not write')
    a=p.parse_args()
    if a.job and not JOB_ID_RE.fullmatch(a.job):p.error('invalid --job: letters, numbers, dot, underscore or dash')
    dest=(ROOT/'jobs'/a.job/'work' if a.job else ROOT/'work')/'discrepancies.json'
    incoming=json.loads(a.input.read_text(encoding='utf-8'));old=json.loads(dest.read_text(encoding='utf-8')) if dest.exists() else {'items':[]}
    result=merge(old,incoming)
    if not a.check:
        dest.parent.mkdir(parents=True,exist_ok=True);tmp=dest.with_suffix('.json.tmp');tmp.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8');tmp.replace(dest)
    print(f"OK: {len(result['items'])} requirements issues -> {dest.relative_to(ROOT)}" + (' (check only)' if a.check else ''))

if __name__=='__main__':main()
