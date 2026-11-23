
import asyncio
import os
import tempfile
from pathlib import Path
from threading import Lock

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    UploadFile,
    File,
    Form,
    status,
)
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from backend.app.database import get_db
from backend.app import models, schemas
from backend.app.routers.auth import require_roles


router = APIRouter(
    prefix="/intake",
    tags=["Multilingual Patient Intake"]
)


# ---------------------------------------------------------
# VOICE TRANSCRIPTION
# ---------------------------------------------------------

MAX_AUDIO_SIZE = 20 * 1024 * 1024

ALLOWED_AUDIO_EXTENSIONS = {
    ".webm",
    ".wav",
    ".mp3",
    ".m4a",
    ".ogg",
    ".mp4",
    ".mpeg",
    ".mpga",
}

WHISPER_MODEL_SIZE = os.getenv("WHISPER_MODEL_SIZE", "base")

_whisper_model = None
_whisper_lock = Lock()


def get_whisper_model():
    global _whisper_model

    if _whisper_model is None:
        with _whisper_lock:
            if _whisper_model is None:
                try:
                    from faster_whisper import WhisperModel

                    _whisper_model = WhisperModel(
                        WHISPER_MODEL_SIZE,
                        device="cpu",
                        compute_type="int8",
                    )
                except Exception as exc:
                    raise RuntimeError(
                        "Speech recognition model could not be loaded."
                    ) from exc

    return _whisper_model


def run_whisper_transcription(audio_path: str, language: str):
    model = get_whisper_model()

    segments, info = model.transcribe(
        audio_path,
        language=language,
        beam_size=5,
        vad_filter=True,
    )

    transcript = " ".join(
        segment.text.strip()
        for segment in segments
        if segment.text.strip()
    ).strip()

    return {
        "transcript": transcript,
        "detected_language": info.language,
        "language_probability": round(
            float(info.language_probability), 4
        ),
    }


@router.post("/transcribe")
async def transcribe_patient_audio(
    audio: UploadFile = File(...),
    language: str = Form("en"),
    current_user: models.User = Depends(
        require_roles("Admin", "Receptionist")
    ),
):
    supported_languages = {"en", "hi", "pa"}

    if language not in supported_languages:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Supported languages are en, hi and pa.",
        )

    extension = Path(audio.filename or "").suffix.lower()

    if extension not in ALLOWED_AUDIO_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Unsupported audio format.",
        )

    temp_path = None
    total_size = 0

    try:
        with tempfile.NamedTemporaryFile(
            suffix=extension,
            delete=False,
        ) as temp_audio:
            temp_path = temp_audio.name

            while True:
                chunk = await audio.read(1024 * 1024)

                if not chunk:
                    break

                total_size += len(chunk)

                if total_size > MAX_AUDIO_SIZE:
                    raise HTTPException(
                        status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                        detail="Audio file must not exceed 20 MB.",
                    )

                temp_audio.write(chunk)

        if total_size == 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="The uploaded audio file is empty.",
            )

        try:
            result = await asyncio.to_thread(
                run_whisper_transcription,
                temp_path,
                language,
            )
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=(
                    "Speech recognition is unavailable. "
                    "Please enter symptoms manually."
                ),
            ) from exc

        if not result["transcript"]:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="No speech could be recognized.",
            )

        return {
            **result,
            "requested_language": language,
            "requires_review": True,
            "saved": False,
        }

    finally:
        await audio.close()

        if temp_path and os.path.exists(temp_path):
            os.remove(temp_path)



# ---------------------------------------------------------
# APPOINTMENT ACCESS
# ---------------------------------------------------------

def get_appointment_for_user(
    appointment_id: int,
    current_user: models.User,
    db: Session,
):
    appointment = (
        db.query(models.Appointment)
        .filter(models.Appointment.id == appointment_id)
        .first()
    )

    if not appointment:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Appointment not found.",
        )

    if current_user.role == "Doctor":
        doctor = (
            db.query(models.Doctor)
            .filter(models.Doctor.user_id == current_user.id)
            .first()
        )

        if not doctor or appointment.doctor_id != doctor.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You cannot access this appointment.",
            )

    return appointment


# ---------------------------------------------------------
# CREATE PATIENT INTAKE
# ---------------------------------------------------------

@router.post(
    "/appointments/{appointment_id}",
    response_model=schemas.PatientIntakeResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_patient_intake(
    appointment_id: int,
    payload: schemas.PatientIntakeCreate,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(
        require_roles("Admin", "Receptionist")
    ),
):
    appointment = (
        db.query(models.Appointment)
        .filter(models.Appointment.id == appointment_id)
        .first()
    )

    if not appointment:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Appointment not found.",
        )

    if appointment.patient_id != payload.patient_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Patient does not belong to this appointment.",
        )

    if appointment.status != "Scheduled":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Intake is only allowed for scheduled appointments.",
        )

    existing_intake = (
        db.query(models.PatientIntake)
        .filter(
            models.PatientIntake.appointment_id == appointment_id
        )
        .first()
    )

    if existing_intake:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Intake already exists for this appointment.",
        )

    intake = models.PatientIntake(
    appointment_id=appointment_id,
    patient_id=payload.patient_id,
    created_by_user_id=current_user.id,
    language=payload.language,
    transcript=payload.transcript,
    transcript_confirmed=payload.transcript_confirmed,
    additional_notes=payload.additional_notes,
    )


    db.add(intake)

    try:
        db.flush()

        for symptom in payload.symptoms:
            db.add(
                models.IntakeSymptom(
                    intake_id=intake.id,
                    symptom_code=symptom.symptom_code,
                    symptom_label=symptom.symptom_label,
                    duration_value=symptom.duration_value,
                    duration_unit=symptom.duration_unit,
                    notes=symptom.notes,
                )
            )

        db.commit()
        db.refresh(intake)

    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Intake already exists for this appointment.",
        )

    return intake


# ---------------------------------------------------------
# RETRIEVE PATIENT INTAKE
# ---------------------------------------------------------

@router.get(
    "/appointments/{appointment_id}",
    response_model=schemas.PatientIntakeResponse,
)
def get_patient_intake(
    appointment_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(
        require_roles("Admin", "Receptionist", "Doctor")
    ),
):
    appointment = get_appointment_for_user(
        appointment_id,
        current_user,
        db,
    )

    intake = (
        db.query(models.PatientIntake)
        .filter(
            models.PatientIntake.appointment_id == appointment.id
        )
        .first()
    )

    if not intake:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Patient intake not found.",
        )

    return intake
