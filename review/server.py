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
DRAFT=STATE=APPROVED=QASE_JSON=EXPORT_META=SESSION=DISCREPANCIES=AI_REVIEWS=AC_DOC=COMPACT=BA_UPDATES=BA_TXN=None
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
    global ACTIVE_JOB,DRAFT,STATE,APPROVED,QASE_JSON,EXPORT_META,SESSION,DISCREPANCIES,AI_REVIEWS,AC_DOC,COMPACT,BA_UPDATES,BA_TXN
    if job!='legacy' and not JOB_ID_RE.fullmatch(str(job or '')): raise ValueError('Invalid feature ID')
    base=job_base(job)
    if job!='legacy' and not base.is_dir(): raise ValueError('Feature workspace not found')
    ACTIVE_JOB=job
    DRAFT=base/'output/draft/cases.json';STATE=base/'output/review_state.json'
    APPROVED=base/'output/approved/approved_cases.json';QASE_JSON=base/'output/approved/qase_approved_ru.json'
    EXPORT_META=base/'output/approved/export_meta.json';SESSION=base/'output/review_session.json'
    DISCREPANCIES=base/'work/discrepancies.json';AI_REVIEWS=base/'output/ai_reviews.json';AC_DOC=base/'work/ac.json'
    COMPACT=base/'work/cases_compact.json';BA_UPDATES=base/'output/ba_updates.json';BA_TXN=base/'output/.ba_update_txn.json'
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

def decision_hash(text):
    """Отпечаток текста решения: Stage 3 сравнивает его с применённым к кейсам. Пробелы по краям не важны."""
    return hashlib.sha256(re.sub(r'\s+',' ',str(text or '')).strip().encode()).hexdigest()

def resolution_meta(old,issue,now):
    """BA Resolution: версия решения и состояние актуализации кейсов (test_update) ведёт только сервер.
    Новое или изменённое решение со статусом resolved → decision_version+1 и test_update=not_started
    (решение сохранено, но к тест-кейсам ещё не применено). Ссылка (decision_ref) версию не меняет.
    Сохранение решения человеком снимает needs_reconfirmation. Значения этих полей от клиента не принимаются."""
    for f in ('decision_version','test_update','needs_reconfirmation','decided_at','decided_by'):
        if f in old: issue[f]=copy.deepcopy(old[f])
        else: issue.pop(f,None)
    dec=str(issue.get('decision') or '').strip();prev=str(old.get('decision') or '').strip()
    if issue.get('decision') is not None: issue['decision']=dec or None
    ref=str(issue.get('decision_ref') or '').strip()
    issue['decision_ref']=ref or None
    if dec!=prev or issue.get('status')!=old.get('status') or ref!=str(old.get('decision_ref') or '').strip():
        if dec: issue['decided_at']=now;issue['decided_by']='QA'
        if issue.get('needs_reconfirmation'): issue['needs_reconfirmation']=False
    if issue.get('status')=='resolved' and dec and (dec!=prev or old.get('status')!='resolved'):
        v=int(old.get('decision_version') or 0)+1
        issue['decision_version']=v
        issue['test_update']={'state':'not_started','decision_version':v,'decision_hash':decision_hash(dec),'since':now}
    return issue

def save_requirement_issue(issue,reconfirm=False):
    doc=load(DISCREPANCIES,{'schema_version':2,'items':[]})
    if not isinstance(doc,dict): doc={'schema_version':2,'items':[]}
    items=doc.setdefault('items',[]); issue=copy.deepcopy(issue); issue['id']=str(issue['id']).strip()
    now=now_iso(); pos=next((i for i,x in enumerate(items) if isinstance(x,dict) and str(x.get('id'))==issue['id']),None)
    old=items[pos] if pos is not None else {}
    issue=resolution_meta(old,issue,now)
    if reconfirm and issue.get('needs_reconfirmation'): issue['needs_reconfirmation']=False
    issue['first_seen_at']=old.get('first_seen_at') or issue.get('first_seen_at') or now
    issue['last_seen_at']=issue.get('last_seen_at') or now
    history=list(old.get('history') or issue.get('history') or [])
    changed={k:{'from':old.get(k),'to':issue.get(k)} for k in ('severity','blocks_development','status','owner_roles','decision','decision_ref','decision_version','needs_reconfirmation') if old.get(k)!=issue.get(k)}
    if changed: history.append({'at':now,'source':'qa','changes':changed})
    issue['history']=history[-100:]
    if pos is None: items.append(issue)
    else: items[pos]={**old,**issue}
    doc['schema_version']=max(2,int(doc.get('schema_version') or 1));write(DISCREPANCIES,doc)
    return issue

def find_requirement_issue(issue_id):
    doc=load(DISCREPANCIES,{'items':[]})
    return next((x for x in (doc.get('items') or []) if isinstance(x,dict) and str(x.get('id'))==str(issue_id)),None) if isinstance(doc,dict) else None

def save_resolution(payload):
    """Agreed Implementation из карточки Requirements Review: решение + необязательная ссылка → status resolved.
    Тест-кейсы не меняются (их обновит Apply & Update Test Cases, Stage 3). expected_version защищает от перезаписи
    решения, изменённого в другой вкладке."""
    old=find_requirement_issue(payload.get('id'))
    if old is None: return 404,{'error':'Requirements issue not found in work/discrepancies.json. Legacy questions from test cases must be migrated before a decision can be saved.'}
    decision=payload.get('decision');ref=payload.get('decision_ref')
    if not isinstance(decision,str) or not decision.strip(): return 400,{'error':'Agreed Implementation is empty','errors':['Enter the agreed implementation']}
    if len(decision)>20000: return 400,{'error':'Agreed Implementation is too long (max 20000 characters)'}
    if ref is not None and (not isinstance(ref,str) or len(ref)>2000): return 400,{'error':'Decision Reference must be text up to 2000 characters'}
    exp=payload.get('expected_version')
    if exp is not None and int(exp)!=int(old.get('decision_version') or 0):
        return 409,{'error':'The resolution was changed in another tab or session. Reload the page and review it again.'}
    issue=upgrade_requirement_issue(copy.deepcopy(old));issue.update(status='resolved',decision=decision,decision_ref=ref)
    errors=validate_requirement_issue(issue)
    if errors: return 400,{'error':'Invalid requirements issue','errors':errors}
    return 200,{'ok':True,'issue':save_requirement_issue(issue,reconfirm=True)}

def mark_tests_unchanged(payload):
    """QA подтверждает, что согласованное решение не требует изменений тест-кейсов (test_update=no_changes, by QA).
    Это решение человека, а не результат AI; кейсы не меняются."""
    if payload.get('confirm') is not True: return 400,{'error':'QA confirmation is required: confirm that the agreed resolution needs no test case changes'}
    old=find_requirement_issue(payload.get('id'))
    if old is None: return 404,{'error':'Requirements issue not found'}
    tu=old.get('test_update') or {}
    if old.get('status')!='resolved' or tu.get('state') not in ('not_started','failed'):
        return 409,{'error':'Only a saved resolution that is not applied to test cases yet can be marked'}
    issue=copy.deepcopy(old);now=now_iso()
    issue['test_update']={**tu,'state':'no_changes','by':'QA','at':now,'decision_hash':decision_hash(old.get('decision')),'decision_version':old.get('decision_version')}
    doc=load(DISCREPANCIES,{'items':[]});items=doc['items'];pos=next(i for i,x in enumerate(items) if isinstance(x,dict) and str(x.get('id'))==str(old['id']))
    issue['history']=(list(old.get('history') or [])+[{'at':now,'source':'qa','changes':{'test_update':{'from':tu.get('state'),'to':'no_changes'}},'note':'QA: test cases need no changes for this resolution'}])[-100:]
    items[pos]=issue;write(DISCREPANCIES,doc)
    return 200,{'ok':True,'issue':issue}

TEST_UPDATE_PENDING=('not_started','updating','failed')

def pending_removals():
    """Предложения AI удалить кейс (BA Update), по которым QA ещё не решил: кейс остаётся в сьюте, экспорт заблокирован."""
    doc=load(BA_UPDATES,{'updates':[]})
    return [{**r,'issue':u.get('issue_id'),'decision_version':u.get('decision_version')} for u in (doc.get('updates') or []) if isinstance(u,dict)
            for r in (u.get('remove_proposals') or []) if isinstance(r,dict) and r.get('status','pending')=='pending']

def removed_keys(P=None):
    """Ключи кейсов, удаление которых подтвердил QA (output/removed_cases.json): не восстанавливаются build_qase.py и BA Update."""
    doc=load((P or ba_paths(ACTIVE_JOB))['removed'],{'cases':[]})
    return {str(x.get('key')) for x in (doc.get('cases') or [] if isinstance(doc,dict) else []) if isinstance(x,dict) and x.get('key')}

