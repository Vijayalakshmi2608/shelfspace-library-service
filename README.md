# ShelfSpace – Library Lending Service

ShelfSpace is a beginner-friendly library lending service developed as part of my SkillMe SDE Internship. The project has grown in three small steps: Week 1 added the book, copy, and loan models with checkout and return rules; Week 2 added a FastAPI API and relevance-ranked search; Week 3 adds SQLite persistence, a bounded LRU search cache, and database-safe concurrent checkout.

## Technology

- Python 3.10+
- FastAPI and Pydantic for HTTP routes and validation
- Uvicorn as the development server
- SQLite through Python's built-in `sqlite3` module
- Pytest and FastAPI `TestClient`

## Project structure

```text
shelfspace-library-service/  # repository root
├── api.py                   # FastAPI endpoints and HTTP error mapping
├── cache.py                 # thread-safe LRU cache and counters
├── exceptions.py            # domain exceptions
├── library_service.py       # lending, search, persistence coordination
├── models.py                # Book, Copy, and Loan dataclasses
├── seed_data.py             # 24 demo books, seeded idempotently
├── database.py              # SQLite schema, connections, and transactions
├── sqlite_repositories.py   # SQLite book/copy and loan repositories
├── sqlite_store.py          # backward-compatible imports
├── storage.py               # environment-based repository selection
├── store.py                 # in-memory repositories
├── tests/
│   ├── test_api.py          # Week 2 API and SQLite integration tests
│   ├── test_library_service.py  # Week 1 service tests
│   ├── test_persistence.py  # SQLite persistence and concurrency tests
│   └── test_cache.py        # LRU and cache-invalidation tests
├── README.md
├── requirements.txt
├── pytest.ini
└── .gitignore
```

## Installation and running

From the repository root, create a virtual environment, activate it, and install dependencies:

```bash
python -m venv .venv
# macOS/Linux
source .venv/bin/activate
# Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Start the API:

```bash
uvicorn api:app --reload
```

The API is at <http://127.0.0.1:8000>; interactive Swagger documentation is at <http://127.0.0.1:8000/docs>. The default configuration uses SQLite and creates `shelfspace.db` in the current working directory. The demo catalog is inserted on startup without resetting copies that are already checked out.

### Storage configuration

`storage.py` selects the repository implementation. SQLite is the development default; memory mode is available for quick local runs and isolated tests.

| Environment variable | Default | Purpose |
|---|---|---|
| `STORAGE_BACKEND` | `sqlite` | Select `sqlite` or `memory` |
| `DATABASE_PATH` | `shelfspace.db` | SQLite file path (relative paths are supported) |
| `SQLITE_BUSY_TIMEOUT` | `5` | SQLite lock wait time in seconds |
| `SEARCH_CACHE_SIZE` | `128` | Maximum number of cached searches |

For example, on macOS/Linux:

```bash
export STORAGE_BACKEND=sqlite
export DATABASE_PATH=./data/shelfspace.db
export SQLITE_BUSY_TIMEOUT=5
export SEARCH_CACHE_SIZE=128
uvicorn api:app --reload
```

Choose the in-memory repositories with `export STORAGE_BACKEND=memory`. Restarting in memory mode clears the catalog and loans; SQLite mode retains them in the configured database file.

## Repository and database design

`BookRepository` and `LoanRepository` remain the in-memory implementations used by tests. `SqliteBookRepository` and `SqliteLoanRepository`, defined in `sqlite_repositories.py`, implement the same operations using the shared `SQLiteDatabase` connection manager in `database.py`. Repository methods handle storage and retrieval; `LibraryService` still owns lending rules and search ranking. Each database operation opens and closes its own connection. Connections enable `PRAGMA foreign_keys = ON` and use the configured busy timeout.

The schema has three tables:

- `books`: `isbn` primary key, with required title and author.
- `copies`: `copy_id` primary key, ISBN foreign key, and an availability flag constrained to 0 or 1.
- `loans`: `loan_id` primary key, copy foreign key, borrower, ISO-format due date, and a returned flag constrained to 0 or 1.

A partial unique index permits at most one active (not returned) loan per copy. The foreign keys prevent copies without books and loans without copies.

```mermaid
erDiagram
   BOOKS ||--o{ COPIES : has
   COPIES ||--o{ LOANS : appears_in
   BOOKS {
     string isbn PK
     string title
     string author
   }
   COPIES {
     string copy_id PK
     string isbn FK
     boolean is_available
   }
   LOANS {
     string loan_id PK
     string copy_id FK
     string borrower_name
     date due_date
     boolean returned
   }
```

## Checkout safety and caching

Checkout runs inside a SQLite `BEGIN IMMEDIATE` transaction. SQLite obtains its write reservation before the service reads available copies; if two requests compete for the last copy, the second waits, then sees no available copy and receives `NoCopyAvailableError` (HTTP 409). The transaction includes marking the copy unavailable and inserting the loan, and rolls back if any step fails. Return updates the loan and copy in one transaction as well.

Search uses a separate, thread-safe `LRUCache` backed by `collections.OrderedDict`. Queries are trimmed and case-folded before becoming cache keys. Cached results are deep-copied on both write and read so callers cannot mutate the stored results. On a cache miss, relevance remains: exact title +10, title substring +5 (not combined with the exact-title score), and author substring +3. Results are sorted high-to-low and limited to 10. Successful checkout and return clear cached searches; failed operations do not. The cache tracks hits, misses, current size, and maximum capacity for internal inspection and tests.

## API endpoints

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/checkout` | Check out a copy by ISBN |
| `POST` | `/return/{loan_id}` | Return a borrowed copy |
| `GET` | `/books` | List all catalog books |
| `GET` | `/loans/{loan_id}` | Retrieve loan details |
| `GET` | `/books/search?q=python` | Search books by title or author relevance |

Unavailable copies return `409 Conflict`; unknown loans return `404 Not Found`; invalid request data returns `422 Unprocessable Entity`. Error responses use a readable `detail` field and do not expose tracebacks.

Example checkout:

```bash
curl -X POST http://127.0.0.1:8000/checkout \
  -H 'Content-Type: application/json' \
  -d '{"isbn":"978-1593279288","borrower_name":"Asha"}'
```

Example search:

```bash
curl 'http://127.0.0.1:8000/books/search?q=python'
```

## Tests

Run all Week 1, Week 2, and Week 3 tests:

```bash
pytest -v
```

The API tests use FastAPI `TestClient`. Persistence and cache tests use temporary file-based SQLite databases and verify reopening, query avoidance, invalidation, sold-out handling, foreign keys, rollback, and two competing checkout threads. SQLite connections are operation-scoped and closed automatically; pytest removes each test's temporary directory.
