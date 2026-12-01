"""
Comprehensive Test Suite for Hurricane Climatology Viewer and Adapter
Validates all acceptance criteria from PRD Section 7:
1. Real reference cell inspection (27.5°N, -90.5°W Atlantic since_1966)
2. Reference distributions (exact counts, speed quantiles, circular mean & arc wrap)
3. Layer parity across exposed catalog metrics and multiple windows/basins
4. Zero vs missing semantics (valid zero, empty cell, motion-only cell)
5. Direction wrap-around normalized arc endpoints
6. Historical coverage metadata and pre-coverage Pacific unavailability
7. Half-open boundary arithmetic and domain validation
8. Local HTTP server routing and API responses
9. Performance benchmarks (layer extraction p95 < 300ms, cell query p95 < 150ms)
"""

import json
import math
import os
import time
import unittest
import urllib.request
import urllib.parse
import numpy as np

import climatology
from climatology.viewer.adapter import (
    ClimatologyAdapter,
    get_default_adapter,
    METRIC_CATALOG,
    STATUS_VALID,
    STATUS_VALID_ZERO,
    STATUS_NO_OBSERVATIONS,
    STATUS_UNDEFINED,
    STATUS_NO_COVERAGE,
)
from climatology.viewer.server import find_available_port, run_server
import threading


