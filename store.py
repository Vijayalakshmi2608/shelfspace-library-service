from typing import Dict, List, Optional

from models import Book, Copy, Loan


class BookRepository:
    """Stores books and their physical copies in memory."""

    def __init__(self) -> None:
        self._books: Dict[str, Book] = {}
        self._copies: Dict[str, Copy] = {}

    def add(self, book: Book) -> None:
        self._books[book.isbn] = book

    def get(self, isbn: str) -> Optional[Book]:
        return self._books.get(isbn)

    def list(self) -> List[Book]:
        return list(self._books.values())

    def add_copy(self, copy: Copy) -> None:
        self._copies[copy.copy_id] = copy

    def get_copy(self, copy_id: str) -> Optional[Copy]:
        return self._copies.get(copy_id)

    def list_copies(self) -> List[Copy]:
        return list(self._copies.values())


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
