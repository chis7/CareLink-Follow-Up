import json, logging, os, uuid
from contextlib import contextmanager
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo
from typing import Literal
from fastapi import FastAPI, Header, HTTPException, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

DATABASE_URL = os.getenv("CARELINK_DATABASE_URL")
if not DATABASE_URL or not DATABASE_URL.startswith(("postgresql://", "postgres://")):
    raise RuntimeError("CARELINK_DATABASE_URL must be set to a PostgreSQL connection URL")
logging.basicConfig(level=logging.INFO, format="%(message)s")
log = logging.getLogger("carelink")
app = FastAPI(title="CareLink Follow-Up", version="1.0")
allowed_origins = [origin for origin in os.getenv("CARELINK_ALLOWED_ORIGINS", "http://localhost:5174").split(",") if origin]
app.add_middleware(CORSMiddleware, allow_origins=allowed_origins, allow_methods=["GET", "POST"], allow_headers=["Authorization", "Content-Type"])
TOKENS = {"clinician-fac0101": ("CLINICIAN", "FAC-0101", "chw.fac0101"), "clinician-fac0207": ("CLINICIAN", "FAC-0207", "clinician.fac0207"), "district-demo": ("DISTRICT_OFFICER", None, "district.demo")}

@contextmanager
def db():
    """Open a PostgreSQL connection and commit or roll back the request unit."""
    import psycopg
    from psycopg.rows import dict_row
    c = PostgresConnection(psycopg.connect(DATABASE_URL, row_factory=dict_row))
    try:
        yield c
        c.commit()
    except Exception:
        c.rollback()
        raise
    finally:
        c.close()

class PostgresConnection:
    """Small DB-API adapter so the existing parameterized queries work on psycopg."""
    def __init__(self, connection):
        self.connection = connection

    def execute(self, query, params=()):
        # The SQL in this demo uses '?' placeholders; psycopg uses '%s'.
        return self.connection.execute(query.replace("?", "%s"), params)

    def executemany(self, query, params):
        """Execute a batch with the same portable placeholder convention."""
        with self.connection.cursor() as cursor:
            cursor.executemany(query.replace("?", "%s"), params)

    def commit(self):
        self.connection.commit()

    def rollback(self):
        self.connection.rollback()

    def close(self):
        self.connection.close()

def migrate():
    """Create PostgreSQL tables, integrity rules, indexes, and demo facilities."""
    statements = [
        "CREATE TABLE IF NOT EXISTS facility(id TEXT PRIMARY KEY,name TEXT NOT NULL,district TEXT NOT NULL)",
        "CREATE TABLE IF NOT EXISTS patient(id TEXT PRIMARY KEY,facility_id TEXT NOT NULL REFERENCES facility(id),patient_number TEXT NOT NULL,first_name TEXT NOT NULL,last_name TEXT NOT NULL,date_of_birth DATE NOT NULL,sex TEXT NOT NULL CHECK(sex IN ('female','male','other')),phone_number TEXT,created_at TIMESTAMPTZ NOT NULL,UNIQUE(facility_id,patient_number))",
        "CREATE TABLE IF NOT EXISTS visit(id BIGSERIAL PRIMARY KEY,patient_id TEXT NOT NULL REFERENCES patient(id),visit_date DATE NOT NULL,next_appointment_date DATE,visit_type TEXT NOT NULL CHECK(visit_type IN ('routine','follow_up','unscheduled')),created_at TIMESTAMPTZ NOT NULL,CHECK(next_appointment_date IS NULL OR next_appointment_date>=visit_date))",
        "CREATE OR REPLACE FUNCTION carelink_check_visit_date() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN IF NEW.visit_date > (CURRENT_TIMESTAMP AT TIME ZONE 'Africa/Lusaka')::date THEN RAISE EXCEPTION USING ERRCODE='23514', MESSAGE='visit_date must not be in the future (CAT)'; END IF; RETURN NEW; END $$",
        "DROP TRIGGER IF EXISTS trg_visit_date_cat ON visit",
        "CREATE TRIGGER trg_visit_date_cat BEFORE INSERT OR UPDATE ON visit FOR EACH ROW EXECUTE FUNCTION carelink_check_visit_date()",
        "CREATE INDEX IF NOT EXISTS ix_visit_patient_date ON visit(patient_id,visit_date DESC,id DESC)",
        "CREATE TABLE IF NOT EXISTS contact_attempt(id BIGSERIAL PRIMARY KEY,patient_id TEXT NOT NULL REFERENCES patient(id),contacted_at TIMESTAMPTZ NOT NULL,note TEXT,recorded_by TEXT NOT NULL,created_at TIMESTAMPTZ NOT NULL)",
        "CREATE INDEX IF NOT EXISTS ix_contact_patient_time ON contact_attempt(patient_id,contacted_at DESC,id DESC)",
        "INSERT INTO facility(id,name,district) VALUES('FAC-0101','Mwansa Urban Clinic','Mwansa'),('FAC-0207','Kalemba Rural Health Centre','Kalemba'),('FAC-0312','Chembe District Hospital','Chembe') ON CONFLICT(id) DO NOTHING",
    ]
    with db() as c:
        for statement in statements:
            c.execute(statement)

