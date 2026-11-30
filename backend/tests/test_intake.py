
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


def test_transcribe_missing_audio_returns_422(intake_context):
    response = intake_context["client"].post(
        "/intake/transcribe",
        data={"language": "en"},
    )
    assert response.status_code == 422


@pytest.mark.parametrize(
    ("submitted_language", "expected_language"),
    [("en", "en"), ("hi", "hi"), ("pa", "pa"), (" HI ", "hi")],
)
def test_transcribe_passes_selected_language(
    intake_context,
    monkeypatch,
    submitted_language,
    expected_language,
):
    from backend.app.routers import intake

    captured = {}

    def fake_transcription(audio_path, language):
        captured["language"] = language
        return {
            "transcript": "Sample patient complaint",
            "detected_language": language,
            "language_probability": 0.95,
        }

    monkeypatch.setattr(
        intake,
        "run_whisper_transcription",
        fake_transcription,
    )

    files = {"audio": ("recording.webm", b"webm audio bytes", "audio/webm")}
    response = intake_context["client"].post(
        "/intake/transcribe",
        data={"language": submitted_language},
        files=files,
    )
    assert response.status_code == 200
    assert captured["language"] == expected_language
    assert response.json()["requested_language"] == expected_language


def test_transcribe_warns_without_rewriting_wrong_script(
    intake_context,
    monkeypatch,
):
    from backend.app.routers import intake

    def fake_transcription(audio_path, language):
        return {
            "transcript": "Mainu bukhar hai",
            "detected_language": language,
            "language_probability": 0.95,
        }

    monkeypatch.setattr(
        intake,
        "run_whisper_transcription",
        fake_transcription,
    )

    response = intake_context["client"].post(
        "/intake/transcribe",
        data={"language": "pa"},
        files={"audio": ("recording.wav", b"wav audio bytes", "audio/wav")},
    )

    assert response.status_code == 200
    data = response.json()
    assert data["transcript"] == "Mainu bukhar hai"
    assert any("Gurmukhi" in warning for warning in data["transcription_warnings"])


def test_whisper_retries_without_vad_when_vad_returns_empty(monkeypatch):
    from types import SimpleNamespace
    from backend.app.routers import intake

    calls = []

    class FakeModel:
        def transcribe(
            self,
            audio_path,
            language,
            task,
            beam_size,
            vad_filter,
            **kwargs,
        ):
            calls.append((language, task, vad_filter))
            if vad_filter:
                return [], SimpleNamespace(language=language, language_probability=0.5)
            return [SimpleNamespace(text="ਮੈਨੂੰ ਬੁਖਾਰ ਹੈ")], SimpleNamespace(
                language=language, language_probability=0.92
            )

    monkeypatch.setattr(intake, "get_whisper_model", lambda: FakeModel())

    result = intake.run_whisper_transcription("dummy.webm", "pa")
    assert calls == [("pa", "transcribe", True), ("pa", "transcribe", False)]
    assert result["transcript"] == "ਮੈਨੂੰ ਬੁਖਾਰ ਹੈ"
    assert result["detected_language"] == "pa"


@pytest.mark.parametrize(
    ("language", "transcript"),
    [
        ("en", "I have a headache."),
        ("hi", "मुझे सिरदर्द है।"),
        ("pa", "ਮੈਨੂੰ ਸਿਰ ਦਰਦ ਹੈ।"),
    ],
)
def test_whisper_uses_selected_language_and_transcription_task(
    monkeypatch,
    language,
    transcript,
):
    from types import SimpleNamespace
    from backend.app.routers import intake

    calls = []

    class FakeModel:
        def transcribe(self, audio_path, **kwargs):
            calls.append(kwargs)
            return [SimpleNamespace(text=transcript)], SimpleNamespace(
                language=language,
                language_probability=0.95,
            )

    monkeypatch.setattr(intake, "get_whisper_model", lambda: FakeModel())

    result = intake.run_whisper_transcription("dummy.wav", language)

    assert len(calls) == 1
    assert calls[0]["language"] == language
    assert calls[0]["task"] == "transcribe"
    assert result["transcript"] == transcript


