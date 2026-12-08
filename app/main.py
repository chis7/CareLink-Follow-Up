import json, logging, os, sqlite3, uuid
from contextlib import contextmanager
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo
from pathlib import Path
from typing import Literal
from fastapi import FastAPI, Header, HTTPException, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

DB = Path(os.getenv("CARELINK_DB", "carelink.db"))
logging.basicConfig(level=logging.INFO, format="%(message)s")
log = logging.getLogger("carelink")
app = FastAPI(title="CareLink Follow-Up", version="1.0")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173"], allow_methods=["GET", "POST"], allow_headers=["Authorization", "Content-Type"])
TOKENS = {"clinician-fac0101": ("CLINICIAN", "FAC-0101", "chw.fac0101"), "clinician-fac0207": ("CLINICIAN", "FAC-0207", "clinician.fac0207"), "district-demo": ("DISTRICT_OFFICER", None, "district.demo")}

@contextmanager
def db():
    c = sqlite3.connect(DB, timeout=30); c.row_factory = sqlite3.Row
    try: yield c; c.commit()
    finally: c.close()

def migrate():
    with db() as c:
        c.executescript("""PRAGMA foreign_keys=ON;
        CREATE TABLE IF NOT EXISTS facility(id TEXT PRIMARY KEY,name TEXT NOT NULL,district TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS patient(id TEXT PRIMARY KEY,facility_id TEXT NOT NULL REFERENCES facility(id),patient_number TEXT NOT NULL,first_name TEXT NOT NULL,last_name TEXT NOT NULL,date_of_birth TEXT NOT NULL,sex TEXT NOT NULL CHECK(sex IN ('female','male','other')),phone_number TEXT,created_at TEXT NOT NULL,UNIQUE(facility_id,patient_number));
        CREATE TABLE IF NOT EXISTS visit(id INTEGER PRIMARY KEY AUTOINCREMENT,patient_id TEXT NOT NULL REFERENCES patient(id),visit_date TEXT NOT NULL,next_appointment_date TEXT,visit_type TEXT NOT NULL CHECK(visit_type IN ('routine','follow_up','unscheduled')),created_at TEXT NOT NULL,CHECK(next_appointment_date IS NULL OR next_appointment_date>=visit_date));
        CREATE INDEX IF NOT EXISTS ix_visit_patient_date ON visit(patient_id,visit_date DESC,id DESC);
        CREATE TABLE IF NOT EXISTS contact_attempt(id INTEGER PRIMARY KEY AUTOINCREMENT,patient_id TEXT NOT NULL REFERENCES patient(id),contacted_at TEXT NOT NULL,note TEXT,recorded_by TEXT NOT NULL,created_at TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS ix_contact_patient_time ON contact_attempt(patient_id,contacted_at DESC,id DESC);
        INSERT OR IGNORE INTO facility VALUES('FAC-0101','Mwansa Urban Clinic','Mwansa'),('FAC-0207','Kalemba Rural Health Centre','Kalemba'),('FAC-0312','Chembe District Hospital','Chembe');""")

@app.on_event("startup")
def startup(): migrate()

@app.middleware("http")
async def correlation(request: Request, call_next):
    cid=request.headers.get("X-Correlation-ID") or str(uuid.uuid4())
    request.state.correlation_id=cid
    try: response=await call_next(request)
    except Exception:
        log.exception(json.dumps({"event":"request_failed","correlation_id":cid,"path":request.url.path})); raise
    response.headers["X-Correlation-ID"]=cid
    log.info(json.dumps({"event":"request_complete","correlation_id":cid,"method":request.method,"path":request.url.path,"status":response.status_code}))
    return response

@app.exception_handler(HTTPException)
async def http_error(request, exc):
    cid=getattr(request.state,"correlation_id","unavailable")
    return __import__('fastapi').responses.JSONResponse(status_code=exc.status_code,content={"error":{"code":exc.detail[0],"message":exc.detail[1],"correlation_id":cid}})

@app.exception_handler(RequestValidationError)
async def validation_error(request, exc):
    cid=getattr(request.state,"correlation_id","unavailable")
    return __import__('fastapi').responses.JSONResponse(status_code=400,content={"error":{"code":"VALIDATION_FAILED","message":"Request parameters or body are invalid","correlation_id":cid}})

