#!/usr/bin/env python3
"""Local-only review dashboard. Writes to Qase only via «Import to Qase» after an explicit confirmation (QASE_API_TOKEN); translation runs the local Claude Code CLI.

v2: статусы ревью хранятся по case_key (стабильно при перегенерации/перестановке кейсов),
наружу отдаются по индексу — index.html не меняется по API.
"""
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path
import json, copy, os, re, shutil, sys, threading, webbrowser, hashlib, hmac, tempfile, time
ROOT=Path(__file__).resolve().parents[1]
# В git worktree jobs/, output/, knowledge/, requirements/<TASK>/ — ссылки на основной checkout: все фичи в одном месте.
sys.path.append(str(ROOT/'scripts'))  # gen_lease (аренда данных фичи), claude_cli и shared_data — модули без зависимости от _common
from shared_data import ensure as _ensure_shared
_ensure_shared(ROOT)
import gen_lease as GL, claude_cli, socket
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
    in_qase=0;job='legacy' if base==ROOT else base.name
    for i,c in enumerate(draft.get('cases',[])):
        st=effective_review(c,rv.get(ckey(c,i),{}),job).get('status','pending')
        counts[st if st in counts else 'pending']+=1
        if c.get('id') is not None or c.get('qase_id') is not None or str(c.get('case_key','')).startswith('QASE-'): in_qase+=1
    ex=export_status(draft,state,job)
    export={'failed':'stale'}.get(ex['state'],ex['state'])  # карточка фичи: ready / unconfirmed / invalid / stale / none
    # Ссылка на папку фичи в Qase (после импорта из Dashboard) — для кнопки на странице Features.
    qi=load(base/'output/approved/qase_import.json',{})
    url=qi.get('feature_suite_url') if qi.get('cases') and str(qi.get('feature_suite_url','')).startswith('https://') else None
    # outdated: кейсы или решения QA изменились после импорта — копия в Qase НЕ обновлена (обновление не поддерживается)
    qase={'url':url,'count':len(qi.get('cases') or {}),'path':' / '.join(x for x in (qi.get('project_title'),'Feature Testing — In Progress',qi.get('feature_title')) if x),
          'outdated':qi.get('fingerprint')!=export_fingerprint(draft,state,job),'state':qimport_status(draft,state,job)['state']} if url else None
    return {**counts,'in_qase':in_qase,'export':export,'export_errors':(ex.get('errors') or [])[:5] if ex['state']=='invalid' else [],'qase':qase,
            'suite_path':[str(x) for x in (draft.get('suite_path') or []) if x],'generation':generation_brief(base)}

def generation_brief(base):
    """Краткое состояние генерации порциями для карточки фичи (без проверки подтверждения — она в /api/data.generation)."""
    g=base/'work/generation';m=load(g/'manifest.json',None);lease=GL.info(g) or {}
    kind=(lease.get('owner') or {}).get('kind')
    if not isinstance(m,dict) and kind not in ('batch_driver','cli'): return None
    out={'lease':kind if kind in ('batch_driver','cli') else None,'operation':lease.get('operation') if kind in ('batch_driver','cli') else None}
    if isinstance(m,dict):
        items=[v for v in (m.get('items') or {}).values() if isinstance(v,dict)];b=[x for x in (m.get('batches') or []) if isinstance(x,dict)]
        out.update(state=m.get('state'),blocked_reason=m.get('blocked_reason'),total=len(items),done=sum(1 for v in items if v.get('status')=='done'),
                   batches={st:sum(1 for x in b if x.get('status')==st) for st in ('done','running','failed','blocked')})
    return out

def jobs_data():
    meta=load(JOBS_INDEX,{'jobs':{}}).get('jobs',{})
    legacy=load(ROOT/'output/draft/cases.json',{'project':'','cases':[]})
    legacy_title=legacy.get('project') or next(iter(legacy.get('suite_path') or []),'') or 'Legacy workspace'
    legacy_src='project' if legacy.get('project') else 'suite_path' if next(iter(legacy.get('suite_path') or []),'') else 'id'
    rows=[{'id':'legacy','title':legacy_title,'title_source':legacy_src,'legacy':True,'cases':len(legacy.get('cases',[])),**job_summary(ROOT,legacy)}]
    jobs=[]
    if JOBS_ROOT.exists():
        for p in JOBS_ROOT.iterdir():
            if p.is_dir() and JOB_ID_RE.fullmatch(p.name):
                d=load(p/'output/draft/cases.json',{'cases':[]})
                m=meta.get(p.name) or {}
                title=m.get('title') or d.get('project') or next(iter(d.get('suite_path') or []),'') or p.name
                # откуда название рабочей папки: suite_path[0] — только запасной вариант (это не папка в Qase), Dashboard помечает его
                title_source='index' if m.get('title') else 'project' if d.get('project') else 'suite_path' if next(iter(d.get('suite_path') or []),'') else 'id'
                created=m.get('created_at') or time.strftime('%Y-%m-%dT%H:%M:%S',time.localtime(p.stat().st_mtime))
                jobs.append({'id':p.name,'title':title,'title_source':title_source,'created_at':created,'cases':len(d.get('cases',[])),**job_summary(p,d)})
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
_restart={'requested':False,'closing':False}  # closing: перезапуск/остановка принят — новые фоновые операции не запускаются
# Режим ожидания («Stop server» из Dashboard): ревью остановлено, API данных отвечает 503, но процесс жив и
# принимает /api/start — поэтому в Dashboard работает кнопка «Start server». Данные уже сохранены до остановки.
# В ожидании действия пользователя не продлевают работу: по истечении таймера бездействия процесс завершается.
_standby={'on':False,'since':None}
STANDBY_ALLOWED_POST=('/api/ping','/api/start','/api/restart','/api/shutdown','/api/stop')

# --- Защита локального API (аудит 2026-12-05) ---
# Посторонняя страница в браузере не должна менять данные: проверяются Host (защита от DNS rebinding), Origin и
# Sec-Fetch-Site (только этот же адрес), Content-Type: application/json (иначе «простой» cross-origin POST без preflight)
# и CSRF-токен в заголовке X-QA-CSRF. Токен выдаёт GET /api/csrf (прочитать его чужой странице не даёт CORS);
# он переживает «Перезапустить сервер» (execv) через переменную окружения QA_REVIEW_CSRF.
CSRF_TOKEN=os.environ.pop('QA_REVIEW_CSRF',None) or os.urandom(24).hex()
CSRF_HEADER='X-QA-CSRF'
JOB_HEADER='X-QA-Job'
JOB_REQUIRED=('/api/export','/api/export_qase','/api/translate','/api/qase/import','/api/export/download','/api/translate/download','/api/cases/download')
JOB_FREE=('/api/ping','/api/stop','/api/start','/api/restart','/api/shutdown','/api/extend','/api/job_select','/api/job_create','/api/job_delete',
          '/','/api/status','/api/csrf','/api/data','/api/qase/projects')
# Запросы, которые выполняются целиком под _data_lock: записи данных, экспорт/перевод/импорт (проверка фичи и захват операции
# атомарны) и переключение фичи (не происходит посреди чужого запроса).
LOCKED_POST=('/api/save','/api/decision','/api/comment','/api/autosave','/api/requirements_issue','/api/requirements_resolution',
             '/api/export','/api/export_qase','/api/translate','/api/qase/import','/api/job_select','/api/job_delete','/api/job_create',
             # проверка фичи и действие под одной блокировкой (повторный аудит 2026-12-05): ID вопросов разных фич могут совпадать
             '/api/qa_fix','/api/requirements_apply','/api/requirements_test_update','/api/ba_removal')
# Запросы, которые пишут файлы фичи: перед ними сервер берёт аренду данных фичи (docs/BATCH_GENERATION_SPEC.md §5), чтобы не
# писать одновременно с драйвером генерации (scripts/batch_gen.py) или другим CLI-скриптом. Не входят: выбор/создание фичи
# (данные фичи не пишутся) и автосохранение черновика (только review_session.json, его не читает и не пишет драйвер).
LEASED_POST=tuple(p for p in LOCKED_POST if p not in ('/api/job_select','/api/job_create','/api/autosave'))

def busy_operation():
    """Идущая фоновая операция (её нельзя прерывать перезапуском или остановкой процесса) или None."""
    q,t,b=_qimport['running'],_translate['running'],_ba['running']  # одно чтение: фоновый поток может сбросить флаг между проверкой и разбором
    if q: return f"Qase import ({q})"
    if t: return f"translation ({t})"
    if b: return 'Fix with AI' if b.get('kind')=='qa_fix' else f"Apply & Update Test Cases ({b.get('issue')})"
    if qa_batch_running(): return 'Fix all with AI'  # между кейсами пакета _ba свободен, но пакет нельзя прерывать
    return None

def closing_error():
    """Перезапуск или остановка процесса уже приняты: новую фоновую операцию запускать нельзя (её убил бы execv/выход)."""
    return 'The server is restarting or stopping. Reload the page and try again.' if _restart['closing'] else None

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
        if busy_operation(): touch(); continue  # фоновая операция (перевод, импорт, BA Update, Fix with AI) не прерывается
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
    """Атомарная запись JSON. Временный файл уникален для каждой записи: параллельные записи одного файла не мешают
    друг другу (общий *.tmp давал FileNotFoundError и смешанное содержимое — аудит 2026-12-05)."""
    path.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(prefix=path.name+'.',suffix='.tmp',dir=str(path.parent))
    try:
        with os.fdopen(fd,'w',encoding='utf-8') as f: f.write(json.dumps(value,ensure_ascii=False,indent=2))
        os.replace(tmp,path)
    except BaseException:
        try: os.unlink(tmp)
        except OSError: pass
        raise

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
    reasons+=qa_fix_gate()
    return {'blocked':bool(reasons),'reasons':reasons}

# ---------------- Генерация порциями (docs/BATCH_GENERATION_SPEC.md §10) ----------------
# Состояние читает сам драйвер: scripts/batch_gen.py status --json (подтверждение плана проверяется по хэшам требований/AC/
# изображений — та же логика, что у run). Результат кэшируется по mtime файлов; аренда читается заново при каждом запросе.
_gen_cache={}
GEN_INPUTS=('req_numbered.md','ac.json','source_registry.json','discrepancies.json','cases_compact.json')

def generation_status(job=None):
    job=job or ACTIVE_JOB;g=gen_dir(job);ls=GL.status(g,LEASE_TTL_S)
    lease=None
    if ls.get('held'):
        cur=ls['lease'];o=cur.get('owner') or {}
        lease={'kind':o.get('kind'),'operation':cur.get('operation'),'since':cur.get('acquired_at'),'heartbeat_at':cur.get('heartbeat_at'),
               'pid':o.get('pid'),'owner_alive':ls.get('owner_alive'),'this_server':job in _leases and o.get('pid')==os.getpid(),
               'recoverable':ls.get('recoverable'),'text':lease_owner_text(cur)}
    if not (g/'manifest.json').exists(): return {'exists':False,'lease':lease}
    files=[g/f for f in ('manifest.json','plan.json','approval.json','compact_edits.json')]+[g.parent/f for f in GEN_INPUTS]+\
          [ROOT/'scripts'/f for f in ('batch_gen.py','generation.py')]
    man=load(g/'manifest.json',{})  # изображения, на которых основано подтверждение плана (их изменение делает его недействительным)
    imgs=((man.get('inputs') or {}).get('images') or {}) if isinstance(man,dict) else {}
    files+=[ROOT/str(x) for x in sorted(imgs) if isinstance(x,str) and '..' not in x][:200]
    sig=_files_sig(files);hit=_gen_cache.get(job)
    if hit and hit[0]==sig: doc=hit[1]
    else:
        import subprocess
        env=os.environ.copy();env.pop('QA_JOB',None)
        args=[sys.executable,str(ROOT/'scripts/batch_gen.py'),'status','--json']+([] if job=='legacy' else ['--job',job])
        try:
            r=subprocess.run(args,cwd=ROOT,env=env,capture_output=True,text=True,timeout=60);doc=json.loads(r.stdout)
            if not isinstance(doc,dict): raise ValueError('not an object')
        except Exception as e:
            doc={'exists':True,'state':'unknown','status_error':'scripts/batch_gen.py status could not run: '+str(e)[:400]}
        _gen_cache[job]=(sig,doc)
    appr=doc.get('approval') or {}
    out={k:doc.get(k) for k in ('exists','run_id','state','blocked_reason','items','batches','assembly','review','status_error')}
    out['approval']={'via':appr.get('via'),'approved_at':appr.get('approved_at'),'valid':not doc.get('approval_problem') and bool(appr),
                     'problem':doc.get('approval_problem')}
    out['lease']=lease
    out['compact']=compact_origin(job,doc)
    out['unavailable']=generation_gate(out)
    return out

def compact_origin(job,doc):
    """Откуда текущий cases_compact.json: собран драйвером (driver), изменён только через Dashboard / BA Update / Fix with AI
    (dashboard), изменён вне их (outside) или отсутствует (none)."""
    cp=job_base(job)/'work/cases_compact.json';sha=file_sha(cp)
    if not sha: return {'state':'none'}
    drv=(doc.get('assembly') or {}).get('driver_sha256')
    if not drv: return {'state':'not_assembled'}
    if sha==drv: return {'state':'driver'}
    ed=load(gen_dir(job)/'compact_edits.json',{});rows=ed.get('edits') if isinstance(ed,dict) else None
    if any(isinstance(r,dict) and r.get('sha256')==sha for r in (rows if isinstance(rows,list) else [])): return {'state':'dashboard'}
    return {'state':'outside'}

