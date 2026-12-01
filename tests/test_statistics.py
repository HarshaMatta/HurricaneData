"""
Unit tests for statistical computation algorithms.
"""

import math
import unittest
from climatology.stats import (
    CATEGORIES,
    classify_wind_category,
    compute_circular_mean_and_length,
    compute_compass_histogram,
    compute_intensity_stats,
    compute_shortest_50_arc,
    compute_speed_histogram,
    compute_speed_quantiles,
)


class TestStatistics(unittest.TestCase):
    def test_wind_classification_boundaries(self):
        self.assertEqual(classify_wind_category(0.0), "TD")
        self.assertEqual(classify_wind_category(33.9), "TD")
        self.assertEqual(classify_wind_category(34.0), "TS")
        self.assertEqual(classify_wind_category(63.9), "TS")
        self.assertEqual(classify_wind_category(64.0), "C1")
        self.assertEqual(classify_wind_category(82.0), "C1")
        self.assertEqual(classify_wind_category(83.0), "C2")
        self.assertEqual(classify_wind_category(95.0), "C2")
        self.assertEqual(classify_wind_category(96.0), "C3")
        self.assertEqual(classify_wind_category(112.0), "C3")
        self.assertEqual(classify_wind_category(113.0), "C4")
        self.assertEqual(classify_wind_category(136.0), "C4")
        self.assertEqual(classify_wind_category(137.0), "C5")
        self.assertEqual(classify_wind_category(185.0), "C5")

    def test_contract_sample_intensity(self):
        """
        Sample cell from spec:
        counts [1, 1, 2, 1, 0, 0, 0] over TD, TS, C1, C2, C3, C4, C5
        exact probabilities: [.2, .2, .4, .2, 0, 0, 0]
        exceedance: [1.0, .8, .6, .2, 0, 0, 0]
        """
        sample_winds = [30.0, 45.0, 70.0, 75.0, 90.0]
        st_count, counts, pmf, exceed, mean_score, mean_wind = compute_intensity_stats(sample_winds)

        self.assertEqual(st_count, 5)
        self.assertEqual([counts[c] for c in CATEGORIES], [1, 1, 2, 1, 0, 0, 0])
        self.assertEqual([pmf[c] for c in CATEGORIES], [0.2, 0.2, 0.4, 0.2, 0.0, 0.0, 0.0])
        self.assertEqual([exceed[c] for c in CATEGORIES], [1.0, 0.8, 0.6, 0.2, 0.0, 0.0, 0.0])

        # Mean category score: (1*-1 + 1*0 + 2*1 + 1*2) / 5 = (-1 + 0 + 2 + 2) / 5 = 3/5 = 0.6
        self.assertAlmostEqual(mean_score, 0.6)
        # Mean peak wind: (30 + 45 + 70 + 75 + 90) / 5 = 310 / 5 = 62.0 kt
        self.assertAlmostEqual(mean_wind, 62.0)

    def test_empty_cell_intensity(self):
        st_count, counts, pmf, exceed, mean_score, mean_wind = compute_intensity_stats([])
        self.assertEqual(st_count, 0)
        self.assertEqual([counts[c] for c in CATEGORIES], [0] * 7)
        self.assertEqual([pmf[c] for c in CATEGORIES], [None] * 7)
        self.assertEqual([exceed[c] for c in CATEGORIES], [None] * 7)
        self.assertIsNone(mean_score)
        self.assertIsNone(mean_wind)

    def test_motion_weighting_acceptance(self):
        """
        Acceptance check 5:
        With one hour at 10 kt and three hours at 20 kt:
        mean is 17.5 kt, Q25 is 10 kt, Q75 is 20 kt.
        """
        mean, q25, med, q75, iqr = compute_speed_quantiles([10.0, 20.0], [1.0, 3.0])
        self.assertAlmostEqual(mean, 17.5)
        self.assertEqual(q25, 10.0)
        self.assertEqual(med, 20.0)
        self.assertEqual(q75, 20.0)
        self.assertEqual(iqr, 10.0)

    def test_direction_wrap_acceptance(self):
        """Equal weight at 350° and 10° yields 0° circular mean."""
        mean_deg, r = compute_circular_mean_and_length([350.0, 10.0], [1.0, 1.0])
        self.assertIsNotNone(mean_deg)
        self.assertAlmostEqual(mean_deg, 0.0, places=4)
        self.assertAlmostEqual(r, math.cos(math.radians(10.0)), places=4)

    def test_direction_cancellation_acceptance(self):
        """Equal weight at 90° and 270° yields undefined mean."""
        mean_deg, r = compute_circular_mean_and_length([90.0, 270.0], [1.0, 1.0])
        self.assertIsNone(mean_deg)
        self.assertAlmostEqual(r, 0.0, places=6)

    def test_shortest_50_arc(self):
        # Samples at 350° and 10° (equal weight):
        # At start 10°: weight at 10° is 1.0 >= 1.0 -> width = 0°
        # At start 350°: weight at 350° is 1.0 >= 1.0 -> width = 0°
        # Tie break: smallest start bearing is 10.0°
        arc = compute_shortest_50_arc([350.0, 10.0], [1.0, 1.0])
        self.assertEqual(arc, (10.0, 0.0))

        # Distinct weights requiring span
        # 350° (weight 0.3), 10° (weight 0.4), 30° (weight 0.3)
        # 50% target = 0.5. Shortest arc covering 0.5 weight is 20° (either [350, 10] or [10, 30])
        # Tie break: smallest start bearing is 10.0° with width 20.0°
        arc2 = compute_shortest_50_arc([350.0, 10.0, 30.0], [0.3, 0.4, 0.3])
        self.assertEqual(arc2, (10.0, 20.0))


if __name__ == "__main__":
    unittest.main()
