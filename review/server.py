#!/usr/bin/env python3
"""Local-only review dashboard. Writes to Qase only via «Import to Qase» after an explicit confirmation (QASE_API_TOKEN); translation runs the local Claude Code CLI.

v2: статусы ревью хранятся по case_key (стабильно при перегенерации/перестановке кейсов),
наружу отдаются по индексу — index.html не меняется по API.
"""
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path
import json, copy, os, re, shutil, sys, threading, webbrowser, hashlib, time
ROOT=Path(__file__).resolve().parents[1]
JOBS_ROOT=ROOT/'jobs'
JOBS_INDEX=JOBS_ROOT/'index.json'
ACTIVE_JOB_FILE=JOBS_ROOT/'active.json'
JOB_ID_RE=re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]{0,79}')
ACTIVE_JOB='legacy'
DRAFT=STATE=APPROVED=QASE_JSON=EXPORT_META=SESSION=DISCREPANCIES=AI_REVIEWS=AC_DOC=None
# Qase JSON (готов к ручному импорту) и метаданные экспорта: отпечаток данных, по которому определяется устаревание.
# Сессия ревью: несохранённые черновики (автосохранение из Dashboard) и состояние «перерыв».
# Не влияет на решения QA (review_state.json) и на cases.json, пока QA не сохранит правку.
# Нормализованный реестр расхождений, который формируется на этапе Requirements Analysis.
# Файл необязателен: старые пакеты продолжают работать через open_questions кейсов и ac.json.
HTML=Path(__file__).with_name('index.html')
# Статика Dashboard: только файлы из whitelist (без обхода каталогов).
STATIC_DIR=Path(__file__).with_name('static')
STATIC={'app.css':'text/css; charset=utf-8','app.js':'application/javascript; charset=utf-8','logic.js':'application/javascript; charset=utf-8'}

def job_base(job):
    return ROOT if job=='legacy' else JOBS_ROOT/job

def set_active_job(job, persist=True):
    """Point all mutable review files at one feature workspace."""
    global ACTIVE_JOB,DRAFT,STATE,APPROVED,QASE_JSON,EXPORT_META,SESSION,DISCREPANCIES,AI_REVIEWS,AC_DOC
    if job!='legacy' and not JOB_ID_RE.fullmatch(str(job or '')): raise ValueError('Invalid feature ID')
    base=job_base(job)
    if job!='legacy' and not base.is_dir(): raise ValueError('Feature workspace not found')
    ACTIVE_JOB=job
    DRAFT=base/'output/draft/cases.json';STATE=base/'output/review_state.json'
    APPROVED=base/'output/approved/approved_cases.json';QASE_JSON=base/'output/approved/qase_approved_ru.json'
    EXPORT_META=base/'output/approved/export_meta.json';SESSION=base/'output/review_session.json'
    DISCREPANCIES=base/'work/discrepancies.json';AI_REVIEWS=base/'output/ai_reviews.json';AC_DOC=base/'work/ac.json'
    if persist: write(ACTIVE_JOB_FILE,{'job':job})

def job_summary(base,draft):
    state=load(base/'output/review_state.json',{'reviews':{}});rv=state.get('reviews',{})
    counts={'approved':0,'needs_fix':0,'pending':0}
    in_qase=0
    for i,c in enumerate(draft.get('cases',[])):
        st=effective_review(c,rv.get(ckey(c,i),{})).get('status','pending')
        counts[st if st in counts else 'pending']+=1
        if c.get('id') is not None or c.get('qase_id') is not None or str(c.get('case_key','')).startswith('QASE-'): in_qase+=1
    em=load(base/'output/approved/export_meta.json',{})
    qase=base/'output/approved/qase_approved_ru.json'
    export='ready' if em.get('valid') and qase.exists() and em.get('fingerprint')==export_fingerprint(draft,state) else ('stale' if em else 'none')
    # Ссылка на папку фичи в Qase (после импорта из Dashboard) — для кнопки на странице Features.
    qi=load(base/'output/approved/qase_import.json',{})
    url=qi.get('feature_suite_url') if qi.get('cases') and str(qi.get('feature_suite_url','')).startswith('https://') else None
    qase={'url':url,'count':len(qi.get('cases') or {}),'path':' / '.join(x for x in (qi.get('project_title'),'Feature Testing — In Progress',qi.get('feature_title')) if x)} if url else None
    return {**counts,'in_qase':in_qase,'export':export,'qase':qase}

def jobs_data():
    meta=load(JOBS_INDEX,{'jobs':{}}).get('jobs',{})
    legacy=load(ROOT/'output/draft/cases.json',{'project':'','cases':[]})
    legacy_title=legacy.get('project') or next(iter(legacy.get('suite_path') or []),'') or 'Legacy workspace'
    rows=[{'id':'legacy','title':legacy_title,'legacy':True,'cases':len(legacy.get('cases',[])),**job_summary(ROOT,legacy)}]
    jobs=[]
    if JOBS_ROOT.exists():
        for p in JOBS_ROOT.iterdir():
            if p.is_dir() and JOB_ID_RE.fullmatch(p.name):
                d=load(p/'output/draft/cases.json',{'cases':[]})
                m=meta.get(p.name) or {}
                title=m.get('title') or d.get('project') or next(iter(d.get('suite_path') or []),'') or p.name
                created=m.get('created_at') or time.strftime('%Y-%m-%dT%H:%M:%S',time.localtime(p.stat().st_mtime))
                jobs.append({'id':p.name,'title':title,'created_at':created,'cases':len(d.get('cases',[])),**job_summary(p,d)})
    # Новые фичи сверху (created_at из jobs/index.json, иначе время папки); legacy — самая старая, в конце списка.
    jobs.sort(key=lambda r:(r['created_at'],r['id']),reverse=True)
    return jobs+rows

def create_job(job,title):
    if not JOB_ID_RE.fullmatch(str(job or '')) or job=='legacy': raise ValueError('Feature ID: letters, numbers, dot, underscore or dash')
    base=JOBS_ROOT/job
    if base.exists(): raise ValueError('Feature workspace already exists')
    (base/'work').mkdir(parents=True);(base/'output/draft').mkdir(parents=True);(base/'output/approved').mkdir(parents=True)
    title=str(title or job).strip()[:120] or job
    write(base/'output/draft/cases.json',{'project':title,'suite_path':[title],'cases':[]})
    write(base/'output/review_state.json',{'reviews':{}});write(base/'work/discrepancies.json',{'items':[]})
    idx=load(JOBS_INDEX,{'jobs':{}});idx.setdefault('jobs',{})[job]={'title':title,'created_at':now_iso()};write(JOBS_INDEX,idx)
    set_active_job(job);return {'id':job,'title':title}