def generation_gate(gs):
    """Почему ревью/экспорт/перевод/импорт текущего набора сейчас недоступны из-за генерации (пусто — не мешает)."""
    out=[];ls=gs.get('lease') or {}
    if ls and not ls.get('this_server') and ls.get('kind')!='dashboard':
        out.append('Batch generation is running ('+str(ls.get('operation'))+f", since {ls.get('since')})")
    if not gs.get('exists'): return out
    st=gs.get('state')
    if st!='ready':
        out.append(f"A new test case set is being generated (state: {st}"+(f" — {gs.get('blocked_reason')}" if gs.get('blocked_reason') else '')+
                   '). The cases in Dashboard belong to the previous set or are not reviewed yet; next: '+
                   ('approve the plan in chat (batch_gen.py approve), then batch_gen.py run' if st in ('plan_ready','planning') else 'batch_gen.py run')+
                   ', or start over with batch_gen.py discard --archive')
        return out
    if not gs['approval']['valid']:
        out.append('The approval of the generation plan is no longer valid: '+str(gs['approval']['problem'] or 'no approval')+' — build and approve a new plan')
    if gs['compact']['state']=='outside':
        out.append('work/cases_compact.json was changed outside the batch driver and Dashboard (BA Update / Fix with AI / Save) — the change is not traceable to the approved plan')
    return out

def gate_error():
    gerr=generation_gate(generation_status(ACTIVE_JOB))
    if gerr: return 'Export is blocked by test case generation — '+'; '.join(gerr)+'.'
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

def save_case(payload):
    """Save из Dashboard (и шаг 1 «Save + Fix with AI»): правка QA → cases.json + cases_compact.json + review_state.json одной транзакцией.
    (код, ответ). Ошибка → ничего не записано, правки остаются в форме. Вызывается под _data_lock."""
    draft=load(DRAFT,{'project':'','cases':[]});i=payload.get('index')
    if not isinstance(i,int) or not 0<=i<len(draft['cases']):return 400,{'error':'Invalid index'}
    c=payload.get('case')
    if not isinstance(c,dict):return 400,{'error':'Invalid case'}
    err=stale_check({'key':payload.get('key'),'base_fingerprint':payload.get('base_fingerprint')},draft['cases'][i],i)
    if err: return 409,{'error':err,'stale':True}
    c['case_key']=draft['cases'][i].get('case_key',c.get('case_key'))
    changed=case_fingerprint(c)!=case_fingerprint(draft['cases'][i])
    state=load(STATE,{'reviews':{}});key=ckey(c,i);prev=state['reviews'].get(key) or {}
    comment=payload.get('comment');comment=str(comment)[:2000] if comment is not None else None
    # Пометка QA FIX (изменено AI, ждёт согласования) сохраняется при ручной правке: снимает её только Approve
    if changed: state['reviews'][key]={'status':'pending','comment':comment if comment is not None else '','edited':True,**({'qa_fix':prev['qa_fix']} if prev.get('qa_fix') else {})}
    elif comment is not None: state['reviews'][key]={**({'status':'pending'}|prev),'comment':comment}
    files=[]
    if changed:
        code,res=compact_for_save(c,key)  # правка QA сохраняется и в work/cases_compact.json — build_qase.py её не затрёт
        if code!=200: return code,res
        draft['cases'][i]=c;files.append((DRAFT,draft))
        if res: files.append((COMPACT,res))
    if changed or comment is not None: files.append((STATE,state))
    if files:
        try: txn_write(ba_paths(ACTIVE_JOB),files,'save-'+time.strftime('%Y%m%d%H%M%S'))  # всё или ничего
        except Exception as e: return 500,{'error':'Not saved: writing the files failed ('+str(e)[:200]+'); nothing was changed. Your edits stay in the form — try Save again.'}
    drop_draft(key)
    return 200,{'ok':True,'changed':changed,'validation':valid_case(c),'fingerprint':case_fingerprint(draft['cases'][i])}

LEGACY_EDITED_COMMENT = 'Edited — needs review'  # старый автотекст; теперь вместо него флаг edited

_pkg_cache={}
def package_id(job=None):
    """Пакет требований фичи: sha256 work/req_numbered.md (пишет prepare.py). None — пакета нет (старый формат, кейсы из Qase)."""
    p=job_base(job or ACTIVE_JOB)/'work/req_numbered.md'
    try: st=p.stat()
    except OSError: return None
    sig=(st.st_mtime_ns,st.st_size);hit=_pkg_cache.get(str(p))
    if hit and hit[0]==sig: return hit[1]
    try: v=hashlib.sha256(p.read_bytes()).hexdigest()[:16]
    except OSError: return None
    _pkg_cache[str(p)]=(sig,v);return v

def effective_review(case, record, job=None):
    """Approve действует только для той версии кейса (fingerprint) и того пакета требований (package), которые видел QA.
    Записи без поля package (сделаны до 2026-12-05) пакетом не ограничиваются."""
    if record.get('comment') == LEGACY_EDITED_COMMENT:
        record = {**record, 'comment': '', 'edited': True}
    if record.get('status') == 'approved' and record.get('fingerprint') != case_fingerprint(case):
        return {'status':'pending','comment':'Содержание изменилось: требуется повторное утверждение'}
    if record.get('status') == 'approved' and 'package' in record and record.get('package') != package_id(job):
        return {'status':'pending','comment':'Пакет требований пересоздан (prepare.py): требуется повторное утверждение'}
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

COVERAGE_FIELDS=('id','type','ref','status','relevance','note','blocks','depth')
def source_coverage():
    """Linked-source statuses of the active feature (work/source_registry.json, read only) for Requirements Review →
    Source coverage. An unavailable source is an analysis limitation, not a finding. No registry → empty list."""
    doc=load(job_base(ACTIVE_JOB)/'work/source_registry.json',{})
    rows=doc.get('sources') if isinstance(doc,dict) else None
    return [{k:s.get(k) for k in COVERAGE_FIELDS} for s in (rows if isinstance(rows,list) else []) if isinstance(s,dict)]

# ---------------- Готовность экспорта: текущий lint, один набор кейсов, предупреждения для QA ----------------
# «JSON ready» показывается только когда сборка актуальна И сейчас (а не на момент экспорта) проходят lint и сверка наборов кейсов.
# Открытые вопросы с blocks_development и недоступные источники экспорт не запрещают (правила проекта этого не требуют:
# QA_AGENT_RULES.md → «Requirements Review quality», «Linked sources»), но требуют явного подтверждения QA; подтверждение
# привязано к отпечатку списка предупреждений — новый блокирующий вопрос или источник снова требует подтверждения.
CLOSED_REQ_STATUSES=('resolved','accepted_risk','rejected')  # = scripts/requirements_review.py CLOSED_STATUSES
_lint_cache={}

def _files_sig(paths):
    out=[]
    for p in paths:
        try: st=p.stat();out.append((str(p),st.st_mtime_ns,st.st_size))
        except OSError: out.append((str(p),None))
    return tuple(out)

def lint_status(job=None):
    """Текущий результат scripts/lint_cases.py --check --json (work/lint.md не перезаписывается). Кэш — по mtime входных файлов
    и правил. Без work/cases_compact.json (кейсы из Qase, старый пакет) lint не применим: state skipped."""
    job=job or ACTIVE_JOB;base=job_base(job);compact=base/'work/cases_compact.json'
    if not compact.exists(): return {'state':'skipped','errors':[],'error_count':0,'warning_count':0,'cases':None}
    ac=load(base/'work/ac.json',{});src=ac.get('source') if isinstance(ac,dict) else None
    files=[compact]+[base/'work'/f for f in ('ac.json','source_registry.json','discrepancies.json','test_plan.md')]+\
          [ROOT/'qa_config.json']+[ROOT/'scripts'/f for f in ('lint_cases.py','_common.py','source_links.py','requirements_review.py')]+\
          ([ROOT/src] if isinstance(src,str) and src.strip() else [])
    sig=_files_sig(files);hit=_lint_cache.get(job)
    if hit and hit[0]==sig: return hit[1]
    import subprocess
    env=os.environ.copy();env.pop('QA_JOB',None)
    args=[sys.executable,str(ROOT/'scripts/lint_cases.py'),'--check','--json']+([] if job=='legacy' else ['--job',job])
    try:
        r=subprocess.run(args,cwd=ROOT,env=env,capture_output=True,text=True,timeout=60)
        line=next((l for l in reversed(r.stdout.strip().splitlines()) if l.startswith('{')),None)
        doc=json.loads(line) if line else None
    except Exception as e: doc=None;r=type('R',(),{'stdout':'','stderr':str(e)})()
    if isinstance(doc,dict):
        errs=[str(x) for x in doc.get('errors') or []]
        res={'state':'failed' if errs else 'ok','errors':errs[:50],'error_count':len(errs),'warning_count':len(doc.get('warnings') or []),'cases':doc.get('cases')}
    else:
        res={'state':'error','errors':['lint_cases.py could not run: '+((r.stdout or '')+(r.stderr or '')).strip()[-500:]],'error_count':1,'warning_count':0,'cases':None}
    _lint_cache[job]=(sig,res);return res

def case_set_problems(base,draft):
    """Dashboard и экспорт читают output/draft/cases.json, lint и BA Update — work/cases_compact.json. Разные наборы кейсов —
    счётчики Dashboard, lint и экспорта расходятся; такой экспорт не считается готовым. Без compact — сверять не с чем."""
    doc=load(base/'work/cases_compact.json',None)
    if not isinstance(doc,dict): return []
    ck=[str(c.get('key')) for c in doc.get('cases') or [] if isinstance(c,dict)]
    dk=[ckey(c,i) for i,c in enumerate(draft.get('cases') or [])]
    if sorted(ck)==sorted(dk): return []
    only_d=sorted(set(dk)-set(ck));only_c=sorted(set(ck)-set(dk))
    return [f'Test case sets differ: Dashboard (cases.json) has {len(dk)}, cases_compact.json has {len(ck)}'+
            (f'; only in Dashboard: {", ".join(only_d[:10])}' if only_d else '')+(f'; only in cases_compact.json: {", ".join(only_c[:10])}' if only_c else '')+
            (f'; duplicate keys' if len(set(dk))!=len(dk) or len(set(ck))!=len(ck) else '')+' — rebuild with scripts/build_qase.py']

def export_warnings(job=None):
    """Что QA должен подтвердить перед экспортом: открытые блокирующие вопросы Requirements Review и неполные источники
    (SOURCE_UNAVAILABLE — с AC, оставшимися без покрытия; PENDING — не изучен). SKIPPED_IRRELEVANT / SKIPPED_DEPTH_LIMIT —
    осознанно пропущенные по правилам источники, не предупреждение (видны в Source coverage)."""
    base=job_base(job or ACTIVE_JOB);out=[]
    doc=load(base/'work/discrepancies.json',{'items':[]})
    for x in (doc.get('items') or []) if isinstance(doc,dict) else []:
        if isinstance(x,dict) and x.get('blocks_development') and x.get('status') not in CLOSED_REQ_STATUSES:
            out.append({'kind':'blocking_question','id':str(x.get('id')),'text':f"{x.get('id')}: open blocking question — {str(x.get('title') or x.get('question') or '')[:140]}"})
    ac=load(base/'work/ac.json',{});unc={}
    for u in (ac.get('uncovered') or []) if isinstance(ac,dict) else []:
        for sid in re.findall(r'SOURCE_UNAVAILABLE:(\w+)',str((u or {}).get('reason',''))): unc.setdefault(sid,[]).append(str(u.get('id')))
    reg=load(base/'work/source_registry.json',{})
    for s in (reg.get('sources') or []) if isinstance(reg,dict) else []:
        if not isinstance(s,dict): continue
        sid=str(s.get('id'));st=s.get('status');ref=str(s.get('ref') or '')[:120]
        if st=='SOURCE_UNAVAILABLE':
            b=[str(x) for x in s.get('blocks') or []];acs=sorted(set(unc.get(sid,[])+[x for x in b if x not in ('NONE','ALL')]))
            what=('not compared; the whole story depends on it' if b==['ALL'] else f'AC left without test cases: {", ".join(acs)}' if acs
                  else 'not compared; QA decided no AC depend on it — behaviour defined only there is not verified' if b==['NONE'] else 'no QA decision on dependent AC')
            out.append({'kind':'source_unavailable','id':sid,'blocks':b,'ac':acs,'text':f'{sid} ({s.get("type") or "source"}) unavailable: {what}. {ref}'.strip()})
        elif st=='PENDING':
            out.append({'kind':'source_unread','id':sid,'blocks':[],'ac':[],'text':f'{sid} ({s.get("type") or "source"}) not read yet: {ref}'.strip()})
    return out

def warnings_sig(ws):
    return hashlib.sha256(json.dumps([[w['kind'],w['id'],w.get('blocks') or []] for w in ws],ensure_ascii=False).encode()).hexdigest()[:16] if ws else None

# Журнал подтверждений QA (только дописывается): какой именно список нерешённых пунктов QA разрешил, когда, каким действием и для
# какого набора кейсов/решений (export_fingerprint). export_meta.json хранит только последнее подтверждение и перезаписывается сборкой.
CONFIRMATIONS='output/approved/export_confirmations.json'

def file_sha(p):
    try: return hashlib.sha256(Path(p).read_bytes()).hexdigest()
    except OSError: return None

def record_confirmation(job,rd,fp,via,count):
    path=job_base(job or ACTIVE_JOB)/CONFIRMATIONS;log=load(path,{})
    rows=log.get('confirmations') if isinstance(log,dict) else None
    rows=rows if isinstance(rows,list) else []
    entry={'at':now_iso(),'via':via,'warnings_sig':rd['warnings_sig'],'export_fingerprint':fp,'approved_count':count,
           'items':[{k:w.get(k) for k in ('kind','id','ac','blocks','text')} for w in rd['warnings']]}
    write(path,{'confirmations':rows+[entry]});return entry