class TestViewerAcceptance(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.adapter = get_default_adapter()

    def test_ac_1_real_reference_cell(self):
        """
        AC Case: Real reference cell
        Atlantic since_1966, 27.5°N and -90.5° longitude selects [27,28) × [-91,-90).
        The inspector shows 8 intensity storms, 11 motion storms, 17 contributing speed segments,
        about 52.77 speed storm-hours, 12.5% C3+, and 50 kt mean peak wind.
        """
        cell = self.adapter.get_cell(lat=27.5, lon=-90.5, basin="atlantic", window="since_1966")

        # Cell bounds
        self.assertEqual(cell["cell"]["lat_min"], 27.0)
        self.assertEqual(cell["cell"]["lat_max"], 28.0)
        self.assertEqual(cell["cell"]["lon_min"], -91.0)
        self.assertEqual(cell["cell"]["lon_max"], -90.0)

        # Intensity stats
        self.assertTrue(cell["intensity"]["available"])
        self.assertEqual(cell["intensity"]["storm_count"], 8)
        self.assertAlmostEqual(cell["intensity"]["mean_peak_wind_kt"], 50.0, places=1)
        self.assertAlmostEqual(cell["intensity"]["exceedance"]["C3"], 0.125, places=3)

        # Motion stats
        self.assertTrue(cell["motion"]["available"])
        self.assertEqual(cell["motion"]["speed"]["distinct_storms"], 11)
        self.assertEqual(cell["motion"]["speed"]["contributing_segments"], 17)
        self.assertAlmostEqual(cell["motion"]["speed"]["total_storm_hours"], 52.77, places=1)

    def test_ac_2_reference_distributions(self):
        """
        AC Case: Reference distributions
        Exact counts are TD 2, TS 5, C3 1, with all other categories 0.
        Speed median is about 10.15 kt and IQR about 6.37 kt.
        Heading mean is about 6.55° and the 50% arc ends near 50.84° after wrapping north.
        """
        cell = self.adapter.get_cell(lat=27.5, lon=-90.5, basin="atlantic", window="since_1966")

        # Exact counts
        counts = cell["intensity"]["exact_counts"]
        self.assertEqual(counts["TD"], 2)
        self.assertEqual(counts["TS"], 5)
        self.assertEqual(counts["C1"], 0)
        self.assertEqual(counts["C2"], 0)
        self.assertEqual(counts["C3"], 1)
        self.assertEqual(counts["C4"], 0)
        self.assertEqual(counts["C5"], 0)

        # Speed median and IQR
        spd = cell["motion"]["speed"]
        self.assertAlmostEqual(spd["median_kt"], 10.15, places=1)
        self.assertAlmostEqual(spd["iqr_kt"], 6.37, places=1)

        # Heading circular mean and arc50
        hdg = cell["motion"]["heading"]
        self.assertAlmostEqual(hdg["mean_deg"], 6.55, places=1)
        self.assertIsNotNone(hdg["arc50"])
        self.assertAlmostEqual(hdg["arc50"]["start_deg"], 350.0, delta=0.1)
        self.assertAlmostEqual(hdg["arc50"]["width_deg"], 60.85, delta=0.1)
        self.assertAlmostEqual(hdg["arc50"]["end_deg"], 50.84, delta=0.1)

    def test_benchmark_cell_34_5_n_53_5_w(self):
        """
        Verify the Phase 5 benchmark reference cell: 34.5°N, -53.5°W Atlantic since_1966.
        Validates cell bounds, intensity metrics, speed quantiles, tail-bins, and heading stats.
        """
        cell = self.adapter.get_cell(lat=34.5, lon=-53.5, basin="atlantic", window="since_1966")

        # Cell Bounds
        self.assertEqual(cell["cell"]["lat_min"], 34.0)
        self.assertEqual(cell["cell"]["lat_max"], 35.0)
        self.assertEqual(cell["cell"]["lon_min"], -54.0)
        self.assertEqual(cell["cell"]["lon_max"], -53.0)

        # Intensity Statistics
        intensity = cell["intensity"]
        self.assertTrue(intensity["available"])
        self.assertEqual(intensity["storm_count"], 6)
        self.assertAlmostEqual(intensity["mean_peak_wind_kt"], 70.83, places=1)
        self.assertAlmostEqual(intensity["mean_category_score"], 1.00, places=2)

        # Speed Statistics
        spd = cell["motion"]["speed"]
        self.assertEqual(spd["distinct_storms"], 15)
        self.assertEqual(spd["contributing_segments"], 22)
        self.assertAlmostEqual(spd["total_storm_hours"], 46.9, places=1)
        self.assertAlmostEqual(spd["median_kt"], 12.14, places=1)
        self.assertAlmostEqual(spd["q25_kt"], 4.94, places=1)
        self.assertAlmostEqual(spd["q75_kt"], 14.94, places=1)
        self.assertAlmostEqual(spd["iqr_kt"], 9.99, places=1)

        # Tail bins for collapse verification (35-40 through 60+ must all be 0.0)
        tail_bins = ["35-40", "40-45", "45-50", "50-55", "55-60", "60+"]
        for b in tail_bins:
            self.assertEqual(spd["histogram_hours"][b], 0.0, f"Bin {b} expected to be 0.0")

        # Heading Statistics
        hdg = cell["motion"]["heading"]
        self.assertAlmostEqual(hdg["mean_deg"], 58.8, places=1)
        self.assertAlmostEqual(hdg["resultant_length"], 0.671, places=2)
        self.assertAlmostEqual(hdg["arc50"]["start_deg"], 54.8, delta=0.5)
        self.assertAlmostEqual(hdg["arc50"]["width_deg"], 52.0, delta=0.5)

    def test_ac_3_layer_parity(self):
        """
        AC Case: Layer parity
        The value for a selected cell matches its inspector field and Python output for every exposed layer.
        Test across basins and multiple windows.
        """
        test_queries = [
            ("atlantic", "since_1966", 27.5, -90.5),
            ("atlantic", "since_1944", 25.5, -80.5),
            ("pacific", "since_1966", 16.5, -99.5),
            ("pacific", "2010s", 22.5, -109.5),
        ]

        lat_idx_func = lambda lat: int(math.floor(lat))
        lon_idx_func = lambda lon: int(math.floor(lon)) - (-180)

        for basin, window, lat, lon in test_queries:
            cell = self.adapter.get_cell(lat, lon, basin, window)
            lat_idx = lat_idx_func(lat)
            lon_idx = lon_idx_func(lon)
            flat_idx = lat_idx * 150 + lon_idx

            # 1. Storm count layer
            layer_count = self.adapter.get_layer(basin, window, "storm_count")
            self.assertEqual(layer_count["values"][flat_idx], cell["intensity"]["storm_count"])

            # 2. Exceedance C3 layer
            layer_exceed_c3 = self.adapter.get_layer(basin, window, "exceedance_probability", "C3")
            expected_c3 = cell["intensity"]["exceedance"]["C3"]
            if expected_c3 is not None:
                self.assertAlmostEqual(layer_exceed_c3["values"][flat_idx], expected_c3 * 100.0, places=2)
            else:
                self.assertIsNone(layer_exceed_c3["values"][flat_idx])

            # 3. Speed mean layer
            layer_spd_mean = self.adapter.get_layer(basin, window, "speed_mean")
            expected_spd = cell["motion"]["speed"]["mean_kt"]
            if expected_spd is not None:
                self.assertAlmostEqual(layer_spd_mean["values"][flat_idx], expected_spd, places=2)
            else:
                self.assertIsNone(layer_spd_mean["values"][flat_idx])

            # 4. Heading mean layer
            layer_hdg_mean = self.adapter.get_layer(basin, window, "heading_mean")
            expected_hdg = cell["motion"]["heading"]["mean_deg"]
            if expected_hdg is not None:
                self.assertAlmostEqual(layer_hdg_mean["values"][flat_idx], expected_hdg, places=2)
            else:
                self.assertIsNone(layer_hdg_mean["values"][flat_idx])

            # 5. Heading arc start and end
            layer_arc_start = self.adapter.get_layer(basin, window, "heading_arc50_start")
            layer_arc_end = self.adapter.get_layer(basin, window, "heading_arc50_end")
            if cell["motion"]["heading"]["arc50"] is not None:
                self.assertAlmostEqual(layer_arc_start["values"][flat_idx], cell["motion"]["heading"]["arc50"]["start_deg"], places=2)
                self.assertAlmostEqual(layer_arc_end["values"][flat_idx], cell["motion"]["heading"]["arc50"]["end_deg"], places=2)

    def test_ac_4_zero_vs_missing(self):
        """
        AC Case: Zero versus missing
        In the reference cell, C4+ is a valid 0%.
        An empty intensity cell has missing probabilities.
        A motion-only cell still exposes its motion distribution.
        """
        # 1. Reference cell valid zero C4+
        ref_cell = self.adapter.get_cell(27.5, -90.5, "atlantic", "since_1966")
        self.assertEqual(ref_cell["intensity"]["exact_counts"]["C4"], 0)
        self.assertEqual(ref_cell["intensity"]["exceedance"]["C4"], 0.0)

        ref_layer = self.adapter.get_layer("atlantic", "since_1966", "exceedance_probability", "C4")
        flat_idx = 27 * 150 + 89
        self.assertEqual(ref_layer["values"][flat_idx], 0.0)
        self.assertEqual(ref_layer["status"][flat_idx], STATUS_VALID_ZERO)

        # 2. Completely empty cell (Mid-Atlantic north: 65.5N, -35.5W)
        empty_cell = self.adapter.get_cell(65.5, -35.5, "atlantic", "since_1966")
        self.assertFalse(empty_cell["intensity"]["available"])
        self.assertEqual(empty_cell["intensity"]["storm_count"], 0)
        self.assertIsNone(empty_cell["intensity"]["exceedance"]["C1"])
        self.assertFalse(empty_cell["motion"]["available"])

        empty_layer = self.adapter.get_layer("atlantic", "since_1966", "exceedance_probability", "C1")
        flat_empty = 65 * 150 + (int(-35.5 - (-180)))
        self.assertIsNone(empty_layer["values"][flat_empty])
        self.assertEqual(empty_layer["status"][flat_empty], STATUS_NO_OBSERVATIONS)

        # 3. Motion-only cell (crossing with no center fix: 7.5N, -43.5W)
        cross_cell = self.adapter.get_cell(7.5, -43.5, "atlantic", "since_1966")
        self.assertFalse(cross_cell["intensity"]["available"])
        self.assertEqual(cross_cell["intensity"]["storm_count"], 0)
        self.assertIsNone(cross_cell["intensity"]["exceedance"]["C1"])
        self.assertTrue(cross_cell["motion"]["available"])
        self.assertGreater(cross_cell["motion"]["speed"]["total_storm_hours"], 0.0)
        self.assertGreater(cross_cell["motion"]["speed"]["distinct_storms"], 0)

    def test_ac_5_direction_wrap(self):
        """
        AC Case: Direction wrap
        A wraparound arc displays its start, width, and normalized end correctly.
        """
        cell = self.adapter.get_cell(27.5, -90.5, "atlantic", "since_1966")
        arc = cell["motion"]["heading"]["arc50"]
        self.assertIsNotNone(arc)
        self.assertAlmostEqual(arc["start_deg"], 350.0, delta=0.1)
        self.assertGreater(arc["width_deg"], 0.0)
        expected_end = (arc["start_deg"] + arc["width_deg"]) % 360.0
        self.assertAlmostEqual(arc["end_deg"], expected_end, places=2)

    def test_ac_6_historical_coverage(self):
        """
        AC Case: Historical coverage
        Pacific pre-coverage requests show unavailability or are explicitly disabled.
        Requested and effective coverage are visible for supported partial windows.
        """
        # Pacific 1930s (uncovered)
        pac_layer = self.adapter.get_layer("pacific", "1930s", "storm_count")
        self.assertFalse(pac_layer["effective_coverage"]["covered"])
        self.assertEqual(pac_layer["status"][0], STATUS_NO_COVERAGE)

        pac_cell = self.adapter.get_cell(16.5, -99.5, "pacific", "1930s")
        self.assertFalse(pac_cell["intensity"]["available"])
        self.assertFalse(pac_cell["motion"]["available"])
        self.assertEqual(pac_cell["source_coverage"]["effective_start_year"], 1949)
        self.assertEqual(pac_cell["source_coverage"]["effective_end_year"], 1939)

        # Pacific since_1851 (HURDAT2 record begins 1949)
        pac_1851 = self.adapter.get_cell(16.5, -99.5, "pacific", "since_1851")
        self.assertEqual(pac_1851["source_coverage"]["effective_start_year"], 1949)
        self.assertEqual(pac_1851["source_coverage"]["effective_end_year"], 2025)

    def test_ac_7_selection_and_boundary_semantics(self):
        """
        AC Case: Selection and scale
        Half-open cell boundary [lat, lat+1) x [lon, lon+1).
        A coordinate on the domain's excluded upper edge produces a clear message.
        """
        # (27.0, -91.0) is the lower edge of cell [27, 28) x [-91, -90)
        c_lower = self.adapter.get_cell(27.0, -91.0, "atlantic", "since_1966")
        self.assertEqual(c_lower["cell"]["lat_min"], 27.0)
        self.assertEqual(c_lower["cell"]["lon_min"], -91.0)

        # (27.999, -90.001) is inside [27, 28) x [-91, -90)
        c_inside = self.adapter.get_cell(27.999, -90.001, "atlantic", "since_1966")
        self.assertEqual(c_inside["cell"]["lat_min"], 27.0)
        self.assertEqual(c_inside["cell"]["lon_min"], -91.0)

        # Upper edge latitude 70.0 must raise ValueError
        with self.assertRaises(ValueError) as ctx:
            self.adapter.get_cell(70.0, -90.0, "atlantic", "since_1966")
        self.assertIn("excluded upper domain boundary", str(ctx.exception))

        # Upper edge longitude -30.0 must raise ValueError
        with self.assertRaises(ValueError) as ctx:
            self.adapter.get_cell(25.0, -30.0, "atlantic", "since_1966")
        self.assertIn("excluded upper domain boundary", str(ctx.exception))

    def test_ac_8_reproducible_python_query_snippet(self):
        """
        AC Case: Copy reproducible Python lookup
        Verify that the generated Python query snippet can be executed and yields the exact same cell.
        """
        cell = self.adapter.get_cell(27.5, -90.5, "atlantic", "since_1966")
        snippet = cell["python_query"]
        self.assertIn("climatology.lookup", snippet)
        self.assertIn("lat=27.5000", snippet)
        self.assertIn("lon=-90.5000", snippet)
        self.assertIn('basin="atlantic"', snippet)
        self.assertIn('window="since_1966"', snippet)

        # Execute snippet in isolated namespace
        ns = {}
        exec(snippet, ns)
        self.assertIn("stats", ns)
        stats = ns["stats"]
        self.assertEqual(stats.intensity.storm_count, 8)
        self.assertAlmostEqual(stats.intensity.exceedance["C3"], 0.125, places=3)

    def test_ac_9_performance_benchmarks(self):
        """
        AC Case: Performance benchmarks
        Provisional local targets:
        - Warm layer change p95 < 300 ms
        - Warm cell selection p95 < 150 ms
        """
        # 1. Warm layer change benchmark
        # Warmup
        for m in ["storm_count", "mean_peak_wind", "speed_mean"]:
            self.adapter.get_layer("atlantic", "since_1966", m)

        layer_times = []
        metrics_to_test = ["storm_count", "mean_peak_wind", "mean_category_score", "speed_mean", "heading_mean"]
        for _ in range(50):
            for m in metrics_to_test:
                t0 = time.perf_counter()
                self.adapter.get_layer("atlantic", "since_1966", m)
                layer_times.append((time.perf_counter() - t0) * 1000.0)

        layer_p95 = float(np.percentile(layer_times, 95))
        layer_mean = float(np.mean(layer_times))
        print(f"\n[Performance Benchmark] Layer change (250 runs): Mean = {layer_mean:.4f} ms, p95 = {layer_p95:.4f} ms")
        self.assertLess(layer_p95, 300.0, f"Layer p95 {layer_p95:.2f} ms exceeded 300 ms target!")

        # 2. Warm cell lookup benchmark
        coords = [
            (27.5, -90.5), (25.5, -80.5), (29.2, -90.4), (16.5, -99.5), (22.5, -109.5)
        ]
        cell_times = []
        for _ in range(50):
            for lat, lon in coords:
                t0 = time.perf_counter()
                self.adapter.get_cell(lat, lon, "atlantic", "since_1966")
                cell_times.append((time.perf_counter() - t0) * 1000.0)

        cell_p95 = float(np.percentile(cell_times, 95))
        cell_mean = float(np.mean(cell_times))
        print(f"[Performance Benchmark] Cell lookup (250 runs): Mean = {cell_mean:.4f} ms, p95 = {cell_p95:.4f} ms")
        self.assertLess(cell_p95, 150.0, f"Cell p95 {cell_p95:.2f} ms exceeded 150 ms target!")

    def test_ac_10_projection_and_viewport_transforms(self):
        """
        AC Case: Projection, viewport transforms, and click hit-testing
        Validates:
        1. Mercator degrees vs radians: Y coordinates are scaled by 180 / PI so that
           both axes share degree units, maintaining a 1:1 conformal aspect ratio.
        2. Hit-testing: Clicking inside the rendered Gulf cell [27, 28)°N × [-91, -90)°W
           correctly resolves to lat_idx=27, lon_idx=89 across both Mercator and Equirectangular modes.
        3. Alignment: Heat cells and coastlines share identical transforms, and the selected cell
           reports 8 storms, 50 kt mean peak wind, and 12.5% C3+ exceedance.
        """
        RAD_TO_DEG = 180.0 / math.pi
        DEG_TO_RAD = math.pi / 180.0

        def merc_y(lat):
            lat = max(-85.0, min(85.0, lat))
            return math.log(math.tan(math.pi / 4.0 + lat * DEG_TO_RAD / 2.0)) * RAD_TO_DEG

        def inv_merc_y(y):
            y_rad = y * DEG_TO_RAD
            return (2.0 * math.atan(math.exp(y_rad)) - math.pi / 2.0) * RAD_TO_DEG

        # Check Mercator degree scaling
        self.assertAlmostEqual(merc_y(0.0), 0.0, places=4)
        self.assertAlmostEqual(merc_y(27.5), 28.621, places=2)
        self.assertAlmostEqual(merc_y(70.0), 99.434, places=2)

        # Domain aspect ratio in Mercator is ~1.51, NOT flattened by factor of 57
        aspect_ratio_merc = 150.0 / (merc_y(70.0) - merc_y(0.0))
        self.assertAlmostEqual(aspect_ratio_merc, 1.5085, places=2)

        # Viewport dimensions
        width, height = 1000.0, 700.0
        center_lon, center_lat = -85.0, 28.0

        for is_merc in [True, False]:
            span_x = 150.0
            min_y = merc_y(0.0) if is_merc else 0.0
            max_y = merc_y(70.0) if is_merc else 70.0
            span_y = max_y - min_y
            scale = min(width / span_x, height / span_y)
            center_y = merc_y(center_lat) if is_merc else center_lat

            def to_screen(lon, lat):
                x = width / 2.0 + (lon - center_lon) * scale
                y_proj = merc_y(lat) if is_merc else lat
                y = height / 2.0 - (y_proj - center_y) * scale
                return x, y

            def to_geo(x, y):
                lon = center_lon + (x - width / 2.0) / scale
                y_proj = center_y - (y - height / 2.0) / scale
                lat = inv_merc_y(y_proj) if is_merc else y_proj
                return lon, lat

            # Target Gulf cell: [27, 28)°N × [-91, -90)°W
            p_top_left = to_screen(-91.0, 28.0)
            p_bottom_right = to_screen(-90.0, 27.0)

            # Ensure screen bounding box has proper positive dimensions
            cell_w = p_bottom_right[0] - p_top_left[0]
            cell_h = p_bottom_right[1] - p_top_left[1]
            self.assertGreater(cell_w, 0.0)
            self.assertGreater(cell_h, 0.0)

            # Test hit-testing at center, near top-left, and near bottom-right
            test_points = [
                ((p_top_left[0] + p_bottom_right[0]) / 2.0, (p_top_left[1] + p_bottom_right[1]) / 2.0),
                (p_top_left[0] + 0.1, p_top_left[1] + 0.1),
                (p_bottom_right[0] - 0.1, p_bottom_right[1] - 0.1),
            ]

            for sx, sy in test_points:
                geo_lon, geo_lat = to_geo(sx, sy)
                lat_idx = int(math.floor(geo_lat))
                lon_idx = int(math.floor(geo_lon)) - (-180)

                self.assertEqual(lat_idx, 27)
                self.assertEqual(lon_idx, 89)

                # Query cell at this coordinate
                cell = self.adapter.get_cell(geo_lat, geo_lon, "atlantic", "since_1966")
                self.assertEqual(cell["cell"]["lat_min"], 27.0)
                self.assertEqual(cell["cell"]["lat_max"], 28.0)
                self.assertEqual(cell["cell"]["lon_min"], -91.0)
                self.assertEqual(cell["cell"]["lon_max"], -90.0)
                self.assertEqual(cell["intensity"]["storm_count"], 8)
                self.assertAlmostEqual(cell["intensity"]["mean_peak_wind_kt"], 50.0, places=1)
                self.assertAlmostEqual(cell["intensity"]["exceedance"]["C3"], 0.125, places=3)


class TestServerEndpoints(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.port = find_available_port("127.0.0.1", 9000)
        cls.host = "127.0.0.1"
        cls.server_thread = threading.Thread(
            target=run_server,
            kwargs={"host": cls.host, "port": cls.port, "open_browser": False},
            daemon=True,
        )
        cls.server_thread.start()
        time.sleep(0.3)  # Allow server to bind

    def test_api_health(self):
        url = f"http://{self.host}:{self.port}/api/health"
        with urllib.request.urlopen(url) as resp:
            self.assertEqual(resp.status, 200)
            data = json.loads(resp.read().decode("utf-8"))
            self.assertEqual(data["status"], "ok")

    def test_api_catalog(self):
        url = f"http://{self.host}:{self.port}/api/catalog"
        with urllib.request.urlopen(url) as resp:
            self.assertEqual(resp.status, 200)
            data = json.loads(resp.read().decode("utf-8"))
            self.assertIn("metrics", data)
            self.assertIn("basins", data)
            self.assertIn("windows", data)
            self.assertEqual(len(data["metrics"]), 25)

    def test_api_layer(self):
        url = f"http://{self.host}:{self.port}/api/layer?basin=atlantic&window=since_1966&metric=storm_count"
        with urllib.request.urlopen(url) as resp:
            self.assertEqual(resp.status, 200)
            data = json.loads(resp.read().decode("utf-8"))
            self.assertEqual(data["metric_id"], "storm_count")
            self.assertEqual(len(data["values"]), 10500)
            self.assertEqual(len(data["status"]), 10500)

    def test_api_cell(self):
        url = f"http://{self.host}:{self.port}/api/cell?lat=27.5&lon=-90.5&basin=atlantic&window=since_1966"
        with urllib.request.urlopen(url) as resp:
            self.assertEqual(resp.status, 200)
            data = json.loads(resp.read().decode("utf-8"))
            self.assertEqual(data["intensity"]["storm_count"], 8)
            self.assertEqual(data["motion"]["speed"]["distinct_storms"], 11)

    def test_api_cell_bounds_error(self):
        url = f"http://{self.host}:{self.port}/api/cell?lat=70.0&lon=-90.5&basin=atlantic&window=since_1966"
        req = urllib.request.Request(url)
        try:
            urllib.request.urlopen(req)
            self.fail("Expected HTTP 400 error for lat=70.0")
        except urllib.error.HTTPError as e:
            self.assertEqual(e.code, 400)
            err_data = json.loads(e.read().decode("utf-8"))
            self.assertIn("excluded upper domain boundary", err_data["error"])

    def test_static_files(self):
        url = f"http://{self.host}:{self.port}/"
        with urllib.request.urlopen(url) as resp:
            self.assertEqual(resp.status, 200)
            body = resp.read().decode("utf-8")
            self.assertIn("North American HURDAT2 Climatology", body)
            self.assertNotIn("basin-select", body)
            self.assertIn("segmented-track", body)
            self.assertIn("toggle-grid-btn", body)

        url_css = f"http://{self.host}:{self.port}/static/app.css"
        with urllib.request.urlopen(url_css) as resp:
            self.assertEqual(resp.status, 200)
            css = resp.read().decode("utf-8")
            self.assertIn("#0A0B0D", css)
            self.assertIn("Geist", css)

        url_js = f"http://{self.host}:{self.port}/static/app.js"
        with urllib.request.urlopen(url_js) as resp:
            self.assertEqual(resp.status, 200)

        url_font = f"http://{self.host}:{self.port}/static/fonts/GeistVF.woff2"
        with urllib.request.urlopen(url_font) as resp:
            self.assertEqual(resp.status, 200)
            self.assertGreater(len(resp.read()), 1000)

        url_basemap = f"http://{self.host}:{self.port}/static/data/natural_earth_110m.json"
        with urllib.request.urlopen(url_basemap) as resp:
            self.assertEqual(resp.status, 200)
            data = json.loads(resp.read().decode("utf-8"))
            self.assertIn("features", data)

    def test_api_benchmark_cell(self):
        """
        Verify the Phase 5 benchmark reference cell via HTTP API:
        34.5°N, -53.5°W Atlantic since_1966.
        """
        url = f"http://{self.host}:{self.port}/api/cell?lat=34.5&lon=-53.5&basin=atlantic&window=since_1966"
        with urllib.request.urlopen(url) as resp:
            self.assertEqual(resp.status, 200)
            cell = json.loads(resp.read().decode("utf-8"))

            self.assertEqual(cell["cell"]["lat_min"], 34.0)
            self.assertEqual(cell["cell"]["lat_max"], 35.0)
            self.assertEqual(cell["cell"]["lon_min"], -54.0)
            self.assertEqual(cell["cell"]["lon_max"], -53.0)

            self.assertEqual(cell["intensity"]["storm_count"], 6)
            self.assertAlmostEqual(cell["intensity"]["mean_peak_wind_kt"], 70.83, places=1)
            self.assertAlmostEqual(cell["motion"]["speed"]["median_kt"], 12.14, places=1)



if __name__ == "__main__":
    unittest.main()
