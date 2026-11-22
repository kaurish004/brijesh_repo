
import pytest
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.database import Base, get_db
from backend.app.models import (
    User,
    Patient,
    Doctor,
    Appointment,
    ClinicalRecord,
)
from backend.app.routers.auth import get_current_user
from backend.app.main import app


@pytest.fixture
def test_context():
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

    admin = User(
        name="Test Admin",
        email="summary_admin@example.com",
        password_hash="test-only",
        role="Admin",
        is_active=True,
    )

    doctor_user = User(
        name="Test Doctor",
        email="summary_doctor@example.com",
        password_hash="test-only",
        role="Doctor",
        is_active=True,
    )

    second_doctor_user = User(
        name="Second Doctor",
        email="summary_doctor2@example.com",
        password_hash="test-only",
        role="Doctor",
        is_active=True,
    )

    receptionist = User(
        name="Test Receptionist",
        email="summary_reception@example.com",
        password_hash="test-only",
        role="Receptionist",
        is_active=True,
    )

    db.add_all([
        admin,
        doctor_user,
        second_doctor_user,
        receptionist,
    ])
    db.flush()

    patient = Patient(
        full_name="Summary Test Patient",
        age=35,
        gender="Male",
        phone="9111111111",
    )

    doctor = Doctor(
        user_id=doctor_user.id,
        full_name="Test Doctor",
        specialization="General Medicine",
        qualification="MBBS",
        experience=5,
        phone="9222222222",
        email="summary_doctor_profile@example.com",
    )

    second_doctor = Doctor(
        user_id=second_doctor_user.id,
        full_name="Second Doctor",
        specialization="Cardiology",
        qualification="MBBS",
        experience=6,
        phone="9333333333",
        email="summary_doctor2_profile@example.com",
    )

    db.add_all([patient, doctor, second_doctor])
    db.commit()

    current_user = {"user": admin}

    def override_get_db():
        yield db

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
                "doctor_user": doctor_user,
                "second_doctor_user": second_doctor_user,
                "receptionist": receptionist,
                "patient": patient,
                "doctor": doctor,
                "second_doctor": second_doctor,
                "current_user": current_user,
            }
    finally:
        app.dependency_overrides.clear()
        db.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def create_clinical_record(context, doctor=None):
    db = context["db"]

    if doctor is None:
        doctor = context["doctor"]

    appointment = Appointment(
        patient_id=context["patient"].id,
        doctor_id=doctor.id,
        appointment_date=datetime.now(timezone.utc)
        + timedelta(days=1),
        reason="Clinical summary test",
        status="Completed",
    )

    db.add(appointment)
    db.flush()

    record = ClinicalRecord(
        patient_id=context["patient"].id,
        doctor_id=doctor.id,
        appointment_id=appointment.id,
        symptoms="Fever and headache",
        diagnosis="Viral fever",
        clinical_notes="Patient examined.",
        treatment_plan="Rest and adequate hydration.",
    )

    db.add(record)
    db.commit()
    db.refresh(record)

    return record


def generate_summary(context, record):
    return context["client"].post(
        "/api/v1/clinical-summaries/generate",
        json={"clinical_record_id": record.id},
    )


# --------------------------------------------------
# TEST 1: Doctor can generate own clinical summary
# --------------------------------------------------

def test_doctor_can_generate_summary(test_context):
    context = test_context
    context["current_user"]["user"] = context["doctor_user"]

    record = create_clinical_record(context)

    response = generate_summary(context, record)

    assert response.status_code == 200, response.text

    data = response.json()

    assert data["patient_id"] == context["patient"].id
    assert data["clinical_record_id"] == record.id
    assert data["doctor_id"] == context["doctor"].id
    assert data["subjective"] == "Fever and headache"
    assert data["assessment"] == "Viral fever"
    assert data["plan"] == "Rest and adequate hydration."
    assert data["status"] == "Draft"
    assert data["generation_status"] == "Completed"
    assert data["generated_by_model"] == "source-assembly-v1"


# --------------------------------------------------
# TEST 2: Doctor cannot generate another doctor's summary
# --------------------------------------------------

def test_doctor_cannot_generate_other_doctors_record(test_context):
    context = test_context
    record = create_clinical_record(
        context,
        context["second_doctor"],
    )

    context["current_user"]["user"] = context["doctor_user"]

    response = generate_summary(context, record)

    assert response.status_code == 403


# --------------------------------------------------
# TEST 3: Duplicate summary generation is prevented
# --------------------------------------------------

def test_duplicate_summary_generation_is_rejected(test_context):
    context = test_context
    context["current_user"]["user"] = context["doctor_user"]

    record = create_clinical_record(context)

    first = generate_summary(context, record)
    assert first.status_code == 200, first.text

    second = generate_summary(context, record)

    assert second.status_code == 409


