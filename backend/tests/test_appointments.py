import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.database import Base, get_db
from backend.app.models import User, Patient, Doctor
from backend.app.routers.auth import get_current_user
from backend.app.main import app


@pytest.fixture
def test_context():
    # Separate in-memory database for every test
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    Base.metadata.create_all(bind=engine)

    TestingSessionLocal = sessionmaker(
        autocommit=False,
        autoflush=False,
        bind=engine,
    )

    db = TestingSessionLocal()

    # Test users only — no real passwords or tokens
    admin = User(
        name="Test Admin",
        email="test_admin@example.com",
        password_hash="test-only",
        role="Admin",
        is_active=True,
    )

    receptionist = User(
        name="Test Receptionist",
        email="test_reception@example.com",
        password_hash="test-only",
        role="Receptionist",
        is_active=True,
    )

    doctor_user = User(
        name="Test Doctor",
        email="test_doctor@example.com",
        password_hash="test-only",
        role="Doctor",
        is_active=True,
    )

    db.add_all([admin, receptionist, doctor_user])
    db.flush()

    patient = Patient(
        full_name="Test Patient",
        age=30,
        gender="Male",
        phone="9000000001",
    )

    doctor = Doctor(
        user_id=doctor_user.id,
        full_name="Test Doctor",
        specialization="General Medicine",
        qualification="MBBS",
        experience=5,
        phone="9000000002",
        email="doctor_profile@example.com",
    )

    db.add_all([patient, doctor])
    db.commit()

    def override_get_db():
        yield db

    # Mutable user selection for permission tests
    current_user = {"user": admin}

    def override_get_current_user():
        return current_user["user"]

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = (
        override_get_current_user
    )

    try:
        with TestClient(app) as client:
            yield {
                "client": client,
                "db": db,
                "admin": admin,
                "receptionist": receptionist,
                "doctor_user": doctor_user,
                "patient": patient,
                "doctor": doctor,
                "current_user": current_user,
            }
    finally:
        app.dependency_overrides.clear()
        db.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()

def test_database_setup(test_context):
    assert test_context["patient"].id is not None
    assert test_context["doctor"].id is not None
    assert test_context["admin"].role == "Admin"

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo


def test_create_appointment(test_context):
    client = test_context["client"]
    patient = test_context["patient"]
    doctor = test_context["doctor"]

    appointment_time = (
        datetime.now(ZoneInfo("Asia/Kolkata"))
        + timedelta(days=2)
    ).replace(second=0, microsecond=0)

    response = client.post(
        "/appointments/",
        json={
            "patient_id": patient.id,
            "doctor_id": doctor.id,
            "appointment_date": appointment_time.isoformat(),
            "reason": "Routine checkup",
        },
    )

    assert response.status_code == 200, response.text

    data = response.json()

    assert data["patient_id"] == patient.id
    assert data["doctor_id"] == doctor.id
    assert data["status"] == "Scheduled"

def test_appointment_conflict(test_context):
    client = test_context["client"]
    patient = test_context["patient"]
    doctor = test_context["doctor"]

    appointment_time = (
        datetime.now(ZoneInfo("Asia/Kolkata"))
        + timedelta(days=3)
    ).replace(second=0, microsecond=0)

    appointment_data = {
        "patient_id": patient.id,
        "doctor_id": doctor.id,
        "appointment_date": appointment_time.isoformat(),
        "reason": "First appointment",
    }

    # Create the first appointment
    first_response = client.post(
        "/appointments/",
        json=appointment_data,
    )

    assert first_response.status_code == 200, first_response.text

    # Try booking the same doctor 15 minutes later
    appointment_data["appointment_date"] = (
        appointment_time + timedelta(minutes=15)
    ).isoformat()

    second_response = client.post(
        "/appointments/",
        json=appointment_data,
    )

    # Overlapping appointment must be rejected
    assert second_response.status_code == 409, second_response.text

