"""CWE-547 guard: no hard-coded numbers anywhere in the app's code.

Checks every Python file of the app: book-aid/*.py and book-aid/scraper/*.py,
so every component (scraper, PriceSort, BookFilter, BookRecommender, ...) and
any file added later. Test files are left out, since tests need literal sample
values such as prices.

Every number in these files must either be 0 or 1, or be a named module-level
constant (UPPER_CASE = ...). Security values belong in security_settings.py and
config/*.json. If this test fails, give the number a name or move it to the
SecurityPolicy.
"""

import ast
from pathlib import Path

import pytest

APP_DIR = Path(__file__).resolve().parent.parent
APP_CODE_FOLDERS = (APP_DIR, APP_DIR / "scraper")
CHECKED_FILES = sorted(path for folder in APP_CODE_FOLDERS for path in folder.glob("*.py"))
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


@pytest.mark.parametrize("path", CHECKED_FILES, ids=lambda path: str(path.relative_to(APP_DIR)))
def test_file_has_no_magic_numbers(path):
    assert magic_numbers(path) == []


def test_every_component_is_checked():
    names = {path.name for path in CHECKED_FILES}
    components = {"app.py", "price_sort.py", "book_filter.py", "book_keyword_filter.py", "security_settings.py"}
    assert components <= names and "service.py" in names


def test_test_files_are_not_checked():
    assert not any("tests" in path.parts for path in CHECKED_FILES)


def test_scanner_catches_a_magic_number(tmp_path):
    bad = tmp_path / "bad.py"
    bad.write_text("def wait():\n    return 30\n", encoding="utf-8")
    assert magic_numbers(bad) == ["bad.py:2 uses 30"]


def test_scanner_allows_named_constants(tmp_path):
    good = tmp_path / "good.py"
    good.write_text("TIMEOUT_SECONDS = 30\n\ndef wait():\n    return TIMEOUT_SECONDS\n", encoding="utf-8")
    assert magic_numbers(good) == []
