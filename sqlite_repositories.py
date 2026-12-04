import sqlite3
from datetime import date
from typing import List, Optional

from database import SQLiteDatabase
from models import Book, Copy, Loan


class SqliteBookRepository:
    """SQLite implementation of the book and copy repository interfaces."""

    def __init__(self, database: SQLiteDatabase) -> None:
        self.database = database

    def transaction(self):
        """Expose the database transaction contract used by LibraryService."""
        return self.database.transaction()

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
