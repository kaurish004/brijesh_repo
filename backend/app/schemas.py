from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class PatientCreate(BaseModel):
    full_name: str = Field(min_length=2, max_length=150)
    age: int = Field(ge=0, le=120)
    gender: str
    phone: str = Field(min_length=10, max_length=15)


class PatientResponse(PatientCreate):
    id: int

    model_config = {"from_attributes": True}


class PatientUpdate(BaseModel):
    full_name: str | None = Field(
        default=None,
        min_length=2,
        max_length=150
    )

    age: int | None = Field(
        default=None,
        gt=0,
        le=120
    )

    gender: str | None = None

    phone: str | None = Field(
        default=None,
        min_length=10,
        max_length=15
    )


# Doctor registration schema
class DoctorCreate(BaseModel):
    full_name: str = Field(min_length=2, max_length=150)
    specialization: str = Field(min_length=2, max_length=100)
    qualification: str = Field(min_length=2, max_length=150)
    experience: int = Field(ge=0, le=70)
    phone: str = Field(min_length=10, max_length=15)
    email: str = Field(min_length=5, max_length=255)


# Doctor response schema
class DoctorResponse(DoctorCreate):
    id: int

    model_config = {"from_attributes": True}


# Doctor update schema
class DoctorUpdate(BaseModel):
    full_name: str | None = Field(
        default=None, min_length=2, max_length=150
    )
    specialization: str | None = Field(
        default=None, min_length=2, max_length=100
    )
    qualification: str | None = Field(
        default=None, min_length=2, max_length=150
    )
    experience: int | None = Field(
        default=None, ge=0, le=70
    )
    phone: str | None = Field(
        default=None, min_length=10, max_length=15
    )
    email: str | None = Field(
        default=None, min_length=5, max_length=255
    )


# Appointment creation schema
class AppointmentCreate(BaseModel):
    patient_id: int = Field(gt=0)
    doctor_id: int = Field(gt=0)
    appointment_date: datetime
    reason: str | None = Field(
        default=None,
        max_length=500
    )


# Appointment response schema
class AppointmentResponse(AppointmentCreate):
    id: int
    status: str

    model_config = {"from_attributes": True}


# Appointment update schema
class AppointmentUpdate(BaseModel):
    patient_id: int | None = Field(
        default=None,
        gt=0
    )
    doctor_id: int | None = Field(
        default=None,
        gt=0
    )
    appointment_date: datetime | None = None
    reason: str | None = Field(
        default=None,
        max_length=500
    )
    status: Literal["Scheduled", "Cancelled", "Completed"] | None = None

# ==========================================
# CLINICAL RECORD SCHEMAS
# ==========================================

class ClinicalRecordCreate(BaseModel):
    patient_id: int
    doctor_id: int
    appointment_id: int
    symptoms: str = Field(..., min_length=1, max_length=1000)
    diagnosis: str | None = Field(default=None, max_length=1000)
    clinical_notes: str | None = Field(default=None, max_length=3000)
    treatment_plan: str | None = Field(default=None, max_length=3000)


class ClinicalRecordResponse(BaseModel):
    id: int
    patient_id: int = Field(gt=0)
    doctor_id: int = Field(gt=0)
    appointment_id: int = Field(gt=0)
    symptoms: str
    diagnosis: str | None
    clinical_notes: str | None
    treatment_plan: str | None
    created_at: datetime | None

    model_config = {"from_attributes": True}


# ==========================================
# MEDICAL HISTORY SCHEMAS
# ==========================================

class MedicalHistoryCreate(BaseModel):
    patient_id: int
    category: str = Field(..., min_length=1, max_length=50)
    description: str = Field(..., min_length=1, max_length=2000)


class MedicalHistoryResponse(BaseModel):
    id: int
    patient_id: int = Field(gt=0)
    category: str
    description: str
    recorded_at: datetime | None

    model_config = {"from_attributes": True}


# ==========================================
# USER AUTHENTICATION SCHEMAS
# ==========================================
class UserRegister(BaseModel):
    name: str = Field(min_length=2, max_length=150)

    email: EmailStr

    password: str = Field(min_length=8, max_length=72)

    role: Literal["Admin", "Receptionist", "Doctor"]


class UserLogin(BaseModel):
    email: EmailStr

    password: str = Field(min_length=1, max_length=72)


class UserResponse(BaseModel):
    id: int
    name: str
    email: EmailStr
    role: str
    is_active: bool
    created_at: datetime | None

    model_config = {"from_attributes": True}


# ==========================================
# MULTILINGUAL PATIENT INTAKE SCHEMAS
# ==========================================

class IntakeSymptomCreate(BaseModel):
    symptom_code: str = Field(min_length=1, max_length=80)
    symptom_label: str = Field(min_length=1, max_length=150)

    duration_value: int | None = Field(default=None, gt=0)

    duration_unit: Literal[
        "hours",
        "days",
        "weeks",
        "months"
    ] | None = None

    notes: str | None = Field(default=None, max_length=2000)


class PatientIntakeCreate(BaseModel):
    patient_id: int
    language: Literal["en", "hi", "pa"]

    transcript: str = Field(min_length=1, max_length=10000)

    transcript_confirmed: Literal[True]

    additional_notes: str | None = Field(
        default=None,
        max_length=3000
    )

    symptoms: list[IntakeSymptomCreate] = Field(
        min_length=1,
        max_length=30
    )


class IntakeSymptomResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    symptom_code: str
    symptom_label: str
    duration_value: int | None
    duration_unit: str | None
    notes: str | None


class PatientIntakeResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    patient_id: int
    appointment_id: int
    created_by_user_id: int
    language: str
    transcript: str
    transcript_confirmed: bool
    additional_notes: str | None
    created_at: datetime
    symptoms: list[IntakeSymptomResponse]


# ==========================================
# AI CLINICAL SUMMARY SCHEMAS
# ==========================================

class ClinicalSummaryGenerate(BaseModel):
    clinical_record_id: int = Field(gt=0)


class ClinicalSummaryUpdate(BaseModel):
    subjective: str | None = Field(default=None, max_length=5000)
    objective: str | None = Field(default=None, max_length=5000)
    assessment: str | None = Field(default=None, max_length=5000)
    plan: str | None = Field(default=None, max_length=5000)


class ClinicalSummaryResponse(BaseModel):
    id: int
    patient_id: int
    clinical_record_id: int
    doctor_id: int

    subjective: str | None
    objective: str | None
    assessment: str | None
    plan: str | None

    generated_by_model: str | None
    generation_status: str
    status: Literal["Draft", "Approved"]

    approved_by_doctor_id: int | None
    approved_at: datetime | None

    created_at: datetime | None
    updated_at: datetime | None

    model_config = {"from_attributes": True}


class SummaryAnnotationCreate(BaseModel):
    section: Literal[
        "subjective",
        "objective",
        "assessment",
        "plan"
    ]

    comment: str = Field(min_length=1, max_length=3000)


class SummaryAnnotationResponse(BaseModel):
    id: int
    summary_id: int
    doctor_id: int
    section: str
    comment: str
    created_at: datetime | None

    model_config = {"from_attributes": True}
