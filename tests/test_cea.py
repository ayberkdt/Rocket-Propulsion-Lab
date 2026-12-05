"""CEA adapter verification and opt-in comparison with an installed NASA CLI."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from rocket_propulsion.api.routes import dispatch_calculation
from rocket_propulsion.core.constants import NASA_GLENN_2002_GAS_CONSTANT_J_MOL_K
from rocket_propulsion.core.errors import (
    ConvergenceError,
    DomainError,
    FeatureUnavailableError,
    InputError,
)
from rocket_propulsion.thermochemistry import (
    CeaEquilibriumProvider,
    CeaSubprocessAdapter,
    EquilibriumProblem,
    get_species,
    parse_cea_plot,
    parse_fortran_number,
    render_cea_equilibrium_input,
)

# Analytic one-species state. Numerical references come from the bundled NASA
# Glenn polynomial for N2 and the ideal-gas equation of state, both with the
# gas constant that defines the NASA Glenn/CEA model (8314.51 J/(kmol K)).
MASS = 0.0280134
GAS_CONSTANT = NASA_GLENN_2002_GAS_CONSTANT_J_MOL_K
TEMPERATURE = 750.0
PRESSURE = 200_000.0
VOLUME = GAS_CONSTANT * TEMPERATURE / PRESSURE
NITROGEN = get_species("N2").properties(TEMPERATURE)
ENTHALPY = NITROGEN.enthalpy_molar_j_mol
INTERNAL_ENERGY = ENTHALPY - GAS_CONSTANT * TEMPERATURE
NITROGEN_PLOT_ROW = {
    "t": TEMPERATURE,
    "p": PRESSURE / 100_000.0,
    "m": MASS * 1000.0,
    "gam": NITROGEN.gamma,
    "cp": NITROGEN.cp_j_kg_k / 1000.0,
    "h": ENTHALPY / MASS / 1000.0,
    "s": 7.0,
    "u": INTERNAL_ENERGY / MASS / 1000.0,
    "rho": MASS / VOLUME,
    "N2": 1.0,
}
NITROGEN_SI_REPORT = """\
THERMODYNAMIC PROPERTIES

P, bar                 2.00000
T, K                    750.00
RHO, KG/CU M          8.9850- 1
H, kJ/kg               481.296
U, kJ/kg               258.692
S, kJ/(kg)(K)           7.6119
M, (1/n)              28.01340
Cp, kJ/kg-K            1.10997
GAMMAs                  1.36500

MOLE FRACTIONS

*N2                    1.000000

