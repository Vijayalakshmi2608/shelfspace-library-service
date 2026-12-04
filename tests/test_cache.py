import pytest

from cache import LRUCache
from exceptions import LoanNotFoundError, NoCopyAvailableError
from library_service import LibraryService
from models import Book, Copy
from sqlite_repositories import SqliteBookRepository, SqliteLoanRepository
from database import SQLiteDatabase


@pytest.fixture
def sqlite_service(tmp_path):
    database = SQLiteDatabase(tmp_path / "cache-tests.sqlite3")
    books = SqliteBookRepository(database)
    loans = SqliteLoanRepository(database)
    book = Book(title="Python", author="Guido van Rossum", isbn="isbn-python")
    books.add(book)
    books.add_copy(Copy(copy_id="copy-python", book=book))
    service = LibraryService(books, loans)
    try:
        yield database, books, loans, service, book
    finally:
        database.close()


def test_cache_insertion_and_retrieval():
    cache = LRUCache[str, list[str]](max_size=2)

    cache.put("python", ["book"])

    assert cache.get("python") == ["book"]
    assert cache.stats["hits"] == 1
    assert cache.stats["misses"] == 0


def test_cache_miss_counter():
    cache = LRUCache[str, str](max_size=2)

    assert cache.get("absent") is None
    assert cache.hits == 0
    assert cache.misses == 1


def test_lru_eviction_updates_recency_and_respects_capacity():
    cache = LRUCache[str, list[str]](max_size=2)
    cache.put("first", ["1"])
    cache.put("second", ["2"])
    assert cache.get("first") == ["1"]  # first is now most recently used
    cache.put("third", ["3"])

    assert cache.size == 2
    assert cache.get("second") is None
    assert cache.get("first") == ["1"]
    assert cache.get("third") == ["3"]


def test_cache_clear_removes_entries_but_keeps_counters():
    cache = LRUCache[str, str](max_size=2)
    cache.put("first", "value")
    assert cache.get("first") == "value"

    cache.clear()

    assert cache.size == 0
    assert cache.hits == 1
    assert cache.get("first") is None
    assert cache.misses == 1


def test_cached_values_are_defensive_copies():
    cache = LRUCache[str, list[str]](max_size=1)
    original = ["book"]
    cache.put("query", original)
    original.append("caller mutation")
    retrieved = cache.get("query")
    retrieved.append("retrieval mutation")

    assert cache.get("query") == ["book"]


def test_normalized_search_avoids_a_second_sqlite_query(sqlite_service, monkeypatch):
    _, book_repository, _, service, _ = sqlite_service
    original_list = book_repository.list
    query_count = 0

    def counted_list():
        nonlocal query_count
        query_count += 1
        return original_list()

    monkeypatch.setattr(book_repository, "list", counted_list)
    first = service.search_books("Python")
    second = service.search_books("  PYTHON  ")

    assert first == second
    assert query_count == 1
    assert service.cache_stats()["hits"] == 1
    assert service.cache_stats()["misses"] == 1


def test_successful_checkout_invalidates_search_cache(sqlite_service):
    _, _, _, service, book = sqlite_service
    service.search_books("python")
    assert service.search_cache.size == 1

    service.checkout(book.isbn, "Asha")

    assert service.search_cache.size == 0
    service.search_books("python")
    assert service.search_cache.misses == 2


def test_successful_return_invalidates_search_cache(sqlite_service):
    _, _, _, service, book = sqlite_service
    loan = service.checkout(book.isbn, "Asha")
    service.search_books("python")
    assert service.search_cache.size == 1

    service.return_copy(loan.loan_id)

    assert service.search_cache.size == 0
    service.search_books("python")
    assert service.search_cache.misses == 2


def test_failed_checkout_does_not_invalidate_search_cache(sqlite_service):
    _, _, _, service, book = sqlite_service
    service.checkout(book.isbn, "Asha")
    service.search_books("python")
    assert service.search_cache.size == 1

    with pytest.raises(NoCopyAvailableError):
        service.checkout(book.isbn, "Ravi")

    assert service.search_cache.size == 1


def test_failed_return_does_not_invalidate_search_cache(sqlite_service):
    _, _, _, service, _ = sqlite_service
    service.search_books("python")

    with pytest.raises(LoanNotFoundError):
        service.return_copy("missing-loan")

    assert service.search_cache.size == 1


def test_lru_cache_rejects_zero_capacity():
    with pytest.raises(ValueError, match="at least 1"):
        LRUCache(max_size=0)
