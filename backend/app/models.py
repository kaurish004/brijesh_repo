
from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
)
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from backend.app.database import Base


# Patient database model
class Patient(Base):
    __tablename__ = "patients"

    id = Column(Integer, primary_key=True, index=True)

    full_name = Column(String(150), nullable=False)

    age = Column(Integer, nullable=False)

    gender = Column(String(20), nullable=False)

    phone = Column(String(15), unique=True, nullable=False)

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now()
    )


# Doctor database model
class Doctor(Base):
    __tablename__ = "doctors"

    id = Column(Integer, primary_key=True, index=True)

    user_id = Column(
        Integer,
        ForeignKey("users.id"),
        unique=True,
        nullable=True
    )

    full_name = Column(String(150), nullable=False)

    specialization = Column(String(100), nullable=False)

    qualification = Column(String(150), nullable=False)

    experience = Column(Integer, nullable=False)

    phone = Column(String(15), unique=True, nullable=False)

    email = Column(String(255), unique=True, nullable=False)

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now()
    )


# Appointment database model
class Appointment(Base):
    __tablename__ = "appointments"

    id = Column(Integer, primary_key=True, index=True)

    patient_id = Column(
        Integer,
        ForeignKey("patients.id"),
        nullable=False
    )

    doctor_id = Column(
        Integer,
        ForeignKey("doctors.id"),
        nullable=False
    )

    appointment_date = Column(
        DateTime(timezone=True),
        nullable=False
    )

    reason = Column(String(500), nullable=True)

    status = Column(
        String(20),
        default="Scheduled",
        nullable=False
    )

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now()
    )


# Clinical Record database model
class ClinicalRecord(Base):
    __tablename__ = "clinical_records"

    id = Column(Integer, primary_key=True, index=True)

    patient_id = Column(
        Integer,
        ForeignKey("patients.id"),
        nullable=False
    )

    doctor_id = Column(
        Integer,
        ForeignKey("doctors.id"),
        nullable=False
    )

    appointment_id = Column(
        Integer,
        ForeignKey("appointments.id"),
        unique=True,
        nullable=False
    )

    symptoms = Column(String(1000), nullable=False)

    diagnosis = Column(String(1000), nullable=True)

    clinical_notes = Column(String(3000), nullable=True)

    treatment_plan = Column(String(3000), nullable=True)

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now()
    )


# Medical History database model
class MedicalHistory(Base):
    __tablename__ = "medical_history"

    id = Column(Integer, primary_key=True, index=True)

    patient_id = Column(
        Integer,
        ForeignKey("patients.id"),
        nullable=False
    )

    category = Column(
        String(50),
        nullable=False
    )

    description = Column(
        String(2000),
        nullable=False
    )

    recorded_at = Column(
        DateTime(timezone=True),
        server_default=func.now()
    )


# User database model
class User(Base):
    __tablename__ = "users"

    __table_args__ = (
        CheckConstraint(
            "role IN ('Admin', 'Receptionist', 'Doctor')",
            name="check_valid_user_role"
        ),
    )

    id = Column(Integer, primary_key=True, index=True)

    name = Column(String(150), nullable=False)

    email = Column(
        String(255),
        unique=True,
        nullable=False,
        index=True
    )

    password_hash = Column(String(255), nullable=False)

    role = Column(String(20), nullable=False)

    is_active = Column(Boolean, default=True, nullable=False)

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now()
    )


# ==========================================
# PATIENT VITALS
# ==========================================

class PatientVital(Base):
    __tablename__ = "patient_vitals"

    id = Column(Integer, primary_key=True, index=True)

    patient_id = Column(
        Integer,
        ForeignKey("patients.id"),
        nullable=False,
        index=True
    )

    clinical_record_id = Column(
        Integer,
        ForeignKey("clinical_records.id"),
        nullable=True
    )

    systolic_bp = Column(Integer, nullable=True)
    diastolic_bp = Column(Integer, nullable=True)
    pulse = Column(Integer, nullable=True)
    temperature = Column(Numeric(4, 1), nullable=True)
    spo2 = Column(Numeric(5, 2), nullable=True)
    weight = Column(Numeric(6, 2), nullable=True)
    height = Column(Numeric(6, 2), nullable=True)
    respiratory_rate = Column(Integer, nullable=True)

    measured_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False
    )

    recorded_by_doctor_id = Column(
        Integer,
        ForeignKey("doctors.id"),
        nullable=True
    )


# ==========================================
# LAB RESULTS
# ==========================================

class LabResult(Base):
    __tablename__ = "lab_results"

    id = Column(Integer, primary_key=True, index=True)

    patient_id = Column(
        Integer,
        ForeignKey("patients.id"),
        nullable=False,
        index=True
    )

    clinical_record_id = Column(
        Integer,
        ForeignKey("clinical_records.id"),
        nullable=True
    )

    test_name = Column(String(150), nullable=False)
    result_value = Column(String(100), nullable=False)
    unit = Column(String(50), nullable=True)
    reference_range = Column(String(100), nullable=True)

    is_abnormal = Column(Boolean, nullable=True)

    tested_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False
    )


