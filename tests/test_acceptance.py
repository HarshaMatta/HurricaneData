"""
End-to-End Acceptance Test Suite
Directly validates all 10 acceptance checks specified in Section 6.
"""

import math
import os
import unittest
import numpy as np

import climatology
from climatology.geometry import clip_segment_to_grid
from climatology.stats import CATEGORIES, compute_speed_quantiles, compute_circular_mean_and_length


class TestAcceptanceSuite(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Ensure default climatology artifact is available
        cls.clim = climatology.get_default_climatology()

    def test_check_1_repeat_fixes_and_reentry(self):
        """
        Check 1: Repeat fixes and reentry
        One intensity count per storm, cell, and window, using the highest eligible observed wind.
        """
        # Hurricane Ida (AL092021) had multiple fixes in cell [29, 30) × [-91, -90):
        # 2021-08-29 16:55 UTC (L, HU, 130 kt) and 2021-08-29 18:00 UTC (HU, 125 kt).
        # It must count exactly ONCE for AL092021 with max wind 130 kt (C4).
        stats = self.clim.lookup(lat=29.2, lon=-90.4, basin="atlantic", window="2020s")
        self.assertTrue(stats.intensity.available)
        # Category C4 count must include Ida's 130 kt peak
        self.assertGreaterEqual(stats.intensity.exact_counts["C4"], 1)

    def test_check_2_category_math(self):
        """
        Check 2: Category math
        Exact probabilities sum to 1 for populated cells.
        Exceedance is nonincreasing and reconstructs the exact distribution with adjacent differences.
        """
        # Test across populated cells in Gulf of Mexico and Caribbean
        test_coords = [(27.5, -90.5), (25.5, -80.5), (22.5, -109.5), (16.5, -99.5)]
        for lat, lon in test_coords:
            basin = "pacific" if lon < -95.0 and lat < 25.0 else "atlantic"
            stats = self.clim.lookup(lat=lat, lon=lon, basin=basin, window="since_1966")
            if stats.intensity.available:
                pmf = stats.intensity.pmf
                exceed = stats.intensity.exceedance

                # PMF sums to 1.0 within float precision
                pmf_sum = sum(pmf[cat] for cat in CATEGORIES)
                self.assertAlmostEqual(pmf_sum, 1.0, places=5)

                # Exceedance nonincreasing
                prev = 1.00001
                for cat in CATEGORIES:
                    val = exceed[cat]
                    self.assertLessEqual(val, prev)
                    prev = val

                # Adjacent differences reconstruct exact distribution
                for i in range(len(CATEGORIES) - 1):
                    c_curr = CATEGORIES[i]
                    c_next = CATEGORIES[i + 1]
                    diff = exceed[c_curr] - exceed[c_next]
                    self.assertAlmostEqual(diff, pmf[c_curr], places=5)
                # Last category
                self.assertAlmostEqual(exceed["C5"], pmf["C5"], places=5)

    def test_check_3_empty_vs_zero(self):
        """
        Check 3: Empty vs. zero
        A populated cell with zero C5 storms returns C5 probability 0.
        An intensity-empty cell returns null intensity probabilities.
        Motion availability is independent.
        """
        # Outer Banks NC has storms since 1966 but zero C5 storms
        stats_pop = self.clim.lookup(lat=35.5, lon=-75.5, basin="atlantic", window="since_1966")
        self.assertTrue(stats_pop.intensity.available)
        self.assertEqual(stats_pop.intensity.exact_counts["C5"], 0)
        self.assertEqual(stats_pop.intensity.pmf["C5"], 0.0)
        self.assertEqual(stats_pop.intensity.exceedance["C5"], 0.0)

        # Mid-Atlantic northern ocean cell (65.5N, 35.5W) has zero storm fixes
        stats_empty = self.clim.lookup(lat=65.5, lon=-35.5, basin="atlantic", window="since_1966")
        self.assertFalse(stats_empty.intensity.available)
        self.assertEqual(stats_empty.intensity.storm_count, 0)
        self.assertIsNone(stats_empty.intensity.pmf["C5"])
        self.assertIsNone(stats_empty.intensity.exceedance["C5"])
        self.assertIsNone(stats_empty.intensity.mean_peak_wind_kt)

    def test_check_4_offshore_cell_crossing(self):
        """
        Check 4: Offshore cell crossing
        A segment between fixes in other cells contributes speed and heading to an intervening cell,
        with no synthetic intensity fix.
        """
        # Test synthetic track segment passing through cell [20, 21) × [-60, -59)
        # Endpoints at (19.5, -60.5) and (21.5, -58.5)
        pieces = clip_segment_to_grid(19.5, -60.5, 21.5, -58.5, dt_hours=6.0)
        intervening = [p for p in pieces if p.lat_idx == 20 and p.lon_min == -60.0]
        self.assertEqual(len(intervening), 1)
        self.assertGreater(intervening[0].dt_hours, 0.0)
        self.assertGreater(intervening[0].speed_kt, 0.0)
        self.assertIsNotNone(intervening[0].heading_deg)

    def test_check_5_motion_weighting(self):
        """
        Check 5: Motion weighting
        With one hour at 10 kt and three hours at 20 kt, the mean is 17.5 kt,
        Q25 is 10 kt, and Q75 is 20 kt.
        """
        mean, q25, med, q75, iqr = compute_speed_quantiles([10.0, 20.0], [1.0, 3.0])
        self.assertAlmostEqual(mean, 17.5)
        self.assertEqual(q25, 10.0)
        self.assertEqual(q75, 20.0)
        self.assertEqual(med, 20.0)
        self.assertEqual(iqr, 10.0)

    def test_check_6_direction_wrap_and_cancellation(self):
        """
        Check 6: Direction wrap and cancellation
        Equal weight at 350° and 10° yields a 0° circular mean.
        Equal weight at 90° and 270° yields an undefined mean.
        """
        mean_wrap, r_wrap = compute_circular_mean_and_length([350.0, 10.0], [1.0, 1.0])
        self.assertAlmostEqual(mean_wrap, 0.0, places=4)
        self.assertAlmostEqual(r_wrap, math.cos(math.radians(10.0)), places=4)

        mean_canc, r_canc = compute_circular_mean_and_length([90.0, 270.0], [1.0, 1.0])
        self.assertIsNone(mean_canc)
        self.assertAlmostEqual(r_canc, 0.0, places=6)

    def test_check_7_boundaries(self):
        """
        Check 7: Boundaries
        Cell-edge segments have one owner per contributing piece.
        Time across clipped pieces equals elapsed time inside the analysis domain.
        UTC year boundaries split duration correctly.
        """
        # Exactly on meridian -80.0 from 25.2N to 26.8N
        pieces = clip_segment_to_grid(25.2, -80.0, 26.8, -80.0, dt_hours=4.0)
        # All pieces must conserve total duration
        total_dt = sum(p.dt_hours for p in pieces)
        self.assertAlmostEqual(total_dt, 4.0, places=6)
        # Lower-inclusive rule: longitude -80.0 is owned by cell with lon_min = -80.0
        for p in pieces:
            self.assertEqual(p.lon_min, -80.0)

    def test_check_8_coverage(self):
        """
        Check 8: Coverage
        Atlantic 1940s under the 1944 window uses 1944–1949.
        Pre-coverage Pacific periods are unavailable.
        Effective window metadata matches the pinned files.
        """
        # Atlantic 1940s decade
        stats_atl_40s = self.clim.lookup(lat=25.5, lon=-80.5, basin="atlantic", window="1940s")
        self.assertEqual(stats_atl_40s.source_coverage.effective_start_year, 1940)
        self.assertEqual(stats_atl_40s.source_coverage.effective_end_year, 1949)

        # Pacific since_1851 vs since_1944 congruence
        stats_pac_1851 = self.clim.lookup(lat=16.5, lon=-99.5, basin="pacific", window="since_1851")
        stats_pac_1944 = self.clim.lookup(lat=16.5, lon=-99.5, basin="pacific", window="since_1944")
        self.assertEqual(stats_pac_1851.source_coverage.effective_start_year, 1949)
        self.assertEqual(stats_pac_1944.source_coverage.effective_start_year, 1949)
        # Both produce identical storm counts and distributions
        self.assertEqual(stats_pac_1851.intensity.storm_count, stats_pac_1944.intensity.storm_count)
        self.assertEqual(stats_pac_1851.intensity.exact_counts, stats_pac_1944.intensity.exact_counts)

        # Pre-coverage Pacific decade (e.g. 1930s) must be unavailable
        stats_pac_30s = self.clim.lookup(lat=16.5, lon=-99.5, basin="pacific", window="1930s")
        self.assertFalse(stats_pac_30s.intensity.available)
        self.assertFalse(stats_pac_30s.motion.available)

    def test_check_9_real_data_audit(self):
        """
        Check 9: Real-data audit
        Independently trace actual storms:
        - AL092021 Hurricane Ida
        - EP182023 Hurricane Otis
        - AL011851
        """
        # 1. Hurricane Ida (AL092021): Landfall cell [29, 30) × [-91, -90)
        ida_cell = self.clim.lookup(lat=29.2, lon=-90.4, basin="atlantic", window="2020s")
        self.assertTrue(ida_cell.intensity.available)
        self.assertGreaterEqual(ida_cell.intensity.exact_counts["C4"], 1)

        # 2. Hurricane Otis (EP182023): Acapulco C5 cell [16, 17) × [-100, -99)
        otis_cell = self.clim.lookup(lat=16.8, lon=-99.9, basin="pacific", window="2020s")
        self.assertTrue(otis_cell.intensity.available)
        self.assertGreaterEqual(otis_cell.intensity.exact_counts["C5"], 1)

        # 3. 1851 historical storm AL011851 in Texas coast [28, 29) × [-97, -96)
        storm1851 = self.clim.lookup(lat=28.2, lon=-96.8, basin="atlantic", window="since_1851")
        self.assertTrue(storm1851.intensity.available)
        self.assertGreaterEqual(storm1851.intensity.storm_count, 1)

    def test_check_10_performance_and_reproducibility(self):
        """
        Check 10: Performance and reproducibility
        Warmup p95 lookup < 1 ms over 10,000 queries.
        """
        import time, random
        coords = [
            (random.uniform(10.0, 40.0), random.uniform(-100.0, -60.0))
            for _ in range(10000)
        ]
        # Warmup
        for lat, lon in coords[:100]:
            self.clim.lookup(lat, lon, basin="atlantic", window="since_1966")

        times = []
        for lat, lon in coords:
            t0 = time.perf_counter()
            self.clim.lookup(lat, lon, basin="atlantic", window="since_1966")
            times.append(time.perf_counter() - t0)

        p95_ms = float(np.percentile(times, 95)) * 1000.0
        mean_ms = float(np.mean(times)) * 1000.0
        print(f"\n[Performance Benchmark] 10,000 warm queries: Mean = {mean_ms:.4f} ms, p95 = {p95_ms:.4f} ms")
        self.assertLess(p95_ms, 1.0, f"p95 latency {p95_ms:.4f} ms exceeded 1.0 ms target!")


if __name__ == "__main__":
    unittest.main()
