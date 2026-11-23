from fastapi.middleware.cors import CORSMiddleware
from fastapi import FastAPI, Depends, HTTPException, Query
from typing import Literal
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from sqlalchemy import text
from datetime import datetime, timedelta, date, time
from zoneinfo import ZoneInfo
from backend.app.database import get_db
from backend.app import models, schemas
from backend.app.routers import auth, clinical_summaries, intake
from backend.app.routers.auth import require_roles


app = FastAPI(
    title="Smart OPD Platform",
    description=(
        "AI-Powered Clinical Summaries, "
        "Smart OCR and Emergency Triage"
    ),
    version="1.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:5174",
        "http://127.0.0.1:5174"
    ],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(clinical_summaries.router)
app.include_router(intake.router)

# India timezone for appointment validation
INDIA_TZ = ZoneInfo("Asia/Kolkata")


def lock_appointment_booking(db):
    """
    Serialize appointment booking changes in PostgreSQL.

    The lock is released automatically when the
    transaction commits or rolls back.
    """
    if db.bind.dialect.name == "postgresql":
        db.execute(
            text("SELECT pg_advisory_xact_lock(:lock_key)"),
            {"lock_key": 872341009}
        )


def validate_appointment_datetime(appointment_date):
    # Interpret timezone-naive appointment times as IST
    if appointment_date.tzinfo is None:
        appointment_date = appointment_date.replace(
            tzinfo=INDIA_TZ
        )
    else:
        # Convert timezone-aware times to IST
        appointment_date = appointment_date.astimezone(
            INDIA_TZ
        )

    # Reject past or current appointment times
    if appointment_date <= datetime.now(INDIA_TZ):
        raise HTTPException(
            status_code=400,
            detail=(
                "Appointment date and time "
                "cannot be in the past or present"
            )
        )

    return appointment_date


@app.get("/")
def home():
    return {
        "message": "Welcome to Smart OPD Platform",
        "status": "Backend is running"
    }


@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "project": "Smart OPD",
        "version": "1.0.0"
    }


# =====================================
# PATIENT MANAGEMENT APIs
# =====================================

# Register a new patient
@app.post("/patients/", response_model=schemas.PatientResponse)
def create_patient(
    patient: schemas.PatientCreate,
    db: Session = Depends(get_db),
    current_user=Depends(
        require_roles("Admin", "Receptionist")
    )
):
    existing_patient = db.query(models.Patient).filter(
        models.Patient.phone == patient.phone
    ).first()

    if existing_patient:
        raise HTTPException(
            status_code=409,
            detail="Phone number already registered"
        )

    new_patient = models.Patient(
        full_name=patient.full_name,
        age=patient.age,
        gender=patient.gender,
        phone=patient.phone
    )

    db.add(new_patient)
    db.commit()
    db.refresh(new_patient)

    return new_patient


# Get all patients

@app.get(
    "/patients/",
    response_model=list[schemas.PatientResponse]
)
def get_patients(
    db: Session = Depends(get_db),
    current_user=Depends(
        require_roles("Admin", "Receptionist", "Doctor")
    )
):
    # Admin and Receptionist can see all patients
    if current_user.role in ["Admin", "Receptionist"]:
        return db.query(models.Patient).all()

    # Find the doctor's profile linked to the logged-in account
    doctor = db.query(models.Doctor).filter(
        models.Doctor.user_id == current_user.id
    ).first()

    if not doctor:
        raise HTTPException(
            status_code=404,
            detail="Doctor profile not found"
        )

    # Return only patients who have appointments with this doctor
    patients = (
        db.query(models.Patient)
        .join(
            models.Appointment,
            models.Patient.id == models.Appointment.patient_id
        )
        .filter(models.Appointment.doctor_id == doctor.id)
        .distinct()
        .all()
    )

    return patients


# Get patient by ID