# ==========================================
# PATIENT MEDICATIONS
# ==========================================

class PatientMedication(Base):
    __tablename__ = "patient_medications"

    id = Column(Integer, primary_key=True, index=True)

    patient_id = Column(
        Integer,
        ForeignKey("patients.id"),
        nullable=False,
        index=True
    )

    clinical_record_id = Column(
        Integer,
        ForeignKey("clinical_records.id"),
        nullable=True
    )

    medication_name = Column(String(200), nullable=False)
    dosage = Column(String(100), nullable=True)
    route = Column(String(50), nullable=True)
    frequency = Column(String(150), nullable=True)

    start_date = Column(Date, nullable=True)
    end_date = Column(Date, nullable=True)

    is_active = Column(Boolean, default=True, nullable=False)
    notes = Column(Text, nullable=True)

    prescribed_by_doctor_id = Column(
        Integer,
        ForeignKey("doctors.id"),
        nullable=True
    )

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now()
    )


# ==========================================
# AI CLINICAL SUMMARIES
# ==========================================

class ClinicalSummary(Base):
    __tablename__ = "clinical_summaries"

    __table_args__ = (
        CheckConstraint(
            "status IN ('Draft', 'Approved')",
            name="check_clinical_summary_status"
        ),
    )

    id = Column(Integer, primary_key=True, index=True)

    patient_id = Column(
        Integer,
        ForeignKey("patients.id"),
        nullable=False,
        index=True
    )

    clinical_record_id = Column(
        Integer,
        ForeignKey("clinical_records.id"),
        nullable=False,
        unique=True,
        index=True
    )

    doctor_id = Column(
        Integer,
        ForeignKey("doctors.id"),
        nullable=False
    )

    # Structured SOAP sections
    subjective = Column(Text, nullable=True)
    objective = Column(Text, nullable=True)
    assessment = Column(Text, nullable=True)
    plan = Column(Text, nullable=True)

    # AI generation information
    generated_by_model = Column(String(150), nullable=True)
    generation_status = Column(
        String(30),
        default="Completed",
        nullable=False
    )

    # Draft / doctor approval workflow
    status = Column(
        String(20),
        default="Draft",
        nullable=False
    )

    approved_by_doctor_id = Column(
        Integer,
        ForeignKey("doctors.id"),
        nullable=True
    )

    approved_at = Column(
        DateTime(timezone=True),
        nullable=True
    )

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now()
    )

    updated_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now()
    )


# ==========================================
# CLINICAL SUMMARY ANNOTATIONS
# ==========================================

class SummaryAnnotation(Base):
    __tablename__ = "summary_annotations"

    id = Column(Integer, primary_key=True, index=True)

    summary_id = Column(
        Integer,
        ForeignKey("clinical_summaries.id"),
        nullable=False,
        index=True
    )

    doctor_id = Column(
        Integer,
        ForeignKey("doctors.id"),
        nullable=False
    )

    section = Column(String(30), nullable=False)
    comment = Column(Text, nullable=False)

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now()
    )


# ==========================================
# MULTILINGUAL PATIENT INTAKE
# ==========================================

class PatientIntake(Base):
    __tablename__ = "patient_intakes"

    id = Column(Integer, primary_key=True, index=True)

    patient_id = Column(
        Integer,
        ForeignKey("patients.id"),
        nullable=False,
        index=True
    )

    appointment_id = Column(
        Integer,
        ForeignKey("appointments.id"),
        nullable=False,
        unique=True,
        index=True
    )

    created_by_user_id = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=False
    )

    language = Column(String(10), nullable=False)

    transcript = Column(Text, nullable=False)

    transcript_confirmed = Column(
        Boolean,
        nullable=False,
        default=False
    )

    additional_notes = Column(Text, nullable=True)

    # Use timezone-aware UTC datetime instead of deprecated utcnow().
    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False
    )

    symptoms = relationship(
        "IntakeSymptom",
        back_populates="intake",
        cascade="all, delete-orphan"
    )


# Symptoms associated with patient intake
class IntakeSymptom(Base):
    __tablename__ = "intake_symptoms"

    id = Column(Integer, primary_key=True, index=True)

    intake_id = Column(
        Integer,
        ForeignKey("patient_intakes.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )

    symptom_code = Column(String(80), nullable=False)

    symptom_label = Column(String(150), nullable=False)

    duration_value = Column(Integer, nullable=True)

    duration_unit = Column(String(20), nullable=True)

    notes = Column(Text, nullable=True)

    intake = relationship(
        "PatientIntake",
        back_populates="symptoms"
    )
