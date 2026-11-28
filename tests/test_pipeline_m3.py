import tempfile
import unittest
from pathlib import Path

import cv2
import numpy as np

from src import pipeline_m3 as m3


class PipelineM3Tests(unittest.TestCase):
    def test_preprocess_preserves_aspect_and_does_not_enlarge(self):
        small = np.full((200, 300, 3), 200, dtype=np.uint8)
        proc, gray, blur, scale = m3.preprocess_image(small, max_side=1280)
        self.assertEqual(scale, 1.0)
        self.assertEqual(proc.shape, (200, 300, 3))
        self.assertEqual(gray.shape, (200, 300))
        self.assertEqual(blur.shape, (200, 300))

        large = np.full((2000, 4000, 3), 200, dtype=np.uint8)
        proc_l, _, _, scale_l = m3.preprocess_image(large, max_side=1280)
        self.assertAlmostEqual(scale_l, 1280 / 4000.0, places=5)
        self.assertEqual(proc_l.shape[:2], (640, 1280))

    def test_empty_sky_produces_zero_detections(self):
        sky = np.full((400, 600, 3), 210, dtype=np.uint8)
        comps, mask, elapsed = m3.detect_objects(sky, method="m3_final")
        self.assertEqual(len(comps), 0)
        self.assertEqual(int(mask.sum()), 0)
        self.assertGreaterEqual(elapsed, 0.0)

    def test_synthetic_dark_object_is_detected_and_described(self):
        img = np.full((400, 600, 3), 220, dtype=np.uint8)
        cv2.rectangle(img, (250, 180), (290, 200), (20, 20, 20), -1)
        comps, _, _ = m3.detect_objects(img, method="m3_final")
        self.assertEqual(len(comps), 1)
        c = comps[0]
        self.assertGreater(c["aspect_ratio"], 1.5)
        self.assertGreater(c["solidity"], 0.8)
        self.assertGreater(c["max_contrast"], 100.0)

    def test_invalid_segmentation_method_raises(self):
        blur = np.zeros((100, 100), dtype=np.uint8)
        with self.assertRaises(ValueError):
            m3.segment_image(blur, "metodo_inexistente")

    def test_knn_classifier_separates_synthetic_classes(self):
        X = np.array(
            [
                [0.5, 0.4, 0.3, 0.6, 0.9, 0.2, 4.0],
                [0.6, 0.45, 0.32, 0.62, 0.88, 0.22, 4.1],
                [2.2, 0.75, 0.65, 0.85, 0.4, 0.7, 5.5],
                [2.0, 0.72, 0.60, 0.82, 0.45, 0.68, 5.4],
            ],
            dtype=np.float64,
        )
        y = ["bird", "bird", "drone", "drone"]
        clf = m3.StandardizedKNNClassifier(k=3).fit(X, y)
        pred_b, conf_b = clf.predict_one(np.array([0.55, 0.42, 0.31, 0.61, 0.89, 0.21, 4.05]))
        pred_d, conf_d = clf.predict_one(np.array([2.1, 0.74, 0.63, 0.84, 0.42, 0.69, 5.45]))
        self.assertEqual(pred_b, "bird")
        self.assertEqual(pred_d, "drone")
        self.assertGreater(conf_b, 0.5)
        self.assertGreater(conf_d, 0.5)

    def test_classification_metrics_and_confusion_matrix(self):
        metrics = m3.compute_classification_metrics(
            ["bird", "bird", "drone", "drone"],
            ["bird", "drone", "drone", "drone"],
        )
        self.assertAlmostEqual(metrics["accuracy"], 0.75)
        self.assertEqual(metrics["confusion_matrix"]["bird"]["bird"], 1)
        self.assertEqual(metrics["confusion_matrix"]["bird"]["drone"], 1)
        self.assertEqual(metrics["confusion_matrix"]["drone"]["drone"], 2)

    def test_single_image_end_to_end_on_negative_control(self):
        root = Path(__file__).resolve().parents[1]
        img_path = root / "images/input/LowResolution/Nada 1.jpg"
        ann_path = root / "data/object_annotations.csv"
        with tempfile.TemporaryDirectory() as tmpdir:
            res = m3.run_single_image(img_path, ann_path, root, Path(tmpdir))
            self.assertEqual(res["counts"]["total"], 0)
            self.assertTrue(Path(res["output_image"]).exists())


if __name__ == "__main__":
    unittest.main()
