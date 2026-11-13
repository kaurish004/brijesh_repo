
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session

import jwt

from backend.app.database import get_db
from backend.app import models, schemas
from backend.app.security import (
    verify_password,
    hash_password,
    create_access_token,
    SECRET_KEY,
    ALGORITHM
)


router = APIRouter(
    prefix="/auth",
    tags=["Authentication"]
)

bearer_scheme = HTTPBearer()


# ==========================================
# GET CURRENT LOGGED-IN USER
# ==========================================

def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    db: Session = Depends(get_db)
):
    token = credentials.credentials

    try:
        payload = jwt.decode(
            token,
            SECRET_KEY,
            algorithms=[ALGORITHM]
        )

        user_id = payload.get("sub")

        if user_id is None:
            raise HTTPException(
                status_code=401,
                detail="Invalid authentication token"
            )

    except jwt.InvalidTokenError:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired token"
        )

    user = db.query(models.User).filter(
        models.User.id == int(user_id)
    ).first()

    if not user or not user.is_active:
        raise HTTPException(
            status_code=401,
            detail="User not found or inactive"
        )

    return user


# ==========================================
# ADMIN ACCESS CHECK
# ==========================================

def get_current_admin(
    current_user: models.User = Depends(get_current_user)
):
    if current_user.role != "Admin":
        raise HTTPException(
            status_code=403,
            detail="Admin access required"
        )

    return current_user


def require_roles(*allowed_roles: str):
    def role_checker(
        current_user: models.User = Depends(get_current_user)
    ):
        if current_user.role not in allowed_roles:
            raise HTTPException(
                status_code=403,
                detail="You do not have permission to perform this action"
            )

        return current_user

    return role_checker


# ==========================================
# USER LOGIN API
# ==========================================

@router.post("/login")
def login(
    user_data: schemas.UserLogin,
    db: Session = Depends(get_db)
):
    user = db.query(models.User).filter(
        models.User.email == user_data.email
    ).first()

    if not user or not verify_password(
        user_data.password,
        user.password_hash
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password"
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is inactive"
        )

    access_token = create_access_token({
        "sub": str(user.id),
        "role": user.role
    })

    return {
        "access_token": access_token,
        "token_type": "bearer"
    }


# ==========================================
# GET LOGGED-IN USER DETAILS
# ==========================================

@router.get("/me", response_model=schemas.UserResponse)
def get_my_profile(
    current_user: models.User = Depends(get_current_user)
):
    return current_user


# ==========================================
# ADMIN-ONLY GET ALL USERS API
# ==========================================

@router.get(
    "/users",
    response_model=list[schemas.UserResponse]
)
def get_all_users(
    db: Session = Depends(get_db),
    current_admin: models.User = Depends(get_current_admin)
):
    users = db.query(models.User).order_by(
        models.User.id.desc()
    ).all()

    return users


# ==========================================
# ADMIN-ONLY USER CREATION API
# ==========================================


@router.post(
    "/users",
    response_model=schemas.UserResponse,
    status_code=status.HTTP_201_CREATED
)
def create_user(
    user_data: schemas.UserRegister,
    db: Session = Depends(get_db),
    current_admin: models.User = Depends(get_current_admin)
):
    if user_data.role == "Admin":
        raise HTTPException(
            status_code=403,
            detail=(
                "Admin accounts must be created through "
                "the secure setup process"
            )
        )

    existing_user = db.query(models.User).filter(
        models.User.email == user_data.email
    ).first()

    if existing_user:
        raise HTTPException(
            status_code=409,
            detail="Email already registered"
        )

    # Find an existing doctor profile for Doctor accounts
    doctor_profile = None

    if user_data.role == "Doctor":
        doctor_profile = db.query(models.Doctor).filter(
            models.Doctor.email == user_data.email
        ).first()

        if not doctor_profile:
            raise HTTPException(
                status_code=404,
                detail=(
                    "Doctor profile not found. "
                    "Register the doctor profile first."
                )
            )

        if doctor_profile.user_id is not None:
            raise HTTPException(
                status_code=409,
                detail="Doctor profile is already linked to an account"
            )

    new_user = models.User(
        name=user_data.name,
        email=user_data.email,
        password_hash=hash_password(user_data.password),
        role=user_data.role
    )

    try:
        db.add(new_user)
        db.flush()

        # Link the Doctor profile to the new login account
        if doctor_profile:
            doctor_profile.user_id = new_user.id

        db.commit()
        db.refresh(new_user)

    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Could not create user or link doctor profile"
        )

    return new_user