@app.get(
    "/patients/{patient_id}",
    response_model=schemas.PatientResponse
)
def get_patient(
    patient_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(
        require_roles("Admin", "Receptionist", "Doctor")
    )
):
    patient = db.query(models.Patient).filter(
        models.Patient.id == patient_id
    ).first()

    if not patient:
        raise HTTPException(
            status_code=404,
            detail="Patient not found"
        )

    # Admin and Receptionist can view all patient profiles
    if current_user.role in ["Admin", "Receptionist"]:
        return patient

    # Find the logged-in doctor's profile
    doctor = db.query(models.Doctor).filter(
        models.Doctor.user_id == current_user.id
    ).first()

    if not doctor:
        raise HTTPException(
            status_code=404,
            detail="Doctor profile not found"
        )

    # Check whether this patient has an appointment with this doctor
    appointment = db.query(models.Appointment).filter(
        models.Appointment.patient_id == patient_id,
        models.Appointment.doctor_id == doctor.id
    ).first()

    if not appointment:
        raise HTTPException(
            status_code=404,
            detail="Patient not found"
        )

    return patient


# Update patient details
@app.put(
    "/patients/{patient_id}",
    response_model=schemas.PatientResponse
)
def update_patient(
    patient_id: int,
    patient_data: schemas.PatientUpdate,
    db: Session = Depends(get_db),
    current_user=Depends(
        require_roles("Admin", "Receptionist")
    )
):
    patient = db.query(models.Patient).filter(
        models.Patient.id == patient_id
    ).first()

    if not patient:
        raise HTTPException(
            status_code=404,
            detail="Patient not found"
        )

    update_data = patient_data.model_dump(
        exclude_unset=True
    )

    if "phone" in update_data:
        existing = db.query(models.Patient).filter(
            models.Patient.phone == update_data["phone"],
            models.Patient.id != patient_id
        ).first()

        if existing:
            raise HTTPException(
                status_code=409,
                detail="Phone number already registered"
            )

    for key, value in update_data.items():
        setattr(patient, key, value)

    db.commit()
    db.refresh(patient)

    return patient


# Delete patient - Admin only
@app.delete("/patients/{patient_id}")
def delete_patient(
    patient_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(
        require_roles("Admin")
    )
):
    patient = db.query(models.Patient).filter(
        models.Patient.id == patient_id
    ).first()

    if not patient:
        raise HTTPException(
            status_code=404,
            detail="Patient not found"
        )

    db.delete(patient)
    db.commit()

    return {
        "message": "Patient deleted successfully",
        "patient_id": patient_id
    }


# =====================================
# DOCTOR MANAGEMENT APIs
# =====================================

# Register a new doctor - Admin only
@app.post(
    "/doctors/",
    response_model=schemas.DoctorResponse
)
def create_doctor(
    doctor: schemas.DoctorCreate,
    db: Session = Depends(get_db),
    current_user=Depends(
        require_roles("Admin")
    )
):
    existing_doctor = db.query(models.Doctor).filter(
        (models.Doctor.phone == doctor.phone) |
        (models.Doctor.email == doctor.email)
    ).first()

    if existing_doctor:
        raise HTTPException(
            status_code=409,
            detail="Doctor phone or email already registered"
        )

    new_doctor = models.Doctor(
        full_name=doctor.full_name,
        specialization=doctor.specialization,
        qualification=doctor.qualification,
        experience=doctor.experience,
        phone=doctor.phone,
        email=doctor.email
    )

    db.add(new_doctor)
    db.commit()
    db.refresh(new_doctor)

    return new_doctor


# Get all doctors
@app.get(
    "/doctors/",
    response_model=list[schemas.DoctorResponse]
)
def get_doctors(
    db: Session = Depends(get_db),
    current_user=Depends(
        require_roles("Admin", "Receptionist")
    )
):
    return db.query(models.Doctor).all()


