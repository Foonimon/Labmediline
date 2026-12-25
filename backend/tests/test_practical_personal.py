"""A24 candidate: pending transfer to isolated Worktree; no tests run remotely yet."""
import uuid
from datetime import timedelta
from sqlalchemy import select
from app.config import get_settings
from app.db import SessionLocal
from app.models import User,Agent,WorkJob,PersonalBriefing,UserCustomerScope
from app.harness import personal,practical
from app import jobs
from tests.test_h01_s014 import scenario,send

def users(d):
    with SessionLocal() as db:
        u=db.scalar(select(User).where(User.email==f"h01-staff-{d['suffix']}@demo.local"))
        a=db.scalar(select(Agent).where(Agent.user_id==u.user_id))
        return u.user_id,a.agent_id,u.org_id

def create(staff,**kw):
    r=staff.post('/api/practical/tasks',json={'request_key':uuid.uuid4().hex,'title':'합성 실무 업무',**kw})
    assert r.status_code==200,r.text
    return r.json()

def patch(staff,t,**kw):
    return staff.patch('/api/practical/tasks/'+t['task_id'],json={'expected_revision':t['revision'],**kw})

def link(staff,t,event):
    return staff.post('/api/practical/tasks/'+t['task_id']+'/links',json={'expected_revision':t['revision'],'kind':'event_id','ref_id':event})

def event(staff,cid=None,day=None,**kw):
    r=staff.post('/api/team/events',json={'title':'합성 방문','customer_id':cid,'start_date':(day or practical.today()).isoformat(),'kind':'VISIT',**kw})
    assert r.status_code==200,r.text
    return r.json()

def test_shared_task_and_two_visits_not_two_tasks(scenario):
    d,staff,admin=scenario
    t=create(staff,customer_id=d['ref'],device_id=d['old'],due_date=(practical.today()-timedelta(days=1)).isoformat())
    assert t['status']=='OPEN' and t['overdue'] and t['revision']==1
    t2=staff.post('/api/practical/tasks',json={'request_key':t['request_key'],'title':t['title'],'customer_id':d['ref'],'device_id':d['old'],'due_date':t['due_date']})
    assert t2.status_code==200 and t2.json()['task_id']==t['task_id']
    assert staff.post('/api/practical/tasks',json={'request_key':t['request_key'],'title':'다른 작업','customer_id':d['ref']}).status_code==409
    evs=[event(staff,d['ref']),event(staff,d['ref'])]
    for e in evs:
        r=link(staff,t,e['event_id']);assert r.status_code==200,r.text;t=r.json()
    assert len(t['links'])==2
    for e in evs:assert staff.patch('/api/team/events/'+e['event_id'],json={'status':'DONE'}).status_code==200
    assert staff.get('/api/practical/tasks').json()['summary']=={'total':1,'open':1,'in_progress':0,'completed':0,'overdue':1,'follow_up':0}
    assert patch(staff,t,status='COMPLETED',result='done').status_code==400
    p=patch(staff,t,status='IN_PROGRESS');assert p.status_code==200,p.text;t=p.json()
    assert patch(staff,t,status='COMPLETED').status_code==400
    p=patch(staff,t,status='COMPLETED',result='합성 조치 결과',follow_up='후속 확인');assert p.status_code==200,p.text;t=p.json()
    assert t['result_provenance']=='STAFF_REPORTED' and t['completed_at']
    assert staff.get('/api/personal-agent').json()['summary']['completed']==1
    assert staff.get('/api/practical/team').json()['summary']['completed']==1
    assert admin.get('/api/practical/team').json()['items']==[]
    hist=staff.get('/api/practical/tasks/'+t['task_id']+'/history').json()['items']
    assert [r['revision'] for r in hist]==[1,2,3,4,5] and len(hist[2]['snapshot']['links'])==2
    assert admin.get('/api/practical/tasks/'+t['task_id']+'/history').status_code==404

def test_scope_revision_and_no_read_task(scenario):
    d,staff,_=scenario
    assert staff.post('/api/practical/tasks',json={'request_key':'denied','title':'denied','customer_id':d['forbidden']}).status_code==403
    assert staff.post('/api/practical/tasks',json={'request_key':'mismatch','title':'invalid','customer_id':d['other'],'device_id':d['old']}).status_code==400
    t=create(staff,customer_id=d['ref'])
    assert patch(staff,t,status='IN_PROGRESS').status_code==200
    assert patch(staff,t,status='WAITING').status_code==409
    sid=staff.post('/api/sessions',json={}).json()['session_id']
    send(staff,sid,'안녕')
    assert len(staff.get('/api/practical/tasks').json()['items'])==1

def schedule(staff):
    r=staff.patch('/api/personal-agent/settings',json={'briefing_enabled':True,'reminder_enabled':True,'suggestion_enabled':True})
    assert r.status_code==200,r.text

