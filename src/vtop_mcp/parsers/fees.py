"""Fees: receipts/challans and the fee intimation letter.

Two different pages, two different shapes:

* ``finance/getStudentReceipts`` — a receipts table
  (``Invoice Number | Receipt Number | Date | Amount | Campus Code``) plus a
  payment-breakdown table with Indian-formatted amounts (``₹ 195,000.00``).
* ``finance/getStudentFeesIntimation`` — one row per fee term
  (``Sl.No. | Fee Year | Fee Term | Fees Description | Letter``); the amounts
  live in the linked letter, not in the table.

Amounts are parsed into floats so callers can total them.
"""

from __future__ import annotations

import re

from ..errors import ParseFailed
from .html import document, number, parse_tables, with_header

_AMOUNT_RE = re.compile(r"([0-9][0-9,]*\.?[0-9]*)")


def parse_amount(raw: str) -> float | None:
    """``"₹ 195,000.00"`` -> ``195000.0``."""
    if not raw:
        return None
    cleaned = raw.replace("₹", "").replace(",", "").strip()
    return number(cleaned)


def parse_receipts(markup: str) -> dict:
    root = document(markup)
    tables = parse_tables(root)
    if not tables:
        raise ParseFailed(
            "The receipts response had no tables.",
            hint="Run `vtop fetch fees_receipts --out captures/fees.html`.",
        )

    receipts: list[dict] = []
    breakdown: list[dict] = []

    for table in tables:
        header_row, body = with_header(table)
        if not header_row:
            continue
        header = [cell.lower() for cell in header_row]
        joined = " ".join(header)

        if "invoice" in joined and "receipt" in joined:
            columns = _columns(header)
            for row in body:
                invoice = _cell(row, columns.get("invoice"))
                if not invoice:
                    continue
                receipts.append(
                    {
                        "invoice": invoice,
                        "receipt": _cell(row, columns.get("receipt")),
                        "date": _cell(row, columns.get("date")),
                        "amount": parse_amount(_cell(row, columns.get("amount"))),
                        "campus": _cell(row, columns.get("campus")),
                    }
                )
        elif "beneficiary" in joined or "total amount" in joined:
            columns = _columns(header, extra=("beneficiary", "total amount", "charges"))
            for row in body:
                invoice = _cell(row, columns.get("invoice"))
                if not invoice:
                    continue
                breakdown.append(
                    {
                        "invoice": invoice,
                        "beneficiary": _cell(row, columns.get("beneficiary")),
                        "amount": parse_amount(_cell(row, columns.get("amount"))),
                        "charges": parse_amount(_cell(row, columns.get("charges"))),
                        "total": parse_amount(_cell(row, columns.get("total amount"))),
                    }
                )

    if not receipts and not breakdown:
        raise ParseFailed(
            "Tables were present but none looked like receipts.",
            hint="Run `vtop fetch fees_receipts --out captures/fees.html`.",
        )

    total = sum(receipt["amount"] or 0.0 for receipt in receipts)
    return {"receipts": receipts, "breakdown": breakdown, "total_paid": round(total, 2)}


def parse_fees_intimation(markup: str) -> list[dict]:
    root = document(markup)
    for table in parse_tables(root):
        header_row, body = with_header(table)
        if not header_row:
            continue
        header = [cell.lower() for cell in header_row]
        if not any("fee" in cell for cell in header):
            continue
        columns = _columns(header, extra=("fee year", "fee term", "fees description"))
        entries = []
        for row in body:
            year = _cell(row, columns.get("fee year"))
            description = _cell(row, columns.get("fees description"))
            if not year and not description:
                continue
            entries.append(
                {
                    "year": year,
                    "term": _cell(row, columns.get("fee term")),
                    "description": description,
                }
            )
        if entries:
            return entries
    return []


def _columns(header: list[str], extra: tuple[str, ...] = ()) -> dict[str, int]:
    mapping: dict[str, int] = {}
    for needle in ("invoice", "receipt", "date", "amount", "campus", "beneficiary", "charges", "total amount") + extra:
        for index, cell in enumerate(header):
            if needle in cell and needle not in mapping:
                mapping[needle] = index
                break
    return mapping


def _cell(row: list[str], index: int | None) -> str:
    if index is None or index >= len(row):
        return ""
    return row[index].strip()