# Get doctor by ID
@app.get(
    "/doctors/{doctor_id}",
    response_model=schemas.DoctorResponse
)
def get_doctor(
    doctor_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(
        require_roles("Admin", "Receptionist")
    )
):
    doctor = db.query(models.Doctor).filter(
        models.Doctor.id == doctor_id
    ).first()

    if not doctor:
        raise HTTPException(
            status_code=404,
            detail="Doctor not found"
        )

    return doctor


# Update doctor details - Admin only
@app.put(
    "/doctors/{doctor_id}",
    response_model=schemas.DoctorResponse
)
def update_doctor(
    doctor_id: int,
    doctor_data: schemas.DoctorUpdate,
    db: Session = Depends(get_db),
    current_user=Depends(
        require_roles("Admin")
    )
):
    doctor = db.query(models.Doctor).filter(
        models.Doctor.id == doctor_id
    ).first()

    if not doctor:
        raise HTTPException(
            status_code=404,
            detail="Doctor not found"
        )

    update_data = doctor_data.model_dump(
        exclude_unset=True
    )

    if "phone" in update_data:
        existing = db.query(models.Doctor).filter(
            models.Doctor.phone == update_data["phone"],
            models.Doctor.id != doctor_id
        ).first()

        if existing:
            raise HTTPException(
                status_code=409,
                detail="Phone number already registered"
            )

    if "email" in update_data:
        existing = db.query(models.Doctor).filter(
            models.Doctor.email == update_data["email"],
            models.Doctor.id != doctor_id
        ).first()

        if existing:
            raise HTTPException(
                status_code=409,
                detail="Email already registered"
            )

    for key, value in update_data.items():
        setattr(doctor, key, value)

    db.commit()
    db.refresh(doctor)

    return doctor


# Delete doctor - Admin only
# Delete doctor - Admin only
@app.delete("/doctors/{doctor_id}")
def delete_doctor(
    doctor_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(
        require_roles("Admin")
    )
):
    doctor = db.query(models.Doctor).filter(
        models.Doctor.id == doctor_id
    ).first()

    if not doctor:
        raise HTTPException(
            status_code=404,
            detail="Doctor not found"
        )

    # Check for linked appointments
    linked_appointment = db.query(models.Appointment).filter(
        models.Appointment.doctor_id == doctor_id
    ).first()

    if linked_appointment:
        raise HTTPException(
            status_code=409,
            detail="Cannot delete this doctor because appointments are linked to this doctor."
        )

    # Check for linked clinical records
    linked_record = db.query(models.ClinicalRecord).filter(
        models.ClinicalRecord.doctor_id == doctor_id
    ).first()

    if linked_record:
        raise HTTPException(
            status_code=409,
            detail="Cannot delete this doctor because clinical records are linked to this doctor."
        )

    try:
        db.delete(doctor)
        db.commit()

    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Cannot delete this doctor because other records are linked to this doctor."
        )

    return {
        "message": "Doctor deleted successfully",
        "doctor_id": doctor_id
    }


# =====================================
# APPOINTMENT MANAGEMENT APIs
# =====================================