def imported_qase_ids(job=None):
    """Qase ID кейсов, импортированных через Dashboard (output/approved/qase_import.json → cases[key].qase_id)."""
    m=load(qimport_path(job),{});cs=m.get('cases') if isinstance(m,dict) else None
    return {str(k):v.get('qase_id') for k,v in cs.items() if isinstance(v,dict) and v.get('qase_id')} if isinstance(cs,dict) else {}

def qase_id_of(c,imported=None):
    """Qase ID кейса: из самого кейса (id / qase_id / ключ QASE-<n> из выгрузки Qase) или из журнала импорта Dashboard."""
    k=str(c.get('case_key') or '')
    direct=c.get('id') or c.get('qase_id') or (int(k[5:]) if k.startswith('QASE-') and k[5:].isdigit() else None)
    if direct: return direct
    return (imported_qase_ids() if imported is None else imported).get(k)

def ba_changes(draft):
    """Stage 4 (только чтение): история BA Update по кейсам из output/ba_updates.json для BA marker, фильтра и Diff.
    Ничего не пишет и не входит в fingerprint кейса. base — с чем сравнивать текущий кейс: «до» последнего BA-изменения,
    которое застало согласованную QA версию (approved), иначе «до» первого BA-изменения; у нового кейса base.kind='new'."""
    doc=load(BA_UPDATES,{'updates':[]});cases=draft.get('cases') or [];cur={ckey(c,i):c for i,c in enumerate(cases)}
    disc={str(x.get('id')):x for x in (load(DISCREPANCIES,{'items':[]}).get('items') or []) if isinstance(x,dict)}
    evs={}
    for u in (doc.get('updates') or []) if isinstance(doc,dict) else []:
        if not isinstance(u,dict): continue
        iid=str(u.get('issue_id') or '');ver=u.get('decision_version');iss=disc.get(iid) or {};rv=u.get('reviewer') or {}
        dec=u.get('decision') if u.get('decision') is not None else (iss.get('decision') if iss.get('decision_version')==ver else None)
        common={'issue':iid,'issue_title':iss.get('title') or iss.get('question') or '','decision_version':ver,'decision':dec,
                'decision_ref':u.get('decision_ref') if u.get('decision') is not None else (iss.get('decision_ref') if iss.get('decision_version')==ver else None),
                'run_id':u.get('run_id'),'applied_at':u.get('applied_at'),'reviewer':{'verdict':rv.get('verdict'),'summary':rv.get('summary')}}
        notes=lambda k:[n for n in rv.get('notes') or [] if isinstance(n,dict) and str(n.get('key'))==k]
        for ch in u.get('changed') or []:
            if not isinstance(ch,dict): continue
            k=str(ch.get('key'));evs.setdefault(k,[]).append({**common,'kind':'updated','reason':ch.get('reason'),'before':ch.get('before'),'before_approved':ch.get('before_approved'),
                                                              'after':ch.get('after'),'after_fingerprint':ch.get('after_fingerprint'),'notes':notes(k)})
        for cr in u.get('created') or []:
            if not isinstance(cr,dict): continue
            k=str(cr.get('key'));evs.setdefault(k,[]).append({**common,'kind':'created','reason':cr.get('reason'),'after':cr.get('case'),'after_fingerprint':cr.get('after_fingerprint'),'notes':notes(k)})
        for rp in u.get('remove_proposals') or []:
            if not isinstance(rp,dict): continue
            k=str(rp.get('key'));evs.setdefault(k,[]).append({**common,'kind':'remove_proposal','reason':rp.get('reason'),'status':rp.get('status','pending'),
                                                              'decided_at':rp.get('decided_at'),'decided_by':rp.get('decided_by'),'comment':rp.get('comment')})
    out={};imported=imported_qase_ids() if evs else {}
    for k,ev in evs.items():
        content=[e for e in ev if e['kind'] in ('updated','created')]
        for n,e in enumerate(content):  # старые записи без after: «после» = «до» следующего изменения
            if e.get('after') is None and n+1<len(content) and content[n+1].get('before') is not None: e['after']=content[n+1]['before'];e['after_from']='next_before'
        base=None
        for e in content:
            if e['kind']=='created': base={'kind':'new','issue':e['issue'],'decision_version':e['decision_version']}
            elif base is None or e.get('before_approved') is True:
                b=e.get('before')
                base={'kind':'missing' if b is None else ('approved' if e.get('before_approved') else 'unapproved' if e.get('before_approved') is False else 'unknown'),
                      'case':b,'issue':e['issue'],'decision_version':e['decision_version'],'applied_at':e.get('applied_at')}
        last=content[-1] if content else None;pend=next((e for e in ev if e['kind']=='remove_proposal' and e['status']=='pending'),None)
        out[k]={'key':k,'exists':k in cur,'kind':'new' if any(e['kind']=='created' for e in content) else 'updated' if content else 'removal',
                'latest':{'issue':(last or ev[-1])['issue'],'decision_version':(last or ev[-1])['decision_version']},'base':base,'events':ev,
                'pending_removal':pend,'fingerprint':case_fingerprint(cur[k]) if k in cur else None,'qase_id':qase_id_of(cur[k],imported) if k in cur else None}
    return out

def ba_unapproved():
    """Изменённые и новые кейсы BA Update без согласования QA (Human Approval Gate): AI Reviewer PASS не заменяет Approve."""
    draft=load(DRAFT,{'cases':[]});state=load(STATE,{'reviews':{}});rv=state.get('reviews') or {};out=[]
    pos={ckey(c,i):c for i,c in enumerate(draft.get('cases') or [])}
    for k,info in ba_changes(draft).items():
        if not info['exists'] or info['kind']=='removal': continue
        if effective_review(pos[k],rv.get(k) or {}).get('status')!='approved':
            l=info['latest'];out.append(f"{k}: {'new test case' if info['kind']=='new' else 'test case changed'} by BA Update ({l['issue']} v{l['decision_version']}) awaits QA approval")
    return out

def ba_removal(payload):
    """Stage 4: решение QA по предложению удаления (одно, не массово). confirm — кейс уходит из активного набора
    (cases.json + cases_compact.json + review_state.json + ai_reviews.json) в output/removed_cases.json со снимком, Qase ID,
    причиной и историей; в Qase ничего не удаляется. keep — кейс и его Approval не меняются, предложение закрыто.
    Одна транзакция (txn_write) под _data_lock; устаревшая вкладка (другой fingerprint) или несохранённые правки → 409."""
    key=str(payload.get('key') or '');action=payload.get('action');iid=str(payload.get('issue') or '');ver=payload.get('decision_version')
    if action not in ('confirm','keep'): return 400,{'error':'action must be confirm or keep'}
    if payload.get('confirm') is not True: return 400,{'error':'Explicit QA confirmation is required'}
    comment=str(payload.get('comment') or '').strip()[:2000];P=ba_paths(ACTIVE_JOB)
    with _data_lock:
        if _ba['running']: return 409,{'error':'A BA Update is running — wait until it finishes, then decide.'}
        bdoc=load(P['ba'],{'updates':[]});prop=upd=None
        for u in bdoc.get('updates') or []:
            if isinstance(u,dict) and str(u.get('issue_id'))==iid and u.get('decision_version')==ver:
                for r in u.get('remove_proposals') or []:
                    if isinstance(r,dict) and str(r.get('key'))==key and r.get('status','pending')=='pending': prop,upd=r,u
        if prop is None: return 409,{'error':'This removal proposal was already decided or no longer exists. Reload the page.'}
        draft=load(P['draft'],{'cases':[]});cases=draft.get('cases') or [];keys=[ckey(c,i) for i,c in enumerate(cases)]
        case=cases[keys.index(key)] if key in keys else None
        if case is not None and payload.get('fingerprint')!=case_fingerprint(case):
            return 409,{'error':'The test case changed since this page was loaded. Reload and check it again.'}
        if key in (load(P['session'],{'drafts':{}}).get('drafts') or {}):
            return 409,{'error':f'{key} has unsaved Dashboard edits — save or discard them first.'}
        now=now_iso();hist=(ba_changes(draft).get(key) or {}).get('events') or []
        prop.update(status='confirmed' if action=='confirm' else 'kept',decided_at=now,decided_by='QA',comment=comment)
        doc=load(P['disc'],{'items':[]})
        for x in doc.get('items') or []:
            if isinstance(x,dict) and str(x.get('id'))==iid:
                x['history']=(list(x.get('history') or [])+[{'at':now,'source':'qa','changes':{'removal':{'key':key,'to':prop['status']}},
                    'note':f"QA {'confirmed removal of' if action=='confirm' else 'kept'} {key} (BA Update v{ver})"+(f': {comment}' if comment else '')}])[-100:]
        files=[(P['ba'],bdoc),(P['disc'],doc)]
        if action=='confirm':
            if case is None: return 409,{'error':f'{key} is not in the active test cases any more. Reload the page.'}
            state=load(P['state'],{'reviews':{}});rec=(state.get('reviews') or {}).pop(key,None)
            ai=load(P['ai'],{});ai=ai if isinstance(ai,dict) else {};ai_rec=ai.pop(key,None)
            compact=load(P['compact'],None);ccase=None
            if isinstance(compact,dict):
                ccase=next((x for x in compact.get('cases') or [] if isinstance(x,dict) and x.get('key')==key),None)
                compact={**compact,'cases':[x for x in compact.get('cases') or [] if not (isinstance(x,dict) and x.get('key')==key)]}
            arch=load(P['removed'],{'cases':[]});arch=arch if isinstance(arch,dict) else {'cases':[]};arch.setdefault('cases',[])
            arch['cases'].append({'key':key,'qase_id':qase_id_of(case),'removed_at':now,'removed_by':'QA','reason':prop.get('reason'),'issue':iid,'decision_version':ver,
                                  'run_id':upd.get('run_id'),'qa_comment':comment,'case':case,'compact_case':ccase,'review':rec,'ai_review':ai_rec,'ba_history':hist,
                                  'note':'Removed from the local active set only; the case in Qase (if any) was not changed.'})
            files+=[(P['draft'],{**draft,'cases':[c for k,c in zip(keys,cases) if k!=key]}),(P['state'],state),(P['ai'],ai),(P['removed'],arch)]
            if isinstance(compact,dict): files.append((P['compact'],compact))
        try: txn_write(P,files,'removal-'+time.strftime('%Y%m%d%H%M%S'))
        except Exception as e: return 500,{'error':'Not saved: writing the files failed ('+str(e)[:200]+'); nothing was changed.'}
        drop_draft(key)
    return 200,{'ok':True,'key':key,'status':prop['status']}