@pytest.mark.parametrize(
    ("language", "wrong_script_transcript", "expected_script"),
    [
        ("hi", "Mujhe bukhar hai", "Devanagari"),
        ("hi", "مجھے بخار ہے", "Devanagari"),
        ("pa", "Mainu bukhar hai", "Gurmukhi"),
        ("pa", "مجھے بخار ہے", "Gurmukhi"),
    ],
)
def test_transcription_warnings_detect_wrong_indic_scripts(
    language,
    wrong_script_transcript,
    expected_script,
):
    from backend.app.routers import intake

    warnings = intake.get_transcription_warnings(
        wrong_script_transcript,
        language,
        language,
        0.95,
    )

    assert any(expected_script in warning for warning in warnings)


@pytest.mark.parametrize(
    ("language", "transcript"),
    [
        ("en", "I have a headache."),
        ("hi", "मुझे सिरदर्द है।"),
        ("pa", "ਮੈਨੂੰ ਸਿਰ ਦਰਦ ਹੈ।"),
    ],
)
def test_transcription_warnings_accept_expected_scripts(language, transcript):
    from backend.app.routers import intake

    assert intake.get_transcription_warnings(
        transcript,
        language,
        language,
        0.95,
    ) == []


def test_transcription_warnings_detect_language_mismatch_and_uncertainty():
    from backend.app.routers import intake

    warnings = intake.get_transcription_warnings(
        "Patient has fever",
        "hi",
        "en",
        0.4,
    )

    assert any("different language" in warning for warning in warnings)
    assert any("uncertain" in warning for warning in warnings)
    assert any("Devanagari" in warning for warning in warnings)


def test_whisper_rejects_silence_hallucination(intake_context, monkeypatch):
    from types import SimpleNamespace
    from backend.app.routers import intake

    class FakeModel:
        def transcribe(self, audio_path, language, beam_size, vad_filter, **kwargs):
            if vad_filter:
                return [], SimpleNamespace(language=language, language_probability=0.5)
            # Simulate Whisper's "You" hallucination on silent audio.
            hallucinated = SimpleNamespace(
                text="You",
                no_speech_prob=0.695,
                avg_logprob=-0.896,
            )
            return [hallucinated], SimpleNamespace(
                language=language, language_probability=0.8
            )

    monkeypatch.setattr(intake, "get_whisper_model", lambda: FakeModel())

    files = {"audio": ("silent.webm", b"webm silent bytes", "audio/webm")}
    response = intake_context["client"].post(
        "/intake/transcribe",
        data={"language": "en"},
        files=files,
    )
    assert response.status_code == 422
    assert "No speech could be recognized" in response.json()["detail"]


def test_transcribe_infers_extension_from_content_type(
    intake_context,
    monkeypatch,
):
    from backend.app.routers import intake

    captured = {}

    def fake_transcription(audio_path, language):
        captured["path"] = audio_path
        return {
            "transcript": "I got fever and headache yesterday.",
            "detected_language": language,
            "language_probability": 0.96,
        }

    monkeypatch.setattr(
        intake,
        "run_whisper_transcription",
        fake_transcription,
    )

    files = {"audio": ("recording", b"webm audio bytes", "audio/webm;codecs=opus")}
    response = intake_context["client"].post(
        "/intake/transcribe",
        data={"language": "en"},
        files=files,
    )
    assert response.status_code == 200
    assert captured["path"].endswith(".webm")
    assert response.json()["transcript"] == "I got fever and headache yesterday."


def test_appointment_intake_404_then_create_and_get(intake_context):
    appointment = create_test_appointment(intake_context)

    missing_response = intake_context["client"].get(
        f"/intake/appointments/{appointment.id}"
    )
    assert missing_response.status_code == 404

    create_response = intake_context["client"].post(
        f"/intake/appointments/{appointment.id}",
        json=valid_intake_payload(intake_context["patient"].id, "pa"),
    )
    assert create_response.status_code == 201

    get_response = intake_context["client"].get(
        f"/intake/appointments/{appointment.id}"
    )
    assert get_response.status_code == 200
    assert get_response.json()["appointment_id"] == appointment.id
    assert get_response.json()["language"] == "pa"
