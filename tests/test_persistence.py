from concurrent.futures import ThreadPoolExecutor
from datetime import date
import sqlite3
from threading import Barrier

import pytest

from cache import LRUCache
from exceptions import NoCopyAvailableError
from library_service import LibraryService
from models import Book, Copy, Loan
from database import SQLiteDatabase
from sqlite_repositories import SqliteBookRepository, SqliteLoanRepository
from storage import create_repositories


def make_sqlite_service(path):
    database = SQLiteDatabase(path)
    book_repository = SqliteBookRepository(database)
    loan_repository = SqliteLoanRepository(database)
    return (
        database,
        book_repository,
        loan_repository,
        LibraryService(book_repository, loan_repository),
    )


def add_python_book(book_repository, copies=1):
    book = Book(title="Python", author="Guido van Rossum", isbn="isbn-python")
    book_repository.add(book)
    for number in range(copies):
        book_repository.add_copy(
            Copy(copy_id=f"copy-python-{number}", book=book)
        )
    return book


def test_books_persist_after_database_is_reopened(tmp_path):
    database_path = tmp_path / "books.sqlite3"
    database, book_repository, _, _ = make_sqlite_service(database_path)
    book = add_python_book(book_repository)
    database.close()

    reopened_db, reopened_books, _, _ = make_sqlite_service(database_path)
    try:
        assert reopened_books.get(book.isbn) == book
        assert reopened_books.list() == [book]
        assert reopened_books.get_copy("copy-python-0").book == book
    finally:
        reopened_db.close()


def test_loans_persist_after_database_is_reopened(tmp_path):
    database_path = tmp_path / "loans.sqlite3"
    database, book_repository, _, service = make_sqlite_service(database_path)
    book = add_python_book(book_repository)
    loan = service.checkout(book.isbn, "Asha")
    database.close()

    reopened_db, _, reopened_loans, _ = make_sqlite_service(database_path)
    try:
        reopened_loan = reopened_loans.get(loan.loan_id)
        assert reopened_loan is not None
        assert reopened_loan.borrower_name == "Asha"
        assert reopened_loan.copy.book == book
        assert reopened_loan.due_date == loan.due_date
        assert reopened_loan.copy.is_available is False
    finally:
        reopened_db.close()


def test_repository_methods_work_through_library_service(tmp_path):
    database, book_repository, loan_repository, service = make_sqlite_service(
        tmp_path / "service.sqlite3"
    )
    book = add_python_book(book_repository)
    try:
        assert service.list_books() == [book]
        loan = service.checkout(book.isbn, "Asha")
        assert service.get_loan(loan.loan_id).borrower_name == "Asha"
        assert len(loan_repository.list()) == 1

        service.return_copy(loan.loan_id)

        assert service.get_loan(loan.loan_id).returned is True
        assert book_repository.get_copy("copy-python-0").is_available is True
    finally:
        database.close()


@pytest.mark.parametrize("backend", ["memory", "sqlite"])
def test_library_service_works_with_both_storage_backends(backend, tmp_path):
    database_path = tmp_path / "switch.sqlite3" if backend == "sqlite" else None
    book_repository, loan_repository = create_repositories(
        backend=backend,
        database_path=database_path,
    )
    database = getattr(book_repository, "database", None)
    book = add_python_book(book_repository)
    service = LibraryService(book_repository, loan_repository)
    try:
        loan = service.checkout(book.isbn, "Asha")
        service.return_copy(loan.loan_id)
        assert service.get_loan(loan.loan_id).returned is True
        assert book_repository.get_copy("copy-python-0").is_available is True
    finally:
        if database is not None:
            database.close()


def test_repeated_identical_search_records_a_cache_hit(tmp_path):
    database, book_repository, _, service = make_sqlite_service(
        tmp_path / "cache-hit.sqlite3"
    )
    add_python_book(book_repository)
    try:
        first = service.search_books("python")
        second = service.search_books("  PYTHON ")

        assert first == second
        assert service.cache_stats() == {
            "hits": 1,
            "misses": 1,
            "current_size": 1,
            "max_size": 128,
        }
    finally:
        database.close()


def test_cache_hit_does_not_query_sqlite_again(tmp_path, monkeypatch):
    database, book_repository, _, service = make_sqlite_service(
        tmp_path / "no-repeat-query.sqlite3"
    )
    add_python_book(book_repository)
    original_list = book_repository.list
    query_count = 0

    def counted_list():
        nonlocal query_count
        query_count += 1
        return original_list()

    monkeypatch.setattr(book_repository, "list", counted_list)
    try:
        service.search_books("python")
        service.search_books("python")

        assert query_count == 1
    finally:
        database.close()


def test_lru_cache_evicts_least_recently_used_and_copies_values():
    cache = LRUCache[str, list[str]](max_size=2)
    cache.put("first", ["original"])
    cache.put("second", ["second"])
    cached_value = cache.get("first")
    cached_value.append("changed outside cache")
    cache.put("third", ["third"])

    assert cache.get("second") is None
    assert cache.get("first") == ["original"]
    assert cache.get("third") == ["third"]
    assert cache.stats == {
        "hits": 3,
        "misses": 1,
        "current_size": 2,
        "max_size": 2,
    }


