from typing import List

from fastapi import FastAPI, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from exceptions import LoanNotFoundError, NoCopyAvailableError
from library_service import LibraryService
from models import Book, Loan
from seed_data import create_seeded_service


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


def create_app(service: LibraryService | None = None) -> FastAPI:
    """Create an API instance; tests can supply an isolated service."""
    library_service = service or create_seeded_service()
    application = FastAPI(
        title="ShelfSpace Library Lending Service",
        description="A small in-memory library catalog, lending, and search API.",
        version="2.0.0",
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
        return [book_response(book) for book in library_service.list_books()]

    @application.post("/checkout", response_model=LoanResponse, status_code=201)
    def checkout(request: CheckoutRequest) -> LoanResponse:
        loan = library_service.checkout(request.isbn, request.borrower_name)
        return loan_response(loan)

    @application.post("/return/{loan_id}", response_model=LoanResponse)
    def return_book(loan_id: str) -> LoanResponse:
        library_service.return_copy(loan_id)
        return loan_response(library_service.get_loan(loan_id))

    @application.get("/loans/{loan_id}", response_model=LoanResponse)
    def get_loan(loan_id: str) -> LoanResponse:
        return loan_response(library_service.get_loan(loan_id))

    @application.get("/books/search", response_model=List[SearchBookResponse])
    def search_books(
        q: str = Query(min_length=1, max_length=100, description="Search title or author")
    ) -> List[SearchBookResponse]:
        results = library_service.search_books(q)
        return [
            SearchBookResponse(
                title=book.title,
                author=book.author,
                isbn=book.isbn,
                relevance_score=score,
            )
            for book, score in results
        ]

    return application


app = create_app()
