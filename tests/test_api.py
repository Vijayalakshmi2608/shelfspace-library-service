from fastapi.testclient import TestClient

from api import create_app
from library_service import LibraryService
from models import Book, Copy
from seed_data import create_seeded_service
from store import BookRepository, LoanRepository


def make_service(books_to_add=None, copies_per_book=1):
    book_repository = BookRepository()
    loan_repository = LoanRepository()
    for index, (title, author, isbn) in enumerate(books_to_add or [], start=1):
        book = Book(title=title, author=author, isbn=isbn)
        book_repository.add(book)
        for copy_number in range(copies_per_book):
            book_repository.add_copy(
                Copy(
                    copy_id=f"copy-{index}-{copy_number}",
                    book=book,
                )
            )
    return LibraryService(book_repository, loan_repository)


def test_successful_checkout_returns_loan_details():
    service = make_service([("Python", "Guido van Rossum", "isbn-1")])
    client = TestClient(create_app(service))

    response = client.post(
        "/checkout", json={"isbn": "isbn-1", "borrower_name": "Asha"}
    )

    assert response.status_code == 201
    assert response.json()["book_title"] == "Python"
    assert response.json()["borrower_name"] == "Asha"
    assert response.json()["returned"] is False
    assert response.json()["due_date"]


def test_checkout_without_available_copy_returns_409():
    service = make_service([("Python", "Guido van Rossum", "isbn-1")], copies_per_book=0)
    client = TestClient(create_app(service))

    response = client.post(
        "/checkout", json={"isbn": "isbn-1", "borrower_name": "Asha"}
    )

    assert response.status_code == 409
    assert "No available copy" in response.json()["detail"]


def test_get_unknown_loan_returns_404():
    client = TestClient(create_app(make_service()))

    response = client.get("/loans/unknown-loan")

    assert response.status_code == 404
    assert "was not found" in response.json()["detail"]


def test_return_endpoint_returns_updated_loan():
    service = make_service([("Python", "Guido van Rossum", "isbn-1")])
    client = TestClient(create_app(service))
    loan = client.post(
        "/checkout", json={"isbn": "isbn-1", "borrower_name": "Asha"}
    ).json()

    response = client.post(f"/return/{loan['loan_id']}")

    assert response.status_code == 200
    assert response.json()["returned"] is True


def test_books_endpoint_lists_all_books():
    service = create_seeded_service()
    client = TestClient(create_app(service))

    response = client.get("/books")

    assert response.status_code == 200
    assert len(response.json()) >= 20
    assert {"title", "author", "isbn"}.issubset(response.json()[0])


def test_search_orders_exact_title_before_partial_title():
    service = make_service(
        [
            ("Learning Python", "Mark Lutz", "isbn-partial"),
            ("Python", "Guido van Rossum", "isbn-exact"),
        ]
    )
    client = TestClient(create_app(service))

    response = client.get("/books/search", params={"q": "python"})
    results = response.json()

    assert response.status_code == 200
    assert results[0]["title"] == "Python"
    assert results[0]["relevance_score"] == 10
    assert results[1]["title"] == "Learning Python"
    assert results[1]["relevance_score"] == 5


def test_common_word_search_returns_multiple_relevant_books():
    client = TestClient(create_app(create_seeded_service()))

    response = client.get("/books/search", params={"q": "data"})

    assert response.status_code == 200
    assert len(response.json()) >= 5
    assert all("data" in result["title"].casefold() for result in response.json())


def test_search_is_case_insensitive_and_ignores_query_whitespace():
    client = TestClient(create_app(create_seeded_service()))

    lower = client.get("/books/search", params={"q": "  pYtHoN  "})
    upper = client.get("/books/search", params={"q": "PYTHON"})

    assert lower.status_code == 200
    assert [item["isbn"] for item in lower.json()] == [
        item["isbn"] for item in upper.json()
    ]
    assert lower.json()[0]["title"] == "Python"


def test_search_returns_at_most_ten_results():
    books = [
        (f"Python Guide {index}", f"Author {index}", f"isbn-{index}")
        for index in range(15)
    ]
    client = TestClient(create_app(make_service(books)))

    response = client.get("/books/search", params={"q": "python"})

    assert response.status_code == 200
    assert len(response.json()) == 10


def test_empty_and_whitespace_search_queries_are_handled():
    client = TestClient(create_app(create_seeded_service()))

    empty = client.get("/books/search", params={"q": ""})
    whitespace = client.get("/books/search", params={"q": "   "})

    assert empty.status_code == 422
    assert whitespace.status_code == 200
    assert whitespace.json() == []


def test_invalid_checkout_request_returns_validation_error():
    client = TestClient(create_app(create_seeded_service()))

    response = client.post("/checkout", json={"isbn": "", "borrower_name": "Asha"})

    assert response.status_code == 422


def test_sqlite_api_persists_loans_across_app_instances(tmp_path):
    database_path = tmp_path / "api-persistence.sqlite3"
    first_client = TestClient(
        create_app(storage_backend="sqlite", database_path=str(database_path))
    )
    with first_client:
        books = first_client.get("/books")
        assert books.status_code == 200
        assert len(books.json()) == 24

        checkout = first_client.post(
            "/checkout",
            json={"isbn": "978-1593279288", "borrower_name": "Asha"},
        )
        assert checkout.status_code == 201
        loan_id = checkout.json()["loan_id"]

    second_client = TestClient(
        create_app(storage_backend="sqlite", database_path=str(database_path))
    )
    with second_client:
        loan = second_client.get(f"/loans/{loan_id}")
        sold_out = second_client.post(
            "/checkout",
            json={"isbn": "978-1593279288", "borrower_name": "Ravi"},
        )

    assert loan.status_code == 200
    assert loan.json()["borrower_name"] == "Asha"
    assert sold_out.status_code == 409


def test_stats_endpoint_reports_real_search_cache_counters():
    client = TestClient(create_app(create_seeded_service()))

    client.get("/books/search", params={"q": "python"})
    client.get("/books/search", params={"q": "python"})
    response = client.get("/stats")

    assert response.status_code == 200
    assert response.json() == {
        "hits": 1,
        "misses": 1,
        "current_size": 1,
        "max_size": 128,
    }


def test_default_api_configuration_creates_sqlite_database(monkeypatch, tmp_path):
    database_path = tmp_path / "default.sqlite3"
    monkeypatch.delenv("STORAGE_BACKEND", raising=False)
    monkeypatch.setenv("DATABASE_PATH", str(database_path))
    client = TestClient(create_app())

    response = client.get("/books")

    assert response.status_code == 200
    assert len(response.json()) == 24
    assert database_path.exists()