def requirements_gate():
    """Human Approval Gate для Requirements Review. Блокирует любой экспорт в Qase (JSON, скачивание, перевод, импорт):
    согласованное решение, ещё не применённое к тест-кейсам (test_update not_started / updating / failed или другой хэш решения);
    вопрос, источники которого изменились по смыслу и решение не переподтверждено (needs_reconfirmation);
    нерассмотренное предложение AI удалить кейс. Записи без test_update (до V2) не блокируют."""
    doc=load(DISCREPANCIES,{'items':[]});reasons=[]
    for x in (doc.get('items') or []) if isinstance(doc,dict) else []:
        if not isinstance(x,dict): continue
        if x.get('needs_reconfirmation'):
            reasons.append(f"{x.get('id')}: sources changed after the agreed resolution, reconfirm it with BA")
        if x.get('status')!='resolved': continue
        tu=x.get('test_update') or {}
        if tu.get('state')=='updating':
            reasons.append(f"{x.get('id')}: test cases are being updated for resolution v{x.get('decision_version') or 1}")
        elif tu.get('state') in TEST_UPDATE_PENDING or (tu and tu.get('decision_hash')!=decision_hash(x.get('decision'))):
            reasons.append(f"{x.get('id')}: agreed resolution v{x.get('decision_version') or 1} is not applied to test cases yet")
    for r in pending_removals():
        reasons.append(f"{r.get('key')}: removal proposed by BA Update ({r.get('issue')} v{r.get('decision_version')}) awaits a QA decision")
    reasons+=ba_unapproved()
    return {'blocked':bool(reasons),'reasons':reasons}

def gate_error():
    g=requirements_gate()
    return ('Export is blocked by Requirements Review — '+'; '.join(g['reasons'][:5])+('…' if len(g['reasons'])>5 else '')+'. Resolve these items in Requirements Review first.') if g['blocked'] else None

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

STALE_MSG='This test case was changed after you opened it (in another tab, by BA Update or by a removal). Nothing was saved. Reload the test case and check the current version; your unsaved edits stay in this browser.'

def stale_check(payload,case,i,state=None):
    """Stage 5: защита от устаревшей вкладки. Клиент присылает версию кейса, которую видел QA: key (case_key),
    fingerprint / base_fingerprint (case_fingerprint той версии) и, для решения, seen_status. Несовпадение → текст ошибки
    (HTTP 409), иначе None. Поля необязательны: скрипты без них работают как раньше; Dashboard присылает их всегда."""
    k=payload.get('key')
    if k is not None and str(k)!=ckey(case,i): return 'The list of test cases changed (another tab removed or added a case). Nothing was saved. Reload the page.'
    fp=payload.get('fingerprint',payload.get('base_fingerprint'))
    if fp is not None and fp!=case_fingerprint(case): return STALE_MSG
    seen=payload.get('seen_status')
    if seen is not None and state is not None:
        cur=effective_review(case,(state.get('reviews') or {}).get(ckey(case,i)) or {}).get('status','pending')
        if seen!=cur: return f'The QA decision of this test case was changed in another tab (now {cur}). Nothing was saved. Reload the test case.'
    return None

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
STORY_RE=re.compile(r'^([A-Z]+)(\d+)-AC-')

def story_of(aid):
    m=STORY_RE.match(str(aid or ''))
    return f'{m.group(1)}-{m.group(2)}' if m else ''

def requirements():
    """AC из work/ac.json (только чтение) для Requirements Review, Evidence кейса и BA/US ID в шапке.
    conflict — причина в ac.json.uncovered помечает противоречие/уточнение. Покрытие не считается."""
    ac_doc=load(AC_DOC,{'items':[],'uncovered':[]})
    reasons={u.get('id'):str(u.get('reason','')) for u in ac_doc.get('uncovered',[]) if isinstance(u,dict)}
    items=[]
    for item in ac_doc.get('items',[]):
        aid=item.get('id');reason=reasons.get(aid,'')
        items.append({'id':aid,'story':story_of(aid),'lines':item.get('lines',''),'kind':item.get('kind',''),'quote':item.get('quote',''),
                      'reason':reason,'conflict':any(m.lower() in reason.lower() for m in DISPUTED_MARKERS)})
    return {'source':ac_doc.get('source',''),'items':items}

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
    if gate_error():  # бизнес-ограничение, а не ошибка сборки: export_meta (готовый/устаревший JSON) не трогаем
        return {'ok':False,'blocked':True,'export':export_status(draft,state),'errors':[gate_error()]}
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

def _claude_call(system,instruction,payload,timeout,model):
    """Один вызов локального Claude Code CLI: JSON на вход, текст ответа на выход. Без инструментов и MCP, во временном каталоге
    (без CLAUDE.md проекта и без сохранения сессии). Используется переводом и BA Update."""
    import subprocess,tempfile
    exe=claude_bin()
    if not exe: raise RuntimeError('Claude Code CLI (claude) not found. Install Claude Code or run this step in chat with Claude.')
    with tempfile.TemporaryDirectory(prefix='qa-cli-') as tmp:
        r=subprocess.run([exe,'-p','--model',model,'--tools','','--strict-mcp-config','--no-session-persistence',
                          '--output-format','json','--system-prompt',system,instruction],
                         input=json.dumps(payload,ensure_ascii=False),cwd=tmp,capture_output=True,text=True,timeout=timeout)
    try: res=json.loads(r.stdout)
    except json.JSONDecodeError: raise RuntimeError('Claude Code CLI failed: '+((r.stderr or r.stdout).strip()[-500:] or f'exit code {r.returncode}'))
    text=str(res.get('result') or '')
    if res.get('is_error') or r.returncode:
        if re.search(r'authenticat|log ?in|oauth|api key',text,re.I):
            raise RuntimeError('Claude Code CLI is not signed in ('+text[:200]+'). Open Terminal, run claude and sign in with /login, then try again.')
        raise RuntimeError('Claude Code CLI error: '+text[:500])
    return text

def _json_object(text,what):
    m=re.search(r'\{.*\}',text,re.S)
    if not m: raise RuntimeError(what+' is not JSON: '+text[:300])
    try: return json.loads(m.group(0))
    except json.JSONDecodeError as e: raise RuntimeError(f'{what} is not valid JSON ({e.msg}): '+text[:300])

def _claude_translate(chunk):
    out=_json_object(_claude_call(TRANSLATE_PROMPT.read_text(encoding='utf-8'),'Translate this JSON:',chunk,TRANSLATE_TIMEOUT_S,
                                  os.environ.get('QA_TRANSLATE_MODEL','sonnet')),'Translation')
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
    if gate_error(): return {'ok':False,'error':gate_error()}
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

# ---------------- BA Update: Apply & Update Test Cases (Requirements Review V2, Stage 3) ----------------
# Кнопка в карточке вопроса → фоновая задача (одна на сервер): решение BA → test-case-generator (режим BA UPDATE, вызов CLI без
# инструментов) → Python-проверки и lint_cases.lint() только для изменённых/новых кейсов → test-case-reviewer (без инструментов) →
# проверка конфликтов → атомарная запись cases.json + cases_compact.json + review_state.json + ba_updates.json + discrepancies.json.
# Любая ошибка — кейсы не меняются, test_update=failed с причиной, Retry Update. В Qase ничего не отправляется.
BA_TIMEOUT_S=int(os.environ.get('QA_BA_TIMEOUT_S','900'))
BA_MODEL=os.environ.get('QA_BA_MODEL','sonnet')
BA_RULE_SECTIONS=('Business rules','Case granularity','Suite structure','Case quality')
BA_KEY_RE=re.compile(r'[A-Z][A-Z0-9]*(?:-[A-Z0-9]+){1,5}')
BA_CASE_FIELDS={'key','ac','title','description','preconditions','postconditions','priority','level','layer','tags','open_questions','steps','suite','platform','work_item'}
PLATFORM_SLUGS={o.get('slug') for o in (load(ROOT/'qa_config.json',{}).get('review_fields') or {}).get('platform',[]) if o.get('slug')}
_ba={'running':None}          # {'job','issue','run_id'} — одна задача BA Update на сервер
_data_lock=threading.RLock()  # запись кейсов/решений из Dashboard и фиксация BA Update не пересекаются

