"""Import-layer rules of ``docs/ARCHITECTURE.md``, checked on the source tree with :mod:`ast`.

Rules under test:

* the domain packages (every part of ``rocket_propulsion`` except ``api`` and
  ``web``) never import the API or web layers;
* external CEA stays behind the equilibrium provider protocol (rule 9): the
  NASA ``cea`` package is imported in ``thermochemistry/cea_library.py`` only,
  the CEA adapter modules and their ``Cea*``/``*cea*`` names are imported only
  inside ``thermochemistry`` (its ``__init__`` and the ``cea*`` modules) and by
  the ``api`` composition root, and ``CeaEquilibriumProvider`` provides every
  member of ``EquilibriumProvider``;
* a name with a leading underscore is imported inside its own package only;
* the packages form the order ``PACKAGE_ORDER``: each imports only those in
  front of it. ``REMAINING_EDGES`` names what still breaks the order;
* no object that a package exports hides a submodule of the same name;
* code of one named test rig sits in ``examples``, which only the API imports.

A checker that finds nothing would pass every rule, so each checker is first
run on synthetic source that breaks the rule and must flag it (positive
controls), and on the real tree it must see a known import it allows.
"""

from __future__ import annotations

import ast
import importlib
import unittest
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from types import ModuleType

ROOT = Path(__file__).resolve().parents[1]
PACKAGE_DIR = ROOT / "src" / "rocket_propulsion"
PACKAGE = "rocket_propulsion"
OUTER_LAYERS = (f"{PACKAGE}.api", f"{PACKAGE}.web")
THERMO = f"{PACKAGE}.thermochemistry"
CEA_ADAPTER_MODULES = (f"{THERMO}.cea", f"{THERMO}.cea_inputs", f"{THERMO}.cea_library")
EXTERNAL_CEA = "cea"

#: Lowest package first. ``core`` knows nobody, and nobody but ``web`` knows the API.
PACKAGE_ORDER = ("core", "flow_benchmarks", "compressible", "geometry", "propulsion", "thermochemistry", "thermodynamics",
                 "heat_transfer", "acoustics", "injection", "design", "aerodynamics", "studies", "integrations", "examples", "api")
#: Imports against the order: module and package. An entry fails the test as soon as it is no longer needed.
REMAINING_EDGES = {
    # The nozzle with variable heat capacity takes a mixture of the thermochemistry, whose own nozzle chain uses the
    # ideal nozzle. The module belongs into thermochemistry; its public address keeps it here.
    ("compressible.thermally_perfect_nozzle", "thermochemistry"),
}


@dataclass(frozen=True, slots=True)
class ImportedName:
    """One imported target: the module, or ``module.name`` for ``from`` imports."""

    target: str
    line: int


def module_name(path: Path) -> tuple[str, bool]:
    """Return the dotted module name of ``path`` and whether it is a package ``__init__``."""
    parts = list(path.relative_to(PACKAGE_DIR.parent).with_suffix("").parts)
    is_package = parts[-1] == "__init__"
    if is_package:
        parts.pop()
    return ".".join(parts), is_package


def _resolve_relative(module: str, is_package: bool, level: int, name: str | None) -> str:
    package = module if is_package else module.rpartition(".")[0]
    parts = package.split(".")
    if level - 1 >= len(parts):
        raise ValueError(f"relative import beyond top-level package in {module}")
    base = ".".join(parts[: len(parts) - (level - 1)])
    return f"{base}.{name}" if name else base


