import os
from typing import List

from fastapi import FastAPI, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from cache import LRUCache
from exceptions import LoanNotFoundError, NoCopyAvailableError
from library_service import LibraryService
from models import Book, Loan
from seed_data import seed_catalog
from storage import create_repositories


class CheckoutRequest(BaseModel):
    isbn: str = Field(min_length=1, description="ISBN of the book to borrow")
    borrower_name: str = Field(min_length=1, description="Name of the borrower")


class BookResponse(BaseModel):
    title: str
    author: str
    isbn: str


class SearchBookResponse(BookResponse):
    relevance_score: int


class LoanResponse(BaseModel):
    loan_id: str
    isbn: str
    book_title: str
    borrower_name: str
    due_date: str
    returned: bool


class CacheStatsResponse(BaseModel):
    hits: int
    misses: int
    current_size: int
    max_size: int


def book_response(book: Book) -> BookResponse:
    return BookResponse(title=book.title, author=book.author, isbn=book.isbn)


def loan_response(loan: Loan) -> LoanResponse:
    return LoanResponse(
        loan_id=loan.loan_id,
        isbn=loan.copy.book.isbn,
        book_title=loan.copy.book.title,
        borrower_name=loan.borrower_name,
        due_date=loan.due_date.isoformat(),
        returned=loan.returned,
    )


def create_app(
    service: LibraryService | None = None,
    storage_backend: str | None = None,
    database_path: str | None = None,
    cache_size: int | None = None,
) -> FastAPI:
    """Create an API app; tests can inject a service or storage configuration."""
    if service is None:
        book_repository, loan_repository = create_repositories(
            backend=storage_backend,
            database_path=database_path,
        )
        seed_catalog(book_repository)
        configured_cache_size = (
            cache_size
            if cache_size is not None
            else int(os.getenv("SEARCH_CACHE_SIZE", "128"))
        )
        service = LibraryService(
            book_repository,
            loan_repository,
            search_cache=LRUCache(max_size=configured_cache_size),
        )

    application = FastAPI(
        title="ShelfSpace Library Lending Service",
        description="A persistent library catalog, lending, and search API.",
        version="3.0.0",
        debug=False,
    )

    @application.exception_handler(NoCopyAvailableError)
    async def no_copy_available_handler(
        request: Request, exc: NoCopyAvailableError
    ) -> JSONResponse:
        return JSONResponse(status_code=409, content={"detail": str(exc)})

    @application.exception_handler(LoanNotFoundError)
    async def loan_not_found_handler(
        request: Request, exc: LoanNotFoundError
    ) -> JSONResponse:
        return JSONResponse(status_code=404, content={"detail": str(exc)})

    @application.exception_handler(ValueError)
    async def invalid_operation_handler(
        request: Request, exc: ValueError
    ) -> JSONResponse:
        return JSONResponse(status_code=409, content={"detail": str(exc)})

    @application.get("/books", response_model=List[BookResponse])
    def list_books() -> List[BookResponse]:
        return [book_response(book) for book in service.list_books()]

    @application.post("/checkout", response_model=LoanResponse, status_code=201)
    def checkout(request: CheckoutRequest) -> LoanResponse:
        loan = service.checkout(request.isbn, request.borrower_name)
        return loan_response(loan)

    @application.post("/return/{loan_id}", response_model=LoanResponse)
    def return_book(loan_id: str) -> LoanResponse:
        service.return_copy(loan_id)
        return loan_response(service.get_loan(loan_id))

    @application.get("/loans/{loan_id}", response_model=LoanResponse)
    def get_loan(loan_id: str) -> LoanResponse:
        return loan_response(service.get_loan(loan_id))

    @application.get("/books/search", response_model=List[SearchBookResponse])
    def search_books(
        q: str = Query(min_length=1, max_length=100, description="Search title or author")
    ) -> List[SearchBookResponse]:
        results = service.search_books(q)
        return [
            SearchBookResponse(
                title=book.title,
                author=book.author,
                isbn=book.isbn,
                relevance_score=score,
            )
            for book, score in results
        ]

    @application.get("/stats", response_model=CacheStatsResponse)
    def cache_stats() -> CacheStatsResponse:
        return CacheStatsResponse(**service.cache_stats())

    return application


app = create_app()