def test_exact_30_minute_boundary(test_context):
    client = test_context["client"]
    patient = test_context["patient"]
    doctor = test_context["doctor"]

    appointment_time = (
        datetime.now(ZoneInfo("Asia/Kolkata"))
        + timedelta(days=4)
    ).replace(second=0, microsecond=0)

    appointment_data = {
        "patient_id": patient.id,
        "doctor_id": doctor.id,
        "appointment_date": appointment_time.isoformat(),
        "reason": "First appointment",
    }

    first_response = client.post(
        "/appointments/",
        json=appointment_data,
    )

    assert first_response.status_code == 200, first_response.text

    # Exactly 30 minutes later should be allowed
    appointment_data["appointment_date"] = (
        appointment_time + timedelta(minutes=30)
    ).isoformat()

    second_response = client.post(
        "/appointments/",
        json=appointment_data,
    )

    assert second_response.status_code == 200, second_response.text

def test_past_appointment_rejected(test_context):
    client = test_context["client"]
    patient = test_context["patient"]
    doctor = test_context["doctor"]

    past_time = (
        datetime.now(ZoneInfo("Asia/Kolkata"))
        - timedelta(days=1)
    )

    response = client.post(
        "/appointments/",
        json={
            "patient_id": patient.id,
            "doctor_id": doctor.id,
            "appointment_date": past_time.isoformat(),
            "reason": "Past appointment test",
        },
    )

    assert response.status_code == 400, response.text

def test_doctor_cannot_cancel_appointment(test_context):
    client = test_context["client"]
    patient = test_context["patient"]
    doctor = test_context["doctor"]

    appointment_time = (
        datetime.now(ZoneInfo("Asia/Kolkata"))
        + timedelta(days=5)
    ).replace(second=0, microsecond=0)

    # Admin creates an appointment
    response = client.post(
        "/appointments/",
        json={
            "patient_id": patient.id,
            "doctor_id": doctor.id,
            "appointment_date": appointment_time.isoformat(),
            "reason": "Permission test",
        },
    )

    assert response.status_code == 200, response.text

    appointment_id = response.json()["id"]

    # Switch to Doctor role
    test_context["current_user"]["user"] = (
        test_context["doctor_user"]
    )

    # Doctor attempts cancellation
    cancel_response = client.put(
        f"/appointments/{appointment_id}",
        json={"status": "Cancelled"},
    )

    assert cancel_response.status_code == 403, cancel_response.text

    # Verify appointment remains Scheduled
    check_response = client.get(
        f"/appointments/{appointment_id}"
    )

    assert check_response.status_code == 200, check_response.text
    assert check_response.json()["status"] == "Scheduled"

def test_doctor_can_complete_own_appointment(test_context):
    client = test_context["client"]
    patient = test_context["patient"]
    doctor = test_context["doctor"]

    appointment_time = (
        datetime.now(ZoneInfo("Asia/Kolkata"))
        + timedelta(days=6)
    ).replace(second=0, microsecond=0)

    # Admin creates the appointment
    response = client.post(
        "/appointments/",
        json={
            "patient_id": patient.id,
            "doctor_id": doctor.id,
            "appointment_date": appointment_time.isoformat(),
            "reason": "Doctor completion test",
        },
    )

    assert response.status_code == 200, response.text

    appointment_id = response.json()["id"]

    # Switch to the doctor assigned to this appointment
    test_context["current_user"]["user"] = (
        test_context["doctor_user"]
    )

    # Doctor marks the appointment Completed
    complete_response = client.put(
        f"/appointments/{appointment_id}",
        json={"status": "Completed"},
    )

    assert complete_response.status_code == 200, complete_response.text
    assert complete_response.json()["status"] == "Completed"

    # Verify the completed status is saved
    check_response = client.get(
        f"/appointments/{appointment_id}"
    )

    assert check_response.status_code == 200, check_response.text
    assert check_response.json()["status"] == "Completed"

