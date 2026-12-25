"""Tables of the research reports, written from the stored results by ``scripts/evidence.py``."""

from __future__ import annotations

import json
import math
import statistics
from collections.abc import Callable, Iterable, Sequence
from functools import cache
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent


@cache
def result(study: str) -> dict[str, Any]:
    return dict(json.loads((HERE / study / "result.json").read_text("utf-8")))


def _table(head: Sequence[str], rows: Iterable[Sequence[object]]) -> str:
    lines = [f"| {' | '.join(head)} |", "|" + "---|" * len(head)]
    return "\n".join([*lines, *(f"| {' | '.join(str(cell) for cell in row)} |" for row in rows)])


def _share(value: float) -> str:
    return "0" if value == 0.0 else f"{100.0 * value:.1f}" if value >= 0.001 else f"{100.0 * value:.2f}"


# ------------------------------------------------------------------ R-1
MEASURED = {190.5: "no growth seen", 165.1: "148, 165", 139.7: "247, 270", 101.6: "179, 318", 95.3: "37"}


def left_out() -> str:
    found = result("r1_transfer")["left_out"]
    rows = []
    for k, item in enumerate(found["without"]):
        def cell(name: str, k: int = k) -> str:
            row = found[name][k]
            return f"{row['median']:.0f} ({row['low']:.0f} … {row['high']:.0f}){'' if row['covered'] else ' **misses**'}"

        length = item["post_length_mm"]
        rows.append((f"{length:.1f} mm", MEASURED[length], *(cell(name) for name in ("without", "with", "mean", "interpolation")),
                     f"{found['line'][k]['median']:.0f}"))
    return _table(("Left out", "Measured", "Model", "Model and its error", "Mean of the others", "Smooth curve", "Straight line"), rows)


def scores() -> str:
    data = result("r1_transfer")
    rows = [(length, *(f"{data['left_out'][name][k]['score']:.0f}" for name in ("without", "with", "mean", "interpolation")))
            for k, length in enumerate(f"{row['post_length_mm']:.1f} mm" for row in data["left_out"]["without"])]
    rows.append(("**mean**", *(f"**{data['scores'][name]:.0f}**" for name in ("without", "with", "mean", "interpolation"))))
    return _table(("Left out", "Model", "Model and its error", "Mean of the others", "Smooth curve"), rows)


def scatter_given() -> str:
    return _table(("Scatter of a test, 1/s", "Covered by the model", "Covered with its error", "Hypothesis", "Score of the model", "with its error", "Smooth curve"),
                  [(f"{row['scatter_1_s']:.0f}", f"{row['covered_without']} of 5", f"{row['covered_with']} of 5", "holds" if row["supported"] else "fails",
                    f"{row['score_without']:.0f}", f"{row['score_with']:.0f}", f"{row['score_interpolation']:.0f}")
                   for row in result("r1_transfer")["scatter_given"]])


def parameters() -> str:
    def cells(row: dict[str, list[float]]) -> list[str]:
        (n0, n1), (t0, t1), (g0, g1) = row["interaction_index"], row["lag_s"], row["temperature_k"]
        return [f"{n0:.2f} … {n1:.2f}", f"{1e3 * t0:.3f} … {1e3 * t1:.3f}", f"{g0:.0f} … {g1:.0f}"]

    rows = []
    for item in result("r1_transfer")["parameters"]:
        place = "none" if item["left_out_mm"] is None else f"{item['left_out_mm']:.1f} mm"
        rows += [(place if name == "without" else "", text, *cells(item[name]))
                 for name, text in (("without", "model"), ("with", "model and its error"), ("profile", "profile likelihood"))]
    return _table(("Left out", "From", "Interaction index", "Time lag, ms", "Gas, K"), rows)


def lags() -> str:
    rows = []
    for row in result("r1_transfer")["afterwards"]["ranges_of_the_lag"]:
        (n0, n1), (t0, t1), (g0, g1) = row["interaction_index"], row["lag_s"], row["temperature_k"]
        rows.append(("model" if row["model"] == "without" else "model and its error", f"{1e3 * t0:.2f} … {1e3 * t1:.2f}", f"{100.0 * row['share']:.0f} %",
                     f"{n0:.1f} … {n1:.1f}", f"{g0:.0f} … {g1:.0f}"))
    return _table(("From", "Time lag, ms", "Probability", "Interaction index", "Gas, K"), rows)


