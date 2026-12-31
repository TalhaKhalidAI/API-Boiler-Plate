from typing import Optional, List, Dict, Any
import logging

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from App.repository.userRepository import UserRepository
from App.api.dependencies.auth import verify_password, get_password_hash, create_access_token
from App.models.userModels import (
    SignupRequest,
    LoginRequest,
    UserUpdateRequest,
    ChangePasswordRequest,
    ResetPasswordRequest,
    UserData,
    UserRole,
)

logger = logging.getLogger(__name__)


class UserService:
    def __init__(self, db: Session):
        self.repo = UserRepository(db)

    # ── helpers ───────────────────────────────────────────────
    @staticmethod
    def to_user_data(user) -> UserData:
        return UserData(
            id=user.id,
            username=user.username,
            email=user.email,
            full_name=user.full_name,
            user_role=user.user_role,
            is_active=user.is_active,
            disabled=user.disabled,
        )

    # ── signup ────────────────────────────────────────────────
    def signup(self, data: SignupRequest):
        if self.repo.get_by_username(data.username):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Username already registered",
            )
        if self.repo.get_by_email(data.email):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Email already registered",
            )

        user = self.repo.create_user({
            "username": data.username,
            "email": data.email,
            "full_name": data.full_name,
            "password_hash": get_password_hash(data.password),
            "user_role": UserRole.USER.value,
            "is_active": True,
            "disabled": False,
        })
        logger.info(f"New user registered: {user.username} (ID: {user.id})")
        return user

    # ── login ─────────────────────────────────────────────────
    def login(self, data: LoginRequest):
        user = self.repo.get_by_username(data.username)
        if not user or not verify_password(data.password, user.password_hash):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Incorrect username or password",
                headers={"WWW-Authenticate": "Bearer"},
            )
        if not user.is_active or user.disabled:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Account is disabled",
            )

        access_token = create_access_token(data={
            "sub": user.username,
            "user_id": user.id,
            "email": user.email,
            "role": user.user_role,
        })
        return user, access_token

    # ── profile ───────────────────────────────────────────────
    def get_current_user_data(self, current_user: dict) -> UserData:
        return UserData(
            id=current_user["id"],
            username=current_user.get("username", "unknown"),
            email=current_user["email"],
            full_name=current_user.get("name"),
            user_role=current_user.get("role", "user"),
            is_active=current_user.get("is_active", True),
            disabled=current_user.get("disabled", False),
        )

    def list_users(self, skip: int, limit: int) -> List[UserData]:
        users = self.repo.get_users(skip=skip, limit=limit)
        return [self.to_user_data(u) for u in users]

    def get_user(self, user_id: int, current_user: dict) -> UserData:
        if current_user.get("role") != "admin":
            user = self.repo.get_by_id(current_user["id"])
        else:
            user = self.repo.get_by_id(user_id)
        if not user:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
        return self.to_user_data(user)

    # ── update ────────────────────────────────────────────────
    def update_user(self, user_id: int, update: UserUpdateRequest, current_user: dict) -> UserData:
        target_id = current_user["id"] if current_user.get("role") != "admin" else user_id

        existing = self.repo.get_by_id(target_id)
        if not existing:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

        update_data: Dict[str, Any] = {}

        if update.user_role is not None:
            if current_user.get("role") != "admin":
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Only admins can update user role",
                )
            update_data["user_role"] = update.user_role.value

        if update.email is not None:
            email_user = self.repo.get_by_email(update.email)
            if email_user and email_user.id != target_id:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Email already in use",
                )
            update_data["email"] = update.email

        if update.full_name is not None:
            update_data["full_name"] = update.full_name

        updated = self.repo.update_user(target_id, update_data)
        return self.to_user_data(updated)

    # ── delete ────────────────────────────────────────────────
    def delete_user(self, user_id: int, hard_delete: bool, current_user: dict) -> str:
        if current_user.get("role") != "admin":
            target_id = current_user["id"]
            hard_delete = False
        else:
            target_id = user_id

        if not self.repo.get_by_id_any(target_id):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

        success = self.repo.delete_user(target_id, soft_delete=not hard_delete)
        logger.warning(
            f"User deleted: ID {target_id} by user {current_user['id']} (hard_delete={hard_delete})"
        )
        return "User deleted successfully" if success else "User not found"

    # ── restore ───────────────────────────────────────────────
    def restore_user(self, user_id: int) -> UserData:
        restored = self.repo.restore_user(user_id)
        if not restored:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found or not deleted",
            )
        return self.to_user_data(restored)

    # ── activate / deactivate ─────────────────────────────────
    def set_user_active(self, user_id: int, active: bool) -> str:
        if not self.repo.set_disabled(user_id, disabled=not active):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
        return "User activated successfully" if active else "User deactivated successfully"

    # ── deleted list ──────────────────────────────────────────
    def list_deleted_users(self) -> List[UserData]:
        users = self.repo.get_deleted_users()
        return [self.to_user_data(u) for u in users]

    # ── change password ───────────────────────────────────────
    def change_password(self, data: ChangePasswordRequest, current_user: dict) -> str:
        user = self.repo.get_by_id(current_user["id"])
        if not user or not verify_password(data.old_password, user.password_hash):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Incorrect old password",
            )
        if not self.repo.set_password_hash(current_user["id"], get_password_hash(data.new_password)):
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to change password",
            )
        return "Password changed successfully"

    # ── admin reset password ──────────────────────────────────
    def reset_password(self, user_id: int, data: ResetPasswordRequest, current_user: dict) -> str:
        user = self.repo.get_by_id(user_id)
        if not user:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
        ok = self.repo.set_password_hash(user_id, get_password_hash(data.new_password))
        logger.warning(f"Password reset for user ID {user_id} by admin {current_user['id']}")
        if not ok:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to reset password",
            )
        return f"Password reset successfully for user {user.username}"