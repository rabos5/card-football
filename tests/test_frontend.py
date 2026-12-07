"""Static checks for the vanilla JS frontend (no browser is available in CI)."""

import re
from html.parser import HTMLParser
from pathlib import Path

STATIC = Path(__file__).resolve().parent.parent / "static"
JS_FILES = sorted((STATIC / "js").glob("*.js"))


def html_ids() -> set[str]:
    found: set[str] = set()

    class Collect(HTMLParser):
        def handle_starttag(self, tag: str, attrs: list) -> None:
            for key, value in attrs:
                if key == "id":
                    found.add(value)

    Collect().feed((STATIC / "index.html").read_text())
    return found


def test_every_element_id_used_in_js_exists_in_html() -> None:
    ids = html_ids()
    used = set()
    for path in JS_FILES:
        used |= set(re.findall(r"""\$\(\s*["']([\w-]+)["']\s*\)""", path.read_text()))
    assert used, "expected to find $('id') lookups"
    missing = used - ids
    assert not missing, f"ids used in JS but missing from index.html: {sorted(missing)}"


def test_named_imports_match_exports() -> None:
    exports: dict[str, set[str]] = {}
    for path in JS_FILES:
        text = path.read_text()
        names = set(
            re.findall(r"export\s+(?:async\s+)?(?:function|const|let)\s+([\w$]+)", text)
        )
        exports[path.name] = names
    for path in JS_FILES:
        for names, module in re.findall(
            r'import\s*\{([^}]*)\}\s*from\s*"\./(\w+)\.js"', path.read_text()
        ):
            wanted = {n.strip() for n in names.split(",") if n.strip()}
            missing = wanted - exports[f"{module}.js"]
            assert not missing, (
                f"{path.name} imports {sorted(missing)} not exported by {module}.js"
            )


def test_no_innerhtml_and_no_html5_drag_api() -> None:
    for path in JS_FILES:
        code = re.sub(r"//.*", "", path.read_text())  # ignore comments
        assert "innerHTML" not in code, path.name
        assert "draggable" not in code and "dragstart" not in code, path.name


def test_index_loads_module_entry_and_css() -> None:
    html = (STATIC / "index.html").read_text()
    assert '<script type="module" src="/js/app.js">' in html
    assert "/css/app.css" in html


def test_key_handlers_never_return_a_value() -> None:
    """`el.onkeydown = (e) => cond && f()` returns false for other keys, which
    cancels the keystroke and makes a text box impossible to type in."""
    pattern = re.compile(r"\.onkey\w+\s*=\s*\([^)]*\)\s*=>\s*(?!\{)\S")
    for path in JS_FILES:
        assert not pattern.search(path.read_text()), path.name