def enqueue_for(agent,day):
    with SessionLocal() as db:
        personal.enqueue_due(db,personal.slot(day,'07:59'))
        key=f'personal-briefing:{agent}:{day}'
        assert not db.scalar(select(WorkJob.job_id).where(WorkJob.idempotency_key==key))
        personal.enqueue_due(db,personal.slot(day,'08:00'))
        j=db.scalar(select(WorkJob).where(WorkJob.idempotency_key==key))
        assert j
        jid=j.job_id
        personal.enqueue_due(db,personal.slot(day,'08:01'))
        assert db.scalar(select(WorkJob.job_id).where(WorkJob.idempotency_key==key))==jid
        return jid

def test_daily_briefing_scheduler_and_own_chat(scenario,monkeypatch):
    d,staff,admin=scenario
    monkeypatch.setattr(get_settings(),'personal_agent_scheduler_enabled',True)
    # Owner 2026-12-14: 회사 정책(모든 직원 브리핑)을 끈 '개인 선택' 모드를 시험(개인 기본 OFF·개인이 켜야 예약) — 정책 켠 동작은 test_briefing_badges
    monkeypatch.setattr(get_settings(), 'personal_briefing_all_staff', False)
    monkeypatch.setattr(get_settings(), 'personal_briefing_weekdays_only', False)
    uid,aid,oid=users(d);day=practical.today()
    start=staff.get('/api/personal-agent').json()
    assert start['agent_id']==str(aid) and not start['settings']['briefing_enabled'] and start['settings']['briefing_time']=='08:00'
    chat1=staff.post('/api/personal-agent/chat').json()['session_id']
    assert staff.post('/api/personal-agent/chat').json()['session_id']==chat1
    assert admin.get('/api/sessions/'+chat1+'/messages').status_code==404
    task=create(staff,customer_id=d['ref'],due_date=(day-timedelta(days=1)).isoformat())
    ev=event(staff,d['ref'],start_time='10:00')
    event(staff,d['ref'],start_time='10:00')
    schedule(staff)
    jid=enqueue_for(aid,day)
    assert jobs.claim_and_process(jid)=='SUCCEEDED'
    assert jobs.claim_and_process(jid) is None
    items=staff.get('/api/personal-agent/briefings').json()['items']
    assert len(items)==1
    b=items[0];p=b['payload']
    assert p['mode']=='DETERMINISTIC_DB' and p['is_demo']
    assert p['tasks'][0]['task_id']==task['task_id'] and p['tasks'][0]['overdue']
    assert p['suggestions'][0]['task_id']==task['task_id'] and len(p['same_start_conflicts'])==1
    assert ev['event_id'] in {e['event_id'] for e in p['events']}
    assert d['old'] in p['visits'][0]['device_ids']
    assert not b['read_at']
    assert admin.post('/api/personal-agent/briefings/'+b['briefing_id']+'/read').status_code==404
    assert staff.post('/api/personal-agent/briefings/'+b['briefing_id']+'/read').status_code==200
    assert staff.get('/api/personal-agent/briefings').json()['items'][0]['read_at']
    with SessionLocal() as db:
        scope=db.get(UserCustomerScope,(uid,uuid.UUID(d['ref'])));db.delete(scope);db.commit()
    p=staff.get('/api/personal-agent/briefings').json()['items'][0]['payload']
    assert not p['tasks'] and not p['events'] and not p['visits'] and not p['suggestions']

def test_queued_account_disable(scenario,monkeypatch):
    d,staff,_=scenario
    monkeypatch.setattr(get_settings(),'personal_agent_scheduler_enabled',True)
    monkeypatch.setattr(get_settings(),'personal_briefing_weekdays_only',False)   # 주말에 돌려도 같은 결과(평일 규칙은 따로 시험)
    uid,aid,_=users(d);day=practical.today()
    schedule(staff);jid=enqueue_for(aid,day)
    with SessionLocal() as db:
        db.get(User,uid).active=False;db.commit()
    assert jobs.claim_and_process(jid)=='SUCCEEDED'
    with SessionLocal() as db:
        assert db.get(WorkJob,jid).checkpoint['briefing_outcome']=='SKIPPED_DISABLED_OR_REVOKED'
        assert not db.scalar(select(PersonalBriefing).where(PersonalBriefing.agent_id==aid))