def test_checkout_invalidates_search_cache(tmp_path):
    database, book_repository, _, service = make_sqlite_service(
        tmp_path / "checkout-invalidation.sqlite3"
    )
    book = add_python_book(book_repository)
    try:
        service.search_books("python")
        assert service.cache_stats()["current_size"] == 1

        service.checkout(book.isbn, "Asha")

        assert service.cache_stats()["current_size"] == 0
        service.search_books("python")
        assert service.cache_stats()["misses"] == 2
    finally:
        database.close()


def test_return_invalidates_search_cache(tmp_path):
    database, book_repository, _, service = make_sqlite_service(
        tmp_path / "return-invalidation.sqlite3"
    )
    book = add_python_book(book_repository)
    try:
        service.search_books("python")
        loan = service.checkout(book.isbn, "Asha")
        service.search_books("python")
        assert service.cache_stats()["current_size"] == 1

        service.return_copy(loan.loan_id)

        assert service.cache_stats()["current_size"] == 0
        service.search_books("python")
        assert service.cache_stats()["misses"] == 3
    finally:
        database.close()


def test_concurrent_checkouts_for_one_copy_have_one_winner(tmp_path):
    database, book_repository, loan_repository, service = make_sqlite_service(
        tmp_path / "concurrent.sqlite3"
    )
    book = add_python_book(book_repository)
    barrier = Barrier(3)

    def try_checkout(borrower):
        barrier.wait()
        try:
            loan = service.checkout(book.isbn, borrower)
            return "success", loan.loan_id
        except NoCopyAvailableError as error:
            return "unavailable", str(error)

    try:
        with ThreadPoolExecutor(max_workers=2) as executor:
            first = executor.submit(try_checkout, "Asha")
            second = executor.submit(try_checkout, "Ravi")
            barrier.wait()
            results = [first.result(timeout=10), second.result(timeout=10)]

        assert sorted(result[0] for result in results) == ["success", "unavailable"]
        unavailable_result = next(
            result for result in results if result[0] == "unavailable"
        )
        assert "No available copy" in unavailable_result[1]
        assert len(loan_repository.list()) == 1
        assert book_repository.get_copy("copy-python-0").is_available is False
        assert all(loan.returned is False for loan in loan_repository.list())
    finally:
        database.close()


def test_sold_out_checkout_fails_against_real_sqlite_file(tmp_path):
    database, book_repository, loan_repository, service = make_sqlite_service(
        tmp_path / "sold-out.sqlite3"
    )
    book = add_python_book(book_repository)
    try:
        service.checkout(book.isbn, "Asha")

        with pytest.raises(NoCopyAvailableError, match="No available copy"):
            service.checkout(book.isbn, "Ravi")

        assert len(loan_repository.list()) == 1
        assert book_repository.get_copy("copy-python-0").is_available is False
    finally:
        database.close()


def test_sqlite_enforces_foreign_keys_and_creates_schema(tmp_path):
    database, book_repository, _, _ = make_sqlite_service(
        tmp_path / "schema.sqlite3"
    )
    try:
        with database.connection() as connection:
            assert connection.execute("PRAGMA foreign_keys").fetchone()[0] == 1
            tables = {
                row["name"]
                for row in connection.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table'"
                )
            }
            assert {"books", "copies", "loans"}.issubset(tables)

        with pytest.raises(sqlite3.IntegrityError):
            book_repository.add_copy(
                Copy(
                    copy_id="orphan-copy",
                    book=Book("Missing", "No Author", "missing-isbn"),
                )
            )
    finally:
        database.close()


def test_checkout_rolls_back_copy_update_when_loan_insert_fails(tmp_path, monkeypatch):
    database, book_repository, loan_repository, service = make_sqlite_service(
        tmp_path / "rollback.sqlite3"
    )
    book = add_python_book(book_repository)

    def fail_loan_insert(loan):
        raise sqlite3.IntegrityError("forced loan insert failure")

    monkeypatch.setattr(loan_repository, "add", fail_loan_insert)
    try:
        with pytest.raises(sqlite3.IntegrityError, match="forced loan insert failure"):
            service.checkout(book.isbn, "Asha")

        assert book_repository.get_copy("copy-python-0").is_available is True
        assert loan_repository.list() == []
    finally:
        database.close()


def test_database_rejects_duplicate_active_loan_for_one_copy(tmp_path):
    database, book_repository, loan_repository, service = make_sqlite_service(
        tmp_path / "active-loan-constraint.sqlite3"
    )
    book = add_python_book(book_repository)
    try:
        first_loan = service.checkout(book.isbn, "Asha")
        duplicate = Loan(
            loan_id="duplicate-loan",
            copy=first_loan.copy,
            borrower_name="Ravi",
            due_date=date.today(),
        )

        with pytest.raises(sqlite3.IntegrityError):
            loan_repository.add(duplicate)

        assert len(loan_repository.list()) == 1
    finally:
        database.close()