def warnings_confirmed(job,rd,fp):
    """Подтвердил ли QA именно текущий список предупреждений для именно этих кейсов/решений (журнал или последняя сборка)."""
    if not rd['warnings_sig']: return True
    base=job_base(job or ACTIVE_JOB);log=load(base/CONFIRMATIONS,{})
    rows=log.get('confirmations') if isinstance(log,dict) else None
    if any(isinstance(e,dict) and e.get('warnings_sig')==rd['warnings_sig'] and e.get('export_fingerprint')==fp for e in (rows if isinstance(rows,list) else [])): return True
    meta=load(base/'output/approved/export_meta.json',{})
    return isinstance(meta,dict) and meta.get('warnings_ack')==rd['warnings_sig'] and meta.get('fingerprint')==fp

def export_readiness(job=None,draft=None):
    """problems — экспорт не готов (lint с ошибками / не запустился, разные наборы кейсов); warnings — нужен явный Confirm QA;
    open_questions — открытые неблокирующие вопросы (только информация)."""
    job=job or ACTIVE_JOB;base=job_base(job)
    if draft is None: draft=load(base/'output/draft/cases.json',{'cases':[]})
    lint=lint_status(job);sets=case_set_problems(base,draft);ws=export_warnings(job)
    if not (base/'work/cases_compact.json').exists() and (base/'work/req_numbered.md').exists() and \
       any(not ckey(c,i).startswith(('QASE-','IMPORTED-')) for i,c in enumerate(draft.get('cases') or [])):
        sets=sets+['work/cases_compact.json is missing although a requirements package exists (prepare.py cleared work/) — '
                   'the test cases belong to the previous package: generate and build them again (scripts/build_qase.py)']
    problems=([f"Lint: {lint['error_count']} error(s) in the current test cases — {'; '.join(lint['errors'][:3])}"+('…' if lint['error_count']>3 else '')] if lint['state'] in ('failed','error') else [])+sets
    problems+=generation_gate(generation_status(job))  # генерация порциями: не завершена / подтверждение плана устарело / правки вне Dashboard
    doc=load(base/'work/discrepancies.json',{'items':[]});items=(doc.get('items') or []) if isinstance(doc,dict) else []
    other=sum(1 for x in items if isinstance(x,dict) and not x.get('blocks_development') and x.get('status') not in CLOSED_REQ_STATUSES)
    return {'lint':lint,'problems':problems,'warnings':ws,'warnings_sig':warnings_sig(ws),'open_questions':other}

def export_fingerprint(draft,state,job=None):
    """Отпечаток всех кейсов и решений QA: любое изменение содержания или решения делает экспорт устаревшим."""
    rv=state.get('reviews',{})
    rows=[[ckey(c,i),case_fingerprint(c),effective_review(c,rv.get(ckey(c,i),{}),job).get('status','pending')] for i,c in enumerate(draft.get('cases',[]))]
    return hashlib.sha256(json.dumps([draft.get('suite_path',[]),rows],ensure_ascii=False).encode()).hexdigest()

def export_status(draft,state,job=None,readiness=None):
    """Состояние Qase JSON для Dashboard: ready — сформирован, валиден, соответствует текущим данным, текущий lint и сверка наборов
    кейсов без ошибок, предупреждения (если есть) подтверждены QA; stale — данные изменились; invalid — сборка актуальна, но
    сейчас не проходит lint / наборы кейсов расходятся (например, правила изменились после экспорта); unconfirmed — появились
    предупреждения, которые QA не подтверждал; failed — сборка не прошла валидацию."""
    job=job or ACTIVE_JOB;base=job_base(job)
    meta=load(base/'output/approved/export_meta.json',{})
    if not meta: return {'state':'none'}
    fresh=meta.get('fingerprint')==export_fingerprint(draft,state,job)
    ok=meta.get('valid') and (base/'output/approved/qase_approved_ru.json').exists()
    st=('ready' if fresh else 'stale') if ok else ('failed' if fresh else 'stale')
    out={k:meta.get(k) for k in ('generated_at','count','total','partial','errors','path')}
    if st=='ready' and meta.get('sha256')!=file_sha(base/'output/approved/qase_approved_ru.json'):
        # Файл изменён после сборки (вручную, другим скриптом) или собран версией без контрольной суммы — его не выдаём за проверенный.
        st='stale';out['errors']=['The Qase JSON file was changed after the Dashboard built it (or was built by an older version) — build it again']
    if st=='ready':
        rd=readiness or export_readiness(job,draft)
        acked=bool(rd['warnings_sig']) and meta.get('warnings_ack')==rd['warnings_sig']
        if rd['problems']: st='invalid';out['errors']=rd['problems']+[f'  {e}' for e in rd['lint']['errors'][:20]]
        elif rd['warnings_sig'] and not acked: st='unconfirmed'
        if acked: out['acknowledged']={'count':len(rd['warnings']),'at':meta.get('warnings_ack_at')}
    return {'state':st,**out}

def run_script(*args):
    import subprocess
    env=os.environ.copy()
    if ACTIVE_JOB=='legacy': env.pop('QA_JOB',None)
    else: env['QA_JOB']=ACTIVE_JOB
    r=subprocess.run([sys.executable,*args],cwd=ROOT,env=env,capture_output=True,text=True,timeout=120)
    return r.returncode,(r.stdout+r.stderr).strip()

def confirmation_needed(rd,ack):
    """Ответ «нужно подтверждение QA» (HTTP 409) или None, если предупреждений нет или QA подтвердил именно этот их список."""
    if not rd['warnings_sig'] or ack==rd['warnings_sig']: return None
    return {'ok':False,'needs_confirmation':True,'warnings':rd['warnings'],'warnings_sig':rd['warnings_sig'],
            'error':f"QA confirmation required: {len(rd['warnings'])} unresolved item(s) (open blocking questions / incomplete sources). "
                    'Nothing was exported. Review them and confirm the export explicitly.',
            'errors':[w['text'] for w in rd['warnings']]}

def build_qase_export(ack=None,internal=False):
    """Программная сборка Qase JSON существующими скриптами (без LLM, без отправки в Qase):
    approved_cases.json (как /api/export) → dashboard_adapter.py approved → validate_qase_cases.py.
    Перед сборкой: текущий lint и сверка наборов кейсов (ошибка — failed), предупреждения — только с подтверждением QA
    (ack = warnings_sig показанного QA списка). Ошибка любого шага — экспорт не помечается готовым; кейсы и решения QA не меняются."""
    draft=load(DRAFT,{'project':'','cases':[]});state=load(STATE,{'reviews':{}});rv=state.get('reviews',{})
    total=len(draft.get('cases',[]));fp=export_fingerprint(draft,state)
    approved=[(i,c) for i,c in enumerate(draft.get('cases',[])) if effective_review(c,rv.get(ckey(c,i),{})).get('status')=='approved']
    invalid=[f"{ckey(c,i)}: {'; '.join(valid_case(c))}" for i,c in approved if valid_case(c)]
    meta={'fingerprint':fp,'generated_at':now_iso(),'count':len(approved),'total':total,'partial':len(approved)<total,'path':str(QASE_JSON.relative_to(ROOT)),'valid':False,'errors':[]}
    def fail(errors):
        meta['errors']=errors[:50];write(EXPORT_META,meta);return {'ok':False,'export':export_status(draft,state),'errors':meta['errors']}
    if gate_error():  # бизнес-ограничение, а не ошибка сборки: export_meta (готовый/устаревший JSON) не трогаем
        return {'ok':False,'blocked':True,'export':export_status(draft,state),'errors':[gate_error()]}
    if not internal and (_translate['running'] or _qimport['running']):  # RU JSON сейчас читают перевод / импорт
        return {'ok':False,'blocked':True,'export':export_status(draft,state),'errors':[f'{busy_operation()} is running — build the Qase JSON when it finishes']}
    if not approved: return fail(['No approved test cases'])
    if invalid: return fail(['Structural validation failed: '+x for x in invalid])
    rd=export_readiness(ACTIVE_JOB,draft)
    if rd['problems']: return fail(rd['problems']+[f'  {e}' for e in rd['lint']['errors'][:20]])
    need=confirmation_needed(rd,ack)
    if need: return {**need,'export':export_status(draft,state,readiness=rd)}  # export_meta не трогаем: решение за QA
    # Подтверждение QA — факт, записывается до сборки (dashboard_adapter.py проверяет его тем же журналом), даже если сборка не пройдёт.
    entry=record_confirmation(ACTIVE_JOB,rd,fp,'export_qase',len(approved)) if rd['warnings_sig'] else None
    write(APPROVED,{'project':draft.get('project',''),'suite_path':draft.get('suite_path',[]),'cases':[c for _,c in approved]})
    code,out=run_script('scripts/dashboard_adapter.py','approved')
    if code: return fail(['dashboard_adapter.py approved failed: '+out[-1500:]])
    code,out=run_script('scripts/validate_qase_cases.py',str(QASE_JSON.relative_to(ROOT)))
    if code: return fail([l.strip()[2:].strip() if l.strip().startswith('- ') else l.strip() for l in out.splitlines() if 'ERROR' in l][:50] or [out[-1500:]])
    # Данные могли измениться, пока шла сборка: такой экспорт сразу устаревший.
    meta['fingerprint']=fp;meta['valid']=True;meta['warnings']=[l.strip() for l in out.splitlines() if 'WARN' in l][:50]
    meta['sha256']=file_sha(QASE_JSON)
    if entry:  # явное подтверждение QA: что именно было подтверждено и когда (полная история — в журнале подтверждений)
        meta.update(warnings_ack=rd['warnings_sig'],warnings_ack_at=entry['at'],acknowledged_warnings=[w['text'] for w in rd['warnings']],acknowledged_items=entry['items'])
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
    """CLI берётся из QA_CLAUDE_BIN (тесты), PATH или стандартного места установки (общая реализация — scripts/claude_cli.py)."""
    return claude_cli.claude_bin()

def translation_status(draft,state,job=None):
    job=job or ACTIVE_JOB;tp=translate_paths(job);meta=load(tp['meta'],{})
    if not meta: return {'state':'none'}
    info={k:meta.get(k) for k in ('started_at','finished_at','count','errors','path','step','warnings')}
    if meta.get('state')=='running':
        # Сервер перезапущен во время перевода — задача прервана.
        return {'state':'running',**info} if _translate['running']==job else {'state':'failed',**info,'errors':['Translation was interrupted (server restarted). Run it again.']}
    fresh=meta.get('fingerprint')==export_fingerprint(draft,state,job)
    if meta.get('state')=='ready':
        ok=fresh and tp['en'].exists()
        if ok and meta.get('sha256')!=file_sha(tp['en']):  # EN JSON изменён вне Dashboard (вручную / translate.py merge) — не импортируем его
            return {'state':'stale',**info,'errors':['The English Qase JSON was changed after the Dashboard translation (or by an older version) — translate again']}
        if ok:  # английские заголовки для подтверждения импорта (порядок = approved_keys.json)
            try: info['titles']=[{'case_key':k,'title':c.get('title',''),'suite':' / '.join(p)} for k,c,p in _en_cases(job)]
            except Exception: info['titles']=[]
        return {'state':'ready' if ok else 'stale',**info}
    return {'state':'failed' if fresh else 'stale',**info}

def _claude_call(system,instruction,payload,timeout,model,meta=None):
    """Один вызов локального Claude Code CLI: JSON на вход, текст ответа на выход. Без инструментов и MCP, во временном каталоге
    (без CLAUDE.md проекта и без сохранения сессии). Используется переводом, BA Update и Fix with AI. Реализация — общая с
    драйвером генерации порциями: scripts/claude_cli.py."""
    if not claude_bin(): raise RuntimeError('Claude Code CLI (claude) not found. Install Claude Code or run this step in chat with Claude.')
    try: return claude_cli.call(system,instruction,payload,timeout,model,meta=meta)
    except claude_cli.CliError as e: raise RuntimeError(str(e)) from None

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
        save(state='ready',step='done',finished_at=now_iso(),count=len(keys),sha256=file_sha(tp['en']),warnings=[l.strip() for l in out.splitlines() if 'WARN' in l][:50])
        print(f'✓ Перевод готов: {meta["path"]} ({len(keys)} кейсов). В Qase ничего не отправлено.',flush=True)
    except Exception as e:
        save(state='failed',finished_at=now_iso(),errors=[str(e)[:2000]])
        print('✗ Перевод не выполнен: '+str(e)[:300],flush=True)
    finally: _translate['running']=None;touch()

def start_translation(ack=None):
    """Только когда ВСЕ кейсы Approved. RU Qase JSON пересобирается, если он не актуален (с подтверждением QA, если нужно).
    Проверка «уже идёт» и захват операции — атомарно под _data_lock (параллельные запросы не запускают два перевода)."""
    with _data_lock:
        if closing_error(): return {'ok':False,'error':closing_error()}
        busy=busy_operation()
        if busy: return {'ok':False,'error':f'{busy} is already running'}
        _translate['running']=ACTIVE_JOB
    started=False
    try:
        r=_start_translation(ack);started=bool(r.get('ok'));return r
    finally:
        if not started: _translate['running']=None

def _start_translation(ack=None):
    if gate_error(): return {'ok':False,'error':gate_error()}
    draft=load(DRAFT,{'cases':[]});state=load(STATE,{'reviews':{}});rv=state.get('reviews',{})
    cs=draft.get('cases',[]);appr=sum(effective_review(c,rv.get(ckey(c,i),{})).get('status')=='approved' for i,c in enumerate(cs))
    if not cs or appr!=len(cs): return {'ok':False,'error':f'Approve all test cases first: {appr} of {len(cs)} approved'}
    if not claude_bin(): return {'ok':False,'error':'Claude Code CLI (claude) not found. Install Claude Code or ask Claude in chat to translate the approved cases.'}
    if export_status(draft,state)['state']!='ready':
        r=build_qase_export(ack,internal=True)
        if r.get('needs_confirmation'): return r
        if not r['ok']: return {'ok':False,'error':'Qase JSON not built: '+'; '.join(r.get('errors') or [])[:800]}
    job=ACTIVE_JOB;started=now_iso()  # _translate['running'] уже захвачен в start_translation
    write(translate_paths(job)['meta'],{'state':'running','fingerprint':export_fingerprint(draft,state),'started_at':started,'step':'starting','errors':[]})
    spawn(job,'translation',_translate_worker,(job,export_fingerprint(draft,state),started))
    return {'ok':True,'translation':translation_status(draft,state,job)}

