import sqlite3
from contextlib import contextmanager
from datetime import date
from pathlib import Path
from threading import local
from typing import Iterator, List, Optional

from models import Book, Copy, Loan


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


class SqliteBookRepository:
    """SQLite implementation of the book and copy repository interfaces."""

    def __init__(self, database: SQLiteDatabase) -> None:
        self.database = database

    @contextmanager
    def transaction(self) -> Iterator[None]:
        with self.database.transaction():
            yield

    def add(self, book: Book) -> None:
        with self.database.connection() as connection:
            connection.execute(
                """
                INSERT INTO books (isbn, title, author) VALUES (?, ?, ?)
                ON CONFLICT(isbn) DO UPDATE SET
                    title = excluded.title,
                    author = excluded.author
                """,
                (book.isbn, book.title, book.author),
            )

    def get(self, isbn: str) -> Optional[Book]:
        with self.database.connection() as connection:
            row = connection.execute(
                "SELECT isbn, title, author FROM books WHERE isbn = ?", (isbn,)
            ).fetchone()
        return self._book_from_row(row) if row is not None else None

    def list(self) -> List[Book]:
        with self.database.connection() as connection:
            rows = connection.execute(
                "SELECT isbn, title, author FROM books ORDER BY rowid"
            ).fetchall()
        return [self._book_from_row(row) for row in rows]

    def add_copy(self, copy: Copy) -> None:
        with self.database.connection() as connection:
            connection.execute(
                """
                INSERT INTO copies (copy_id, isbn, is_available)
                VALUES (?, ?, ?)
                ON CONFLICT(copy_id) DO UPDATE SET
                    isbn = excluded.isbn,
                    is_available = excluded.is_available
                """,
                (copy.copy_id, copy.book.isbn, int(copy.is_available)),
            )

    def get_copy(self, copy_id: str) -> Optional[Copy]:
        with self.database.connection() as connection:
            row = connection.execute(
                """
                SELECT c.copy_id, c.is_available, b.isbn, b.title, b.author
                FROM copies AS c
                JOIN books AS b ON b.isbn = c.isbn
                WHERE c.copy_id = ?
                """,
                (copy_id,),
            ).fetchone()
        return self._copy_from_row(row) if row is not None else None

    def list_copies(self) -> List[Copy]:
        with self.database.connection() as connection:
            rows = connection.execute(
                """
                SELECT c.copy_id, c.is_available, b.isbn, b.title, b.author
                FROM copies AS c
                JOIN books AS b ON b.isbn = c.isbn
                ORDER BY c.rowid
                """
            ).fetchall()
        return [self._copy_from_row(row) for row in rows]

    def update_copy(self, copy: Copy) -> None:
        with self.database.connection() as connection:
            result = connection.execute(
                "UPDATE copies SET is_available = ? WHERE copy_id = ?",
                (int(copy.is_available), copy.copy_id),
            )
            if result.rowcount != 1:
                raise KeyError(f"Copy {copy.copy_id} was not found.")

    @staticmethod
    def _book_from_row(row: sqlite3.Row) -> Book:
        return Book(title=row["title"], author=row["author"], isbn=row["isbn"])

    @classmethod
    def _copy_from_row(cls, row: sqlite3.Row) -> Copy:
        return Copy(
            copy_id=row["copy_id"],
            book=cls._book_from_row(row),
            is_available=bool(row["is_available"]),
        )


class SqliteLoanRepository:
    """SQLite implementation of the loan repository interface."""

    _LOAN_SELECT = """
        SELECT l.loan_id, l.borrower_name, l.due_date, l.returned,
               c.copy_id, c.is_available,
               b.isbn, b.title, b.author
        FROM loans AS l
        JOIN copies AS c ON c.copy_id = l.copy_id
        JOIN books AS b ON b.isbn = c.isbn
    """

    def __init__(self, database: SQLiteDatabase) -> None:
        self.database = database

    def add(self, loan: Loan) -> None:
        with self.database.connection() as connection:
            connection.execute(
                """
                INSERT INTO loans
                    (loan_id, copy_id, borrower_name, due_date, returned)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    loan.loan_id,
                    loan.copy.copy_id,
                    loan.borrower_name,
                    loan.due_date.isoformat(),
                    int(loan.returned),
                ),
            )

    def get(self, loan_id: str) -> Optional[Loan]:
        with self.database.connection() as connection:
            row = connection.execute(
                self._LOAN_SELECT + " WHERE l.loan_id = ?", (loan_id,)
            ).fetchone()
        return self._loan_from_row(row) if row is not None else None

    def list(self) -> List[Loan]:
        with self.database.connection() as connection:
            rows = connection.execute(
                self._LOAN_SELECT + " ORDER BY l.rowid"
            ).fetchall()
        return [self._loan_from_row(row) for row in rows]

    def update(self, loan: Loan) -> None:
        with self.database.connection() as connection:
            result = connection.execute(
                """
                UPDATE loans
                SET copy_id = ?, borrower_name = ?, due_date = ?, returned = ?
                WHERE loan_id = ?
                """,
                (
                    loan.copy.copy_id,
                    loan.borrower_name,
                    loan.due_date.isoformat(),
                    int(loan.returned),
                    loan.loan_id,
                ),
            )
            if result.rowcount != 1:
                raise KeyError(f"Loan {loan.loan_id} was not found.")

    @staticmethod
    def _loan_from_row(row: sqlite3.Row) -> Loan:
        book = Book(title=row["title"], author=row["author"], isbn=row["isbn"])
        copy = Copy(
            copy_id=row["copy_id"],
            book=book,
            is_available=bool(row["is_available"]),
        )
        return Loan(
            loan_id=row["loan_id"],
            copy=copy,
            borrower_name=row["borrower_name"],
            due_date=date.fromisoformat(row["due_date"]),
            returned=bool(row["returned"]),
        )
