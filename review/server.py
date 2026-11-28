#!/usr/bin/env python3
"""Local-only review dashboard. No Qase write functionality.

v2: статусы ревью хранятся по case_key (стабильно при перегенерации/перестановке кейсов),
наружу отдаются по индексу — index.html не меняется по API.
"""
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path
import json, copy, os, re, sys, threading, webbrowser, hashlib, time
ROOT=Path(__file__).resolve().parents[1]
DRAFT=ROOT/'output/draft/cases.json'
STATE=ROOT/'output/review_state.json'
APPROVED=ROOT/'output/approved/approved_cases.json'
# Сессия ревью: несохранённые черновики (автосохранение из Dashboard) и состояние «перерыв».
# Не влияет на решения QA (review_state.json) и на cases.json, пока QA не сохранит правку.
SESSION=ROOT/'output/review_session.json'
HTML=Path(__file__).with_name('index.html')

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

def touch():
    with _lock: _activity['last']=time.time(); _activity['warned']=False

def remaining():
    if not IDLE_TIMEOUT_S: return None
    with _lock: return max(0,int(IDLE_TIMEOUT_S-(time.time()-_activity['last'])))

def server_status(port):
    r=remaining()
    return {'ok':True,'url':f'http://127.0.0.1:{port}','started_at':int(STARTED_AT),'uptime_s':int(time.time()-STARTED_AT),
            'idle_timeout_s':IDLE_TIMEOUT_S,'remaining_s':r,'warn_before_s':WARN_BEFORE_S,'warning':r is not None and r<=WARN_BEFORE_S}

def watchdog(httpd):
    while True:
        time.sleep(1)
        r=remaining()
        if r is None: return
        if r<=WARN_BEFORE_S and not _activity['warned']:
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

def coverage(draft,ai_reviews):
    """Requirements Coverage: AC из work/ac.json × source_ref кейсов × вердикты AI Reviewer.
    Только для отдельного раздела Dashboard; трассировка в данных кейсов не меняется."""
    ac_doc=load(ROOT/'work/ac.json',{'items':[],'uncovered':[]})
    reasons={u.get('id'):str(u.get('reason','')) for u in ac_doc.get('uncovered',[]) if isinstance(u,dict)}
    linked={}
    for i,c in enumerate(draft.get('cases',[])):
        for aid in dict.fromkeys(re.findall(r'AC-\d+',str(c.get('source_ref','')))):
            linked.setdefault(aid,[]).append({'index':i,'title':c.get('title',''),'ai_status':(ai_reviews.get(ckey(c,i)) or {}).get('status')})
    groups={'covered':[],'disputed':[],'uncovered':[]}
    for item in ac_doc.get('items',[]):
        aid=item.get('id');cases=linked.get(aid,[]);reason=reasons.get(aid,'')
        flagged=[x for x in cases if x['ai_status'] in ('NEEDS_FIX','NEEDS_CLARIFICATION')]
        entry={'id':aid,'quote':item.get('quote',''),'cases':cases,'reason':reason}
        if flagged: entry['reason']='AI Reviewer: '+', '.join(f"{x['title']} — {x['ai_status']}" for x in flagged); groups['disputed'].append(entry)
        elif cases: groups['covered'].append(entry)
        elif any(m.lower() in reason.lower() for m in DISPUTED_MARKERS): groups['disputed'].append(entry)
        else: groups['uncovered'].append(entry)
    return {'source':ac_doc.get('source',''),'total':len(ac_doc.get('items',[])),**groups}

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
        touch()
        if self.path=='/':
            b=HTML.read_bytes();self.send_response(200);self.send_header('Content-Type','text/html; charset=utf-8');self.send_header('Content-Length',str(len(b)));self.end_headers();self.wfile.write(b)
        elif self.path=='/api/data':
            draft=load(DRAFT,{'project':'','cases':[]}); state=load(STATE,{'reviews':{}}); ai=load(ROOT/'output/ai_reviews.json',{})
            self.reply({'draft':draft,'state':{'reviews':reviews_by_index(draft,state)},'validation':{str(i):valid_case(c) for i,c in enumerate(draft.get('cases',[]))},'ai_reviews':ai,'coverage':coverage(draft,ai),'session':load_session()})
        else: self.reply({'error':'Not found'},404)
    def do_POST(self):
        try:
            n=int(self.headers.get('Content-Length','0'))
            if n>2_000_000: return self.reply({'error':'Too large'},413)
            payload=json.loads(self.rfile.read(n))
            if self.path=='/api/ping':
                if payload.get('active'): touch()
                return self.reply(server_status(self.server.server_address[1]))
            if not payload.get('auto'): touch()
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
            if self.path=='/api/export':
                draft=load(DRAFT,{'project':'','cases':[]});state=load(STATE,{'reviews':{}})
                cases=[c for i,c in enumerate(draft['cases']) if effective_review(c,state.get('reviews',{}).get(ckey(c,i),{})).get('status')=='approved' and not valid_case(c)]
                if not cases:return self.reply({'error':'No approved valid cases'},400)
                write(APPROVED,{'project':draft.get('project',''),'suite_path':draft.get('suite_path',[]),'cases':cases})
                return self.reply({'ok':True,'count':len(cases),'path':str(APPROVED.relative_to(ROOT)),'note':'Next: python3 scripts/dashboard_adapter.py approved'})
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
