from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.identity import Role, User, utcnow
from app.schemas.api import LoginRequest
from app.security.auth import (
    create_access_token,
    get_current_user,
    get_role_permissions,
    record_audit_log,
    verify_password,
)

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


@router.post("/login")
def login(body: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.username == body.username.strip()).first()
    if not user or not verify_password(body.password, user.hashed_password):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid username or password")
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="User account is disabled")

    role = db.query(Role).filter(Role.id == user.role_id).first()
    role_name = role.name if role else "INVENTORY_PLANNER"
    perms = get_role_permissions(db, user.role_id)

    user.last_login_at = utcnow()
    record_audit_log(db, user.username, role_name, "USER_LOGIN", "User", user.username, {"role": role_name})
    db.commit()

    token = create_access_token(user, role_name, perms)
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {
            "id": user.id,
            "username": user.username,
            "full_name": user.full_name,
            "email": user.email,
            "role": role_name,
            "permissions": perms,
        },
    }


@router.get("/me")
def get_me(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    role = db.query(Role).filter(Role.id == current_user.role_id).first()
    role_name = role.name if role else ""
    perms = get_role_permissions(db, current_user.role_id)
    return {
        "id": current_user.id,
        "username": current_user.username,
        "full_name": current_user.full_name,
        "email": current_user.email,
        "role": role_name,
        "permissions": perms,
    }


@router.get("/demo-users")
def list_demo_users(db: Session = Depends(get_db)):
    users = db.query(User).filter(User.is_active == True).all()
    out = []
    for u in users:
        r = db.query(Role).filter(Role.id == u.role_id).first()
        out.append({"username": u.username, "full_name": u.full_name, "role": r.name if r else ""})
    return out
