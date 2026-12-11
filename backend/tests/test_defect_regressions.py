import unittest
from unittest.mock import patch

import numpy as np

from backend.app import cv
from backend.app.cv.detection import Detection
from backend.app.services import analyzer


class DefectRegressionTests(unittest.TestCase):
    def test_pair_persists_only_lights_reported_by_engine(self):
        frame = np.zeros((60, 80, 3), dtype=np.uint8)
        added = {
            "id": 1, "status": "WARNING", "defect": "added",
            "cur_box": [10, 10, 8, 24], "confidence": .95,
        }
        with (
            patch.object(analyzer.cvengine, "analyze_pair") as analyze_pair,
            patch.object(analyzer, "_new_analysis", return_value=42),
            patch.object(analyzer, "_save_pair_images", return_value={
                "ref_path": "ref", "cur_path": "cur", "aligned_path": "aligned",
            }),
            patch.object(analyzer, "_save_crops"),
            patch.object(analyzer, "_insert_analysis_lights") as insert_lights,
            patch.object(analyzer, "_write_image"),
            patch.object(analyzer, "_create_incidents"),
            patch.object(analyzer, "_finish_analysis") as finish,
        ):
            result = analyze_pair.return_value
            result.cur_aligned = None
            result.to_dict.return_value = {
                "lights": [added], "extra_lights": [added["cur_box"], [40, 10, 8, 24]],
                "alignment": {}, "timings_ms": {},
            }
            analyzer.process_pair(frame, frame, source="upload", source_name="test")

        analysis_id, lights = insert_lights.call_args.args
        self.assertEqual(analysis_id, 42)
        self.assertEqual(lights, [{
            **added, "analysis_id": 42, "number": 1,
            "kind": None, "mount": None, "metrics": {},
        }])
        self.assertEqual(finish.call_args.kwargs["warnings"], 1)

    def setUp(self):
        rng = np.random.default_rng(42)
        self.background = rng.integers(60, 200, (300, 400, 3), dtype=np.uint8)
        self.background[80:220, 130:270] = np.arange(60, 200, dtype=np.uint8)[None, :, None]
        self.ref = self.background.copy()
        self.ref[132:168, 192:208] = rng.integers(30, 95, (36, 16, 3), dtype=np.uint8)
        self.light = Detection((192, 132, 16, 36), np.ones((36, 16), np.uint8), "car", .95)

    def analyze(self, current, detections, objects=()):
        with (
            patch.object(cv, "detect_frames", return_value=([self.light], detections)),
            patch.object(cv, "moving_boxes", return_value=([], objects)),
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
        self.assertEqual((light.status, light.defect), ("WARNING", None))
        self.assertEqual(light.reason, "Светофор не найден на прежнем месте — проверить")

    def test_detected_moving_occlusion_is_not_found(self):
        current = self.ref.copy()
        current[127:173, 187:213] = 22
        light = self.analyze(current, [], [(187, 127, 213, 173)])
        self.assertEqual((light.status, light.defect), ("NOT_FOUND", None))
        self.assertIn("движущимся объектом", light.reason)

    def test_vegetation_warning_registers_a_vegetation_incident(self):
        light = {"number": 1, "status": "WARNING", "defect": "vegetation"}
        with (
            patch.object(analyzer.db, "query_one", return_value=None),
            patch.object(analyzer.db, "execute", return_value=42) as execute,
        ):
            result = analyzer._create_incidents(1, None, [light], False, "now", "ref", "cur")
        self.assertEqual(result, [42])
        self.assertEqual(execute.call_args_list[0].args[1][5:7], ("Перекрытие растительностью",) * 2)

    def test_removed_housing_remains_an_alert(self):
        light = self.analyze(self.background, [])
        self.assertEqual((light.status, light.defect), ("ALERT", "removed"))

    def test_strong_geometric_warning_survives_phase_or_exposure_change(self):
        cfg = cv.PairConfig()
        for exposure, phase_changed in ((True, False), (False, True), (True, True)):
            for similarity, confidence, expected in (
                (.22710785269737244, .85, ("WARNING", "broken")),
                (.228, .85, ("OK", None)),
                (.10, .30, ("OK", None)),
            ):
                with self.subTest(exposure=exposure, phase=phase_changed, similarity=similarity,
                                  confidence=confidence):
                    status, defect, _ = cv.calm_down(
                        "WARNING", "broken", "Видимая часть корпуса уменьшилась",
                        exposure=exposure, phase_changed=phase_changed, confidence=confidence,
                        similarity=similarity, cfg=cfg,
                    )
                    self.assertEqual((status, defect), expected)


if __name__ == "__main__":
    unittest.main()
