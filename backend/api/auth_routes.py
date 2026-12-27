
import json
import os
import re
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Response, Request
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from backend.database.db import get_db
from backend.database.models import User, UserProfile, RefreshSession

from backend.core.security import (
    hash_password,
    verify_password,
    create_access_token,
    create_refresh_token,
    hash_refresh_token,
    refresh_expiry,
    get_current_user
)

router = APIRouter(tags=["Authentication"])

COOKIE_NAME = "twiggy_refresh"
COOKIE_SECURE = os.getenv("COOKIE_SECURE", "false").lower() == "true"


def validate_email(value: str) -> str:
    value = value.strip().lower()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", value):
        raise ValueError("Enter a valid email address")
    return value


class SignupRequest(BaseModel):
    email: str = Field(min_length=5, max_length=255)
    password: str = Field(min_length=8, max_length=128)
    display_name: str = Field(default="", max_length=100)
    city: str = Field(default="", max_length=100)
    diet: str = Field(default="any", pattern="^(any|veg|nonveg|vegan|jain)$")
    allergens: list[str] = Field(default_factory=list)
    max_budget: int | None = Field(default=None, ge=0)

    @field_validator("email")
    @classmethod
    def check_email(cls, value):
        return validate_email(value)


class LoginRequest(BaseModel):
    email: str = Field(min_length=5, max_length=255)
    password: str = Field(min_length=8, max_length=128)

    @field_validator("email")
    @classmethod
    def check_email(cls, value):
        return validate_email(value)


class ProfileUpdate(BaseModel):
    display_name: str | None = Field(default=None, max_length=100)
    city: str | None = Field(default=None, max_length=100)
    diet: str | None = Field(default=None, pattern="^(any|veg|nonveg|vegan|jain)$")
    allergens: list[str] | None = None
    max_budget: int | None = Field(default=None, ge=0)


def set_refresh_cookie(response: Response, token: str):
    response.set_cookie(
        key=COOKIE_NAME,
        value=token,
        httponly=True,
        secure=COOKIE_SECURE,
        samesite="lax",
        path="/api/auth",
        max_age=30 * 24 * 60 * 60
    )


def clear_refresh_cookie(response: Response):
    response.delete_cookie(
        key=COOKIE_NAME,
        path="/api/auth",
        httponly=True,
        secure=COOKIE_SECURE,
        samesite="lax"
    )


def issue_session(user: User, response: Response, db: Session):
    raw_token = create_refresh_token()

    session = RefreshSession(
        user_id=user.id,
        token_hash=hash_refresh_token(raw_token),
        expires_at=refresh_expiry().isoformat(),
        created_at=datetime.now(timezone.utc).isoformat(),
        revoked=False
    )

    db.add(session)
    db.commit()

    set_refresh_cookie(response, raw_token)

    return {
        "access_token": create_access_token(user.id),
        "token_type": "bearer",
        "expires_in": 900
    }


@router.post("/api/auth/signup", status_code=201)
def signup(payload: SignupRequest, response: Response, db: Session = Depends(get_db)):
    if db.query(User).filter(User.email == payload.email).first():
        raise HTTPException(status_code=409, detail="An account with this email already exists")

    user = User(
        email=payload.email,
        password_hash=hash_password(payload.password)
    )
    db.add(user)
    db.flush()

    profile = UserProfile(
        user_id=user.id,
        display_name=payload.display_name,
        city=payload.city,
        diet=payload.diet,
        allergens=json.dumps(payload.allergens),
        max_budget=payload.max_budget
    )
    db.add(profile)
    db.commit()
    db.refresh(user)

    return {"message": "Account created", **issue_session(user, response, db)}


@router.post("/api/auth/login")
def login(payload: LoginRequest, response: Response, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == payload.email).first()

    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Incorrect email or password")

    if not user.is_active:
        raise HTTPException(status_code=403, detail="Account is disabled")

    return issue_session(user, response, db)


@router.post("/api/auth/refresh")
def refresh_session(request: Request, response: Response, db: Session = Depends(get_db)):
    raw_token = request.cookies.get(COOKIE_NAME)

    if not raw_token:
        raise HTTPException(status_code=401, detail="Refresh session missing")

    session = db.query(RefreshSession).filter(
        RefreshSession.token_hash == hash_refresh_token(raw_token)
    ).first()

    if not session or session.revoked:
        clear_refresh_cookie(response)
        raise HTTPException(status_code=401, detail="Refresh session is invalid")

    try:
        expiry = datetime.fromisoformat(session.expires_at)
        if expiry.tzinfo is None:
            expiry = expiry.replace(tzinfo=timezone.utc)
    except ValueError:
        session.revoked = True
        db.commit()
        clear_refresh_cookie(response)
        raise HTTPException(status_code=401, detail="Refresh session is invalid")

    if expiry <= datetime.now(timezone.utc):
        session.revoked = True
        db.commit()
        clear_refresh_cookie(response)
        raise HTTPException(status_code=401, detail="Refresh session expired")

    user = db.get(User, session.user_id)
    if not user or not user.is_active:
        session.revoked = True
        db.commit()
        clear_refresh_cookie(response)
        raise HTTPException(status_code=401, detail="Account unavailable")

    session.revoked = True

    new_token = create_refresh_token()
    db.add(RefreshSession(
        user_id=user.id,
        token_hash=hash_refresh_token(new_token),
        expires_at=refresh_expiry().isoformat(),
        created_at=datetime.now(timezone.utc).isoformat(),
        revoked=False
    ))
    db.commit()

    set_refresh_cookie(response, new_token)

    return {
        "access_token": create_access_token(user.id),
        "token_type": "bearer",
        "expires_in": 900
    }


@router.post("/api/auth/logout")
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    raw_token = request.cookies.get(COOKIE_NAME)

    if raw_token:
        session = db.query(RefreshSession).filter(
            RefreshSession.token_hash == hash_refresh_token(raw_token),
            RefreshSession.revoked.is_(False)
        ).first()

        if session:
            session.revoked = True
            db.commit()

    clear_refresh_cookie(response)
    return {"message": "Logged out successfully"}


@router.post("/api/eval/token")
def evaluation_token(payload: LoginRequest, response: Response, db: Session = Depends(get_db)):
    return login(payload, response, db)


@router.get("/api/profile")
def get_profile(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    profile = db.query(UserProfile).filter(UserProfile.user_id == user.id).first()

    if not profile:
        raise HTTPException(status_code=404, detail="Profile not found")

    return {
        "email": user.email,
        "display_name": profile.display_name,
        "city": profile.city,
        "diet": profile.diet,
        "allergens": json.loads(profile.allergens),
        "max_budget": profile.max_budget
    }


@router.put("/api/profile")
def update_profile(payload: ProfileUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    profile = db.query(UserProfile).filter(UserProfile.user_id == user.id).first()

    if not profile:
        raise HTTPException(status_code=404, detail="Profile not found")

    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(profile, key, json.dumps(value) if key == "allergens" else value)

    db.commit()
    return {"message": "Profile updated"}
