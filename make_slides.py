from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import landscape, A4
from reportlab.lib import colors
from reportlab.pdfbase.pdfmetrics import stringWidth

slides=[
('CareLink Follow-Up','Senior Software Engineer | Technical assessment\nA practical offline-first design and a working vertical slice'),
('Problem and assumptions','1,500 facilities; connectivity ranges from reliable to multi-day outages.\nOlder clinic computers and keyboard-first use shape the client.\nAssume facility-owned records, CAT calendar dates, and explicit conflict resolution.'),
('Architecture and data path','Clinic browser -> facility gateway/cache -> national API -> PostgreSQL.\nQueued events carry stable IDs; national API acknowledges replay safely.\nLab adapter uses validated versioned messages; reporting receives aggregates through an outbox.'),
('Decisions and trade-offs','Modular monolith over microservices: smaller operating burden for a small team.\nFacility cache and queued sync over cloud-only access: supports outages, with local support cost.\nRelational store over documents: constraints and reporting are clearer; migrations need discipline.'),
('Working slice','FastAPI + SQLite migration, SQL latest-visit/status filtering, pagination, role scope, contact endpoint.\nReact/TypeScript screen calls the API and exposes loading, empty, error, retry, and text status.\nDemo tokens and one-page list are deliberate simplifications.'),
('Review and resilience','Block embedded credentials, injectable SQL, and caller-controlled facility scope.\nIdempotency keys plus durable client queue prevent retry duplicates.\nConflicting offline edits require visible comparison and an authorized decision.'),
('Least certain decision','Facility gateway placement and operating model need validation with local IT and clinic support.\nA managed-device pilot should measure queue recovery, key management, and support burden.\nIf sites cannot maintain gateways, reconsider a managed client with carefully bounded local storage.'),
('Next week','Add idempotent event storage and conflict-resolution workflow.\nAdd screen tests and cursor navigation; test with older hardware.\nRun a representative offline/reconnect drill with QA and clinic staff; refine rollout gates.')]
W,H=landscape(A4)
c=canvas.Canvas('E-presentation.pdf',pagesize=(W,H))
for i,(title,body) in enumerate(slides):
 c.setFillColor(colors.HexColor('#102d46')); c.rect(0,0,W,H,fill=1,stroke=0)
 c.setFillColor(colors.HexColor('#6ed0b5')); c.setFont('Helvetica-Bold',12); c.drawString(48,H-48,f'CARELINK FOLLOW-UP  /  {i+1:02d}')
 c.setFillColor(colors.white); c.setFont('Helvetica-Bold',28); c.drawString(48,H-104,title)
 c.setFillColor(colors.HexColor('#e0eaf1')); y=H-154
 for line in body.split('\n'):
  c.setFont('Helvetica',16); c.drawString(50,y,'• '+line); y-=34
 c.setFillColor(colors.HexColor('#9eb2c2')); c.setFont('Helvetica',10); c.drawRightString(W-48,28,f'{i+1} / {len(slides)}')
 c.showPage()
c.save()
