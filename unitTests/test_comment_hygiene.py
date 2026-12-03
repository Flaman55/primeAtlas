"""
test_comment_hygiene.py -- comments and docstrings describe what the code does now, not the
story of how it got there: none of them matches STORY_PHRASE (a fix named with "the" or
"this" in front).

  A. The scanner finds the phrase in a `#` comment, a docstring, a C comment, and not in a
     string the code uses, nor in a word that only contains "fix" (prefix, suffix).
  B. No tracked file under the scanned folders has such a comment or docstring.

Usage:
    python unitTests\\test_comment_hygiene.py
"""
import ast
import io
import os
import re
import subprocess
import sys
import tokenize

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
_REPO_ROOT = os.path.dirname(_SCRIPT_DIR)

SCANNED_FOLDERS = ("prime_sieve", "constellation", "primeatlas", "installer", "tests",
                   "unitTests", "prime_atlas_v1.py", "prime_atlas_v2.py",
                   "startup_dependency_check.py")
"""The folders and top-level files whose comments are written in the present tense."""

STORY_PHRASE = re.compile(r"\b(the|this) fix\b", re.IGNORECASE)
C_SUFFIXES = (".c", ".h")

failures = []


def check(condition, message):
    if not condition:
        failures.append(message)
        print(f"FAIL: {message}")
    else:
        print(f"ok:   {message}")


def python_comment_lines(source):
    """(line, text) of every `#` comment and every docstring in `source`."""
    lines = []
    for token in tokenize.generate_tokens(io.StringIO(source).readline):
        if token.type == tokenize.COMMENT:
            lines.append((token.start[0], token.string))
    for node in ast.walk(ast.parse(source)):
        body = getattr(node, "body", None)
        if not isinstance(body, list):
            continue
        for statement in body:
            if isinstance(statement, ast.Expr) and isinstance(statement.value, ast.Constant) \
                    and isinstance(statement.value.value, str):
                for offset, text in enumerate(statement.value.value.splitlines()):
                    lines.append((statement.lineno + offset, text))
    return lines


def c_comment_lines(source):
    """(line, text) of every `/* */` and `//` comment in `source`."""
    lines = []
    for match in re.finditer(r"/\*.*?\*/|//[^\n]*", source, re.DOTALL):
        first = source.count("\n", 0, match.start()) + 1
        for offset, text in enumerate(match.group().splitlines()):
            lines.append((first + offset, text))
    return lines


def story_lines(path, source):
    """(line, text) of the comment lines in `source` that tell the story of a fix."""
    lines = c_comment_lines(source) if path.endswith(C_SUFFIXES) else python_comment_lines(source)
    return [(line, text.strip()) for line, text in lines if STORY_PHRASE.search(text)]


def section_a_scanner():
    print("\n--- A: the scanner ---")
    source = (
        '"""Module doc: this fix is told here."""\n'
        "x = 1  # the fix lives on\n"
        "def f():\n"
        '    """Confirms The Fix."""\n'
        '    return "the fix is a value, not a comment"\n'
        "# prefix and suffix fixes, a fixture\n"
    )
    found = [line for line, _ in story_lines("x.py", source)]
    check(found.count(1) == 1, f"a module docstring is found (lines {found})")
    check(2 in found, "a # comment is found")
    check(4 in found, "a function docstring is found, in any letter case")
    check(5 not in found, "a string the code uses is not a comment")
    check(6 not in found, "prefix, suffix and fixture are other words")
    c_source = "int a; /* the fix\n spans */\n// this fix\nchar *s = \"the fix\";\n"
    c_found = [line for line, _ in story_lines("x.c", c_source)]
    check(c_found == [1, 3], f"C block and line comments are found, a C string is not ({c_found})")


def tracked_files():
    output = subprocess.run(["git", "ls-files", *SCANNED_FOLDERS], cwd=_REPO_ROOT,
                            capture_output=True, text=True, encoding="utf-8", check=True).stdout
    return [path for path in output.splitlines() if path.endswith((".py",) + C_SUFFIXES)]


def section_b_repo():
    print("\n--- B: the scanned folders ---")
    paths = tracked_files()
    check(len(paths) > 0, f"the scanned folders hold tracked files ({len(paths)})")
    for path in paths:
        with open(os.path.join(_REPO_ROOT, path), encoding="utf-8") as handle:
            source = handle.read()
        for line, text in story_lines(path, source):
            check(False, f"{path}:{line} tells the story of a fix: {text!r}")


if __name__ == "__main__":
    for section in (section_a_scanner, section_b_repo):
        try:
            section()
        except Exception as error:  # noqa: BLE001
            import traceback
            traceback.print_exc()
            check(False, f"{section.__name__} raised {error!r}")
    if failures:
        print(f"\n{len(failures)} FAILURE(S)")
        sys.exit(1)
    print("\nALL CHECKS PASSED")
