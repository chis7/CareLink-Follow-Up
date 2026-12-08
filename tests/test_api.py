import os,tempfile
from datetime import date,timedelta
from fastapi.testclient import TestClient
from app import main

def setup_function():
    global temp
    temp=tempfile.NamedTemporaryFile(delete=False); temp.close(); main.DB=__import__('pathlib').Path(temp.name); main.migrate()
    with main.db() as c:
        patients=[('p_8841','FAC-0101','0101-000471','Thandiwe','Banda','1991-03-14','female',None),('p_8842','FAC-0101','0101-000472','Mulenga','Phiri','1978-11-02','male',None),('p_8843','FAC-0101','0101-000473','Chanda','Mwale','1986-05-30','female',None),('p_8844','FAC-0101','0101-000474','Bwalya','Mumba','1969-01-19','male',None),('p_8846','FAC-0101','0101-000476','Musonda','Lungu','2001-08-07','female',None),('p_018','FAC-0207','0207-000018','Chipo','Zulu','2015-07-23','female',None)]
        for row in patients:c.execute('INSERT INTO patient(id,facility_id,patient_number,first_name,last_name,date_of_birth,sex,phone_number,created_at) VALUES(?,?,?,?,?,?,?,?,?)',(*row,'2026-01-01'))
        visits=[('p_8841','2026-07-02','2026-08-02','routine'),('p_8841','2026-08-05','2026-09-05','follow_up'),('p_8842','2026-08-20','2026-09-10','routine'),('p_8843','2026-08-28','2026-09-28','routine'),('p_8844','2026-09-01','2026-09-29','follow_up'),('p_8846','2026-09-15','2026-10-06','routine'),('p_018','2026-09-28',None,'unscheduled')]
        for v in visits:c.execute('INSERT INTO visit(patient_id,visit_date,next_appointment_date,visit_type,created_at) VALUES(?,?,?,?,?)',(*v,'2026-01-01'))
client=TestClient(main.app); HEAD={'Authorization':'Bearer district-demo'}
def test_worked_examples():
    r=client.get('/api/follow-up',params={'facility_id':'FAC-0101','reference_date':'2026-10-06'},headers=HEAD); assert r.status_code==200
    assert [(x['patient_number'],x['days_overdue'],x['follow_up_status']) for x in r.json()['items']]==[('0101-000471',31,'overdue'),('0101-000472',26,'overdue'),('0101-000473',8,'overdue'),('0101-000474',7,'missed'),('0101-000476',0,'due_soon')]
def test_status_boundaries_and_pagination():
    with main.db() as c:
        for i,days in enumerate([-8,-7,-1,0,1,7,8]):
            pid=f'b{i}'; c.execute('INSERT INTO patient VALUES(?,?,?,?,?,?,?,?,?)',(pid,'FAC-0101','b'+str(i),'Boundary','Case','2000-01-01','other',None,'now'))
            appt=(date(2026,10,6)-timedelta(days=days)).isoformat(); c.execute('INSERT INTO visit(patient_id,visit_date,next_appointment_date,visit_type,created_at) VALUES(?,?,?,?,?)',(pid,'2026-01-01',appt,'routine','now'))
    rows=client.get('/api/follow-up',params={'facility_id':'FAC-0101','reference_date':'2026-10-06','page_size':50},headers=HEAD).json()['items']
    m={r['patient_number']:r['follow_up_status'] for r in rows}; assert 'b0' not in m and m['b1']=='due_soon' and m['b4']=='missed' and m['b5']=='missed' and m['b6']=='overdue'
    assert client.get('/api/follow-up',params={'facility_id':'FAC-0101','page':2,'page_size':2,'reference_date':'2026-10-06'},headers=HEAD).json()['total']==11
def test_access_and_contact():
    assert client.get('/api/follow-up?facility_id=FAC-0207',headers={'Authorization':'Bearer clinician-fac0101'}).status_code==403
    assert client.post('/api/follow-up/p_8841/contacted',json={'contacted_at':'2026-10-06T12:00:00Z'},headers=HEAD).status_code==403
    assert client.post('/api/follow-up/p_8841/contacted',json={'contacted_at':'2026-10-06T12:00:00Z'},headers={'Authorization':'Bearer clinician-fac0101'}).status_code==204
