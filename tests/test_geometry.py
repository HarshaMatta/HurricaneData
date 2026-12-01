"""
Unit tests for spherical geometry and grid clipping engine.
"""

import math
import unittest
from climatology.geometry import (
    clip_segment_to_grid,
    forward_bearing,
    great_circle_distance_nm,
    normalize_lon,
    to_vec,
    from_vec,
)


class TestGeometry(unittest.TestCase):
    def test_normalize_lon(self):
        self.assertEqual(normalize_lon(-90.5), -90.5)
        self.assertEqual(normalize_lon(180.0), -180.0)
        self.assertEqual(normalize_lon(-180.0), -180.0)
        self.assertEqual(normalize_lon(270.0), -90.0)
        self.assertEqual(normalize_lon(-270.0), 90.0)
        with self.assertRaises(ValueError):
            normalize_lon(float("nan"))
        with self.assertRaises(ValueError):
            normalize_lon(float("inf"))

    def test_vector_roundtrip(self):
        coords = [(0.0, 0.0), (45.0, -90.0), (-30.0, 120.0), (69.9, -179.9)]
        for lat, lon in coords:
            v = to_vec(lat, lon)
            lat_out, lon_out = from_vec(v)
            self.assertAlmostEqual(lat, lat_out, places=5)
            self.assertAlmostEqual(lon, lon_out, places=5)

    def test_great_circle_distance(self):
        # 1 degree of latitude along equator/meridian is exactly 60 nautical miles
        d = great_circle_distance_nm(0.0, 0.0, 1.0, 0.0)
        self.assertAlmostEqual(d, 60.0, places=4)

        # Distance to same point is 0
        d0 = great_circle_distance_nm(25.0, -80.0, 25.0, -80.0)
        self.assertAlmostEqual(d0, 0.0, places=6)

    def test_forward_bearing(self):
        # Due North
        self.assertAlmostEqual(forward_bearing(10.0, -50.0, 20.0, -50.0), 0.0, places=4)
        # Due East from equator
        self.assertAlmostEqual(forward_bearing(0.0, -50.0, 0.0, -40.0), 90.0, places=4)
        # Due South
        self.assertAlmostEqual(forward_bearing(20.0, -50.0, 10.0, -50.0), 180.0, places=4)
        # Due West from equator
        self.assertAlmostEqual(forward_bearing(0.0, -40.0, 0.0, -50.0), 270.0, places=4)

    def test_stationary_segment(self):
        pieces = clip_segment_to_grid(25.4, -80.3, 25.4, -80.3, dt_hours=6.0)
        self.assertEqual(len(pieces), 1)
        p = pieces[0]
        self.assertEqual(p.lat_idx, 25)
        self.assertEqual(p.lon_idx, 99)  # -81 - (-180) = 99
        self.assertAlmostEqual(p.dt_hours, 6.0)
        self.assertAlmostEqual(p.speed_kt, 0.0)
        self.assertIsNone(p.heading_deg)
        self.assertTrue(p.in_domain)

    def test_time_conservation(self):
        # Multi-cell segment crossing latitude and longitude boundaries
        pieces = clip_segment_to_grid(26.7, -87.6, 27.6, -88.7, dt_hours=6.0)
        total_dt = sum(p.dt_hours for p in pieces)
        self.assertAlmostEqual(total_dt, 6.0, places=6)
        self.assertTrue(len(pieces) >= 2)

    def test_intervening_cell_crossing(self):
        """
        Segment AL092021 Ida between (26.7N, 87.6W) and (27.6N, 88.7W):
        Crosses from Cell (26, -88) through intervening Cell (27, -88) into Cell (27, -89).
        """
        pieces = clip_segment_to_grid(26.7, -87.6, 27.6, -88.7, dt_hours=6.0)
        cells_visited = [(p.lat_min, p.lon_min) for p in pieces]
        # Intervening cell (27.0, -88.0) must be visited
        self.assertIn((27.0, -88.0), cells_visited)

        intervening_piece = next(p for p in pieces if p.lat_min == 27.0 and p.lon_min == -88.0)
        self.assertGreater(intervening_piece.dt_hours, 0.0)
        self.assertGreater(intervening_piece.speed_kt, 0.0)
        self.assertIsNotNone(intervening_piece.heading_deg)


if __name__ == "__main__":
    unittest.main()
