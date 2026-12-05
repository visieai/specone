from __future__ import annotations

from catalog import forms, services
from catalog.exports import csv_response
from catalog.models import Book, Loan, Member
from catalog.responses import conflict, invalid
from catalog.serializers import book_data, loan_data, member_data
from minidjango.decorators import require_http_methods
from minidjango.http import Http404, HttpRequest, HttpResponse, JsonResponse


def _get(model, pk):  # noqa: ANN001, ANN202 (any model)
    try:
        return model.objects.get(id=pk)
    except model.DoesNotExist:
        raise Http404 from None


@require_http_methods(["GET", "POST"])
def book_list(request: HttpRequest) -> JsonResponse:
    if request.method == "GET":
        return JsonResponse([book_data(b) for b in Book.objects.all()], safe=False)
    try:
        book = Book.objects.create(**forms.clean_book(forms.read_json(request)))
    except forms.ValidationError as err:
        return invalid(err)
    return JsonResponse(book_data(book), status=201)


@require_http_methods(["GET"])
def book_detail(request: HttpRequest, pk: int) -> JsonResponse:
    return JsonResponse(book_data(_get(Book, pk)))


@require_http_methods(["GET", "POST"])
def member_list(request: HttpRequest) -> JsonResponse:
    if request.method == "GET":
        return JsonResponse([member_data(m) for m in Member.objects.all()], safe=False)
    try:
        data = forms.clean_member(forms.read_json(request))
    except forms.ValidationError as err:
        return invalid(err)
    if Member.objects.filter(email=data["email"]):
        return conflict("a member with this email already exists")
    return JsonResponse(member_data(Member.objects.create(**data)), status=201)


@require_http_methods(["GET"])
def member_detail(request: HttpRequest, pk: int) -> JsonResponse:
    return JsonResponse(member_data(_get(Member, pk)))


@require_http_methods(["GET"])
def member_loans(request: HttpRequest, pk: int) -> JsonResponse:
    member = _get(Member, pk)
    return JsonResponse(
        [loan_data(x) for x in Loan.objects.filter(member_id=member.id)], safe=False
    )


@require_http_methods(["GET", "POST"])
def loan_list(request: HttpRequest) -> JsonResponse:
    if request.method == "GET":
        return JsonResponse([loan_data(x) for x in Loan.objects.all()], safe=False)
    try:
        data = forms.clean_loan(forms.read_json(request))
    except forms.ValidationError as err:
        return invalid(err)
    book, member = _get(Book, data["book_id"]), _get(Member, data["member_id"])
    try:
        loan = services.borrow(book, member)
    except services.LoanError as err:
        return conflict(str(err))
    return JsonResponse(loan_data(loan), status=201)


@require_http_methods(["GET"])
def loan_detail(request: HttpRequest, pk: int) -> JsonResponse:
    return JsonResponse(loan_data(_get(Loan, pk)))


@require_http_methods(["POST"])
def loan_return(request: HttpRequest, pk: int) -> JsonResponse:
    try:
        return JsonResponse(loan_data(services.return_loan(_get(Loan, pk))))
    except services.LoanError as err:
        return conflict(str(err))


@require_http_methods(["POST"])
def loan_renew(request: HttpRequest, pk: int) -> JsonResponse:
    try:
        return JsonResponse(loan_data(services.renew(_get(Loan, pk))))
    except services.LoanError as err:
        return conflict(str(err))


@require_http_methods(["GET"])
def book_export(request: HttpRequest) -> HttpResponse:
    rows = [book_data(b) for b in Book.objects.all()]
    return csv_response("books.csv", ["id", "title", "author"], rows)


@require_http_methods(["GET"])
def member_export(request: HttpRequest) -> HttpResponse:
    rows = [
        {**member_data(m), "open_loans": len(services.open_loans(m))}
        for m in Member.objects.all()
    ]
    return csv_response("members.csv", ["id", "name", "email", "open_loans"], rows)


@require_http_methods(["GET"])
def loan_export(request: HttpRequest) -> HttpResponse:
    rows = []
    for loan in Loan.objects.all():
        row = loan_data(loan)
        row["book_title"] = Book.objects.get(id=loan.book_id).title
        row["member_name"] = Member.objects.get(id=loan.member_id).name
        rows.append(row)
    columns = [
        "id",
        "book_title",
        "member_name",
        "borrowed_on",
        "due_on",
        "returned_on",
    ]
    return csv_response("loans.csv", columns, rows)
