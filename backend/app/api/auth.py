import redis
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import log_audit
from app.core.config import settings
from app.core.database import get_db
from app.core.deps import get_current_user
from app.core.security import create_access_token, hash_password, verify_password
from app.models.user import User
from app.schemas.auth import LoginRequest, RegisterRequest, TokenResponse, UserOut

router = APIRouter(prefix="/auth", tags=["auth"])

LOGIN_MAX_ATTEMPTS = 5
LOGIN_WINDOW_SECONDS = 60


def _get_redis_client() -> redis.Redis | None:
    try:
        return redis.Redis.from_url(settings.redis_url, decode_responses=True)
    except Exception:
        return None


def _check_login_rate_limit(client_ip: str, email: str) -> None:
    r = _get_redis_client()
    if r is None:
        return
    try:
        ip_key = f"rl:login:ip:{client_ip}"
        email_key = f"rl:login:email:{email}"
        ip_count = int(r.get(ip_key) or 0)
        email_count = int(r.get(email_key) or 0)
        if ip_count >= LOGIN_MAX_ATTEMPTS or email_count >= LOGIN_MAX_ATTEMPTS:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many failed login attempts. Try again in 1 minute.",
            )
    except HTTPException:
        raise
    except Exception:
        return


def _record_failed_login(client_ip: str, email: str) -> None:
    r = _get_redis_client()
    if r is None:
        return
    try:
        for key in (f"rl:login:ip:{client_ip}", f"rl:login:email:{email}"):
            pipe = r.pipeline()
            pipe.incr(key)
            pipe.expire(key, LOGIN_WINDOW_SECONDS)
            pipe.execute()
    except Exception:
        return


@router.post("/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
async def register(
    payload: RegisterRequest,
    db: AsyncSession = Depends(get_db),
) -> User:
    email_norm = payload.email.strip().lower()
    existing = await db.execute(select(User).where(User.email == email_norm))
    if existing.scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email already registered",
        )

    requested_role = payload.requested_role or "PUBLIC"
    user = User(
        email=email_norm,
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        role="PUBLIC",
        is_admin=False,
        is_active=False,
        approval_status="PENDING",
        requested_role=requested_role,
    )
    db.add(user)
    await db.flush()
    await log_audit(
        db,
        action="AUTH_REGISTER",
        user_id=user.user_id,
        entity="users",
        entity_id=str(user.user_id),
        details={
            "email": user.email,
            "role": user.role,
            "requested_role": requested_role,
            "approval_status": "PENDING",
        },
    )
    await db.commit()
    await db.refresh(user)
    return user


@router.post("/login", response_model=TokenResponse)
async def login(
    payload: LoginRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> TokenResponse:
    email_norm = payload.email.strip().lower()
    client_ip = request.client.host if request.client else "unknown"

    _check_login_rate_limit(client_ip, email_norm)

    result = await db.execute(select(User).where(User.email == email_norm))
    user = result.scalar_one_or_none()

    if user is None or not verify_password(payload.password, user.password_hash):
        _record_failed_login(client_ip, email_norm)
        await log_audit(
            db,
            action="AUTH_LOGIN_FAILED",
            user_id=user.user_id if user else None,
            entity="users",
            entity_id=str(user.user_id) if user else None,
            details={"email": email_norm, "ip": client_ip},
        )
        await db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    if user.approval_status == "PENDING":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is pending administrator approval.",
        )
    if user.approval_status == "REJECTED":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account registration was rejected by an administrator.",
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is deactivated.",
        )

    token = create_access_token(user.user_id, user.role)
    await log_audit(
        db,
        action="AUTH_LOGIN_SUCCESS",
        user_id=user.user_id,
        entity="users",
        entity_id=str(user.user_id),
        details={"role": user.role, "ip": client_ip},
    )
    await db.commit()
    return TokenResponse(access_token=token, token_type="bearer", role=user.role)


@router.get("/me", response_model=UserOut)
async def get_me(current_user: User = Depends(get_current_user)) -> User:
    return current_user