# ---------------- BA Update: Apply & Update Test Cases (Requirements Review V2, Stage 3) ----------------
# Кнопка в карточке вопроса → фоновая задача (одна на сервер): решение BA → test-case-generator (режим BA UPDATE, вызов CLI без
# инструментов) → Python-проверки и lint_cases.lint() только для изменённых/новых кейсов → test-case-reviewer (без инструментов) →
# проверка конфликтов → атомарная запись cases.json + cases_compact.json + review_state.json + ba_updates.json + discrepancies.json.
# Любая ошибка — кейсы не меняются, test_update=failed с причиной, Retry Update. В Qase ничего не отправляется.
BA_TIMEOUT_S=int(os.environ.get('QA_BA_TIMEOUT_S','900'))
BA_MODEL=os.environ.get('QA_BA_MODEL','sonnet')
BA_KEY_RE=re.compile(r'[A-Z][A-Z0-9]*(?:-[A-Z0-9]+){1,5}')
BA_CASE_FIELDS={'key','ac','title','description','preconditions','postconditions','priority','level','layer','tags','open_questions','steps','suite','platform','work_item'}
PLATFORM_SLUGS={o.get('slug') for o in (load(ROOT/'qa_config.json',{}).get('review_fields') or {}).get('platform',[]) if o.get('slug')}
_ba={'running':None}          # {'job','issue','run_id'} — одна задача BA Update на сервер
_data_lock=threading.RLock()  # запись кейсов/решений из Dashboard и фиксация BA Update не пересекаются

# ---------------- Аренда данных фичи (docs/BATCH_GENERATION_SPEC.md §5) ----------------
# Внутри сервера операции согласованы _data_lock и флагами _ba/_translate/_qimport, поэтому сервер держит ОДНУ аренду на фичу
# (kind dashboard) со счётчиком своих операций: пока идёт хотя бы одна (сохранение, BA Update, перевод, импорт…), драйвер генерации
# и CLI-скрипты получают отказ, и наоборот — при чужой аренде запрос Dashboard получает 409 с причиной, данные не меняются.
LEASE_TTL_S=int((load(ROOT/'qa_config.json',{}).get('generation') or {}).get('lease_ttl_s',GL.DEFAULT_TTL_S))
_leases={};_leases_lock=threading.Lock()

class LeaseBusyError(Exception): pass

def gen_dir(job): return job_base(job)/'work/generation'

def lease_owner_text(lease):
    o=(lease or {}).get('owner') or {}
    who={'batch_driver':'batch test case generation (scripts/batch_gen.py)','cli':'a command-line script','dashboard':'another Dashboard server process'}.get(o.get('kind'),str(o.get('kind')))
    return f"{who}: {lease.get('operation')} (pid {o.get('pid')}, since {lease.get('acquired_at')})"

def _own_stale_lease(st):
    """Аренда Dashboard от прошлого процесса сервера (падение, перезапуск): тот же компьютер, процесс-владелец не существует
    (или PID переиспользован — другое время запуска) и дочернего вызова модели нет. Устаревания heartbeat не ждём: смерть владельца
    доказана по PID и времени запуска, а без этого восстановление прерванного BA Update после быстрого перезапуска откладывалось бы
    на ttl. Аренду с PID этого процесса тоже снимаем: перезапуск через execv сохраняет PID, а свои текущие аренды процесс учитывает
    в _leases (сюда они не попадают). Аренды драйвера и CLI сервер не снимает никогда — только batch_gen.py lease recover."""
    l=st.get('lease') or {};o=l.get('owner') or {}
    if o.get('kind')!='dashboard' or o.get('host')!=socket.gethostname() or st.get('child_alive'): return False
    return o.get('pid')==os.getpid() or not st.get('owner_alive')

def lease_hold(job,op):
    """Аренда фичи на операцию сервера → токен для lease_release. Занято другим процессом → LeaseBusyError (текст для QA)."""
    with _leases_lock:
        h=_leases.get(job)
        if h: h['ops'].append(op);return (job,op)
        try: l=GL.acquire(gen_dir(job),'dashboard',op,heartbeat=True,ttl_s=LEASE_TTL_S,take_over=_own_stale_lease)
        except GL.LeaseBusy:
            st=GL.status(gen_dir(job),LEASE_TTL_S);cur=st.get('lease') or {}
            hint=(' The previous Dashboard process stopped; its lease is released automatically about '
                  f"{cur.get('ttl_s') or LEASE_TTL_S} s after its last heartbeat." if (cur.get('owner') or {}).get('kind')=='dashboard' and not st.get('owner_alive') else
                  ' Check: python3 scripts/batch_gen.py status' if (cur.get('owner') or {}).get('kind')=='batch_driver' else '')
            raise LeaseBusyError(f"The feature data is in use by {lease_owner_text(cur) if cur else 'another operation'}. Nothing was changed; try again when it finishes.{hint}") from None
        _leases[job]={'lease':l,'ops':[op]}
    return (job,op)

def lease_release(tok):
    if not tok: return
    job,op=tok
    with _leases_lock:
        h=_leases.get(job)
        if not h: return
        if op in h['ops']: h['ops'].remove(op)
        if not h['ops']:
            _leases.pop(job,None)
            try: h['lease'].release()
            except Exception as e: print('! Lease release failed: '+str(e)[:200],flush=True)

def lease_try(job,op):
    try: return lease_hold(job,op)
    except LeaseBusyError: return None

def spawn(job,op,target,args):
    """Фоновая операция держит аренду фичи до своего завершения (поверх аренды запроса, который её запустил)."""
    tok=lease_hold(job,op)
    def run():
        try: target(*args)
        finally: lease_release(tok)
    try: threading.Thread(target=run,daemon=True).start()
    except Exception: lease_release(tok);raise

def ba_paths(job):
    b=job_base(job)
    return {'draft':b/'output/draft/cases.json','compact':b/'work/cases_compact.json','state':b/'output/review_state.json','session':b/'output/review_session.json',
            'disc':b/'work/discrepancies.json','ba':b/'output/ba_updates.json','txn':b/'output/.ba_update_txn.json','ac':b/'work/ac.json','ai':b/'output/ai_reviews.json',
            'removed':b/'output/removed_cases.json','qa':b/'output/qa_fixes.json','req':b/'work/req_numbered.md'}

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

def ba_agent_prompt(name,mode):
    """Системный промпт = общие правила агента + раздел ТОЛЬКО выбранного режима + выдержка QA_AGENT_RULES.md.
    Собирается scripts/qa_fix.py prompt (один код для BA Update и QA FIX; подпроцесс — как ba_update.py). Новых агентов и копий нет."""
    return ba_script('prompt',{'agent':name,'mode':mode},ACTIVE_JOB,script='qa_fix.py')['system']

def ba_script(cmd,payload,job,script='ba_update.py'):
    import subprocess
    env=os.environ.copy()
    if job=='legacy': env.pop('QA_JOB',None)
    else: env['QA_JOB']=job
    r=subprocess.run([sys.executable,'scripts/'+script,cmd],input=json.dumps(payload,ensure_ascii=False),cwd=ROOT,env=env,capture_output=True,text=True,timeout=180)
    if r.returncode: raise RuntimeError(f'{script} {cmd} failed: '+(r.stderr or r.stdout).strip()[-800:])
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
    files=list(files)+compact_edit_record(files,run_id)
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
    # Все файлы записаны: транзакция зафиксирована. Отметка в журнале до очистки бэкапов — восстановление после падения
    # на этом шаге не откатывает уже записанные данные (аудит 2026-12-05).
    try: write(P['txn'],{**journal,'committed':True})
    except OSError: pass  # данные уже на месте; txn_committed распознает фиксацию по отсутствию *.ba-new
    if hook=='crash:committed': os._exit(3)
    txn_cleanup(P,journal)

def compact_edit_record(files,run_id):
    """Набор собран драйвером генерации (work/generation/manifest.json): каждая запись cases_compact.json из Dashboard (Save,
    BA Update, Fix with AI, удаление кейса) отмечается в work/generation/compact_edits.json в той же транзакции. Так экспорт
    отличает правки через Dashboard от изменений файла вне Dashboard и драйвера (§10.2)."""
    for path,value in files:
        if path.name=='cases_compact.json' and (path.parent/'generation/manifest.json').exists():
            body=json.dumps(value,ensure_ascii=False,indent=2).encode('utf-8')  # так же, как файл пишется ниже
            jp=path.parent/'generation/compact_edits.json';doc=load(jp,{})
            rows=doc.get('edits') if isinstance(doc,dict) and isinstance(doc.get('edits'),list) else []
            return [(jp,{'edits':(rows+[{'at':now_iso(),'via':str(run_id).split('-',1)[0],'run_id':run_id,'sha256':hashlib.sha256(body).hexdigest()}])[-500:]})]
    return []

def txn_cleanup(P,journal):
    for f in journal.get('files') or []:
        if f.get('backup'): Path(f['backup']).unlink(missing_ok=True)
        Path(f['tmp']).unlink(missing_ok=True)
    P['txn'].unlink(missing_ok=True)

def txn_committed(journal):
    """Зафиксирована ли транзакция: явная отметка или все временные файлы уже перенесены на место (журнал пишется,
    когда все *.ba-new созданы, поэтому отсутствие всех *.ba-new значит, что каждый os.replace выполнен)."""
    files=journal.get('files') or []
    return bool(journal.get('committed')) or (bool(files) and not any(Path(f['tmp']).exists() for f in files))

def txn_rollback(P):
    """Откат незавершённой транзакции. Зафиксированная (см. txn_committed) не откатывается — только очистка. → откатили ли."""
    journal=load(P['txn'],None)
    if not journal: return False
    if txn_committed(journal):
        txn_cleanup(P,journal);return False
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

def _recovery_candidate(P):
    """Быстрая проверка без разбора: есть ли что восстанавливать (журнал транзакции, updating, running). Ложное «да» безопасно."""
    if P['txn'].exists(): return True
    for path,word in ((P['disc'],'"updating"'),(P['qa'],'"running"')):
        try:
            if word in path.read_text(encoding='utf-8'): return True
        except OSError: pass
    return False

def recover_ba_updates(job=None):
    """После перезапуска Dashboard: незавершённая запись откатывается по журналу, обновление не остаётся в updating навсегда.
    Пишет файлы фичи — только под арендой; фича занята драйвером генерации → восстановление откладывается до следующего вызова."""
    job=job or ACTIVE_JOB;P=ba_paths(job)
    if not _recovery_candidate(P): return
    tok=lease_try(job,'recover interrupted BA Update / Fix with AI')
    if not tok: return
    try: _recover_ba_updates(job,P)
    finally: lease_release(tok)

def _recover_ba_updates(job,P):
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
        # QA FIX (Stage 6.1): незавершённый запуск → failed с Retry / Cancel; платный AI повторно не вызывается
        qdoc=qa_runs(P);qchanged=False
        for r in qdoc['runs']:
            if r.get('status')=='running' and not (run and run.get('job')==job and run.get('run_id')==r.get('run_id')):
                msg=(f"Fix with AI was interrupted at {r.get('phase') or 'start'} (Dashboard restarted or the process stopped). The AI was not called again; "
                     +('the partial write was rolled back; ' if rolled else '')+'the test case was not changed by this run. Click Retry or Cancel.')
                r.update(status='failed',error_phase=r.get('phase'),phase=r.get('phase'),finished_at=now_iso(),errors=[msg],interrupted=True);qchanged=True
        if qchanged: write(P['qa'],qdoc)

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
        if closing_error(): return 409,{'error':closing_error()}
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
    spawn(ACTIVE_JOB,f'BA Update {iid}',_ba_worker,(ACTIVE_JOB,iid,run_id))
    return 200,{'ok':True,'issue':issue}

# ---------------- QA FIX (Fix with AI для одного кейса, Stage 6.1) ----------------
# Save + Fix with AI: правки QA и комментарий сохраняются (save_case) → проверка fingerprint / Review Status → контекст
# scripts/qa_fix.py context → Generator (QA_FIX) → qa_fix.py validate + lint только этого кейса → Reviewer (QA_FIX_REVIEW, если нужен)
# → повторная проверка конфликтов → txn_write (cases.json, cases_compact.json, review_state.json, ai_reviews.json, qa_fixes.json).
# Общая блокировка с BA Update (_ba['running']): одна операция изменения кейсов на сервер. История — output/qa_fixes.json
# (не ba_updates.json, не часть кейса и fingerprint). Статус операции (status/phase) не смешивается с QA Review Status и Qase Status.
QA_FIX_STATUSES=('running','completed','partial','no_changes','conflict','failed','cancelled')
QA_FIX_PHASES=('generating','validating','reviewing','saving','done')
QA_FIX_UNRESOLVED=('failed','conflict')   # блокируют экспорт, пока QA не нажмёт Retry или Cancel
QA_FIX_DONE=('completed','partial','no_changes')
QA_FIX_HISTORY_MAX=500

def qa_runs(P):
    doc=load(P['qa'],{'runs':[]})
    return doc if isinstance(doc,dict) and isinstance(doc.get('runs'),list) else {'runs':[]}

def qa_set_run(P,run_id,**fields):
    with _data_lock:
        doc=qa_runs(P);r=next((x for x in doc['runs'] if isinstance(x,dict) and x.get('run_id')==run_id),None)
        if r is None: return None
        r.update(fields);write(P['qa'],doc);return r