@cache
def imported_names(module: str, is_package: bool, source: str) -> tuple[ImportedName, ...]:
    """List every import target in ``source``, at any nesting depth.

    ``from X import a`` yields both ``X`` and ``X.a`` because ``a`` may be a
    submodule. ``importlib.import_module("X")`` and ``__import__("X")`` with a
    literal argument count as imports of ``X``.
    """
    found: list[ImportedName] = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            found.extend(ImportedName(alias.name, node.lineno) for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            base = (
                _resolve_relative(module, is_package, node.level, node.module)
                if node.level
                else str(node.module)
            )
            found.append(ImportedName(base, node.lineno))
            found.extend(
                ImportedName(f"{base}.{alias.name}", node.lineno)
                for alias in node.names
                if alias.name != "*"
            )
        elif isinstance(node, ast.Call) and node.args:
            function = node.func
            called = (
                function.attr
                if isinstance(function, ast.Attribute)
                else function.id
                if isinstance(function, ast.Name)
                else ""
            )
            argument = node.args[0]
            if (
                called in {"import_module", "__import__"}
                and isinstance(argument, ast.Constant)
                and isinstance(argument.value, str)
            ):
                found.append(ImportedName(argument.value, node.lineno))
    return tuple(found)


def _within(target: str, prefix: str) -> bool:
    return target == prefix or target.startswith(prefix + ".")


def _top_layer(module: str) -> str:
    parts = module.split(".")
    return ".".join(parts[:2]) if len(parts) > 1 else module


def layer_violations(module: str, is_package: bool, source: str) -> list[str]:
    """Imports of the API or web layers from a domain module."""
    if _top_layer(module) in OUTER_LAYERS:
        return []
    return [
        f"{module}:{item.line} imports {item.target}"
        for item in imported_names(module, is_package, source)
        if any(_within(item.target, layer) for layer in OUTER_LAYERS)
    ]


def private_imports(module: str, is_package: bool, source: str) -> list[str]:
    """Names with a leading underscore that come from another package."""
    found = []
    for item in imported_names(module, is_package, source):
        parts = item.target.split(".")
        if parts[0] == PACKAGE and _top_layer(item.target) != _top_layer(module) and any(
                part.startswith("_") and not part.startswith("__") for part in parts):
            found.append(f"{module}:{item.line} imports {item.target}")
    return found


def edges_against_the_order(module: str, is_package: bool, source: str) -> set[tuple[str, str]]:
    """Module and imported package wherever an import goes against ``PACKAGE_ORDER``."""
    rank = {name: place for place, name in enumerate(PACKAGE_ORDER)}
    short = module.removeprefix(f"{PACKAGE}.")
    own = short.split(".")[0]
    if own not in rank:
        return set()
    targets = {item.target.removeprefix(f"{PACKAGE}.").split(".")[0]
               for item in imported_names(module, is_package, source) if item.target.startswith(f"{PACKAGE}.")}
    return {(short, other) for other in targets if rank.get(other, -1) > rank[own]}


def _is_cea_name(target: str) -> bool:
    if any(_within(target, adapter) for adapter in CEA_ADAPTER_MODULES):
        return True
    if not _within(target, THERMO):
        return False
    return "cea" in target.rpartition(".")[2].lower()


def cea_violations(module: str, is_package: bool, source: str) -> list[str]:
    """Imports that bring CEA past the equilibrium provider boundary."""
    problems: list[str] = []
    external_allowed = module == f"{THERMO}.cea_library"
    adapter_allowed = (
        module == THERMO
        or module in CEA_ADAPTER_MODULES
        or _top_layer(module) == f"{PACKAGE}.api"
    )
    for item in imported_names(module, is_package, source):
        if _within(item.target, EXTERNAL_CEA) and not external_allowed:
            problems.append(f"{module}:{item.line} imports external {item.target}")
        elif _is_cea_name(item.target) and not adapter_allowed:
            problems.append(f"{module}:{item.line} imports CEA adapter {item.target}")
    return problems


def source_tree() -> list[tuple[str, bool, Path, str]]:
    """Every module of the package as ``(module, is_package, path, source)``."""
    modules = []
    for path in sorted(PACKAGE_DIR.rglob("*.py")):
        name, is_package = module_name(path)
        modules.append((name, is_package, path, path.read_text(encoding="utf-8")))
    return modules


def _class(tree: ast.Module, name: str) -> ast.ClassDef:
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and node.name == name:
            return node
    raise AssertionError(f"class {name} not found")


def protocol_members(node: ast.ClassDef) -> set[str]:
    """Attribute annotations and methods declared in a Protocol body."""
    members: set[str] = set()
    for item in node.body:
        if isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name):
            members.add(item.target.id)
        elif isinstance(item, ast.FunctionDef):
            members.add(item.name)
    return members


def class_members(node: ast.ClassDef) -> set[str]:
    """Class attributes, methods and ``self.x`` assignments made in ``__init__``."""
    members: set[str] = set()
    for item in node.body:
        if isinstance(item, ast.Assign):
            members.update(t.id for t in item.targets if isinstance(t, ast.Name))
        elif isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name):
            members.add(item.target.id)
        elif isinstance(item, ast.FunctionDef):
            members.add(item.name)
            if item.name == "__init__":
                for statement in ast.walk(item):
                    if isinstance(statement, (ast.Assign, ast.AnnAssign)):
                        targets = (
                            statement.targets
                            if isinstance(statement, ast.Assign)
                            else [statement.target]
                        )
                        members.update(
                            target.attr
                            for target in targets
                            if isinstance(target, ast.Attribute)
                            and isinstance(target.value, ast.Name)
                            and target.value.id == "self"
                        )
    return members


