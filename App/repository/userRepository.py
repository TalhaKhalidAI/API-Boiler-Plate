from datetime import datetime
from typing import Optional, List, Dict, Any
from sqlalchemy.orm import Session
from App.api.databases.Users import User


class UserRepository:
    def __init__(self, db: Session):
        self.db = db

    # ── Queries ───────────────────────────────────────────────
    def get_by_id(self, user_id: int) -> Optional[User]:
        return self.db.query(User).filter(
            User.id == user_id,
            User.is_deleted == False
        ).first()

    def get_by_id_any(self, user_id: int) -> Optional[User]:
        """Get user by ID including soft-deleted (for restore/hard delete)."""
        return self.db.query(User).filter(User.id == user_id).first()

    def get_by_username(self, username: str) -> Optional[User]:
        return self.db.query(User).filter(
            User.username == username,
            User.is_deleted == False
        ).first()

    def get_by_email(self, email: str) -> Optional[User]:
        return self.db.query(User).filter(
            User.email == email,
            User.is_deleted == False
        ).first()

    def get_users(self, skip: int = 0, limit: int = 100) -> List[User]:
        return self.db.query(User).filter(
            User.is_deleted == False
        ).offset(skip).limit(limit).all()

    def get_deleted_users(self) -> List[User]:
        return self.db.query(User).filter(User.is_deleted == True).all()

    # ── Writes ────────────────────────────────────────────────
    def create_user(self, user_data: Dict[str, Any]) -> User:
        db_user = User(**user_data)
        self.db.add(db_user)
        self.db.commit()
        self.db.refresh(db_user)
        return db_user

    def update_user(self, user_id: int, update_data: Dict[str, Any]) -> Optional[User]:
        db_user = self.db.query(User).filter(
            User.id == user_id,
            User.is_deleted == False
        ).first()
        if not db_user:
            return None
        for key, value in update_data.items():
            if hasattr(db_user, key) and key not in ("id", "password_hash"):
                setattr(db_user, key, value)
        self.db.commit()
        self.db.refresh(db_user)
        return db_user

    def delete_user(self, user_id: int, soft_delete: bool = True) -> bool:
        db_user = self.db.query(User).filter(User.id == user_id).first()
        if not db_user:
            return False
        if soft_delete:
            db_user.is_deleted = True
            db_user.deleted_at = datetime.utcnow()
            db_user.is_active = False
        else:
            self.db.delete(db_user)
        self.db.commit()
        return True

    def restore_user(self, user_id: int) -> Optional[User]:
        db_user = self.db.query(User).filter(
            User.id == user_id,
            User.is_deleted == True
        ).first()
        if not db_user:
            return None
        db_user.is_deleted = False
        db_user.deleted_at = None
        db_user.is_active = True
        self.db.commit()
        self.db.refresh(db_user)
        return db_user

    def set_password_hash(self, user_id: int, new_password_hash: str) -> bool:
        db_user = self.get_by_id(user_id)
        if not db_user:
            return False
        db_user.password_hash = new_password_hash
        self.db.commit()
        return True

    def set_disabled(self, user_id: int, disabled: bool) -> bool:
        db_user = self.get_by_id(user_id)
        if not db_user:
            return False
        db_user.disabled = disabled
        db_user.is_active = not disabled
        self.db.commit()
        return True