def qa_unresolved(doc,key=None):
    return [r for r in doc['runs'] if isinstance(r,dict) and r.get('status') in QA_FIX_UNRESOLVED and not r.get('resolution') and (key is None or r.get('key')==key)]

def comment_hash(text): return hashlib.sha256(str(text or '').strip().encode()).hexdigest()[:16]

def qa_decisions_sig(doc,key,ac_ids):
    """Подпись решений Requirements Review по тем же AC / этому кейсу (как scripts/qa_fix.ba_decisions): изменилась за время запуска → conflict."""
    out=[]
    for x in (doc or {}).get('items') or []:
        if not isinstance(x,dict): continue
        cases={str(k.get('key') if isinstance(k,dict) else k) for k in x.get('affected_test_cases') or []}
        if set(x.get('affected_requirements') or [])&set(ac_ids) or key in cases:
            out.append([str(x.get('id')),x.get('status'),x.get('decision_version'),decision_hash(x.get('decision'))])
    return sorted(out)

def qa_fix_gate(job=None):
    """Human Approval Gate (QA FIX): идёт Fix with AI; failed / conflict без Retry / Cancel; кейс изменён AI и не согласован QA
    (в т.ч. Needs Fix). no_changes и cancelled не блокируют. Пометка qa_fix в review_state снимается только Approve."""
    P=ba_paths(job or ACTIVE_JOB);doc=qa_runs(P);reasons=[]
    draft=load(P['draft'],{'cases':[]});rv=(load(P['state'],{'reviews':{}}).get('reviews') or {})
    cases={ckey(c,i):c for i,c in enumerate(draft.get('cases') or [])}
    if qa_batch_running() and _qbatch['cur'].get('job')==(job or ACTIVE_JOB): reasons.append('Fix all with AI is running')
    for r in doc['runs']:
        if isinstance(r,dict) and r.get('status')=='running': reasons.append(f"{r.get('key')}: Fix with AI is running")
    for r in qa_unresolved(doc):
        if r.get('key') in cases: reasons.append(f"{r['key']}: Fix with AI ended with {r['status']} — click Retry or Cancel")
    for k,c in cases.items():
        rec=rv.get(k) or {}
        if rec.get('qa_fix'):
            st=effective_review(c,rec).get('status','pending')
            if st!='approved': reasons.append(f"{k}: test case changed by Fix with AI awaits QA approval"+(' (Needs Fix)' if st=='needs_fix' else ''))
    return reasons

def qa_fix_status(key=None,history=False):
    """Состояние QA FIX для Dashboard (Stage 6.2): текущий запуск, последний запуск по каждому кейсу, причины Gate; history — все запуски."""
    P=ba_paths(ACTIVE_JOB);doc=qa_runs(P);run=_ba['running'] if (_ba['running'] or {}).get('kind')=='qa_fix' and _ba['running'].get('job')==ACTIVE_JOB else None
    runs=[r for r in doc['runs'] if isinstance(r,dict) and (key is None or r.get('key')==key)]
    latest={};hist={}
    for r in runs:
        latest[r.get('key')]=r
        hist.setdefault(r.get('key'),[]).append(qa_run_summary(r))
    out={'running':run,'latest':latest,'history':hist,'unresolved':[r.get('run_id') for r in qa_unresolved(doc,key)],'gate':qa_fix_gate(),'batch':qa_batch_status()}
    if history: out['runs']=list(reversed(runs))[:200]
    return out

QA_SUMMARY_FIELDS=('run_id','key','comment','status','phase','error_phase','started_at','finished_at','duration_s','changed_fields','applied','unapplied',
                   'conflicts','rationale','errors','resolution','attempt','retry_of','forced','manual_edits_saved','ai_calls','usage','cost_usd','interrupted')
def qa_run_summary(r):
    """Строка истории QA FIX для Dashboard: без before / after (они в latest и в GET /api/qa_fix?key=)."""
    out={k:r.get(k) for k in QA_SUMMARY_FIELDS if k in r}
    rv=r.get('reviewer') or {}
    out['reviewer']={'skipped':True,'reason':rv.get('reason')} if rv.get('skipped') else ({k:rv.get(k) for k in ('verdict','summary','comment_check')} if rv else None)
    out['has_diff']=bool(r.get('before') and r.get('after'))
    return out

def qa_fix_action(payload):
    action=payload.get('action') or 'start'
    if action=='cancel': return cancel_qa_fix(payload)
    if action=='batch_start': return qa_batch_start(payload)
    if action=='batch_stop': return qa_batch_stop(payload)
    if action=='batch_dismiss': return qa_batch_dismiss(payload)
    if action not in ('start','retry'): return 400,{'error':'action must be start, retry or cancel'}
    retry=action=='retry'
    with _data_lock:
        recover_ba_updates()
        P=ba_paths(ACTIVE_JOB);doc=qa_runs(P)
        rid=str(payload.get('request_id') or '')[:80] or None
        if rid:  # повторно доставленный запрос: тот же запуск, без нового сохранения и без нового вызова AI
            prev=next((r for r in doc['runs'] if isinstance(r,dict) and r.get('request_id')==rid),None)
            if prev: return 200,{'ok':True,'already':True,'reason':'request_id','ai_called':False,'run':prev}
        if closing_error(): return 409,{'error':closing_error(),'saved':False,'ai_called':False}
        if qa_batch_running() and not str(rid or '').startswith(_qbatch['cur']['batch_id']+':'):
            return 409,{'error':'Fix all with AI is running. Wait until it finishes. Nothing was saved.','saved':False,'ai_called':False}
        if _ba['running']:
            what=f"Fix with AI ({_ba['running'].get('key')})" if _ba['running'].get('kind')=='qa_fix' else f"BA Update ({_ba['running'].get('issue')})"
            return 409,{'error':f'Another test case update is running: {what}. Wait until it finishes. Nothing was saved.','saved':False,'ai_called':False}
        if _translate['running'] or _qimport['running']: return 409,{'error':'Translation or Qase import is running. Try again when it finishes. Nothing was saved.','saved':False,'ai_called':False}
        draft=load(DRAFT,{'cases':[]});i=payload.get('index')
        if not isinstance(i,int) or not 0<=i<len(draft['cases']): return 400,{'error':'Invalid index'}
        cur=draft['cases'][i];key=ckey(cur,i)
        unresolved=qa_unresolved(doc,key);src=None
        if retry:
            src=next((r for r in unresolved if r.get('run_id')==payload.get('run_id')),None)
            if src is None: return 409,{'error':'Nothing to retry: this Fix with AI run is not failed / conflict, or it was already retried or cancelled.'}
        elif unresolved:
            return 409,{'error':f'The previous Fix with AI for {key} ended with {unresolved[-1]["status"]}. Click Retry or Cancel first. Nothing was saved.','run':unresolved[-1],'saved':False,'ai_called':False}
        err=stale_check({'key':payload.get('key'),'base_fingerprint':payload.get('base_fingerprint')},cur,i)
        if err: return 409,{'error':err,'stale':True,'saved':False,'ai_called':False}
        stored=str(((load(STATE,{'reviews':{}}).get('reviews') or {}).get(key) or {}).get('comment') or '').strip()
        comment=(stored or str(src.get('comment') or '')) if retry else str(payload.get('comment') or '').strip()
        if not comment: return 400,{'error':'Write a QA comment first: it tells the AI what to fix. Nothing was saved.','saved':False,'ai_called':False}
        if len(comment)>2000: return 400,{'error':'QA comment is longer than 2000 characters. Nothing was saved.','saved':False,'ai_called':False}
        edited=None if retry else payload.get('case')
        if edited is not None and not isinstance(edited,dict): return 400,{'error':'Invalid case'}
        if not COMPACT.exists(): return 409,{'error':'work/cases_compact.json not found: Fix with AI keeps cases.json and cases_compact.json in sync. Nothing was saved.','saved':False,'ai_called':False}
        for f in ('.claude/agents/test-case-generator.md','.claude/agents/test-case-reviewer.md','QA_AGENT_RULES.md'):
            if not (ROOT/f).exists(): return 409,{'error':f'{f} not found. Nothing was saved.','saved':False,'ai_called':False}
        if not claude_bin(): return 409,{'error':'Claude Code CLI (claude) not found. Install Claude Code to run Fix with AI. Nothing was saved; your edits stay in the form.','saved':False,'ai_called':False}
        ch=comment_hash(comment)
        if not retry and payload.get('force') is not True:  # тот же кейс + тот же комментарий уже обработаны → без нового вызова AI (force — осознанный повтор QA)
            target=case_fingerprint({**edited,'case_key':cur.get('case_key',edited.get('case_key'))}) if edited is not None else case_fingerprint(cur)
            done=next((r for r in reversed(doc['runs']) if isinstance(r,dict) and r.get('key')==key and r.get('comment_hash')==ch and r.get('status') in QA_FIX_DONE
                       and target==(r.get('after_fingerprint') if r.get('status')!='no_changes' else r.get('base_fingerprint'))),None)
            if done and target==case_fingerprint(cur) and comment==stored: return 200,{'ok':True,'already':True,'reason':'same_comment','ai_called':False,'run':done}
        # 1. Save: правки QA и комментарий — до AI, отдельной транзакцией (ошибка AI их не откатывает)
        saved=False
        if not retry and (edited is not None or comment!=stored):
            code,r=save_case({'index':i,'key':payload.get('key'),'base_fingerprint':payload.get('base_fingerprint'),
                              'case':edited if edited is not None else copy.deepcopy(cur),'comment':comment})
            if code!=200: return code,{**r,'saved':False,'ai_called':False}
            saved=bool(r.get('changed'));draft=load(DRAFT,{'cases':[]});cur=draft['cases'][i]
        run_id='qf-'+time.strftime('%Y%m%d%H%M%S')+'-'+os.urandom(3).hex();now=now_iso()
        run={'run_id':run_id,'request_id':rid,'key':key,'comment':comment,'comment_hash':ch,'status':'running','phase':'generating',
             'started_at':now,'finished_at':None,'duration_s':None,'base_fingerprint':case_fingerprint(cur),'manual_edits_saved':saved,
             'attempt':(int(src.get('attempt') or 1)+1) if retry else 1,'retry_of':src['run_id'] if retry else None,
             'ai_calls':0,'usage':{},'cost_usd':None,'errors':[],'resolution':None,'forced':payload.get('force') is True and not retry}
        if retry: src['resolution']={'action':'retried','at':now,'by_run':run_id}
        doc['runs'].append(run)
        if len(doc['runs'])>QA_FIX_HISTORY_MAX: doc['runs']=doc['runs'][-QA_FIX_HISTORY_MAX:]
        write(P['qa'],doc)
        _ba['running']={'job':ACTIVE_JOB,'issue':'QA FIX '+key,'kind':'qa_fix','key':key,'run_id':run_id}
    spawn(ACTIVE_JOB,f'Fix with AI {key}',_qa_fix_worker,(ACTIVE_JOB,run_id))
    return 200,{'ok':True,'run':run,'saved':saved,'fingerprint':run['base_fingerprint']}

def cancel_qa_fix(payload):
    """Cancel после ошибки: операция закрывается (cancelled), кейс и ручные правки не меняются, прежний Approval не восстанавливается."""
    with _data_lock:
        P=ba_paths(ACTIVE_JOB);doc=qa_runs(P)
        r=next((x for x in doc['runs'] if isinstance(x,dict) and x.get('run_id')==payload.get('run_id')),None)
        if r is None: return 404,{'error':'Fix with AI run not found'}
        if r.get('status')=='running': return 409,{'error':'Fix with AI is running. Cancel is available after an error (failed / conflict).'}
        if r.get('status') not in QA_FIX_UNRESOLVED or r.get('resolution'): return 409,{'error':'Only an unresolved failed / conflict run can be cancelled.'}
        r['resolution']={'action':'cancelled','at':now_iso(),'from':r['status']};r['status']='cancelled'
        write(P['qa'],doc)
        return 200,{'ok':True,'run':r}

