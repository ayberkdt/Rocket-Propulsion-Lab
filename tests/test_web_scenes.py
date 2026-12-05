"""Workbench 3D scenes (web/scenes/): API contour → GPU tables, and the scene pages' wiring.

The adapter (scenes/nozzle-adapter.mjs) is pure JavaScript, so it runs under Node against a
contour computed by the real route. Skipped when Node is not installed.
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

from rocket_propulsion.api.routes import calculate_nozzle_contour_route
from rocket_propulsion.api.server import WEB_ROOT, resolve_web_asset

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
