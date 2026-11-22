
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from backend.app import models, schemas
from backend.app.database import get_db
from backend.app.routers.auth import require_roles


router = APIRouter(
    prefix="/api/v1/clinical-summaries",
    tags=["Clinical Summaries"],
)


# --------------------------------------------------
# HELPER FUNCTIONS
# --------------------------------------------------

def get_doctor_profile(db: Session, current_user):
    """Find the Doctor profile linked to the logged-in user."""

    doctor = (
        db.query(models.Doctor)
        .filter(models.Doctor.user_id == current_user.id)
        .first()
    )

    if not doctor:
        raise HTTPException(
            status_code=404,
            detail="Doctor profile not found for this user.",
        )

    return doctor


def get_accessible_summary(
    db: Session,
    summary_id: int,
    current_user,
):
    """Fetch a summary while enforcing doctor ownership."""

    summary = (
        db.query(models.ClinicalSummary)
        .filter(models.ClinicalSummary.id == summary_id)
        .first()
    )

    if not summary:
        raise HTTPException(
            status_code=404,
            detail="Clinical summary not found.",
        )

    if current_user.role == "Doctor":
        doctor = get_doctor_profile(db, current_user)

        if summary.doctor_id != doctor.id:
            raise HTTPException(
                status_code=404,
                detail="Clinical summary not found.",
            )

    return summary


def format_value(value):
    """Format database values safely for the clinical summary."""

    if value is None:
        return "Not recorded"

    return str(value)


# --------------------------------------------------
# 1. GENERATE CLINICAL SUMMARY
# --------------------------------------------------

@router.post(
    "/generate",
    response_model=schemas.ClinicalSummaryResponse,
)
def generate_clinical_summary(
    data: schemas.ClinicalSummaryGenerate,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles("Doctor")),
):
    """
    Create a source-based SOAP draft from an existing
    clinical record.

    This version does not use an AI model yet.
    It only assembles information already stored in the database.
    """

    doctor = get_doctor_profile(db, current_user)

    clinical_record = (
        db.query(models.ClinicalRecord)
        .filter(
            models.ClinicalRecord.id == data.clinical_record_id
        )
        .first()
    )

    if not clinical_record:
        raise HTTPException(
            status_code=404,
            detail="Clinical record not found.",
        )

    if clinical_record.doctor_id != doctor.id:
        raise HTTPException(
            status_code=403,
            detail=(
                "You can only generate summaries "
                "for your own clinical records."
            ),
        )

    existing_summary = (
        db.query(models.ClinicalSummary)
        .filter(
            models.ClinicalSummary.clinical_record_id
            == clinical_record.id
        )
        .first()
    )

    if existing_summary:
        raise HTTPException(
            status_code=409,
            detail=(
                "A clinical summary already exists "
                "for this clinical record."
            ),
        )

    # Fetch vitals linked to this clinical record.
    vitals = (
        db.query(models.PatientVital)
        .filter(
            models.PatientVital.patient_id
            == clinical_record.patient_id,
            models.PatientVital.clinical_record_id
            == clinical_record.id,
        )
        .order_by(models.PatientVital.measured_at.desc())
        .all()
    )

    # Fetch laboratory results linked to this clinical record.
    lab_results = (
        db.query(models.LabResult)
        .filter(
            models.LabResult.patient_id
            == clinical_record.patient_id,
            models.LabResult.clinical_record_id
            == clinical_record.id,
        )
        .order_by(models.LabResult.tested_at.desc())
        .all()
    )

    # SUBJECTIVE: Use only the documented symptoms.
    subjective = (
        clinical_record.symptoms
        or "Symptoms not documented in the clinical record."
    )

    # OBJECTIVE: Assemble recorded vitals and laboratory results.
    objective_parts = []

    if vitals:
        for vital in vitals:
            objective_parts.append(
                "Vitals "
                f"(measured at {format_value(vital.measured_at)}): "
                f"BP {format_value(vital.systolic_bp)}/"
                f"{format_value(vital.diastolic_bp)} mmHg; "
                f"Pulse {format_value(vital.pulse)} bpm; "
                f"Temperature {format_value(vital.temperature)}; "
                f"SpO2 {format_value(vital.spo2)}%; "
                f"Weight {format_value(vital.weight)}; "
                f"Height {format_value(vital.height)}; "
                f"Respiratory rate "
                f"{format_value(vital.respiratory_rate)}."
            )

    if lab_results:
        for result in lab_results:
            abnormal_status = (
                "Abnormal"
                if result.is_abnormal is True
                else "Not marked abnormal"
                if result.is_abnormal is False
                else "Abnormal status not recorded"
            )

            objective_parts.append(
                f"Lab: {result.test_name} = "
                f"{format_value(result.result_value)} "
                f"{format_value(result.unit)}; "
                f"Reference range: "
                f"{format_value(result.reference_range)}; "
                f"Status: {abnormal_status}; "
                f"Tested at: {format_value(result.tested_at)}."
            )

    objective = (
        "\n".join(objective_parts)
        if objective_parts
        else (
            "No vitals or laboratory results are linked "
            "to this clinical record."
        )
    )

    # ASSESSMENT: Use the diagnosis already entered by the doctor.
    assessment = (
        clinical_record.diagnosis
        or "Assessment not documented in the clinical record."
    )

    # PLAN: Use the treatment plan already entered by the doctor.
    plan = (
        clinical_record.treatment_plan
        or "Treatment plan not documented in the clinical record."
    )

    summary = models.ClinicalSummary(
        patient_id=clinical_record.patient_id,
        clinical_record_id=clinical_record.id,
        doctor_id=doctor.id,
        subjective=subjective,
        objective=objective,
        assessment=assessment,
        plan=plan,
        generated_by_model="source-assembly-v1",
        generation_status="Completed",
        status="Draft",
    )

    db.add(summary)

    try:
        db.commit()
        db.refresh(summary)

    except IntegrityError as exc:
        db.rollback()

        constraint_name = getattr(
            getattr(exc.orig, "diag", None),
            "constraint_name",
            None,
        )

        error_message = str(exc.orig)

        is_duplicate_summary = (
            constraint_name
            == "ix_clinical_summaries_clinical_record_id"
            or (
                "UNIQUE constraint failed: "
                "clinical_summaries.clinical_record_id"
            ) in error_message
        )

        if is_duplicate_summary:
            raise HTTPException(
                status_code=409,
                detail=(
                    "A clinical summary already exists "
                    "for this clinical record."
                ),
            )

        raise

    return summary


