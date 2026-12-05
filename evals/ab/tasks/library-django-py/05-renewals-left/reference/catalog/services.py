"""Loan rules. Views call these; only these change loans."""

from __future__ import annotations

from datetime import date, timedelta

from catalog.models import Book, Loan, Member
from minidjango import timezone
from minidjango.conf import settings


class LoanError(Exception):
    """A loan rule says no (sent as 409)."""


def open_loans(member: Member) -> list[Loan]:
    return [loan for loan in Loan.objects.filter(member_id=member.id) if loan.is_open]


def is_overdue(loan: Loan, today: date | None = None) -> bool:
    return loan.is_open and loan.due_on < (today or timezone.localdate())


def borrow(book: Book, member: Member) -> Loan:
    if any(loan.is_open for loan in Loan.objects.filter(book_id=book.id)):
        raise LoanError("book is already on loan")
    if len(open_loans(member)) >= settings.MAX_OPEN_LOANS:
        raise LoanError("loan limit reached")
    today = timezone.localdate()
    return Loan.objects.create(
        book_id=book.id,
        member_id=member.id,
        borrowed_on=today,
        due_on=today + timedelta(days=settings.LOAN_DAYS),
    )


def return_loan(loan: Loan) -> Loan:
    if not loan.is_open:
        raise LoanError("loan is already returned")
    loan.returned_on = timezone.localdate()
    loan.save()
    return loan


def renew(loan: Loan) -> Loan:
    if not loan.is_open:
        raise LoanError("loan is already returned")
    if loan.renewals >= settings.MAX_RENEWALS:
        raise LoanError("renewal limit reached")
    if is_overdue(loan):
        raise LoanError("loan is overdue")
    loan.due_on = loan.due_on + timedelta(days=settings.RENEW_DAYS)
    loan.renewals += 1
    loan.save()
    return loan


def renewals_left(loan: Loan) -> int:
    return max(settings.MAX_RENEWALS - loan.renewals, 0)
