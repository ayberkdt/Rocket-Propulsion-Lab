"""The elementary functions of another machine, for every Python process that has this folder on its path.

    PYTHONPATH=scripts/other_machine:src python -m pytest --quick

Two mathematical libraries round the last digit of ``exp``, ``sin`` or a power differently. Here two of five results are
replaced by the number next to them, always the same for the same argument. A test that fails, or a number that moves by more
than ``docs/NUMERICAL_POLICY.md`` allows, would do so on some machine too. ``OTHER_MACHINE=2`` in the environment picks other
results, and ``OTHER_MACHINE=0`` moves every one up. On Windows the folders on the path are separated by ``;``.
"""

import ast
import builtins
import cmath
import importlib._bootstrap_external as loader
import math
import os
import struct
import zlib
from pathlib import Path

ROOT = str(Path(__file__).resolve().parents[2])
SEED = int(os.environ.get("OTHER_MACHINE", "1"))
#: Functions of the library of the system. ``sqrt`` and ``fsum`` are correctly rounded everywhere, and ``hypot`` is Python's own.
REAL = "acos acosh asin asinh atan atan2 atanh cbrt cos cosh erf erfc exp exp2 expm1 gamma lgamma log log10 log1p log2 pow sin sinh tan tanh"
COMPLEX = "acos acosh asin asinh atan atanh cos cosh exp log log10 sin sinh sqrt tan tanh"


def _shifted(value: float, choice: int) -> float:
    """A neighbour of a rounded result. An exact one has few digits and is the same everywhere, like pi at the end of a range."""
    if not math.isfinite(value) or (math.frexp(value)[0] * 2.0**33).is_integer() or abs(value) in (math.pi, 0.5 * math.pi):
        return value
    return math.nextafter(value, {0: math.inf, 1: -math.inf}.get(choice % 5, value))


def _of_another_machine(name, arguments, value):
    if value.__class__ not in (float, complex):
        return value
    text = name.encode()
    for argument in arguments:
        try:
            text += struct.pack("<dd", argument.real, argument.imag)
        except (AttributeError, OverflowError, TypeError, struct.error):
            return value
    choice = zlib.crc32(text, SEED) if SEED else 0
    return _shifted(value, choice) if value.__class__ is float else complex(_shifted(value.real, choice),
                                                                            _shifted(value.imag, choice // 5))


def _replace(module, name):
    original = getattr(module, name, None)  # cbrt and exp2 are new in Python 3.11
    if original is not None:
        def function(*arguments):
            return _of_another_machine(name, arguments, original(*arguments))
        function.__name__ = name
        setattr(module, name, function)


def _power(base, exponent):
    return base**exponent if exponent.__class__ in (int, float) and exponent == 1 else \
        _of_another_machine("pow", (base, exponent), base**exponent)


def _absolute(value):
    return abs(value) if value.__class__ is not complex else _of_another_machine("abs", (value,), abs(value))


class _Powers(ast.NodeTransformer):
    """Calls ``_power`` and ``_absolute`` where the source has the operator ``**`` and the builtin ``abs``."""

    def visit_BinOp(self, node):
        self.generic_visit(node)
        if not isinstance(node.op, ast.Pow):
            return node
        call = ast.Call(ast.Name("power_of_another_machine", ast.Load()), [node.left, node.right], [])
        return ast.fix_missing_locations(ast.copy_location(call, node))

    def visit_Name(self, node):
        if node.id == "abs" and isinstance(node.ctx, ast.Load):
            node.id = "abs_of_another_machine"
        return node


def _ours(path) -> bool:
    return str(path).startswith(ROOT) and not str(path).startswith((os.path.join(ROOT, "tests"), str(Path(__file__).parent)))


def _start() -> None:
    for name in REAL.split():
        _replace(math, name)
    for name in COMPLEX.split():
        _replace(cmath, name)
    builtins.power_of_another_machine, builtins.abs_of_another_machine = _power, _absolute
    compiled, stored = loader.SourceLoader.source_to_code, loader.cache_from_source

    def source_to_code(self, data, path, **options):
        return compiled(self, _Powers().visit(ast.parse(data)) if _ours(path) else data, path, **options)

    def cache_from_source(path, *arguments, **options):
        if _ours(path):
            raise NotImplementedError("Python then neither reads nor writes byte code of this file.")
        return stored(path, *arguments, **options)

    loader.SourceLoader.source_to_code, loader.cache_from_source = source_to_code, cache_from_source


_start()