def auth(authorization: str|None, write=False):
    if not authorization or not authorization.startswith("Bearer ") or authorization[7:] not in TOKENS: raise HTTPException(401,("UNAUTHENTICATED","Valid bearer token required"))
    role,facility,user=TOKENS[authorization[7:]]
    if write and role!="CLINICIAN": raise HTTPException(403,("FORBIDDEN","Only clinicians may record contacts"))
    return role,facility,user

class Contact(BaseModel):
    contacted_at: datetime
    note: str|None=Field(default=None,max_length=1000)

@app.get('/api/follow-up')
def follow_up(facility_id: str=Query(...,min_length=1), status: list[Literal['due_soon','missed','overdue']]|None=Query(default=None), overdue_days:int=Query(default=7,ge=1,le=3650), reference_date:date|None=None, sort:Literal['days_overdue_desc','days_overdue_asc']='days_overdue_desc', page:int=Query(1,ge=1), page_size:int=Query(50,ge=1,le=200), authorization:str|None=Header(default=None)):
    role,own_facility,_=auth(authorization)
    if role=='CLINICIAN' and facility_id!=own_facility: raise HTTPException(403,("FORBIDDEN","Facility is outside your access scope"))
    ref=reference_date or datetime.now(ZoneInfo('Africa/Lusaka')).date(); statuses=status or ['due_soon','missed','overdue']
    if len(statuses)!=len(set(statuses)): raise HTTPException(400,("VALIDATION_FAILED","status values must not repeat"))
    age=(ref-date(1970,1,1)).days; offset=(page-1)*page_size
    # Select the latest visit per patient in SQL, then apply all status filters before pagination.
    sql="""WITH ranked AS (SELECT v.*,ROW_NUMBER() OVER(PARTITION BY patient_id ORDER BY visit_date DESC,id DESC) rn FROM visit v WHERE visit_date<=?), latest AS (SELECT * FROM ranked WHERE rn=1 AND next_appointment_date IS NOT NULL), calc AS (SELECT p.id,p.patient_number,p.first_name,p.last_name,p.facility_id,f.name facility_name,p.phone_number,l.next_appointment_date appointment_date,CAST(julianday(?) - julianday(l.next_appointment_date) AS INTEGER) days_overdue,(SELECT contacted_at FROM contact_attempt ca WHERE ca.patient_id=p.id ORDER BY contacted_at DESC,id DESC LIMIT 1) last_contact_attempt FROM patient p JOIN latest l ON l.patient_id=p.id JOIN facility f ON f.id=p.facility_id WHERE p.facility_id=?), listed AS (SELECT *,CASE WHEN days_overdue BETWEEN -7 AND 0 THEN 'due_soon' WHEN days_overdue BETWEEN 1 AND ? THEN 'missed' WHEN days_overdue>? THEN 'overdue' END follow_up_status FROM calc) SELECT * FROM listed WHERE follow_up_status IN ({}) ORDER BY days_overdue {},id LIMIT ? OFFSET ?""".format(','.join('?' for _ in statuses),'DESC' if sort.endswith('desc') else 'ASC')
    args=[ref.isoformat(),ref.isoformat(),facility_id,overdue_days,overdue_days,*statuses,page_size,offset]
    with db() as c:
        total=c.execute("SELECT COUNT(*) FROM ("+sql.replace(" ORDER BY days_overdue "+('DESC' if sort.endswith('desc') else 'ASC')+",id LIMIT ? OFFSET ?","")+")",args[:-2]).fetchone()[0]
        rows=c.execute(sql,args).fetchall()
    return {"page":page,"page_size":page_size,"total":total,"items":[dict(r) for r in rows]}

@app.post('/api/follow-up/{patient_id}/contacted',status_code=204)
def contacted(patient_id:str,body:Contact,authorization:str|None=Header(default=None)):
    _,facility,user=auth(authorization,True)
    with db() as c:
        row=c.execute('SELECT facility_id FROM patient WHERE id=?',(patient_id,)).fetchone()
        if not row: raise HTTPException(404,("NOT_FOUND","Patient not found"))
        if row['facility_id']!=facility: raise HTTPException(403,("FORBIDDEN","Patient is outside your facility"))
        c.execute('INSERT INTO contact_attempt(patient_id,contacted_at,note,recorded_by,created_at) VALUES(?,?,?,?,?)',(patient_id,body.contacted_at.astimezone(timezone.utc).isoformat(),body.note,user,datetime.now(timezone.utc).isoformat()))
    return Response(status_code=204)
