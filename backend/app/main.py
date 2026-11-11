
from fastapi import FastAPI, Depends, HTTPException
from sqlalchemy.orm import Session

from backend.app.database import (
    Base,
    engine,
    get_db
)
from backend.app import models, schemas

app = FastAPI(
    title="Smart OPD Platform",
    description=(
        "AI-Powered Clinical Summaries, "
        "Smart OCR and Emergency Triage"
    ),
    version="1.0.0"
)

# Create database tables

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


# Register a new patient
@app.post("/patients/", response_model=schemas.PatientResponse)
def create_patient(
    patient: schemas.PatientCreate,
    db: Session = Depends(get_db)
):
    existing_patient = (
        db.query(models.Patient)
        .filter(models.Patient.phone == patient.phone)
        .first()
    )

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
@app.get("/patients/", response_model=list[schemas.PatientResponse])
def get_patients(db: Session = Depends(get_db)):
    return db.query(models.Patient).all()


# Get patient by ID
@app.get("/patients/{patient_id}", response_model=schemas.PatientResponse)
def get_patient(
    patient_id: int,
    db: Session = Depends(get_db)
):
    patient = db.query(models.Patient).filter(
        models.Patient.id == patient_id
    ).first()

    if not patient:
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
    db: Session = Depends(get_db)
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


