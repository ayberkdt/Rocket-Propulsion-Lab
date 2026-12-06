"""Workbench 3D scenes (web/scenes/): API results → scene inputs, and the scene pages' wiring.

The adapters (scenes/*-adapter.mjs) and the live nozzle model (scenes/nozzle-live-model.mjs) are pure
JavaScript, so they run under Node against results computed by the real routes. Skipped when Node is
not installed.
"""

from __future__ import annotations

import json
import posixpath
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from rocket_propulsion.api.combustion_dynamics_routes import combustion_stability_route
from rocket_propulsion.api.routes import calculate_nozzle_route
from rocket_propulsion.api.server import WEB_ROOT, resolve_web_asset
from rocket_propulsion.api.thermal_routes import regen_chamber_route
from rocket_propulsion.api.transient_routes import simulate_blowdown_route

SCENES = WEB_ROOT / "scenes"

def run_node_check(script: str, adapter: str, data: dict, *args: str) -> dict:
    """Runs `script` under Node with the adapter path, a JSON file of `data` and extra arguments."""
    with tempfile.TemporaryDirectory() as folder:
        data_path = Path(folder) / "result.json"
        data_path.write_text(json.dumps(data), encoding="utf-8")
        check = Path(folder) / "check.mjs"
        check.write_text(script, encoding="utf-8")
        run = subprocess.run(
            ["node", str(check), str(SCENES / adapter), str(data_path), *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=60,
            check=False,
        )
    if run.returncode != 0:
        raise AssertionError(run.stderr)
    return json.loads(run.stdout)


# The nozzle-form defaults; the live 3D view (scenes/nozzle-live-model.mjs) computes its state in the
# browser from these fields, so it must agree with /api/v1/nozzle on every value both report.
NOZZLE_DEFAULTS = {
    "area_ratio": 20.0,
    "gamma": 1.22,
    "throat_area_m2": 0.01,
    "chamber_pressure_pa": 7.0e6,
    "chamber_temperature_k": 3500.0,
    "gas_constant_j_kg_k": 355.0,
    "ambient_pressure_pa": 101325.0,
}
NOZZLE_CASES = {
    "sea level, separated": {},
    "1 kPa, underexpanded": {"ambient_pressure_pa": 1000.0},
    "vacuum": {"ambient_pressure_pa": 0.0},
    "short bell, attached": {"area_ratio": 8.0, "ambient_pressure_pa": 60000.0},
    "hot gas": {"gamma": 1.3, "chamber_temperature_k": 3000.0, "ambient_pressure_pa": 20000.0},
}

LIVE_MODEL_CHECK = r"""
import { readFileSync } from "node:fs";
import { pathToFileURL } from "node:url";
const [modelPath, dataPath] = process.argv.slice(2);
const M = await import(pathToFileURL(modelPath));
const out = {};
for (const [name, fields] of Object.entries(JSON.parse(readFileSync(dataPath, "utf8")))) {
  const c = M.readCase(fields);
  const s = M.caseState(M.caseGeometry(c), c);
  out[name] = { Me: s.Me, pe: s.pe, Te: s.exit.T, ue: s.exit.u, mdot: s.mdot, cStar: s.cStar,
    regime: s.regime, thrust: s.thrust, separated: Boolean(s.ayrilma), summary: M.regimeSummary(s) };
}
out.fallback = M.readCase({ area_ratio: "-3", gamma: "1", chamber_pressure_pa: "x", ambient_pressure_pa: "0" });
console.log(JSON.stringify(out));
"""

# API regime → live regime code (the live model adds Summerfield separation to "overexpanded").
REGIMES = {"underexpanded": {"az"}, "overexpanded": {"asiri", "ayrik"}, "ideally expanded": {"uyumlu"}}


@unittest.skipIf(shutil.which("node") is None, "Node.js is not installed")
class NozzleLiveModelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.cases = {name: {**NOZZLE_DEFAULTS, **change} for name, change in NOZZLE_CASES.items()}
        cls.api = {name: calculate_nozzle_route(dict(case)) for name, case in cls.cases.items()}
        cls.live = run_node_check(LIVE_MODEL_CHECK, "nozzle-live-model.mjs", cls.cases)

    def test_exit_state_and_mass_flow_match_the_nozzle_route(self) -> None:
        keys = {
            "Me": "exit_mach",
            "pe": "exit_pressure_pa",
            "Te": "exit_temperature_k",
            "ue": "exit_velocity_m_s",
            "mdot": "mass_flow_kg_s",
            "cStar": "characteristic_velocity_m_s",
        }
        for name, api in self.api.items():
            for live_key, api_key in keys.items():
                with self.subTest(case=name, value=api_key):
                    self.assertAlmostEqual(
                        self.live[name][live_key], api[api_key], delta=1e-9 * abs(api[api_key])
                    )

    def test_attached_thrust_matches_and_separation_follows_summerfield(self) -> None:
        for name, api in self.api.items():
            live, case = self.live[name], self.cases[name]
            with self.subTest(case=name):
                pa = case["ambient_pressure_pa"]
                separates = pa > 0 and api["exit_pressure_pa"] < 0.4 * pa
                self.assertEqual(live["separated"], separates)
                self.assertEqual(live["regime"] == "ayrik", separates)
                if not separates:
                    self.assertAlmostEqual(live["thrust"], api["thrust_n"], delta=1e-9 * api["thrust_n"])
                else:   # the separated jet loses less to overexpansion than the attached estimate
                    self.assertGreater(live["thrust"], api["thrust_n"])

    def test_regime_agrees_with_the_route(self) -> None:
        for name, api in self.api.items():
            with self.subTest(case=name):
                if self.cases[name]["ambient_pressure_pa"] == 0:
                    self.assertEqual(self.live[name]["regime"], "vakum")
                else:
                    self.assertIn(self.live[name]["regime"], REGIMES[api["pressure_regime"]])
                self.assertTrue(self.live[name]["summary"]["title"])

    def test_bad_fields_fall_back_to_the_defaults(self) -> None:
        fallback = self.live["fallback"]
        self.assertEqual(fallback["area_ratio"], NOZZLE_DEFAULTS["area_ratio"])
        self.assertEqual(fallback["gamma"], NOZZLE_DEFAULTS["gamma"])
        self.assertEqual(fallback["chamber_pressure_pa"], NOZZLE_DEFAULTS["chamber_pressure_pa"])
        self.assertEqual(fallback["ambient_pressure_pa"], 0)


# Same fields as the workbench's combustion-stability-form defaults.
STABILITY_REQUEST = {
    "propellant_pair": "LOX_CH4",
    "contraction_ratio": "3",
    "chamber_radius_m": "0.1",
    "chamber_length_m": "0.3",
    "oxidizer_drop_fraction": "0.2",
    "fuel_drop_fraction": "0.2",
    "combustion_time_lag_s": "0.0008",
}

STABILITY_CHECK = r"""
import { readFileSync } from "node:fs";
import { pathToFileURL } from "node:url";
const [adapterPath, dataPath, radius] = process.argv.slice(2);
const A = await import(pathToFileURL(adapterPath));
const data = JSON.parse(readFileSync(dataPath, "utf8"));
const rc = Number(radius), a = data.chamber.sound_speed_m_s;
const modes = A.modesFromResult(data);
// pure transverse modes: f = a s / (2π rc) with the API's own eigenvalue, sound speed and our radius
const transverse = data.modes.filter((m) => /^\d+[TR](\d+[TR])*$/.test(m.name))
  .map((m) => ({ name: m.name, api: m.frequency_hz, shape: a * m.eigenvalue / (2 * Math.PI * rc) }));
const oneT = { m: 1, radial: 0, j: 0, s: data.modes.find((m) => m.name === "1T").eigenvalue };
const oneR = { m: 0, radial: 1, j: 0, s: data.modes.find((m) => m.name === "1R").eigenvalue };
const oneL = { m: 0, radial: 0, j: 1, s: 0 };
const field = A.pressureField(oneT);
let peak = 0;
for (let i = 0; i <= 50; i++) for (let k = 0; k <= 72; k++) peak = Math.max(peak, Math.abs(field(i / 50, k * Math.PI / 36, 0)));
let unknown = false;
try { A.parseModeName("1X"); } catch { unknown = true; }
console.log(JSON.stringify({
  names: modes.map((m) => m.name), frequencies: modes.map((m) => m.frequency),
  parsed: A.parseModeName("1T1R1L"), transverse,
  peak, wallAt90: field(1, Math.PI / 2, 0), axisOneR: A.pressureField(oneR)(0, 0, 0),
  oneRCircles: A.nodes(oneR).circles, oneLPlanes: A.nodes(oneL).planes, oneTDiameters: A.nodes(oneT).diameters,
  oneLHalfway: A.pressureField(oneL)(0.5, 0, 0.5), unknownRefused: unknown,
}));
"""


@unittest.skipIf(shutil.which("node") is None, "Node.js is not installed")
class StabilityAdapterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.data = combustion_stability_route(dict(STABILITY_REQUEST))
        cls.result = run_node_check(
            STABILITY_CHECK,
            "stability-adapter.mjs",
            cls.data,
            STABILITY_REQUEST["chamber_radius_m"],
        )

    def test_offers_the_four_lowest_modes_of_the_result(self) -> None:
        lowest = sorted(self.data["modes"], key=lambda mode: mode["frequency_hz"])[:4]
        self.assertEqual(self.result["names"], [mode["name"] for mode in lowest])
        self.assertEqual(self.result["frequencies"], [mode["frequency_hz"] for mode in lowest])

    def test_mode_names_give_the_shape_orders(self) -> None:
        self.assertEqual(self.result["parsed"], {"m": 1, "radial": 1, "j": 1})
        self.assertTrue(self.result["unknownRefused"])

    def test_shape_uses_the_eigenvalue_behind_the_api_frequency(self) -> None:
        # f = a s / (2π rc) holds for every pure transverse mode: the drawn shape J_m(s r/rc) is the
        # mode whose frequency the panel shows, for this chamber radius and sound speed.
        self.assertGreaterEqual(len(self.result["transverse"]), 3)
        for mode in self.result["transverse"]:
            with self.subTest(mode=mode["name"]):
                self.assertAlmostEqual(mode["shape"], mode["api"], delta=1e-6 * mode["api"])

    def test_field_is_normalised_and_has_its_nodes(self) -> None:
        result = self.result
        self.assertAlmostEqual(result["peak"], 1.0, places=6)
        self.assertAlmostEqual(result["wallAt90"], 0.0, places=9)   # 1T: nodal diameter at θ = 90°
        self.assertAlmostEqual(abs(result["axisOneR"]), 1.0, places=6)
        self.assertAlmostEqual(result["oneRCircles"][0], 2.404825557695773 / 3.8317059702075125, places=5)
        self.assertEqual(result["oneLPlanes"], [0.5])
        self.assertAlmostEqual(result["oneTDiameters"][0], 1.5707963267948966)
        self.assertAlmostEqual(result["oneLHalfway"], 0.0, places=9)


# Same fields as the workbench's transient-blowdown-form defaults.
BLOWDOWN_REQUEST = {
    "initial_pressure_pa": "2000000",
    "minimum_supply_pressure_pa": "1000000",
    "initial_propellant_mass_kg": "10",
    "initial_ullage_volume_m3": "0.01",
    "delivered_thrust_n": "100",
}

BLOWDOWN_CHECK = r"""
import { readFileSync } from "node:fs";
import { pathToFileURL } from "node:url";
const [adapterPath, dataPath] = process.argv.slice(2);
const A = await import(pathToFileURL(adapterPath));
const data = JSON.parse(readFileSync(dataPath, "utf8"));
const tank = A.tankFromResult(data);
const c = data.series.history.columns, last = c.time_s.length - 1;
const start = A.stateAt(tank, 0), end = A.stateAt(tank, tank.duration), beyond = A.stateAt(tank, 2 * tank.duration);
const k = Math.floor(last / 3), mid = A.stateAt(tank, c.time_s[k]);
// liquid volume from the history's own mass must equal tank volume minus the history's gas volume
let closure = 0;
for (let i = 0; i <= last; i++) closure = Math.max(closure, Math.abs((tank.volume - c.ullage_volume_m3[i]) - c.remaining_propellant_mass_kg[i] / tank.density));
let refused = false;
try { A.tankFromResult({ ...data, series: { history: { columns: { ...c, time_s: [...c.time_s].reverse() } } } }); } catch { refused = true; }
console.log(JSON.stringify({
  volume: tank.volume, radius: tank.radius, ratio: tank.ratio, duration: tank.duration,
  start, end, beyond, mid, midApi: { pressure: c.supply_pressure_pa[k], thrust: c.delivered_thrust_n[k], mass: c.remaining_propellant_mass_kg[k] },
  closure, clockStart: A.burnTime(tank, 0), clockEnd: A.burnTime(tank, 12), clockHold: A.burnTime(tank, 13.5), clockWrap: A.burnTime(tank, 14),
  refusesDecreasingTime: refused,
}));
"""


@unittest.skipIf(shutil.which("node") is None, "Node.js is not installed")
class BlowdownAdapterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.data = simulate_blowdown_route(dict(BLOWDOWN_REQUEST))
        cls.result = run_node_check(BLOWDOWN_CHECK, "blowdown-adapter.mjs", cls.data)

    def test_tank_volume_is_initial_gas_plus_liquid(self) -> None:
        inputs = self.data["inputs"]
        volume = (
            inputs["initial_ullage_volume_m3"]
            + inputs["initial_propellant_mass_kg"] / inputs["propellant_density_kg_m3"]
        )
        self.assertAlmostEqual(self.result["volume"], volume)
        self.assertAlmostEqual(4.0 / 3.0 * 3.141592653589793 * self.result["radius"] ** 3, volume)
        self.assertAlmostEqual(self.result["ratio"], volume / inputs["initial_ullage_volume_m3"])

    def test_states_are_the_api_history(self) -> None:
        result, summary = self.result, self.data["summary"]
        self.assertAlmostEqual(result["start"]["pressure"], summary["initial_supply_pressure_pa"])
        self.assertAlmostEqual(result["end"]["pressure"], summary["final_supply_pressure_pa"])
        self.assertAlmostEqual(result["end"]["mass"], summary["final_remaining_propellant_kg"], places=6)
        self.assertAlmostEqual(result["end"]["thrust"], summary["final_delivered_thrust_n"])
        for key in ("pressure", "thrust", "mass"):
            self.assertAlmostEqual(result["mid"][key], result["midApi"][key])
        self.assertEqual(result["beyond"], result["end"])   # clamps at cutoff

    def test_drained_share_follows_the_gas_volume(self) -> None:
        result, summary = self.result, self.data["summary"]
        self.assertAlmostEqual(result["start"]["drained"], 0.0)
        consumed = summary["consumed_propellant_kg"] / self.data["inputs"]["initial_propellant_mass_kg"]
        self.assertAlmostEqual(result["end"]["drained"], consumed, places=5)
        self.assertLess(result["closure"], 1e-9)   # the history's gas and liquid fill the tank

    def test_display_clock_plays_holds_and_repeats(self) -> None:
        result = self.result
        self.assertEqual(result["clockStart"], 0.0)
        self.assertAlmostEqual(result["clockEnd"], result["duration"])
        self.assertAlmostEqual(result["clockHold"], result["duration"])
        self.assertAlmostEqual(result["clockWrap"], 0.0)
        self.assertTrue(result["refusesDecreasingTime"])


# Same defaults as the regen form (index.html) and scenes/regen-wall.mjs DEFAULTS.
REGEN_REQUEST = {
    "propellant_pair": "LOX_CH4",
    "coolant": "methane",
    "chamber_pressure_pa": "7000000",
    "channel_count": "100",
    "wall_material": "grcop-84",
}

REGEN_CHECK = r"""
import { readFileSync } from "node:fs";
import { pathToFileURL } from "node:url";
const [adapterPath, dataPath, channels] = process.argv.slice(2);
const A = await import(pathToFileURL(adapterPath));
const data = JSON.parse(readFileSync(dataPath, "utf8"));
const wall = A.wallFromResult(data, channels);
const atStations = wall.contour.map(([, y]) => A.hotWallAt(wall, y));
const refuses = (bad) => { try { A.wallFromResult(bad, channels); return false; } catch { return true; } };
console.log(JSON.stringify({
  ...wall, atStations,
  between: A.hotWallAt(wall, (wall.contour[0][1] + wall.contour[1][1]) / 2),
  refusesDecreasingX: refuses({ ...data, stations: [...data.stations].reverse() }),
  refusesNoChannels: (() => { try { A.wallFromResult(data, "0"); return false; } catch { return true; } })(),
  angles: [A.sliceAngle(100), A.sliceAngle(24), A.sliceAngle(400)],
}));
"""


@unittest.skipIf(shutil.which("node") is None, "Node.js is not installed")
class RegenAdapterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.data = regen_chamber_route(dict(REGEN_REQUEST))
        cls.result = run_node_check(REGEN_CHECK, "regen-adapter.mjs", cls.data, REGEN_REQUEST["channel_count"])

    def test_contour_is_the_api_stations(self) -> None:
        stations, result = self.data["stations"], self.result
        self.assertEqual(len(result["contour"]), len(stations))
        x0 = stations[0]["x_m"]
        for (radius, y), station in zip(result["contour"], stations):
            self.assertEqual(radius, station["radius_m"])
            self.assertAlmostEqual(y, -(station["x_m"] - x0))
        radii = [s["radius_m"] for s in stations]
        self.assertEqual(result["throat"], radii.index(min(radii)))

    def test_channel_geometry_is_the_solved_case(self) -> None:
        throat, result = self.data["stations"][self.result["throat"]], self.result
        self.assertEqual(result["N"], int(REGEN_REQUEST["channel_count"]))
        self.assertEqual(result["width"], throat["channel_width_m"])
        self.assertEqual(result["height"], throat["channel_height_m"])
        self.assertEqual(result["wall"], throat["hot_wall_thickness_m"])

    def test_gas_face_temperature_is_the_api_hot_wall(self) -> None:
        stations, result = self.data["stations"], self.result
        for value, station in zip(result["atStations"], stations):
            self.assertAlmostEqual(value, station["hot_wall_temperature_k"])
        low, high = sorted(s["hot_wall_temperature_k"] for s in stations[:2])
        self.assertTrue(low <= result["between"] <= high)
        self.assertEqual(stations[result["hottest"]]["hot_wall_temperature_k"], self.data["maximum_hot_wall_temperature_k"])
        self.assertEqual(result["limit"], self.data["wall_limit_temperature_k"])

    def test_refuses_bad_input_and_keeps_a_readable_slice(self) -> None:
        self.assertTrue(self.result["refusesDecreasingX"])
        self.assertTrue(self.result["refusesNoChannels"])
        pi = 3.141592653589793
        self.assertEqual(self.result["angles"], [pi / 3, pi / 2, pi / 3])   # ≥ 6 channel pitches, 60–90°


class ScenePageTests(unittest.TestCase):
    def test_every_scene_page_resolves_its_three_import_map(self) -> None:
        pages = sorted(SCENES.glob("*.html"))
        self.assertTrue(pages)
        for page in pages:
            with self.subTest(page=page.name):
                html = page.read_text(encoding="utf-8")
                imports = json.loads(
                    re.search(r'<script type="importmap">(.*?)</script>', html, re.DOTALL).group(1)
                )
                target = imports["imports"]["three"]
                url = (
                    target
                    if target.startswith("/")
                    else posixpath.normpath(posixpath.join("/scenes", target))
                )
                self.assertIsNotNone(resolve_web_asset(url), f"{page.name}: {url} is not served")

    def test_every_scene_figure_names_a_scene_page_and_a_real_form(self) -> None:
        html = (WEB_ROOT / "index.html").read_text(encoding="utf-8")
        figures = re.findall(r"<figure[^>]*\bdata-scene=\"([\w-]+)\"[^>]*>", html)
        self.assertGreaterEqual(len(figures), 2)
        for name in figures:
            with self.subTest(scene=name):
                self.assertIsNotNone(resolve_web_asset(f"/scenes/{name}.html"))
        for form in re.findall(r'data-scene-form="([\w-]+)"', html):
            with self.subTest(form=form):
                self.assertIn(f'id="{form}"', html)

    def test_every_scene_page_separates_computed_modelled_and_schematic(self) -> None:
        for page in sorted(SCENES.glob("*.html")):
            with self.subTest(page=page.name):
                html = page.read_text(encoding="utf-8")
                # either a one-line legend (small frames) or a toggle that opens the full list
                toggled = 'aria-controls="sources"' in html
                for layer in ("Computed", "Modelled", "Schematic"):
                    self.assertIn(f"<dt>{layer}</dt>", html)
                    if not toggled:
                        self.assertIn(f"<b>{layer}</b>", html)

    def test_result_scenes_use_the_shared_runtime_and_their_route(self) -> None:
        html = (WEB_ROOT / "index.html").read_text(encoding="utf-8")
        figures = re.findall(r"<figure[^>]*\bdata-scene-result\b[^>]*>", html)
        self.assertTrue(figures)
        routes = {
            "stability-modes": "/api/v1/combustion-stability",
            "blowdown-tank": "/api/v1/transient/blowdown",
            "regen-wall": "/api/v1/regen-chamber",
        }
        for figure in figures:
            name = re.search(r'data-scene="([\w-]+)"', figure).group(1)
            with self.subTest(scene=name):
                self.assertIn("data-scene-form=", figure)
                self.assertIn("data-scene-note=", figure)   # its own no-WebGL line, not the nozzle's
                module = (SCENES / f"{name}.mjs").read_text(encoding="utf-8")
                self.assertIn('from "./scene-shell.mjs"', module)
                self.assertIn(routes[name], module)

    def test_host_posts_the_solved_result_to_result_scenes(self) -> None:
        host = (SCENES / "host.mjs").read_text(encoding="utf-8")
        self.assertIn('"sceneResult" in figure.dataset', host)
        self.assertIn("result: solved.result", host)
        shell = (SCENES / "scene-shell.mjs").read_text(encoding="utf-8")
        for message in ("rpl-scene-ready", "rpl-scene-params", "rpl-scene-visible"):
            self.assertIn(message, shell)


if __name__ == "__main__":
    unittest.main()
