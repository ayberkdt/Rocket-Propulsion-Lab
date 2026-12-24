"""Run the interpreter examples of one documentation file and print what each gave, as JSON.

    python -I run_examples.py FILE

Started by :mod:`research.r5_ageing.pilot` in the environment of the package, with the folder of the file as the working
folder. It needs nothing but the standard library.
"""

from __future__ import annotations

import contextlib
import doctest
import io
import json
import re
import sys
import traceback
import warnings
from pathlib import Path

FENCE = re.compile(r"^\s*(```|~~~).*$", re.MULTILINE)
#: Options that extensions of doctest add; the parser refuses a name that it does not know.
OPTION = re.compile(r"doctest:.*")
#: Blocks that the authors take out of their own tests, in the form of ``pytest-doctestplus``.
NOT_TESTED = re.compile(r"^(\s*)\.\. doctest-(skip-all|skip|remote-data)\b")


def without_untested(text: str) -> str:
    """Mark the examples in blocks that the authors do not test, as if each carried ``+SKIP``."""
    lines, indent, everything = [], None, False
    for line in text.split("\n"):
        found = NOT_TESTED.match(line)
        if found:
            indent, everything = len(found[1]), everything or found[2] == "skip-all"
        elif indent is not None and line.strip() and len(line) - len(line.lstrip()) <= indent:
            indent = None
        if (everything or indent is not None) and line.lstrip().startswith(">>> ") and "doctest:" not in line:
            line += "  # doctest: +SKIP"
        lines.append(line)
    return "\n".join(lines)


def examples(text: str) -> list[doctest.Example]:
    """Examples of a file; the fences of Markdown end a printed result."""
    for comment in OPTION.findall(text):
        for name in re.findall(r"[+-](\w+)", comment):
            doctest.register_optionflag(name)
    return doctest.DocTestParser().get_examples(without_untested(FENCE.sub("", text.replace("\t", "    "))))


def main() -> None:
    path = Path(sys.argv[1])
    warnings.simplefilter("ignore")
    names: dict[str, object] = {"__name__": "__main__"}
    rows = []
    for item in examples(path.read_text("utf-8", errors="replace")):
        if item.options.get(doctest.SKIP):
            rows.append({"line": item.lineno, "want": item.want, "skipped": True})
            continue
        out, problem = io.StringIO(), None
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            try:
                exec(compile(item.source, "<example>", "single"), names)  # noqa: S102 - the examples are what is studied
            except BaseException as error:  # noqa: BLE001 - an example may end in any way
                problem = [type(error).__name__, str(error).splitlines()[0][:300] if str(error) else "",
                           "".join(traceback.format_exception(error))[-1500:]]
        rows.append({"line": item.lineno, "source": item.source, "want": item.want, "got": out.getvalue()[:20000], "error": problem})
        if problem is not None and problem[0] in ("SystemExit", "KeyboardInterrupt"):
            break
    sys.__stdout__.write(json.dumps(rows))


if __name__ == "__main__":
    main()
