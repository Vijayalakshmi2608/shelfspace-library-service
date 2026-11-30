from contextlib import contextmanager
from threading import RLock
from typing import Dict, Iterator, List, Optional

from models import Book, Copy, Loan


class BookRepository:
    """Stores books and their physical copies in memory."""

    def __init__(self) -> None:
        self._books: Dict[str, Book] = {}
        self._copies: Dict[str, Copy] = {}
        self._lock = RLock()

    @contextmanager
    def transaction(self) -> Iterator[None]:
        """Keep an in-memory checkout or return atomic within this process."""
        with self._lock:
            yield

    def add(self, book: Book) -> None:
        with self._lock:
            self._books[book.isbn] = book

    def get(self, isbn: str) -> Optional[Book]:
        with self._lock:
            return self._books.get(isbn)

    def list(self) -> List[Book]:
        with self._lock:
            return list(self._books.values())

    def add_copy(self, copy: Copy) -> None:
        with self._lock:
            self._copies[copy.copy_id] = copy

    def get_copy(self, copy_id: str) -> Optional[Copy]:
        with self._lock:
            return self._copies.get(copy_id)

    def list_copies(self) -> List[Copy]:
        with self._lock:
            return list(self._copies.values())

    def update_copy(self, copy: Copy) -> None:
        with self._lock:
            if copy.copy_id not in self._copies:
                raise KeyError(f"Copy {copy.copy_id} was not found.")
            self._copies[copy.copy_id] = copy


class LoanRepository:
    """Stores loans in memory, indexed by their unique loan ID."""

    def __init__(self) -> None:
        self._loans: Dict[str, Loan] = {}

    def add(self, loan: Loan) -> None:
        self._loans[loan.loan_id] = loan

    def get(self, loan_id: str) -> Optional[Loan]:
        return self._loans.get(loan_id)

    def list(self) -> List[Loan]:
        return list(self._loans.values())

    def update(self, loan: Loan) -> None:
        if loan.loan_id not in self._loans:
            raise KeyError(f"Loan {loan.loan_id} was not found.")
        self._loans[loan.loan_id] = loan
