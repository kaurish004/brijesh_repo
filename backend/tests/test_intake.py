
from datetime import datetime, timedelta, timezone

import pytest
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
)
from backend.app.routers.auth import get_current_user
from backend.app.main import app


@pytest.fixture
def intake_context():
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
        email="intake_admin@example.com",
        password_hash="test-only",
        role="Admin",
        is_active=True,
    )

    receptionist = User(
        name="Test Receptionist",
        email="intake_reception@example.com",
        password_hash="test-only",
        role="Receptionist",
        is_active=True,
    )

    doctor_user = User(
        name="Test Doctor",
        email="intake_doctor@example.com",
        password_hash="test-only",
        role="Doctor",
        is_active=True,
    )

    other_doctor_user = User(
        name="Other Doctor",
        email="other_doctor@example.com",
        password_hash="test-only",
        role="Doctor",
        is_active=True,
    )

    db.add_all([
        admin,
        receptionist,
        doctor_user,
        other_doctor_user,
    ])
    db.flush()

    patient = Patient(
        full_name="Intake Test Patient",
        age=30,
        gender="Male",
        phone="9000000011",
    )

    other_patient = Patient(
        full_name="Other Test Patient",
        age=25,
        gender="Female",
        phone="9000000012",
    )

    doctor = Doctor(
        user_id=doctor_user.id,
        full_name="Test Doctor",
        specialization="General Medicine",
        qualification="MBBS",
        experience=5,
        phone="9000000013",
        email="intake_doctor_profile@example.com",
    )

    other_doctor = Doctor(
        user_id=other_doctor_user.id,
        full_name="Other Doctor",
        specialization="Cardiology",
        qualification="MBBS",
        experience=8,
        phone="9000000014",
        email="other_doctor_profile@example.com",
    )

    db.add_all([
        patient,
        other_patient,
        doctor,
        other_doctor,
    ])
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
                "receptionist": receptionist,
                "doctor_user": doctor_user,
                "other_doctor_user": other_doctor_user,
                "patient": patient,
                "other_patient": other_patient,
                "doctor": doctor,
                "other_doctor": other_doctor,
                "current_user": current_user,
            }
    finally:
        app.dependency_overrides.clear()
        db.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def create_test_appointment(
    context,
    patient=None,
    doctor=None,
    appointment_status="Scheduled",
):
    db = context["db"]

    appointment = Appointment(
        patient_id=(patient or context["patient"]).id,
        doctor_id=(doctor or context["doctor"]).id,
        appointment_date=(
            datetime.now(timezone.utc) + timedelta(days=2)
        ),
        reason="Intake test appointment",
        status=appointment_status,
    )

    db.add(appointment)
    db.commit()
    db.refresh(appointment)

    return appointment


def valid_intake_payload(patient_id, language="en"):
    transcripts = {
        "en": "I have a headache and fever.",
        "hi": "मुझे सिरदर्द और बुखार है।",
        "pa": "ਮੈਨੂੰ ਸਿਰ ਦਰਦ ਅਤੇ ਬੁਖਾਰ ਹੈ।",
    }

    return {
        "patient_id": patient_id,
        "language": language,
        "transcript": transcripts[language],
        "transcript_confirmed": True,
        "additional_notes": "Patient reported symptoms.",
        "symptoms": [
            {
                "symptom_code": "HEADACHE",
                "symptom_label": "Headache",
                "duration_value": 2,
                "duration_unit": "days",
                "notes": "Mild headache",
            }
        ],
    }


@pytest.mark.parametrize("language", ["en", "hi", "pa"])
def test_create_multilingual_intake(intake_context, language):
    appointment = create_test_appointment(intake_context)

    response = intake_context["client"].post(
        f"/intake/appointments/{appointment.id}",
        json=valid_intake_payload(
            intake_context["patient"].id,
            language,
        ),
    )

    assert response.status_code == 201, response.text

    data = response.json()

    assert data["language"] == language
    assert data["patient_id"] == intake_context["patient"].id
    assert data["appointment_id"] == appointment.id
    assert data["transcript_confirmed"] is True
    assert len(data["symptoms"]) == 1


