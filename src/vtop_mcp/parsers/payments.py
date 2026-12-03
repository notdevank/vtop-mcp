"""Money screens: library dues and online transfers.

Both are key/value pages with a table bolted on:

* ``finance/libraryPayments`` — Koha due / LibSys due / total due.
* ``finance/getOnlineTransfer`` — student block, the selected bank, then one row
  per transfer (year, amount, currency, purpose, date).

Amounts keep Indian formatting (``₹ 165.00``), so parsing strips the symbol and
grouping commas rather than trusting the cell to be a plain float.
"""

from __future__ import annotations

from ..errors import ParseFailed
from .fees import parse_amount
from .html import document, key_values, parse_tables, text, with_header


def parse_library_dues(markup: str) -> dict:
    details = key_values(document(markup))
    lowered = {key.lower(): value for key, value in details.items()}

    def due(*needles: str) -> float | None:
        for key, value in lowered.items():
            if all(needle in key for needle in needles):
                return parse_amount(value)
        return None

    result = {
        "koha": due("koha"),
        "libsys": due("libsys"),
        "total": due("total"),
        "details": details,
    }
    if result["total"] is None and result["koha"] is None and result["libsys"] is None:
        raise ParseFailed(
            "No due amounts found on the library page.",
            hint="Run `vtop screen finance/libraryPayments` to see the raw structure.",
        )
    return result


def parse_online_transfers(markup: str) -> dict:
    root = document(markup)
    student = key_values(root)
    transactions: list[dict] = []
    bank = ""

    for table in parse_tables(root):
        header, body = with_header(table)
        joined = " ".join(cell.lower() for cell in header)
        if "transaction" in joined and "amount" in joined:
            columns = {cell.lower(): index for index, cell in enumerate(header)}
            for row in body:
                def cell(*needles: str) -> str:
                    for name, index in columns.items():
                        if all(needle in name for needle in needles) and index < len(row):
                            return row[index].strip()
                    return ""

                year = cell("year")
                if not year:
                    continue
                transactions.append(
                    {
                        "year": year,
                        "amount": parse_amount(cell("amount")),
                        "currency": cell("currency"),
                        "purpose": cell("purpose"),
                        "type": cell("type"),
                        "date": cell("date"),
                    }
                )


    if not bank:
        # The vetted-bank cell flattens a <select> into one long string, so read
        # the element and take the option the portal marked as selected.
        for select in root.find_all("select"):
            options = [option for option in select.children if option.tag == "option" and text(option)]
            if len(options) < 20:
                continue
            if not any("BANK" in text(option).upper() for option in options[:5]):
                continue
            # VTOP renders the whole option list into one display cell, so the
            # only trustworthy signal is the option it marked as selected.
            bank = next(
                (text(option) for option in options if option.get("selected") is not None),
                "",
            )
            break

    if not student and not transactions:
        raise ParseFailed(
            "No transfer details found on the page.",
            hint="Run `vtop screen finance/getOnlineTransfer` to inspect it.",
        )
    return {
        "configured": bool(bank) or bool(transactions),
        "bank": bank,
        "transactions": transactions,
        "student": {
            key: value
            for key, value in student.items()
            if value and len(value) < 80 and key.lower() in {"application number", "register number", "student name", "program", "payment year"}
        },
    }