def _qa_fix_worker(job,run_id):
    P=ba_paths(job);t0=time.time();meta={'calls':0};ph={'v':'generating'};common={}
    def phase(name): ph['v']=name;qa_set_run(P,run_id,phase=name);touch()
    def stats(): return {'ai_calls':meta.get('calls',0),'usage':meta.get('usage',{}),'cost_usd':meta.get('cost_usd'),'duration_s':round(time.time()-t0,1),'finished_at':now_iso()}
    def finish(status,**f):
        qa_set_run(P,run_id,status=status,phase='done' if status in QA_FIX_DONE else ph['v'],**{**common,**f},**stats())
        print(f'{"✓" if status in QA_FIX_DONE else "✗"} Fix with AI {run_id}: {status}'+(' — '+'; '.join(f.get('errors') or [])[:300] if f.get('errors') else ''),flush=True)
    def fail(errors,**f): finish('failed',errors=[str(e)[:600] for e in errors][:30],error_phase=ph['v'],**f)
    try:
        run=next(r for r in qa_runs(P)['runs'] if isinstance(r,dict) and r.get('run_id')==run_id);key=run['key'];comment=run['comment']
        cases=load(P['draft'],{'cases':[]}).get('cases') or []
        idx=next((i for i,c in enumerate(cases) if ckey(c,i)==key),None)
        if idx is None: return finish('conflict',errors=[f'{key} is no longer in the test cases. Nothing was changed.'])
        case=cases[idx]
        if case_fingerprint(case)!=run['base_fingerprint']: return finish('conflict',errors=[f'{key} was changed before the AI started. Nothing was changed; reload the test case.'])
        compact=load(P['compact'],None)
        if not isinstance(compact,dict) or key not in {x.get('key') for x in compact.get('cases') or [] if isinstance(x,dict)}:
            return fail([f'{key} is not in work/cases_compact.json: build_qase.py would lose the change. Nothing was changed.'])
        conv=ba_script('to_compact',{'cases':[case],'compact':compact},job);before=conv['cases'][0]
        if (conv.get('lossy') or {}).get(key): return fail(['These fields cannot be stored in work/cases_compact.json without loss: '+', '.join(conv['lossy'][key][:8])])
        cx=ba_script('context',{'key':key,'comment':comment,'case':before},job,script='qa_fix.py');ctx=cx['context']
        ac_ids=list(before.get('ac') or [])
        dsig=qa_decisions_sig(load(P['disc'],{'items':[]}),key,ac_ids);req_sig=[_file_hash(P['ac']),_file_hash(P['req'])]
        c1={x.get('key'):x for x in compact.get('cases') or [] if isinstance(x,dict)}
        qa_set_run(P,run_id,before=case,context_stats=cx.get('stats'))
        # 2. Generator (QA_FIX)
        system=ba_script('prompt',{'agent':'test-case-generator','mode':'QA_FIX'},job,script='qa_fix.py')['system']
        out=_json_object(_claude_call(system,'QA FIX: apply the QA comment to this one test case. Input JSON:',ctx,BA_TIMEOUT_S,BA_MODEL,meta),'Generator answer')
        # 3. Проверки Python (scope, защищённые поля, enum, open questions) и lint только этого кейса
        phase('validating')
        v=ba_script('validate',{'out':out,'before':before,'comment':comment,'context':ctx},job,script='qa_fix.py')
        if v.get('errors'): return fail(['Generator answer rejected: '+e for e in v['errors']])
        res=v['result']
        common.update(rationale=res.get('rationale'),applied=res.get('applied') or [],unapplied=res.get('unapplied') or [],
                      closed_questions=res.get('closed_questions') or [],conflicts=res.get('conflicts') or [],changed_fields=res.get('changed_fields') or [],
                      generator={'outcome':out.get('outcome'),'status':res['status'],'needs_review':bool(res.get('needs_review'))})
        if res['status']=='conflict':
            return finish('conflict',errors=['The QA comment contradicts the requirements — nothing was changed: '+'; '.join(f"{c.get('source') or ''} {c.get('detail') or ''}".strip() for c in res.get('conflicts') or [])[:500]])
        if res['status']=='no_changes': return finish('no_changes',after=None)
        cand={**compact,'cases':[res['case'] if isinstance(x,dict) and x.get('key')==key else x for x in compact['cases']]}
        base={**compact,'cases':[before if isinstance(x,dict) and x.get('key')==key else x for x in compact['cases']]}
        lint=ba_script('lint',{'base':base,'cand':cand,'only':[key]},job)
        if lint.get('new_errors'): return fail([f'Lint (lint_cases.py --only {key}): '+e for e in lint['new_errors']])
        # 4. Reviewer (QA_FIX_REVIEW) — по фактическому diff; не нужен, только если изменились Priority и/или обычные теги
        reviewer={'skipped':True,'reason':'Only Priority / tags changed — AI Reviewer is not required'}
        if res.get('needs_review'):
            phase('reviewing')
            rin=ba_script('review_input',{'context':ctx,'result':res},job,script='qa_fix.py')
            rsys=ba_script('prompt',{'agent':'test-case-reviewer','mode':'QA_FIX_REVIEW'},job,script='qa_fix.py')['system']
            rev=_json_object(_claude_call(rsys,'QA FIX REVIEW: check only this change of one test case. Input JSON:',rin,BA_TIMEOUT_S,BA_MODEL,meta),'Reviewer answer')
            rv=ba_script('review',{'review':rev,'result':res},job,script='qa_fix.py')
            reviewer=rv.get('review') or {'verdict':rev.get('verdict') if isinstance(rev,dict) else None}
            if not rv.get('accepted'): return fail(['Reviewer: '+r for r in rv.get('reasons') or []],reviewer=reviewer)
        # 5. Запись: повторная проверка кейса, комментария, решений BA и требований под блокировкой, затем одна транзакция
        phase('saving')
        after=ba_script('to_draft',{'compact':cand,'keys':[key],'old':{key:case}},job)['cases'][key]
        with _data_lock:
            draft2=load(P['draft'],{'cases':[]});state2=load(P['state'],{'reviews':{}});sess=load(P['session'],{'drafts':{}})
            cases2=draft2.get('cases') or [];idx2=next((i for i,c in enumerate(cases2) if ckey(c,i)==key),None);conflicts=[]
            if idx2 is None: conflicts.append(f'{key} was removed during Fix with AI')
            elif case_fingerprint(cases2[idx2])!=run['base_fingerprint']: conflicts.append(f'{key} was changed during Fix with AI (another tab, BA Update or removal)')
            if key in (sess.get('drafts') or {}): conflicts.append(f'{key} has unsaved Dashboard edits — save or discard them')
            if str(((state2.get('reviews') or {}).get(key) or {}).get('comment') or '').strip()!=comment: conflicts.append('the QA comment was changed during Fix with AI')
            if qa_decisions_sig(load(P['disc'],{'items':[]}),key,ac_ids)!=dsig: conflicts.append('a related Requirements Review decision changed during Fix with AI')
            if [_file_hash(P['ac']),_file_hash(P['req'])]!=req_sig: conflicts.append('the requirements (work/ac.json, work/req_numbered.md) changed during Fix with AI')
            compact2=load(P['compact'],None) or {};c2={x.get('key'):x for x in compact2.get('cases') or [] if isinstance(x,dict)}
            if any(compact2.get(f)!=compact.get(f) for f in ('platform','work_item','suite_path')) or c2.get(key)!=c1.get(key):
                conflicts.append(f'{key} changed in work/cases_compact.json during Fix with AI')
            if key in removed_keys(P): conflicts.append(f'{key} was removed (output/removed_cases.json)')
            if conflicts: return finish('conflict',errors=['Conflict — nothing was written: '+c for c in conflicts],reviewer=reviewer)
            status='partial' if res['status']=='partial' else 'completed'
            new_cases=list(cases2);new_cases[idx2]=after
            reviews=dict(state2.get('reviews') or {});prev=reviews.get(key) or {}
            # Содержимое изменилось → Pending (Approval сброшен); пометка qa_fix держит Gate до Approve
            reviews[key]={'status':'pending','comment':prev.get('comment',''),'edited':True,'qa_fix':{'run_id':run_id,'status':status}}
            ai=load(P['ai'],{});ai=ai if isinstance(ai,dict) else {}
            if not reviewer.get('skipped'):
                ai[key]={'status':reviewer.get('verdict') or 'PASS','comment':'QA FIX Reviewer: '+str(reviewer.get('summary') or 'change follows the QA comment and the sources'),'evidence':run_id,'source':'qa_fix'}
            qdoc=qa_runs(P);r=next(x for x in qdoc['runs'] if isinstance(x,dict) and x.get('run_id')==run_id)
            r.update(**common,status=status,phase='done',after=after,before_fingerprint=run['base_fingerprint'],after_fingerprint=case_fingerprint(after),
                     reviewer=reviewer,lint_warnings=(lint.get('warnings') or [])[:30],errors=[],**stats())
            comp_new={**compact2,'cases':[res['case'] if isinstance(x,dict) and x.get('key')==key else x for x in compact2.get('cases') or []]}
            try:
                txn_write(P,[(P['compact'],comp_new),(P['draft'],{**draft2,'cases':new_cases}),(P['state'],{**state2,'reviews':reviews}),(P['ai'],ai),(P['qa'],qdoc)],run_id)
            except Exception as e:
                return fail(['Writing the files failed — the AI change was rolled back, earlier QA saves are kept: '+str(e)[:200]],reviewer=reviewer)
        print(f'✓ Fix with AI {key}: {status}, changed {", ".join(common["changed_fields"])}. В Qase ничего не отправлено.',flush=True)
    except Exception as e:
        fail([str(e)])
    finally:
        if _ba['running'] and _ba['running'].get('run_id')==run_id: _ba['running']=None
        touch()

# ---------------- Fix all with AI (пакетный QA FIX, 2026-12-09) ----------------
# Когда все кейсы просмотрены (Pending = 0), а часть в Needs Fix: Fix with AI по очереди для каждого такого кейса
# с его сохранённым комментарием QA. Каждый кейс — обычный запуск QA FIX (qa_fix_action → _qa_fix_worker: те же проверки,
# lint, Reviewer, транзакция, история qa_fixes.json). Исправленный кейс → Pending (QA проверяет и одобряет заново);
# пакет ничего не одобряет. Пока пакет идёт, переключение фичи, остановка и перезапуск сервера отклоняются (busy_operation).
_qbatch={'cur':None}   # {'batch_id','job','keys','results':{key:{status,run_id,error}},'current','state','started_at','finished_at','stop'}
QB_RUNNING='running'

def needs_fix_targets(job):
    """Кейсы в Needs Fix (с сохранённым комментарием QA) и число непросмотренных (Pending) кейсов фичи."""
    P=ba_paths(job);draft=load(P['draft'],{'cases':[]});rv=(load(P['state'],{'reviews':{}}).get('reviews') or {})
    out=[];pending=0
    for i,c in enumerate(draft.get('cases') or []):
        k=ckey(c,i);rec=rv.get(k) or {};st=effective_review(c,rec,job).get('status','pending')
        if st=='needs_fix': out.append({'index':i,'key':k,'title':c.get('title'),'comment':str(rec.get('comment') or '').strip()})
        elif st!='approved': pending+=1
    return out,pending

def qa_batch_status(job=None):
    b=_qbatch['cur']
    if not b or b.get('job')!=(job or ACTIVE_JOB): return None
    return {k:(copy.deepcopy(v) if isinstance(v,(dict,list)) else v) for k,v in b.items()}

def qa_batch_running():
    b=_qbatch['cur'];return bool(b and b.get('state')==QB_RUNNING)

def qa_batch_start(payload):
    with _data_lock:
        recover_ba_updates()
        if closing_error(): return 409,{'error':closing_error(),'ai_called':False}
        if qa_batch_running(): return 409,{'error':'Fix all with AI is already running. Wait until it finishes.','batch':qa_batch_status()}
        if _ba['running']:
            what=f"Fix with AI ({_ba['running'].get('key')})" if _ba['running'].get('kind')=='qa_fix' else f"BA Update ({_ba['running'].get('issue')})"
            return 409,{'error':f'Another test case update is running: {what}. Wait until it finishes.','ai_called':False}
        if _translate['running'] or _qimport['running']: return 409,{'error':'Translation or Qase import is running. Try again when it finishes.','ai_called':False}
        targets,pending=needs_fix_targets(ACTIVE_JOB)
        if not targets: return 409,{'error':'No test cases in Needs Fix.','ai_called':False}
        if pending: return 409,{'error':f'Review all test cases first: {pending} still Pending.','pending':pending,'ai_called':False}
        want=payload.get('keys')
        if isinstance(want,list) and sorted(map(str,want))!=sorted(t['key'] for t in targets):
            return 409,{'error':'The list of Needs Fix test cases changed (another tab). Reload the page.','stale':True,'ai_called':False}
        missing=[t['key'] for t in targets if not t['comment']]
        if missing: return 400,{'error':'Write a QA comment for every Needs Fix test case: it tells the AI what to fix. Missing: '+', '.join(missing),'missing_comment':missing,'ai_called':False}
        P=ba_paths(ACTIVE_JOB);unresolved=[t['key'] for t in targets if qa_unresolved(qa_runs(P),t['key'])]
        if unresolved: return 409,{'error':'Previous Fix with AI ended with an error for: '+', '.join(unresolved)+'. Open the test case and click Retry or Cancel first.','unresolved':unresolved,'ai_called':False}
        if not COMPACT.exists(): return 409,{'error':'work/cases_compact.json not found: Fix with AI keeps cases.json and cases_compact.json in sync.','ai_called':False}
        if not claude_bin(): return 409,{'error':'Claude Code CLI (claude) not found. Install Claude Code to run Fix with AI.','ai_called':False}
        bid='qb-'+time.strftime('%Y%m%d%H%M%S')+'-'+os.urandom(3).hex()
        _qbatch['cur']={'batch_id':bid,'job':ACTIVE_JOB,'keys':[t['key'] for t in targets],'results':{},'current':None,'state':QB_RUNNING,
                        'started_at':now_iso(),'finished_at':None,'stop':False}
    print(f'▶ Fix all with AI {bid}: {len(targets)} test case(s) — {", ".join(t["key"] for t in targets)}',flush=True)
    threading.Thread(target=_qa_batch_worker,args=(bid,),daemon=True).start()
    return 200,{'ok':True,'batch':qa_batch_status()}

def qa_batch_stop(payload):
    b=_qbatch['cur']
    if not b or b.get('job')!=ACTIVE_JOB or b.get('state')!=QB_RUNNING: return 409,{'error':'Fix all with AI is not running.'}
    if payload.get('batch_id') and payload['batch_id']!=b['batch_id']: return 409,{'error':'This Fix all with AI run has already finished. Reload the page.'}
    b['stop']=True
    return 200,{'ok':True,'batch':qa_batch_status()}

def qa_batch_dismiss(payload):
    b=_qbatch['cur']
    if b and b.get('job')==ACTIVE_JOB and b.get('state')!=QB_RUNNING: _qbatch['cur']=None
    return 200,{'ok':True}