def ba_paths(job):
    b=job_base(job)
    return {'draft':b/'output/draft/cases.json','compact':b/'work/cases_compact.json','state':b/'output/review_state.json','session':b/'output/review_session.json',
            'disc':b/'work/discrepancies.json','ba':b/'output/ba_updates.json','txn':b/'output/.ba_update_txn.json','ac':b/'work/ac.json','ai':b/'output/ai_reviews.json',
            'removed':b/'output/removed_cases.json'}

def ac_tokens(ref):
    return {t.rstrip(':') for t in re.split(r'[;,\s]+',str(ref or '')) if t}

def linked_case_keys(issue,cases):
    """Отправная точка анализа — только существующие связи: affected_test_cases и точные ID AC в source_ref кейса."""
    keys=[ckey(c,i) for i,c in enumerate(cases)];out=[]
    for x in issue.get('affected_test_cases') or []:
        k=str(x.get('key') if isinstance(x,dict) else x)
        if k in keys and k not in out: out.append(k)
    reqs=set(issue.get('affected_requirements') or [])
    for i,c in enumerate(cases):
        if reqs & ac_tokens(c.get('source_ref')) and keys[i] not in out: out.append(keys[i])
    return out

def platform_gaps(compact,cases):
    """D1: до вызова AI — у фичи должна быть Platform (корень cases_compact.json) или Platform у каждого кейса
    (compact или поле Platform в Dashboard). Иначе новый кейс получить Platform не из чего — AI не вызывается.
    Возвращает ключи кейсов без Platform ([] — всё в порядке)."""
    if (compact or {}).get('platform'): return []
    plat_id=(load(ROOT/'qa_config.json',{}).get('platform_field') or {}).get('id',4)
    with_draft={ckey(c,i) for i,c in enumerate(cases) if any(isinstance(f,dict) and f.get('id')==plat_id and f.get('value') for f in c.get('custom_fields') or [])}
    return [x.get('key') for x in (compact or {}).get('cases') or [] if isinstance(x,dict) and not x.get('platform') and x.get('key') not in with_draft]

BA_STOP={w[:6] for w in ('который','которая','которые','должен','должна','должно','нужно','можно','после','перед','только','также','если','этот','этой','этого','этом',
    'когда','чтобы','будет','будут','всегда','сразу','через','клиент','клиента','менеджер','кейса','кейсы','проверить','проверка','открыть','нажать','страница',
    'отображается','ожидаемый','результат','шаг','шаги','with','that','this','from','have','after','before','should','must','will','when','client','test','case')}
def _stems(text):
    return {w[:6] for w in re.findall(r'[A-Za-zА-Яа-яЁё][A-Za-zА-Яа-яЁё0-9-]{3,}',str(text or '').lower())}-BA_STOP

def impact_candidates(issue,current,linked,related,ba_doc,limit=5):
    """D3: дополнительные потенциально затронутые кейсы без прямой связи issue → AC → кейс (детерминированно, без AI):
    общие AC с источниками вопроса, кейсы, изменённые по связанным решениям BA, и совпадение терминов вопроса/решения
    с текстом кейса (термины, встречающиеся почти во всех кейсах, не учитываются). Генератор получает их целиком."""
    refs={t for s in issue.get('sources') or [] if isinstance(s,dict) for t in ac_tokens(s.get('reference'))}
    ac_set=set(issue.get('affected_requirements') or [])|{t for t in refs if re.search(r'AC-\d+$',t)}
    rel_ids={r.get('id') for r in related}
    by_rel={c['key'] for u in (ba_doc or {}).get('updates') or [] if u.get('issue_id') in rel_ids for c in (u.get('changed') or [])+(u.get('created') or [])}
    q=' '.join(str(x or '') for x in (issue.get('title'),issue.get('question'),issue.get('context'),issue.get('decision')))
    q+=' '+' '.join(str(s.get('quote') or '')+' '+' '.join(map(str,s.get('values') or [])) for s in issue.get('sources') or [] if isinstance(s,dict))
    qs=_stems(q);texts={k:_stems(' '.join([c.get('title') or '',c.get('description') or '',c.get('preconditions') or '']+[' '.join(map(str,st)) for st in c.get('steps') or []])) for k,c in current.items()}
    n=max(len(texts),1);common={w for w in qs if sum(w in t for t in texts.values())>max(2,n*0.6)}
    out=[]
    for k,c in current.items():
        if k in linked: continue
        ac=sorted(ac_set&set(c.get('ac') or []));hits=sorted((qs&texts[k])-common);why=[]
        if ac: why.append('shares '+', '.join(ac))
        if k in by_rel: why.append('changed by a related BA decision')
        if len(hits)>=3: why.append('mentions '+', '.join(hits[:6]))
        if why: out.append((3*len(ac)+3*(k in by_rel)+len(hits),k,'; '.join(why)))
    return [{'key':k,'reason':why} for _,k,why in sorted(out,key=lambda x:(-x[0],x[1]))[:limit]]

def ba_rules_excerpt():
    text=(ROOT/'QA_AGENT_RULES.md').read_text(encoding='utf-8')
    return '\n\n'.join(part.strip() for part in re.split(r'(?m)^(?=## )',text) if any(part.startswith('## '+h) for h in BA_RULE_SECTIONS))

def ba_agent_prompt(name,mode):
    """Системный промпт = существующий агент (.claude/agents/<name>.md) + выдержка QA_AGENT_RULES.md. Новых агентов нет."""
    body=re.sub(r'\A---.*?---\s*','',(ROOT/f'.claude/agents/{name}.md').read_text(encoding='utf-8'),flags=re.S)
    return (f'MODE: {mode}. Tool-less call: you cannot read files, run scripts or contact any service (Qase included); everything you need '
            'is in the input JSON. Follow the «BA UPDATE» section of the instructions below and reply with exactly one JSON object, no prose.\n\n'
            +body+'\n\n# QA_AGENT_RULES.md (excerpt)\n\n'+ba_rules_excerpt())

def ba_script(cmd,payload,job):
    import subprocess
    env=os.environ.copy()
    if job=='legacy': env.pop('QA_JOB',None)
    else: env['QA_JOB']=job
    r=subprocess.run([sys.executable,'scripts/ba_update.py',cmd],input=json.dumps(payload,ensure_ascii=False),cwd=ROOT,env=env,capture_output=True,text=True,timeout=180)
    if r.returncode: raise RuntimeError(f'ba_update.py {cmd} failed: '+(r.stderr or r.stdout).strip()[-800:])
    return json.loads(r.stdout)

def _file_hash(path):
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None

def related_issues(doc,issue,ac_ids,keys):
    """Другие вопросы Requirements Review по тем же AC / кейсам: согласованные решения нельзя нарушать, открытые — нельзя молча решать."""
    out=[]
    for x in doc.get('items') or []:
        if not isinstance(x,dict) or x.get('id')==issue.get('id'): continue
        if set(x.get('affected_requirements') or []) & ac_ids or {str(k) for k in x.get('affected_test_cases') or [] if not isinstance(k,dict)} & keys:
            out.append({k:x.get(k) for k in ('id','type','title','question','status','decision','decision_version')})
    return out

def ba_signature(items):
    return sorted((x['id'],x.get('status'),x.get('decision_version'),decision_hash(x.get('decision'))) for x in items)

def compact_for_save(case,key):
    """Ручная правка QA → новый work/cases_compact.json (те же правила, что у BA Update: ba_update.py to_compact).
    (200, compact) — правка переносится без потерь; (200, None) — compact нет (старый формат), сохраняется только draft;
    иначе ошибка: ничего не пишется, введённые данные остаются в форме Dashboard."""
    if not COMPACT.exists(): return 200,None
    compact=load(COMPACT,None)
    if not isinstance(compact,dict) or not isinstance(compact.get('cases'),list):
        return 409,{'error':'Not saved: work/cases_compact.json is not readable, so the edit cannot be kept in both files. Your edits stay in the form.'}
    if key not in {x.get('key') for x in compact['cases'] if isinstance(x,dict)}:
        return 409,{'error':f'Not saved: {key} is not in work/cases_compact.json, so build_qase.py would lose the edit. Your edits stay in the form.'}
    try: conv=ba_script('to_compact',{'cases':[case],'compact':compact},ACTIVE_JOB)
    except Exception as e: return 500,{'error':'Not saved: the edit could not be converted for work/cases_compact.json ('+str(e)[:300]+'). Your edits stay in the form.'}
    lossy=(conv.get('lossy') or {}).get(key)
    if lossy:
        return 422,{'error':'Not saved: these fields cannot be stored in work/cases_compact.json without loss: '+', '.join(lossy[:8])+'. Your edits stay in the form; change or revert these fields and save again.','lossy':lossy}
    new=conv['cases'][0]
    return 200,{**compact,'cases':[new if isinstance(x,dict) and x.get('key')==key else x for x in compact['cases']]}

