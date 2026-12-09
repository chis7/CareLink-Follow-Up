"""Seed the Appendix examples plus synthetic scale data into an empty DB."""
import argparse
import random
import uuid
from datetime import date, datetime, timedelta, timezone

from app.main import db, migrate

STARTER_PATIENTS = [
    ('p_8841','FAC-0101','0101-000471','Thandiwe','Banda','1991-03-14','female','+260970000471'),
    ('p_8842','FAC-0101','0101-000472','Mulenga','Phiri','1978-11-02','male',None),
    ('p_8843','FAC-0101','0101-000473','Chanda','Mwale','1986-05-30','female','+260971000473'),
    ('p_8844','FAC-0101','0101-000474','Bwalya','Mumba','1969-01-19','male','+260972000474'),
    ('p_8846','FAC-0101','0101-000476','Musonda','Lungu','2001-08-07','female','+260973000476'),
    ('p_018','FAC-0207','0207-000018','Chipo','Zulu','2015-07-23','female','+260960000018'),
]
STARTER_VISITS = [
    ('p_8841','2026-07-02','2026-08-02','routine'),
    ('p_8841','2026-08-05','2026-09-05','follow_up'),
    ('p_8842','2026-08-20','2026-09-10','routine'),
    ('p_8843','2026-08-28','2026-09-28','routine'),
    ('p_8844','2026-09-01','2026-09-29','follow_up'),
    ('p_8846','2026-09-15','2026-10-06','routine'),
    ('p_018','2026-09-28',None,'unscheduled'),
]

def seed(patients=100_000, visits=400_000, append=False):
    """Seed an empty database to target totals, or append requested synthetic rows."""
    if patients < 0 or visits < 0:
        raise ValueError('Patient and visit counts cannot be negative.')
    if not append and (patients < len(STARTER_PATIENTS) or visits < len(STARTER_VISITS)):
        raise ValueError('Counts must include at least the 6 starter patients and 7 starter visits.')
    generated_patients = patients if append else patients - len(STARTER_PATIENTS)
    generated_visits = visits if append else visits - len(STARTER_VISITS)
    if generated_visits and not generated_patients and not append:
        raise ValueError('Additional generated visits require at least one generated patient.')

    migrate()
    with db() as conn:
        patient_count = conn.execute('SELECT COUNT(*) AS row_count FROM patient').fetchone()['row_count']
        visit_count = conn.execute('SELECT COUNT(*) AS row_count FROM visit').fetchone()['row_count']
        if (patient_count or visit_count) and not append:
            raise RuntimeError('Seed requires empty patient and visit tables. Use a fresh database.')

        now = datetime.now(timezone.utc)
        stored_now = now
        as_date = date.fromisoformat
        facilities = [
            ('FAC-0101','Mwansa Urban Clinic','Mwansa'),
            ('FAC-0207','Kalemba Rural Health Centre','Kalemba'),
            ('FAC-0312','Chembe District Hospital','Chembe'),
        ]
        names = [('Thandiwe','Banda'),('Mulenga','Phiri'),('Chanda','Mwale'),('Bwalya','Mumba'),('Musonda','Lungu'),('Chipo','Zulu')]
        rng = random.Random(42)
        batch_id = uuid.uuid4().hex[:12] if append else None
        facility_sql = 'INSERT INTO facility(id,name,district) VALUES(?,?,?) ON CONFLICT(id) DO NOTHING'
        conn.executemany(facility_sql, facilities)
        if not append:
            conn.executemany(
                'INSERT INTO patient(id,facility_id,patient_number,first_name,last_name,date_of_birth,sex,phone_number,created_at) VALUES(?,?,?,?,?,?,?,?,?)',
                [(*p[:5],as_date(p[5]),p[6],p[7],stored_now) for p in STARTER_PATIENTS],
            )

        # Stream generated rows through PostgreSQL COPY instead of issuing one
        # INSERT statement per patient. The generator keeps memory use bounded.
        generated_ids = []

        def generated_patient_rows():
            for i in range(generated_patients):
                facility = facilities[i % len(facilities)]
                first, last = names[i % len(names)]
                patient_id = f'p_add_{batch_id}_{i+1:07d}' if append else f'p_seed_{i+1:07d}'
                patient_number = (
                    f'{facility[0][-4:]}-add-{batch_id}-{i+1:07d}'
                    if append else f'{facility[0][-4:]}-{i+1:06d}'
                )
                generated_ids.append(patient_id)
                yield (
                    patient_id,
                    facility[0],
                    patient_number,
                    first,
                    last,
                    as_date('1985-01-01'),
                    'female' if i % 2 == 0 else 'male',
                    None if i % 4 == 0 else '+260970000000',
                    stored_now,
                )

        patient_copy_sql = """
            COPY patient (
                id, facility_id, patient_number, first_name, last_name,
                date_of_birth, sex, phone_number, created_at
            ) FROM STDIN
        """
        with conn.connection.cursor() as cursor:
            with cursor.copy(patient_copy_sql) as copy:
                for row in generated_patient_rows():
                    copy.write_row(row)

        if not append:
            conn.executemany(
                'INSERT INTO visit(patient_id,visit_date,next_appointment_date,visit_type,created_at) VALUES(?,?,?,?,?)',
                [(p,as_date(v),as_date(a) if a else None,t,stored_now) for p,v,a,t in STARTER_VISITS],
            )
        visit_patient_ids = generated_ids
        if generated_visits and not visit_patient_ids:
            visit_patient_ids = [row['id'] for row in conn.execute('SELECT id FROM patient ORDER BY id').fetchall()]
            if not visit_patient_ids:
                raise ValueError('Cannot append visits: there are no patients to attach them to.')
        # COPY visits after patients so every patient_id satisfies the foreign key.
        base = date(2026, 10, 6)

        def generated_visit_rows():
            for i in range(generated_visits):
                patient_id = visit_patient_ids[i % len(visit_patient_ids)]
                visit_date = base - timedelta(days=rng.randint(10, 150))
                appointment = visit_date + timedelta(days=rng.randint(0, 50)) if i % 11 else None
                yield (
                    patient_id,
                    visit_date,
                    appointment,
                    rng.choice(['routine', 'follow_up', 'unscheduled']),
                    stored_now,
                )

        visit_copy_sql = """
            COPY visit (
                patient_id, visit_date, next_appointment_date, visit_type, created_at
            ) FROM STDIN
        """
        with conn.connection.cursor() as cursor:
            with cursor.copy(visit_copy_sql) as copy:
                for row in generated_visit_rows():
                    copy.write_row(row)

        if not append:
            contact_timestamp = '2026-09-29T09:14:00Z'
            contact_sql = 'INSERT INTO contact_attempt(patient_id,contacted_at,note,recorded_by,created_at) VALUES(?,?::timestamptz,?,?,?::timestamptz)'
            conn.execute(contact_sql,('p_8842',contact_timestamp,'Home visit by community health worker; patient not at home','chw.fac0101',stored_now))

    action = 'Added' if append else 'Generated'
    print(f'{action} {patients} patients and {visits} visits in PostgreSQL')

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--patients', type=int, default=100_000)
    parser.add_argument('--visits', type=int, default=400_000)
    parser.add_argument('--append', action='store_true', help='Add these counts to an existing database instead of requiring an empty database.')
    args = parser.parse_args()
    seed(args.patients, args.visits, append=args.append)