def test_receptionist_can_create_intake(intake_context):
    intake_context["current_user"]["user"] = (
        intake_context["receptionist"]
    )

    appointment = create_test_appointment(intake_context)

    response = intake_context["client"].post(
        f"/intake/appointments/{appointment.id}",
        json=valid_intake_payload(
            intake_context["patient"].id
        ),
    )

    assert response.status_code == 201, response.text


def test_unconfirmed_transcript_is_rejected(intake_context):
    appointment = create_test_appointment(intake_context)

    payload = valid_intake_payload(
        intake_context["patient"].id
    )
    payload["transcript_confirmed"] = False

    response = intake_context["client"].post(
        f"/intake/appointments/{appointment.id}",
        json=payload,
    )

    assert response.status_code == 422


def test_wrong_patient_is_rejected(intake_context):
    appointment = create_test_appointment(intake_context)

    payload = valid_intake_payload(
        intake_context["other_patient"].id
    )

    response = intake_context["client"].post(
        f"/intake/appointments/{appointment.id}",
        json=payload,
    )

    assert response.status_code == 400
    assert "Patient does not belong" in response.json()["detail"]


def test_duplicate_intake_is_rejected(intake_context):
    appointment = create_test_appointment(intake_context)

    payload = valid_intake_payload(
        intake_context["patient"].id
    )

    first_response = intake_context["client"].post(
        f"/intake/appointments/{appointment.id}",
        json=payload,
    )

    assert first_response.status_code == 201, first_response.text

    second_response = intake_context["client"].post(
        f"/intake/appointments/{appointment.id}",
        json=payload,
    )

    assert second_response.status_code == 409


@pytest.mark.parametrize(
    "appointment_status",
    ["Completed", "Cancelled"],
)
def test_intake_rejected_for_inactive_appointment(
    intake_context,
    appointment_status,
):
    appointment = create_test_appointment(
        intake_context,
        appointment_status=appointment_status,
    )

    response = intake_context["client"].post(
        f"/intake/appointments/{appointment.id}",
        json=valid_intake_payload(
            intake_context["patient"].id
        ),
    )

    assert response.status_code == 400


def test_intake_rejected_for_missing_appointment(intake_context):
    response = intake_context["client"].post(
        "/intake/appointments/99999",
        json=valid_intake_payload(
            intake_context["patient"].id
        ),
    )

    assert response.status_code == 404


def test_doctor_can_retrieve_own_appointment_intake(
    intake_context,
):
    appointment = create_test_appointment(intake_context)

    create_response = intake_context["client"].post(
        f"/intake/appointments/{appointment.id}",
        json=valid_intake_payload(
            intake_context["patient"].id
        ),
    )

    assert create_response.status_code == 201

    intake_context["current_user"]["user"] = (
        intake_context["doctor_user"]
    )

    response = intake_context["client"].get(
        f"/intake/appointments/{appointment.id}"
    )

    assert response.status_code == 200, response.text
    assert response.json()["appointment_id"] == appointment.id


def test_doctor_cannot_retrieve_another_doctors_intake(
    intake_context,
):
    appointment = create_test_appointment(
        intake_context,
        patient=intake_context["other_patient"],
        doctor=intake_context["other_doctor"],
    )

    intake_context["current_user"]["user"] = (
        intake_context["doctor_user"]
    )

    response = intake_context["client"].get(
        f"/intake/appointments/{appointment.id}"
    )

    assert response.status_code == 403