@app.on_event("startup")
def startup():
    """Prepare the local database before the API accepts requests."""
    migrate()

@app.middleware("http")
async def correlation(request: Request, call_next):
    """Attach a request ID and log a privacy-safe route-level summary."""
    cid=request.headers.get("X-Correlation-ID") or str(uuid.uuid4())
    request.state.correlation_id=cid
    response=await call_next(request)
    route=getattr(request.scope.get("route"),"path","unmatched")
    response.headers["X-Correlation-ID"]=cid
    log.info(json.dumps({"event":"request_complete","correlation_id":cid,"method":request.method,"route":route,"status":response.status_code}))
    return response

@app.exception_handler(HTTPException)
async def http_error(request, exc):
    """Convert expected HTTP errors to the assessment's standard JSON shape."""
    cid=getattr(request.state,"correlation_id","unavailable")
    if isinstance(exc.detail,(tuple,list)) and len(exc.detail)==2:
        code,message=exc.detail
    else:
        code={401:"UNAUTHENTICATED",403:"FORBIDDEN",404:"NOT_FOUND",429:"RATE_LIMITED"}.get(exc.status_code,"REQUEST_FAILED")
        message=str(exc.detail)
    return JSONResponse(status_code=exc.status_code,headers={"X-Correlation-ID":cid},content={"error":{"code":code,"message":message,"correlation_id":cid}})

@app.exception_handler(RequestValidationError)
async def validation_error(request, exc):
    """Return validation failures as 400 responses with a correlation ID."""
    cid=getattr(request.state,"correlation_id","unavailable")
    return JSONResponse(status_code=400,headers={"X-Correlation-ID":cid},content={"error":{"code":"VALIDATION_FAILED","message":"Request parameters or body are invalid","correlation_id":cid}})

@app.exception_handler(Exception)
async def unexpected_error(request, exc):
    """Log only safe failure metadata and hide internal details from callers."""
    cid=getattr(request.state,"correlation_id","unavailable")
    route=getattr(request.scope.get("route"),"path","unmatched")
    log.error(json.dumps({"event":"request_failed","correlation_id":cid,"method":request.method,"route":route,"error_type":type(exc).__name__}))
    return JSONResponse(status_code=500,headers={"X-Correlation-ID":cid},content={"error":{"code":"INTERNAL_ERROR","message":"An unexpected error occurred","correlation_id":cid}})

def auth(authorization: str|None, write=False):
    """Resolve a demo bearer token and reject unauthorized write operations."""
    if not authorization or not authorization.startswith("Bearer ") or authorization[7:] not in TOKENS: raise HTTPException(401,("UNAUTHENTICATED","Valid bearer token required"))
    role,facility,user=TOKENS[authorization[7:]]
    if write and role!="CLINICIAN": raise HTTPException(403,("FORBIDDEN","Only clinicians may record contacts"))
    return role,facility,user

@app.get('/api/auth/me')
def current_user(authorization:str|None=Header(default=None)):
    """Return the signed-in demo identity for the UI account banner."""
    role,facility,user=auth(authorization)
    facility_name=None
    if facility:
        with db() as c:
            row=c.execute('SELECT name FROM facility WHERE id=?',(facility,)).fetchone()
            facility_name=row['name'] if row else None
    return {"username":user,"role":role,"facility_id":facility,"facility_name":facility_name}

@app.get('/api/health')
def health():
    """Report readiness only when the configured relational database responds."""
    with db() as c:
        c.execute('SELECT 1')
    return {"status":"ok"}

class Contact(BaseModel):
    """Validated body for recording a patient contact attempt."""
    contacted_at: datetime
    note: str|None=Field(default=None,max_length=1000)