def test_doctor_cannot_view_other_doctor_appointment(test_context):
    client = test_context["client"]
    db = test_context["db"]
    patient = test_context["patient"]

    # Create a second doctor without a linked login
    other_doctor = Doctor(
        full_name="Other Test Doctor",
        specialization="Cardiology",
        qualification="MBBS",
        experience=8,
        phone="9000000003",
        email="other_doctor@example.com",
    )

    db.add(other_doctor)
    db.commit()
    db.refresh(other_doctor)

    appointment_time = (
        datetime.now(ZoneInfo("Asia/Kolkata"))
        + timedelta(days=7)
    ).replace(second=0, microsecond=0)

    # Admin creates appointment for the second doctor
    response = client.post(
        "/appointments/",
        json={
            "patient_id": patient.id,
            "doctor_id": other_doctor.id,
            "appointment_date": appointment_time.isoformat(),
            "reason": "Doctor access restriction test",
        },
    )

    assert response.status_code == 200, response.text

    appointment_id = response.json()["id"]

    # Switch to the first Doctor
    test_context["current_user"]["user"] = (
        test_context["doctor_user"]
    )

    # First Doctor tries viewing the second Doctor's appointment
    view_response = client.get(
        f"/appointments/{appointment_id}"
    )

    assert view_response.status_code == 404, view_response.text

def test_doctor_cannot_update_other_doctor_appointment(test_context):
    client = test_context["client"]
    db = test_context["db"]
    patient = test_context["patient"]

    # Create another doctor
    other_doctor = Doctor(
        full_name="Second Test Doctor",
        specialization="Neurology",
        qualification="MBBS",
        experience=6,
        phone="9000000004",
        email="second_doctor@example.com",
    )

    db.add(other_doctor)
    db.commit()
    db.refresh(other_doctor)

    appointment_time = (
        datetime.now(ZoneInfo("Asia/Kolkata"))
        + timedelta(days=8)
    ).replace(second=0, microsecond=0)

    # Admin creates an appointment for the second doctor
    response = client.post(
        "/appointments/",
        json={
            "patient_id": patient.id,
            "doctor_id": other_doctor.id,
            "appointment_date": appointment_time.isoformat(),
            "reason": "Doctor update restriction test",
        },
    )

    assert response.status_code == 200, response.text

    appointment_id = response.json()["id"]

    # Switch to first Doctor
    test_context["current_user"]["user"] = (
        test_context["doctor_user"]
    )

    # Attempt to complete another doctor's appointment
    update_response = client.put(
        f"/appointments/{appointment_id}",
        json={"status": "Completed"},
    )

    assert update_response.status_code in (403, 404), update_response.text

    # Admin confirms appointment was not modified
    test_context["current_user"]["user"] = test_context["admin"]

    check_response = client.get(
        f"/appointments/{appointment_id}"
    )

    assert check_response.status_code == 200, check_response.text
    assert check_response.json()["status"] == "Scheduled"

def test_receptionist_can_cancel_appointment(test_context):
    client = test_context["client"]
    patient = test_context["patient"]
    doctor = test_context["doctor"]

    appointment_time = (
        datetime.now(ZoneInfo("Asia/Kolkata"))
        + timedelta(days=9)
    ).replace(second=0, microsecond=0)

    # Admin creates the appointment
    response = client.post(
        "/appointments/",
        json={
            "patient_id": patient.id,
            "doctor_id": doctor.id,
            "appointment_date": appointment_time.isoformat(),
            "reason": "Receptionist cancellation test",
        },
    )

    assert response.status_code == 200, response.text

    appointment_id = response.json()["id"]

    # Switch to Receptionist
    test_context["current_user"]["user"] = (
        test_context["receptionist"]
    )

    # Receptionist cancels the appointment
    cancel_response = client.put(
        f"/appointments/{appointment_id}",
        json={"status": "Cancelled"},
    )

    assert cancel_response.status_code == 200, cancel_response.text
    assert cancel_response.json()["status"] == "Cancelled"

    # Verify cancellation was saved
    check_response = client.get(
        f"/appointments/{appointment_id}"
    )

    assert check_response.status_code == 200, check_response.text
    assert check_response.json()["status"] == "Cancelled"