def _qa_batch_worker(bid):
    b=_qbatch['cur'];job=b['job']
    def res(key,**f): b['results'][key]=f;touch()
    try:
        for key in b['keys']:
            if b.get('stop'): break
            if ACTIVE_JOB!=job: b['stop']=True;break
            b['current']=key;touch()
            with _data_lock:
                targets,_=needs_fix_targets(job);t=next((x for x in targets if x['key']==key),None)
                if t is None: res(key,status='skipped',error='No longer in Needs Fix (QA changed the decision).');continue
                if not t['comment']: res(key,status='skipped',error='The QA comment was removed.');continue
                cur=load(DRAFT,{'cases':[]})['cases'][t['index']]
                code,r=qa_fix_action({'action':'start','index':t['index'],'key':key,'base_fingerprint':case_fingerprint(cur),'comment':t['comment'],'request_id':f'{bid}:{key}'})
            if code!=200: res(key,status='failed',error=str(r.get('error') or 'Fix with AI did not start')[:400]);continue
            run=r.get('run') or {}
            if r.get('already'): res(key,status=run.get('status') or 'no_changes',run_id=run.get('run_id'),error='This comment was already processed for this version — the AI was not called again.');continue
            rid=run.get('run_id')
            while (_ba['running'] or {}).get('run_id')==rid: time.sleep(0.5)
            fin=next((x for x in qa_runs(ba_paths(job))['runs'] if isinstance(x,dict) and x.get('run_id')==rid),{})
            res(key,status=fin.get('status') or 'failed',run_id=rid,error='; '.join(fin.get('errors') or [])[:400] or None)
    except Exception as e:
        print(f'✗ Fix all with AI {bid}: {e}',flush=True)
        b['error']=str(e)[:400]
    finally:
        b['current']=None;b['state']='stopped' if b.get('stop') and len(b['results'])<len(b['keys']) else 'done';b['finished_at']=now_iso()
        ok=sum(1 for v in b['results'].values() if v.get('status') in ('completed','partial'))
        print(f'■ Fix all with AI {bid}: {b["state"]} — changed {ok} of {len(b["keys"])}. В Qase ничего не отправлено.',flush=True)
        touch()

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
    info={k:m.get(k) for k in ('project','project_title','feature_title','feature_suite_url','started_at','finished_at','errors','step','groups','last_run')}
    info['cases']=[{'case_key':k,**v} for k,v in (m.get('cases') or {}).items()]
    st=m.get('state')
    if st=='running' and _qimport['running']!=job: st='failed';info['errors']=['Import was interrupted (server restarted). Click Import to Qase to continue — already created cases are kept.']
    if st=='done' and m.get('fingerprint')!=export_fingerprint(draft,state,job): st='changed'
    info['replace']=m.get('replace',True)
    info.update(qimport_delta(draft,m))
    return {'state':st,**info}

def qimport_fps(draft):
    """case_key → case_fingerprint(RU-кейс) для текущего черновика."""
    return {ckey(c,i):case_fingerprint(c) for i,c in enumerate(draft.get('cases',[]))}

def qimport_delta(draft,m):
    """Что изменилось после импорта: changed — кейс в Qase есть, но его содержание правилось (или журнал старый, без отпечатка);
    new — кейса в Qase ещё нет; removed — кейс удалён локально, но остался в Qase (импорт его не удаляет)."""
    done=m.get('cases') or {};cur=qimport_fps(draft)
    return {'changed_keys':[k for k in cur if k in done and done[k].get('fp')!=cur[k]],
            'new_keys':[k for k in cur if k not in done],'removed_keys':[k for k in done if k not in cur]}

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
        fps=plan.get('fps') or {};replace=bool(plan.get('replace',True));prev=m.get('cases') or {}
        # Повторный импорт (кейсы правились после импорта — требования изменились, ошибки, доработки):
        # новые кейсы создаются; изменённые (отпечаток RU-кейса не совпадает с журналом) при «Replace matching test cases»
        # обновляются в Qase на месте (PATCH /case/{code}/{id}, тот же Qase ID), без него — создаются заново как новые кейсы
        # (старые остаются в Qase нетронутыми, их ID сохраняются в previous_qase_ids). Неизменённые кейсы не отправляются.
        # Кейс с Qase ID из выгрузки Qase (поле id) при Replace обновляется по этому ID, без Replace — создаётся новый.
        todo,upd=[],[]
        for k,c,_ in triples:
            if k in prev:
                if prev[k].get('fp')!=fps.get(k): (upd if replace else todo).append((k,c))
            elif c.get('id') is not None and replace: upd.append((k,c))
            else: todo.append((k,c))
        # 1) Все кейсы проверяются ДО первой записи: неизвестное значение поля блокирует импорт целиком.
        for k,c in todo+upd: QI.case_payload(c,maps,customs,0)
        # 2) Папки: корневая → фича → дерево сьютов фичи (существующие переиспользуются, порядок = порядок тестирования).
        save(step='creating folders');created=list(m.get('created_suites') or [])
        root,new=QI.ensure_suite(code,QI.ROOT_SUITE,None)
        if new: created.append(QI.ROOT_SUITE)
        ft=plan['feature_title'];wid=re.match(r'\s*(\d{3,})',ft)
        desc=f'[https://dev.azure.com/valetax/Valetax/_workitems/edit/{wid.group(1)}](https://dev.azure.com/valetax/Valetax/_workitems/edit/{wid.group(1)})' if wid else ''
        feat,new=QI.ensure_suite(code,ft,root,desc)
        if new: created.append(ft)
        suites=dict(m.get('suites') or {})  # ' / '.join(путь) → id сьюта
        need={' / '.join(rel[k][:d]) for k,_ in todo+[(k,c) for k,c in upd if k in prev] for d in range(1,len(rel[k])+1)}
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
        # Защита от дублей (аудит 2026-12-05): ответ на POST мог потеряться (обрыв, таймаут, перезапуск) — кейс уже в Qase,
        # но не в журнале. Ключа идемпотентности у Qase API нет, поэтому перед созданием кейс ищется в своей папке:
        # тот же заголовок, описание и действия шагов, ID ещё не в журнале → кейс принимается (adopted), повторно не создаётся.
        done=dict(m.get('cases') or {});known={v.get('qase_id') for v in done.values()};in_suite={}
        for n,(k,c) in enumerate(todo,1):
            save(step=f'creating cases {n}/{len(todo)}');touch()
            g=' / '.join(rel[k]);sid=suites[g] if g else feat
            body=QI.case_payload(c,maps,customs,sid)
            if sid not in in_suite: in_suite[sid]=QI.suite_cases(code,sid)
            # suite_id проверяется и здесь: если Qase не применит фильтр, одинаковый кейс из другой папки не будет «принят» (повторный аудит)
            hits=[e for e in in_suite[sid] if e.get('id') not in known and str(e.get('suite_id'))==str(sid) and QI.same_case(e,body)]
            if len(hits)>1:
                raise QI.QaseError(f'{k}: {len(hits)} identical cases already exist in this Qase folder (ids {", ".join(str(e.get("id")) for e in hits)}). '
                                   'Remove the duplicates in Qase, then click Import to Qase to continue.')
            adopted=bool(hits)
            qid=hits[0]['id'] if hits else QI.call('POST',f'/case/{code}',body)['id']
            known.add(qid)
            old=done.get(k) or {};olds=list(old.get('previous_qase_ids') or [])+([old['qase_id']] if old.get('qase_id') and old.get('qase_id')!=qid else [])
            done[k]={'qase_id':qid,'title':c['title'],'suite':g,'url':QI.case_url(code,qid),'fp':fps.get(k),'imported_at':now_iso(),
                     **({'adopted':True} if adopted else {}),**({'previous_qase_ids':olds} if olds else {})};save(cases=done)
        # 4) Обновление изменённых кейсов на месте (Replace matching test cases): тот же Qase ID, новое содержание.
        for n,(k,c) in enumerate(upd,1):
            save(step=f'updating cases {n}/{len(upd)}');touch()
            if k in done:  # кейс создан этим импортом раньше — его папка наша, переносим в актуальную подпапку
                qid=done[k]['qase_id'];g=' / '.join(rel[k]);body=QI.case_payload(c,maps,customs,suites[g] if g else feat)
            else:  # кейс пришёл из выгрузки Qase (id) — обновляем содержание, папку не трогаем
                qid=c['id'];g=None;body=QI.case_payload(c,maps,customs,0);body.pop('suite_id',None)
            QI.call('PATCH',f'/case/{code}/{qid}',body)
            old=done.get(k) or {}
            done[k]={**old,'qase_id':qid,'title':c['title'],'suite':g if g is not None else old.get('suite',''),'url':QI.case_url(code,qid),
                     'fp':fps.get(k),'updated_at':now_iso(),**({} if k in prev else {'external':True})};save(cases=done)
        save(state='done',step='done',finished_at=now_iso(),errors=[],last_run={'created':len(todo),'updated':len(upd),'replace':replace})
        print(f'✓ Импорт в Qase: {len(done)} кейсов → {code} / {QI.ROOT_SUITE} / {ft}',flush=True)
    except Exception as e:
        save(state='failed',finished_at=now_iso(),errors=[str(e)[:2000]])
        print('✗ Импорт в Qase не выполнен: '+str(e)[:300],flush=True)
    finally: _qimport['running']=None;touch()

def start_qase_import(payload):
    """Проверка «уже идёт» и захват — атомарно под _data_lock: параллельные запросы не запускают второй импорт (дубли в Qase)."""
    with _data_lock:
        if closing_error(): return {'ok':False,'error':closing_error()}
        busy=busy_operation()
        if busy: return {'ok':False,'error':f'{busy} is already running'}
        _qimport['running']=ACTIVE_JOB
    started=False
    try:
        r=_start_qase_import(payload);started=bool(r.get('ok'));return r
    finally:
        if not started: _qimport['running']=None

def _start_qase_import(payload):
    if gate_error(): return {'ok':False,'error':gate_error()}
    draft=load(DRAFT,{'cases':[]});state=load(STATE,{'reviews':{}})
    tr=translation_status(draft,state)
    if tr['state']!='ready': return {'ok':False,'error':'Translate the approved test cases first (English JSON is not ready or outdated)'}
    ex=export_status(draft,state)  # перевод сделан с того же RU JSON: lint / сверка / подтверждение QA должны быть актуальны и сейчас
    if ex['state']!='ready':
        return {'ok':False,'error':'Qase JSON is not ready for import ('+{'invalid':'current lint or case-set check fails: '+'; '.join((ex.get('errors') or [])[:2]),
                'unconfirmed':'new unresolved items need QA confirmation — build the Qase JSON again and confirm'}.get(ex['state'],ex['state'])+'). Nothing was sent.'}
    code=str(payload.get('project','')).strip();ft=re.sub(r'\s+',' ',str(payload.get('feature_title',''))).strip()
    if not re.fullmatch(r'[A-Z0-9_]{2,10}',code) or code in qase_hidden_projects(): return {'ok':False,'error':'Choose a Qase project'}
    if not ft or len(ft)>255: return {'ok':False,'error':'Feature folder name is required (max 255 characters)'}
    groups={str(k):re.sub(r'\s+',' ',str(v)).strip()[:255] for k,v in (payload.get('groups') or {}).items()}
    try: QI.token()
    except QI.QaseError as e: return {'ok':False,'error':str(e)}
    fp=export_fingerprint(draft,state);path=qimport_path();m=load(path,{})
    replace=payload.get('replace',True) is not False  # «Replace matching test cases»: по умолчанию изменённые кейсы обновляются на месте
    if m.get('cases'):
        if m.get('fingerprint')==fp and m.get('state')=='done': return {'ok':False,'error':'These test cases are already in Qase'}
        if m.get('project')!=code or m.get('feature_title')!=ft:  # и продолжение прерванного, и повторный импорт — в ту же папку
            return {'ok':False,'error':f'These test cases are already in {m.get("project")} / {m.get("feature_title")}. Import them again into the same project and folder.'}
    else: m={}
    m.update({'state':'running','step':'starting','project':code,'project_title':str(payload.get('project_title') or code)[:200],'feature_title':ft,
              'groups':groups,'fingerprint':fp,'replace':replace,'started_at':now_iso(),'finished_at':None,'errors':[]})
    em=load(EXPORT_META,{})  # что QA подтвердил для этого набора кейсов — сохраняется вместе с записью об импорте
    m['confirmed_warnings']={'warnings_sig':em.get('warnings_ack'),'at':em.get('warnings_ack_at'),'items':em.get('acknowledged_items') or em.get('acknowledged_warnings') or []} if em.get('warnings_ack') else None
    write(path,m);job=ACTIVE_JOB  # _qimport['running'] уже захвачен в start_qase_import
    spawn(job,'Qase import',_qimport_worker,(job,{'project':code,'feature_title':ft,'groups':groups,'replace':replace,'fps':qimport_fps(draft)}))
    return {'ok':True,'qase_import':qimport_status(draft,state,job)}