@app.get('/api/follow-up')
def follow_up(facility_id: str=Query(...,min_length=1), status: list[Literal['due_soon','missed','overdue']]|None=Query(default=None), overdue_days:int=Query(default=7,ge=1,le=3650), reference_date:date|None=None, sort:Literal['days_overdue_desc','days_overdue_asc']='days_overdue_desc', page:int=Query(1,ge=1), page_size:int=Query(50,ge=1,le=200), authorization:str|None=Header(default=None)):
    """Return a facility-scoped, database-filtered and paginated follow-up list."""
    role,own_facility,_=auth(authorization)
    if role=='CLINICIAN' and facility_id!=own_facility: raise HTTPException(403,("FORBIDDEN","Facility is outside your access scope"))
    ref=reference_date or datetime.now(ZoneInfo('Africa/Lusaka')).date(); statuses=status or ['due_soon','missed','overdue']
    if len(statuses)!=len(set(statuses)): raise HTTPException(400,("VALIDATION_FAILED","status values must not repeat"))
    offset=(page-1)*page_size
    # ranked picks one latest eligible visit per patient; id breaks same-day ties.
    # latest drops patients whose latest visit did not set an appointment.
    # calc computes whole CAT calendar days and looks up the latest contact time.
    # listed assigns statuses; filtering, sorting, and paging all remain in SQL.
    date_cast = "?::date"
    days_difference = "(?::date - l.next_appointment_date)"
    sql=(f"""WITH ranked AS (SELECT v.*,ROW_NUMBER() OVER(PARTITION BY patient_id ORDER BY visit_date DESC,id DESC) rn FROM visit v WHERE visit_date<={date_cast}), latest AS (SELECT * FROM ranked WHERE rn=1 AND next_appointment_date IS NOT NULL), calc AS (SELECT p.id,p.patient_number,p.first_name,p.last_name,p.facility_id,f.name facility_name,p.phone_number,l.next_appointment_date appointment_date,{days_difference} days_overdue,(SELECT contacted_at FROM contact_attempt ca WHERE ca.patient_id=p.id ORDER BY contacted_at DESC,id DESC LIMIT 1) last_contact_attempt FROM patient p JOIN latest l ON l.patient_id=p.id JOIN facility f ON f.id=p.facility_id WHERE p.facility_id=?), listed AS (SELECT *,CASE WHEN days_overdue BETWEEN -7 AND 0 THEN 'due_soon' WHEN days_overdue BETWEEN 1 AND ? THEN 'missed' WHEN days_overdue>? THEN 'overdue' END follow_up_status FROM calc) SELECT * FROM listed WHERE follow_up_status IN (""" + ','.join('?' for _ in statuses) + ") ORDER BY days_overdue " + ('DESC' if sort.endswith('desc') else 'ASC') + ",id LIMIT ? OFFSET ?")
    args=[ref.isoformat(),ref.isoformat(),facility_id,overdue_days,overdue_days,*statuses,page_size,offset]
    with db() as c:
        total=c.execute("SELECT COUNT(*) AS total_count FROM ("+sql.replace(" ORDER BY days_overdue "+('DESC' if sort.endswith('desc') else 'ASC')+",id LIMIT ? OFFSET ?","")+")",args[:-2]).fetchone()['total_count']
        rows=c.execute(sql,args).fetchall()
    return {"page":page,"page_size":page_size,"total":total,"items":[dict(r) for r in rows]}

@app.post('/api/follow-up/{patient_id}/contacted',status_code=204)
def contacted(patient_id:str,body:Contact,authorization:str|None=Header(default=None)):
    """Save one contact attempt after checking clinician and facility scope."""
    _,facility,user=auth(authorization,True)
    with db() as c:
        row=c.execute('SELECT facility_id FROM patient WHERE id=?',(patient_id,)).fetchone()
        if not row: raise HTTPException(404,("NOT_FOUND","Patient not found"))
        if row['facility_id']!=facility: raise HTTPException(403,("FORBIDDEN","Patient is outside your facility"))
        c.execute('INSERT INTO contact_attempt(patient_id,contacted_at,note,recorded_by,created_at) VALUES(?,?::timestamptz,?,?,?::timestamptz)',(patient_id,body.contacted_at.astimezone(timezone.utc).isoformat(),body.note,user,datetime.now(timezone.utc).isoformat()))
    return Response(status_code=204)
