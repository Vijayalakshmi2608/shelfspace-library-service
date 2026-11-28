from datetime import date, timedelta

import pytest

from exceptions import LoanNotFoundError, NoCopyAvailableError
from library_service import LibraryService
from models import Book, Copy, Loan
from store import BookRepository, LoanRepository


@pytest.fixture
def library():
    books = BookRepository()
    loans = LoanRepository()
    book = Book(title="The Hobbit", author="J.R.R. Tolkien", isbn="978-0007525492")
    books.add(book)
    books.add_copy(Copy(copy_id="copy-1", book=book))
    return LibraryService(books, loans), books, loans, book


def test_successful_checkout(library):
    service, books, loans, book = library

    loan = service.checkout(book.isbn, "Asha")

    assert loan.borrower_name == "Asha"
    assert loan.copy.book == book
    assert loan.copy.is_available is False
    assert loans.get(loan.loan_id) is loan


def test_checkout_when_no_copies_are_registered(library):
    service, books, loans, book = library
    another_book = Book(title="Dune", author="Frank Herbert", isbn="978-0441172719")
    books.add(another_book)

    with pytest.raises(NoCopyAvailableError):
        service.checkout(another_book.isbn, "Asha")


def test_checkout_after_last_available_copy_is_borrowed(library):
    service, books, loans, book = library
    service.checkout(book.isbn, "Asha")

    with pytest.raises(NoCopyAvailableError):
        service.checkout(book.isbn, "Ravi")


def test_successful_return_and_copy_availability(library):
    service, books, loans, book = library
    loan = service.checkout(book.isbn, "Asha")

    service.return_copy(loan.loan_id)

    assert loan.returned is True
    assert loan.copy.is_available is True


def test_returning_an_already_returned_loan(library):
    service, books, loans, book = library
    loan = service.checkout(book.isbn, "Asha")
    service.return_copy(loan.loan_id)

    with pytest.raises(ValueError, match="already been returned"):
        service.return_copy(loan.loan_id)


def test_returning_a_nonexistent_loan(library):
    service, books, loans, book = library

    with pytest.raises(LoanNotFoundError):
        service.return_copy("missing-loan")


def test_due_date_is_exactly_fourteen_days_after_checkout(library, monkeypatch):
    service, books, loans, book = library
    fixed_today = date(2026, 1, 10)

    class FixedDate(date):
        @classmethod
        def today(cls):
            return fixed_today

    monkeypatch.setattr("library_service.date", FixedDate)
    loan = service.checkout(book.isbn, "Asha")

    assert loan.due_date == fixed_today + timedelta(days=14)


def test_list_overdue_uses_supplied_date(library):
    service, books, loans, book = library
    overdue = Loan(
        loan_id="old-loan",
        copy=Copy(copy_id="old-copy", book=book, is_available=False),
        borrower_name="Asha",
        due_date=date(2026, 3, 1),
    )
    due_today = Loan(
        loan_id="due-today",
        copy=Copy(copy_id="today-copy", book=book, is_available=False),
        borrower_name="Ravi",
        due_date=date(2026, 3, 10),
    )
    returned = Loan(
        loan_id="returned-loan",
        copy=Copy(copy_id="returned-copy", book=book),
        borrower_name="Mina",
        due_date=date(2026, 2, 1),
        returned=True,
    )
    for loan in (overdue, due_today, returned):
        loans.add(loan)

    assert service.list_overdue(date(2026, 3, 10)) == [overdue]