PRODUCTS WHICH WERE CONSIDERED BUT WHOSE MOLE FRACTIONS
"""


def _problem(mode: str, *, explicit_target: bool = True) -> EquilibriumProblem:
    reactants = {"N2": 1.0}
    if mode == "TP":
        return EquilibriumProblem.tp(reactants, temperature_k=TEMPERATURE, pressure_pa=PRESSURE)
    if mode == "TV":
        return EquilibriumProblem.tv(reactants, temperature_k=TEMPERATURE, volume_m3=VOLUME)
    if mode == "HP":
        return EquilibriumProblem.hp(
            reactants,
            pressure_pa=PRESSURE,
            reactant_temperature_k=TEMPERATURE,
            target_enthalpy_j=ENTHALPY if explicit_target else None,
        )
    if mode == "UV":
        return EquilibriumProblem.uv(
            reactants,
            volume_m3=VOLUME,
            reactant_temperature_k=TEMPERATURE,
            target_internal_energy_j=INTERNAL_ENERGY if explicit_target else None,
        )
    raise AssertionError(mode)


def _plot_process(row=None, *, repeats=1, output="ok"):
    """Return a subprocess stand-in that writes the requested plot schema."""

    values = NITROGEN_PLOT_ROW if row is None else row

    def run(command, *, cwd, **kwargs):
        deck = (cwd / "case.inp").read_text(encoding="ascii")
        columns = deck.split(" plot ", 1)[1].splitlines()[0].split()
        plot_row = " ".join(f"{values.get(key, 0.0) if key.isupper() else values[key]:.12e}" for key in columns)
        (cwd / "case.plt").write_text((plot_row + "\n") * repeats, encoding="ascii")
        return subprocess.CompletedProcess(command, 0, output, "")

    return run


class CeaPlotTests(unittest.TestCase):
    def test_accepts_fortran_exponents_and_signed_values(self) -> None:
        for text, expected in [
            ("-17", -17),
            ("-.25", -0.25),
            ("+9.5+02", 950),
            ("-9.5-02", -0.095),
            ("+1.25d3", 1250),
            ("4.e-1", 0.4),
        ]:
            with self.subTest(text=text):
                self.assertEqual(parse_fortran_number(text), expected)

    def test_rejects_invalid_and_nonfinite_numbers(self) -> None:
        for text in ("", "*", "1_000", "nan", "+Inf", "1e309", "1d+"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                parse_fortran_number(text)

    def test_comments_commas_and_line_number_diagnostics(self) -> None:
        table = parse_cea_plot("# heading\n \n1D2, -3.5-02\n! footer\n", (" t ", "h"))
        self.assertEqual(table.columns, ("t", "h"))
        self.assertEqual(table.rows, ({"t": 100.0, "h": -0.035},))
        for text, code in (("100", "cea_plot_shape"), ("100 ****", "cea_plot_number")):
            with self.subTest(code=code), self.assertRaises(InputError) as caught:
                parse_cea_plot(f"# heading\n\n{text}", ("t", "h"))
            self.assertEqual(caught.exception.code, code)
            self.assertEqual(caught.exception.details["line"], 3)

    def test_rejects_empty_plot_and_conflicting_schema(self) -> None:
        with self.assertRaises(InputError) as empty:
            parse_cea_plot(" # no rows\n", ("t",))
        self.assertEqual(empty.exception.code, "cea_plot_empty")
        for columns in ((), ("",), ("p", " p ")):
            with self.subTest(columns=columns), self.assertRaises(InputError) as caught:
                parse_cea_plot("1 2", columns)
            self.assertEqual(caught.exception.field, "columns")


class CeaDeckTests(unittest.TestCase):
    def test_tv_renders_temperature_and_mass_density(self) -> None:
        deck = render_cea_equilibrium_input(_problem("TV"))
        self.assertTrue(deck.startswith("problem tv t,k=750 rho,kg/m**3="))
        density = float(deck.splitlines()[0].split("=")[-1])
        self.assertAlmostEqual(density, MASS / VOLUME, places=10)

    def test_hp_and_uv_convert_total_joules_to_cea_specific_over_r(self) -> None:
        for mode, term, energy in (("HP", "h/r", ENTHALPY), ("UV", "u/r", INTERNAL_ENERGY)):
            with self.subTest(mode=mode):
                deck = render_cea_equilibrium_input(_problem(mode))
                converted = float(deck.splitlines()[0].split(f"{term}=")[1])
                self.assertAlmostEqual(converted, energy / MASS / (1000 * GAS_CONSTANT), 8)
                self.assertIn("name = N2 moles=1 t,k=750", deck)
                implicit = render_cea_equilibrium_input(_problem(mode, explicit_target=False))
                if mode == "UV":
                    self.assertEqual(implicit, deck)
                else:
                    self.assertNotIn(f"{term}=", implicit)

    def test_invalid_domain_inputs_fail_before_render(self) -> None:
        cases = (
            (_problem("TP"), "pressure_pa", float("inf")),
            (_problem("TV"), "temperature_k", -1.0),
            (_problem("UV"), "volume_m3", float("nan")),
            (_problem("HP"), "target_enthalpy_j", float("nan")),
            (_problem("UV"), "reactant_temperature_k", 0.0),
        )
        for problem, field, value in cases:
            with self.subTest(field=field), self.assertRaises(DomainError) as caught:
                render_cea_equilibrium_input(replace(problem, **{field: value}))
            self.assertEqual(caught.exception.field, field)


class CeaProcessTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.executable = self.root / "cea.exe"
        self.executable.write_bytes(b"placeholder executable")
        self.cache = self.root / "cache"
        self.deck = "problem tp\noutput plot t\nend\n"

    @staticmethod
    def _write_plot(command, *, cwd, **kwargs):
        (cwd / "case.plt").write_text("750\n", encoding="ascii")
        return subprocess.CompletedProcess(command, 0, "WARNING: sample", "")

    def test_real_child_process_with_argument_invocation(self) -> None:
        adapter = CeaSubprocessAdapter(sys.executable, invocation="input-argument")
        script = (
            "import pathlib, sys\n"
            "assert pathlib.Path(sys.argv[0]).name == 'case.inp'\n"
            "pathlib.Path('case.plt').write_text('750\\n', encoding='ascii')\n"
            "pathlib.Path('case.out').write_text('warning from file\\n', encoding='ascii')\n"
            "print('stdout')\n"
        )
        result = adapter.run(script, plot_columns=("t",))
        self.assertEqual(result.plot.rows, ({"t": 750.0},))
        self.assertEqual(result.warnings, ("warning from file",))
        self.assertEqual(result.output_text, "warning from file\n")

    def test_stdin_invocation_copies_configured_libraries_and_removes_workspace(self) -> None:
        libraries = self.root / "libraries"
        libraries.mkdir()
        (libraries / "thermo.lib").write_bytes(b"thermo")
        (libraries / "trans.lib").write_bytes(b"transport")
        adapter = CeaSubprocessAdapter(self.executable, library_directory=libraries)
        observed = []

        def run(command, *, cwd, input, **kwargs):
            observed.append(cwd)
            self.assertEqual(command, [str(self.executable.resolve())])
            self.assertEqual(input, "case\n")
            self.assertEqual((cwd / "thermo.lib").read_bytes(), b"thermo")
            self.assertEqual((cwd / "trans.lib").read_bytes(), b"transport")
            self.assertEqual((cwd / "case.inp").read_text(encoding="ascii"), self.deck)
            return self._write_plot(command, cwd=cwd)

        with patch("rocket_propulsion.thermochemistry.cea.subprocess.run", side_effect=run):
            artifact = adapter.run(self.deck, plot_columns=("t",))
        self.assertEqual(artifact.warnings, ("WARNING: sample",))
        self.assertFalse(observed[0].exists())

    def test_cache_keys_track_installation_and_invocation(self) -> None:
        thermo = self.root / "thermo.lib"
        thermo.write_bytes(b"first database")
        adapter = CeaSubprocessAdapter(self.executable, cache_directory=self.cache)
        with patch(
            "rocket_propulsion.thermochemistry.cea.subprocess.run", side_effect=self._write_plot
        ) as run:
            first = adapter.run(self.deck, plot_columns=("t",))
            hit = adapter.run(self.deck, plot_columns=("t",))
            thermo.write_bytes(b"new database")
            new_data = adapter.run(self.deck, plot_columns=("t",))
            self.executable.write_bytes(b"updated executable")
            new_binary = adapter.run(self.deck, plot_columns=("t",))
            alternate = CeaSubprocessAdapter(
                self.executable, cache_directory=self.cache, invocation="input-argument"
            ).run(self.deck, plot_columns=("t",))
        self.assertEqual(replace(first, cached=True), hit)
        self.assertEqual(run.call_count, 4)
        self.assertEqual(
            len({point.cache_key for point in (first, new_data, new_binary, alternate)}), 4
        )
        self.assertEqual(list(self.cache.glob("*.tmp")), [])

    def test_truncated_or_inconsistent_cache_is_rebuilt(self) -> None:
        adapter = CeaSubprocessAdapter(self.executable, cache_directory=self.cache)
        with patch(
            "rocket_propulsion.thermochemistry.cea.subprocess.run", side_effect=self._write_plot
        ) as run:
            original = adapter.run(self.deck, plot_columns=("t",))
            cache_file = self.cache / f"{original.cache_key}.json"
            cache_file.write_text('{"plot":', encoding="utf-8")
            self.assertEqual(adapter.run(self.deck, plot_columns=("t",)), original)
            entry = json.loads(cache_file.read_text(encoding="utf-8"))
            entry["plot"]["rows"][0]["t"] = 950.0
            cache_file.write_text(json.dumps(entry), encoding="utf-8")
            self.assertEqual(adapter.run(self.deck, plot_columns=("t",)), original)
            self.assertTrue(adapter.run(self.deck, plot_columns=("t",)).cached)
        self.assertEqual(run.call_count, 3)

    def test_unsuccessful_process_has_structured_error_and_never_creates_cache(self) -> None:
        adapter = CeaSubprocessAdapter(self.executable, cache_directory=self.cache)
        for failure, code in (
            (subprocess.TimeoutExpired("cea", 1), "cea_timeout"),
            (subprocess.CompletedProcess([], 7, "", "library error"), "cea_process_failure"),
            (subprocess.CompletedProcess([], 0, "", ""), "cea_missing_plot"),
            (
                subprocess.CompletedProcess([], 0, "WARNING NO CONVERGENCE", ""),
                "cea_non_convergence",
            ),
            (OSError("could not launch"), "feature_unavailable"),
        ):
            options = (
                {"side_effect": failure}
                if isinstance(failure, Exception)
                else {"return_value": failure}
            )
            with (
                self.subTest(code=code),
                patch("rocket_propulsion.thermochemistry.cea.subprocess.run", **options),
                self.assertRaises((ConvergenceError, FeatureUnavailableError)) as caught,
            ):
                adapter.run(self.deck, plot_columns=("t",))
            self.assertEqual(caught.exception.code, code)
        self.assertFalse(self.cache.exists())

    def test_configuration_validates_timeout_invocation_and_explicit_library(self) -> None:
        for overrides, field in (
            ({"timeout_seconds": 0.0}, "timeout_seconds"),
            ({"invocation": "unknown"}, "invocation"),
        ):
            with self.subTest(field=field), self.assertRaises(DomainError) as caught:
                CeaSubprocessAdapter(self.executable, **overrides)
            self.assertEqual(caught.exception.field, field)
        adapter = CeaSubprocessAdapter(self.executable, library_directory=self.root / "missing")
        with self.assertRaises(FeatureUnavailableError):
            adapter.check_installation()

    def test_report_fallback_records_source_and_replays_cached_rows(self) -> None:
        adapter = CeaSubprocessAdapter(self.executable, cache_directory=self.cache)
        provider = CeaEquilibriumProvider(adapter)
        with patch(
            "rocket_propulsion.thermochemistry.cea.subprocess.run",
            return_value=subprocess.CompletedProcess([], 0, NITROGEN_SI_REPORT, ""),
        ) as run:
            initial = provider.solve(_problem("TV"))
            self.assertEqual(provider.solve(_problem("TV")), initial)
        self.assertEqual(run.call_count, 1)
        self.assertEqual(initial.warnings[0].code, "cea_report_fallback")
        self.assertAlmostEqual(initial.pressure_pa, PRESSURE)
        self.assertLess(initial.residuals.volume_relative, 0.001)
        payload = json.loads(next(self.cache.glob("*.json")).read_text(encoding="utf-8"))
        self.assertEqual(payload["output_text"], NITROGEN_SI_REPORT)
        self.assertEqual(payload["plot_text"], "")

    def test_report_fallback_refuses_partial_ambiguous_and_nonconverged_reports(self) -> None:
        provider = CeaEquilibriumProvider(CeaSubprocessAdapter(self.executable))
        cases = (
            (NITROGEN_SI_REPORT.replace("    750.00", "    750.00     850.00"), "cea_state_count"),
            (NITROGEN_SI_REPORT.replace("481.296", "*******"), "cea_report_number"),
            (NITROGEN_SI_REPORT.replace("Cp, kJ/kg-K", "Cp, cal/g-K"), "cea_report_shape"),
            (
                NITROGEN_SI_REPORT.replace("\nMOLE FRACTIONS\n", "\nMASS FRACTIONS\n"),
                "cea_missing_plot",
            ),
            (NITROGEN_SI_REPORT + "\nANSWERS NOT RELIABLE", "cea_non_convergence"),
        )
        for report, code in cases:
            with (
                self.subTest(code=code),
                patch(
                    "rocket_propulsion.thermochemistry.cea.subprocess.run",
                    return_value=subprocess.CompletedProcess([], 0, report, ""),
                ),
                self.assertRaises(ConvergenceError) as caught,
            ):
                provider.solve(_problem("TP"))
            self.assertEqual(caught.exception.code, code)


class CeaProviderTests(unittest.TestCase):
    def setUp(self) -> None:
        self.provider = CeaEquilibriumProvider(CeaSubprocessAdapter(sys.executable))

    def _solve(self, problem, row=None, *, repeats=1, output="ok"):
        with patch(
            "rocket_propulsion.thermochemistry.cea.subprocess.run",
            side_effect=_plot_process(row, repeats=repeats, output=output),
        ):
            return self.provider.solve(problem)

    def test_tp_and_tv_close_the_same_analytic_state(self) -> None:
        tp = self._solve(_problem("TP"))
        tv = self._solve(_problem("TV"))
        self.assertAlmostEqual(tp.temperature_k, TEMPERATURE)
        self.assertAlmostEqual(tp.pressure_pa, PRESSURE)
        self.assertAlmostEqual(tp.total_mass_kg, MASS)
        self.assertAlmostEqual(tp.molecular_mass_kg_mol, MASS)
        self.assertAlmostEqual(tp.total_moles, 1.0)
        self.assertAlmostEqual(tp.enthalpy_j, ENTHALPY, places=7)
        self.assertAlmostEqual(tp.internal_energy_j, INTERNAL_ENERGY, places=7)
        self.assertAlmostEqual(tp.entropy_j_k, 7000 * MASS)
        self.assertAlmostEqual(tp.cp_j_kg_k, NITROGEN.cp_j_kg_k, places=7)
        self.assertEqual(tp.species[0].mole_fraction, 1.0)
        self.assertEqual(tp.residuals.maximum_element_relative, 0)
        self.assertIsNone(tp.residuals.volume_relative)
        self.assertLess(tv.residuals.volume_relative, 1e-9)
        self.assertAlmostEqual(tv.pressure_pa, tp.pressure_pa)

    def test_hp_and_uv_measure_explicit_and_implicit_energy_residuals(self) -> None:
        for mode in ("HP", "UV"):
            for explicit in (True, False):
                with self.subTest(mode=mode, explicit=explicit):
                    result = self._solve(_problem(mode, explicit_target=explicit))
                    self.assertLess(result.residuals.energy_relative, 1e-9)
                    self.assertLess(result.convergence.maximum_residual, 1e-9)
                    if mode == "UV":
                        self.assertLess(result.residuals.volume_relative, 1e-9)

    def test_native_volume_derivatives_accept_legacy_labels_and_reject_inconsistency(self) -> None:
        outcome = self._solve(_problem("TP"), output=" (dLV/dLP)t -1.0\n (dLV/dLT)p 1.0\n")
        expected_cv = NITROGEN.cp_j_kg_k - GAS_CONSTANT / MASS
        self.assertAlmostEqual(outcome.cv_j_kg_k, expected_cv, places=7)
        self.assertAlmostEqual(
            outcome.thermal_response.isentropic_exponent, NITROGEN.cp_j_kg_k / expected_cv
        )
        for line in ("(dLV/dLP)t 1.0", "(dLV/dLP)t -1.3"):
            with self.subTest(line=line), self.assertRaises(ConvergenceError) as caught:
                self._solve(_problem("TP"), output=f"{line}\n(dLV/dLT)p 1.0\n")
            self.assertEqual(caught.exception.code, "cea_invalid_property")

    def test_hp_reports_when_implicit_energy_reference_is_out_of_range(self) -> None:
        problem = replace(_problem("HP", explicit_target=False), reactant_temperature_k=9000.0)
        result = self._solve(problem)
        self.assertIsNone(result.residuals.energy_relative)
        self.assertEqual(result.warnings[0].code, "cea_energy_reference_unavailable")

    def test_rejects_multiple_rows_in_single_state_problem(self) -> None:
        with self.assertRaises(ConvergenceError) as caught:
            self._solve(_problem("TP"), repeats=2)
        self.assertEqual(caught.exception.code, "cea_state_count")

    def test_rejects_nonphysical_properties_and_invalid_fractions(self) -> None:
        for column, value, code in (
            ("m", 0, "cea_invalid_property"),
            ("rho", -1, "cea_invalid_property"),
            ("N2", -1e-5, "cea_invalid_composition"),
            ("N2", 0, "cea_empty_composition"),
            ("N2", 0.9, "cea_closure_failure"),
        ):
            with (
                self.subTest(column=column, value=value),
                self.assertRaises(ConvergenceError) as caught,
            ):
                self._solve(_problem("TP"), {**NITROGEN_PLOT_ROW, column: value})
            self.assertEqual(caught.exception.code, code)

    def test_rejects_state_energy_and_element_closure_failures(self) -> None:
        cases = (
            (_problem("TP"), {"t": 850.0}, "temperature"),
            (_problem("HP"), {"h": NITROGEN_PLOT_ROW["h"] + 10}, "energy"),
            (_problem("UV"), {"rho": NITROGEN_PLOT_ROW["rho"] * 1.02}, "volume"),
            (_problem("TV"), {"m": 27.0}, "element_balance"),
            (_problem("TV"), {"u": NITROGEN_PLOT_ROW["u"] + 10}, "enthalpy_identity"),
        )
        for problem, overrides, residual in cases:
            with self.subTest(residual=residual), self.assertRaises(ConvergenceError) as caught:
                self._solve(problem, {**NITROGEN_PLOT_ROW, **overrides})
            self.assertEqual(caught.exception.code, "cea_closure_failure")
            self.assertGreater(
                caught.exception.details["residuals"][residual],
                caught.exception.details["tolerance"],
            )

    def test_checks_product_candidates_before_running_cea(self) -> None:
        problem = EquilibriumProblem.tp(
            {"N2": 1, "O2": 1},
            pressure_pa=PRESSURE,
            temperature_k=TEMPERATURE,
            candidate_species=("N2",),
        )
        with self.assertRaises(DomainError) as caught:
            self.provider.solve(problem)
        self.assertEqual(caught.exception.code, "incomplete_element_basis")

    def test_nasa_rp1311_published_tp_reference(self) -> None:
        # Gas-only first column of NASA CEA's Example 14 equilibrium table.
        # https://nasa.github.io/cea/examples/equilibrium/example14.html
        # Express the same elemental inventory using the bundled gas species.
        problem = EquilibriumProblem.tp(
            {"H2O": 100, "O2": 10},
            pressure_pa=5066.25,
            temperature_k=1000.0,
            candidate_species=("H2O", "O2"),
        )
        row = {
            "t": 1000,
            "p": 0.0506625,
            "m": 19.287,
            "gam": 1.2567,
            "cp": 2.1108,
            "h": -10066.00,
            "s": 13.5356,
            "u": -10497.11,
            "rho": 0.011751775884,
            "H2O": 0.90909,
            "O2": 0.090909,
        }
        result = self._solve(problem, row)
        self.assertAlmostEqual(result.gas_constant_j_kg_k, 431.11, places=1)
        self.assertAlmostEqual(result.species[0].mole_fraction, 10 / 11, places=5)
        self.assertLess(result.convergence.maximum_residual, 1e-4)


class CeaApiTests(unittest.TestCase):
    def test_tv_runs_through_the_api_with_cea_environment_configuration(self) -> None:
        payload = {
            "provider": "cea",
            "problem_type": "TV",
            "reactants": {"N2": 1},
            "temperature_k": TEMPERATURE,
            "volume_m3": VOLUME,
        }
        with (
            patch.dict(
                os.environ,
                {
                    "RPLAB_CEA_EXECUTABLE": sys.executable,
                    "RPLAB_CEA_VERSION": "fixture",
                    "RPLAB_CEA_INVOCATION": "input-argument",
                    "RPLAB_CEA_TIMEOUT_SECONDS": "12",
                },
                clear=True,
            ),
            patch(
                "rocket_propulsion.thermochemistry.cea.subprocess.run", side_effect=_plot_process()
            ) as run,
        ):
            response = dispatch_calculation("/api/v1/equilibrium", payload)
        self.assertEqual(response["provider_version"], "fixture")
        self.assertEqual(response["problem_type"], "TV")
        self.assertLess(response["residuals"]["volume_relative"], 1e-9)
        self.assertEqual(run.call_args.kwargs["timeout"], 12.0)
        self.assertIsNone(run.call_args.kwargs["input"])

    def test_tv_is_available_with_the_default_local_provider(self) -> None:
        result = dispatch_calculation(
            "/api/v1/equilibrium",
            {
                "problem_type": "TV", "reactants": {"N2": 1},
                "temperature_k": TEMPERATURE, "volume_m3": VOLUME,
            },
        )
        self.assertEqual(result["provider"], "local-gibbs")
        self.assertAlmostEqual(
            result["pressure_pa"], PRESSURE
        )
        self.assertEqual(result["convergence"]["pressure_iterations"], 0)

    def test_capability_requires_valid_installation_paths_and_settings(self) -> None:
        for settings, available in (
            ({}, False),
            ({"RPLAB_CEA_EXECUTABLE": "absent-cea-binary"}, False),
            ({"RPLAB_CEA_EXECUTABLE": sys.executable, "RPLAB_CEA_TIMEOUT_SECONDS": "oops"}, False),
            ({"RPLAB_CEA_EXECUTABLE": sys.executable}, True),
        ):
            with self.subTest(settings=settings), patch.dict(os.environ, settings, clear=True):
                registry = dispatch_calculation("/api/v1/chemistry-capabilities", {})
                providers = {provider["key"]: provider for provider in registry["providers"]}
                local, cea = providers["local"], providers["cea"]
                self.assertIn("cea-library", providers)
                self.assertIn("TV", local["supports"])
                self.assertIn("SP", local["supports"])
                self.assertIn("TV", cea["supports"])
                self.assertEqual(cea["available"], available)
                self.assertEqual(cea["status"], "external adapter")


@unittest.skipUnless(os.environ.get("RPLAB_CEA_EXECUTABLE"), "NASA CEA CLI is not configured.")
class CeaExternalValidationTests(unittest.TestCase):
    """Run genuine CEA subprocesses against analytic and published states."""

    def setUp(self) -> None:
        adapter = CeaSubprocessAdapter.from_environment()
        # A fresh execution supplies comparison evidence even when the API uses a cache.
        adapter.cache_directory = None
        self.provider = CeaEquilibriumProvider(adapter)

    def _check_mode(self, mode, *, explicit_target=True):
        result = self.provider.solve(_problem(mode, explicit_target=explicit_target))
        self.assertAlmostEqual(result.temperature_k / TEMPERATURE, 1.0, delta=0.001)
        self.assertAlmostEqual(result.pressure_pa / PRESSURE, 1.0, delta=0.001)
        self.assertAlmostEqual(result.cp_j_kg_k / NITROGEN.cp_j_kg_k, 1.0, delta=0.001)
        self.assertAlmostEqual(result.enthalpy_j / ENTHALPY, 1.0, delta=0.001)
        self.assertAlmostEqual(result.internal_energy_j / INTERNAL_ENERGY, 1.0, delta=0.001)
        self.assertEqual(result.species[0].mole_fraction, 1.0)

    def test_external_tp(self):
        self._check_mode("TP")

    def test_external_tv(self):
        self._check_mode("TV")

    def test_external_hp(self):
        for explicit in (True, False):
            with self.subTest(explicit=explicit):
                self._check_mode("HP", explicit_target=explicit)

    def test_external_uv(self):
        for explicit in (True, False):
            with self.subTest(explicit=explicit):
                self._check_mode("UV", explicit_target=explicit)

    def test_external_zero_energy_assignments(self):
        hp = self.provider.solve(replace(_problem("HP"), target_enthalpy_j=0.0))
        self.assertAlmostEqual(hp.temperature_k, 298.15, delta=0.2)
        self.assertLess(hp.residuals.energy_relative, 0.001)
        uv = self.provider.solve(replace(_problem("UV"), target_internal_energy_j=0.0))
        reference_energy = (
            get_species("N2").properties(uv.temperature_k).enthalpy_molar_j_mol
            - GAS_CONSTANT * uv.temperature_k
        )
        self.assertAlmostEqual(reference_energy, 0.0, delta=0.001 * GAS_CONSTANT * uv.temperature_k)
        self.assertLess(uv.residuals.energy_relative, 0.001)

    def test_external_nasa_rp1311_gas_phase_tp_reference(self):
        # Gas-only points in the published Example 14 SI table.
        for temperature, cp, gamma, enthalpy in (
            (1000.0, 2110.8, 1.2567, -10066.0),
            (500.0, 1806.9, 1.3133, -11043.65),
        ):
            with self.subTest(temperature=temperature):
                result = self.provider.solve(
                    EquilibriumProblem.tp(
                        {"H2O": 100, "O2": 10},
                        temperature_k=temperature,
                        pressure_pa=5066.25,
                        candidate_species=("H2O", "O2"),
                    )
                )
                self.assertAlmostEqual(result.cp_j_kg_k / cp, 1.0, delta=0.001)
                self.assertAlmostEqual(result.gamma / gamma, 1.0, delta=0.001)
                self.assertAlmostEqual(
                    result.enthalpy_j / result.total_mass_kg / (enthalpy * 1000),
                    1.0,
                    delta=0.001,
                )
                fractions = {item.species: item.mole_fraction for item in result.species}
                self.assertAlmostEqual(fractions["H2O"], 10 / 11, places=5)