def txn_write(P,files,run_id):
    """Согласованная запись нескольких файлов: всё готовится во временных файлах, оригиналы копируются, журнал фиксирует операцию.
    Сбой посередине → откат к оригиналам (txn_rollback), в т.ч. после перезапуска сервера по оставшемуся журналу."""
    journal={'run_id':run_id,'started_at':now_iso(),'files':[]}
    for path,value in files:
        path.parent.mkdir(parents=True,exist_ok=True)
        tmp=path.with_name(path.name+'.ba-new');tmp.write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf-8')
        bak=path.with_name(path.name+'.ba-bak') if path.exists() else None
        if bak: shutil.copy2(path,bak)
        journal['files'].append({'path':str(path),'tmp':str(tmp),'backup':str(bak) if bak else None})
    write(P['txn'],journal)
    hook=os.environ.get('QA_BA_TEST_FAIL_AT','')  # только для автотестов: имитация сбоя записи / падения процесса
    try:
        for n,f in enumerate(journal['files']):
            if hook==f'replace:{n}': raise OSError('Simulated write failure')
            if hook==f'crash:{n}': os._exit(3)
            os.replace(f['tmp'],f['path'])
    except Exception:
        txn_rollback(P);raise
    for f in journal['files']:
        if f['backup']: Path(f['backup']).unlink(missing_ok=True)
    P['txn'].unlink(missing_ok=True)

def txn_rollback(P):
    journal=load(P['txn'],None)
    if not journal: return False
    for f in journal.get('files') or []:
        path=Path(f['path'])
        if f.get('backup') and Path(f['backup']).exists(): os.replace(f['backup'],path)
        elif not f.get('backup'): path.unlink(missing_ok=True)
        Path(f['tmp']).unlink(missing_ok=True)
    P['txn'].unlink(missing_ok=True)
    return True

def ba_set_update(P,iid,run_id,**fields):
    """Меняет test_update только своего запуска (run_id): если решение пересохранили во время обновления, состояние новой версии
    не перезаписывается — запуск отмечается в last_run и истории."""
    with _data_lock:
        doc=load(P['disc'],{'items':[]});x=next((i for i in doc.get('items') or [] if isinstance(i,dict) and str(i.get('id'))==str(iid)),None)
        if x is None: return None
        tu=dict(x.get('test_update') or {})
        if tu.get('run_id')==run_id: tu.update(fields)
        else: tu['last_run']=fields.get('last_run') or tu.get('last_run')
        x['test_update']=tu
        if fields.get('history_note'):
            tu.pop('history_note',None)
            x['history']=(list(x.get('history') or [])+[{'at':now_iso(),'source':'ba_update','changes':{'test_update':{'from':'updating','to':tu.get('state')}},'note':fields['history_note']}])[-100:]
        write(P['disc'],doc);return x

def recover_ba_updates(job=None):
    """После перезапуска Dashboard: незавершённая запись откатывается по журналу, обновление не остаётся в updating навсегда."""
    job=job or ACTIVE_JOB;P=ba_paths(job)
    with _data_lock:
        rolled=txn_rollback(P) if P['txn'].exists() else False
        run=_ba['running']
        doc=load(P['disc'],{'items':[]});changed=False
        for x in doc.get('items') or [] if isinstance(doc,dict) else []:
            tu=(x.get('test_update') or {}) if isinstance(x,dict) else {}
            if tu.get('state')=='updating' and not (run and run['job']==job and run['run_id']==tu.get('run_id')):
                msg='Update was interrupted (Dashboard restarted or the process stopped). Test cases were not changed. Click Retry Update.'
                tu.update(state='failed',finished_at=now_iso(),errors=[msg],last_run={**(tu.get('last_run') or {}),'outcome':'failed','errors':[msg],'finished_at':now_iso()})
                x['history']=(list(x.get('history') or [])+[{'at':now_iso(),'source':'ba_update','changes':{'test_update':{'from':'updating','to':'failed'}},'note':msg+(' Partial write rolled back.' if rolled else '')}])[-100:]
                changed=True
        if changed: write(P['disc'],doc)

def ba_validate_generation(out,current,version,lossy,linked,allowed=None,platforms=None):
    """Детерминированная проверка ответа генератора (до ревьюера и до записи). current — все кейсы в компактном виде.
    allowed — кейсы, полное содержимое которых генератор получил: менять / предлагать к удалению можно только их; прочие
    ключи возвращаются в needs (сервер один раз передаёт их целиком и повторяет вызов). platforms — (Platform фичи,
    Platform существующих кейсов): у фичи без Platform новый кейс обязан взять одну из Platform существующих кейсов."""
    errs=[];needs=[];allowed=set(current) if allowed is None else set(allowed)
    if not isinstance(out,dict): return None,['Generator answer is not a JSON object'],[]
    outcome=out.get('outcome');rationale=str(out.get('rationale') or '').strip()
    for r in out.get('needs_context') or []:
        k=str((r.get('key') if isinstance(r,dict) else r) or '')
        if k in current and k not in allowed and k not in needs: needs.append(k)
    if outcome=='needs_context' and needs: return None,[],needs
    if outcome not in ('changes','no_changes'): errs.append('outcome must be changes or no_changes')
    if not rationale: errs.append('rationale is required')
    if out.get('decision_version')!=version: errs.append(f'decision_version {out.get("decision_version")!r} does not match the current resolution v{version}')
    upd=out.get('updated') or [];new=out.get('created') or [];rem=out.get('remove_proposals') or []
    if not all(isinstance(v,list) for v in (upd,new,rem)): return None,errs+['updated / created / remove_proposals must be lists'],needs
    if outcome=='no_changes' and (upd or new or rem): errs.append('no_changes must not contain updated, created or remove_proposals')
    res={'updated':[],'created':[],'remove_proposals':[],'rationale':rationale,'outcome':outcome};seen=set()
    def check_case(c,key,what):
        e=[]
        if not isinstance(c,dict): return [f'{what}: case must be an object']
        extra=set(c)-BA_CASE_FIELDS
        if extra: e.append(f'{what}: fields not allowed in a compact case: {", ".join(sorted(extra))} (Qase ID, status and Qase fields are set by Python and QA)')
        if c.get('key')!=key: e.append(f'{what}: case key must stay {key}')
        if not isinstance(c.get('steps'),list) or not c['steps'] or not all(isinstance(st,list) and len(st)==3 for st in c['steps']): e.append(f'{what}: steps must be [action, data, expected_result]')
        return e
    for u in upd:
        k=str((u or {}).get('key') or '')
        if k not in current: errs.append(f'updated: unknown test case {k or "(no key)"} — new cases go to created'); continue
        if k not in allowed:
            if k not in needs: needs.append(k)
            continue
        if k in seen: errs.append(f'{k}: listed twice'); continue
        seen.add(k)
        if not str(u.get('reason') or '').strip(): errs.append(f'{k}: reason is required for every changed case')
        if k in lossy: errs.append(f'{k}: has Dashboard-only fields ({", ".join(lossy[k][:5])}) that the compact format cannot keep — update it manually')
        e=check_case(u.get('case'),k,k);errs+=e
        if not e and json.dumps(u['case'],sort_keys=True,ensure_ascii=False)!=json.dumps(current[k],sort_keys=True,ensure_ascii=False):
            res['updated'].append({'key':k,'reason':str(u['reason']).strip(),'case':u['case'],'linked':k in linked})
    for n in new:
        c=(n or {}).get('case') if isinstance(n,dict) else None;k=str((c or {}).get('key') or '') if isinstance(c,dict) else ''
        if not BA_KEY_RE.fullmatch(k) or k.startswith('QASE-'): errs.append(f'created: key {k or "(none)"} must look like FEATURE-AREA-NNN and must not be a Qase ID'); continue
        if k in current or k in seen: errs.append(f'created: key {k} already exists'); continue
        seen.add(k)
        if not str(n.get('reason') or '').strip(): errs.append(f'{k}: reason is required for a new case')
        e=check_case(c,k,k)
        if not e and platforms is not None:
            root,have=platforms;p=c.get('platform')
            if p and p not in PLATFORM_SLUGS: e.append(f'{k}: platform {p!r} must be one of {", ".join(sorted(PLATFORM_SLUGS))}')
            elif not root and not p: e.append(f'{k}: the feature has no Platform — a new case must set platform to one of the existing cases\' platforms ({", ".join(sorted(have)) or "none"})')
            elif not root and p not in have: e.append(f'{k}: platform {p!r} is not used by any existing case of this feature ({", ".join(sorted(have))}) — not invented')
        errs+=e
        if not e: res['created'].append({'key':k,'reason':str(n['reason']).strip(),'case':c})
    for r in rem:
        k=str((r or {}).get('key') or '') if isinstance(r,dict) else ''
        if k not in current: errs.append(f'remove_proposals: unknown test case {k or "(no key)"}'); continue
        if k not in allowed:
            if k not in needs: needs.append(k)
            continue
        if k in seen: errs.append(f'{k}: cannot be changed and proposed for removal at once'); continue
        if not str(r.get('reason') or '').strip(): errs.append(f'{k}: reason is required for a removal proposal'); continue
        seen.add(k);res['remove_proposals'].append({'key':k,'reason':str(r['reason']).strip(),'status':'pending'})
    if outcome=='changes' and not (res['updated'] or res['created'] or res['remove_proposals']) and not errs and not needs:
        res['outcome']='no_changes'  # генератор вернул кейсы без изменений
    return res,errs,needs

