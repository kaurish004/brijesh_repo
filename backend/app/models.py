from sqlalchemy import (Column, Integer, String, DateTime, ForeignKey)
from sqlalchemy.sql import func

from backend.app.database import Base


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
