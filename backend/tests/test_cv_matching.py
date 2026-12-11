import unittest
from unittest.mock import patch

import numpy as np

from backend.app import cv
from backend.app.cv.detection import Detection


class RelocationTests(unittest.TestCase):
    def test_displaced_housing_requires_matching_appearance(self):
        rng = np.random.default_rng(42)
        background = rng.integers(60, 200, (300, 400, 3), dtype=np.uint8)
        background[80:220, 130:270] = np.arange(60, 200, dtype=np.uint8)[:, None, None]
        housing = rng.integers(25, 100, (36, 16, 3), dtype=np.uint8)
        reference = background.copy()
        reference[132:168, 160:176] = housing
        mask = np.ones((36, 16), np.uint8)
        ref_light = Detection((160, 132, 16, 36), mask, "car", .95)
        cur_light = Detection((205, 145, 16, 36), mask, "car", .95)

        for same, expected in (
            (True, [("ALERT", "tilt")]),
            (False, [("ALERT", "removed"), ("WARNING", "added")]),
        ):
            with self.subTest(same=same):
                current = background.copy()
                current[145:181, 205:221] = housing if same else housing[::-1]
                with (
                    patch.object(cv, "detect_frames", return_value=([ref_light], [cur_light])),
                    patch.object(cv, "moving_boxes", return_value=([], [])),
                    patch.object(cv, "recover_lights", return_value=[]),
                ):
                    result = cv.analyze_pair(reference, current)
                self.assertEqual([(light.status, light.defect) for light in result.lights], expected)
                if same:
                    self.assertEqual(result.lights[0].reason, "Светофор перенесён на новое место")
                    self.assertEqual(result.lights[0].cur_box, list(cur_light.box))