def _ba_worker(job,iid,run_id):
    P=ba_paths(job);step={'v':'preparing'}
    def progress(name): step['v']=name;ba_set_update(P,iid,run_id,step=name);touch()
    def fail(errors,**extra):
        msg=[str(e)[:1500] for e in errors][:30]
        last={'run_id':run_id,'outcome':'failed','step':step['v'],'errors':msg,'finished_at':now_iso(),**extra}
        ba_set_update(P,iid,run_id,state='failed',finished_at=now_iso(),errors=msg,last_run=last,history_note=f'BA Update failed at {step["v"]}: '+'; '.join(msg)[:400]+' Test cases were not changed.')
        print(f'✗ BA Update {iid}: '+'; '.join(msg)[:300],flush=True)
    try:
        # 1. Снимок данных и контекст
        draft=load(P['draft'],{'cases':[]});compact=load(P['compact'],None);state=load(P['state'],{'reviews':{}})
        doc=load(P['disc'],{'items':[]});ac_doc=load(P['ac'],{'items':[]})
        if not compact: return fail(['work/cases_compact.json not found: BA Update keeps cases.json and cases_compact.json in sync'])
        issue=next((x for x in doc.get('items') or [] if isinstance(x,dict) and str(x.get('id'))==iid),None)
        if not issue: return fail(['Requirements issue not found'])
        version=issue.get('decision_version');dhash=decision_hash(issue.get('decision'))
        cases=draft.get('cases') or [];keys=[ckey(c,i) for i,c in enumerate(cases)];by_key=dict(zip(keys,cases))
        snap={k:case_fingerprint(c) for k,c in by_key.items()}
        linked=linked_case_keys(issue,cases)
        conv=ba_script('to_compact',{'cases':cases,'compact':compact},job)
        current={c['key']:c for c in conv['cases']};lossy=conv.get('lossy') or {}
        ac_scope=set(issue.get('affected_requirements') or []).union(*[set(current[k].get('ac') or []) for k in linked]) if linked else set(issue.get('affected_requirements') or [])
        related=related_issues(doc,issue,ac_scope,set(linked));rel_sig=ba_signature(related)
        feature={'suite_path':compact.get('suite_path'),'work_item':compact.get('work_item'),'platform':compact.get('platform')}
        acs=[{k:a.get(k) for k in ('id','quote','kind')} for a in ac_doc.get('items',[])[:300] if isinstance(a,dict)]
        iss={k:issue.get(k) for k in ('id','type','title','question','context','sources','affected_requirements','impact')}
        dec={'text':issue.get('decision'),'version':version,'reference':issue.get('decision_ref')}
        # Impact analysis (D3): прямые связи + кандидаты по AC источников, связанным решениям BA и тексту; их генератор получает целиком
        cands=impact_candidates({**issue,'decision':issue.get('decision')},current,set(linked),related,load(P['ba'],{'updates':[]}))
        platforms=(compact.get('platform'),{x.get('platform') for x in current.values() if x.get('platform')})
        def gen_input(cands):
            full=set(linked)|{x['key'] for x in cands}
            return {'mode':'BA_UPDATE','feature':feature,'issue':iss,'decision':dec,'linked_cases':[current[k] for k in linked],
                    'candidate_cases':[{'reason':x['reason'],'case':current[x['key']]} for x in cands],
                    'other_cases':[{f:current[k].get(f) for f in ('key','title','ac','level','suite','platform')} for k in keys if k not in full],
                    'acceptance_criteria':acs,'related_issues':related},full
        # 2. Generator (не больше двух вызовов: второй — только если ему нужно полное содержимое ещё каких-то кейсов)
        for attempt in (1,2):
            gen_in,full=gen_input(cands)
            progress('generating')
            out=_json_object(_claude_call(ba_agent_prompt('test-case-generator','BA_UPDATE_GENERATOR'),'BA UPDATE: update the test cases for this agreed resolution. Input JSON:',
                                          gen_in,BA_TIMEOUT_S,BA_MODEL),'Generator answer')
            progress('validating')
            res,errs,needs=ba_validate_generation(out,current,version,lossy,linked,full,platforms)
            if not needs: break
            if attempt==2:
                return fail([f'Generator wants to change {", ".join(needs)} without having its full content, so nothing was written. Retry Update; '
                             'if it repeats, link these test cases to the question (affected test cases) and apply again.'])
            cands=cands+[{'key':k,'reason':'requested by the AI Generator'} for k in needs if k not in full]
        if errs: return fail(['Generator answer rejected: '+e for e in errs])
        if res['outcome']=='no_changes':
            last={'run_id':run_id,'outcome':'no_changes','rationale':res['rationale'],'finished_at':now_iso(),'linked':linked,'decision_version':version}
            ba_set_update(P,iid,run_id,state='not_started',finished_at=now_iso(),errors=[],last_run=last,
                          history_note='BA Update: AI found no test case changes needed — waiting for QA confirmation.')
            print(f'✓ BA Update {iid}: изменений не требуется (ждёт подтверждения QA).',flush=True);return
        changed={u['key']:u for u in res['updated']};created={n['key']:n for n in res['created']}
        cand={**compact,'cases':[]};base={**compact,'cases':[]}
        for c in compact.get('cases') or []:
            k=c.get('key');base['cases'].append(current.get(k,c) if k in changed else c)
            cand['cases'].append(changed[k]['case'] if k in changed else c)
        missing=[k for k in changed if k not in {c.get('key') for c in compact.get('cases') or []}]
        for k in missing: base['cases'].append(current[k]);cand['cases'].append(changed[k]['case'])
        cand['cases']+=[n['case'] for n in res['created']]
        lint=ba_script('lint',{'base':base,'cand':cand,'only':list(changed)+list(created)},job)
        if lint['new_errors']: return fail(['Lint (lint_cases.py --only): '+e for e in lint['new_errors']])
        # 3. Reviewer — только изменённые и новые кейсы
        rev={'verdict':'PASS','summary':'Only removal proposals: the test cases themselves are not changed.','findings':[]}
        if changed or created:
            progress('reviewing')
            rev_in={'mode':'BA_UPDATE_REVIEW','feature':feature,'issue':iss,'decision':dec,
                    'changes':[{'key':k,'reason':u['reason'],'before':current[k],'after':u['case']} for k,u in changed.items()],
                    'created':[{'reason':n['reason'],'case':n['case']} for n in res['created']],'remove_proposals':res['remove_proposals'],
                    'other_cases':[{f:current[k].get(f) for f in ('key','title','ac','level','suite')} for k in keys if k not in changed],
                    'acceptance_criteria':acs,'related_issues':related}
            rev=_json_object(_claude_call(ba_agent_prompt('test-case-reviewer','BA_UPDATE_REVIEWER'),'BA UPDATE REVIEW: check only these changed and new test cases. Input JSON:',
                                          rev_in,BA_TIMEOUT_S,BA_MODEL),'Reviewer answer')
            if not isinstance(rev,dict) or rev.get('verdict') not in ('PASS','NEEDS_FIX','NEEDS_CLARIFICATION'):
                return fail(['Reviewer answer has no valid verdict (PASS / NEEDS_FIX / NEEDS_CLARIFICATION)'])
            fs=[x for x in rev.get('findings') or [] if isinstance(x,dict)]
            blocking=[x for x in fs if x.get('blocking') is not False];notes=[x for x in fs if x.get('blocking') is False]
            # D2: блокируют только замечания по самому изменению; замечания вне scope BA Update (blocking: false) сохраняются как заметки
            if (rev['verdict']!='PASS' and (blocking or not fs)) or (rev['verdict']=='PASS' and blocking):
                f=[f"{x.get('key','')}: {x.get('comment','')}".strip(': ') for x in blocking]
                return fail([f"Reviewer verdict {rev['verdict']}: {rev.get('summary') or ''}".strip()]+f+([f'Not blocking: {len(notes)} note(s) outside this update'] if notes else []),
                            reviewer={'verdict':rev['verdict'],'summary':rev.get('summary'),'findings':fs[:30]})
            rev={**rev,'notes':notes[:30]}
        # 4. Сборка новых файлов (во временной памяти) и проверка конфликтов перед записью
        progress('saving')
        conv=ba_script('to_draft',{'compact':cand,'keys':list(changed)+list(created),'old':{k:by_key[k] for k in changed}},job)['cases']
        with _data_lock:
            doc2=load(P['disc'],{'items':[]});issue2=next((x for x in doc2.get('items') or [] if isinstance(x,dict) and str(x.get('id'))==iid),None) or {}
            draft2=load(P['draft'],{'cases':[]});state2=load(P['state'],{'reviews':{}});sess=load(P['session'],{'drafts':{}})
            cases2=draft2.get('cases') or [];keys2=[ckey(c,i) for i,c in enumerate(cases2)];by2=dict(zip(keys2,cases2))
            conflicts=[]
            if issue2.get('status')!='resolved' or issue2.get('decision_version')!=version or decision_hash(issue2.get('decision'))!=dhash:
                conflicts.append(f'the agreed resolution changed during the update (now v{issue2.get("decision_version")})')
            if (issue2.get('test_update') or {}).get('run_id')!=run_id: conflicts.append('another update or decision replaced this run')
            if ba_signature(related_issues(doc2,issue2 or issue,ac_scope,set(linked)))!=rel_sig: conflicts.append('a related Requirements Review decision changed during the update')
            for k in set(linked)|set(changed)|{r['key'] for r in res['remove_proposals']}:
                if k not in by2 or case_fingerprint(by2[k])!=snap.get(k): conflicts.append(f'{k} was edited in Dashboard during the update')
                if k in (sess.get('drafts') or {}): conflicts.append(f'{k} has unsaved Dashboard edits — save or discard them')
            for k in created:
                if k in by2: conflicts.append(f'{k} already exists')
            # compact перечитывается: правки QA в других кейсах, сохранённые во время обновления, не затираются
            compact2=load(P['compact'],None) or {};c2={x.get('key'):x for x in compact2.get('cases') or [] if isinstance(x,dict)}
            c1={x.get('key'):x for x in compact.get('cases') or [] if isinstance(x,dict)}
            if any(compact2.get(f)!=compact.get(f) for f in ('platform','work_item','suite_path')): conflicts.append('work/cases_compact.json was regenerated during the update')
            for k in set(changed)|{r['key'] for r in res['remove_proposals']}:
                if c2.get(k)!=c1.get(k): conflicts.append(f'{k} changed in work/cases_compact.json during the update')
            gone=removed_keys(P)
            for k in created:
                if k in c2: conflicts.append(f'{k} already exists in work/cases_compact.json')
                if k in gone: conflicts.append(f'{k} was removed earlier (output/removed_cases.json) — a new test case needs a new key')
            if conflicts: return fail(['Conflict — nothing was written: '+c for c in conflicts])
            now=now_iso()
            new_cases=[conv[k] if k in changed else c for k,c in zip(keys2,cases2)]+[conv[k] for k in created]
            reviews=dict(state2.get('reviews') or {})
            for k in changed:  # Approval сбрасывается только у изменённых кейсов; новые — Pending (без записи)
                prev=reviews.get(k) or {}
                reviews[k]={'status':'pending','comment':prev.get('comment',''),'edited':True,'ba_update':{'issue':iid,'decision_version':version,'run_id':run_id}}
            bdoc=load(P['ba'],{'updates':[]});bdoc.setdefault('updates',[])
            # Stage 4: снимки before/after и было ли «до» согласовано QA — база Diff «относительно последней согласованной версии»
            prev_ok={k:(state2.get('reviews') or {}).get(k,{}).get('status')=='approved' and (state2.get('reviews') or {}).get(k,{}).get('fingerprint')==snap[k] for k in changed}
            bdoc['updates'].append({'run_id':run_id,'issue_id':iid,'decision_version':version,'decision_hash':dhash,'decision':dec.get('text'),'decision_ref':dec.get('reference'),
                'applied_at':now,'rationale':res['rationale'],
                'changed':[{'key':k,'reason':u['reason'],'linked':u['linked'],'before':by_key[k],'before_fingerprint':snap[k],'before_approved':prev_ok[k],
                            'after':conv[k],'after_fingerprint':case_fingerprint(conv[k])} for k,u in changed.items()],
                'created':[{'key':k,'reason':n['reason'],'case':conv[k],'after_fingerprint':case_fingerprint(conv[k])} for k,n in created.items()],
                'remove_proposals':res['remove_proposals'],'reviewer':{'verdict':rev.get('verdict'),'summary':rev.get('summary'),'findings':(rev.get('findings') or [])[:30],'notes':rev.get('notes') or []},
                'candidates':cands,
                'lint_warnings':lint['warnings'][:30]})
            last={'run_id':run_id,'outcome':'updated','decision_version':version,'rationale':res['rationale'],'finished_at':now,'changed':list(changed),'created':list(created),
                  'remove_proposals':[{'key':r['key'],'reason':r['reason']} for r in res['remove_proposals']],'reviewer':{'verdict':rev.get('verdict'),'summary':rev.get('summary'),'notes':rev.get('notes') or []},'candidates':[x['key'] for x in cands]}
            tu={**(issue2.get('test_update') or {}),'state':'updated','by':'AI','finished_at':now,'errors':[],'step':'done','decision_version':version,'decision_hash':dhash,'last_run':last}
            items=[{**x,'test_update':tu,'history':(list(x.get('history') or [])+[{'at':now,'source':'ba_update','changes':{'test_update':{'from':'updating','to':'updated'}},
                    'note':f'BA Update v{version}: {len(changed)} changed, {len(created)} new, {len(res["remove_proposals"])} removal proposals. Changed cases need QA review.'}])[-100:]}
                   if isinstance(x,dict) and str(x.get('id'))==iid else x for x in doc2.get('items') or []]
            comp_new={**compact2,'cases':[changed[x['key']]['case'] if isinstance(x,dict) and x.get('key') in changed else x for x in compact2.get('cases') or []]
                                          +[changed[k]['case'] for k in changed if k not in c2]+[n['case'] for n in res['created']]}
            # Прежний AI-вердикт относится к старому содержимому: у изменённых и новых кейсов его заменяет вердикт BA Update Reviewer
            ai=load(P['ai'],{});ai=ai if isinstance(ai,dict) else {}
            for k in list(changed)+list(created):
                ai[k]={'status':'PASS','comment':f'BA Update Reviewer ({iid} v{version}): '+str(rev.get('summary') or 'changes follow the agreed decision'),'evidence':iid,'source':'ba_update'}
            txn_write(P,[(P['compact'],comp_new),(P['draft'],{**draft2,'cases':new_cases}),(P['state'],{**state2,'reviews':reviews}),(P['ba'],bdoc),(P['disc'],{**doc2,'items':items}),(P['ai'],ai)],run_id)
        print(f'✓ BA Update {iid} v{version}: изменено {len(changed)}, новых {len(created)}, предложений удаления {len(res["remove_proposals"])}. В Qase ничего не отправлено.',flush=True)
    except Exception as e:
        fail([str(e)])
    finally:
        if _ba['running'] and _ba['running'].get('run_id')==run_id: _ba['running']=None
        touch()