def test_completed_appointment_cannot_be_edited(test_context):
    client = test_context["client"]
    patient = test_context["patient"]
    doctor = test_context["doctor"]

    appointment_time = (
        datetime.now(ZoneInfo("Asia/Kolkata"))
        + timedelta(days=10)
    ).replace(second=0, microsecond=0)

    # Admin creates appointment
    response = client.post(
        "/appointments/",
        json={
            "patient_id": patient.id,
            "doctor_id": doctor.id,
            "appointment_date": appointment_time.isoformat(),
            "reason": "Completed appointment lock test",
        },
    )

    assert response.status_code == 200, response.text

    appointment_id = response.json()["id"]

    # Admin marks appointment Completed
    complete_response = client.put(
        f"/appointments/{appointment_id}",
        json={"status": "Completed"},
    )

    assert complete_response.status_code == 200, complete_response.text

    # Attempt to edit completed appointment
    edit_response = client.put(
        f"/appointments/{appointment_id}",
        json={"reason": "Modified after completion"},
    )

    assert edit_response.status_code == 400, edit_response.text

    # Verify original reason remains unchanged
    check_response = client.get(
        f"/appointments/{appointment_id}"
    )

    assert check_response.status_code == 200, check_response.text
    assert (
        check_response.json()["reason"]
        == "Completed appointment lock test"
    )

def test_completed_appointment_cannot_be_deleted(test_context):
    client = test_context["client"]
    patient = test_context["patient"]
    doctor = test_context["doctor"]

    appointment_time = (
        datetime.now(ZoneInfo("Asia/Kolkata"))
        + timedelta(days=11)
    ).replace(second=0, microsecond=0)

    # Admin creates an appointment
    response = client.post(
        "/appointments/",
        json={
            "patient_id": patient.id,
            "doctor_id": doctor.id,
            "appointment_date": appointment_time.isoformat(),
            "reason": "Completed appointment deletion test",
        },
    )

    assert response.status_code == 200, response.text

    appointment_id = response.json()["id"]

    # Admin marks appointment Completed
    complete_response = client.put(
        f"/appointments/{appointment_id}",
        json={"status": "Completed"},
    )

    assert complete_response.status_code == 200, complete_response.text

    # Admin attempts to delete completed appointment
    delete_response = client.delete(
        f"/appointments/{appointment_id}"
    )

    assert delete_response.status_code == 400, delete_response.text

    # Confirm appointment still exists
    check_response = client.get(
        f"/appointments/{appointment_id}"
    )

    assert check_response.status_code == 200, check_response.text
    assert check_response.json()["status"] == "Completed"

def test_cancelled_appointment_cannot_be_edited(test_context):
    client = test_context["client"]
    patient = test_context["patient"]
    doctor = test_context["doctor"]

    appointment_time = (
        datetime.now(ZoneInfo("Asia/Kolkata"))
        + timedelta(days=12)
    ).replace(second=0, microsecond=0)

    # Admin creates appointment
    response = client.post(
        "/appointments/",
        json={
            "patient_id": patient.id,
            "doctor_id": doctor.id,
            "appointment_date": appointment_time.isoformat(),
            "reason": "Cancelled appointment lock test",
        },
    )

    assert response.status_code == 200, response.text

    appointment_id = response.json()["id"]

    # Admin cancels appointment
    cancel_response = client.put(
        f"/appointments/{appointment_id}",
        json={"status": "Cancelled"},
    )

    assert cancel_response.status_code == 200, cancel_response.text

    # Attempt to edit cancelled appointment
    edit_response = client.put(
        f"/appointments/{appointment_id}",
        json={"reason": "Modified after cancellation"},
    )

    assert edit_response.status_code == 400, edit_response.text

    # Verify original reason remains unchanged
    check_response = client.get(
        f"/appointments/{appointment_id}"
    )

    assert check_response.status_code == 200, check_response.text
    assert (
        check_response.json()["reason"]
        == "Cancelled appointment lock test"
    )