def fit_to_all() -> str:
    checks = result("r1_transfer")["afterwards"]["fit_to_all"]
    return _table(("Length", "Measured", "New test, model", "New test, model and its error"),
                  [(f"{pair[0]['post_length_mm']:.1f} mm", MEASURED[pair[0]["post_length_mm"]], *(f"{row['median']:.0f} ({row['low']:.0f} … {row['high']:.0f})" for row in pair))
                   for pair in zip(checks["without"]["new_tests"], checks["with"]["new_tests"], strict=True)])


def fall_of_the_rate() -> str:
    checks = result("r1_transfer")["afterwards"]["fit_to_all"]
    plain, more = (100.0 * checks[name]["fall"]["share_at_least_as_large"] for name in ("without", "with"))
    return f"{checks['without']['fall']['measured_1_s']:.0f} 1/s between the means, comes out at least as large in {plain:.0f} % of repeated campaigns, {more:.0f} % with the error of the model"


def synthetic() -> str:
    return _table(("Invented combustors", "Index held", "Lag held", "Temperature held", "Rates covered by the model, %", "with its error, %", "Rule says 'supported'"),
                  [(row["name"], *(f"{row['parameters_held'][name]} of {row['combustors']}" for name in ("interaction_index", "lag_s", "temperature_k")),
                    f"{100.0 * row['covered_without']:.0f}", f"{100.0 * row['covered_with']:.0f}", f"{row['supported']} of {row['combustors']}")
                   for row in result("r1_transfer")["synthetic"]])


def third_combustor() -> str:
    found = result("r1_transfer")["third_combustor"]
    names = {"share of the length": "flame of the BKD, as a share of the chamber length", "millimetres": "flame of the BKD, in millimetres",
             "chamber radii": "flame of the BKD, in chamber radii", "uniform gas": "burned gas everywhere, no flame length"}
    return _table(("Carried over", "First tangential mode, Hz", "4500 Hz inside"),
                  [(names[name], f"{low:.0f} … {high:.0f}", "" if name == "uniform gas" else "yes" if found["carries_over"][name] else "no")
                   for name, (low, high) in found["bands_hz"].items()])


# ------------------------------------------------------------------ R-3
ASSUMPTIONS = {"locked": "streams and gas move together", "free": "gas flows around the streams", "uniform": "burned gas everywhere"}


def tuning() -> str:
    data = result("r3_absorber_tuning")
    rows = []
    for name, text in ASSUMPTIONS.items():
        found = data["summary"][name]
        cells = [f"{found[key]['median']:.2f} ({found[key]['lowest']:.2f} … {found[key]['highest']:.2f})" for key in ("at_nominal", "at_14_percent")]
        rows.append((text, *cells, f"{found['higher_tuning_better']} of {data['decision']['engines']}",
                     f"{data['decision']['meet_both_conditions'][name]} of {data['decision']['engines']}" if name != "uniform" else "–"))
    return _table(("Assumption", "Tubes at 1T: factor, median (range)", "Tubes 14 % above", "Higher tuning is better", "Both conditions met"), rows)


def best_tuning() -> str:
    found = result("r3_absorber_tuning")["best_of_eight"]
    keys = list(found["locked"]["median_factor"])
    return _table(("Tuning over 1T", *keys), [
        row for name, text in ASSUMPTIONS.items() for row in (
            (f"{text}: median factor", *(f"{found[name]['median_factor'][key]:.2f}" for key in keys)),
            ("best for so many engines", *(found[name]["tuning"].get(key, "") for key in keys)))])


def known_flame() -> str:
    found = result("r3_absorber_tuning")["afterwards"]["known_flame"]
    return _table(("Assumption", "Tubes at 1T: factor, median (range)", "Tubes 14 % above", "Higher tuning is better"), [
        (text, *(f"{found[name][key]['median']:.2f} ({found[name][key]['lowest']:.2f} … {found[name][key]['highest']:.2f})" for key in ("at_nominal", "at_14_percent")),
         f"{found[name]['higher_tuning_better']} of {result('r3_absorber_tuning')['decision']['engines']}") for name, text in ASSUMPTIONS.items()])