# Book a new appointment
@app.post(
    "/appointments/",
    response_model=schemas.AppointmentResponse
)
def create_appointment(
    appointment: schemas.AppointmentCreate,
    db: Session = Depends(get_db),
    current_user=Depends(
        require_roles("Admin", "Receptionist")
    )
):
    # Serialize booking changes in PostgreSQL
    lock_appointment_booking(db)

    patient = db.query(models.Patient).filter(
        models.Patient.id == appointment.patient_id
    ).first()

    if not patient:
        raise HTTPException(
            status_code=404,
            detail="Patient not found"
        )

    # Check whether the selected doctor exists
    doctor = db.query(models.Doctor).filter(
        models.Doctor.id == appointment.doctor_id
    ).first()

    if not doctor:
        raise HTTPException(
            status_code=404,
            detail="Doctor not found"
        )

    # Validate and normalize appointment time to IST
    normalized_date = validate_appointment_datetime(
        appointment.appointment_date
    )

    existing_appointment = db.query(
        models.Appointment
    ).filter(
        models.Appointment.doctor_id == appointment.doctor_id,
        models.Appointment.appointment_date
        > normalized_date - timedelta(minutes=30),
        models.Appointment.appointment_date
        < normalized_date + timedelta(minutes=30),
        models.Appointment.status == "Scheduled"
    ).first()

    if existing_appointment:
        raise HTTPException(
            status_code=409,
            detail=(
                "Doctor already has an appointment "
                "within this time slot"
            )
        )


    new_appointment = models.Appointment(
        patient_id=appointment.patient_id,
        doctor_id=appointment.doctor_id,
        appointment_date=normalized_date,
        reason=appointment.reason
    )

    db.add(new_appointment)
    db.commit()
    db.refresh(new_appointment)

    return new_appointment


# Get appointments based on user role
@app.get(
    "/appointments/",
    response_model=list[schemas.AppointmentResponse]
)
def get_appointments(
    appointment_date: date | None = None,
    doctor_id: int | None = Query(default=None, gt=0),
    patient_id: int | None = Query(default=None, gt=0),
    status: Literal["Scheduled", "Cancelled", "Completed"] | None = None,
    db: Session = Depends(get_db),
    current_user=Depends(
        require_roles("Admin", "Receptionist", "Doctor")
    )
):
    query = db.query(models.Appointment)

    if current_user.role == "Doctor":
        doctor = db.query(models.Doctor).filter(
            models.Doctor.user_id == current_user.id
        ).first()

        if not doctor:
            raise HTTPException(
                status_code=404,
                detail="Doctor profile not linked to this account"
            )

        query = query.filter(
            models.Appointment.doctor_id == doctor.id
        )

    # Filter appointments by doctor
    if doctor_id is not None:
        query = query.filter(
            models.Appointment.doctor_id == doctor_id
        )

    # Filter appointments by patient
    if patient_id is not None:
        query = query.filter(
            models.Appointment.patient_id == patient_id
        )

    # Filter appointments by status
    if status is not None:
        query = query.filter(
            models.Appointment.status == status
        )

    # Filter appointments by date (Indian timezone)
    if appointment_date is not None:
        start_date = datetime.combine(
            appointment_date,
            time.min,
            tzinfo=INDIA_TZ
        )

        end_date = start_date + timedelta(days=1)

        query = query.filter(
            models.Appointment.appointment_date >= start_date,
            models.Appointment.appointment_date < end_date
        )

    return query.all()


# Get appointment by ID
@app.get(
    "/appointments/{appointment_id}",
    response_model=schemas.AppointmentResponse
)
def get_appointment(
    appointment_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(
        require_roles("Admin", "Receptionist", "Doctor")
    )
):
    appointment = db.query(
        models.Appointment
    ).filter(
        models.Appointment.id == appointment_id
    ).first()

    if not appointment:
        raise HTTPException(
            status_code=404,
            detail="Appointment not found"
        )

    if current_user.role == "Doctor":
        doctor = db.query(models.Doctor).filter(
            models.Doctor.user_id == current_user.id
        ).first()

        if not doctor:
            raise HTTPException(
                status_code=404,
                detail="Doctor profile not linked"
            )

        if appointment.doctor_id != doctor.id:
            raise HTTPException(
                status_code=404,
                detail="Appointment not found"
            )

    return appointment