# --------------------------------------------------
# 2. GET ALL SUMMARIES FOR A PATIENT
# --------------------------------------------------

@router.get(
    "/patient/{patient_id}",
    response_model=list[schemas.ClinicalSummaryResponse],
)
def get_patient_summaries(
    patient_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles("Admin", "Doctor")),
):
    query = (
        db.query(models.ClinicalSummary)
        .filter(models.ClinicalSummary.patient_id == patient_id)
    )

    if current_user.role == "Doctor":
        doctor = get_doctor_profile(db, current_user)
        query = query.filter(
            models.ClinicalSummary.doctor_id == doctor.id
        )

    return query.order_by(
        models.ClinicalSummary.created_at.desc()
    ).all()


# --------------------------------------------------
# 3. GET ONE CLINICAL SUMMARY
# --------------------------------------------------

@router.get(
    "/{summary_id}",
    response_model=schemas.ClinicalSummaryResponse,
)
def get_clinical_summary(
    summary_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles("Admin", "Doctor")),
):
    return get_accessible_summary(
        db,
        summary_id,
        current_user,
    )


# --------------------------------------------------
# 4. UPDATE A DRAFT SUMMARY
# --------------------------------------------------

@router.put(
    "/{summary_id}",
    response_model=schemas.ClinicalSummaryResponse,
)
def update_clinical_summary(
    summary_id: int,
    data: schemas.ClinicalSummaryUpdate,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles("Doctor")),
):
    summary = get_accessible_summary(
        db,
        summary_id,
        current_user,
    )

    if summary.status != "Draft":
        raise HTTPException(
            status_code=400,
            detail="Approved summaries cannot be edited.",
        )

    update_data = data.model_dump(exclude_unset=True)

    for field, value in update_data.items():
        setattr(summary, field, value)

    summary.updated_at = datetime.now(timezone.utc)

    db.commit()
    db.refresh(summary)

    return summary


# --------------------------------------------------
# 5. ADD AN ANNOTATION
# --------------------------------------------------

@router.post(
    "/{summary_id}/annotations",
    response_model=schemas.SummaryAnnotationResponse,
)
def add_summary_annotation(
    summary_id: int,
    data: schemas.SummaryAnnotationCreate,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles("Doctor")),
):
    summary = get_accessible_summary(
        db,
        summary_id,
        current_user,
    )

    if summary.status != "Draft":
        raise HTTPException(
            status_code=400,
            detail="Annotations can only be added to draft summaries.",
        )

    doctor = get_doctor_profile(db, current_user)

    annotation = models.SummaryAnnotation(
        summary_id=summary.id,
        doctor_id=doctor.id,
        section=data.section,
        comment=data.comment,
    )

    db.add(annotation)
    db.commit()
    db.refresh(annotation)

    return annotation


# --------------------------------------------------
# 6. GET SUMMARY ANNOTATIONS
# --------------------------------------------------

@router.get(
    "/{summary_id}/annotations",
    response_model=list[schemas.SummaryAnnotationResponse],
)
def get_summary_annotations(
    summary_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles("Admin", "Doctor")),
):
    summary = get_accessible_summary(
        db,
        summary_id,
        current_user,
    )

    return (
        db.query(models.SummaryAnnotation)
        .filter(
            models.SummaryAnnotation.summary_id == summary.id
        )
        .order_by(models.SummaryAnnotation.created_at.asc())
        .all()
    )


# --------------------------------------------------
# 7. APPROVE A CLINICAL SUMMARY
# --------------------------------------------------

@router.post(
    "/{summary_id}/approve",
    response_model=schemas.ClinicalSummaryResponse,
)
def approve_clinical_summary(
    summary_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles("Doctor")),
):
    summary = get_accessible_summary(
        db,
        summary_id,
        current_user,
    )

    if summary.status != "Draft":
        raise HTTPException(
            status_code=400,
            detail="Only draft summaries can be approved.",
        )

    required_sections = {
        "subjective": summary.subjective,
        "objective": summary.objective,
        "assessment": summary.assessment,
        "plan": summary.plan,
    }

    missing_sections = [
        section
        for section, value in required_sections.items()
        if not value or not value.strip()
    ]

    if missing_sections:
        raise HTTPException(
            status_code=400,
            detail=(
                "Complete all SOAP sections before approval. "
                f"Missing: {', '.join(missing_sections)}"
            ),
        )

    doctor = get_doctor_profile(db, current_user)

    summary.status = "Approved"
    summary.approved_by_doctor_id = doctor.id
    summary.approved_at = datetime.now(timezone.utc)
    summary.updated_at = datetime.now(timezone.utc)

    db.commit()
    db.refresh(summary)

    return summary
