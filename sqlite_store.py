"""Backward-compatible imports for the split SQLite persistence modules."""

from database import SQLiteDatabase
from sqlite_repositories import SqliteBookRepository, SqliteLoanRepository

__all__ = ["SQLiteDatabase", "SqliteBookRepository", "SqliteLoanRepository"]
