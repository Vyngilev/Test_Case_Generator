#!/usr/bin/env python3
"""Validate and merge a Requirements Review run without generating test cases."""
from __future__ import annotations
import argparse, hashlib, json, os, re, sys, time
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from shared_data import ensure as _ensure_shared  # noqa: E402  (одно место данных для worktree)
_ensure_shared(ROOT)
JOB_ID_RE=re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]{0,79}')
TYPES={'discrepancy','missing_requirement','ambiguity','untestable_requirement','missing_scenario','scope_clarification','dependency','risk'}
SEVERITIES={'blocking','major','minor'}
AI_STATUSES={'new','reopened'}
CLOSED_STATUSES={'resolved','accepted_risk','rejected'}
# Human-owned fields: an agent run never overwrites them (BA Resolution: decision, decision_ref, version, test update state).
HUMAN_FIELDS=('status','severity','blocks_development','decision','decided_by','decided_at','owner_roles',
              'decision_ref','decision_version','test_update','needs_reconfirmation')
DECISION_FIELDS=('decision','decided_by','decided_at','decision_ref','decision_version','test_update','needs_reconfirmation')
# Requirements Review quality (QA_AGENT_RULES.md): read from qa_config.json directly — _common would consume --job.
_RULES=json.loads((ROOT/'qa_config.json').read_text(encoding='utf-8')).get('discrepancy_rules',{})
NEW_TYPES=set(_RULES.get('new_issue_types') or ['discrepancy','missing_requirement','ambiguity','untestable_requirement'])
NOT_REQUIREMENT=[re.compile(x,re.I) for x in _RULES.get('not_requirement_patterns',[])]
MIN_WORDS=int(_RULES.get('question_min_words',6))
ID_TOKEN=re.compile(r'\b(?:[A-Z]{1,6}\d*-\d+(?:-AC-\d+)?|AC-?\d+|vs)\b',re.I)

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

def _evidence(src):
    return str(src.get('quote') or '').strip() or str(src.get('visual_description') or '').strip()

def quality_problems(x):
    """Checkable part of «Requirements Review quality»: concrete title, a plain-language question to BA,
    no test-organization / test-case questions, verbatim quote OR labeled design description per source,
    conflicting values taken from that evidence, enough sources. Shared by the merge (errors) and lint (warnings)."""
    p=[];title=str(x.get('title') or '').strip();question=str(x.get('question') or '').strip()
    if not title:p.append('title is required: name the concrete problem')
    elif _norm_text(title)==_norm_text(question):p.append('title must be a short problem name, not the question')
    if question and len(re.findall(r'[A-Za-zА-Яа-яЁё]{2,}',ID_TOKEN.sub(' ',question)))<MIN_WORDS:
        p.append('question must be a plain-language sentence ready to send to BA, not a list of IDs')
    for rx in NOT_REQUIREMENT:
        m=rx.search(title+' '+question)
        if m:
            p.append(f'not a requirements question ("{m.group(0)}"): test data, reproduction, environments, DevOps and test-case remarks stay in test-case open_questions');break
    sources=x.get('sources') if isinstance(x.get('sources'),list) else []
    evidenced=referenced=0
    for j,src in enumerate(sources,1):
        if not isinstance(src,dict):continue
        quote=str(src.get('quote') or '').strip();visual=str(src.get('visual_description') or '').strip()
        if quote and visual:p.append(f'source {j}: give quote (verbatim) or visual_description (design description), not both')
        if quote or visual:evidenced+=1
        if any(str(src.get(k) or '').strip() for k in ('reference','url','source_id','title')):referenced+=1
        vals=src.get('values')
        if vals is None:continue
        if not isinstance(vals,list) or not all(isinstance(v,str) and v.strip() for v in vals):
            p.append(f'source {j}: values must be a list of non-empty strings');continue
        for v in vals:
            if _norm_text(v) not in _norm_text(_evidence(src)):p.append(f'source {j}: value "{v}" is not in its quote/visual_description')
    if x.get('type')=='discrepancy':
        if evidenced<2:p.append(f'discrepancy needs ≥2 sources with quote or visual_description (now {evidenced})')
    elif referenced<1:p.append('at least one source with reference/url/title is required')
    return p

def validate(x):
    """Validation of one incoming agent item (a new run). Old registry records are not re-validated here."""
    e=[]
    if x.get('type') not in TYPES:e.append('invalid type')
    elif x.get('type') not in NEW_TYPES:e.append(f"type {x.get('type')} is kept only for old records; use {', '.join(sorted(NEW_TYPES))}")
    if not str(x.get('question','')).strip():e.append('question is required')
    if x.get('severity') not in SEVERITIES:e.append('invalid severity')
    if x.get('status','new') not in AI_STATUSES:e.append('agent may set only new/reopened')
    if not isinstance(x.get('sources',[]),list):e.append('sources must be a list')
    else:e+=quality_problems(x)
    return e

def _content_text(v):
    """Content only: case, punctuation, quote marks, markdown and whitespace do not count as a requirement change."""
    return re.sub(r'[\W_]+',' ',str(v or '').lower()).strip()

def evidence_signature(x):
    """What the sources say (not how the question is worded or formatted): a change after a decision needs reconfirmation.
    content_hash is not used: a re-saved page with the same text must not reopen an agreed decision."""
    return sorted((str(s.get('source_id') or s.get('reference') or s.get('title') or ''),_content_text(_evidence(s)))
                  for s in x.get('sources') or [] if isinstance(s,dict))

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
    # All rejected items at once, so the agent fixes the run in one round.
    bad=[f"{r.get('id') or r.get('title') or r.get('question')}: {'; '.join(e)}" for r in new_doc.get('items',[]) if (e:=validate({k:v for k,v in r.items() if k not in DECISION_FIELDS}))]
    if bad:raise ValueError('Requirements Review run rejected (QA_AGENT_RULES.md → «Requirements Review quality»):\n - '+'\n - '.join(bad))
    for raw in new_doc.get('items',[]):
        x={k:v for k,v in raw.items() if k not in DECISION_FIELDS}  # only a human records a decision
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
            # An agreed issue is not reopened by a new run. If its sources now say something else, flag it; the decision stays.
            if prev.get('status') in CLOSED_STATUSES and evidence_signature(prev)!=evidence_signature(x):
                x['needs_reconfirmation']=True
                x['history'].append({'at':time.strftime('%Y-%m-%dT%H:%M:%S'),'source':'agent','changes':{'sources':{'from':prev.get('sources'),'to':x.get('sources')}},
                                     'note':'Sources changed after the decision — reconfirm with BA; the decision is still in force'})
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
    try:result=merge(old,incoming)
    except ValueError as e:raise SystemExit(f'ERROR: {e}')
    if not a.check:
        # аренда данных фичи (docs/BATCH_GENERATION_SPEC.md §5): не писать одновременно с драйвером генерации / Dashboard
        import sys;sys.path.insert(0,str(Path(__file__).resolve().parent));import gen_lease
        try:lease=gen_lease.cli_hold(dest.parent/'generation','requirements_review.py')
        except gen_lease.LeaseBusy as e:raise SystemExit(f'BUSY: {e}')
        with lease:
            dest.parent.mkdir(parents=True,exist_ok=True);tmp=dest.with_suffix('.json.tmp');tmp.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8');tmp.replace(dest)
    print(f"OK: {len(result['items'])} requirements issues -> {dest.relative_to(ROOT)}" + (' (check only)' if a.check else ''))

if __name__=='__main__':main()