SYNTHETIC_DOMAIN_MODULE = '''
"""Mentions rocket_propulsion.api and cea in text only; text is not an import."""
import importlib
import rocket_propulsion.api.routes
from rocket_propulsion import web
from ...api import routes as relative_routes
from ...thermochemistry import CeaEquilibriumProvider, LocalEquilibriumProvider
from rocket_propulsion.thermochemistry.cea_library import solve_cea_rocket
from .api_helpers import helper


def late():
    import cea
    return importlib.import_module("rocket_propulsion.web.server"), cea
'''


class SyntheticPositiveControlTests(unittest.TestCase):
    """The checkers must flag rule-breaking source they are handed."""

    module = f"{PACKAGE}.propulsion.burns.synthetic"

    def test_layer_checker_flags_every_outer_import(self) -> None:
        found = layer_violations(self.module, False, SYNTHETIC_DOMAIN_MODULE)
        targets = {entry.split(" imports ", 1)[1] for entry in found}
        self.assertEqual(
            {
                "rocket_propulsion.api.routes",
                "rocket_propulsion.web",
                "rocket_propulsion.api",
                "rocket_propulsion.web.server",
            },
            targets,
        )
        # The relative ``from ...api import routes`` resolves to the api package.
        self.assertIn(f"{self.module}:6 imports rocket_propulsion.api", found)
        self.assertNotIn("rocket_propulsion.propulsion.burns.api_helpers", targets)

    def test_private_names_and_edges_are_flagged(self) -> None:
        source = ("from rocket_propulsion.core.validation import _scalar_kind, real\nfrom ..thermochemistry import Mixture\n"
                  "from .isentropic import _helper\nfrom rocket_propulsion._hidden import name\n")
        module = f"{PACKAGE}.compressible.synthetic"
        self.assertEqual([f"{module}:1 imports {PACKAGE}.core.validation._scalar_kind",
                          f"{module}:4 imports {PACKAGE}._hidden", f"{module}:4 imports {PACKAGE}._hidden.name"],
                         private_imports(module, False, source))
        self.assertEqual({("compressible.synthetic", "thermochemistry")}, edges_against_the_order(module, False, source))

    def test_cea_checker_flags_external_and_adapter_imports(self) -> None:
        found = cea_violations(self.module, False, SYNTHETIC_DOMAIN_MODULE)
        self.assertIn(f"{self.module}:13 imports external cea", found)
        self.assertIn(
            f"{self.module}:7 imports CEA adapter "
            "rocket_propulsion.thermochemistry.CeaEquilibriumProvider",
            found,
        )
        self.assertIn(
            f"{self.module}:8 imports CEA adapter rocket_propulsion.thermochemistry.cea_library",
            found,
        )
        self.assertFalse(any("LocalEquilibriumProvider" in entry for entry in found))

    def test_package_init_resolves_relative_imports_from_itself(self) -> None:
        source = "from .api import routes\nfrom . import cea\n"
        self.assertEqual(
            [f"{PACKAGE}:1 imports {PACKAGE}.api", f"{PACKAGE}:1 imports {PACKAGE}.api.routes"],
            layer_violations(PACKAGE, True, source),
        )
        self.assertEqual(
            [f"{THERMO}.equilibrium:1 imports CEA adapter {THERMO}.cea"],
            cea_violations(f"{THERMO}.equilibrium", False, "from . import cea\n"),
        )

    def test_outer_layers_and_allowed_modules_are_not_flagged(self) -> None:
        self.assertEqual([], layer_violations(f"{PACKAGE}.api.routes", False, SYNTHETIC_DOMAIN_MODULE))
        self.assertEqual([], cea_violations(f"{THERMO}.cea_library", False, "import cea\n"))
        self.assertEqual(
            [],
            cea_violations(
                f"{PACKAGE}.api.routes",
                False,
                "from ..thermochemistry import CeaEquilibriumProvider\n",
            ),
        )

    def test_protocol_member_check_detects_a_missing_member(self) -> None:
        tree = ast.parse(
            "class P:\n    name: str\n    version: str\n    def solve(self): ...\n"
            "class Bad:\n    name = 'x'\n    def solve(self): ...\n"
        )
        missing = protocol_members(_class(tree, "P")) - class_members(_class(tree, "Bad"))
        self.assertEqual({"version"}, missing)


