"""Workbench 3D scenes (web/scenes/): API results → scene inputs, and the scene pages' wiring.

The adapters (scenes/*-adapter.mjs) are pure JavaScript, so they run under Node against results
computed by the real routes. Skipped when Node is not installed.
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
from rocket_propulsion.api.routes import calculate_nozzle_contour_route
from rocket_propulsion.api.server import WEB_ROOT, resolve_web_asset
from rocket_propulsion.api.thermal_routes import regen_chamber_route
from rocket_propulsion.api.transient_routes import simulate_blowdown_route

SCENES = WEB_ROOT / "scenes"

# Same request as scenes/nozzle-flow.mjs fetchContour().
CONTOUR_REQUEST = {
    "contour": "rao",
    "throat_area_m2": 0.01,
    "area_ratio": 25.0,
    "gamma": 1.22,
    "half_angle_deg": 15,
    "chamber_radius_ratio": 2.5,
    "bell_length_fraction": 0.8,
    "characteristic_count": 20,
    "throat_angle_deg": 30,
    "exit_angle_deg": 8,
    "station_count": 161,
    "axisymmetric_correction": True,
    "include_exports": False,
    "include_comparison": False,
    "angular_segments": 32,
}

NODE_CHECK = r"""
import { readFileSync } from "node:fs";
import { pathToFileURL } from "node:url";
const [adapterPath, dataPath] = process.argv.slice(2);
const { geometryFromContour, flowTables, interpolate } = await import(pathToFileURL(adapterPath));
const data = JSON.parse(readFileSync(dataPath, "utf8"));
const geo = geometryFromContour(data);
const tab = flowTables(geo, data);
const xs = data.stations.map((s) => s.x_m), ms = data.stations.map((s) => s.mach);
const machAt = (x) => tab.alan[Math.round((x - tab.x0) / (tab.x1 - tab.x0) * (tab.n - 1)) * 4 + 2];
const times = [];
for (let k = 0; k < tab.n; k++) times.push(tab.zaman[k * 4]);
let refused = false;
try { geometryFromContour({ ...data, stations: [...data.stations].reverse() }); } catch { refused = true; }
console.log(JSON.stringify({
  rt: geo.rt, L: geo.L, xEnj: geo.xEnj, eps: geo.eps,
  radiusAtThroat: geo.R(0), radiusAtExit: geo.R(geo.L),
  xAlanEps: geo.xAlan(geo.eps), xAlanHalf: geo.xAlan(0.5 * geo.eps),
  areaAtHalf: (geo.R(geo.xAlan(0.5 * geo.eps)) / geo.rt) ** 2,
  machThroatTable: machAt(0), machThroatApi: interpolate(xs, ms, 0), machExitTable: machAt(geo.L),
  n: tab.n, alanLength: tab.alan.length, timeFirst: times[0], timeLast: times[times.length - 1],
  timeMonotonic: times.every((t, i) => i === 0 || t >= times[i - 1] - 1e-7),
  totalTime: tab.T, refusesDecreasingX: refused,
}));
"""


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


@unittest.skipIf(shutil.which("node") is None, "Node.js is not installed")
class NozzleAdapterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.data = calculate_nozzle_contour_route(dict(CONTOUR_REQUEST))
        with tempfile.TemporaryDirectory() as folder:
            data_path = Path(folder) / "contour.json"
            data_path.write_text(json.dumps(cls.data), encoding="utf-8")
            script = Path(folder) / "check.mjs"
            script.write_text(NODE_CHECK, encoding="utf-8")
            run = subprocess.run(
                ["node", str(script), str(SCENES / "nozzle-adapter.mjs"), str(data_path)],
                capture_output=True,
                text=True,
                encoding="utf-8",
                timeout=60,
                check=False,
            )
        if run.returncode != 0:
            raise AssertionError(run.stderr)
        cls.result = json.loads(run.stdout)

    def test_geometry_keeps_the_api_contour(self) -> None:
        result, data = self.result, self.data
        self.assertAlmostEqual(result["rt"], data["throat_radius_m"])
        self.assertAlmostEqual(result["eps"], data["area_ratio"])
        self.assertAlmostEqual(
            result["radiusAtThroat"], data["throat_radius_m"], delta=0.01 * data["throat_radius_m"]
        )
        self.assertAlmostEqual(
            result["radiusAtExit"], data["exit_radius_m"], delta=0.01 * data["exit_radius_m"]
        )
        self.assertLess(result["xEnj"], 0.0)
        self.assertGreater(result["L"], 0.0)

    def test_area_ratio_lookup_inverts_the_contour(self) -> None:
        self.assertAlmostEqual(self.result["xAlanEps"], self.result["L"])
        self.assertAlmostEqual(self.result["areaAtHalf"], 0.5 * self.result["eps"], places=6)

    def test_tables_carry_the_api_mach_number(self) -> None:
        result = self.result
        self.assertEqual(result["alanLength"], 4 * result["n"])
        self.assertAlmostEqual(result["machThroatTable"], result["machThroatApi"], delta=0.05)
        self.assertAlmostEqual(
            result["machExitTable"], self.data["stations"][-1]["mach"], delta=0.02
        )

    def test_flight_time_table_spans_the_domain(self) -> None:
        self.assertAlmostEqual(self.result["timeFirst"], 0.0, places=6)
        self.assertAlmostEqual(self.result["timeLast"], 1.0, places=4)
        self.assertTrue(self.result["timeMonotonic"])
        self.assertGreater(self.result["totalTime"], 0.0)

    def test_refuses_stations_that_do_not_increase_in_x(self) -> None:
        self.assertTrue(self.result["refusesDecreasingX"])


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
                for layer in ("Computed", "Modelled", "Schematic"):
                    self.assertIn(f"<dt>{layer}</dt>", html)
                    self.assertIn(f"<b>{layer}</b>", html)   # the one-line legend of small frames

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

    def test_every_library_card_opens_a_served_scene_page(self) -> None:
        html = (WEB_ROOT / "index.html").read_text(encoding="utf-8")
        slugs = re.findall(r'data-scene-page="([\w-]+)"', html)
        self.assertEqual(len(slugs), len(set(slugs)), "a scene is listed twice")
        self.assertGreaterEqual(len(slugs), 12)
        for slug in slugs:
            with self.subTest(scene=slug):
                self.assertIsNotNone(
                    resolve_web_asset(f"/vendor/sunumatik/presets/{slug}/index.html")
                )
        self.assertIn('href="#library"', html)


if __name__ == "__main__":
    unittest.main()
