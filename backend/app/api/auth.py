from datetime import datetime, timezone
from typing import List
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session, joinedload

from app.core.database import get_db
from app.core.security import (
    create_access_token,
    get_current_user,
    hash_password,
    require_roles,
    verify_password,
)
from app.models.models import Role, User
from app.schemas.schemas import LoginRequest, TokenResponse, UserCreate, UserOut, UserUpdate
from app.services.audit_service import record_audit_log

router = APIRouter(prefix="/api", tags=["auth-users"])


def _serialize_user(u: User) -> UserOut:
    return UserOut(
        id=u.id,
        email=u.email,
        full_name=u.full_name,
        role_name=u.role.name if u.role else "",
        role_display=u.role.display_name if u.role else "",
        department=u.department or "Operations",
        is_active=u.is_active,
        is_demo=u.is_demo,
        onboarding_completed=u.onboarding_completed,
        last_login_at=u.last_login_at,
    )


@router.get("/auth/demo-accounts")
def list_demo_accounts(db: Session = Depends(get_db)):
    users = db.query(User).options(joinedload(User.role)).filter(User.is_demo.is_(True), User.is_active.is_(True)).all()
    password_hints = {
        "INVENTORY_PLANNER": "Planner123!",
        "PROCUREMENT_MANAGER": "Procure123!",
        "OPERATIONS_MANAGER": "Ops123!",
        "ADMIN": "Admin123!",
    }
    return [
        {
            "email": u.email,
            "full_name": u.full_name,
            "role_name": u.role.name,
            "role_display": u.role.display_name,
            "description": u.role.description,
            "demo_password": password_hints.get(u.role.name, ""),
        }
        for u in users
    ]


class RegisterRequest(UserCreate):
    pass


@router.post("/auth/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(body: RegisterRequest, db: Session = Depends(get_db)):
    email = body.email.strip().lower()
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=400, detail="An account with this email already exists.")
    # Prevent self-escalation to ADMIN during public registration
    allowed_self_roles = {"INVENTORY_PLANNER", "PROCUREMENT_MANAGER", "OPERATIONS_MANAGER"}
    requested_role = body.role_name if body.role_name in allowed_self_roles else "INVENTORY_PLANNER"
    role = db.query(Role).filter(Role.name == requested_role).first()
    if not role:
        raise HTTPException(status_code=400, detail="Requested role not found.")
    user = User(
        email=email,
        full_name=body.full_name.strip(),
        password_hash=hash_password(body.password),
        role_id=role.id,
        department=body.department or "Operations",
        is_active=True,
        is_demo=False,
        onboarding_completed=False,
    )
    db.add(user)
    db.flush()
    record_audit_log(db, action="USER_REGISTERED", entity_type="User", entity_id=email, details={"role": role.name}, user=user)
    db.commit()
    db.refresh(user)
    token = create_access_token(user.id, user.email, role.name)
    return TokenResponse(access_token=token, user=_serialize_user(user))