def delete_job(job):
    """Remove a feature workspace from the Dashboard. Nothing is erased: jobs/<ID>/ is moved to
    jobs/_trash/<ID>-<timestamp>/ (not listed: the name does not match JOB_ID_RE) and can be restored by moving it back.
    The legacy workspace (root work/ + output/) is never deleted here."""
    job=str(job or '').strip()
    if job=='legacy': raise ValueError('The legacy workspace cannot be deleted')
    if not JOB_ID_RE.fullmatch(job): raise ValueError('Invalid feature ID')
    base=JOBS_ROOT/job
    if not base.is_dir(): raise ValueError('Feature workspace not found')
    trash=JOBS_ROOT/'_trash'/f"{job}-{time.strftime('%Y%m%d_%H%M%S')}"
    trash.parent.mkdir(parents=True,exist_ok=True)
    shutil.move(str(base),str(trash))
    idx=load(JOBS_INDEX,{'jobs':{}})
    if job in idx.get('jobs',{}): idx['jobs'].pop(job);write(JOBS_INDEX,idx)
    if ACTIVE_JOB==job: set_active_job('legacy')
    return trash

# --- Состояние сервера и авто-остановка по бездействию ---
# QA_REVIEW_IDLE_MIN — минут бездействия до остановки (0 = никогда); за WARN_BEFORE_S до остановки
# Dashboard показывает предупреждение с кнопкой «Продлить». Фоновый опрос статуса активностью не считается,
# активность — действия пользователя (ввод, клики, сохранение, решения).
IDLE_TIMEOUT_S=max(0,int(float(os.environ.get('QA_REVIEW_IDLE_MIN','30'))*60))
WARN_BEFORE_S=300
STARTED_AT=time.time()
_activity={'last':time.time(),'warned':False}
_lock=threading.Lock()
_restart={'requested':False}
# Режим ожидания («Stop server» из Dashboard): ревью остановлено, API данных отвечает 503, но процесс жив и
# принимает /api/start — поэтому в Dashboard работает кнопка «Start server». Данные уже сохранены до остановки.
# В ожидании действия пользователя не продлевают работу: по истечении таймера бездействия процесс завершается.
_standby={'on':False,'since':None}
STANDBY_ALLOWED_POST=('/api/ping','/api/start','/api/restart','/api/shutdown','/api/stop')

def touch():
    with _lock: _activity['last']=time.time(); _activity['warned']=False

def remaining():
    if not IDLE_TIMEOUT_S: return None
    with _lock: return max(0,int(IDLE_TIMEOUT_S-(time.time()-_activity['last'])))

def server_status(port):
    r=remaining()
    return {'ok':True,'url':f'http://127.0.0.1:{port}','started_at':int(STARTED_AT),'uptime_s':int(time.time()-STARTED_AT),
            'idle_timeout_s':IDLE_TIMEOUT_S,'remaining_s':r,'warn_before_s':WARN_BEFORE_S,'warning':r is not None and r<=WARN_BEFORE_S,
            'standby':_standby['on'],'start_cmd':f'cd {ROOT} && python3 review/server.py'}

def watchdog(httpd):
    while True:
        time.sleep(1)
        r=remaining()
        if r is None: return
        if r<=WARN_BEFORE_S and not _activity['warned'] and not _standby['on']:
            _activity['warned']=True
            print(f'⚠ Нет активности: сервер остановится через {r//60}:{r%60:02d}. Действие в Dashboard продлит работу.',flush=True)
        if r<=0:
            print('■ Сервер остановлен из-за бездействия. '+drafts_note()+' Запуск заново: python3 review/server.py',flush=True)
            httpd.shutdown(); return

def load(path,default):
    try: return json.loads(path.read_text(encoding='utf-8'))
    except FileNotFoundError: return copy.deepcopy(default)

