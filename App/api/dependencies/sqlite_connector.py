# Compatibility shim for legacy imports; delegates to async SQLite Connector
from App.core.Connector import AsyncSession, Base, database, get_db

__all__ = ["AsyncSession", "Base", "database", "get_db"]