def test_worker_process_restart_preserves_daily_briefing(scenario,monkeypatch):
    """Two distinct OS processes; injected transaction failure and simulated lease expiry."""
    import os,sys,subprocess
    from datetime import datetime,timezone
    from app.models import User,WorkJob
    d,staff,admin=scenario
    monkeypatch.setattr(get_settings(),"personal_agent_scheduler_enabled",True)
    monkeypatch.setattr(get_settings(),'personal_briefing_weekdays_only',False)   # 주말에 돌려도 같은 결과(평일 규칙은 따로 시험)
    uid,aid,_=users(d);day=practical.today()
    schedule(staff)
    task=create(staff,customer_id=d["ref"])
    jid=enqueue_for(aid,day)
    # No browser/login session required by the worker.
    assert staff.post("/api/auth/logout").status_code==200
    env=os.environ.copy()
    env["PERSONAL_AGENT_SCHEDULER_ENABLED"]="true"
    env["JOB_LOOP_IN_API"]="false"
    code="""import uuid,os,sys,json
from app import jobs
from app.config import get_settings
s=get_settings()
assert s.model_provider=='fixture' and not s.allow_paid_api and not s.test_ai_enabled
assert '@127.0.0.1:55439/labmediline_qa_' in s.db_url()
if sys.argv[2]!='none':jobs.inject_fault(sys.argv[2])
result=jobs.claim_and_process(uuid.UUID(sys.argv[1]))
print(json.dumps({'pid':os.getpid(),'worker':jobs.WORKER_ID,'result':result}))
"""
    import json
    def worker(fault):
        p=subprocess.run([sys.executable,"-c",code,str(jid),fault],env=env,capture_output=True,text=True,timeout=30)
        assert p.returncode==0,p.stderr
        return json.loads(p.stdout.strip().splitlines()[-1])
    first=worker("before_final_commit")
    assert first["result"]=="CRASHED"
    with SessionLocal() as db:
        j=db.get(WorkJob,jid);assert j.status=="RUNNING" and j.attempts==1
        assert not db.scalar(select(PersonalBriefing).where(PersonalBriefing.agent_id==aid))
        j.lease_until=datetime.now(timezone.utc)-timedelta(seconds=1);db.commit()
    second=worker("after_final_commit")
    assert second["pid"]!=first["pid"] and second["result"]=="CRASHED"
    third=worker("none")
    assert third["result"] is None
    with SessionLocal() as db:
        rows=list(db.scalars(select(PersonalBriefing).where(PersonalBriefing.agent_id==aid)))
        j=db.get(WorkJob,jid)
        assert len(rows)==1 and rows[0].payload["tasks"][0]["task_id"]==task["task_id"]
        assert j.status=="SUCCEEDED" and j.attempts==2
        assert j.checkpoint["briefing_outcome"]=="COMPLETED"

def test_briefing_qc_cal_staff_note_provenance(scenario,monkeypatch):
    from decimal import Decimal
    from app.models import QcResult,CalEvent,CustomerNote
    d,staff,_=scenario
    monkeypatch.setattr(get_settings(),"personal_agent_scheduler_enabled",True)
    monkeypatch.setattr(get_settings(),'personal_briefing_weekdays_only',False)   # 주말에 돌려도 같은 결과(평일 규칙은 따로 시험)
    uid,aid,oid=users(d);day=practical.today()
    event(staff,d["ref"])
    with SessionLocal() as db:
        q=QcResult(org_id=oid,device_id=uuid.UUID(d["old"]),measured_at=day,analyte="SYN",
                  value=Decimal("1.25"),value_raw="1.25",unit="synthetic",source_row=1)
        c=CalEvent(org_id=oid,device_id=uuid.UUID(d["old"]),performed_at=day,analyte="SYN",result="synthetic",source_row=1)
        n=CustomerNote(org_id=oid,customer_id=uuid.UUID(d["ref"]),content="합성 직원 기록",created_by=uid)
        db.add_all([q,c,n]);db.flush()
        qid,cid,nid=map(str,(q.qc_id,c.cal_id,n.note_id));db.commit()
    schedule(staff);jid=enqueue_for(aid,day)
    assert jobs.claim_and_process(jid)=="SUCCEEDED"
    v=staff.get("/api/personal-agent/briefings").json()["items"][0]["payload"]["visits"][0]
    assert v["qc_ids"]==[qid] and v["cal_ids"]==[cid] and v["staff_note_ids"]==[nid]
    assert v["note_provenance"]=="STAFF_REPORTED_NOT_APPROVED"
    with SessionLocal() as db:
        db.get(CustomerNote,uuid.UUID(nid)).active=False;db.commit()
    v=staff.get("/api/personal-agent/briefings").json()["items"][0]["payload"]["visits"][0]
    assert not v["staff_note_ids"]

def test_team_overview_todo_display_fields(scenario):
    # 업무 현황 할 일 목록: 본인 업무에 거래처명(권한 범위)·지시자(본인이 아닐 때만)를 표시용으로 붙인다.
    d,staff,_=scenario
    t=create(staff,title='합성 할 일',customer_id=d['ref'])
    item=next(x for x in staff.get('/api/practical/team').json()['items'] if x['task_id']==t['task_id'])
    assert item['customer_name'] and item['assigned_by'] is None
    p=patch(staff,t,status='IN_PROGRESS');assert p.status_code==200,p.text
    p=patch(staff,p.json(),status='COMPLETED',result='할 일 목록에서 완료 체크');assert p.status_code==200,p.text
    assert patch(staff,p.json(),status='IN_PROGRESS').status_code==409  # 완료 후 재개 불가 → 화면은 지연 확정 방식 실행 취소