def test_cancelled_appointment_cannot_be_deleted(test_context):
    client = test_context["client"]
    patient = test_context["patient"]
    doctor = test_context["doctor"]

    appointment_time = (
        datetime.now(ZoneInfo("Asia/Kolkata"))
        + timedelta(days=13)
    ).replace(second=0, microsecond=0)

    # Admin creates an appointment
    response = client.post(
        "/appointments/",
        json={
            "patient_id": patient.id,
            "doctor_id": doctor.id,
            "appointment_date": appointment_time.isoformat(),
            "reason": "Cancelled appointment deletion test",
        },
    )

    assert response.status_code == 200, response.text

    appointment_id = response.json()["id"]

    # Admin cancels the appointment
    cancel_response = client.put(
        f"/appointments/{appointment_id}",
        json={"status": "Cancelled"},
    )

    assert cancel_response.status_code == 200, cancel_response.text

    # Admin attempts to delete cancelled appointment
    delete_response = client.delete(
        f"/appointments/{appointment_id}"
    )

    assert delete_response.status_code == 400, delete_response.text

    # Confirm appointment still exists
    check_response = client.get(
        f"/appointments/{appointment_id}"
    )

    assert check_response.status_code == 200, check_response.text
    assert check_response.json()["status"] == "Cancelled"

def test_filter_appointments_by_doctor(test_context):
    client = test_context["client"]
    db = test_context["db"]
    patient = test_context["patient"]
    doctor = test_context["doctor"]

    # Create another doctor
    other_doctor = Doctor(
        full_name="Filter Test Doctor",
        specialization="Cardiology",
        qualification="MBBS",
        experience=7,
        phone="9000000005",
        email="filter_doctor@example.com",
    )

    db.add(other_doctor)
    db.commit()
    db.refresh(other_doctor)

    appointment_time = (
        datetime.now(ZoneInfo("Asia/Kolkata"))
        + timedelta(days=14)
    ).replace(second=0, microsecond=0)

    # Create appointment for first doctor
    first_response = client.post(
        "/appointments/",
        json={
            "patient_id": patient.id,
            "doctor_id": doctor.id,
            "appointment_date": appointment_time.isoformat(),
            "reason": "First doctor filter test",
        },
    )

    assert first_response.status_code == 200, first_response.text

    # Create appointment for second doctor
    second_response = client.post(
        "/appointments/",
        json={
            "patient_id": patient.id,
            "doctor_id": other_doctor.id,
            "appointment_date": appointment_time.isoformat(),
            "reason": "Second doctor filter test",
        },
    )

    assert second_response.status_code == 200, second_response.text

    # Filter appointments for first doctor
    response = client.get(
        "/appointments/",
        params={"doctor_id": doctor.id},
    )

    assert response.status_code == 200, response.text

    appointments = response.json()

    assert len(appointments) == 1
    assert appointments[0]["doctor_id"] == doctor.id

def test_filter_appointments_by_patient(test_context):
    client = test_context["client"]
    db = test_context["db"]
    patient = test_context["patient"]
    doctor = test_context["doctor"]

    # Create a second patient
    other_patient = Patient(
        full_name="Second Test Patient",
        age=25,
        gender="Female",
        phone="9000000006",
    )

    db.add(other_patient)
    db.commit()
    db.refresh(other_patient)

    appointment_time = (
        datetime.now(ZoneInfo("Asia/Kolkata"))
        + timedelta(days=15)
    ).replace(second=0, microsecond=0)

    # Create appointment for first patient
    first_response = client.post(
        "/appointments/",
        json={
            "patient_id": patient.id,
            "doctor_id": doctor.id,
            "appointment_date": appointment_time.isoformat(),
            "reason": "First patient filter test",
        },
    )

    assert first_response.status_code == 200, first_response.text

    # Create appointment for second patient 30 minutes later
    second_response = client.post(
        "/appointments/",
        json={
            "patient_id": other_patient.id,
            "doctor_id": doctor.id,
            "appointment_date": (
                appointment_time + timedelta(minutes=30)
            ).isoformat(),
            "reason": "Second patient filter test",
        },
    )

    assert second_response.status_code == 200, second_response.text

    # Filter appointments for first patient
    response = client.get(
        "/appointments/",
        params={"patient_id": patient.id},
    )

    assert response.status_code == 200, response.text

    appointments = response.json()

    assert len(appointments) == 1
    assert appointments[0]["patient_id"] == patient.id