# Delete patient
@app.delete("/patients/{patient_id}")
def delete_patient(
    patient_id: int,
    db: Session = Depends(get_db)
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

# Register a new doctor
@app.post(
    "/doctors/",
    response_model=schemas.DoctorResponse
)
def create_doctor(
    doctor: schemas.DoctorCreate,
    db: Session = Depends(get_db)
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
def get_doctors(db: Session = Depends(get_db)):
    return db.query(models.Doctor).all()


# Get doctor by ID
@app.get(
    "/doctors/{doctor_id}",
    response_model=schemas.DoctorResponse
)
def get_doctor(
    doctor_id: int,
    db: Session = Depends(get_db)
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


# Update doctor details
@app.put(
    "/doctors/{doctor_id}",
    response_model=schemas.DoctorResponse
)
def update_doctor(
    doctor_id: int,
    doctor_data: schemas.DoctorUpdate,
    db: Session = Depends(get_db)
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


# Delete doctor
@app.delete("/doctors/{doctor_id}")
def delete_doctor(
    doctor_id: int,
    db: Session = Depends(get_db)
):
    doctor = db.query(models.Doctor).filter(
        models.Doctor.id == doctor_id
    ).first()

    if not doctor:
        raise HTTPException(
            status_code=404,
            detail="Doctor not found"
        )

    db.delete(doctor)
    db.commit()

    return {
        "message": "Doctor deleted successfully",
        "doctor_id": doctor_id
    }


# ==============================
# APPOINTMENT MANAGEMENT
# ==============================

# Book a new appointment
@app.post(
    "/appointments/",
    response_model=schemas.AppointmentResponse
)
def create_appointment(
    appointment: schemas.AppointmentCreate,
    db: Session = Depends(get_db)
):
    # Check whether patient exists
    patient = db.query(models.Patient).filter(
        models.Patient.id == appointment.patient_id
    ).first()

    if not patient:
        raise HTTPException(
            status_code=404,
            detail="Patient not found"
        )

    # Check whether doctor exists
    doctor = db.query(models.Doctor).filter(
        models.Doctor.id == appointment.doctor_id
    ).first()

    if not doctor:
        raise HTTPException(
            status_code=404,
            detail="Doctor not found"
        )

    # Prevent double booking
    existing_appointment = db.query(
        models.Appointment
    ).filter(
        models.Appointment.doctor_id == appointment.doctor_id,
        models.Appointment.appointment_date
        == appointment.appointment_date,
        models.Appointment.status == "Scheduled"
    ).first()

    if existing_appointment:
        raise HTTPException(
            status_code=409,
            detail="Doctor already has an appointment at this time"
        )

    new_appointment = models.Appointment(
        patient_id=appointment.patient_id,
        doctor_id=appointment.doctor_id,
        appointment_date=appointment.appointment_date,
        reason=appointment.reason
    )

    db.add(new_appointment)
    db.commit()
    db.refresh(new_appointment)

    return new_appointment


# Get all appointments
@app.get(
    "/appointments/",
    response_model=list[schemas.AppointmentResponse]
)
def get_appointments(
    db: Session = Depends(get_db)
):
    return db.query(models.Appointment).all()


# Get appointment by ID
@app.get(
    "/appointments/{appointment_id}",
    response_model=schemas.AppointmentResponse
)
def get_appointment(
    appointment_id: int,
    db: Session = Depends(get_db)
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

    return appointment


# Update appointment
@app.put(
    "/appointments/{appointment_id}",
    response_model=schemas.AppointmentResponse
)
def update_appointment(
    appointment_id: int,
    appointment_data: schemas.AppointmentUpdate,
    db: Session = Depends(get_db)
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

    update_data = appointment_data.model_dump(
        exclude_unset=True
    )

    # Validate patient if being changed
    if "patient_id" in update_data:
        patient = db.query(models.Patient).filter(
            models.Patient.id == update_data["patient_id"]
        ).first()

        if not patient:
            raise HTTPException(
                status_code=404,
                detail="Patient not found"
            )

    # Validate doctor if being changed
    if "doctor_id" in update_data:
        doctor = db.query(models.Doctor).filter(
            models.Doctor.id == update_data["doctor_id"]
        ).first()

        if not doctor:
            raise HTTPException(
                status_code=404,
                detail="Doctor not found"
            )

    # Check for double booking after update
    new_doctor_id = update_data.get(
        "doctor_id", appointment.doctor_id
    )

    new_date = update_data.get(
        "appointment_date", appointment.appointment_date
    )

    if (
        "doctor_id" in update_data
        or "appointment_date" in update_data
    ):
        conflict = db.query(models.Appointment).filter(
            models.Appointment.doctor_id == new_doctor_id,
            models.Appointment.appointment_date == new_date,
            models.Appointment.status == "Scheduled",
            models.Appointment.id != appointment_id
        ).first()

        if conflict:
            raise HTTPException(
                status_code=409,
                detail="Doctor already has an appointment at this time"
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
    db: Session = Depends(get_db)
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

    db.delete(appointment)
    db.commit()

    return {
        "message": "Appointment deleted successfully",
        "appointment_id": appointment_id
    }


# ==========================================
# CLINICAL RECORD MANAGEMENT APIs
# ==========================================

# Create a clinical record
@app.post(
    "/clinical-records/",
    response_model=schemas.ClinicalRecordResponse
)
def create_clinical_record(
    record: schemas.ClinicalRecordCreate,
    db: Session = Depends(get_db)
):
    # Check whether patient exists
    patient = db.query(models.Patient).filter(
        models.Patient.id == record.patient_id
    ).first()

    if not patient:
        raise HTTPException(
            status_code=404,
            detail="Patient not found"
        )

    # Check whether doctor exists
    doctor = db.query(models.Doctor).filter(
        models.Doctor.id == record.doctor_id
    ).first()

    if not doctor:
        raise HTTPException(
            status_code=404,
            detail="Doctor not found"
        )

    # Check whether appointment exists
    appointment = db.query(models.Appointment).filter(
        models.Appointment.id == record.appointment_id
    ).first()

    if not appointment:
        raise HTTPException(
            status_code=404,
            detail="Appointment not found"
        )

    # Verify appointment belongs to patient and doctor
    if (
        appointment.patient_id != record.patient_id
        or appointment.doctor_id != record.doctor_id
    ):
        raise HTTPException(
            status_code=400,
            detail="Appointment does not match the selected patient and doctor"
        )

    # Prevent records for cancelled appointments
    if appointment.status == "Cancelled":
        raise HTTPException(
            status_code=400,
            detail="Cannot create a clinical record for a cancelled appointment"
        )

    # Prevent duplicate clinical records
    existing_record = db.query(
        models.ClinicalRecord
    ).filter(
        models.ClinicalRecord.appointment_id == record.appointment_id
    ).first()

    if existing_record:
        raise HTTPException(
            status_code=409,
            detail="Clinical record already exists for this appointment"
        )

    # Create clinical record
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
    db: Session = Depends(get_db)
):
    return db.query(models.ClinicalRecord).order_by(
        models.ClinicalRecord.created_at.desc()
    ).all()


# Get clinical record by ID
@app.get(
    "/clinical-records/{record_id}",
    response_model=schemas.ClinicalRecordResponse
)
def get_clinical_record(
    record_id: int,
    db: Session = Depends(get_db)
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

    return record


# ==========================================
# MEDICAL HISTORY MANAGEMENT APIs
# ==========================================

# Add medical history for a patient
@app.post(
    "/medical-history/",
    response_model=schemas.MedicalHistoryResponse
)
def create_medical_history(
    history: schemas.MedicalHistoryCreate,
    db: Session = Depends(get_db)
):
    # Check whether patient exists
    patient = db.query(models.Patient).filter(
        models.Patient.id == history.patient_id
    ).first()

    if not patient:
        raise HTTPException(
            status_code=404,
            detail="Patient not found"
        )

    # Create medical history entry
    new_history = models.MedicalHistory(
        patient_id=history.patient_id,
        category=history.category,
        description=history.description
    )

    db.add(new_history)
    db.commit()
    db.refresh(new_history)

    return new_history


# Get all medical history entries for a patient
@app.get(
    "/medical-history/patient/{patient_id}",
    response_model=list[schemas.MedicalHistoryResponse]
)
def get_patient_medical_history(
    patient_id: int,
    db: Session = Depends(get_db)
):
    # Check whether patient exists
    patient = db.query(models.Patient).filter(
        models.Patient.id == patient_id
    ).first()

    if not patient:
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


# Delete a medical history entry
@app.delete("/medical-history/{history_id}")
def delete_medical_history(
    history_id: int,
    db: Session = Depends(get_db)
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