# --------------------------------------------------
# TEST 4: Doctor can edit own draft
# --------------------------------------------------

def test_doctor_can_edit_own_draft(test_context):
    context = test_context
    context["current_user"]["user"] = context["doctor_user"]

    record = create_clinical_record(context)
    generated = generate_summary(context, record)

    summary_id = generated.json()["id"]

    response = context["client"].put(
        f"/api/v1/clinical-summaries/{summary_id}",
        json={
            "assessment": "Doctor-reviewed viral fever",
            "plan": "Rest, hydration and follow-up.",
        },
    )

    assert response.status_code == 200, response.text
    assert response.json()["assessment"] == "Doctor-reviewed viral fever"
    assert response.json()["plan"] == "Rest, hydration and follow-up."


# --------------------------------------------------
# TEST 5: Doctor can add annotation
# --------------------------------------------------

def test_doctor_can_add_annotation(test_context):
    context = test_context
    context["current_user"]["user"] = context["doctor_user"]

    record = create_clinical_record(context)
    generated = generate_summary(context, record)

    summary_id = generated.json()["id"]

    response = context["client"].post(
        f"/api/v1/clinical-summaries/{summary_id}/annotations",
        json={
            "section": "assessment",
            "comment": "Please review the documented diagnosis.",
        },
    )

    assert response.status_code == 200, response.text

    data = response.json()

    assert data["summary_id"] == summary_id
    assert data["doctor_id"] == context["doctor"].id
    assert data["section"] == "assessment"


# --------------------------------------------------
# TEST 6: Doctor can approve own draft
# --------------------------------------------------

def test_doctor_can_approve_own_summary(test_context):
    context = test_context
    context["current_user"]["user"] = context["doctor_user"]

    record = create_clinical_record(context)
    generated = generate_summary(context, record)

    summary_id = generated.json()["id"]

    response = context["client"].post(
        f"/api/v1/clinical-summaries/{summary_id}/approve"
    )

    assert response.status_code == 200, response.text

    data = response.json()

    assert data["status"] == "Approved"
    assert data["approved_by_doctor_id"] == context["doctor"].id
    assert data["approved_at"] is not None


# --------------------------------------------------
# TEST 7: Approved summary cannot be edited
# --------------------------------------------------

def test_approved_summary_cannot_be_edited(test_context):
    context = test_context
    context["current_user"]["user"] = context["doctor_user"]

    record = create_clinical_record(context)
    generated = generate_summary(context, record)

    summary_id = generated.json()["id"]

    approval = context["client"].post(
        f"/api/v1/clinical-summaries/{summary_id}/approve"
    )

    assert approval.status_code == 200, approval.text

    response = context["client"].put(
        f"/api/v1/clinical-summaries/{summary_id}",
        json={"assessment": "Changed diagnosis"},
    )

    assert response.status_code == 400


# --------------------------------------------------
# TEST 8: Admin can view but cannot approve
# --------------------------------------------------

def test_admin_can_view_but_cannot_approve(test_context):
    context = test_context
    context["current_user"]["user"] = context["doctor_user"]

    record = create_clinical_record(context)
    generated = generate_summary(context, record)

    summary_id = generated.json()["id"]

    context["current_user"]["user"] = context["admin"]

    view_response = context["client"].get(
        f"/api/v1/clinical-summaries/{summary_id}"
    )

    assert view_response.status_code == 200

    approve_response = context["client"].post(
        f"/api/v1/clinical-summaries/{summary_id}/approve"
    )

    assert approve_response.status_code == 403


# --------------------------------------------------
# TEST 9: Doctor cannot access another doctor's summary
# --------------------------------------------------

def test_doctor_cannot_access_other_doctors_summary(test_context):
    context = test_context

    context["current_user"]["user"] = context["second_doctor_user"]

    record = create_clinical_record(
        context,
        context["second_doctor"],
    )

    generated = generate_summary(context, record)
    assert generated.status_code == 200, generated.text

    summary_id = generated.json()["id"]

    context["current_user"]["user"] = context["doctor_user"]

    response = context["client"].get(
        f"/api/v1/clinical-summaries/{summary_id}"
    )

    assert response.status_code == 404


# --------------------------------------------------
# TEST 10: Receptionist cannot access summaries
# --------------------------------------------------

def test_receptionist_cannot_access_summaries(test_context):
    context = test_context
    context["current_user"]["user"] = context["receptionist"]

    response = context["client"].get(
        f"/api/v1/clinical-summaries/patient/{context['patient'].id}"
    )

    assert response.status_code == 403
