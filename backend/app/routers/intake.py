
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from backend.app.database import get_db
from backend.app import models, schemas
from backend.app.routers.auth import require_roles


router = APIRouter(
    prefix="/intake",
    tags=["Multilingual Patient Intake"]
)


def get_appointment_for_user(
    appointment_id: int,
    current_user: models.User,
    db: Session
):
    appointment = db.query(models.Appointment).filter(
        models.Appointment.id == appointment_id
    ).first()

    if not appointment:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Appointment not found"
        )

    # Doctors can only access their own appointments.
    if current_user.role == "Doctor":
        doctor = db.query(models.Doctor).filter(
            models.Doctor.user_id == current_user.id
        ).first()

        if not doctor or appointment.doctor_id != doctor.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You cannot access this appointment"
            )

    return appointment


@router.post(
    "/appointments/{appointment_id}",
    response_model=schemas.PatientIntakeResponse,
    status_code=status.HTTP_201_CREATED
)
def create_patient_intake(
    appointment_id: int,
    intake_data: schemas.PatientIntakeCreate,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(
        require_roles("Admin", "Receptionist")
    )
):
    # Find the appointment.
    appointment = db.query(models.Appointment).filter(
        models.Appointment.id == appointment_id
    ).first()

    if not appointment:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Appointment not found"
        )

    # Intake can only be created for scheduled appointments.
    if appointment.status != "Scheduled":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Intake can only be created for scheduled appointments"
        )

    # Verify that the patient belongs to this appointment.
    if appointment.patient_id != intake_data.patient_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Patient does not belong to this appointment"
        )

    # Ensure transcript confirmation.
    if not intake_data.transcript_confirmed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Patient must confirm the transcript"
        )

    # Prevent duplicate intake records.
    existing_intake = db.query(models.PatientIntake).filter(
        models.PatientIntake.appointment_id == appointment_id
    ).first()

    if existing_intake:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Intake already exists for this appointment"
        )

    # Create the intake record and associated symptoms.
    new_intake = models.PatientIntake(
        patient_id=intake_data.patient_id,
        appointment_id=appointment_id,
        created_by_user_id=current_user.id,
        language=intake_data.language,
        transcript=intake_data.transcript,
        transcript_confirmed=True,
        additional_notes=intake_data.additional_notes,
        symptoms=[
            models.IntakeSymptom(
                symptom_code=symptom.symptom_code,
                symptom_label=symptom.symptom_label,
                duration_value=symptom.duration_value,
                duration_unit=symptom.duration_unit,
                notes=symptom.notes
            )
            for symptom in intake_data.symptoms
        ]
    )

    try:
        db.add(new_intake)
        db.commit()
        db.refresh(new_intake)

    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Intake could not be saved. Check whether it already exists."
        )

    return new_intake


@router.get(
    "/appointments/{appointment_id}",
    response_model=schemas.PatientIntakeResponse
)
def get_patient_intake(
    appointment_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(
        require_roles("Admin", "Receptionist", "Doctor")
    )
):
    # Verify appointment existence and doctor access.
    get_appointment_for_user(
        appointment_id,
        current_user,
        db
    )

    # Retrieve intake for the appointment.
    intake = db.query(models.PatientIntake).filter(
        models.PatientIntake.appointment_id == appointment_id
    ).first()

    if not intake:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No intake record found for this appointment"
        )

    return intake