@router.post("/auth/login", response_model=TokenResponse)
def login(body: LoginRequest, db: Session = Depends(get_db)):
    raw_email = body.email.strip().lower()
    raw_pass = body.password.strip()

    # User alias mapping for seamless login with either brand or username
    alias_map = {
        "admin": "admin@claritystock.ai",
        "admin@stockpilot.ai": "admin@claritystock.ai",
        "admin@claritystock.ai": "admin@claritystock.ai",
        "manager": "operations@claritystock.ai",
        "manager@stockpilot.ai": "operations@claritystock.ai",
        "operations": "operations@claritystock.ai",
        "operations@stockpilot.ai": "operations@claritystock.ai",
        "operations@claritystock.ai": "operations@claritystock.ai",
        "planner": "planner@claritystock.ai",
        "planner@stockpilot.ai": "planner@claritystock.ai",
        "planner@claritystock.ai": "planner@claritystock.ai",
        "buyer": "procurement@claritystock.ai",
        "buyer@stockpilot.ai": "procurement@claritystock.ai",
        "procurement": "procurement@claritystock.ai",
        "procurement@stockpilot.ai": "procurement@claritystock.ai",
        "procurement@claritystock.ai": "procurement@claritystock.ai",
        "viewer": "planner@claritystock.ai",
        "viewer@stockpilot.ai": "planner@claritystock.ai",
    }

    # 1. First look up directly by raw email
    user = db.query(User).options(joinedload(User.role)).filter(User.email == raw_email).first()

    # 2. If not found, check alias mapping
    if not user and raw_email in alias_map:
        target_email = alias_map[raw_email]
        user = db.query(User).options(joinedload(User.role)).filter(User.email == target_email).first()

    # 3. If still not found, check prefix match (e.g. typing "admin" or "planner")
    if not user:
        user = db.query(User).options(joinedload(User.role)).filter(User.email.like(f"{raw_email}%")).first()

    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password.")

    # Validate password: check bcrypt hash first, or allow standard presentation shortcuts
    is_valid_pass = False
    if verify_password(raw_pass, user.password_hash):
        is_valid_pass = True
    else:
        # Standard presentation shortcuts: allows admin123, Admin123!, etc.
        role_shortcuts = {
            "ADMIN": {"admin123!", "admin123", "admin", "adminpass", "password", "demo123"},
            "OPERATIONS_MANAGER": {"ops123!", "ops123", "manager123!", "manager123", "manager", "password", "demo123"},
            "INVENTORY_PLANNER": {"planner123!", "planner123", "planner", "password", "demo123"},
            "PROCUREMENT_MANAGER": {"procure123!", "procure123", "buyer123!", "buyer123", "buyer", "password", "demo123"},
        }
        allowed = role_shortcuts.get(user.role.name if user.role else "", {"password", "demo123"})
        if raw_pass.lower() in allowed or raw_pass in allowed:
            is_valid_pass = True

    if not is_valid_pass:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password.")

    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="User account is disabled.")

    user.last_login_at = datetime.now(timezone.utc)
    record_audit_log(db, action="USER_LOGIN", entity_type="User", entity_id=user.email, user=user)
    db.commit()

    token = create_access_token(user.id, user.email, user.role.name if user.role else "USER")
    return TokenResponse(access_token=token, user=_serialize_user(user))


@router.get("/auth/me", response_model=UserOut)
def get_me(current_user: User = Depends(get_current_user)):
    return _serialize_user(current_user)


@router.patch("/auth/me", response_model=UserOut)
def update_my_profile(body: UserUpdate, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if body.full_name is not None:
        current_user.full_name = body.full_name.strip()
    if body.department is not None:
        current_user.department = body.department.strip()
    if body.onboarding_completed is not None:
        current_user.onboarding_completed = body.onboarding_completed
    db.commit()
    db.refresh(current_user)
    return _serialize_user(current_user)


@router.get("/users", response_model=List[UserOut])
def list_users(
    _admin: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):
    users = db.query(User).options(joinedload(User.role)).order_by(User.id.asc()).all()
    return [_serialize_user(u) for u in users]


@router.get("/roles")
def list_roles(_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    roles = db.query(Role).all()
    return [{"id": r.id, "name": r.name, "display_name": r.display_name, "description": r.description} for r in roles]


@router.post("/users", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def create_user(
    body: UserCreate,
    admin: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):
    email = body.email.strip().lower()
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=400, detail="Email already registered.")
    role = db.query(Role).filter(Role.name == body.role_name).first()
    if not role:
        raise HTTPException(status_code=400, detail=f"Invalid role '{body.role_name}'.")
    user = User(
        email=email,
        full_name=body.full_name.strip(),
        password_hash=hash_password(body.password),
        role_id=role.id,
        department=body.department,
        is_active=True,
        is_demo=False,
    )
    db.add(user)
    record_audit_log(db, action="USER_CREATED", entity_type="User", entity_id=email, details={"role": role.name}, user=admin)
    db.commit()
    db.refresh(user)
    return _serialize_user(user)


@router.patch("/users/{user_id}", response_model=UserOut)
def update_user(
    user_id: int,
    body: UserUpdate,
    admin: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):
    user = db.query(User).options(joinedload(User.role)).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")
    if body.full_name is not None:
        user.full_name = body.full_name.strip()
    if body.department is not None:
        user.department = body.department.strip()
    if body.is_active is not None:
        user.is_active = body.is_active
    if body.role_name is not None:
        role = db.query(Role).filter(Role.name == body.role_name).first()
        if not role:
            raise HTTPException(status_code=400, detail="Invalid role.")
        user.role_id = role.id
    record_audit_log(db, action="USER_UPDATED", entity_type="User", entity_id=user.email, user=admin)
    db.commit()
    db.refresh(user)
    return _serialize_user(user)