def test_filter_appointments_by_status(test_context):
    client = test_context["client"]
    patient = test_context["patient"]
    doctor = test_context["doctor"]

    appointment_time = (
        datetime.now(ZoneInfo("Asia/Kolkata"))
        + timedelta(days=16)
    ).replace(second=0, microsecond=0)

    # Create first appointment
    first_response = client.post(
        "/appointments/",
        json={
            "patient_id": patient.id,
            "doctor_id": doctor.id,
            "appointment_date": appointment_time.isoformat(),
            "reason": "Scheduled appointment",
        },
    )

    assert first_response.status_code == 200, first_response.text

    # Create second appointment 30 minutes later
    second_response = client.post(
        "/appointments/",
        json={
            "patient_id": patient.id,
            "doctor_id": doctor.id,
            "appointment_date": (
                appointment_time + timedelta(minutes=30)
            ).isoformat(),
            "reason": "Completed appointment",
        },
    )

    assert second_response.status_code == 200, second_response.text

    second_id = second_response.json()["id"]

    # Mark second appointment Completed
    complete_response = client.put(
        f"/appointments/{second_id}",
        json={"status": "Completed"},
    )

    assert complete_response.status_code == 200, complete_response.text

    # Filter only Scheduled appointments
    response = client.get(
        "/appointments/",
        params={"status": "Scheduled"},
    )

    assert response.status_code == 200, response.text

    appointments = response.json()

    assert len(appointments) == 1
    assert appointments[0]["status"] == "Scheduled"
    assert appointments[0]["id"] == first_response.json()["id"]

def test_filter_appointments_by_date(test_context):
    client = test_context["client"]
    patient = test_context["patient"]
    doctor = test_context["doctor"]

    india_tz = ZoneInfo("Asia/Kolkata")

    first_date = (
        datetime.now(india_tz) + timedelta(days=17)
    ).replace(hour=10, minute=0, second=0, microsecond=0)

    second_date = first_date + timedelta(days=1)

    # Create appointment on first date
    first_response = client.post(
        "/appointments/",
        json={
            "patient_id": patient.id,
            "doctor_id": doctor.id,
            "appointment_date": first_date.isoformat(),
            "reason": "First date test",
        },
    )

    assert first_response.status_code == 200, first_response.text

    # Create appointment on second date
    second_response = client.post(
        "/appointments/",
        json={
            "patient_id": patient.id,
            "doctor_id": doctor.id,
            "appointment_date": second_date.isoformat(),
            "reason": "Second date test",
        },
    )

    assert second_response.status_code == 200, second_response.text

    # Filter by first date
    response = client.get(
        "/appointments/",
        params={"appointment_date": first_date.date().isoformat()},
    )

    assert response.status_code == 200, response.text

    appointments = response.json()

    assert len(appointments) == 1
    assert appointments[0]["id"] == first_response.json()["id"]

def test_doctor_cannot_change_appointment_patient(test_context):
    client = test_context["client"]
    db = test_context["db"]
    patient = test_context["patient"]
    doctor = test_context["doctor"]

    # Create another patient
    other_patient = Patient(
        full_name="Another Test Patient",
        age=28,
        gender="Female",
        phone="9000000007",
    )

    db.add(other_patient)
    db.commit()
    db.refresh(other_patient)

    appointment_time = (
        datetime.now(ZoneInfo("Asia/Kolkata"))
        + timedelta(days=19)
    ).replace(second=0, microsecond=0)

    # Admin creates appointment
    response = client.post(
        "/appointments/",
        json={
            "patient_id": patient.id,
            "doctor_id": doctor.id,
            "appointment_date": appointment_time.isoformat(),
            "reason": "Patient change restriction test",
        },
    )

    assert response.status_code == 200, response.text

    appointment_id = response.json()["id"]

    # Switch to Doctor
    test_context["current_user"]["user"] = (
        test_context["doctor_user"]
    )

    # Doctor attempts to change patient
    update_response = client.put(
        f"/appointments/{appointment_id}",
        json={"patient_id": other_patient.id},
    )

    assert update_response.status_code == 403, update_response.text

    # Switch back to Admin to verify no change was saved
    test_context["current_user"]["user"] = test_context["admin"]

    check_response = client.get(
        f"/appointments/{appointment_id}"
    )

    assert check_response.status_code == 200, check_response.text
    assert check_response.json()["patient_id"] == patient.id

