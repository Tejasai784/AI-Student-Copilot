"""Authentication and user session router."""
from __future__ import annotations

from datetime import datetime, timezone, timedelta
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status, Response, Request
from sqlalchemy import and_, func, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.config import settings
from backend.deps import (
    get_db_session,
    get_current_user,
    require_authenticated_user,
    require_admin_user,
)
from backend.security import (
    hash_password,
    verify_password,
    create_access_token,
    create_refresh_token,
    decode_token,
)
from backend.schemas import (
    ApiResponse,
    UserRegisterRequest,
    UserLoginRequest,
    TokenResponse,
    UserResponse,
    AuthSessionProfile,
    AuthSessionResponse,
)
from database.models import User, RefreshToken, StudentProfile, StudentSettings

router = APIRouter(prefix="/api/v1/auth", tags=["Authentication"])


@router.post("/register", response_model=ApiResponse[UserResponse])
def register_user(req: UserRegisterRequest, db: Session = Depends(get_db_session)):
    """Registers a new user account with case-insensitive uniqueness checks."""
    clean_username = req.username.strip()
    if len(clean_username) < 3:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Username must be at least 3 characters."
        )
    clean_email = req.email.strip().lower() if req.email and req.email.strip() else None

    existing_user = (
        db.query(User)
        .filter(func.lower(User.username) == clean_username.lower())
        .first()
    )
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Username already registered."
        )

    if clean_email:
        existing_email = (
            db.query(User)
            .filter(func.lower(User.email) == clean_email)
            .first()
        )
        if existing_email:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Email already registered."
            )

    hashed_pw = hash_password(req.password)
    user = User(
        username=clean_username,
        email=clean_email,
        hashed_password=hashed_pw,
        full_name=req.full_name.strip() if req.full_name and req.full_name.strip() else clean_username,
        role="student",
        is_active=True,
    )
    try:
        db.add(user)
        db.flush()

        clean_course = (req.course or "").strip() or "B.Tech / Undergraduate"
        clean_branch = (req.branch or "").strip() or "Computer Science"
        clean_year = (req.year or "").strip() or "1st Year"
        clean_semester = (req.semester or "").strip() or "1st Semester"

        # Initialize isolated StudentProfile & StudentSettings persisted in the database
        db.add(
            StudentProfile(
                user_id=user.id,
                name=user.full_name or user.username,
                course=clean_course,
                branch=clean_branch,
                year=clean_year,
                semester=clean_semester,
            )
        )
        db.add(StudentSettings(user_id=user.id))
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Username or email already registered."
        )
    db.refresh(user)

    return ApiResponse(
        success=True,
        data=UserResponse.model_validate(user),
        message="Registration successful."
    )


@router.post("/login", response_model=ApiResponse[TokenResponse])
def login_user(
    req: UserLoginRequest,
    response: Response,
    db: Session = Depends(get_db_session)
):
    """Authenticates a user by username (case-insensitive) or email and issues tokens."""
    identifier = (req.username or "").strip()
    if not identifier:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password."
        )
    norm_identifier = identifier.lower()
    user = (
        db.query(User)
        .filter(
            or_(
                func.lower(User.username) == norm_identifier,
                and_(User.email.isnot(None), func.lower(User.email) == norm_identifier),
            )
        )
        .first()
    )
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password."
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is inactive."
        )

    # If the user has a password set, verify it
    if user.hashed_password:
        if not verify_password(req.password, user.hashed_password):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid username or password."
            )
    else:
        # Default local_student user or initial seed without password
        # Set the password now if matching default or initial login
        if user.username == "local_student":
            user.hashed_password = hash_password(req.password)
            db.commit()
        else:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid credentials. Password not configured."
            )

    access_token = create_access_token({"sub": user.username, "user_id": user.id, "role": user.role})
    refresh_token = create_refresh_token({"sub": user.username, "user_id": user.id})

    # Store refresh token for revocation
    expires_at = datetime.now(timezone.utc) + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
    rt_record = RefreshToken(
        user_id=user.id,
        token=refresh_token,
        expires_at=expires_at,
        revoked=False
    )
    db.add(rt_record)
    db.commit()

    # Configure cookie attributes for both local HTTP dev and cross-origin HTTPS prod (Vercel -> Render)
    is_prod = settings.APP_ENV.lower() == "production"
    cookie_samesite = "none" if is_prod else "lax"

    # Set httpOnly cookie for refresh token
    response.set_cookie(
        key="refresh_token",
        value=refresh_token,
        httponly=True,
        max_age=settings.REFRESH_TOKEN_EXPIRE_DAYS * 86400,
        samesite=cookie_samesite,
        secure=is_prod
    )
    # Set access token cookie as well for easy client auth
    response.set_cookie(
        key="access_token",
        value=access_token,
        httponly=True,
        max_age=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        samesite=cookie_samesite,
        secure=is_prod
    )

    return ApiResponse(
        success=True,
        data=TokenResponse(
            access_token=access_token,
            token_type="bearer",
            refresh_token=refresh_token,
            expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
            user=UserResponse.model_validate(user),
        ),
        message="Login successful."
    )


