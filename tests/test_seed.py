from datetime import date, datetime, timezone

from app import main
import seed


def test_seed_includes_appendix_records_and_requested_volumes():
    seed.seed(patients=20, visits=30)
    with main.db() as connection:
        assert connection.execute('SELECT COUNT(*) AS n FROM patient').fetchone()['n'] == 20
        assert connection.execute('SELECT COUNT(*) AS n FROM visit').fetchone()['n'] == 30
        assert connection.execute("SELECT first_name,last_name FROM patient WHERE id='p_8841'").fetchone() == {'first_name':'Thandiwe','last_name':'Banda'}
        visit = connection.execute("SELECT visit_date,next_appointment_date FROM visit WHERE patient_id='p_8841' ORDER BY visit_date DESC LIMIT 1").fetchone()
        assert visit == {'visit_date':date(2026,8,5),'next_appointment_date':date(2026,9,5)}
        contact = connection.execute("SELECT contacted_at,recorded_by FROM contact_attempt WHERE patient_id='p_8842'").fetchone()
        assert contact['contacted_at'] == datetime(2026,9,29,9,14,tzinfo=timezone.utc)
        assert contact['recorded_by'] == 'chw.fac0101'