# Update appointment
@app.put(
    "/appointments/{appointment_id}",
    response_model=schemas.AppointmentResponse
)
def update_appointment(
    appointment_id: int,
    appointment_data: schemas.AppointmentUpdate,
    db: Session = Depends(get_db),
    current_user=Depends(
        require_roles("Admin", "Receptionist", "Doctor")
    )
):

    # Serialize appointment updates in PostgreSQL
    lock_appointment_booking(db)

    # Read appointment after acquiring the advisory lock.
    appointment = db.query(
        models.Appointment
    ).filter(
        models.Appointment.id == appointment_id
    ).first()

    if not appointment:
        raise HTTPException(
            status_code=404,
            detail="Appointment not found"
        )

    # Doctors can update only their own appointments
    if current_user.role == "Doctor":
        doctor = db.query(models.Doctor).filter(
            models.Doctor.user_id == current_user.id
        ).first()

        if not doctor:
            raise HTTPException(
                status_code=404,
                detail="Doctor profile not linked"
            )

        if appointment.doctor_id != doctor.id:
            raise HTTPException(
                status_code=404,
                detail="Appointment not found"
            )

    update_data = appointment_data.model_dump(
        exclude_unset=True
    )


    # Prevent modifications to finalized appointments
    if appointment.status in ("Completed", "Cancelled"):
        if update_data:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"Cannot modify a {appointment.status} "
                    "appointment"
                )
            )

    # Reject explicit null values for required appointment fields
    required_fields = (
        "patient_id",
        "doctor_id",
        "appointment_date",
        "status"
    )

    for field in required_fields:
        if field in update_data and update_data[field] is None:
            raise HTTPException(
                status_code=422,
                detail=f"{field} cannot be null"
            )

    # Doctors cannot reassign appointments to another doctor
    if (
        current_user.role == "Doctor"
        and "doctor_id" in update_data
        and update_data["doctor_id"] != appointment.doctor_id
    ):
        raise HTTPException(
            status_code=403,
            detail="Doctors cannot reassign appointments"
        )

    # Only Admin and Receptionist can cancel appointments
    if (
        current_user.role == "Doctor"
        and update_data.get("status") == "Cancelled"
    ):
        raise HTTPException(
            status_code=403,
            detail="Doctors cannot cancel appointments"
        )

    # Doctors cannot change the patient assigned to an appointment
    if (
        current_user.role == "Doctor"
        and "patient_id" in update_data
        and update_data["patient_id"] != appointment.patient_id
    ):
        raise HTTPException(
            status_code=403,
            detail="Doctors cannot reassign appointment patients"
        )

    if "patient_id" in update_data:
        patient = db.query(models.Patient).filter(
            models.Patient.id == update_data["patient_id"]
        ).first()

        if not patient:
            raise HTTPException(
                status_code=404,
                detail="Patient not found"
            )

    if "doctor_id" in update_data:
        doctor_exists = db.query(models.Doctor).filter(
            models.Doctor.id == update_data["doctor_id"]
        ).first()

        if not doctor_exists:
            raise HTTPException(
                status_code=404,
                detail="Doctor not found"
            )

    new_doctor_id = update_data.get(
        "doctor_id", appointment.doctor_id
    )

    new_date = update_data.get(
        "appointment_date", appointment.appointment_date
    )

    if (
        "appointment_date" in update_data
        or (
            "status" in update_data
            and update_data["status"] == "Scheduled"
        )
    ):
        new_date = validate_appointment_datetime(new_date)

        # Save normalized IST datetime when rescheduling
        if "appointment_date" in update_data:
            update_data["appointment_date"] = new_date


    if (
        "doctor_id" in update_data
        or "appointment_date" in update_data
        or (
            "status" in update_data
            and update_data["status"] == "Scheduled"
        )
    ):
        conflict = db.query(
            models.Appointment
        ).filter(
            models.Appointment.doctor_id == new_doctor_id,
            models.Appointment.appointment_date
            > new_date - timedelta(minutes=30),
            models.Appointment.appointment_date
            < new_date + timedelta(minutes=30),
            models.Appointment.status == "Scheduled",
            models.Appointment.id != appointment_id
        ).first()

        if conflict:
            raise HTTPException(
                status_code=409,
                detail=(
                    "Doctor already has an appointment "
                    "within this time slot"
                )
            )


    for key, value in update_data.items():
        setattr(appointment, key, value)

    db.commit()
    db.refresh(appointment)

    return appointment


