from pydantic import BaseModel, Field
from datetime import datetime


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
    status: str | None = None
