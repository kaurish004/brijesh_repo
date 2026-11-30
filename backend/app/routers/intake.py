
import asyncio
import logging
import os
import tempfile
import unicodedata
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


logger = logging.getLogger(__name__)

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

CONTENT_TYPE_TO_EXTENSION = {
    "audio/webm": ".webm",
    "audio/wav": ".wav",
    "audio/x-wav": ".wav",
    "audio/wave": ".wav",
    "audio/mpeg": ".mp3",
    "audio/mp3": ".mp3",
    "audio/mp4": ".mp4",
    "audio/x-m4a": ".m4a",
    "audio/m4a": ".m4a",
    "audio/ogg": ".ogg",
}

VAD_PARAMETERS = {
    "threshold": 0.35,
    "min_speech_duration_ms": 150,
    "min_silence_duration_ms": 500,
    "speech_pad_ms": 400,
}

SILENCE_HALLUCINATIONS = {"you", "you.", "thank you", "thank you.", "bye", "bye."}

WHISPER_MODEL_SIZE = os.getenv("WHISPER_MODEL_SIZE", "base")
WHISPER_LANGUAGE_SCRIPTS = {
    "hi": ("Devanagari", 0x0900, 0x097F),
    "pa": ("Gurmukhi", 0x0A00, 0x0A7F),
}
MIN_LANGUAGE_PROBABILITY = 0.6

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


def _is_speech_segment(segment) -> bool:
    """Filter out Whisper silence/noise hallucinations using segment confidence."""
    text = (getattr(segment, "text", "") or "").strip()
    if not text:
        return False

    no_speech_prob = getattr(segment, "no_speech_prob", None)
    avg_logprob = getattr(segment, "avg_logprob", None)

    if no_speech_prob is not None and no_speech_prob >= 0.6:
        return False

    if (
        no_speech_prob is not None
        and avg_logprob is not None
        and no_speech_prob > 0.4
        and avg_logprob < -1.0
    ):
        return False

    if (
        text.lower() in SILENCE_HALLUCINATIONS
        and no_speech_prob is not None
        and no_speech_prob > 0.35
    ):
        return False

    return True


def run_whisper_transcription(audio_path: str, language: str):
    model = get_whisper_model()

    def _transcribe(use_vad: bool):
        kwargs = {
            "language": language,
            "task": "transcribe",
            "beam_size": 5,
            "vad_filter": use_vad,
            "condition_on_previous_text": False,
            "no_speech_threshold": 0.6,
        }
        if use_vad:
            kwargs["vad_parameters"] = VAD_PARAMETERS

        segments, info = model.transcribe(audio_path, **kwargs)
        kept = [
            segment.text.strip()
            for segment in segments
            if _is_speech_segment(segment)
        ]
        return " ".join(kept).strip(), info, len(kept)

    transcript, info, segment_count = _transcribe(use_vad=True)
    vad_fallback_used = False

    # If tuned VAD still filtered out a short or quiet clip, retry once without VAD
    # while still enforcing segment speech-confidence checks to reject silence hallucinations.
    if not transcript:
        vad_fallback_used = True
        transcript, info, segment_count = _transcribe(use_vad=False)

    logger.info(
        "Transcription finished: requested_lang=%s detected_lang=%s prob=%.4f segments=%d vad_fallback=%s",
        language,
        info.language,
        float(info.language_probability),
        segment_count,
        vad_fallback_used,
    )

    return {
        "transcript": unicodedata.normalize("NFC", transcript),
        "detected_language": info.language,
        "language_probability": round(
            float(info.language_probability), 4
        ),
    }


def get_transcription_warnings(
    transcript: str,
    requested_language: str,
    detected_language: str,
    language_probability: float,
) -> list[str]:
    warnings = []

    if detected_language != requested_language:
        warnings.append(
            "Whisper detected a different language than the one selected. "
            "Review the transcript before saving."
        )

    if language_probability < MIN_LANGUAGE_PROBABILITY:
        warnings.append(
            "Whisper was uncertain about the spoken language. "
            "Review and correct the transcript before saving."
        )

    script = WHISPER_LANGUAGE_SCRIPTS.get(requested_language)
    if script:
        script_name, script_start, script_end = script
        letters = [
            character
            for character in transcript
            if unicodedata.category(character).startswith("L")
        ]
        expected_script_letters = sum(
            script_start <= ord(character) <= script_end
            for character in letters
        )

        if (
            not letters
            or expected_script_letters / len(letters) < 0.6
        ):
            warnings.append(
                f"The transcript may not be in {script_name} script. "
                "Review and correct it before saving."
            )

    return warnings


def _resolve_audio_extension(audio: UploadFile) -> str:
    extension = Path(audio.filename or "").suffix.lower()
    if extension in ALLOWED_AUDIO_EXTENSIONS:
        return extension

    if not extension and audio.content_type:
        base_mime = audio.content_type.split(";")[0].strip().lower()
        return CONTENT_TYPE_TO_EXTENSION.get(base_mime, "")

    return extension


@router.post("/transcribe")
async def transcribe_patient_audio(
    audio: UploadFile = File(...),
    language: str = Form("en"),
    current_user: models.User = Depends(
        require_roles("Admin", "Receptionist")
    ),
):
    normalized_language = language.strip().lower()
    supported_languages = {"en", "hi", "pa"}

    if normalized_language not in supported_languages:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Supported languages are en, hi and pa.",
        )

    extension = _resolve_audio_extension(audio)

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
                normalized_language,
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
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="No speech could be recognized.",
            )

        transcription_warnings = get_transcription_warnings(
            result["transcript"],
            normalized_language,
            result["detected_language"],
            result["language_probability"],
        )

        return {
            **result,
            "requested_language": normalized_language,
            "transcription_warnings": transcription_warnings,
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
