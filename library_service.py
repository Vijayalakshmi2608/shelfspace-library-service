from datetime import date, timedelta
from copy import deepcopy
from uuid import uuid4
from typing import Dict, List, Optional, Tuple

from cache import LRUCache
from exceptions import LoanNotFoundError, NoCopyAvailableError
from models import Book, Loan
from store import BookRepository, LoanRepository


class LibraryService:
    """Coordinates library checkout and return business rules."""

    def __init__(
        self,
        book_repository: BookRepository,
        loan_repository: LoanRepository,
        search_cache: Optional[LRUCache[str, List[Tuple[Book, int]]]] = None,
    ) -> None:
        self.book_repository = book_repository
        self.loan_repository = loan_repository
        self.search_cache = search_cache or LRUCache(max_size=128)

    def checkout(self, isbn: str, borrower_name: str) -> Loan:
        new_loan: Optional[Loan] = None
        with self.book_repository.transaction():
            book = self.book_repository.get(isbn)
            if book is None:
                raise NoCopyAvailableError(isbn)

            for copy in self.book_repository.list_copies():
                if copy.book.isbn == isbn and copy.is_available:
                    copy.is_available = False
                    self.book_repository.update_copy(copy)
                    new_loan = Loan(
                        loan_id=str(uuid4()),
                        copy=copy,
                        borrower_name=borrower_name,
                        due_date=date.today() + timedelta(days=14),
                    )
                    self.loan_repository.add(new_loan)
                    break

            if new_loan is None:
                raise NoCopyAvailableError(isbn)

        self.search_cache.clear()
        return new_loan

    def return_copy(self, loan_id: str) -> None:
        with self.book_repository.transaction():
            loan = self.loan_repository.get(loan_id)
            if loan is None:
                raise LoanNotFoundError(loan_id)
            if loan.returned:
                raise ValueError(f"Loan {loan_id} has already been returned.")

            loan.returned = True
            self.loan_repository.update(loan)
            loan.copy.is_available = True
            self.book_repository.update_copy(loan.copy)

        self.search_cache.clear()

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
        """Return up to ten ranked books, using the LRU cache when possible."""
        normalized_query = query.strip().casefold()
        if not normalized_query:
            return []

        cached_results = self.search_cache.get(normalized_query)
        if cached_results is not None:
            return cached_results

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
        top_results = ranked_books[:10]
        self.search_cache.put(normalized_query, top_results)
        return deepcopy(top_results)

    def cache_stats(self) -> Dict[str, int]:
        """Return live search-cache counters and capacity information."""
        return self.search_cache.stats

    def list_overdue(self, today: date) -> List[Loan]:
        return [
            loan
            for loan in self.loan_repository.list()
            if loan.due_date < today and not loan.returned
        ]
