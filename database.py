import sqlite3
from contextlib import contextmanager
from pathlib import Path
from threading import local
from typing import Iterator


class SQLiteDatabase:
    """Creates the schema and supplies independent, short-lived connections."""

    def __init__(self, path: str | Path, timeout: float = 5.0) -> None:
        if timeout <= 0:
            raise ValueError("SQLite timeout must be greater than zero.")
        path_text = str(path)
        if path_text == ":memory:":
            raise ValueError(
                "SQLite storage requires a file path; use the memory backend for in-memory storage."
            )

        database_path = Path(path_text).expanduser()
        database_path.parent.mkdir(parents=True, exist_ok=True)
        self.path = str(database_path)
        self.timeout = timeout
        self._local = local()
        self.create_tables()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(
            self.path,
            timeout=self.timeout,
            isolation_level=None,
        )
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute(f"PRAGMA busy_timeout = {int(self.timeout * 1000)}")
        return connection

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        """Use the current transaction connection or open a fresh one."""
        active_connection = getattr(self._local, "connection", None)
        if active_connection is not None:
            yield active_connection
            return

        connection = self._connect()
        try:
            yield connection
        except BaseException:
            if connection.in_transaction:
                connection.rollback()
            raise
        finally:
            connection.close()

    @contextmanager
    def transaction(self) -> Iterator[None]:
        """Serialize a complete read-modify-write operation at the DB level."""
        if getattr(self._local, "connection", None) is not None:
            raise RuntimeError("Nested SQLite transactions are not supported.")

        connection = self._connect()
        self._local.connection = connection
        try:
            connection.execute("BEGIN IMMEDIATE")
            yield
            connection.commit()
        except BaseException:
            if connection.in_transaction:
                connection.rollback()
            raise
        finally:
            del self._local.connection
            connection.close()

    def create_tables(self) -> None:
        with self.connection() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS books (
                    isbn TEXT PRIMARY KEY NOT NULL CHECK (length(trim(isbn)) > 0),
                    title TEXT NOT NULL CHECK (length(trim(title)) > 0),
                    author TEXT NOT NULL CHECK (length(trim(author)) > 0)
                );

                CREATE TABLE IF NOT EXISTS copies (
                    copy_id TEXT PRIMARY KEY NOT NULL,
                    isbn TEXT NOT NULL,
                    is_available INTEGER NOT NULL DEFAULT 1
                        CHECK (is_available IN (0, 1)),
                    FOREIGN KEY (isbn) REFERENCES books(isbn) ON DELETE RESTRICT
                );

                CREATE TABLE IF NOT EXISTS loans (
                    loan_id TEXT PRIMARY KEY NOT NULL,
                    copy_id TEXT NOT NULL,
                    borrower_name TEXT NOT NULL
                        CHECK (length(trim(borrower_name)) > 0),
                    due_date TEXT NOT NULL,
                    returned INTEGER NOT NULL DEFAULT 0
                        CHECK (returned IN (0, 1)),
                    FOREIGN KEY (copy_id) REFERENCES copies(copy_id)
                        ON DELETE RESTRICT
                );

                CREATE UNIQUE INDEX IF NOT EXISTS one_active_loan_per_copy
                    ON loans(copy_id) WHERE returned = 0;
                """
            )

    def close(self) -> None:
        """Connections are operation-scoped and already closed on return."""
        active_connection = getattr(self._local, "connection", None)
        if active_connection is not None:
            raise RuntimeError("Cannot close a database during an active transaction.")
