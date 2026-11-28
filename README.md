# ShelfSpace – Library Lending Service

ShelfSpace is a small in-memory library lending service built as a Week 1 backend project at my SkillMe Internship. It models books, physical copies and loans, and keeps checkout and return rules in a service layer.

## Features

- Checkout an available copy by ISBN and assign a 14-day due date.
- Return a loan and make its copy available again.
- Report overdue loans using a caller-supplied date.
- Keep books, copies and loans in simple dictionary-backed repositories.

## Project structure

```text
shelfspace-library-service/  # repository root
├── exceptions.py
├── library_service.py
├── models.py
├── store.py
├── tests/
│   └── test_library_service.py
├── README.md
├── requirements.txt
├── pytest.ini
└── .gitignore
```

## Setup and tests

Use Python 3.9 or newer. From this directory, create and activate a virtual environment if desired, then install the test dependency and run the suite:

```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
python -m pip install -r requirements.txt
pytest -v
```

## Example workflow

```python
from models import Book, Copy
from store import BookRepository, LoanRepository
from library_service import LibraryService

books = BookRepository()
loans = LoanRepository()
book = Book("The Hobbit", "J.R.R. Tolkien", "978-0007525492")
books.add(book)
books.add_copy(Copy("copy-1", book))

library = LibraryService(books, loans)
loan = library.checkout(book.isbn, "Asha")
library.return_copy(loan.loan_id)
```

## Design notes

`Book`, `Copy` and `Loan` are dataclasses that hold domain data. `BookRepository` and `LoanRepository` are responsible for storing and retrieving objects; the book repository also provides small copy-specific methods. `LibraryService` applies the lending rules while using repository methods, so the repositories do not decide whether a checkout or return is valid. `NoCopyAvailableError` and `LoanNotFoundError` make common lookup failures understandable, while attempting to return a loan twice raises `ValueError`.