def test_doctor_cannot_reassign_appointment(test_context):
    client = test_context["client"]
    db = test_context["db"]
    patient = test_context["patient"]
    doctor = test_context["doctor"]

    # Create another doctor
    other_doctor = Doctor(
        full_name="Reassignment Test Doctor",
        specialization="Cardiology",
        qualification="MBBS",
        experience=7,
        phone="9000000008",
        email="reassignment_doctor@example.com",
    )

    db.add(other_doctor)
    db.commit()
    db.refresh(other_doctor)

    appointment_time = (
        datetime.now(ZoneInfo("Asia/Kolkata"))
        + timedelta(days=20)
    ).replace(second=0, microsecond=0)

    # Admin creates appointment for first doctor
    response = client.post(
        "/appointments/",
        json={
            "patient_id": patient.id,
            "doctor_id": doctor.id,
            "appointment_date": appointment_time.isoformat(),
            "reason": "Doctor reassignment restriction test",
        },
    )

    assert response.status_code == 200, response.text

    appointment_id = response.json()["id"]

    # Switch to Doctor
    test_context["current_user"]["user"] = (
        test_context["doctor_user"]
    )

    # Doctor attempts to assign appointment to another doctor
    update_response = client.put(
        f"/appointments/{appointment_id}",
        json={"doctor_id": other_doctor.id},
    )

    assert update_response.status_code == 403, update_response.text

    # Switch back to Admin and verify original doctor remains assigned
    test_context["current_user"]["user"] = test_context["admin"]

    check_response = client.get(
        f"/appointments/{appointment_id}"
    )

    assert check_response.status_code == 200, check_response.text
    assert check_response.json()["doctor_id"] == doctor.id

from datetime import timezone
from backend.app.main import validate_appointment_datetime


def test_appointment_timezone_normalization():
    india_tz = ZoneInfo("Asia/Kolkata")

    # Use a future date to avoid past-date validation
    utc_time = (
        datetime.now(timezone.utc)
        + timedelta(days=21)
    ).replace(second=0, microsecond=0)

    # Convert UTC input to IST
    normalized_time = validate_appointment_datetime(utc_time)

    # Verify timezone conversion
    assert normalized_time.utcoffset() == timedelta(hours=5, minutes=30)

    # Verify both timestamps represent the same instant
    assert normalized_time.astimezone(timezone.utc) == utc_time

    # Verify IST date and time are correct
    assert normalized_time == utc_time.astimezone(india_tz)

def test_doctor_cannot_create_or_delete_appointment(test_context):
    client = test_context["client"]
    patient = test_context["patient"]
    doctor = test_context["doctor"]

    appointment_time = (
        datetime.now(ZoneInfo("Asia/Kolkata"))
        + timedelta(days=22)
    ).replace(second=0, microsecond=0)

    appointment_data = {
        "patient_id": patient.id,
        "doctor_id": doctor.id,
        "appointment_date": appointment_time.isoformat(),
        "reason": "Doctor permission test",
    }

    # Admin creates an appointment
    create_response = client.post(
        "/appointments/",
        json=appointment_data,
    )

    assert create_response.status_code == 200, create_response.text

    appointment_id = create_response.json()["id"]

    # Switch to Doctor
    test_context["current_user"]["user"] = (
        test_context["doctor_user"]
    )

    # Doctor attempts to create an appointment
    doctor_create_response = client.post(
        "/appointments/",
        json={
            **appointment_data,
            "appointment_date": (
                appointment_time + timedelta(hours=1)
            ).isoformat(),
        },
    )

    assert doctor_create_response.status_code == 403

    # Doctor attempts to delete an appointment
    doctor_delete_response = client.delete(
        f"/appointments/{appointment_id}"
    )

    assert doctor_delete_response.status_code == 403

    # Switch back to Admin
    test_context["current_user"]["user"] = test_context["admin"]

    # Verify the original appointment still exists
    check_response = client.get(
        f"/appointments/{appointment_id}"
    )

    assert check_response.status_code == 200
    assert check_response.json()["status"] == "Scheduled"