# Delete appointment
@app.delete("/appointments/{appointment_id}")
def delete_appointment(
    appointment_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(
        require_roles("Admin", "Receptionist")
    )
):

    # Serialize appointment deletion with other booking changes
    lock_appointment_booking(db)

    appointment = db.query(
        models.Appointment
    ).filter(
        models.Appointment.id == appointment_id
    ).first()

    if not appointment:
        raise HTTPException(
            status_code=404,
            detail="Appointment not found"
        )

    # Prevent deletion of finalized appointments
    if appointment.status in ("Completed", "Cancelled"):
        raise HTTPException(
            status_code=400,
            detail=(
                f"Cannot delete a {appointment.status} "
                "appointment"
            )
        )

    db.delete(appointment)
    db.commit()

    return {
        "message": "Appointment deleted successfully",
        "appointment_id": appointment_id
    }


# =====================================
# CLINICAL RECORD MANAGEMENT APIs
# ADMIN AND DOCTOR ACCESS
# =====================================


# Create a clinical record
@app.post(
    "/clinical-records/",
    response_model=schemas.ClinicalRecordResponse
)
def create_clinical_record(
    record: schemas.ClinicalRecordCreate,
    db: Session = Depends(get_db),
    current_user=Depends(
        require_roles("Admin", "Doctor")
    )
):
    patient = db.query(models.Patient).filter(
        models.Patient.id == record.patient_id
    ).first()

    if not patient:
        raise HTTPException(
            status_code=404,
            detail="Patient not found"
        )

    doctor = db.query(models.Doctor).filter(
        models.Doctor.id == record.doctor_id
    ).first()

    if not doctor:
        raise HTTPException(
            status_code=404,
            detail="Doctor not found"
        )

    # Verify Doctor account ownership
    if current_user.role == "Doctor":
        if doctor.user_id != current_user.id:
            raise HTTPException(
                status_code=404,
                detail="Doctor profile not found"
            )

    appointment = db.query(models.Appointment).filter(
        models.Appointment.id == record.appointment_id
    ).first()

    if not appointment:
        raise HTTPException(
            status_code=404,
            detail="Appointment not found"
        )

    if (
        appointment.patient_id != record.patient_id
        or appointment.doctor_id != record.doctor_id
    ):
        raise HTTPException(
            status_code=400,
            detail="Appointment does not match patient and doctor"
        )

    if appointment.status == "Cancelled":
        raise HTTPException(
            status_code=400,
            detail="Cannot create a record for a cancelled appointment"
        )

    existing_record = db.query(
        models.ClinicalRecord
    ).filter(
        models.ClinicalRecord.appointment_id
        == record.appointment_id
    ).first()

    if existing_record:
        raise HTTPException(
            status_code=409,
            detail="Clinical record already exists"
        )

    new_record = models.ClinicalRecord(
        patient_id=record.patient_id,
        doctor_id=record.doctor_id,
        appointment_id=record.appointment_id,
        symptoms=record.symptoms,
        diagnosis=record.diagnosis,
        clinical_notes=record.clinical_notes,
        treatment_plan=record.treatment_plan
    )

    try:
        db.add(new_record)
        db.commit()
        db.refresh(new_record)
    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Could not create clinical record"
        )

    return new_record


# Get all clinical records
@app.get(
    "/clinical-records/",
    response_model=list[schemas.ClinicalRecordResponse]
)
def get_clinical_records(
    db: Session = Depends(get_db),
    current_user=Depends(
        require_roles("Admin", "Doctor")
    )
):
    query = db.query(models.ClinicalRecord)

    # Doctors can see only their own clinical records
    if current_user.role == "Doctor":
        doctor = db.query(models.Doctor).filter(
            models.Doctor.user_id == current_user.id
        ).first()

        if not doctor:
            raise HTTPException(
                status_code=404,
                detail="Doctor profile not found"
            )

        query = query.filter(
            models.ClinicalRecord.doctor_id == doctor.id
        )

    return query.order_by(
        models.ClinicalRecord.created_at.desc()
    ).all()


