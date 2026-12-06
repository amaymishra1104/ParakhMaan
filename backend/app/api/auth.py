from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.rate_limit import get_client_ip, rate_limiter
from app.core.security import (
    create_access_token,
    decode_access_token,
    get_password_hash,
    is_legacy_hash,
    verify_password,
)
from app.models.all_models import User
from app.schemas.all_schemas import LoginRequest, Token, UserCreate, UserResponse

router = APIRouter(prefix="/auth", tags=["Authentication"])
security_scheme = HTTPBearer(auto_error=False)

_DEMO_ACCOUNTS = {
    "inspector@gov.in": ("INSPECTOR", "Senior Legal Metrology Inspector", "LM-DL-8821"),
    "supervisor@gov.in": ("SUPERVISOR", "Legal Metrology Supervisor", "LM-IND-02"),
    "admin@gov.in": ("ADMIN", "Legal Metrology Administrator", "LM-ADM-01"),
    "viewer@gov.in": ("VIEWER", "Legal Metrology Viewer", "LM-VW-01"),
}


def ensure_demo_accounts(db: Session) -> list[str]:
    """Idempotently create/update demo officer accounts with bcrypt passwords."""
    ensured: list[str] = []
    for email, (role, full_name, badge) in _DEMO_ACCOUNTS.items():
        user = db.query(User).filter(User.email == email).first()
        if not user:
            user = User(
                email=email,
                full_name=full_name,
                hashed_password=get_password_hash(settings.DEMO_PASSWORD),
                role=role,
                badge_number=badge,
                is_active=True,
            )
            db.add(user)
            ensured.append(f"created:{email}({role})")
        else:
            if is_legacy_hash(user.hashed_password):
                user.hashed_password = get_password_hash(settings.DEMO_PASSWORD)
            user.role = role
            user.is_active = True
            ensured.append(f"verified:{email}({role})")
    db.commit()
    return ensured


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security_scheme),
    db: Session = Depends(get_db),
) -> User:
    if not credentials:
        if settings.REQUIRE_AUTH or not settings.DEMO_MODE:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication required. Missing Bearer token.",
            )
        default_user = db.query(User).filter(User.email == "inspector@gov.in").first()
        if not default_user:
            default_user = User(
                email="inspector@gov.in",
                full_name="Senior Legal Metrology Inspector",
                hashed_password=get_password_hash(settings.DEMO_PASSWORD),
                role="INSPECTOR",
                badge_number="LM-DL-8821",
            )
            db.add(default_user)
            db.commit()
            db.refresh(default_user)
        return default_user

    token = credentials.credentials
    payload = decode_access_token(token)
    if not payload or "sub" not in payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication credentials",
        )

    user = db.query(User).filter(User.id == payload["sub"]).first()
    if not user or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found or inactive")
    return user


def require_roles(*allowed_roles: str):
    """Dependency factory enforcing role-based access control on protected endpoints."""
    normalized = {r.upper() for r in allowed_roles}

    def _role_guard(current_user: User = Depends(get_current_user)) -> User:
        user_role = (current_user.role or "").upper()
        if user_role not in normalized:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role '{user_role}' cannot perform this action. Required role: {', '.join(sorted(normalized))}",
            )
        return current_user

    return _role_guard


@router.post("/login", response_model=Token)
def login(req: LoginRequest, request: Request, db: Session = Depends(get_db)):
    rate_limiter.check(
        "login",
        get_client_ip(request),
        settings.LOGIN_RATE_LIMIT_MAX,
        settings.RATE_LIMIT_WINDOW_SEC,
    )

    user = db.query(User).filter(User.email == req.email).first()
    if not user:
        if settings.DEMO_MODE and req.email in _DEMO_ACCOUNTS and req.password == settings.DEMO_PASSWORD:
            role, full_name, badge = _DEMO_ACCOUNTS[req.email]
            user = User(
                email=req.email,
                full_name=full_name,
                hashed_password=get_password_hash(settings.DEMO_PASSWORD),
                role=role,
                badge_number=badge,
            )
            db.add(user)
            db.commit()
            db.refresh(user)
        else:
            raise HTTPException(status_code=400, detail="Incorrect email or password")

    if not verify_password(req.password, user.hashed_password):
        raise HTTPException(status_code=400, detail="Incorrect email or password")

    # Opportunistically upgrade legacy SHA-256 password hashes to bcrypt
    if is_legacy_hash(user.hashed_password):
        user.hashed_password = get_password_hash(req.password)
        db.commit()

    token = create_access_token(subject=user.id, role=user.role)
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {
            "id": user.id,
            "email": user.email,
            "full_name": user.full_name,
            "role": user.role,
            "badge_number": user.badge_number,
        },
    }


@router.post("/register", response_model=UserResponse)
def register(req: UserCreate, db: Session = Depends(get_db)):
    existing = db.query(User).filter(User.email == req.email).first()
    if existing:
        raise HTTPException(status_code=400, detail="User with this email already exists")

    # Self-registration cannot grant privileged SUPERVISOR/ADMIN roles
    requested_role = (req.role or "INSPECTOR").upper()
    safe_role = requested_role if requested_role in ("VIEWER", "INSPECTOR") else "VIEWER"

    user = User(
        email=req.email,
        full_name=req.full_name,
        hashed_password=get_password_hash(req.password),
        role=safe_role,
        badge_number=req.badge_number,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@router.get("/me", response_model=UserResponse)
def get_me(current_user: User = Depends(get_current_user)):
    return current_user
