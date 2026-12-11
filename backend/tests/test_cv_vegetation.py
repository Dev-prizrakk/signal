import unittest
from unittest.mock import patch

import cv2
import numpy as np

from backend.app import cv
from backend.app.cv.detection import Detection
from backend.app.cv.rules import vegetation_cover


class VegetationOcclusionTests(unittest.TestCase):
    def test_green_box_margins_do_not_count_as_housing_cover(self):
        rng = np.random.default_rng(42)
        reference = np.full((36, 16, 3), 100, np.uint8)
        current = np.full((36, 16, 3), (30, 145, 55), dtype=np.int16)
        current += rng.integers(-20, 21, size=(36, 16, 1))
        current = current.astype(np.uint8)
        support = np.zeros((36, 16), bool)
        support[:, 6:10] = True
        current[support] = reference[support]

        cover = vegetation_cover(reference, current, (0, 0, 16, 36), support=support)
        self.assertEqual(cover, 0.)

    def test_green_background_is_ambiguous_when_adjacent_housing_shifts(self):
        rng = np.random.default_rng(42)
        reference = rng.integers(60, 200, (300, 400, 3), dtype=np.uint8)
        reference[80:220, 130:270] = 120
        current = reference.copy()
        housing = rng.integers(25, 100, (36, 16, 3), dtype=np.uint8)
        reference[132:168, 160:176] = housing
        reference[132:168, 184:200] = housing
        mask = np.ones((36, 16), np.uint8)
        lights = [Detection((x, 132, 16, 36), mask, "pedestrian", .95) for x in (160, 184)]
        green = np.full((36, 16, 3), (30, 145, 55), dtype=np.int16)
        green += rng.integers(-20, 21, size=(36, 16, 1))
        current[132:168, 160:176] = green

        for sibling_x, residual, status, defect, reason in (
            (184, .30, "WARNING", "vegetation", "Светофор перекрыт растительностью"),
            (180, .90, "WARNING", None, "Светофор не найден на прежнем месте — проверить"),
            (180, .30, "ALERT", "removed", "Светофор отсутствует в видимой области"),
        ):
            with self.subTest(sibling_x=sibling_x, residual=residual):
                placed = current.copy()
                placed[132:168, sibling_x:sibling_x+16] = housing
                moved = cv2.warpAffine(placed, np.float32([[1, 0, 10], [0, 1, 0]]), (400, 300))
                sibling = Detection((sibling_x+10, 132, 16, 36), mask, "pedestrian", .95)
                with (
                    patch.object(cv, "detect_frames", return_value=(lights, [sibling])),
                    patch.object(cv, "moving_boxes", return_value=([], [])),
                    patch.object(cv, "recover_lights", return_value=[]),
                    patch.object(cv, "residual_structure", return_value=residual),
                ):
                    result = cv.analyze_pair(reference, moved)
                self.assertTrue(result.alignment.camera_moved)
                light = result.lights[0]
                self.assertEqual((light.status, light.defect), (status, defect))
                self.assertEqual(light.reason, reason)
