"""Scoring tests only. These are not recordings or evidence of recognition accuracy."""
import json
import unittest

from scripts.voice_accuracy import distance, normalize, score


class Accuracy(unittest.TestCase):
    def test_normalization_keeps_indic_combining_marks(self):
        self.assertEqual(normalize("पाणी, १२!"), "पाणी 12")
        self.assertEqual(distance(["पाणी", "नाही"], ["पाणी"]), 1)

    def test_refuses_missing_consent(self):
        with self.assertRaises(ValueError):
            score(['{"id": "1", "consent": false}'])

    def test_small_perfect_set_is_not_a_release_result(self):
        reference = {"text": "पाणी नाही", "category": "water", "place": "Nanded"}
        line = json.dumps({"id": "test", "consent": True, "language": "mr",
                           "reference": reference, "after": reference, "before": {"text": ""}})
        result = score([line])
        self.assertFalse(result["meets_targets"])
        self.assertEqual(result["wer"]["mr"]["before"], 1)
        self.assertEqual(result["wer"]["mr"]["after"], 0)
        self.assertEqual(result["accuracy"]["category"]["after"], 1)
        self.assertNotIn("Nanded", json.dumps(result))
        with self.assertRaises(ValueError):
            score([line, line])
