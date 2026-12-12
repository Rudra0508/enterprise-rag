# src/enterprise_rag/api/auth.py
from typing import Annotated

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Cookie,
    Depends,
    HTTPException,
    Response,
    status,
)
from sqlalchemy.exc import IntegrityError

from enterprise_rag.api.deps import DbSession, RedisClient, rate_limit
from enterprise_rag.core.config import settings
from enterprise_rag.core.security import (
    burn_password_check,
    create_access_token,
    hash_password,
    verify_password,
)
from enterprise_rag.db.models import User
from enterprise_rag.schemas.auth import (
    ForgotPasswordRequest,
    LoginRequest,
    MessageResponse,
    ResendOtpRequest,
    ResetPasswordRequest,
    SignupRequest,
    TokenResponse,
    VerifyEmailRequest,
)
from enterprise_rag.services import auth as auth_service
from enterprise_rag.services import otp as otp_service
from enterprise_rag.services import password_reset, tokens
from enterprise_rag.services.email import send_reset_email
from enterprise_rag.services.passwords import validate_password_strength

router = APIRouter()

GENERIC_SIGNUP = "If this email can be registered, a verification code has been sent."
GENERIC_RESET = "If this email is registered, a password reset link has been sent."
INVALID_LOGIN = "Invalid email or password."

REFRESH_COOKIE = "refresh_token"
REFRESH_COOKIE_PATH = "/api/v1/auth"  # the browser only sends it to auth endpoints

limit = settings.auth_rate_limit_per_minute


def _set_refresh_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=REFRESH_COOKIE,
        value=token,
        max_age=settings.refresh_token_days * 24 * 3600,
        httponly=True,  # JavaScript cannot read it
        secure=settings.cookie_secure,
        samesite="lax",
        path=REFRESH_COOKIE_PATH,
    )


def _clear_refresh_cookie(response: Response) -> None:
    response.delete_cookie(REFRESH_COOKIE, path=REFRESH_COOKIE_PATH)


@router.post(
    "/signup",
    response_model=MessageResponse,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(rate_limit("signup", limit))],
)
def signup(
    payload: SignupRequest,
    background: BackgroundTasks,
    db: DbSession,
    redis: RedisClient,
):
    problem = validate_password_strength(payload.password, payload.email)
    if problem:
        raise HTTPException(422, problem)

    email = auth_service.normalize_email(payload.email)
    user = auth_service.get_user_by_email(db, email)

    if user is None:
        user = User(
            email=email,
            display_name=payload.display_name.strip(),
            password_hash=hash_password(payload.password),
        )
        db.add(user)
        try:
            db.commit()
        except IntegrityError:  # two signups at the same moment
            db.rollback()
            user = auth_service.get_user_by_email(db, email)

    if user is not None and not user.email_verified:
        auth_service.issue_otp(redis, background, email)

    # Same reply whether or not the email already existed, so emails cannot be enumerated
    return MessageResponse(message=GENERIC_SIGNUP)


@router.post(
    "/verify-email",
    response_model=MessageResponse,
    dependencies=[Depends(rate_limit("verify", limit))],
)
def verify_email(payload: VerifyEmailRequest, db: DbSession, redis: RedisClient):
    email = auth_service.normalize_email(payload.email)
    user = auth_service.get_user_by_email(db, email)
    if user is None or not otp_service.verify_otp(redis, email, payload.otp):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid or expired code.")
    user.email_verified = True
    db.commit()
    return MessageResponse(message="Email verified. You can now log in.")


@router.post(
    "/resend-otp",
    response_model=MessageResponse,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(rate_limit("resend", limit))],
)
def resend_otp(
    payload: ResendOtpRequest,
    background: BackgroundTasks,
    db: DbSession,
    redis: RedisClient,
):
    email = auth_service.normalize_email(payload.email)
    user = auth_service.get_user_by_email(db, email)
    if user is not None and not user.email_verified:
        auth_service.issue_otp(redis, background, email)
    return MessageResponse(message=GENERIC_SIGNUP)


@router.post(
    "/login",
    response_model=TokenResponse,
    dependencies=[Depends(rate_limit("login", limit))],
)
def login(payload: LoginRequest, response: Response, db: DbSession):
    email = auth_service.normalize_email(payload.email)
    user = auth_service.get_user_by_email(db, email)

    if user is None or user.password_hash is None:
        burn_password_check()
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, INVALID_LOGIN)

    if auth_service.is_locked(user):
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS, "Too many failed attempts. Try again later."
        )

    if not verify_password(payload.password, user.password_hash):
        auth_service.register_failed_login(db, user)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, INVALID_LOGIN)

    if not user.email_verified:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Please verify your email first.")

    auth_service.register_successful_login(db, user)
    _set_refresh_cookie(response, tokens.create_refresh_token(db, user.id))
    return TokenResponse(
        access_token=create_access_token(str(user.id)),
        expires_in=settings.access_token_minutes * 60,
    )


@router.post(
    "/refresh",
    response_model=TokenResponse,
    dependencies=[Depends(rate_limit("refresh", limit))],
)
def refresh(
    response: Response,
    db: DbSession,
    refresh_token: Annotated[str | None, Cookie()] = None,
):
    invalid = HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired session.")
    if not refresh_token:
        raise invalid

    rotated = tokens.rotate_refresh_token(db, refresh_token)
    if rotated is None:
        raise invalid
    user_id, new_refresh_token = rotated

    user = db.get(User, user_id)
    if user is None or not user.email_verified:
        raise invalid

    _set_refresh_cookie(response, new_refresh_token)
    return TokenResponse(
        access_token=create_access_token(str(user.id)),
        expires_in=settings.access_token_minutes * 60,
    )


@router.post("/logout", response_model=MessageResponse)
def logout(
    response: Response,
    db: DbSession,
    refresh_token: Annotated[str | None, Cookie()] = None,
):
    if refresh_token:
        tokens.revoke_refresh_token(db, refresh_token)
    _clear_refresh_cookie(response)
    return MessageResponse(message="Logged out.")


@router.post(
    "/forgot-password",
    response_model=MessageResponse,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(rate_limit("forgot", limit))],
)
def forgot_password(
    payload: ForgotPasswordRequest,
    background: BackgroundTasks,
    db: DbSession,
    redis: RedisClient,
):
    email = auth_service.normalize_email(payload.email)
    user = auth_service.get_user_by_email(db, email)
    if user is not None and password_reset.can_request(redis, email):
        token = password_reset.create_reset_token(redis, email)
        background.add_task(send_reset_email, email, token)
    # Same reply whether or not the email exists
    return MessageResponse(message=GENERIC_RESET)


@router.post(
    "/reset-password",
    response_model=MessageResponse,
    dependencies=[Depends(rate_limit("reset", limit))],
)
def reset_password(payload: ResetPasswordRequest, db: DbSession, redis: RedisClient):
    # Check strength first so a weak password does not burn the one-time token
    problem = validate_password_strength(payload.new_password)
    if problem:
        raise HTTPException(422, problem)

    invalid = HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid or expired reset link.")
    email = password_reset.consume_reset_token(redis, payload.token)
    if email is None:
        raise invalid
    user = auth_service.get_user_by_email(db, email)
    if user is None:
        raise invalid

    user.password_hash = hash_password(payload.new_password)
    user.failed_login_count = 0
    user.locked_until = None
    db.commit()
    tokens.revoke_all_for_user(db, user.id)  # log out every existing session
    return MessageResponse(message="Password updated. Please log in with your new password.")