class Handler(BaseHTTPRequestHandler):
    def reply(self,obj,status=200):
        b=json.dumps(obj,ensure_ascii=False).encode()
        self.send_response(status);self.send_header('Content-Type','application/json; charset=utf-8');self.send_header('Content-Length',str(len(b)));self.end_headers();self.wfile.write(b)
    def log_message(self,fmt,*args):
        if '/api/status' in str(args[:1]) or '/api/ping' in str(args[:1]): return
        super().log_message(fmt,*args)
    def request_problem(self,api,post):
        """Защита от запросов посторонних страниц (CSRF) и DNS rebinding → (код, текст) или None."""
        port=self.server.server_address[1];hosts={f'127.0.0.1:{port}',f'localhost:{port}'}
        if (self.headers.get('Host') or '') not in hosts: return 403,'Unexpected Host header'
        if not api: return None  # страница и статика: только Host (ссылка на Dashboard из другого приложения должна открываться)
        origin=self.headers.get('Origin')
        if origin is not None and origin not in {'http://'+h for h in hosts}: return 403,'Cross-origin request rejected'
        site=self.headers.get('Sec-Fetch-Site')
        if site is not None and site not in ('same-origin','none'): return 403,'Cross-site request rejected'
        if post:
            if (self.headers.get('Content-Type') or '').split(';')[0].strip().lower()!='application/json': return 415,'Content-Type must be application/json'
            if not hmac.compare_digest(self.headers.get(CSRF_HEADER) or '',CSRF_TOKEN): return 403,'csrf'
        return None
    def job_problem(self,path,payload=None,query_job=None):
        """Запрос вкладки относится к той фиче, с которой сейчас работает сервер (аудит 2026-12-05): ID фичи — заголовок
        X-QA-Job, поле job или ?job=. Для экспорта, скачивания, перевода и импорта он обязателен; в остальных запросах проверяется,
        если передан."""
        if path in JOB_FREE: return None
        given=[str(v) for v in (self.headers.get(JOB_HEADER),query_job,payload.get('job') if isinstance(payload,dict) else None) if v is not None]
        if not given:
            return 'Feature ID is missing in the request (X-QA-Job). Nothing was done. Reload the page.' if path in JOB_REQUIRED else None
        other=next((j for j in given if j!=ACTIVE_JOB),None)  # любое расхождение (заголовок, ?job=, поле job) — отказ
        if other is not None:
            return f'This tab shows feature {other}, but the Dashboard now works with {ACTIVE_JOB} (switched in another tab). Nothing was done. Reload the page.'
        return None
    def do_GET(self):
        from urllib.parse import parse_qs,urlsplit
        path=self.path.split('?',1)[0];query=parse_qs(urlsplit(self.path).query)
        bad=self.request_problem(path.startswith('/api/'),False)
        if bad: return self.reply({'error':bad[1]},bad[0])
        if path=='/api/status':
            return self.reply(server_status(self.server.server_address[1]))
        if path=='/api/csrf':
            return self.reply({'token':CSRF_TOKEN,'active_job':ACTIVE_JOB})
        jerr=self.job_problem(path,query_job=(query.get('job') or [None])[0])
        if jerr: return self.reply({'error':jerr,'job_mismatch':True},409)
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
            self.reply({'draft':draft,'state':{'reviews':rv},'ba_changes':ba_changes(draft),'fingerprints':{str(i):case_fingerprint(c) for i,c in enumerate(draft.get('cases',[]))},'removed_cases':[{f:x.get(f) for f in ('key','qase_id','removed_at','reason','issue','decision_version','qa_comment')}|{'title':(x.get('case') or {}).get('title')} for x in (load(job_base(ACTIVE_JOB)/'output/removed_cases.json',{'cases':[]}).get('cases') or []) if isinstance(x,dict)],'validation':{str(i):valid_case(c) for i,c in enumerate(draft.get('cases',[]))},'ai_reviews':ai,'requirements':requirements(),'discrepancies':discrepancies,'source_coverage':source_coverage(),'session':load_session(),'export_readiness':(rd:=export_readiness(ACTIVE_JOB,draft)),'export':export_status(draft,state,readiness=rd),'translation':translation_status(draft,state),'qase_import':qimport_status(draft,state),'requirements_gate':requirements_gate(),'generation':generation_status(ACTIVE_JOB),'ba_update':{'running':_ba['running'] if (_ba['running'] or {}).get('kind')!='qa_fix' else None,'removals':pending_removals()},'qa_fix':qa_fix_status(),'fields':review_fields(),'jobs':jobs_data(),'active_job':ACTIVE_JOB})
        elif self.path.split('?',1)[0]=='/api/qa_fix':
            if _standby['on']: return self.reply({'error':'Server is stopped. Click Start server.','standby':True},503)
            from urllib.parse import parse_qs,urlsplit
            key=(parse_qs(urlsplit(self.path).query).get('key') or [None])[0]
            recover_ba_updates()
            return self.reply(qa_fix_status(key=key,history=True))
        elif path=='/api/export/download':
            # Выдаётся только актуальный и валидный Qase JSON; устаревший — 409 (нужно сформировать заново).
            if _standby['on']: return self.reply({'error':'Server is stopped. Click Start server.','standby':True},503)
            st=export_status(load(DRAFT,{'cases':[]}),load(STATE,{'reviews':{}}))
            if gate_error(): return self.reply({'error':gate_error()},409)
            if st['state']!='ready': return self.reply({'error':'Qase JSON is not ready or outdated — build it again','export':st},409)
            b=QASE_JSON.read_bytes();self.send_response(200);self.send_header('Content-Type','application/json; charset=utf-8');self.send_header('Content-Length',str(len(b)))
            self.send_header('Content-Disposition','attachment; filename="'+QASE_JSON.name+'"');self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(b)
        elif path=='/api/cases/download':
            # Текущий набор кейсов фичи как есть (output/draft/cases.json): только чтение, без проверок готовности к Qase.
            if _standby['on']: return self.reply({'error':'Server is stopped. Click Start server.','standby':True},503)
            if not DRAFT.exists(): return self.reply({'error':'No test cases for this feature yet'},404)
            b=DRAFT.read_bytes();name=f"{ACTIVE_JOB or 'feature'}_cases.json"
            self.send_response(200);self.send_header('Content-Type','application/json; charset=utf-8');self.send_header('Content-Length',str(len(b)))
            self.send_header('Content-Disposition','attachment; filename="'+name+'"');self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(b)
        elif self.path=='/api/qase/projects':
            if _standby['on']: return self.reply({'error':'Server is stopped. Click Start server.','standby':True},503)
            try: return self.reply({'ok':True,'projects':QI.projects(qase_hidden_projects()),'root_suite':QI.ROOT_SUITE})
            except QI.QaseError as e: return self.reply({'error':str(e)},502)
        elif path=='/api/translate/download':
            if _standby['on']: return self.reply({'error':'Server is stopped. Click Start server.','standby':True},503)
            st=translation_status(load(DRAFT,{'cases':[]}),load(STATE,{'reviews':{}}))
            if gate_error(): return self.reply({'error':gate_error()},409)
            if st['state']!='ready': return self.reply({'error':'English Qase JSON is not ready or outdated — translate again','translation':st},409)
            ex=export_status(load(DRAFT,{'cases':[]}),load(STATE,{'reviews':{}}))
            if ex['state']!='ready': return self.reply({'error':'Qase JSON is not ready ('+ex['state']+') — the English copy is built from it; resolve that first','export':ex},409)
            en=translate_paths(ACTIVE_JOB)['en'];b=en.read_bytes();self.send_response(200);self.send_header('Content-Type','application/json; charset=utf-8');self.send_header('Content-Length',str(len(b)))
            self.send_header('Content-Disposition','attachment; filename="'+en.name+'"');self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(b)
        else: self.reply({'error':'Not found'},404)
    def do_POST(self):
        try:
            n=int(self.headers.get('Content-Length','0'))
            if n>2_000_000: return self.reply({'error':'Too large'},413)
            bad=self.request_problem(True,True)
            if bad: return self.reply({'error':'Request rejected: '+bad[1] if bad[1]!='csrf' else 'Request rejected: the page session expired. Reload the page.','csrf':bad[1]=='csrf'},bad[0])
            payload=json.loads(self.rfile.read(n))
            if not isinstance(payload,dict): return self.reply({'error':'JSON object expected'},400)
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
            if self.path in LOCKED_POST:
                _data_lock.acquire();self._locked=True  # освобождается в finally ниже
            jerr=self.job_problem(self.path,payload)  # под _data_lock: фича не переключится между проверкой и действием
            if jerr: return self.reply({'error':jerr,'job_mismatch':True},409)
            if self.path in ('/api/job_select','/api/job_delete','/api/job_create') and busy_operation():
                return self.reply({'error':f'{busy_operation()} is running. Switch the feature when it finishes.'},409)
            if self.path=='/api/job_delete':  # каталог фичи переносится в корзину: аренду не берём (её снятие создало бы каталог заново), только проверяем
                tgt=str(payload.get('id','')).strip()
                if JOB_ID_RE.fullmatch(tgt) and job_base(tgt).is_dir() and tgt not in _leases:
                    cur=GL.info(gen_dir(tgt))
                    if cur and not _own_stale_lease(GL.status(gen_dir(tgt),LEASE_TTL_S)):
                        return self.reply({'error':f'The feature data is in use by {lease_owner_text(cur)}. The feature was not deleted.','lease_busy':True},409)
            elif self.path in LEASED_POST:
                try: self._lease=lease_hold(ACTIVE_JOB,self.path.rsplit('/',1)[-1])  # освобождается в finally ниже
                except LeaseBusyError as e: return self.reply({'error':str(e),'lease_busy':True},409)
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
                with _data_lock:  # проверка и закрытие для новых операций — атомарно с их захватом (повторный аудит 2026-12-05)
                    busy=busy_operation()
                    if busy: return self.reply({'error':f'{busy} is running. Restart or stop the server when it finishes.','busy':True},409)
                    _restart['closing']=True
                restart=self.path=='/api/restart';_restart['requested']=restart
                print(('⟳ Перезапуск сервера по запросу из Dashboard. ' if restart else '■ Остановка сервера по запросу из Dashboard. ')+drafts_note(),flush=True)
                self.reply({'ok':True,'restart':restart})
                threading.Thread(target=self.server.shutdown,daemon=True).start();return
            if self.path=='/api/extend':
                return self.reply(server_status(self.server.server_address[1]))
            if self.path=='/api/save':
                code,r=save_case(payload);return self.reply(r,code)
            if self.path=='/api/decision':
                draft=load(DRAFT,{'cases':[]});i=payload.get('index');status=payload.get('status')
                if not isinstance(i,int) or not 0<=i<len(draft['cases']) or status not in ('approved','needs_fix','pending'):return self.reply({'error':'Invalid decision'},400)
                state=load(STATE,{'reviews':{}})
                err=stale_check(payload,draft['cases'][i],i,state)
                if err: return self.reply({'error':err,'stale':True},409)
                if status=='approved' and valid_case(draft['cases'][i]):return self.reply({'error':'Fix validation errors before approval'},400)
                key=ckey(draft['cases'][i],i);prev=state['reviews'].get(key) or {}
                qr=_ba['running']
                if qr and qr.get('kind')=='qa_fix' and qr.get('key')==key:  # иначе результат AI молча заменил бы решение QA на Pending (Stage 6.3)
                    return self.reply({'error':f'Fix with AI is running for {key}. Approve or Needs Fix after it finishes — the result needs your review anyway.'},409)
                rec={'status':status,'comment':str(payload.get('comment',''))[:2000], 'fingerprint':case_fingerprint(draft['cases'][i]),'package':package_id()}
                if status!='approved' and (prev.get('edited') or prev.get('comment')==LEGACY_EDITED_COMMENT): rec['edited']=True
                if status!='approved' and prev.get('qa_fix'): rec['qa_fix']=prev['qa_fix']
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
            if self.path=='/api/qa_fix':
                code,r=qa_fix_action(payload);return self.reply(r,code)
            if self.path=='/api/export':
                if gate_error(): return self.reply({'error':gate_error()},409)
                draft=load(DRAFT,{'project':'','cases':[]});state=load(STATE,{'reviews':{}})
                cases=[c for i,c in enumerate(draft['cases']) if effective_review(c,state.get('reviews',{}).get(ckey(c,i),{})).get('status')=='approved' and not valid_case(c)]
                if not cases:return self.reply({'error':'No approved valid cases'},400)
                rd=export_readiness(ACTIVE_JOB,draft)
                if rd['problems']: return self.reply({'error':'Export is not ready: '+'; '.join(rd['problems']),'errors':rd['lint']['errors'][:20]},409)
                need=confirmation_needed(rd,payload.get('acknowledge_warnings'))
                if need: return self.reply(need,409)
                write(APPROVED,{'project':draft.get('project',''),'suite_path':draft.get('suite_path',[]),'cases':cases})
                if rd['warnings_sig']: record_confirmation(ACTIVE_JOB,rd,export_fingerprint(draft,state),'export (approved_cases.json)',len(cases))
                return self.reply({'ok':True,'count':len(cases),'path':str(APPROVED.relative_to(ROOT)),'note':'Next: python3 scripts/dashboard_adapter.py approved'})
            if self.path=='/api/qase/import':
                if payload.get('confirm') is not True: return self.reply({'error':'Explicit confirmation is required'},400)
                r=start_qase_import(payload);return self.reply(r,200 if r['ok'] else 409)
            if self.path=='/api/translate':
                r=start_translation(payload.get('acknowledge_warnings'));return self.reply(r,200 if r['ok'] else 409)
            if self.path=='/api/export_qase':
                r=build_qase_export(payload.get('acknowledge_warnings'));return self.reply(r,200 if r['ok'] else 409 if r.get('needs_confirmation') else 422)
            return self.reply({'error':'Not found'},404)
        except (ValueError,TypeError,json.JSONDecodeError) as e:self.reply({'error':str(e)},400)
        finally:
            tok=getattr(self,'_lease',None)
            if tok: self._lease=None;lease_release(tok)
            if getattr(self,'_locked',False): self._locked=False;_data_lock.release()

if __name__=='__main__':
    port=int(os.environ.get('QA_REVIEW_PORT','8765'))
    url=f'http://127.0.0.1:{port}'
    try: httpd=ThreadingHTTPServer(('127.0.0.1',port),Handler)
    except OSError as e:
        print(f'Порт {port} занят ({e}). Возможно, Dashboard уже запущен: {url}\nДругой порт: QA_REVIEW_PORT=8766 python3 review/server.py',flush=True); sys.exit(1)
    try: recover_ba_updates()  # незавершённые BA Update / Fix with AI после падения: откат записи, failed с Retry (без повторного вызова AI)
    except Exception as e: print('! Recovery check failed: '+str(e)[:200],flush=True)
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
        os.environ['QA_REVIEW_CSRF']=CSRF_TOKEN  # открытая вкладка продолжает работать с тем же токеном
        os.execv(sys.executable,[sys.executable,str(Path(__file__).resolve())]+sys.argv[1:])
