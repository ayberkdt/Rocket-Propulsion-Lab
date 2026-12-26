"""Calculate and check the declared comparisons.

    PYTHONPATH=src python -m validation list
    PYTHONPATH=src python -m validation check [CASE ...] [--complete]
    PYTHONPATH=src python -m validation run CASE [--reason TEXT]

``check`` ends with exit code 1 if a declaration, a data file or a computed value no longer agrees
with a stored result. A case that takes minutes is calculated again in part, with ``--complete`` as a whole.
"""

from __future__ import annotations

import argparse
import sys

from . import protocol


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m validation", description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list", help="name the cases")
    check = commands.add_parser("check", help="compare stored results with declarations, data and code")
    check.add_argument("case", nargs="*", choices=[*protocol.cases(), []])
    check.add_argument("--complete", action="store_true", help="calculate long cases again as a whole")
    run = commands.add_parser("run", help="calculate a case and store the result")
    run.add_argument("case", choices=protocol.cases())
    run.add_argument("--reason", help="why a calculated case is calculated again")
    arguments = parser.parse_args()
    if arguments.command == "list":
        for case in protocol.cases():
            print(f"{case}: {protocol.declaration(case)['title']}")
        return
    if arguments.command == "run":
        try:
            result = protocol.run(arguments.case, reason=arguments.reason)
        except protocol.ProtocolError as error:
            sys.exit(str(error))
        for item in result["summary"]:
            print(item)
        for item in result["checks"]:
            print("passed" if item["passed"] else "FAILED", item["name"], item["found"], sep=": ")
        return
    found = []
    for case in arguments.case or protocol.cases():
        found += protocol.problems(case, complete=arguments.complete)
        wrong = protocol.order(case)
        found += [wrong] if wrong else []
    print("\n".join(found) if found else "Declarations, data and results agree.")
    sys.exit(1 if found else 0)


if __name__ == "__main__":
    main()