def start_ba_update(payload):
    """Apply & Update Test Cases. Решение из формы сохраняется (если изменилось) — отдельное Save не требуется."""
    iid=str(payload.get('id') or '')
    with _data_lock:
        recover_ba_updates()
        if _ba['running']: return 409,{'error':f"Another test case update is running ({_ba['running']['issue']}). Wait until it finishes."}
        if _translate['running'] or _qimport['running']: return 409,{'error':'Translation or Qase import is running. Try again when it finishes.'}
        old=find_requirement_issue(iid)
        if old is None: return 404,{'error':'Requirements issue not found in work/discrepancies.json'}
        dec=payload.get('decision')
        if isinstance(dec,str) and (dec.strip()!=str(old.get('decision') or '').strip() or old.get('status')!='resolved' or old.get('needs_reconfirmation')
                                    or str(payload.get('decision_ref') or '').strip()!=str(old.get('decision_ref') or '').strip()):
            code,r=save_resolution(payload)
            if code!=200: return code,r
            old=find_requirement_issue(iid)
        if old.get('status')!='resolved' or not str(old.get('decision') or '').strip(): return 400,{'error':'Enter the agreed implementation first'}
        if old.get('needs_reconfirmation'): return 409,{'error':'Sources changed after this resolution: reconfirm it (Edit resolution → Apply) first'}
        tu=old.get('test_update') or {}
        if tu.get('state') in ('updated','no_changes') and tu.get('decision_hash')==decision_hash(old.get('decision')):
            return 200,{'ok':True,'already':True,'issue':old}
        if not COMPACT.exists(): return 409,{'error':'work/cases_compact.json not found: BA Update keeps cases.json and cases_compact.json in sync'}
        miss=platform_gaps(load(COMPACT,{}),load(DRAFT,{'cases':[]}).get('cases') or [])
        if miss:  # D1: до вызова AI. Решение уже сохранено; Platform сама не подставляется
            v=old.get('decision_version') or 1
            msg=(f'Platform is not set for this feature: work/cases_compact.json has no feature Platform and {len(miss)} test case(s) have no Platform '
                 f'({", ".join(miss[:12])}{" …" if len(miss)>12 else ""}). A new test case would get no Platform, so the AI was not called. '
                 'The agreed resolution is saved. Set Platform for these test cases in Test Cases → Edit → Platform and save, then click Apply again.')
            doc=load(DISCREPANCIES,{'items':[]})
            for x in doc.get('items') or []:
                if isinstance(x,dict) and str(x.get('id'))==iid:
                    x['test_update']={**(x.get('test_update') or {}),'last_run':{'outcome':'blocked','errors':[msg],'platform_missing':miss,'decision_version':v,'finished_at':now_iso()}}
            write(DISCREPANCIES,doc)
            return 409,{'error':msg,'platform_missing':miss,'issue':find_requirement_issue(iid)}
        for f in ('.claude/agents/test-case-generator.md','.claude/agents/test-case-reviewer.md','QA_AGENT_RULES.md'):
            if not (ROOT/f).exists(): return 409,{'error':f'{f} not found'}
        if not claude_bin(): return 409,{'error':'Claude Code CLI (claude) not found. Install Claude Code to run Apply & Update Test Cases.'}
        run_id=time.strftime('%Y%m%d%H%M%S')+'-'+os.urandom(3).hex();now=now_iso()
        v=old.get('decision_version') or 1
        issue=None;doc=load(DISCREPANCIES,{'items':[]})
        for x in doc.get('items') or []:
            if isinstance(x,dict) and str(x.get('id'))==iid:
                x['test_update']={**(x.get('test_update') or {}),'state':'updating','run_id':run_id,'started_at':now,'finished_at':None,'step':'preparing','errors':[],
                                  'decision_version':v,'decision_hash':decision_hash(x.get('decision')),'since':(x.get('test_update') or {}).get('since') or now}
                issue=x
        write(DISCREPANCIES,doc)
        _ba['running']={'job':ACTIVE_JOB,'issue':iid,'run_id':run_id}
    threading.Thread(target=_ba_worker,args=(ACTIVE_JOB,iid,run_id),daemon=True).start()
    return 200,{'ok':True,'issue':issue}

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
    if gate_error(): return {'ok':False,'error':gate_error()}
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
            recover_ba_updates()
            draft=load(DRAFT,{'project':'','cases':[]}); state=load(STATE,{'reviews':{}}); ai=load(AI_REVIEWS,{})
            rv=reviews_by_index(draft,state)
            discrepancies=load(DISCREPANCIES,{'items':[]})
            self.reply({'draft':draft,'state':{'reviews':rv},'ba_changes':ba_changes(draft),'fingerprints':{str(i):case_fingerprint(c) for i,c in enumerate(draft.get('cases',[]))},'removed_cases':[{f:x.get(f) for f in ('key','qase_id','removed_at','reason','issue','decision_version','qa_comment')}|{'title':(x.get('case') or {}).get('title')} for x in (load(job_base(ACTIVE_JOB)/'output/removed_cases.json',{'cases':[]}).get('cases') or []) if isinstance(x,dict)],'validation':{str(i):valid_case(c) for i,c in enumerate(draft.get('cases',[]))},'ai_reviews':ai,'requirements':requirements(),'discrepancies':discrepancies,'session':load_session(),'export':export_status(draft,state),'translation':translation_status(draft,state),'qase_import':qimport_status(draft,state),'requirements_gate':requirements_gate(),'ba_update':{'running':_ba['running'],'removals':pending_removals()},'fields':review_fields(),'jobs':jobs_data(),'active_job':ACTIVE_JOB})
        elif self.path=='/api/export/download':
            # Выдаётся только актуальный и валидный Qase JSON; устаревший — 409 (нужно сформировать заново).
            if _standby['on']: return self.reply({'error':'Server is stopped. Click Start server.','standby':True},503)
            st=export_status(load(DRAFT,{'cases':[]}),load(STATE,{'reviews':{}}))
            if gate_error(): return self.reply({'error':gate_error()},409)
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
            if gate_error(): return self.reply({'error':gate_error()},409)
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
            if self.path in ('/api/save','/api/decision','/api/comment','/api/autosave','/api/requirements_issue','/api/requirements_resolution'):
                _data_lock.acquire();self._locked=True  # освобождается в finally ниже
            if self.path in ('/api/job_select','/api/job_delete','/api/job_create') and _ba['running']:
                return self.reply({'error':'Test cases are being updated (Apply & Update Test Cases). Switch the feature when it finishes.'},409)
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
                    s['drafts'][key]={'case':c,'comment':str(payload.get('comment',''))[:2000],'saved_at':now_iso(),
                                      'base_fingerprint':payload.get('base_fingerprint') or (s['drafts'].get(key) or {}).get('base_fingerprint') or case_fingerprint(draft['cases'][i])}
                write(SESSION,s);return self.reply({'ok':True,'saved_at':now_iso()})
            if self.path=='/api/comment':
                # Комментарий QA без изменения статуса и fingerprint решения.
                draft=load(DRAFT,{'cases':[]});i=payload.get('index')
                if not isinstance(i,int) or not 0<=i<len(draft['cases']):return self.reply({'error':'Invalid index'},400)
                err=stale_check({'key':payload.get('key')},draft['cases'][i],i)
                if err: return self.reply({'error':err,'stale':True},409)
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
                err=stale_check({'key':payload.get('key'),'base_fingerprint':payload.get('base_fingerprint')},draft['cases'][i],i)
                if err: return self.reply({'error':err,'stale':True},409)
                c['case_key']=draft['cases'][i].get('case_key',c.get('case_key'))
                changed=case_fingerprint(c)!=case_fingerprint(draft['cases'][i])
                state=load(STATE,{'reviews':{}});key=ckey(c,i);prev=state['reviews'].get(key) or {}
                comment=payload.get('comment');comment=str(comment)[:2000] if comment is not None else None
                if changed: state['reviews'][key]={'status':'pending','comment':comment if comment is not None else '','edited':True}
                elif comment is not None: state['reviews'][key]={**({'status':'pending'}|prev),'comment':comment}
                files=[]
                if changed:
                    code,res=compact_for_save(c,key)  # правка QA сохраняется и в work/cases_compact.json — build_qase.py её не затрёт
                    if code!=200: return self.reply(res,code)
                    draft['cases'][i]=c;files.append((DRAFT,draft))
                    if res: files.append((COMPACT,res))
                if changed or comment is not None: files.append((STATE,state))
                if files:
                    try: txn_write(ba_paths(ACTIVE_JOB),files,'save-'+time.strftime('%Y%m%d%H%M%S'))  # всё или ничего
                    except Exception as e: return self.reply({'error':'Not saved: writing the files failed ('+str(e)[:200]+'); nothing was changed. Your edits stay in the form — try Save again.'},500)
                drop_draft(key)
                return self.reply({'ok':True,'changed':changed,'validation':valid_case(c),'fingerprint':case_fingerprint(draft['cases'][i])})
            if self.path=='/api/decision':
                draft=load(DRAFT,{'cases':[]});i=payload.get('index');status=payload.get('status')
                if not isinstance(i,int) or not 0<=i<len(draft['cases']) or status not in ('approved','needs_fix','pending'):return self.reply({'error':'Invalid decision'},400)
                state=load(STATE,{'reviews':{}})
                err=stale_check(payload,draft['cases'][i],i,state)
                if err: return self.reply({'error':err,'stale':True},409)
                if status=='approved' and valid_case(draft['cases'][i]):return self.reply({'error':'Fix validation errors before approval'},400)
                key=ckey(draft['cases'][i],i);prev=state['reviews'].get(key) or {}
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
            if self.path=='/api/requirements_resolution':
                code,r=save_resolution(payload);return self.reply(r,code)
            if self.path=='/api/requirements_test_update':
                if payload.get('state')!='no_changes': return self.reply({'error':'Only no_changes can be set from Dashboard'},400)
                with _data_lock:
                    if _ba['running'] and _ba['running']['issue']==str(payload.get('id')): return self.reply({'error':'Test cases are being updated for this question'},409)
                    code,r=mark_tests_unchanged(payload)
                return self.reply(r,code)
            if self.path=='/api/ba_removal':
                code,r=ba_removal(payload);return self.reply(r,code)
            if self.path=='/api/requirements_apply':
                code,r=start_ba_update(payload);return self.reply(r,code)
            if self.path=='/api/export':
                if gate_error(): return self.reply({'error':gate_error()},409)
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
        finally:
            if getattr(self,'_locked',False): self._locked=False;_data_lock.release()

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