def engine_groups() -> str:
    found = result("r3_absorber_tuning")["afterwards"]["groups"]
    return _table(("Engines", "Meet both conditions, streams locked", "Streams free"),
                  [(text, f"{row['locked']} of {row['engines']}", f"{row['free']} of {row['engines']}") for text, row in found.items()])


def second_program() -> str:
    rows = result("r3_absorber_tuning")["second_solver"]["rows"]
    lines = []
    for tuning, text in ((None, "no tubes"), (1.0, "tubes at 1T"), (1.14, "tubes 14 % above")):
        part = [row for row in rows if row["tuning"] == tuning]
        shift = max(abs(row["frequency_of_the_second_program_hz"] / row["frequency_hz"] - 1.0) for row in part)
        lines.append((text, len(part), f"{100.0 * max(abs(row['growth_over_damping']) for row in part):.2f}", f"{100.0 * shift:.3f}"))
    return _table(("Chamber", "Limits tried", "Largest growth left, % of the damping", "Largest difference of the frequency, %"), lines)


def factors_met() -> str:
    found = result("r3_absorber_tuning")["decision"]
    return " and ".join(f"{found['meet_both_conditions'][name]} of {found['engines']} {text}" for name, text in (("locked", "with locked"), ("free", "with free streams")))


# ------------------------------------------------------------------ R-4
def searches() -> str:
    data = result("r4_mode_searches")["families"]
    names = list(next(iter(data.values()))["methods"])
    rows = []
    for name in names:
        cells = []
        for family in data.values():
            found = family["methods"][name]
            whole = found["all"]
            cells.append(f"{_share(whole['share'])} ({_share(whole['low'])} … {_share(whole['high'])})")
        rows.append((name, *cells))
    head = [f"{family}, {found['modes']} modes" for family, found in data.items()]
    return _table(("Missed modes, % (95 % interval)", *head), rows)


def decided() -> str:
    found = result("r4_mode_searches")["decision"]
    return f"{found['missed']} of {found['modes']} modes, {100.0 * found['share']:.1f} % ({100.0 * found['low']:.1f} to {100.0 * found['high']:.1f} %)"


def proven_modes() -> str:
    """Modes of all networks, if the counted search missed none of them."""
    families = result("r4_mode_searches")["families"].values()
    if any(family["methods"]["counted search"]["all"]["missed"] for family in families):
        raise SystemExit("The counted search missed a mode of study R-4.")
    return str(sum(family["modes"] for family in families))


def search_details() -> str:
    data = result("r4_mode_searches")["families"]
    rows = []
    for family, found in data.items():
        for name, item in found["methods"].items():
            alone = item["isolated"]
            rows.append((family, name, f"{item['all']['problems_with_a_miss']} of {found['proven']}", f"{alone.get('missed', 0)} of {alone['modes']}",
                         item["fastest_growing_missed"], item["spurious"], item["refused"]))
    return _table(("Family", "Method", "Networks with a missed mode", "Missed although alone", "Fastest growing mode missed", "Values without a mode", "Refused"), rows)


def proofs() -> str:
    data = result("r4_mode_searches")["families"]
    return _table(("Family", "Networks", "Proven", "Modes", "The same with 320 bits", "Time of a proof over that of the counted search"),
                  [(name, found["problems"], found["proven"], found["modes"], found["same_with_320_bits"], f"{found['proof_over_search']:.0f}")
                   for name, found in data.items()])


# ------------------------------------------------------------------ R-5
AGES = {"today": "current documentation, current release", "three years": "documentation of 2023, current release",
        "three years, with the releases of that day": "documentation of 2023, releases of 2023"}


def printed_numbers() -> str:
    found = result("r5_ageing")["summary"]
    return _table(("", "Packages", "Printed numbers that can be tried", "Hold", "Share, % (95 % interval)"),
                  [(text, found[age]["packages"], found[age]["claims"], found[age]["held"],
                    f"{100.0 * found[age]['share']:.0f} ({100.0 * found[age]['low']:.0f} … {100.0 * found[age]['high']:.0f})")
                   for age, text in AGES.items() if age in found])