def test_doctor_cannot_create_intake(intake_context):
    appointment = create_test_appointment(intake_context)

    intake_context["current_user"]["user"] = (
        intake_context["doctor_user"]
    )

    response = intake_context["client"].post(
        f"/intake/appointments/{appointment.id}",
        json=valid_intake_payload(
            intake_context["patient"].id
        ),
    )

    assert response.status_code == 403


def test_intake_not_found(intake_context):
    appointment = create_test_appointment(intake_context)

    response = intake_context["client"].get(
        f"/intake/appointments/{appointment.id}"
    )

    assert response.status_code == 404


def test_transcribe_unsupported_language(intake_context):
    files = {"audio": ("test.wav", b"fake audio content", "audio/wav")}
    response = intake_context["client"].post(
        "/intake/transcribe",
        data={"language": "fr"},
        files=files,
    )
    assert response.status_code == 422
    assert "Supported languages are en, hi and pa" in response.json()["detail"]


def test_transcribe_unsupported_audio_format(intake_context):
    files = {"audio": ("test.txt", b"plain text", "text/plain")}
    response = intake_context["client"].post(
        "/intake/transcribe",
        data={"language": "en"},
        files=files,
    )
    assert response.status_code == 415
    assert "Unsupported audio format" in response.json()["detail"]


def test_transcribe_empty_audio_file(intake_context):
    files = {"audio": ("test.wav", b"", "audio/wav")}
    response = intake_context["client"].post(
        "/intake/transcribe",
        data={"language": "en"},
        files=files,
    )
    assert response.status_code == 400
    assert "The uploaded audio file is empty" in response.json()["detail"]


def test_transcribe_doctor_forbidden(intake_context):
    intake_context["current_user"]["user"] = intake_context["doctor_user"]
    files = {"audio": ("test.wav", b"dummy audio", "audio/wav")}
    response = intake_context["client"].post(
        "/intake/transcribe",
        data={"language": "en"},
        files=files,
    )
    assert response.status_code == 403


def test_transcribe_success_mocked(intake_context, monkeypatch):
    from backend.app.routers import intake

    def fake_transcription(audio_path, language):
        return {
            "transcript": "Patient reports fever and severe cough",
            "detected_language": language,
            "language_probability": 0.985,
        }

    monkeypatch.setattr(
        intake,
        "run_whisper_transcription",
        fake_transcription,
    )

    files = {"audio": ("test.wav", b"dummy wav content", "audio/wav")}
    response = intake_context["client"].post(
        "/intake/transcribe",
        data={"language": "hi"},
        files=files,
    )
    assert response.status_code == 200
    data = response.json()
    assert data["transcript"] == "Patient reports fever and severe cough"
    assert data["detected_language"] == "hi"
    assert data["requires_review"] is True
    assert data["saved"] is False


def test_transcribe_no_speech_mocked(intake_context, monkeypatch):
    from backend.app.routers import intake

    def fake_transcription(audio_path, language):
        return {
            "transcript": "",
            "detected_language": language,
            "language_probability": 0.9,
        }

    monkeypatch.setattr(
        intake,
        "run_whisper_transcription",
        fake_transcription,
    )

    files = {"audio": ("test.wav", b"dummy silent audio", "audio/wav")}
    response = intake_context["client"].post(
        "/intake/transcribe",
        data={"language": "en"},
        files=files,
    )
    assert response.status_code == 422
    assert "No speech could be recognized" in response.json()["detail"]


def test_transcribe_whisper_failure_mocked(intake_context, monkeypatch):
    from backend.app.routers import intake

    def fake_failing_transcription(audio_path, language):
        raise RuntimeError("Model execution error")

    monkeypatch.setattr(
        intake,
        "run_whisper_transcription",
        fake_failing_transcription,
    )

    files = {"audio": ("test.wav", b"dummy audio", "audio/wav")}
    response = intake_context["client"].post(
        "/intake/transcribe",
        data={"language": "en"},
        files=files,
    )
    assert response.status_code == 503
    assert "Speech recognition is unavailable" in response.json()["detail"]
