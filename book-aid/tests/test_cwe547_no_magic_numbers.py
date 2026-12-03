"""CWE-547 guard: no hard-coded numbers in the scraper or PriceSort code.

Every number in these files must either be 0 or 1, or be a named module-level
constant (UPPER_CASE = ...). Security values belong in security_settings.py and
config/*.json. If this test fails, give the number a name or move it to the
SecurityPolicy.
"""

import ast
from pathlib import Path

import pytest

APP_DIR = Path(__file__).resolve().parent.parent
CHECKED_FILES = sorted(
    [APP_DIR / name for name in ("listing.py", "validation.py", "database.py", "price_sort.py", "isbn.py", "app.py")]
    + list((APP_DIR / "scraper").glob("*.py"))
)
ALLOWED_NUMBERS = {0, 1}


def named_constant_values(tree: ast.Module) -> set[int]:
    """ids of nodes inside module-level UPPER_CASE = ... assignments."""
    inside = set()
    for statement in tree.body:
        targets = statement.targets if isinstance(statement, ast.Assign) else []
        if targets and all(isinstance(t, ast.Name) and t.id.isupper() for t in targets):
            inside.update(id(node) for node in ast.walk(statement))
    return inside


def magic_numbers(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    allowed_nodes = named_constant_values(tree)
    return [
        f"{path.name}:{node.lineno} uses {node.value!r}"
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant)
        and type(node.value) in (int, float)
        and node.value not in ALLOWED_NUMBERS
        and id(node) not in allowed_nodes
    ]


@pytest.mark.parametrize("path", CHECKED_FILES, ids=lambda path: path.name)
def test_file_has_no_magic_numbers(path):
    assert magic_numbers(path) == []


def test_scanner_catches_a_magic_number(tmp_path):
    bad = tmp_path / "bad.py"
    bad.write_text("def wait():\n    return 30\n", encoding="utf-8")
    assert magic_numbers(bad) == ["bad.py:2 uses 30"]


def test_scanner_allows_named_constants(tmp_path):
    good = tmp_path / "good.py"
    good.write_text("TIMEOUT_SECONDS = 30\n\ndef wait():\n    return TIMEOUT_SECONDS\n", encoding="utf-8")
    assert magic_numbers(good) == []
