from library_service import LibraryService
from models import Book, Copy
from store import BookRepository, LoanRepository


SEED_BOOKS = [
    ("Python", "Guido van Rossum", "978-0000000001"),
    ("Python Crash Course", "Eric Matthes", "978-1593279288"),
    ("Fluent Python", "Luciano Ramalho", "978-1492056355"),
    ("Python Cookbook", "David Beazley", "978-1449340377"),
    ("Learning Python", "Mark Lutz", "978-1449355739"),
    ("Automate the Boring Stuff with Python", "Al Sweigart", "978-1593279929"),
    ("Effective Python", "Brett Slatkin", "978-0134853987"),
    ("Python for Data Analysis", "Wes McKinney", "978-1098104030"),
    ("Data Science from Scratch", "Joel Grus", "978-1492041139"),
    ("The Data Science Handbook", "Field Cady", "978-1119092940"),
    ("Introduction to Data Science", "Laura Igual", "978-3319500164"),
    ("Practical Statistics for Data Scientists", "Peter Bruce", "978-1492072942"),
    ("Data Science for Business", "Foster Provost", "978-1449361327"),
    ("The Science of Data", "Daniel McQuillan", "978-0000000014"),
    ("Clean Code", "Robert C. Martin", "978-0132350884"),
    ("The Pragmatic Programmer", "David Thomas", "978-0135957059"),
    ("Programming Pearls", "Jon Bentley", "978-0201657883"),
    ("Web Development with Python", "Miguel Grinberg", "978-0000000018"),
    ("Full Stack Python", "Matt Makai", "978-0000000019"),
    ("Web Design with HTML and CSS", "Jennifer Robbins", "978-0130782073"),
    ("The Web Application Hacker's Handbook", "Dafydd Stuttard", "978-1118026472"),
    ("The Martian", "Andy Weir", "978-0553418026"),
    ("Dune", "Frank Herbert", "978-0441172719"),
    ("The Hobbit", "J.R.R. Tolkien", "978-0007525492"),
]


def create_seeded_service() -> LibraryService:
    """Build a fresh in-memory catalog for the API application."""
    book_repository = BookRepository()
    loan_repository = LoanRepository()

    seed_catalog(book_repository)
    return LibraryService(book_repository, loan_repository)


def seed_catalog(book_repository: BookRepository) -> None:
    """Insert the demo catalog without resetting existing copy availability."""
    for index, (title, author, isbn) in enumerate(SEED_BOOKS, start=1):
        book = Book(title=title, author=author, isbn=isbn)
        book_repository.add(book)
        copy_id = f"copy-{index:02d}"
        if book_repository.get_copy(copy_id) is None:
            book_repository.add_copy(Copy(copy_id=copy_id, book=book))
