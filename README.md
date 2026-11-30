# ShelfSpace – Library Lending Service

ShelfSpace is a beginner-friendly, in-memory library lending service developed as part of my SkillMe SDE Internship. Week 1 introduced the book, copy, and loan models with a layered service and repositories. Week 2 adds a FastAPI REST API and relevance-ranked catalog search while preserving the original checkout and return behavior.

## Technology

- Python 3.10+
- FastAPI and Pydantic for the REST API and validation
- Uvicorn as the development server
- Pytest and FastAPI TestClient for unit and API tests

## Project structure

```text
shelfspace-library-service/  # repository root
├── api.py                   # FastAPI application, schemas, and HTTP error mapping
├── exceptions.py            # domain exceptions
├── library_service.py       # checkout, return, retrieval, and search logic
├── models.py                # Book, Copy, and Loan dataclasses
├── seed_data.py             # demonstration catalog (24 books)
├── store.py                 # in-memory repositories
├── tests/
│   ├── test_api.py          # REST API integration tests
│   └── test_library_service.py  # Week 1 service unit tests
├── README.md
├── requirements.txt
├── pytest.ini
└── .gitignore
```

## Install and run

From the repository root, create a virtual environment, activate it, and install the dependencies:

```bash
python -m venv .venv
# macOS/Linux
source .venv/bin/activate
# Windows PowerShell: .venv\\Scripts\\Activate.ps1
python -m pip install -r requirements.txt
```

Start the development server:

```bash
uvicorn api:app --reload
```

The API is available at <http://127.0.0.1:8000>. FastAPI's interactive API documentation is at <http://127.0.0.1:8000/docs>.

The API starts with a fresh in-memory catalog of 24 books. Data is reset when the process restarts.

## API endpoints

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/checkout` | Check out a copy by ISBN |
| `POST` | `/return/{loan_id}` | Return a borrowed copy |
| `GET` | `/books` | List catalog books |
| `GET` | `/loans/{loan_id}` | Retrieve a loan |
| `GET` | `/books/search?q=python` | Search books by title or author relevance |

A successful checkout returns `201 Created` with the loan details. If no copy is available, checkout returns `409 Conflict`. An unknown loan returns `404 Not Found`. Invalid request fields and an empty search parameter are rejected with `422 Unprocessable Entity`. Error responses contain a readable `detail` message, not an internal traceback.

### Example checkout and return

```bash
curl -X POST http://127.0.0.1:8000/checkout \\
  -H 'Content-Type: application/json' \\
  -d '{"isbn":"978-1593279288","borrower_name":"Asha"}'
```

A successful response looks like this (the loan ID and date vary):

```json
{
  "loan_id": "generated-loan-id",
  "isbn": "978-1593279288",
  "book_title": "Python Crash Course",
  "borrower_name": "Asha",
  "due_date": "2026-12-14",
  "returned": false
}
```

Use the returned `loan_id` to inspect or return the loan:

```bash
curl http://127.0.0.1:8000/loans/LOAN_ID
curl -X POST http://127.0.0.1:8000/return/LOAN_ID
```

### Search and relevance

Search uses case-insensitive substring matching after trimming whitespace. Each book receives a score: exact title match adds **10** points; otherwise, a title containing the query adds **5**; an author containing the query independently adds **3**. The title scores do not stack, so an exact title does not receive both title bonuses. Results with a positive score are sorted from highest to lowest and capped at 10. The API includes `relevance_score` with each result to make ranking visible during demos.

```bash
curl 'http://127.0.0.1:8000/books/search?q=python'
```

For the query `python`, the exact title `Python` scores 10 and ranks ahead of titles such as `Python Crash Course` (5), unless an independent author match contributes additional points. The seeded catalog includes multiple overlapping Python and Data titles for comparison.

## Tests

Run all Week 1 unit tests and Week 2 API tests from the repository root:

```bash
pytest -v
```

API tests use FastAPI `TestClient` with a fresh in-memory service per test; they do not share or alter the running application's catalog. The existing Week 1 tests remain in `tests/test_library_service.py`, separate from `tests/test_api.py`.

## Design notes

The dataclasses hold domain data. The dictionary-backed repositories only store and retrieve books, copies, and loans. `LibraryService` owns lending and search behavior and accesses the repositories through their methods. `api.py` translates validated HTTP requests into service calls, shapes JSON responses, and maps domain exceptions to HTTP status codes. Seed records live separately in `seed_data.py` so the catalog is easy to adjust without mixing sample data into business logic.
