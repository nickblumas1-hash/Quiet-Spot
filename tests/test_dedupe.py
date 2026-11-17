"""Check duplicate-box removal on the cases seen in real rooms, without a model."""

import unittest

from detection.dedupe import suppress_nested
from detection.detector import PersonDetection


def person(x1, y1, x2, y2, confidence):
    return PersonDetection((x1, y1, x2, y2), confidence)


class SuppressNestedTests(unittest.TestCase):
    def test_partial_box_inside_whole_person_counts_once(self):
        # Someone lying on a couch: one box for the whole body, one for the torso.
        whole = person(100, 200, 500, 380, 0.82)
        torso = person(120, 210, 300, 370, 0.61)
        self.assertEqual(suppress_nested([torso, whole]), [whole])

    def test_two_people_side_by_side_both_count(self):
        left = person(100, 200, 300, 500, 0.9)
        right = person(260, 200, 460, 500, 0.85)  # shoulders overlap a little
        self.assertEqual(len(suppress_nested([left, right])), 2)

    def test_person_partly_behind_another_still_counts(self):
        front = person(200, 150, 420, 600, 0.9)
        behind = person(320, 120, 520, 560, 0.7)  # about half hidden behind `front`
        self.assertEqual(len(suppress_nested([front, behind])), 2)

    def test_keeps_the_more_confident_box(self):
        low = person(100, 100, 400, 400, 0.6)
        high = person(110, 110, 390, 390, 0.9)  # nearly the same box
        self.assertEqual(suppress_nested([low, high]), [high])

    def test_couch_scene_two_friends_with_duplicates_counts_two(self):
        friend_a, friend_a_part = person(80, 260, 520, 420, 0.8), person(90, 270, 280, 410, 0.58)
        friend_b, friend_b_part = person(600, 180, 820, 520, 0.88), person(610, 300, 810, 515, 0.6)
        kept = suppress_nested([friend_a_part, friend_b, friend_a, friend_b_part])
        self.assertEqual(sorted(kept, key=lambda p: p.bbox), [friend_a, friend_b])

    def test_empty_and_single(self):
        self.assertEqual(suppress_nested([]), [])
        only = person(1, 2, 3, 4, 0.7)
        self.assertEqual(suppress_nested([only]), [only])

    def test_invalid_overlap_is_rejected(self):
        for overlap in (0, -0.1, 1.5):
            with self.subTest(overlap=overlap), self.assertRaises(ValueError):
                suppress_nested([], overlap=overlap)


if __name__ == "__main__":
    unittest.main()
