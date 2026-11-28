from datetime import date, timedelta
from uuid import uuid4
from typing import List

from exceptions import LoanNotFoundError, NoCopyAvailableError
from models import Loan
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

    def list_overdue(self, today: date) -> List[Loan]:
        return [
            loan
            for loan in self.loan_repository.list()
            if loan.due_date < today and not loan.returned
        ]
