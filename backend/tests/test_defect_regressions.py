import unittest
from unittest.mock import patch

import numpy as np

from backend.app import cv
from backend.app.cv.detection import Detection


class DefectRegressionTests(unittest.TestCase):
    def setUp(self):
        rng = np.random.default_rng(42)
        self.background = rng.integers(60, 200, (300, 400, 3), dtype=np.uint8)
        self.background[80:220, 130:270] = np.arange(60, 200, dtype=np.uint8)[None, :, None]
        self.ref = self.background.copy()
        self.ref[132:168, 192:208] = rng.integers(30, 95, (36, 16, 3), dtype=np.uint8)
        self.light = Detection((192, 132, 16, 36), np.ones((36, 16), np.uint8), "car", .95)

    def analyze(self, current, detections):
        with (
            patch.object(cv, "detect_frames", return_value=([self.light], detections)),
            patch.object(cv, "moving_boxes", return_value=([], [])),
            patch.object(cv, "recover_lights", return_value=[]),
        ):
            result = cv.analyze_pair(self.ref, current)
        self.assertTrue(result.alignment.ok)
        return result.lights[0]

    def test_panel_outside_housing_is_reported_as_warning(self):
        for panel_left, expected in ((208, ("WARNING", "door_open")), (213, ("OK", None))):
            with self.subTest(panel_left=panel_left):
                current = self.ref.copy()
                current[135:165, panel_left:panel_left + 10] = 15
                light = self.analyze(current, [self.light])
                self.assertEqual((light.status, light.defect), expected)
                self.assertEqual((light.ref_confidence, light.cur_confidence), (.95, .95))

    def test_opaque_cover_is_not_reported_as_removal(self):
        current = self.ref.copy()
        current[127:173, 187:213] = 22
        light = self.analyze(current, [])
        self.assertEqual((light.status, light.defect), ("NOT_FOUND", None))
        self.assertEqual(light.reason, "Место светофора перекрыто новым объектом")

    def test_removed_housing_remains_an_alert(self):
        light = self.analyze(self.background, [])
        self.assertEqual((light.status, light.defect), ("ALERT", "removed"))


if __name__ == "__main__":
    unittest.main()
