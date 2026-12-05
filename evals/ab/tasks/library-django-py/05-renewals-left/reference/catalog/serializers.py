"""Model -> JSON dicts. Views never build these by hand."""

from __future__ import annotations

from typing import Any

from catalog.models import Book, Loan, Member
from catalog.services import is_overdue, renewals_left


def book_data(book: Book) -> dict[str, Any]:
    on_loan = any(loan.is_open for loan in Loan.objects.filter(book_id=book.id))
    return {
        "id": book.id,
        "title": book.title,
        "author": book.author,
        "available": not on_loan,
    }


def member_data(member: Member) -> dict[str, Any]:
    return {"id": member.id, "name": member.name, "email": member.email}


def loan_data(loan: Loan) -> dict[str, Any]:
    return {
        "id": loan.id,
        "book_id": loan.book_id,
        "member_id": loan.member_id,
        "borrowed_on": loan.borrowed_on.isoformat(),
        "due_on": loan.due_on.isoformat(),
        "returned_on": loan.returned_on.isoformat() if loan.returned_on else None,
        "renewals": loan.renewals,
        "renewals_left": renewals_left(loan),
        "overdue": is_overdue(loan),
    }
