class NoCopyAvailableError(Exception):
    """Raised when a book has no copy available for checkout."""

    def __init__(self, isbn: str) -> None:
        super().__init__(f"No available copy found for ISBN {isbn}.")


class LoanNotFoundError(Exception):
    """Raised when a requested loan does not exist."""

    def __init__(self, loan_id: str) -> None:
        super().__init__(f"Loan {loan_id} was not found.")
