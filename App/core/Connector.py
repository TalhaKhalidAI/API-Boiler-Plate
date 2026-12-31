# App/core/Connector.py - Async SQLite Connector

import asyncio
import logging
from contextlib import asynccontextmanager
from typing import AsyncGenerator, Optional, Dict, Any

from sqlalchemy import text
from sqlalchemy.exc import OperationalError, SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import declarative_base

from App.core.exceptions import InfrastructureError
from App.core.settings import settings

logger = logging.getLogger(__name__)

# SQLAlchemy Base for models
Base = declarative_base()


class Database:
    """Async SQLite connector matching the AsyncSession interface."""

    def __init__(self, db_url: Optional[str] = None):
        self.db_url = db_url or settings.database_url
        self._engine: Optional[AsyncEngine] = None
        self._session_factory: Optional[async_sessionmaker] = None
        self._is_connected = False
        self._connection_error: Optional[str] = None

    async def connect(self) -> None:
        if self._is_connected:
            return
        try:
            logger.info(f"Connecting to SQLite database: {self.db_url}")
            self._engine = create_async_engine(
                self.db_url,
                echo=getattr(settings, "DATABASE_ECHO", False),
                connect_args={"check_same_thread": False},
                future=True,
            )
            # Import models so Base.metadata knows every table before create_all
            import App.models  # noqa: F401
            import App.api.databases.MigrateTable  # noqa: F401

            async with self._engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
                await self._ensure_sqlite_user_columns(conn)
                await conn.execute(text("SELECT 1"))

            self._session_factory = async_sessionmaker(
                bind=self._engine,
                class_=AsyncSession,
                expire_on_commit=False,
                autoflush=False,
            )
            self._is_connected = True
            self._connection_error = None
            logger.info("SQLite database connected successfully")
        except OperationalError as e:
            self._is_connected = False
            self._connection_error = str(e)
            logger.error(f"Database connection error: {e}")
            raise
        except Exception as e:
            self._is_connected = False
            self._connection_error = str(e)
            logger.error(f"Database error: {e}")
            raise InfrastructureError(f"Database connection failed: {e}") from e

    @staticmethod
    async def _ensure_sqlite_user_columns(conn) -> None:
        """Safely add new columns to an existing SQLite users table without data loss."""
        info = await conn.execute(text("PRAGMA table_info(users)"))
        existing_cols = {row[1] for row in info.fetchall()}
        if not existing_cols:
            return

        migrations = [
            ("name", "ALTER TABLE users ADD COLUMN name VARCHAR(100) NOT NULL DEFAULT ''"),
            ("profile_pic", "ALTER TABLE users ADD COLUMN profile_pic VARCHAR(500)"),
            ("created_at", "ALTER TABLE users ADD COLUMN created_at DATETIME"),
            ("updated_at", "ALTER TABLE users ADD COLUMN updated_at DATETIME"),
            ("permissions", "ALTER TABLE users ADD COLUMN permissions JSON DEFAULT '{}'"),
            ("mfa_enabled", "ALTER TABLE users ADD COLUMN mfa_enabled BOOLEAN NOT NULL DEFAULT 0"),
            ("mfa_secret_encrypted", "ALTER TABLE users ADD COLUMN mfa_secret_encrypted VARCHAR(500)"),
            ("mfa_method", "ALTER TABLE users ADD COLUMN mfa_method VARCHAR(20)"),
        ]
        added_name = False
        added_created_at = False
        for col, ddl in migrations:
            if col not in existing_cols:
                await conn.execute(text(ddl))
                if col == "name":
                    added_name = True
                elif col == "created_at":
                    added_created_at = True
        if added_created_at:
            await conn.execute(text("UPDATE users SET created_at = CURRENT_TIMESTAMP WHERE created_at IS NULL"))
        if added_name and "username" in existing_cols:
            fallback = "COALESCE(full_name, username, email, 'user')" if "full_name" in existing_cols else "COALESCE(username, email, 'user')"
            await conn.execute(text(f"UPDATE users SET name = {fallback} WHERE name = '' OR name IS NULL"))

    async def disconnect(self) -> None:
        if self._engine:
            await self._engine.dispose()
            self._engine = None
            self._session_factory = None
            self._is_connected = False
            self._connection_error = None
            logger.info("Database disconnected")

    async def health_check(self) -> Dict[str, Any]:
        if not self._is_connected or not self._engine:
            return {
                "status": "disconnected",
                "connected": False,
                "error": self._connection_error or "Not connected",
            }
        try:
            async with self._engine.connect() as conn:
                await conn.execute(text("SELECT 1"))
            return {"status": "healthy", "connected": True, "error": None}
        except Exception as e:
            self._is_connected = False
            self._connection_error = str(e)
            logger.warning(f"Database health check failed: {e}")
            return {"status": "error", "connected": False, "error": str(e)}

    @property
    def is_connected(self) -> bool:
        return self._is_connected

    @property
    def connection_error(self) -> Optional[str]:
        return self._connection_error

    @property
    def engine(self) -> AsyncEngine:
        if not self._engine or not self._is_connected:
            raise InfrastructureError("Database not connected")
        return self._engine

    @property
    def session_factory(self) -> async_sessionmaker:
        if not self._session_factory or not self._is_connected:
            raise InfrastructureError("Database not connected")
        return self._session_factory

    @asynccontextmanager
    async def session(self) -> AsyncGenerator[AsyncSession, None]:
        if not self._is_connected:
            await self.connect()

        async with self.session_factory() as session:
            try:
                yield session
                await session.commit()
            except OperationalError as e:
                await session.rollback()
                self._is_connected = False
                logger.error(f"Database operational error: {e}")
                raise
            except SQLAlchemyError as e:
                await session.rollback()
                logger.error(f"Database SQL error: {e}")
                raise
            except (ConnectionError, OSError, asyncio.TimeoutError) as e:
                await session.rollback()
                self._is_connected = False
                raise InfrastructureError(f"Database connection lost: {e}") from e
            except Exception:
                await session.rollback()
                raise
            finally:
                await session.close()

    @asynccontextmanager
    async def transaction(self) -> AsyncGenerator[AsyncSession, None]:
        async with self.session() as session:
            yield session


database = Database()


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    if not database.is_connected:
        try:
            await database.connect()
        except Exception as e:
            logger.error(f"DB connection failed in get_db: {e}")
            raise InfrastructureError("Database unavailable") from e
    async with database.session() as session:
        yield session


class BaseRepository:
    """Base for repositories -- provides session and raw query helper."""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def execute_raw(self, query: str, params: dict = None):
        return await self.session.execute(text(query), params or {})
