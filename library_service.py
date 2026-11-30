from datetime import date, timedelta
from uuid import uuid4
from typing import List, Tuple

from exceptions import LoanNotFoundError, NoCopyAvailableError
from models import Book, Loan
from store import BookRepository, LoanRepository


class LibraryService:
    """Coordinates library checkout and return business rules."""

    def __init__(
        self, book_repository: BookRepository, loan_repository: LoanRepository
    ) -> None:
        self.book_repository = book_repository
        self.loan_repository = loan_repository

    def checkout(self, isbn: str, borrower_name: str) -> Loan:
        book = self.book_repository.get(isbn)
        if book is None:
            raise NoCopyAvailableError(isbn)

        for copy in self.book_repository.list_copies():
            if copy.book.isbn == isbn and copy.is_available:
                copy.is_available = False
                loan = Loan(
                    loan_id=str(uuid4()),
                    copy=copy,
                    borrower_name=borrower_name,
                    due_date=date.today() + timedelta(days=14),
                )
                self.loan_repository.add(loan)
                return loan

        raise NoCopyAvailableError(isbn)

    def return_copy(self, loan_id: str) -> None:
        loan = self.loan_repository.get(loan_id)
        if loan is None:
            raise LoanNotFoundError(loan_id)
        if loan.returned:
            raise ValueError(f"Loan {loan_id} has already been returned.")

        loan.returned = True
        loan.copy.is_available = True

    def list_books(self) -> List[Book]:
        """Return all books registered in the catalog."""
        return self.book_repository.list()

    def get_loan(self, loan_id: str) -> Loan:
        """Return a loan by ID or raise the existing not-found exception."""
        loan = self.loan_repository.get(loan_id)
        if loan is None:
            raise LoanNotFoundError(loan_id)
        return loan

    def search_books(self, query: str) -> List[Tuple[Book, int]]:
        """Return up to ten books ranked by simple substring relevance."""
        normalized_query = query.strip().casefold()
        if not normalized_query:
            return []

        scored_books: List[Tuple[Book, int]] = []
        for book in self.book_repository.list():
            title = book.title.casefold()
            author = book.author.casefold()
            score = 0

            if title == normalized_query:
                score += 10
            elif normalized_query in title:
                score += 5

            if normalized_query in author:
                score += 3

            if score > 0:
                scored_books.append((book, score))

        ranked_books = sorted(
            scored_books,
            key=lambda result: result[1],
            reverse=True,
        )
        return ranked_books[:10]

    def list_overdue(self, today: date) -> List[Loan]:
        return [
            loan
            for loan in self.loan_repository.list()
            if loan.due_date < today and not loan.returned
        ]
