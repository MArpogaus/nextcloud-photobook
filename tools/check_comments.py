# %% Description
"""Fail on comments in Python files.

Names, docstrings and the docs carry every explanation. The check allows
the ``# %%`` section markers, a shebang and the tool directives ``noqa``,
``type:``, ``pragma:`` and ``fmt:``.

Usage: ``python tools/check_comments.py FILE...``. The exit code is 1 when
a file has a comment.
"""

# %% Imports
import io
import re
import sys
import tokenize
from pathlib import Path

# %% Globals
ALLOWED_COMMENT = re.compile(r"^#( %%|!|\s*(noqa|type:|pragma:|fmt:))")


# %% Private helpers
def _comments(path: str) -> list[tuple[int, str]]:
    source = Path(path).read_text(encoding="utf-8")
    return [
        (token.start[0], token.string)
        for token in tokenize.generate_tokens(io.StringIO(source).readline)
        if token.type == tokenize.COMMENT and not ALLOWED_COMMENT.match(token.string)
    ]


# %% Main
if __name__ == "__main__":
    findings = [
        f"{path}:{line}: {text}"
        for path in sys.argv[1:]
        for line, text in _comments(path)
    ]
    print("\n".join(findings), end="\n" if findings else "")
    sys.exit(bool(findings))