def test_doctor_list_shows_only_own_appointments(test_context):
    client = test_context["client"]
    db = test_context["db"]
    patient = test_context["patient"]
    doctor = test_context["doctor"]

    # Create another doctor
    other_doctor = Doctor(
        full_name="Other List Test Doctor",
        specialization="Cardiology",
        qualification="MBBS",
        experience=6,
        phone="9000000009",
        email="other_list_doctor@example.com",
    )

    db.add(other_doctor)
    db.commit()
    db.refresh(other_doctor)

    appointment_time = (
        datetime.now(ZoneInfo("Asia/Kolkata"))
        + timedelta(days=23)
    ).replace(second=0, microsecond=0)

    # Admin creates appointment for first doctor
    first_response = client.post(
        "/appointments/",
        json={
            "patient_id": patient.id,
            "doctor_id": doctor.id,
            "appointment_date": appointment_time.isoformat(),
            "reason": "First doctor appointment",
        },
    )

    assert first_response.status_code == 200, first_response.text

    # Admin creates appointment for second doctor
    second_response = client.post(
        "/appointments/",
        json={
            "patient_id": patient.id,
            "doctor_id": other_doctor.id,
            "appointment_date": appointment_time.isoformat(),
            "reason": "Second doctor appointment",
        },
    )

    assert second_response.status_code == 200, second_response.text

    # Switch to first Doctor
    test_context["current_user"]["user"] = (
        test_context["doctor_user"]
    )

    # Doctor requests appointment list
    response = client.get("/appointments/")

    assert response.status_code == 200, response.text

    appointments = response.json()

    # Doctor should only see their own appointment
    assert len(appointments) == 1
    assert appointments[0]["doctor_id"] == doctor.id
    assert appointments[0]["id"] == first_response.json()["id"]

def test_reschedule_appointment_conflict(test_context):
    client = test_context["client"]
    patient = test_context["patient"]
    doctor = test_context["doctor"]

    appointment_time = (
        datetime.now(ZoneInfo("Asia/Kolkata"))
        + timedelta(days=24)
    ).replace(second=0, microsecond=0)

    # Create first appointment
    first_response = client.post(
        "/appointments/",
        json={
            "patient_id": patient.id,
            "doctor_id": doctor.id,
            "appointment_date": appointment_time.isoformat(),
            "reason": "First appointment",
        },
    )

    assert first_response.status_code == 200, first_response.text

    # Create second appointment 60 minutes later
    second_response = client.post(
        "/appointments/",
        json={
            "patient_id": patient.id,
            "doctor_id": doctor.id,
            "appointment_date": (
                appointment_time + timedelta(minutes=60)
            ).isoformat(),
            "reason": "Second appointment",
        },
    )

    assert second_response.status_code == 200, second_response.text

    second_id = second_response.json()["id"]

    # Try moving second appointment into first appointment's slot
    conflict_response = client.put(
        f"/appointments/{second_id}",
        json={
            "appointment_date": (
                appointment_time + timedelta(minutes=15)
            ).isoformat()
        },
    )

    assert conflict_response.status_code == 409, conflict_response.text

    # Verify second appointment's original time remains unchanged
    check_response = client.get(
        f"/appointments/{second_id}"
    )

    assert check_response.status_code == 200, check_response.text

    saved_time = datetime.fromisoformat(
        check_response.json()["appointment_date"]
    )

    assert saved_time.replace(tzinfo=None) == (
        appointment_time + timedelta(minutes=60)
    ).replace(tzinfo=None)