def write(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    temp=path.with_suffix(path.suffix+'.tmp')
    temp.write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf-8')
    temp.replace(path)

def load_session():
    s=load(SESSION,{'drafts':{},'session':{}})
    s.setdefault('drafts',{}); s.setdefault('session',{})
    return s

def drafts_note():
    n=len(load_session()['drafts'])
    return f'Несохранённые черновики ({n}) сохранены в {SESSION.relative_to(ROOT)} и восстановятся при следующем запуске.' if n else 'Несохранённых черновиков нет.'

def drop_draft(key):
    s=load_session()
    if s['drafts'].pop(key,None) is not None: write(SESSION,s)

def now_iso(): return time.strftime('%Y-%m-%dT%H:%M:%S')

REQ_TYPES={'discrepancy','missing_requirement','ambiguity','untestable_requirement','missing_scenario','scope_clarification','dependency','risk'}
REQ_SEVERITIES={'blocking','major','minor'}
REQ_STATUSES={'new','confirmed','in_discussion','resolved','accepted_risk','rejected','reopened'}
REQ_OWNERS={'BA','PO','Designer','DEV','QA'}

def upgrade_requirement_issue(issue):
    """Schema v1 record (kind/summary/owner) → v2 fields, so QA can save a decision on it from Dashboard.
    The original v1 type label is kept in legacy_type; nothing else is dropped."""
    if not isinstance(issue,dict) or (issue.get('type') in REQ_TYPES and str(issue.get('question','')).strip()): return issue
    x=copy.deepcopy(issue)
    if not str(x.get('question','')).strip(): x['question']=str(x.get('summary') or x.get('description') or x.get('issue') or '').strip()
    if x.get('type') not in REQ_TYPES:
        if x.get('type'): x['legacy_type']=x['type']
        x['type']={'conflict':'discrepancy','missing':'missing_requirement'}.get(x.get('kind'),'ambiguity')
    if 'owner_roles' not in x: x['owner_roles']=[x['owner']] if x.get('owner') in REQ_OWNERS else []
    if 'affected_requirements' not in x and isinstance(x.get('requirements'),list): x['affected_requirements']=x['requirements']
    return x

def validate_requirement_issue(issue):
    """Validate human-editable fields without rejecting legacy agent records."""
    if not isinstance(issue,dict): return ['Issue must be an object']
    errors=[]
    if not str(issue.get('id','')).strip(): errors.append('ID is required')
    if issue.get('type') not in REQ_TYPES: errors.append('Invalid issue type')
    if not str(issue.get('question','')).strip(): errors.append('Question is required')
    if issue.get('severity') not in REQ_SEVERITIES: errors.append('Invalid severity')
    if issue.get('status') not in REQ_STATUSES: errors.append('Invalid status')
    owners=issue.get('owner_roles',[])
    if not isinstance(owners,list) or any(x not in REQ_OWNERS for x in owners): errors.append('Invalid owner role')
    if not isinstance(issue.get('sources',[]),list): errors.append('Sources must be a list')
    decision=issue.get('decision')
    has_decision=isinstance(decision,str) and bool(decision.strip())
    if issue.get('status')=='resolved' and not has_decision: errors.append('Resolved requires a decision')
    if issue.get('status')=='accepted_risk' and not has_decision: errors.append('Accepted Risk requires rationale and confirmation')
    if issue.get('status')=='rejected' and not has_decision: errors.append('Rejected requires a reason')
    return errors

def save_requirement_issue(issue):
    doc=load(DISCREPANCIES,{'schema_version':2,'items':[]})
    if not isinstance(doc,dict): doc={'schema_version':2,'items':[]}
    items=doc.setdefault('items',[]); issue=copy.deepcopy(issue); issue['id']=str(issue['id']).strip()
    now=now_iso(); pos=next((i for i,x in enumerate(items) if isinstance(x,dict) and str(x.get('id'))==issue['id']),None)
    old=items[pos] if pos is not None else {}
    issue['first_seen_at']=old.get('first_seen_at') or issue.get('first_seen_at') or now
    issue['last_seen_at']=issue.get('last_seen_at') or now
    history=list(old.get('history') or issue.get('history') or [])
    changed={k:{'from':old.get(k),'to':issue.get(k)} for k in ('severity','blocks_development','status','owner_roles','decision') if old.get(k)!=issue.get(k)}
    if changed: history.append({'at':now,'source':'qa','changes':changed})
    issue['history']=history[-100:]
    if pos is None: items.append(issue)
    else: items[pos]={**old,**issue}
    doc['schema_version']=max(2,int(doc.get('schema_version') or 1));write(DISCREPANCIES,doc)
    return issue

# Restore the last selected feature. A missing/deleted workspace safely falls back to legacy data.
_initial_job=os.environ.get('QA_JOB') or load(ACTIVE_JOB_FILE,{}).get('job','legacy')
try: set_active_job(_initial_job,persist=False)
except ValueError: set_active_job('legacy',persist=False)

def ckey(c,i):
    return str(c.get('case_key') or i)

def case_fingerprint(case):
    """Human approval is valid only for the exact reviewed case content."""
    content = {k:v for k,v in case.items() if k not in ('case_key','ai_review','reviewer_notes')}
    return hashlib.sha256(json.dumps(content,sort_keys=True,ensure_ascii=False).encode()).hexdigest()

LEGACY_EDITED_COMMENT = 'Edited — needs review'  # старый автотекст; теперь вместо него флаг edited

def effective_review(case, record):
    if record.get('comment') == LEGACY_EDITED_COMMENT:
        record = {**record, 'comment': '', 'edited': True}
    if record.get('status') == 'approved' and record.get('fingerprint') != case_fingerprint(case):
        return {'status':'pending','comment':'Содержание изменилось: требуется повторное утверждение'}
    return record

def reviews_by_index(draft,state):
    by_key=state.get('reviews',{})
    return {str(i):effective_review(c,by_key[ckey(c,i)]) for i,c in enumerate(draft.get('cases',[])) if ckey(c,i) in by_key}

def review_fields():
    """Справочник полей Qase для редактора Dashboard (qa_config.json): списки значений, теги уровня/слоя, Case Kind.
    Только чтение; значения кейса не меняет."""
    cfg=load(ROOT/'qa_config.json',{})
    return {'options':cfg.get('review_fields',{}),
            'level_tags':{k:v.get('tag') for k,v in cfg.get('level_rules',{}).items()},
            'layer_tags':cfg.get('layer_tags',{}),
            'case_kind':next((f for f in cfg.get('qase_defaults',{}).get('custom_fields',[]) if f.get('title')=='Case Kind'),None),
            'platform':cfg.get('platform_field'),
            'area_tags':cfg.get('area_tags',[])}

def valid_case(c):
    errors=[]
    # preconditions / postconditions — необязательные поля
    for f in ('title','description','priority','source_ref'):
        if not isinstance(c.get(f),str) or not c[f].strip(): errors.append(f'Missing {f}')
    if c.get('steps_type')!='classic': errors.append('steps_type must be classic')
    if not isinstance(c.get('steps'),list) or not c['steps']: errors.append('Missing steps')
    else:
        for i,s in enumerate(c['steps'],1):
            if not isinstance(s,dict) or not isinstance(s.get('action'),str) or not s['action'].strip(): errors.append(f'Step {i}: missing action')
        # Правило: expected_result может быть пустым у навигационных шагов, но в кейсе нужен хотя бы один.
        if not any(isinstance(s,dict) and str(s.get('expected_result') or '').strip() for s in c['steps']): errors.append('No expected result in any step')
    return errors

DISPUTED_MARKERS=('NEEDS_CLARIFICATION','CONFLICT','противореч')
# ID требования с префиксом истории (US46000-AC-01, BA45957-AC-3) или без него (AC-1).
# Раньше использовалось r'AC-\d+', из-за чего 'US46000-AC-01' превращался в 'AC-01' и не совпадал с ac.json (0/N покрытия).
AC_ID_RE=re.compile(r'(?<![A-Za-z0-9-])(?:[A-Z]+\d+-)?AC-\d+')
STORY_RE=re.compile(r'^([A-Z]+)(\d+)-AC-')

def ac_refs(source_ref):
    return list(dict.fromkeys(AC_ID_RE.findall(str(source_ref or ''))))

def story_of(aid):
    m=STORY_RE.match(str(aid or ''))
    return f'{m.group(1)}-{m.group(2)}' if m else ''

def coverage(draft,ai_reviews,reviews=None):
    """Requirements Coverage (read-only): AC из work/ac.json × source_ref кейсов.
    Покрытие считается только по связям AC → кейс (Generated) и AC → effective-approved кейс (Approved).
    Вердикт AI Reviewer и конфликты — отдельные признаки (attention / conflict), из покрытия не вычитаются.
    Трассировка в данных кейсов не меняется. Ключи covered/disputed/uncovered сохранены для совместимости."""
    reviews=reviews or {}
    ac_doc=load(AC_DOC,{'items':[],'uncovered':[]})
    reasons={u.get('id'):str(u.get('reason','')) for u in ac_doc.get('uncovered',[]) if isinstance(u,dict)}
    linked={}
    for i,c in enumerate(draft.get('cases',[])):
        for aid in ac_refs(c.get('source_ref')):
            linked.setdefault(aid,[]).append({'index':i,'key':ckey(c,i),'title':c.get('title',''),
                'ai_status':(ai_reviews.get(ckey(c,i)) or {}).get('status'),
                'review_status':(reviews.get(str(i)) or {}).get('status','pending')})
    items=[];groups={'covered':[],'disputed':[],'uncovered':[]}
    for item in ac_doc.get('items',[]):
        aid=item.get('id');cases=linked.get(aid,[]);reason=reasons.get(aid,'')
        conflict=not cases and any(m.lower() in reason.lower() for m in DISPUTED_MARKERS)
        status='covered' if cases else 'conflict' if conflict else 'not_covered'
        attention=[f"{x['key']} — AI {x['ai_status']}" for x in cases if x['ai_status'] in ('NEEDS_FIX','NEEDS_CLARIFICATION')]
        entry={'id':aid,'story':story_of(aid),'lines':item.get('lines',''),'kind':item.get('kind',''),'quote':item.get('quote',''),
               'cases':cases,'reason':reason,'status':status,'approved':any(x['review_status']=='approved' for x in cases),'attention':attention}
        items.append(entry)
        groups[{'covered':'covered','conflict':'disputed','not_covered':'uncovered'}[status]].append(entry)
    known={e['id'] for e in items}
    unknown=sorted(a for a in linked if a not in known)
    summary={'total':len(items),'covered':len(groups['covered']),'not_covered':len(groups['uncovered']),'conflict':len(groups['disputed']),
             'approved':sum(1 for e in items if e['approved']),'attention':sum(1 for e in items if e['attention'])}
    return {'source':ac_doc.get('source',''),'total':len(items),'items':items,'summary':summary,'unknown_refs':unknown,**groups}

def export_fingerprint(draft,state):
    """Отпечаток всех кейсов и решений QA: любое изменение содержания или решения делает экспорт устаревшим."""
    rv=state.get('reviews',{})
    rows=[[ckey(c,i),case_fingerprint(c),effective_review(c,rv.get(ckey(c,i),{})).get('status','pending')] for i,c in enumerate(draft.get('cases',[]))]
    return hashlib.sha256(json.dumps([draft.get('suite_path',[]),rows],ensure_ascii=False).encode()).hexdigest()

def export_status(draft,state):
    """Состояние Qase JSON для Dashboard: ready — сформирован, валиден и соответствует текущим данным; stale — данные изменились."""
    meta=load(EXPORT_META,{})
    if not meta: return {'state':'none'}
    fresh=meta.get('fingerprint')==export_fingerprint(draft,state)
    ok=meta.get('valid') and QASE_JSON.exists()
    return {'state':('ready' if fresh else 'stale') if ok else ('failed' if fresh else 'stale'),**{k:meta.get(k) for k in ('generated_at','count','total','partial','errors','path')}}

def run_script(*args):
    import subprocess
    env=os.environ.copy()
    if ACTIVE_JOB=='legacy': env.pop('QA_JOB',None)
    else: env['QA_JOB']=ACTIVE_JOB
    r=subprocess.run([sys.executable,*args],cwd=ROOT,env=env,capture_output=True,text=True,timeout=120)
    return r.returncode,(r.stdout+r.stderr).strip()

def build_qase_export():
    """Программная сборка Qase JSON существующими скриптами (без LLM, без отправки в Qase):
    approved_cases.json (как /api/export) → dashboard_adapter.py approved → validate_qase_cases.py.
    Ошибка любого шага — экспорт не помечается готовым; кейсы и решения QA не меняются."""
    draft=load(DRAFT,{'project':'','cases':[]});state=load(STATE,{'reviews':{}});rv=state.get('reviews',{})
    total=len(draft.get('cases',[]));fp=export_fingerprint(draft,state)
    approved=[(i,c) for i,c in enumerate(draft.get('cases',[])) if effective_review(c,rv.get(ckey(c,i),{})).get('status')=='approved']
    invalid=[f"{ckey(c,i)}: {'; '.join(valid_case(c))}" for i,c in approved if valid_case(c)]
    meta={'fingerprint':fp,'generated_at':now_iso(),'count':len(approved),'total':total,'partial':len(approved)<total,'path':str(QASE_JSON.relative_to(ROOT)),'valid':False,'errors':[]}
    def fail(errors):
        meta['errors']=errors[:50];write(EXPORT_META,meta);return {'ok':False,'export':export_status(draft,state),'errors':meta['errors']}
    if not approved: return fail(['No approved test cases'])
    if invalid: return fail(['Structural validation failed: '+x for x in invalid])
    write(APPROVED,{'project':draft.get('project',''),'suite_path':draft.get('suite_path',[]),'cases':[c for _,c in approved]})
    code,out=run_script('scripts/dashboard_adapter.py','approved')
    if code: return fail(['dashboard_adapter.py approved failed: '+out[-1500:]])
    code,out=run_script('scripts/validate_qase_cases.py',str(QASE_JSON.relative_to(ROOT)))
    if code: return fail([l.strip()[2:].strip() if l.strip().startswith('- ') else l.strip() for l in out.splitlines() if 'ERROR' in l][:50] or [out[-1500:]])
    # Данные могли измениться, пока шла сборка: такой экспорт сразу устаревший.
    meta['fingerprint']=fp;meta['valid']=True;meta['warnings']=[l.strip() for l in out.splitlines() if 'WARN' in l][:50]
    write(EXPORT_META,meta)
    return {'ok':True,'export':export_status(load(DRAFT,{'cases':[]}),load(STATE,{'reviews':{}})),'count':len(approved),'total':total,'warnings':meta['warnings']}

# ---------------- Перевод на английский (Import to Qase, шаг 1) ----------------
# Кнопка «Import to Qase» → фоновая задача: RU Qase JSON → translate.py extract → локальный Claude Code CLI (claude -p, без инструментов,
# переводит только тексты) → translate.py merge (translation_quality.py) → validate_qase_cases.py. В Qase ничего не отправляется.
# Состояние: output/approved/translate_meta.json; отпечаток = отпечаток RU-экспорта → правка кейса или решения QA делает перевод устаревшим.
TRANSLATE_PROMPT=ROOT/'scripts/translate_prompt.md'
TRANSLATE_CHUNK=8          # кейсов на один вызов CLI
TRANSLATE_TIMEOUT_S=int(os.environ.get('QA_TRANSLATE_TIMEOUT_S','600'))
_translate={'running':None}  # job, пока идёт фоновая задача (одна на сервер)

def translate_paths(job):
    b=job_base(job)
    return {'meta':b/'output/approved/translate_meta.json','in':b/'work/translate_in.json','out':b/'work/translate_out.json','en':b/'output/approved/qase_import_en.json'}

def claude_bin():
    """CLI берётся из QA_CLAUDE_BIN (тесты), PATH или стандартного места установки."""
    env=os.environ.get('QA_CLAUDE_BIN')
    if env: return env
    found=shutil.which('claude')
    if found: return found
    home=Path.home()/'.local/bin/claude'
    return str(home) if home.exists() else None

def translation_status(draft,state,job=None):
    job=job or ACTIVE_JOB;tp=translate_paths(job);meta=load(tp['meta'],{})
    if not meta: return {'state':'none'}
    info={k:meta.get(k) for k in ('started_at','finished_at','count','errors','path','step','warnings')}
    if meta.get('state')=='running':
        # Сервер перезапущен во время перевода — задача прервана.
        return {'state':'running',**info} if _translate['running']==job else {'state':'failed',**info,'errors':['Translation was interrupted (server restarted). Run it again.']}
    fresh=meta.get('fingerprint')==export_fingerprint(draft,state)
    if meta.get('state')=='ready':
        ok=fresh and tp['en'].exists()
        if ok:  # английские заголовки для подтверждения импорта (порядок = approved_keys.json)
            try: info['titles']=[{'case_key':k,'title':c.get('title',''),'suite':' / '.join(p)} for k,c,p in _en_cases(job)]
            except Exception: info['titles']=[]
        return {'state':'ready' if ok else 'stale',**info}
    return {'state':'failed' if fresh else 'stale',**info}

def _claude_translate(chunk):
    """Один вызов CLI: JSON на вход, JSON на выход. Без инструментов и MCP, во временном каталоге (без CLAUDE.md проекта)."""
    import subprocess,tempfile
    exe=claude_bin()
    if not exe: raise RuntimeError('Claude Code CLI (claude) not found. Install Claude Code or translate in chat: ask Claude to translate the approved cases.')
    with tempfile.TemporaryDirectory(prefix='qa-translate-') as tmp:
        r=subprocess.run([exe,'-p','--model',os.environ.get('QA_TRANSLATE_MODEL','sonnet'),'--tools','','--strict-mcp-config','--no-session-persistence',
                          '--output-format','json','--system-prompt',TRANSLATE_PROMPT.read_text(encoding='utf-8'),'Translate this JSON:'],
                         input=json.dumps(chunk,ensure_ascii=False),cwd=tmp,capture_output=True,text=True,timeout=TRANSLATE_TIMEOUT_S)
    try: res=json.loads(r.stdout)
    except json.JSONDecodeError: raise RuntimeError('Claude Code CLI failed: '+((r.stderr or r.stdout).strip()[-500:] or f'exit code {r.returncode}'))
    text=str(res.get('result') or '')
    if res.get('is_error') or r.returncode:
        if re.search(r'authenticat|log ?in|oauth|api key',text,re.I):
            raise RuntimeError('Claude Code CLI is not signed in ('+text[:200]+'). Open Terminal, run claude and sign in with /login, then click Import to Qase again.')
        raise RuntimeError('Claude Code CLI error: '+text[:500])
    m=re.search(r'\{.*\}',text,re.S)
    if not m: raise RuntimeError('Translation is not JSON: '+text[:300])
    out=json.loads(m.group(0))
    if not isinstance(out,dict) or set(out)!=set(chunk): raise RuntimeError('Translation returned different case numbers')
    return out

def _translate_worker(job,fp,started):
    tp=translate_paths(job);meta={'state':'running','fingerprint':fp,'started_at':started,'path':str(tp['en'].relative_to(ROOT)),'step':'extract','errors':[]}
    def save(**kw): meta.update(kw);write(tp['meta'],meta)
    def run(*args):
        import subprocess
        env=os.environ.copy()
        if job=='legacy': env.pop('QA_JOB',None)
        else: env['QA_JOB']=job
        r=subprocess.run([sys.executable,*args],cwd=ROOT,env=env,capture_output=True,text=True,timeout=300)
        return r.returncode,(r.stdout+r.stderr).strip()
    try:
        code,out=run('scripts/translate.py','extract')
        if code: raise RuntimeError('translate.py extract failed: '+out[-800:])
        src=load(tp['in'],{});keys=list(src);result={}
        for n in range(0,len(keys),TRANSLATE_CHUNK):
            save(step=f'translating {min(n+TRANSLATE_CHUNK,len(keys))}/{len(keys)}');touch()
            result.update(_claude_translate({k:src[k] for k in keys[n:n+TRANSLATE_CHUNK]}))
        write(tp['out'],result);save(step='checking');touch()
        code,out=run('scripts/translate.py','merge')
        if code: raise RuntimeError('Translation checks failed:\n'+'\n'.join(l for l in out.splitlines() if l.strip() and 'Traceback' not in l and not l.startswith(' '))[-1500:])
        code,out=run('scripts/validate_qase_cases.py',str(tp['en'].relative_to(ROOT)))
        if code: raise RuntimeError('validate_qase_cases.py failed:\n'+'\n'.join(l for l in out.splitlines() if 'ERROR' in l)[-1500:])
        save(state='ready',step='done',finished_at=now_iso(),count=len(keys),warnings=[l.strip() for l in out.splitlines() if 'WARN' in l][:50])
        print(f'✓ Перевод готов: {meta["path"]} ({len(keys)} кейсов). В Qase ничего не отправлено.',flush=True)
    except Exception as e:
        save(state='failed',finished_at=now_iso(),errors=[str(e)[:2000]])
        print('✗ Перевод не выполнен: '+str(e)[:300],flush=True)
    finally: _translate['running']=None;touch()

def start_translation():
    """Только когда ВСЕ кейсы Approved. RU Qase JSON пересобирается, если он не актуален."""
    if _translate['running'] or _qimport['running']: return {'ok':False,'error':'Translation or Qase import is already running'}
    draft=load(DRAFT,{'cases':[]});state=load(STATE,{'reviews':{}});rv=state.get('reviews',{})
    cs=draft.get('cases',[]);appr=sum(effective_review(c,rv.get(ckey(c,i),{})).get('status')=='approved' for i,c in enumerate(cs))
    if not cs or appr!=len(cs): return {'ok':False,'error':f'Approve all test cases first: {appr} of {len(cs)} approved'}
    if not claude_bin(): return {'ok':False,'error':'Claude Code CLI (claude) not found. Install Claude Code or ask Claude in chat to translate the approved cases.'}
    if export_status(draft,state)['state']!='ready':
        r=build_qase_export()
        if not r['ok']: return {'ok':False,'error':'Qase JSON not built: '+'; '.join(r.get('errors') or [])[:800]}
    job=ACTIVE_JOB;_translate['running']=job;started=now_iso()
    write(translate_paths(job)['meta'],{'state':'running','fingerprint':export_fingerprint(draft,state),'started_at':started,'step':'starting','errors':[]})
    threading.Thread(target=_translate_worker,args=(job,export_fingerprint(draft,state),started),daemon=True).start()
    return {'ok':True,'translation':translation_status(draft,state,job)}

# ---------------- Импорт в Qase (Import to Qase, шаг 2) ----------------
# Только после перевода (EN ready) и явного подтверждения в модальном окне. Токен — QASE_API_TOKEN (только на сервере).
# Структура: «Feature Testing — In Progress» / «<ID> | <Фича>» / <логическая подпапка>. Состояние: output/approved/qase_import.json
# (Qase ID каждого кейса сохраняется сразу; повторный запуск после сбоя дозагружает только недостающие; дубликаты не создаются).
import qase_import as QI
_qimport={'running':None}

def qase_hidden_projects():
    env=os.environ.get('QA_QASE_HIDDEN')
    if env is not None: return {x.strip() for x in env.split(',') if x.strip()}
    return set(load(ROOT/'qa_config.json',{}).get('qase_import',{}).get('hidden_projects',['DEMO','AUTOMATION']))

def qimport_path(job=None): return job_base(job or ACTIVE_JOB)/'output/approved/qase_import.json'

def qimport_status(draft,state,job=None):
    job=job or ACTIVE_JOB;m=load(qimport_path(job),{})
    if not m: return {'state':'none'}
    info={k:m.get(k) for k in ('project','project_title','feature_title','feature_suite_url','started_at','finished_at','errors','step','groups')}
    info['cases']=[{'case_key':k,**v} for k,v in (m.get('cases') or {}).items()]
    st=m.get('state')
    if st=='running' and _qimport['running']!=job: st='failed';info['errors']=['Import was interrupted (server restarted). Click Import to Qase to continue — already created cases are kept.']
    if st=='done' and m.get('fingerprint')!=export_fingerprint(draft,state): st='changed'
    return {'state':st,**info}

def _en_cases(job):
    """EN-кейсы + их case_key + путь сьюта внутри папки фичи (порядок approved_keys.json = порядок обхода qase_import_en.json)."""
    tp=translate_paths(job);b=job_base(job)
    doc=load(tp['en'],{});keys=load(b/'work/approved_keys.json',[])
    skip=len(load(b/'output/draft/cases.json',{}).get('suite_path') or ['Approved'])  # папка фичи (и её родители) в конверте — как в dashboard_adapter.py
    pairs=[(c,p[skip:]) for p,c in _walk_cases(doc.get('suites',[]),[])]
    if len(pairs)!=len(keys): raise QI.QaseError(f'English JSON has {len(pairs)} cases, approved list has {len(keys)}. Translate again.')
    return [(k,c,p) for k,(c,p) in zip(keys,pairs)]

def _walk_cases(suites,path):
    for s in suites or []:
        p=path+[s.get('title','')]
        for c in s.get('cases') or []: yield p,c
        yield from _walk_cases(s.get('suites'),p)

def _qimport_worker(job,plan):
    path=qimport_path(job);m=load(path,{})
    def save(**kw): m.update(kw);write(path,m)
    code=plan['project']
    try:
        save(step='checking Qase fields');touch()
        triples=_en_cases(job);maps=QI.field_maps();customs=QI.project_custom_fields(code)
        groups=plan.get('groups') or {}  # старый формат диалога: case_key → одна подпапка
        rel={k:([groups[k]] if groups.get(k) else p) for k,_,p in triples}  # путь сьюта внутри папки фичи
        todo=[(k,c) for k,c,_ in triples if k not in (m.get('cases') or {})]
        # 1) Все кейсы проверяются ДО первой записи: неизвестное значение поля блокирует импорт целиком.
        for k,c in todo:
            if c.get('id') is not None: raise QI.QaseError(f'{k} already exists in Qase (id {c["id"]}); updating existing cases is not supported yet')
            QI.case_payload(c,maps,customs,0)
        # 2) Папки: корневая → фича → дерево сьютов фичи (существующие переиспользуются, порядок = порядок тестирования).
        save(step='creating folders');created=list(m.get('created_suites') or [])
        root,new=QI.ensure_suite(code,QI.ROOT_SUITE,None)
        if new: created.append(QI.ROOT_SUITE)
        ft=plan['feature_title'];wid=re.match(r'\s*(\d{3,})',ft)
        desc=f'[https://dev.azure.com/valetax/Valetax/_workitems/edit/{wid.group(1)}](https://dev.azure.com/valetax/Valetax/_workitems/edit/{wid.group(1)})' if wid else ''
        feat,new=QI.ensure_suite(code,ft,root,desc)
        if new: created.append(ft)
        suites=dict(m.get('suites') or {})  # ' / '.join(путь) → id сьюта
        need={' / '.join(rel[k][:d]) for k,_ in todo for d in range(1,len(rel[k])+1)}
        for k,_,_ in triples:
            parent=feat
            for d in range(1,len(rel[k])+1):
                name=' / '.join(rel[k][:d])
                if name not in suites and name in need:
                    suites[name],new=QI.ensure_suite(code,rel[k][d-1],parent)
                    if new: created.append(ft+' / '+name)
                parent=suites.get(name,parent)
        save(root_suite_id=root,feature_suite_id=feat,feature_suite_url=QI.suite_url(code,feat),suites=suites,created_suites=created)
        # 3) Кейсы по одному; ID сохраняется сразу после создания.
        done=dict(m.get('cases') or {})
        for n,(k,c) in enumerate(todo,1):
            save(step=f'creating cases {n}/{len(todo)}');touch()
            g=' / '.join(rel[k]);sid=suites[g] if g else feat
            qid=QI.call('POST',f'/case/{code}',QI.case_payload(c,maps,customs,sid))['id']
            done[k]={'qase_id':qid,'title':c['title'],'suite':g,'url':QI.case_url(code,qid)};save(cases=done)
        save(state='done',step='done',finished_at=now_iso(),errors=[])
        print(f'✓ Импорт в Qase: {len(done)} кейсов → {code} / {QI.ROOT_SUITE} / {ft}',flush=True)
    except Exception as e:
        save(state='failed',finished_at=now_iso(),errors=[str(e)[:2000]])
        print('✗ Импорт в Qase не выполнен: '+str(e)[:300],flush=True)
    finally: _qimport['running']=None;touch()

def start_qase_import(payload):
    if _qimport['running'] or _translate['running']: return {'ok':False,'error':'Another translation or import is running'}
    draft=load(DRAFT,{'cases':[]});state=load(STATE,{'reviews':{}})
    tr=translation_status(draft,state)
    if tr['state']!='ready': return {'ok':False,'error':'Translate the approved test cases first (English JSON is not ready or outdated)'}
    code=str(payload.get('project','')).strip();ft=re.sub(r'\s+',' ',str(payload.get('feature_title',''))).strip()
    if not re.fullmatch(r'[A-Z0-9_]{2,10}',code) or code in qase_hidden_projects(): return {'ok':False,'error':'Choose a Qase project'}
    if not ft or len(ft)>255: return {'ok':False,'error':'Feature folder name is required (max 255 characters)'}
    groups={str(k):re.sub(r'\s+',' ',str(v)).strip()[:255] for k,v in (payload.get('groups') or {}).items()}
    try: QI.token()
    except QI.QaseError as e: return {'ok':False,'error':str(e)}
    fp=export_fingerprint(draft,state);path=qimport_path();m=load(path,{})
    if m.get('cases'):
        if m.get('fingerprint')==fp and m.get('state')=='done': return {'ok':False,'error':'These test cases are already in Qase'}
        if m.get('fingerprint')!=fp: return {'ok':False,'error':'Test cases changed after they were imported to Qase. Updating imported cases is not supported yet — nothing was sent.'}
        if m.get('project')!=code or m.get('feature_title')!=ft:
            return {'ok':False,'error':f'Import into {m.get("project")} / {m.get("feature_title")} was interrupted. Continue it with the same project and folder.'}
    else: m={}
    m.update({'state':'running','step':'starting','project':code,'project_title':str(payload.get('project_title') or code)[:200],'feature_title':ft,
              'groups':groups,'fingerprint':fp,'started_at':now_iso(),'finished_at':None,'errors':[]})
    write(path,m);job=ACTIVE_JOB;_qimport['running']=job
    threading.Thread(target=_qimport_worker,args=(job,{'project':code,'feature_title':ft,'groups':groups}),daemon=True).start()
    return {'ok':True,'qase_import':qimport_status(draft,state,job)}

class Handler(BaseHTTPRequestHandler):
    def reply(self,obj,status=200):
        b=json.dumps(obj,ensure_ascii=False).encode()
        self.send_response(status);self.send_header('Content-Type','application/json; charset=utf-8');self.send_header('Content-Length',str(len(b)));self.end_headers();self.wfile.write(b)
    def log_message(self,fmt,*args):
        if '/api/status' in str(args[:1]) or '/api/ping' in str(args[:1]): return
        super().log_message(fmt,*args)
    def do_GET(self):
        if self.path=='/api/status':
            return self.reply(server_status(self.server.server_address[1]))
        if not _standby['on']: touch()
        if self.path=='/':
            b=HTML.read_bytes();self.send_response(200);self.send_header('Content-Type','text/html; charset=utf-8');self.send_header('Content-Length',str(len(b)));self.end_headers();self.wfile.write(b)
        elif self.path.startswith('/static/'):
            name=self.path[len('/static/'):].split('?',1)[0]
            if name not in STATIC: return self.reply({'error':'Not found'},404)
            b=(STATIC_DIR/name).read_bytes();self.send_response(200);self.send_header('Content-Type',STATIC[name]);self.send_header('Content-Length',str(len(b)))
            self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.end_headers();self.wfile.write(b)
        elif self.path=='/api/data':
            if _standby['on']: return self.reply({'error':'Server is stopped. Click Start server.','standby':True},503)
            draft=load(DRAFT,{'project':'','cases':[]}); state=load(STATE,{'reviews':{}}); ai=load(AI_REVIEWS,{})
            rv=reviews_by_index(draft,state)
            discrepancies=load(DISCREPANCIES,{'items':[]})
            self.reply({'draft':draft,'state':{'reviews':rv},'validation':{str(i):valid_case(c) for i,c in enumerate(draft.get('cases',[]))},'ai_reviews':ai,'coverage':coverage(draft,ai,rv),'discrepancies':discrepancies,'session':load_session(),'export':export_status(draft,state),'translation':translation_status(draft,state),'qase_import':qimport_status(draft,state),'fields':review_fields(),'jobs':jobs_data(),'active_job':ACTIVE_JOB})
        elif self.path=='/api/export/download':
            # Выдаётся только актуальный и валидный Qase JSON; устаревший — 409 (нужно сформировать заново).
            if _standby['on']: return self.reply({'error':'Server is stopped. Click Start server.','standby':True},503)
            st=export_status(load(DRAFT,{'cases':[]}),load(STATE,{'reviews':{}}))
            if st['state']!='ready': return self.reply({'error':'Qase JSON is not ready or outdated — build it again','export':st},409)
            b=QASE_JSON.read_bytes();self.send_response(200);self.send_header('Content-Type','application/json; charset=utf-8');self.send_header('Content-Length',str(len(b)))
            self.send_header('Content-Disposition','attachment; filename="'+QASE_JSON.name+'"');self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(b)
        elif self.path=='/api/qase/projects':
            if _standby['on']: return self.reply({'error':'Server is stopped. Click Start server.','standby':True},503)
            try: return self.reply({'ok':True,'projects':QI.projects(qase_hidden_projects()),'root_suite':QI.ROOT_SUITE})
            except QI.QaseError as e: return self.reply({'error':str(e)},502)
        elif self.path=='/api/translate/download':
            if _standby['on']: return self.reply({'error':'Server is stopped. Click Start server.','standby':True},503)
            st=translation_status(load(DRAFT,{'cases':[]}),load(STATE,{'reviews':{}}))
            if st['state']!='ready': return self.reply({'error':'English Qase JSON is not ready or outdated — translate again','translation':st},409)
            en=translate_paths(ACTIVE_JOB)['en'];b=en.read_bytes();self.send_response(200);self.send_header('Content-Type','application/json; charset=utf-8');self.send_header('Content-Length',str(len(b)))
            self.send_header('Content-Disposition','attachment; filename="'+en.name+'"');self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(b)
        else: self.reply({'error':'Not found'},404)
    def do_POST(self):
        try:
            n=int(self.headers.get('Content-Length','0'))
            if n>2_000_000: return self.reply({'error':'Too large'},413)
            payload=json.loads(self.rfile.read(n))
            if self.path=='/api/ping':
                if payload.get('active') and not _standby['on']: touch()
                return self.reply(server_status(self.server.server_address[1]))
            if _standby['on'] and self.path not in STANDBY_ALLOWED_POST:
                return self.reply({'error':'Server is stopped. Click Start server.','standby':True},503)
            if self.path=='/api/stop':
                # Остановка ревью без завершения процесса: решения и данные не меняются (сохранение — до вызова, на стороне Dashboard).
                _standby['on']=True;_standby['since']=now_iso()
                print('■ Сервер остановлен из Dashboard (режим ожидания). '+drafts_note()+' Запуск: кнопка «Start server» в Dashboard.',flush=True)
                return self.reply({'ok':True,**server_status(self.server.server_address[1])})
            if self.path=='/api/start':
                _standby['on']=False;_standby['since']=None;touch()
                print('▶ Сервер снова работает (Start server в Dashboard).',flush=True)
                return self.reply({'ok':True,**server_status(self.server.server_address[1])})
            if not payload.get('auto'): touch()
            if self.path=='/api/job_create':
                job=create_job(str(payload.get('id','')).strip(),payload.get('title'))
                return self.reply({'ok':True,'job':job,'active_job':ACTIVE_JOB,'jobs':jobs_data()})
            if self.path=='/api/job_delete':
                trash=delete_job(payload.get('id'))
                return self.reply({'ok':True,'trash':str(trash.relative_to(ROOT)),'active_job':ACTIVE_JOB,'jobs':jobs_data()})
            if self.path=='/api/job_select':
                job=str(payload.get('id','')).strip()
                set_active_job(job)
                return self.reply({'ok':True,'active_job':ACTIVE_JOB,'jobs':jobs_data()})
            if self.path=='/api/autosave':
                # Черновик текущего кейса: без изменения cases.json и решений QA.
                draft=load(DRAFT,{'cases':[]});i=payload.get('index')
                if not isinstance(i,int) or not 0<=i<len(draft['cases']):return self.reply({'error':'Invalid index'},400)
                key=ckey(draft['cases'][i],i);s=load_session()
                if payload.get('clear'): s['drafts'].pop(key,None)
                else:
                    c=payload.get('case')
                    if c is not None and not isinstance(c,dict):return self.reply({'error':'Invalid case'},400)
                    s['drafts'][key]={'case':c,'comment':str(payload.get('comment',''))[:2000],'saved_at':now_iso()}
                write(SESSION,s);return self.reply({'ok':True,'saved_at':now_iso()})
            if self.path=='/api/comment':
                # Комментарий QA без изменения статуса и fingerprint решения.
                draft=load(DRAFT,{'cases':[]});i=payload.get('index')
                if not isinstance(i,int) or not 0<=i<len(draft['cases']):return self.reply({'error':'Invalid index'},400)
                key=ckey(draft['cases'][i],i);state=load(STATE,{'reviews':{}})
                rec=state['reviews'].get(key) or {'status':'pending'}
                rec['comment']=str(payload.get('comment',''))[:2000];state['reviews'][key]=rec;write(STATE,state)
                drop_draft(key);return self.reply({'ok':True})
            if self.path=='/api/pause':
                # Перерыв в ревью: фиксирует сессию; решения по кейсам НЕ меняются, это не approve.
                draft=load(DRAFT,{'cases':[]});state=load(STATE,{'reviews':{}});cases=draft.get('cases',[])
                rv=reviews_by_index(draft,state);counts={'approved':0,'needs_fix':0,'pending':0}
                for i in range(len(cases)): st=rv.get(str(i),{}).get('status','pending'); counts[st if st in counts else 'pending']+=1
                i=payload.get('index');last=ckey(cases[i],i) if isinstance(i,int) and 0<=i<len(cases) else None
                s=load_session();s['session']={'status':'paused','paused_at':now_iso(),'last_case_key':last,'counts':counts,'total':len(cases),'note':str(payload.get('note',''))[:500]}
                s.setdefault('history',[]).append(dict(s['session']));s['history']=s['history'][-50:]
                write(SESSION,s);print(f"⏸ Перерыв в ревью: approved {counts['approved']}, needs_fix {counts['needs_fix']}, pending {counts['pending']} из {len(cases)}. Это не завершение ревью.",flush=True)
                return self.reply({'ok':True,'session':s['session']})
            if self.path=='/api/resume':
                s=load_session()
                if s['session'].get('status')=='paused': s['session']['status']='active';s['session']['resumed_at']=now_iso();write(SESSION,s)
                return self.reply({'ok':True,'session':s['session']})
            if self.path in ('/api/restart','/api/shutdown'):
                restart=self.path=='/api/restart';_restart['requested']=restart
                print(('⟳ Перезапуск сервера по запросу из Dashboard. ' if restart else '■ Остановка сервера по запросу из Dashboard. ')+drafts_note(),flush=True)
                self.reply({'ok':True,'restart':restart})
                threading.Thread(target=self.server.shutdown,daemon=True).start();return
            if self.path=='/api/extend':
                return self.reply(server_status(self.server.server_address[1]))
            if self.path=='/api/save':
                draft=load(DRAFT,{'project':'','cases':[]});i=payload.get('index')
                if not isinstance(i,int) or not 0<=i<len(draft['cases']):return self.reply({'error':'Invalid index'},400)
                c=payload.get('case');
                if not isinstance(c,dict):return self.reply({'error':'Invalid case'},400)
                c['case_key']=draft['cases'][i].get('case_key',c.get('case_key'))
                changed=case_fingerprint(c)!=case_fingerprint(draft['cases'][i])
                draft['cases'][i]=c;write(DRAFT,draft)
                state=load(STATE,{'reviews':{}});key=ckey(c,i);prev=state['reviews'].get(key) or {}
                comment=payload.get('comment');comment=str(comment)[:2000] if comment is not None else None
                if changed: state['reviews'][key]={'status':'pending','comment':comment if comment is not None else '','edited':True}
                elif comment is not None: state['reviews'][key]={**({'status':'pending'}|prev),'comment':comment}
                if changed or comment is not None: write(STATE,state)
                drop_draft(key)
                return self.reply({'ok':True,'changed':changed,'validation':valid_case(c)})
            if self.path=='/api/decision':
                draft=load(DRAFT,{'cases':[]});i=payload.get('index');status=payload.get('status')
                if not isinstance(i,int) or not 0<=i<len(draft['cases']) or status not in ('approved','needs_fix','pending'):return self.reply({'error':'Invalid decision'},400)
                if status=='approved' and valid_case(draft['cases'][i]):return self.reply({'error':'Fix validation errors before approval'},400)
                state=load(STATE,{'reviews':{}});key=ckey(draft['cases'][i],i);prev=state['reviews'].get(key) or {}
                rec={'status':status,'comment':str(payload.get('comment',''))[:2000], 'fingerprint':case_fingerprint(draft['cases'][i])}
                if status!='approved' and (prev.get('edited') or prev.get('comment')==LEGACY_EDITED_COMMENT): rec['edited']=True
                state['reviews'][key]=rec;write(STATE,state)
                drop_draft(ckey(draft['cases'][i],i))
                s=load_session()
                if s['session'].get('status')=='paused': s['session']['status']='active';s['session']['resumed_at']=now_iso();write(SESSION,s)
                return self.reply({'ok':True})
            if self.path=='/api/requirements_issue':
                issue=upgrade_requirement_issue(payload.get('issue'));errors=validate_requirement_issue(issue)
                if errors:return self.reply({'error':'Invalid requirements issue','errors':errors},400)
                return self.reply({'ok':True,'issue':save_requirement_issue(issue)})
            if self.path=='/api/export':
                draft=load(DRAFT,{'project':'','cases':[]});state=load(STATE,{'reviews':{}})
                cases=[c for i,c in enumerate(draft['cases']) if effective_review(c,state.get('reviews',{}).get(ckey(c,i),{})).get('status')=='approved' and not valid_case(c)]
                if not cases:return self.reply({'error':'No approved valid cases'},400)
                write(APPROVED,{'project':draft.get('project',''),'suite_path':draft.get('suite_path',[]),'cases':cases})
                return self.reply({'ok':True,'count':len(cases),'path':str(APPROVED.relative_to(ROOT)),'note':'Next: python3 scripts/dashboard_adapter.py approved'})
            if self.path=='/api/qase/import':
                if payload.get('confirm') is not True: return self.reply({'error':'Explicit confirmation is required'},400)
                r=start_qase_import(payload);return self.reply(r,200 if r['ok'] else 409)
            if self.path=='/api/translate':
                r=start_translation();return self.reply(r,200 if r['ok'] else 409)
            if self.path=='/api/export_qase':
                r=build_qase_export();return self.reply(r,200 if r['ok'] else 422)
            return self.reply({'error':'Not found'},404)
        except (ValueError,TypeError,json.JSONDecodeError) as e:self.reply({'error':str(e)},400)

if __name__=='__main__':
    port=int(os.environ.get('QA_REVIEW_PORT','8765'))
    url=f'http://127.0.0.1:{port}'
    try: httpd=ThreadingHTTPServer(('127.0.0.1',port),Handler)
    except OSError as e:
        print(f'Порт {port} занят ({e}). Возможно, Dashboard уже запущен: {url}\nДругой порт: QA_REVIEW_PORT=8766 python3 review/server.py',flush=True); sys.exit(1)
    print(f'✓ QA Review Dashboard развернут локально: {url}  (Ctrl+C — остановить)',flush=True)
    if IDLE_TIMEOUT_S:
        print(f'  Авто-остановка после {IDLE_TIMEOUT_S//60} мин бездействия; за {WARN_BEFORE_S//60} мин до неё Dashboard покажет предупреждение. '
              'Изменить: QA_REVIEW_IDLE_MIN=<мин> (0 — без авто-остановки).',flush=True)
        threading.Thread(target=watchdog,args=(httpd,),daemon=True).start()
    if os.environ.get('QA_REVIEW_NO_BROWSER')!='1':
        threading.Timer(0.5,lambda: webbrowser.open(url)).start()
    try: httpd.serve_forever()
    except KeyboardInterrupt: print('\n■ Сервер остановлен (Ctrl+C). '+drafts_note(),flush=True)
    finally: httpd.server_close()
    if _restart['requested']:
        # Тот же процесс/порт; браузер не открываем повторно — открытая вкладка переподключится сама.
        os.environ['QA_REVIEW_NO_BROWSER']='1'
        os.execv(sys.executable,[sys.executable,str(Path(__file__).resolve())]+sys.argv[1:])