def why_they_fail() -> str:
    found = result("r5_ageing")["summary"]
    ages = [age for age in AGES if age in found]
    rows = [(text, *(found[age]["outcomes"].get(key, 0) for age in ages)) for key, text in (
        ("same text", "holds, the same text"), ("same numbers", "holds, other text"), ("other numbers", "**another number**"), ("other shape", "**another number of numbers**"))]
    causes = sorted({cause for age in ages for cause in found[age]["causes"]})
    rows += [(f"cannot be run: {cause}", *(found[age]["causes"].get(cause, 0) for age in ages)) for cause in causes]
    rows += [(text, *(found[age]["outcomes"].get(key, 0) for age in ages)) for key, text in (
        ("not decidable here", "not tried: needs the network"), ("skipped by the authors", "not tried: marked by the authors"))]
    return _table(("Outcome", *(AGES[age] for age in ages)), rows)


def packages() -> str:
    data = result("r5_ageing")
    rows = []
    for item in data["packages"]:
        claims = item["ages"].get("today", {"claims": []})["claims"]
        kept = [claim for claim in claims if claim["outcome"] not in ("not decidable here", "skipped by the authors")]
        held = sum(claim["outcome"] in ("same text", "same numbers") for claim in kept)
        rows.append((item["package"], item["version"], item["uploaded"], f"{held} of {len(kept)}" if kept else "–"))
    return _table(("Package", "Release", "Uploaded", "Numbers that hold"), rows)


def drawn() -> str:
    data = result("r5_ageing")
    return f"{data['visited']} names, {len(data['of_the_fields'])} packages of these fields"


def half_that_hold() -> str:
    found = result("r5_ageing")["summary"]["today"]
    return f"{found['held']} of {found['claims']} printed numbers"


def packages_needed() -> str:
    """For a 95 % interval of ten points on either side of the mean share of a package."""
    return str(math.ceil((1.96 * statistics.stdev(result("r5_ageing")["summary"]["today"]["by_package"]) / 0.1) ** 2))


# ------------------------------------------------------------------ R-6

def _response(name: str) -> dict[str, Any]:
    return json.loads((HERE / "r6_coaxial_response" / name).read_text("utf-8"))


def response_phases() -> str:
    loads, measured, found = (_response(name) for name in ("data/load_points.json", "data/measured.json", "result.json"))
    registered = _response("registration.json")["predictions"]["BKN"]
    rows = []
    for name, item in measured["bkn"].items():
        phase = item["phase_deg"]
        rows.append((name, loads["bkn"]["points"][name]["frequency_hz"], f"{registered[name]['gain']:.2f}", f"{registered[name]['phase_deg']:.0f}",
                     "not coherent" if phase is None else f"{phase:.0f}",
                     f"{item['time_lag_ms']:g} ± {item['time_lag_uncertainty_ms']:g}", f"{found['phase_from_printed_time_lag_deg'][name]:.0f}"))
    return _table(("Load point", "1L, Hz", "Gain, predicted", "Phase, predicted, deg", "Phase, measured, deg", "Printed time lag, ms", "Phase from it, deg"), rows)


def response_order() -> str:
    registered, measured = _response("registration.json")["predictions"]["BKD"], _response("data/measured.json")["bkd"]
    rows = [(name, measured[name], f"{item['gain']:.3f}", f"{item['needed_gain']:.3f}", f"{item['gain_over_needed']:.3f}")
            for name, item in sorted(registered.items(), key=lambda pair: pair[1]["gain_over_needed"])]
    return _table(("Load point", "In the test", "Gain of the flame", "Gain that 1T needs", "Ratio"), rows)


SECTIONS: dict[str, Callable[[], str]] = {
    "r1-left-out": left_out, "r1-scores": scores, "r1-scatter": scatter_given, "r1-parameters": parameters, "r1-synthetic": synthetic, "r1-third": third_combustor,
    "r1-lags": lags, "r1-fit-to-all": fit_to_all, "r1-fall": fall_of_the_rate,
    "r3-tuning": tuning, "r3-best": best_tuning, "r3-second": second_program, "r3-known": known_flame, "r3-groups": engine_groups, "r3-met": factors_met, "r4-searches": searches, "r4-details": search_details, "r4-decision": decided, "r4-modes": proven_modes, "r4-proofs": proofs,
    "r5-numbers": printed_numbers, "r5-causes": why_they_fail, "r5-packages": packages, "r5-drawn": drawn, "r5-hold": half_that_hold,
    "r5-size": packages_needed, "r6-phases": response_phases, "r6-order": response_order,
}
