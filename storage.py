import os
from pathlib import Path
from typing import Tuple

from database import SQLiteDatabase
from sqlite_repositories import SqliteBookRepository, SqliteLoanRepository
from store import BookRepository, LoanRepository


RepositoryPair = Tuple[object, object]


def create_repositories(
    backend: str | None = None,
    database_path: str | Path | None = None,
) -> RepositoryPair:
    """Create repositories selected by STORAGE_BACKEND (sqlite by default)."""
    selected_backend = (backend or os.getenv("STORAGE_BACKEND", "sqlite")).strip().lower()

    if selected_backend == "memory":
        return BookRepository(), LoanRepository()

    if selected_backend == "sqlite":
        path = database_path or os.getenv("DATABASE_PATH", "shelfspace.db")
        timeout = float(os.getenv("SQLITE_BUSY_TIMEOUT", "5"))
        database = SQLiteDatabase(path, timeout=timeout)
        return SqliteBookRepository(database), SqliteLoanRepository(database)

    raise ValueError(
        f"Unsupported storage backend '{selected_backend}'. Choose 'memory' or 'sqlite'."
    )