class SourceTreeArchitectureTests(unittest.TestCase):
    """The rules hold on ``src/rocket_propulsion``."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.modules = source_tree()

    def test_tree_is_scanned(self) -> None:
        names = {name for name, *_ in self.modules}
        self.assertGreater(len(self.modules), 100)
        for expected in (PACKAGE, THERMO, f"{THERMO}.cea_library", f"{PACKAGE}.api.routes"):
            self.assertIn(expected, names)
        # The one allowed import of NASA's package sits inside a function; the
        # scanner must see it, or the external-CEA rule would pass vacuously.
        library = next(src for name, _, _, src in self.modules if name == f"{THERMO}.cea_library")
        self.assertIn(
            EXTERNAL_CEA,
            {item.target for item in imported_names(f"{THERMO}.cea_library", False, library)},
        )

    def test_domain_packages_never_import_api_or_web(self) -> None:
        found: dict[str, list[str]] = {}
        for name, is_package, _, source in self.modules:
            problems = layer_violations(name, is_package, source)
            if problems:
                found[name] = problems
        self.assertEqual({}, found)

    def test_private_names_stay_in_their_package(self) -> None:
        found = [line for name, is_package, _, source in self.modules
                 for line in private_imports(name, is_package, source)]
        self.assertEqual([], found)

    def test_the_packages_form_an_order(self) -> None:
        found = {edge for name, is_package, _, source in self.modules
                 for edge in edges_against_the_order(name, is_package, source)}
        self.assertEqual(REMAINING_EDGES, found)

    def test_every_package_has_a_place_in_the_order(self) -> None:
        packages = {path.name for path in PACKAGE_DIR.iterdir() if (path / "__init__.py").exists()}
        self.assertEqual(packages - {"web"}, set(PACKAGE_ORDER))

    def test_code_of_one_rig_stays_in_the_examples(self) -> None:
        examples = f"{PACKAGE}.examples"
        users = {name for name, is_package, _, source in self.modules if _top_layer(name) not in (examples, f"{PACKAGE}.api")
                 for item in imported_names(name, is_package, source) if _within(item.target, examples)}
        self.assertEqual(set(), users)
        named = [f"{name}: {node.name}" for name, _, _, source in self.modules if _within(name, f"{PACKAGE}.heat_transfer")
                 for node in ast.walk(ast.parse(source)) if isinstance(node, ast.ClassDef | ast.FunctionDef)
                 and "kit" in node.name.lower()]
        self.assertEqual([], named)
        # The scanner must see the one allowed user, or the rule would pass vacuously.
        routes = next(source for name, _, _, source in self.modules if name == f"{PACKAGE}.api.example_routes")
        self.assertTrue(any(_within(item.target, examples) for item in imported_names(f"{PACKAGE}.api.example_routes", False, routes)))

    def test_no_exported_object_hides_a_module(self) -> None:
        hidden = []
        for name, is_package, path, _ in self.modules:
            if is_package:
                package = importlib.import_module(name)
                hidden += [f"{name}.{item.stem}" for item in path.parent.glob("*.py") if item.stem != "__init__"
                           and not isinstance(getattr(package, item.stem, importlib), ModuleType)]
        self.assertEqual([], hidden)

    def test_cea_stays_behind_the_provider_boundary(self) -> None:
        problems = [
            problem
            for name, is_package, _, source in self.modules
            for problem in cea_violations(name, is_package, source)
        ]
        self.assertEqual([], problems)

    def test_cea_provider_implements_the_equilibrium_protocol(self) -> None:
        sources = {name: source for name, _, _, source in self.modules}
        protocol = _class(ast.parse(sources[f"{THERMO}.equilibrium"]), "EquilibriumProvider")
        provider = _class(ast.parse(sources[f"{THERMO}.cea"]), "CeaEquilibriumProvider")
        required = protocol_members(protocol)
        self.assertEqual({"name", "version", "solve"}, required)
        self.assertEqual(set(), required - class_members(provider))


if __name__ == "__main__":
    unittest.main()
