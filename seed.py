"""Generate invented local data. Usage: python seed.py --patients 10000 --visits 40000"""
import argparse, random, sqlite3, uuid
from datetime import date,timedelta,datetime,timezone
from pathlib import Path
from app.main import DB,migrate

def seed(patients=10000,visits=40000):
    migrate(); rng=random.Random(42); conn=sqlite3.connect(DB); conn.execute('PRAGMA foreign_keys=ON')
    facilities=[('FAC-0101','Mwansa Urban Clinic'),('FAC-0207','Kalemba Rural Health Centre'),('FAC-0312','Chembe District Hospital')]
    names=[('Thandiwe','Banda'),('Mulenga','Phiri'),('Chanda','Mwale'),('Bwalya','Mumba'),('Musonda','Lungu'),('Chipo','Zulu')]
    ids=[]
    for i in range(patients):
        f=facilities[i%3]; n,l=names[i%len(names)]; pid=f'p_{i+1:07d}'; ids.append(pid)
        conn.execute('INSERT OR IGNORE INTO patient VALUES(?,?,?,?,?,?,?,?,?)',(pid,f[0],f[0][-4:]+f'-{i+1:07d}',n,l,'1985-01-01','female' if i%2==0 else 'male',None if i%4==0 else '+260970000000',datetime.now(timezone.utc).isoformat()))
    base=date(2026,10,6)
    for i in range(visits):
        pid=ids[i%len(ids)]; when=base-timedelta(days=rng.randint(10,150)); appt=when+timedelta(days=rng.randint(0,50)) if i%11 else None
        conn.execute('INSERT INTO visit(patient_id,visit_date,next_appointment_date,visit_type,created_at) VALUES(?,?,?,?,?)',(pid,when.isoformat(),appt.isoformat() if appt else None,rng.choice(['routine','follow_up','unscheduled']),datetime.now(timezone.utc).isoformat()))
    conn.commit(); conn.close(); print(f'Generated {patients} patients and {visits} visits in {DB}')

if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('--patients',type=int,default=100000); p.add_argument('--visits',type=int,default=400000); a=p.parse_args(); seed(a.patients,a.visits)