# Get clinical record by ID
@app.get(
    "/clinical-records/{record_id}",
    response_model=schemas.ClinicalRecordResponse
)
def get_clinical_record(
    record_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(
        require_roles("Admin", "Doctor")
    )
):
    record = db.query(
        models.ClinicalRecord
    ).filter(
        models.ClinicalRecord.id == record_id
    ).first()

    if not record:
        raise HTTPException(
            status_code=404,
            detail="Clinical record not found"
        )

    # Doctors can view only their own clinical records
    if current_user.role == "Doctor":
        doctor = db.query(models.Doctor).filter(
            models.Doctor.user_id == current_user.id
        ).first()

        if not doctor:
            raise HTTPException(
                status_code=404,
                detail="Doctor profile not found"
            )

        if record.doctor_id != doctor.id:
            raise HTTPException(
                status_code=404,
                detail="Clinical record not found"
            )

    return record


# =====================================
# MEDICAL HISTORY MANAGEMENT APIs
# TEMPORARILY ADMIN ONLY
# =====================================

# Add medical history for a patient
@app.post(
    "/medical-history/",
    response_model=schemas.MedicalHistoryResponse
)
def create_medical_history(
    history: schemas.MedicalHistoryCreate,
    db: Session = Depends(get_db),
    current_user=Depends(
        require_roles("Admin")
    )
):
    patient = db.query(models.Patient).filter(
        models.Patient.id == history.patient_id
    ).first()

    if not patient:
        raise HTTPException(
            status_code=404,
            detail="Patient not found"
        )

    new_history = models.MedicalHistory(
        patient_id=history.patient_id,
        category=history.category,
        description=history.description
    )

    db.add(new_history)
    db.commit()
    db.refresh(new_history)

    return new_history


# Get medical history for a patient
@app.get(
    "/medical-history/patient/{patient_id}",
    response_model=list[schemas.MedicalHistoryResponse]
)
def get_patient_medical_history(
    patient_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(
        require_roles("Admin", "Doctor")
    )
):
    patient = db.query(models.Patient).filter(
        models.Patient.id == patient_id
    ).first()

    if not patient:
        raise HTTPException(
            status_code=404,
            detail="Patient not found"
        )

    # Admin can view all patients' medical history
    if current_user.role == "Doctor":

        # Find the doctor's linked profile
        doctor = db.query(models.Doctor).filter(
            models.Doctor.user_id == current_user.id
        ).first()

        if not doctor:
            raise HTTPException(
                status_code=404,
                detail="Doctor profile not found"
            )

        # Check whether the patient has an appointment with this doctor
        appointment = db.query(models.Appointment).filter(
            models.Appointment.patient_id == patient_id,
            models.Appointment.doctor_id == doctor.id
        ).first()

        if not appointment:
            raise HTTPException(
                status_code=404,
                detail="Patient not found"
            )

    history = db.query(
        models.MedicalHistory
    ).filter(
        models.MedicalHistory.patient_id == patient_id
    ).order_by(
        models.MedicalHistory.recorded_at.desc()
    ).all()

    return history


# Delete medical history entry - Admin only
@app.delete("/medical-history/{history_id}")
def delete_medical_history(
    history_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(
        require_roles("Admin")
    )
):
    history = db.query(
        models.MedicalHistory
    ).filter(
        models.MedicalHistory.id == history_id
    ).first()

    if not history:
        raise HTTPException(
            status_code=404,
            detail="Medical history entry not found"
        )

    db.delete(history)
    db.commit()

    return {
        "message": "Medical history entry deleted successfully",
        "history_id": history_id
    }
