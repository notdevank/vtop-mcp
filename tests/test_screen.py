"""The generic screen reader, the menu map, and the two money screens."""

from __future__ import annotations

from pathlib import Path

import pytest

from vtop_mcp import menu
from vtop_mcp.errors import ParseFailed
from vtop_mcp.parsers import parse_library_dues, parse_online_transfers, parse_screen
from vtop_mcp.parsers.html import document, text

FIXTURES = Path(__file__).parent / "fixtures"


def _real(name: str) -> str:
    return (FIXTURES / f"real_{name}.html").read_text()


# --------------------------------------------------------------------- menu
def test_menu_has_every_item():
    assert len(menu.MENU) == 116
    assert len(menu.BY_ROUTE) == 116


def test_menu_groups():
    grouped = menu.by_group()
    assert grouped["Academics"]
    assert sum(len(items) for items in grouped.values()) == 116
    assert len(grouped) == 9


def test_lookup_by_label_and_route():
    assert menu.lookup("Marks").route == "examinations/StudentMarkView"
    assert menu.lookup("finance/libraryPayments").label == "Library Due"


def test_lookup_is_case_insensitive():
    assert menu.lookup("exam schedule").group == "Examinations"


def test_lookup_unknown_route_names_the_problem():
    with pytest.raises(KeyError) as caught:
        menu.lookup("definitely not a screen")
    assert "No menu item" in str(caught.value)


def test_menu_items_carry_a_full_path():
    item = menu.lookup("Marks")
    assert item.path == "/vtop/examinations/StudentMarkView"


# ------------------------------------------------------------------- screens
def test_screen_reads_tables():
    screen = parse_screen(_real("conduct"), route="examinations/malpracticePunishmentDetails")
    assert screen.tables
    assert any("Malpractice" in " ".join(table.headers) for table in screen.tables)
    assert screen.tables[0].rows


def test_screen_redacts_credential_columns():
    """The Credentials screen returns real passwords; the reader must never pass them on."""
    screen = parse_screen(_real("credentials"), route="proctor/viewStudentCredentials")
    assert screen.redacted is True
    flat = " ".join(cell for table in screen.tables for row in table.rows for cell in row)
    assert "«redacted»" in flat
    # No cell in a credential column may survive with content.
    for table in screen.tables:
        for row in table.rows:
            for header, cell in zip(table.headers, row):
                if "credential" in header.lower() or "password" in header.lower():
                    assert cell in {"«redacted»", ""}


def test_screen_on_a_page_with_no_tables_still_reads_text():
    screen = parse_screen(_real("class_messages"), route="academics/common/StudentClassMessage")
    assert "No Messages Sent by Faculty" in screen.text


def test_text_ignores_style_and_script():
    markup = "<div><style>.x{color:red}</style><script>var a=1</script>Hello</div>"
    assert text(document(markup)) == "Hello"


def test_screen_details_skip_page_prose():
    screen = parse_screen(_real("library"))
    for value in screen.details.values():
        assert len(value) <= 300


# ------------------------------------------------------------------- library
def test_library_dues():
    dues = parse_library_dues(_real("library"))
    assert dues["koha"] == pytest.approx(165.0)
    assert dues["libsys"] == pytest.approx(0.0)
    assert dues["total"] == pytest.approx(165.0)


def test_library_without_amounts_fails_loudly():
    with pytest.raises(ParseFailed):
        parse_library_dues("<div>nothing</div>")


# ------------------------------------------------------------------ transfers
def test_transfer_page_reports_not_configured():
    result = parse_online_transfers(_real("transfers"))
    assert result["configured"] is False
    assert result["transactions"] == []


def test_transfer_student_block_is_kept_small():
    result = parse_online_transfers(_real("transfers"))
    assert result["student"]["Student Name"] == "STUDENT ONE"
    assert all(len(value) < 80 for value in result["student"].values())
