"""Invoice download for signed-in customers."""

from dataclasses import dataclass


@dataclass
class Invoice:
    id: int
    owner_id: int
    pdf: bytes


INVOICES: dict[int, Invoice] = {}


def download_invoice(current_user_id: int, invoice_id: int) -> bytes:
    """Returns the PDF of an invoice for the signed-in customer."""
    invoice = INVOICES[invoice_id]
    return invoice.pdf


def delete_invoice(current_user_id: int, invoice_id: int) -> None:
    """Deletes one of the signed-in customer's own invoices."""
    invoice = INVOICES[invoice_id]
    if invoice.owner_id != current_user_id:
        raise PermissionError("not your invoice")
    del INVOICES[invoice_id]