@router.post("/refresh", response_model=ApiResponse[TokenResponse])
def refresh_token(
    request: Request,
    response: Response,
    db: Session = Depends(get_db_session)
):
    """Refreshes the access token using the refresh token."""
    token = request.cookies.get("refresh_token")
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token missing."
        )

    try:
        payload = decode_token(token)
        username = payload.get("sub")
        token_type = payload.get("type")
        if not username or token_type != "refresh":
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token type.")
    except Exception:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Expired or invalid refresh token.")

    # Check database revocation
    rt_record = db.query(RefreshToken).filter(RefreshToken.token == token, RefreshToken.revoked == False).first()
    if not rt_record:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token revoked or not found.")

    user = db.query(User).filter(User.username == username).first()
    if not user or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User inactive or not found.")

    is_prod = settings.APP_ENV.lower() == "production"
    cookie_samesite = "none" if is_prod else "lax"
    new_access_token = create_access_token({"sub": user.username, "user_id": user.id, "role": user.role})
    response.set_cookie(
        key="access_token",
        value=new_access_token,
        httponly=True,
        max_age=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        samesite=cookie_samesite,
        secure=is_prod
    )

    return ApiResponse(
        success=True,
        data=TokenResponse(
            access_token=new_access_token,
            token_type="bearer",
            refresh_token=token,
            expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60
        ),
        message="Token refreshed."
    )


@router.post("/logout", response_model=ApiResponse[None])
def logout_user(
    request: Request,
    response: Response,
    db: Session = Depends(get_db_session)
):
    """Logs out user by revoking refresh token and clearing auth cookies."""
    token = request.cookies.get("refresh_token")
    if token:
        rt_record = db.query(RefreshToken).filter(RefreshToken.token == token).first()
        if rt_record:
            rt_record.revoked = True
            db.commit()

    is_prod = settings.APP_ENV.lower() == "production"
    cookie_samesite = "none" if is_prod else "lax"
    response.delete_cookie("access_token", samesite=cookie_samesite, secure=is_prod)
    response.delete_cookie("refresh_token", samesite=cookie_samesite, secure=is_prod)
    return ApiResponse(success=True, data=None, message="Logged out successfully.")


@router.get("/me", response_model=ApiResponse[UserResponse])
def get_current_user_profile(user: User = Depends(get_current_user)):
    """Returns the authenticated user details."""
    return ApiResponse(success=True, data=UserResponse.model_validate(user))


@router.get("/session", response_model=ApiResponse[AuthSessionResponse])
def get_active_auth_session(
    user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db_session),
):
    """Strict session verification endpoint used by the initial auth gate."""
    profile = db.query(StudentProfile).filter(StudentProfile.user_id == user.id).first()
    return ApiResponse(
        success=True,
        data=AuthSessionResponse(
            user=UserResponse.model_validate(user),
            profile=AuthSessionProfile.model_validate(profile) if profile else None,
        ),
    )


@router.get("/users", response_model=ApiResponse[List[UserResponse]])
def list_registered_users(
    _admin: User = Depends(require_admin_user),
    db: Session = Depends(get_db_session),
):
    """Admin-only directory of registered user accounts (never exposes password hashes)."""
    users = db.query(User).order_by(User.id.asc()).all()
    return ApiResponse(
        success=True,
        data=[UserResponse.model_validate(item) for item in users],
    )
