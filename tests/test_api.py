from datetime import date,timedelta
from zoneinfo import ZoneInfo
from datetime import datetime,timezone
import pytest
import psycopg
from fastapi.testclient import TestClient
from app import main

main.migrate()

def setup_function():
    with main.db() as c:
        patients=[('p_8841','FAC-0101','0101-000471','Thandiwe','Banda','1991-03-14','female',None),('p_8842','FAC-0101','0101-000472','Mulenga','Phiri','1978-11-02','male',None),('p_8843','FAC-0101','0101-000473','Chanda','Mwale','1986-05-30','female',None),('p_8844','FAC-0101','0101-000474','Bwalya','Mumba','1969-01-19','male',None),('p_8846','FAC-0101','0101-000476','Musonda','Lungu','2001-08-07','female',None),('p_018','FAC-0207','0207-000018','Chipo','Zulu','2015-07-23','female',None)]
        for row in patients:c.execute('INSERT INTO patient(id,facility_id,patient_number,first_name,last_name,date_of_birth,sex,phone_number,created_at) VALUES(?,?,?,?,?,?,?,?,?)',(*row[:5],date.fromisoformat(row[5]),row[6],row[7],datetime(2026,1,1,tzinfo=timezone.utc)))
        visits=[('p_8841','2026-07-02','2026-08-02','routine'),('p_8841','2026-08-05','2026-09-05','follow_up'),('p_8842','2026-08-20','2026-09-10','routine'),('p_8843','2026-08-28','2026-09-28','routine'),('p_8844','2026-09-01','2026-09-29','follow_up'),('p_8846','2026-09-15','2026-10-06','routine'),('p_018','2026-09-28',None,'unscheduled')]
        for v in visits:c.execute('INSERT INTO visit(patient_id,visit_date,next_appointment_date,visit_type,created_at) VALUES(?,?,?,?,?)',(v[0],date.fromisoformat(v[1]),date.fromisoformat(v[2]) if v[2] else None,v[3],datetime(2026,1,1,tzinfo=timezone.utc)))
        c.execute('INSERT INTO contact_attempt(patient_id,contacted_at,note,recorded_by,created_at) VALUES(?,?::timestamptz,?,?,?::timestamptz)',('p_8842','2026-09-29T09:14:00Z','Home visit by community health worker; patient not at home','chw.fac0101','2026-01-01T00:00:00Z'))
client=TestClient(main.app); HEAD={'Authorization':'Bearer district-demo'}
def test_worked_examples():
    r=client.get('/api/follow-up',params={'facility_id':'FAC-0101','reference_date':'2026-10-06'},headers=HEAD); assert r.status_code==200
    assert [(x['patient_number'],x['days_overdue'],x['follow_up_status']) for x in r.json()['items']]==[('0101-000471',31,'overdue'),('0101-000472',26,'overdue'),('0101-000473',8,'overdue'),('0101-000474',7,'missed'),('0101-000476',0,'due_soon')]
    assert datetime.fromisoformat(r.json()['items'][1]['last_contact_attempt'].replace('Z','+00:00'))==datetime(2026,9,29,9,14,tzinfo=timezone.utc)
    other=client.get('/api/follow-up',params={'facility_id':'FAC-0207','reference_date':'2026-10-06'},headers=HEAD)
    assert other.status_code==200 and other.json()['items']==[]
def test_status_boundaries_and_pagination():
    with main.db() as c:
        for i,days in enumerate([-8,-7,-1,0,1,7,8]):
            pid=f'b{i}'; c.execute('INSERT INTO patient VALUES(?,?,?,?,?,?,?,?,?)',(pid,'FAC-0101','b'+str(i),'Boundary','Case',date(2000,1,1),'other',None,datetime.now(timezone.utc)))
            appt=date(2026,10,6)-timedelta(days=days); c.execute('INSERT INTO visit(patient_id,visit_date,next_appointment_date,visit_type,created_at) VALUES(?,?,?,?,?)',(pid,date(2026,1,1),appt,'routine',datetime.now(timezone.utc)))
    rows=client.get('/api/follow-up',params={'facility_id':'FAC-0101','reference_date':'2026-10-06','page_size':50},headers=HEAD).json()['items']
    m={r['patient_number']:r['follow_up_status'] for r in rows}; assert 'b0' not in m and m['b1']=='due_soon' and m['b2']=='due_soon' and m['b3']=='due_soon' and m['b4']=='missed' and m['b5']=='missed' and m['b6']=='overdue'
    assert client.get('/api/follow-up',params={'facility_id':'FAC-0101','page':2,'page_size':2,'reference_date':'2026-10-06'},headers=HEAD).json()['total']==11
def test_access_and_contact():
    assert client.get('/api/follow-up?facility_id=FAC-0207',headers={'Authorization':'Bearer clinician-fac0101'}).status_code==403
    assert client.post('/api/follow-up/p_8841/contacted',json={'contacted_at':'2026-10-06T12:00:00Z'},headers=HEAD).status_code==403
    assert client.post('/api/follow-up/p_8841/contacted',json={'contacted_at':'2026-10-06T12:00:00Z'},headers={'Authorization':'Bearer clinician-fac0101'}).status_code==204

def test_unknown_status_has_validation_error_shape():
    r=client.get('/api/follow-up',params={'facility_id':'FAC-0101','status':'other'},headers=HEAD)
    assert r.status_code==400
    assert r.json()['error']['code']=='VALIDATION_FAILED'
    assert r.json()['error']['correlation_id']==r.headers['X-Correlation-ID']

def test_contact_logs_do_not_include_patient_id(caplog):
    import logging
    with caplog.at_level(logging.INFO,logger='carelink'):
        r=client.post('/api/follow-up/p_8841/contacted',json={'contacted_at':'2026-10-06T12:00:00Z'},headers={'Authorization':'Bearer clinician-fac0101'})
    assert r.status_code==204
    assert '/api/follow-up/{patient_id}/contacted' in caplog.text
    carelink_logs='\n'.join(record.getMessage() for record in caplog.records if record.name=='carelink')
    assert 'p_8841' not in carelink_logs

def test_database_rejects_future_visit_date():
    future=(datetime.now(ZoneInfo('Africa/Lusaka')).date()+timedelta(days=1)).isoformat()
    with pytest.raises(psycopg.errors.CheckViolation,match='visit_date must not be in the future'):
        with main.db() as c:
            c.execute('INSERT INTO visit(patient_id,visit_date,next_appointment_date,visit_type,created_at) VALUES(?,?,?,?,?)',('p_8841',date.fromisoformat(future),None,'routine',datetime.now(timezone.utc)))
